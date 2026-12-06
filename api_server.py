#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
绘锦房产官网 · 本地数据接口（纯 Python 标准库，免安装依赖）

启动：
    python api_server.py                # http://127.0.0.1:5000
    python api_server.py --port 8000
    python api_server.py --check        # 只自检数据，不启服务

说明：
    1. 房源 / 楼盘 / 资讯 数据从站点现有 HTML 页面解析而来，页面更新后接口自动跟着更新；
    2. 预约看房、在线申请写入 instance/house.db（与 app.py 使用同一份表结构）；
    3. 同时把整站当静态资源托管，前端可用同源相对路径 /api/xxx 调用，不再需要跨域。
"""

import argparse
import json
import mimetypes
import os
import re
import sqlite3
import sys
import threading
import time
from datetime import datetime
from html import unescape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "instance" / "house.db"
GALLERY_SKIP = ("data:image",)

# 站点以 GitHub Pages 的子路径发布，静态托管时自动剥离该前缀
SITE_PREFIX = "/Beijing-Huijin-Real-Estate-Brokerage-Co"

# ----------------------------------------------------------------------------
# 通用工具
# ----------------------------------------------------------------------------


def read_text(rel_path: str) -> str:
    path = ROOT / rel_path
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8", errors="ignore")


def strip_tags(raw: str) -> str:
    """去标签、去注释、反转义、合并空白。"""
    if not raw:
        return ""
    s = re.sub(r"<(script|style|svg)\b.*?</\1>", " ", raw, flags=re.S | re.I)
    s = re.sub(r"<!--.*?-->", " ", s, flags=re.S)
    s = re.sub(r"<[^>]+>", " ", s)
    s = unescape(s)
    s = s.replace("\u00a0", " ")
    return re.sub(r"\s+", " ", s).strip()


def to_number(text: str):
    """从 “930 万” / “98,000” / “¥8,200” / “1 万元/月” 中取数字。"""
    if not text:
        return None
    m = re.search(r"[\d,]+(?:\.\d+)?", text)
    if not m:
        return None
    try:
        return float(m.group(0).replace(",", ""))
    except ValueError:
        return None


def norm_url(url: str) -> str:
    """把 ../images/x.jpg 统一成 /images/x.jpg。"""
    if not url:
        return ""
    url = unescape(url).strip()
    while url.startswith("../"):
        url = url[3:]
    if url.startswith("./"):
        url = url[2:]
    if url and not url.startswith(("/", "http")):
        url = "/" + url
    return url


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def normalize_price(deal_type: str, price_text: str):
    """把 “930 万” / “1 万元/月” / “¥8,200” 统一成数值 + 单位。"""
    value = to_number(price_text)
    if value is None:
        return None, ""
    if deal_type == "rent":
        if "万" in price_text:
            value = round(value * 10000, 2)
        return value, "元/月"
    if "元/㎡" in price_text:
        return value, "元/㎡"
    return value, "万元"


# ----------------------------------------------------------------------------
# HTML 解析：列表页
# ----------------------------------------------------------------------------


def iter_blocks(html: str, start_marker: str):
    """按 <article ...> 逐个切块。"""
    pos = 0
    while True:
        start = html.find(start_marker, pos)
        if start < 0:
            return
        end = html.find("</article>", start)
        if end < 0:
            return
        yield html[start:end]
        pos = end + len("</article>")


HOUSE_TYPES = {
    "二手房": "sale",
    "新房": "new",
    "租房": "rent",
}


def parse_houses() -> list:
    html = read_text("houses/index.html")
    items = []
    for block in iter_blocks(html, '<article class="prop-card'):
        m = re.search(r'href="[^"]*/houses/([a-zA-Z0-9_-]+)(?:[/?#][^"]*)?"', block)
        if not m:
            continue
        hid = m.group(1)

        title = strip_tags((re.search(r'class="prop-title__link">(.*?)</a>', block, re.S) or [None, ""])[1])
        district = strip_tags(
            (re.search(r'<div class="prop-title">.*?</h3>\s*<span>(.*?)</span>', block, re.S) or [None, ""])[1]
        )

        metas = [strip_tags(x) for x in re.findall(r'<li>\s*<svg.*?</svg>\s*<span>(.*?)</span>', block, re.S)]
        layout = next((x for x in metas if "室" in x or "写字楼" in x or "商铺" in x), "")
        area_text = next((x for x in metas if "㎡" in x), "")

        price_m = re.search(r'<div class="prop-price">\s*<span>(.*?)</span>\s*<strong>(.*?)</strong>', block, re.S)
        price_label = strip_tags(price_m.group(1)) if price_m else ""
        price_text = strip_tags(price_m.group(2)) if price_m else ""

        status = strip_tags(
            (re.search(r'class="ui-status[^"]*prop-status"[^>]*>(.*?)</span>', block, re.S) or [None, ""])[1]
        )
        tags = [strip_tags(x) for x in re.findall(r'<ul class="prop-tags">\s*(.*?)\s*</ul>', block, re.S)[0].split("<li>")[1:]] \
            if re.search(r'<ul class="prop-tags">', block) else []
        tags = [t.split("</li>")[0].strip() for t in tags]
        tags = [strip_tags(t) for t in tags if t]

        updated = ((re.search(r"更新于\s*(?:<!-- -->)?\s*(\d{4}-\d{2}-\d{2})", block) or [None, ""])[1])

        cover = ""
        alt = ""
        img_m = re.search(r'<img[^>]*>', block, re.S)
        if img_m:
            tag = img_m.group(0)
            cover = norm_url((re.search(r'data-original-src="([^"]+)"', tag) or [None, ""])[1]
                             or (re.search(r'src="([^"]+)"', tag) or [None, ""])[1])
            alt = unescape((re.search(r'alt="([^"]*)"', tag) or [None, ""])[1])

        text_all = strip_tags(block)
        if price_label and "月租" in price_label:
            deal_type = "rent"
        elif "新房" in text_all:
            deal_type = "new"
        else:
            deal_type = "sale"

        items.append({
            "id": hid,
            "title": title,
            "district": district,
            "layout": layout,
            "rooms": int((re.search(r"(\d+)\s*室", layout) or [None, 0])[1]) if re.search(r"(\d+)\s*室", layout) else None,
            "area": to_number(area_text),
            "area_text": area_text,
            "deal_type": deal_type,
            "status": status,
            "price_label": price_label,
            "price_text": price_text,
            "price": normalize_price(deal_type, price_text)[0],
            "price_unit": normalize_price(deal_type, price_text)[1],
            "tags": tags,
            "updated": updated,
            "cover": cover,
            "cover_alt": alt,
            "url": "/houses/%s/" % hid,
        })
    return items


def parse_projects() -> list:
    html = read_text("projects/index.html")
    items = []
    for block in iter_blocks(html, '<article class="project-card'):
        m = re.search(r'href="[^"]*/projects/([a-zA-Z0-9_-]+)(?:[/?#][^"]*)?"', block)
        if not m:
            continue
        pid = m.group(1)

        title = strip_tags((re.search(r'<div class="project-card__title">\s*<h3>\s*<a[^>]*>(.*?)</a>', block, re.S) or [None, ""])[1])
        district = strip_tags(
            (re.search(r'<div class="project-card__title">.*?</h3>\s*<span>(.*?)</span>', block, re.S) or [None, ""])[1]
        )
        status = strip_tags(
            (re.search(r'class="project-status[^"]*"[^>]*>(.*?)</span>', block, re.S) or [None, ""])[1]
        )

        price_m = re.search(r'<div class="project-card__price">\s*<span>(.*?)</span>\s*<strong>(.*?)</strong>', block, re.S)
        price_label = strip_tags(price_m.group(1)) if price_m else ""
        price_raw = price_m.group(2) if price_m else ""
        price_unit = "元/㎡" if "元/㎡" in price_raw else ""
        price_text = strip_tags(price_raw)

        total_text = strip_tags((re.search(r'<p class="project-card__total">(.*?)</p>', block, re.S) or [None, ""])[1])
        metas = [strip_tags(x) for x in
                 re.findall(r'<li>\s*<svg.*?</svg>\s*<span>(.*?)</span>', block, re.S)]
        rooms_text = next((x for x in metas if "室" in x), "")
        area_text = next((x for x in metas if "㎡" in x), "")
        property_type = next((x for x in metas if x and x not in (rooms_text, area_text)), "")

        tags = [strip_tags(x) for x in
                re.findall(r'<li>(.*?)</li>', (re.search(r'<ul class="project-card__tags"[^>]*>(.*?)</ul>', block, re.S) or [None, ""])[1])]

        updated = ((re.search(r"更新于\s*(\d{4}-\d{2}-\d{2})", block) or [None, ""])[1])

        cover = ""
        alt = ""
        img_m = re.search(r'<img[^>]*>', block, re.S)
        if img_m:
            tag = img_m.group(0)
            cover = norm_url((re.search(r'data-original-src="([^"]+)"', tag) or [None, ""])[1]
                             or (re.search(r'src="([^"]+)"', tag) or [None, ""])[1])
            alt = unescape((re.search(r'alt="([^"]*)"', tag) or [None, ""])[1])

        items.append({
            "id": pid,
            "title": title,
            "district": district,
            "status": status,
            "price_label": price_label or "参考均价",
            "price_text": price_text,
            "price": to_number(price_text),
            "price_unit": price_unit,
            "total_text": total_text,
            "rooms_text": rooms_text,
            "area_text": area_text,
            "property_type": property_type,
            "tags": [t for t in tags if t],
            "updated": updated,
            "cover": cover,
            "cover_alt": alt,
            "url": "/projects/%s/" % pid,
        })
    return items


def parse_news() -> list:
    html = read_text("news/index.html")
    items = []
    for block in iter_blocks(html, '<article class="news-card'):
        m = re.search(r'href="[^"]*/news/([a-zA-Z0-9_-]+)(?:[/?#][^"]*)?"', block)
        if not m:
            continue
        nid = m.group(1)
        tm = re.search(r'<time class="news-card__time"[^>]*dateTime="([^"]+)"[^>]*>(.*?)</time>', block, re.S)

        tags = [strip_tags(x) for x in re.findall(r'<li class="news-card__tag">(.*?)</li>', block, re.S)]
        cover, alt = "", ""
        img_m = re.search(r'<img[^>]*>', block, re.S)
        if img_m:
            tag = img_m.group(0)
            cover = norm_url((re.search(r'data-original-src="([^"]+)"', tag) or [None, ""])[1]
                             or (re.search(r'src="([^"]+)"', tag) or [None, ""])[1])
            alt = unescape((re.search(r'alt="([^"]*)"', tag) or [None, ""])[1])

        items.append({
            "id": nid,
            "title": strip_tags((re.search(r'class="news-card__link">(.*?)</a>', block, re.S) or [None, ""])[1]),
            "subtitle": strip_tags((re.search(r'class="news-card__subtitle">(.*?)</p>', block, re.S) or [None, ""])[1]),
            "summary": strip_tags((re.search(r'class="news-card__summary">(.*?)</p>', block, re.S) or [None, ""])[1]),
            "category": strip_tags((re.search(r'class="news-card__category">(.*?)</span>', block, re.S) or [None, ""])[1]),
            "date": (tm.group(2).strip() if tm else ""),
            "datetime": (tm.group(1) if tm else ""),
            "tags": [t for t in tags if t],
            "cover": cover,
            "cover_alt": alt,
            "url": "/news/%s/" % nid,
        })
    return items


# ----------------------------------------------------------------------------
# HTML 解析：详情页
# ----------------------------------------------------------------------------


def page_title(rel_path: str) -> str:
    """取 <title>，去掉 “｜绘锦 HUIJIN” 之类的站点后缀。"""
    html = read_text(rel_path)
    m = re.search(r"<title>(.*?)</title>", html, re.S)
    if not m:
        return ""
    title = strip_tags(m.group(1))
    for sep in ("｜", "|", "—", "-"):
        if sep in title:
            title = title.split(sep)[0]
            break
    return title.strip()


def parse_detail_page(folder: str, item_id: str) -> dict:
    """房源 / 楼盘详情：摘要 + 资料表 + 标签 + 描述 + 图集。"""
    html = read_text("%s/%s/index.html" % (folder, item_id))
    if not html:
        return {}

    facts = []
    for label, value in re.findall(r'<div class="property-facts__row">\s*<dt>(.*?)</dt>\s*<dd>(.*?)</dd>', html, re.S):
        label, value = strip_tags(label), strip_tags(value)
        if label and value and not any(f["label"] == label for f in facts):
            facts.append({"label": label, "value": value})

    summary_price = strip_tags(
        (re.search(r'<div class="property-detail-summary__price">(.*?)</div>', html, re.S) or [None, ""])[1]
    )
    summary_facts = []
    sf = re.search(r'<ul class="property-detail-summary__facts">(.*?)</ul>', html, re.S)
    if sf:
        for label, value in re.findall(r'<li>\s*<span>(.*?)</span>\s*<strong>(.*?)</strong>\s*</li>', sf.group(1), re.S):
            summary_facts.append({"label": strip_tags(label), "value": strip_tags(value)})
    summary_status = strip_tags(
        (re.search(r'<div class="property-detail-summary__status">(.*?)</div>', html, re.S) or [None, ""])[1]
    )

    tags = [strip_tags(x) for x in
            re.findall(r'<li>(.*?)</li>', (re.search(r'<ul class="property-detail-tags"[^>]*>(.*?)</ul>', html, re.S) or [None, ""])[1])]

    description = strip_tags(
        (re.search(r'<p class="property-detail-description">(.*?)</p>', html, re.S) or [None, ""])[1]
    )
    address = strip_tags(
        (re.search(r'<p class="property-location__address">(.*?)</p>', html, re.S) or [None, ""])[1]
    )
    community_raw = (re.search(r'<p class="property-location__community">(.*?)</p>', html, re.S) or [None, ""])[1]
    community_link = (re.search(r'href="[^"]*/(communities/[a-zA-Z0-9_-]+)', community_raw) or [None, ""])[1]

    amenities = []
    for name, val in re.findall(r'<li>\s*(?:<svg\b.*?</svg>\s*)?<strong>(.*?)</strong>\s*<span>(.*?)</span>\s*</li>', html, re.S):
        amenities.append({"label": strip_tags(name), "value": strip_tags(val)})

    gallery, seen = [], set()
    for raw in re.findall(r'data-original-src="([^"]+)"', html):
        u = norm_url(raw)
        if not u or u.startswith(GALLERY_SKIP) or u in seen:
            continue
        seen.add(u)
        gallery.append(u)

    similar = []
    sim = re.search(r'<section class="property-similar".*?</section>', html, re.S)
    if sim:
        for m in re.finditer(r'href="\.\./\.\./(houses|projects)/([a-zA-Z0-9_-]+)/"', sim.group(0)):
            sid = m.group(2)
            if sid not in similar:
                similar.append(sid)

    hero_title = strip_tags((re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S) or [None, ""])[1]) \
        or page_title("%s/%s/index.html" % (folder, item_id))

    return {
        "title": hero_title,
        "summary": {"price": summary_price, "facts": summary_facts, "status": summary_status},
        "facts": facts,
        "tags": [t for t in tags if t],
        "description": description,
        "address": address,
        "community": {"name": strip_tags(community_raw), "url": norm_url(community_link) + "/" if community_link else ""},
        "amenities": amenities,
        "gallery": gallery,
        "similar_ids": similar,
    }


def parse_news_detail(item_id: str) -> dict:
    html = read_text("news/%s/index.html" % item_id)
    if not html:
        return {}
    body = (re.search(r'<div class="article-body">(.*?)</div>\s*<ul class="article-tags"', html, re.S) or [None, ""])[1]
    blocks = []
    for m in re.finditer(r"<(h2|h3|p|li|blockquote)\b[^>]*>(.*?)</\1>", body, re.S):
        tag, text = m.group(1), strip_tags(m.group(2))
        if not text:
            continue
        kind = {"h2": "heading", "h3": "subheading", "p": "paragraph", "li": "list-item", "blockquote": "quote"}[tag]
        blocks.append({"type": kind, "text": text})

    tags = [strip_tags(x) for x in re.findall(r'class="article-tags__item">(.*?)</li>', html, re.S)]
    tm = re.search(r'<time class="article-date"[^>]*dateTime="([^"]+)"', html)
    if not tm:
        tm = re.search(r'dateTime="([^"]+)"', html)

    return {
        "title": strip_tags((re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S) or [None, ""])[1])
        or page_title("news/%s/index.html" % item_id),
        "datetime": tm.group(1) if tm else "",
        "tags": [t for t in tags if t],
        "content": blocks,
        "related_ids": list(dict.fromkeys(re.findall(r'href="\.\./\.\./news/([a-zA-Z0-9_-]+)/"', html))),
    }


# ----------------------------------------------------------------------------
# 兜底：详情页存在、但列表页没有展示条目的情况
# ----------------------------------------------------------------------------


def _facts_map(detail: dict) -> dict:
    return {f["label"]: f["value"] for f in detail.get("facts", [])}


def fallback_house(hid: str) -> dict:
    detail = parse_detail_page("houses", hid)
    if not detail:
        return {}
    facts = _facts_map(detail)
    price = detail["summary"]["price"] or ""
    price_value, price_unit = normalize_price(
        "rent" if "月" in price else "sale", price)
    deal_type = "rent" if "月" in price and "元/" in price else (
        "new" if "新房" in facts.get("房源类型", "") else "sale")
    area_text = facts.get("建筑面积", "")
    return {
        "id": hid,
        "title": detail["title"],
        "district": facts.get("所在区域", ""),
        "layout": facts.get("户型", ""),
        "rooms": int((re.search(r"(\d+)\s*室", facts.get("户型", "")) or [None, 0])[1]) if re.search(r"(\d+)\s*室", facts.get("户型", "")) else None,
        "area": to_number(area_text),
        "area_text": area_text,
        "deal_type": deal_type,
        "status": facts.get("房源状态", ""),
        "price_label": "月租" if deal_type == "rent" else "总价",
        "price_text": price,
        "price": price_value,
        "price_unit": price_unit,
        "tags": detail.get("tags", []),
        "updated": facts.get("更新时间", ""),
        "cover": detail.get("gallery", [""])[0] if detail.get("gallery") else "",
        "cover_alt": "",
        "url": "/houses/%s/" % hid,
        "source": "detail-page",
    }


def fallback_project(pid: str) -> dict:
    detail = parse_detail_page("projects", pid)
    if not detail:
        return {}
    facts = _facts_map(detail)
    price = facts.get("参考均价") or detail["summary"]["price"] or ""
    return {
        "id": pid,
        "title": detail["title"],
        "district": facts.get("所在区域", facts.get("区域", "")),
        "status": facts.get("销售状态", detail["summary"]["status"]),
        "price_label": "参考均价",
        "price_text": price,
        "price": to_number(price),
        "price_unit": "元/㎡" if "元/㎡" in price else "",
        "total_text": facts.get("参考总价", ""),
        "rooms_text": facts.get("户型", ""),
        "area_text": facts.get("建筑面积", ""),
        "property_type": facts.get("物业类型", ""),
        "tags": detail.get("tags", []),
        "updated": facts.get("价格更新时间", facts.get("更新时间", "")),
        "cover": detail.get("gallery", [""])[0] if detail.get("gallery") else "",
        "cover_alt": "",
        "url": "/projects/%s/" % pid,
        "source": "detail-page",
    }


def fallback_news(nid: str) -> dict:
    detail = parse_news_detail(nid)
    if not detail:
        return {}
    return {
        "id": nid,
        "title": detail["title"] or page_title("news/%s/index.html" % nid),
        "subtitle": "",
        "summary": next((b["text"] for b in detail["content"] if b["type"] == "paragraph"), ""),
        "category": "",
        "date": (detail["datetime"] or "")[:10],
        "datetime": detail["datetime"],
        "tags": detail["tags"],
        "cover": "",
        "cover_alt": "",
        "url": "/news/%s/" % nid,
        "source": "detail-page",
    }


# ----------------------------------------------------------------------------
# 数据缓存（页面改了就自动重新解析）
# ----------------------------------------------------------------------------

_CACHE = {"ts": 0.0, "houses": [], "projects": [], "news": []}
_LOCK = threading.Lock()


def _source_mtime() -> float:
    files = ["houses/index.html", "projects/index.html", "news/index.html"]
    mt = 0.0
    for f in files:
        p = ROOT / f
        if p.exists():
            mt = max(mt, p.stat().st_mtime)
    return mt


def _scan_folder(folder: str, fallback) -> list:
    """列表页只展示部分条目时，扫描详情页目录补齐数据。"""
    base = ROOT / folder
    if not base.is_dir():
        return []
    items = []
    for child in sorted(base.iterdir()):
        if not child.is_dir() or not (child / "index.html").exists():
            continue
        item = fallback(child.name)
        if item:
            items.append(item)
    return items


def _merge(detailed: list, listed: list) -> list:
    known = {item["id"] for item in listed}
    return listed + [item for item in detailed if item["id"] not in known]


def dataset():
    mt = _source_mtime()
    with _LOCK:
        if _CACHE["ts"] != mt:
            _CACHE["houses"] = _merge(_scan_folder("houses", fallback_house), parse_houses())
            _CACHE["projects"] = _merge(_scan_folder("projects", fallback_project), parse_projects())
            _CACHE["news"] = _merge(_scan_folder("news", fallback_news), parse_news())
            _CACHE["ts"] = mt
        return _CACHE


# ----------------------------------------------------------------------------
# 查询逻辑
# ----------------------------------------------------------------------------


def _match(text: str, kw: str) -> bool:
    return kw in (text or "").lower()


def query_houses(params: dict) -> dict:
    items = list(dataset()["houses"])
    deal_type = (params.get("type") or "all").lower()
    district = params.get("district") or ""
    keyword = (params.get("keyword") or params.get("q") or "").strip().lower()
    status = params.get("status") or ""
    rooms = params.get("rooms")
    price_min, price_max = params.get("price_min"), params.get("price_max")
    area_min, area_max = params.get("area_min"), params.get("area_max")

    if deal_type not in ("all", ""):
        items = [i for i in items if i["deal_type"] == deal_type]
    if district:
        items = [i for i in items if district in i["district"]]
    if status:
        items = [i for i in items if status in i["status"]]
    if rooms:
        rooms = int(rooms)
        items = [i for i in items if (i["rooms"] or 0) >= rooms]
    if price_min not in (None, ""):
        items = [i for i in items if i["price"] is not None and i["price"] >= float(price_min)]
    if price_max not in (None, ""):
        items = [i for i in items if i["price"] is not None and i["price"] <= float(price_max)]
    if area_min not in (None, ""):
        items = [i for i in items if i["area"] is not None and i["area"] >= float(area_min)]
    if area_max not in (None, ""):
        items = [i for i in items if i["area"] is not None and i["area"] <= float(area_max)]
    if keyword:
        items = [i for i in items
                 if _match(i["title"], keyword) or _match(i["district"], keyword)
                 or _match(" ".join(i["tags"]), keyword) or _match(i["layout"], keyword)]

    sort = params.get("sort") or "default"
    if sort == "price-asc":
        items.sort(key=lambda i: i["price"] if i["price"] is not None else float("inf"))
    elif sort == "price-desc":
        items.sort(key=lambda i: i["price"] if i["price"] is not None else -1, reverse=True)
    elif sort == "area-desc":
        items.sort(key=lambda i: i["area"] or 0, reverse=True)
    elif sort == "updated-desc":
        items.sort(key=lambda i: i["updated"] or "", reverse=True)

    return paginate(items, params)


def query_projects(params: dict) -> dict:
    items = list(dataset()["projects"])
    district = params.get("district") or ""
    keyword = (params.get("keyword") or params.get("q") or "").strip().lower()
    status = params.get("status") or ""
    price_min, price_max = params.get("price_min"), params.get("price_max")

    if district:
        items = [i for i in items if district in i["district"]]
    if status:
        items = [i for i in items if status in i["status"]]
    if price_min not in (None, ""):
        items = [i for i in items if i["price"] is not None and i["price"] >= float(price_min)]
    if price_max not in (None, ""):
        items = [i for i in items if i["price"] is not None and i["price"] <= float(price_max)]
    if keyword:
        items = [i for i in items
                 if _match(i["title"], keyword) or _match(i["district"], keyword)
                 or _match(" ".join(i["tags"]), keyword) or _match(i["property_type"], keyword)]

    sort = params.get("sort") or "default"
    if sort == "price-asc":
        items.sort(key=lambda i: i["price"] if i["price"] is not None else float("inf"))
    elif sort == "price-desc":
        items.sort(key=lambda i: i["price"] if i["price"] is not None else -1, reverse=True)
    elif sort == "updated-desc":
        items.sort(key=lambda i: i["updated"] or "", reverse=True)

    return paginate(items, params)


def query_news(params: dict) -> dict:
    items = list(dataset()["news"])
    category = params.get("category") or ""
    keyword = (params.get("keyword") or params.get("q") or "").strip().lower()
    if category:
        items = [i for i in items if category in i["category"]]
    if keyword:
        items = [i for i in items
                 if _match(i["title"], keyword) or _match(i["summary"], keyword)
                 or _match(i["subtitle"], keyword) or _match(" ".join(i["tags"]), keyword)]
    items.sort(key=lambda i: i["datetime"] or i["date"] or "", reverse=True)
    return paginate(items, params)


def paginate(items: list, params: dict) -> dict:
    try:
        page = max(1, int(params.get("page") or 1))
    except ValueError:
        page = 1
    try:
        size = min(100, max(1, int(params.get("size") or 12)))
    except ValueError:
        size = 12
    total = len(items)
    start = (page - 1) * size
    return {
        "list": items[start:start + size],
        "page": page,
        "size": size,
        "total": total,
        "pages": (total + size - 1) // size if total else 0,
    }


def search_all(keyword: str, limit: int = 10) -> dict:
    kw = (keyword or "").strip().lower()
    if not kw:
        return {"houses": [], "projects": [], "news": []}
    ds = dataset()
    type_label = {"sale": "二手房", "new": "新房", "rent": "租房"}

    def match(item, fields):
        return any(kw in str(item.get(f) or "").lower() for f in fields)

    def house_hit(i):
        return (match(i, ("title", "district", "layout", "price_label"))
                or kw in type_label.get(i["deal_type"], "")
                or kw in " ".join(i["tags"]))

    return {
        "houses": [i for i in ds["houses"] if house_hit(i)][:limit],
        "projects": [i for i in ds["projects"] if match(i, ("title", "district", "property_type")) or kw in " ".join(i["tags"])][:limit],
        "news": [i for i in ds["news"] if match(i, ("title", "summary", "subtitle", "category")) or kw in " ".join(i["tags"])][:limit],
    }


def dicts() -> dict:
    ds = dataset()
    districts = sorted({i["district"] for i in ds["houses"] if i["district"]}
                       | {i["district"] for i in ds["projects"] if i["district"]})
    return {
        "house_types": [
            {"value": "all", "label": "全部"},
            {"value": "sale", "label": "二手房"},
            {"value": "new", "label": "新房"},
            {"value": "rent", "label": "租房"},
        ],
        "districts": districts,
        "house_status": sorted({i["status"] for i in ds["houses"] if i["status"]}),
        "project_status": sorted({i["status"] for i in ds["projects"] if i["status"]}),
        "news_categories": sorted({i["category"] for i in ds["news"] if i["category"]}),
        "news_tags": sorted({t for i in ds["news"] for t in i["tags"]}),
        "house_tags": sorted({t for i in ds["houses"] for t in i["tags"]}),
        "sorts": [
            {"value": "default", "label": "默认排序"},
            {"value": "price-asc", "label": "价格从低到高"},
            {"value": "price-desc", "label": "价格从高到低"},
            {"value": "area-desc", "label": "面积从大到小"},
            {"value": "updated-desc", "label": "最近更新"},
        ],
    }


# ----------------------------------------------------------------------------
# 数据库：预约看房 / 在线申请（与 app.py 表结构保持一致）
# ----------------------------------------------------------------------------

SCHEMA = """
CREATE TABLE IF NOT EXISTS book (
    id INTEGER NOT NULL PRIMARY KEY,
    name VARCHAR(50), phone VARCHAR(20), house VARCHAR(100),
    time VARCHAR(50), remark VARCHAR(200)
);
CREATE TABLE IF NOT EXISTS lead (
    id INTEGER NOT NULL PRIMARY KEY,
    biz_type VARCHAR(30), name VARCHAR(50), phone VARCHAR(20),
    area VARCHAR(80), budget VARCHAR(40), content VARCHAR(500), created VARCHAR(30)
);
"""


def db_conn():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def db_list_book(params: dict) -> list:
    with db_conn() as conn:
        rows = conn.execute("SELECT * FROM book ORDER BY id DESC").fetchall()
    return [dict(r) for r in rows]


def db_list_lead() -> list:
    with db_conn() as conn:
        rows = conn.execute("SELECT * FROM lead ORDER BY id DESC").fetchall()
    return [dict(r) for r in rows]


def db_add_book(data: dict):
    name = (data.get("name") or "").strip()
    phone = (data.get("phone") or "").strip()
    if not name or not phone:
        raise ValueError("姓名和手机号不能为空")
    with db_conn() as conn:
        cur = conn.execute(
            "INSERT INTO book (name, phone, house, time, remark) VALUES (?,?,?,?,?)",
            (name, phone, data.get("house", ""), data.get("time", ""), data.get("remark", "")),
        )
        return {"id": cur.lastrowid}


def db_add_lead(data: dict):
    name = (data.get("name") or "").strip()
    phone = (data.get("phone") or "").strip()
    if not name or not phone:
        raise ValueError("姓名和手机号不能为空")
    if not (phone.isdigit() and len(phone) == 11):
        raise ValueError("请输入 11 位手机号")
    with db_conn() as conn:
        cur = conn.execute(
            "INSERT INTO lead (biz_type, name, phone, area, budget, content, created) VALUES (?,?,?,?,?,?,?)",
            (data.get("type") or data.get("biz_type") or "购房咨询", name, phone,
             data.get("area", ""), data.get("budget", ""), data.get("content", ""), now_text()),
        )
        return {"id": cur.lastrowid}


def db_delete(table: str, rid: int):
    with db_conn() as conn:
        conn.execute("DELETE FROM %s WHERE id=?" % table, (rid,))


# ----------------------------------------------------------------------------
# HTTP 服务
# ----------------------------------------------------------------------------

MIME_OVERRIDE = {
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".webp": "image/webp",
    ".md": "text/markdown; charset=utf-8",
}


class Handler(BaseHTTPRequestHandler):
    server_version = "HuijinLocalAPI/1.0"
    protocol_version = "HTTP/1.1"

    # ---------- 输出 ----------
    def _send(self, status: int, body: bytes, ctype: str, extra=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def json(self, data, status=200, msg="ok", code=None):
        payload = {"code": code if code is not None else status, "msg": msg, "data": data}
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def error(self, status, msg):
        body = json.dumps({"code": status, "msg": msg, "data": None}, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    # ---------- 路由 ----------
    def do_OPTIONS(self):
        self._send(204, b"", "text/plain")

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        params = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        try:
            if path.startswith("/api/"):
                return self.route_api_get(path, params)
            return self.serve_static(path)
        except ValueError as exc:
            return self.error(400, str(exc))
        except Exception as exc:  # noqa: BLE001
            return self.error(500, "服务器内部错误：%s" % exc)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        try:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b""
            ctype = (self.headers.get("Content-Type") or "").lower()
            if "application/json" in ctype:
                data = json.loads(raw.decode("utf-8") or "{}")
            elif "form" in ctype:
                data = {k: v[0] for k, v in parse_qs(raw.decode("utf-8")).items()}
            else:
                try:
                    data = json.loads(raw.decode("utf-8") or "{}")
                except json.JSONDecodeError:
                    data = {k: v[0] for k, v in parse_qs(raw.decode("utf-8")).items()}
        except Exception:
            return self.error(400, "请求体解析失败，请传 JSON 或表单")

        try:
            if path in ("/api/book", "/api/submit", "/api/appointment"):
                return self.json(db_add_book(data), msg="预约提交成功，我们会尽快联系您")
            if path == "/api/lead":
                return self.json(db_add_lead(data), msg="提交成功，顾问会在 24 小时内联系您")
        except ValueError as exc:
            return self.error(400, str(exc))
        except Exception as exc:  # noqa: BLE001
            return self.error(500, "写入失败：%s" % exc)
        return self.error(404, "接口不存在：%s" % path)

    def do_DELETE(self):
        path = unquote(urlparse(self.path).path)
        m = re.fullmatch(r"/api/(book|lead)/(\d+)", path)
        if not m:
            return self.error(404, "接口不存在：%s" % path)
        db_delete("book" if m.group(1) == "book" else "lead", int(m.group(2)))
        return self.json({"id": int(m.group(2))}, msg="已删除")

    # ---------- API ----------
    def route_api_get(self, path, params):
        ds = dataset()

        if path in ("/api", "/api/"):
            return self.json({
                "name": "绘锦房产本地接口",
                "endpoints": [
                    "GET /api/health", "GET /api/dicts", "GET /api/home",
                    "GET /api/houses", "GET /api/houses/<id>",
                    "GET /api/projects", "GET /api/projects/<id>",
                    "GET /api/news", "GET /api/news/<id>",
                    "GET /api/search?q=", "GET /api/book", "POST /api/book",
                    "GET /api/lead", "POST /api/lead",
                    "DELETE /api/book/<id>", "DELETE /api/lead/<id>",
                ],
            })
        if path == "/api/health":
            return self.json({
                "status": "ok",
                "time": now_text(),
                "counts": {"houses": len(ds["houses"]), "projects": len(ds["projects"]), "news": len(ds["news"])},
                "database": str(DB_PATH),
                "root": str(ROOT),
            })
        if path == "/api/dicts":
            return self.json(dicts())
        if path == "/api/home":
            return self.json({
                "houses": dataset()["houses"][:4],
                "projects": dataset()["projects"][:4],
                "news": query_news({"size": "4"})["list"],
                "districts": dicts()["districts"],
            })
        if path == "/api/houses":
            res = query_houses(params)
            return self.json(res, msg="共 %d 条" % res["total"])
        m = re.fullmatch(r"/api/houses/([a-zA-Z0-9_-]+)", path)
        if m:
            base = next((i for i in ds["houses"] if i["id"] == m.group(1)), None)
            if not base:
                base = fallback_house(m.group(1))
            if not base:
                return self.error(404, "房源不存在：%s" % m.group(1))
            detail = parse_detail_page("houses", base["id"])
            return self.json({**base, "detail": detail})
        if path == "/api/projects":
            res = query_projects(params)
            return self.json(res, msg="共 %d 条" % res["total"])
        m = re.fullmatch(r"/api/projects/([a-zA-Z0-9_-]+)", path)
        if m:
            base = next((i for i in ds["projects"] if i["id"] == m.group(1)), None)
            if not base:
                base = fallback_project(m.group(1))
            if not base:
                return self.error(404, "楼盘不存在：%s" % m.group(1))
            detail = parse_detail_page("projects", base["id"])
            return self.json({**base, "detail": detail})
        if path == "/api/news":
            res = query_news(params)
            return self.json(res, msg="共 %d 条" % res["total"])
        m = re.fullmatch(r"/api/news/([a-zA-Z0-9_-]+)", path)
        if m:
            base = next((i for i in ds["news"] if i["id"] == m.group(1)), None)
            if not base:
                base = fallback_news(m.group(1))
            if not base:
                return self.error(404, "资讯不存在：%s" % m.group(1))
            return self.json({**base, "detail": parse_news_detail(base["id"])})
        if path == "/api/search":
            kw = params.get("q") or params.get("keyword") or ""
            limit = int(params.get("limit") or 10)
            return self.json({"keyword": kw, **search_all(kw, limit)})
        if path == "/api/book":
            return self.json({"list": db_list_book(params)})
        if path == "/api/lead":
            return self.json({"list": db_list_lead()})
        return self.error(404, "接口不存在：%s" % path)

    # ---------- 静态站点 ----------
    def serve_static(self, path):
        # 兼容 GitHub Pages 子路径：/Beijing-Huijin-Real-Estate-Brokerage-Co/xxx -> /xxx
        if path == SITE_PREFIX:
            path = "/"
        elif path.startswith(SITE_PREFIX + "/"):
            path = path[len(SITE_PREFIX):]
        if path in ("", "/"):
            path = "/index.html"
        target = (ROOT / path.lstrip("/")).resolve()
        try:
            target.relative_to(ROOT)
        except ValueError:
            return self.error(403, "禁止访问该路径")
        if target.is_dir():
            target = target / "index.html"
        if not target.exists() or not target.is_file():
            return self.error(404, "文件不存在：%s" % path)
        ctype = MIME_OVERRIDE.get(target.suffix.lower()) or mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        body = target.read_bytes()
        self._send(200, body, ctype)

    def log_message(self, fmt, *args):
        if os.environ.get("API_QUIET") == "1":
            return
        sys.stderr.write("[%s] %s\n" % (time.strftime("%H:%M:%S"), fmt % args))


def self_check():
    ds = dataset()
    print("房源 %d 条" % len(ds["houses"]))
    for i in ds["houses"][:3]:
        print("  -", i["id"], i["title"], i["district"], i["layout"], i["price_text"], i["deal_type"])
    print("楼盘 %d 条" % len(ds["projects"]))
    for i in ds["projects"][:3]:
        print("  -", i["id"], i["title"], i["price_text"], i["total_text"], i["area_text"])
    print("资讯 %d 条" % len(ds["news"]))
    for i in ds["news"][:3]:
        print("  -", i["id"], i["title"], i["date"], i["category"])
    print("区域：", dicts()["districts"])
    print("数据库：", DB_PATH, "存在" if DB_PATH.exists() else "待创建")


def main():
    ap = argparse.ArgumentParser(description="绘锦房产官网本地数据接口")
    ap.add_argument("--host", default="127.0.0.1", help="监听地址，局域网访问用 0.0.0.0")
    ap.add_argument("--port", type=int, default=5000, help="端口，默认 5000")
    ap.add_argument("--check", action="store_true", help="只输出数据自检结果，不启动服务")
    args = ap.parse_args()

    if args.check:
        self_check()
        return

    ds = dataset()
    print("=" * 58)
    print(" 绘锦房产 · 本地接口已启动")
    print(" 站点首页 : http://%s:%d/" % (args.host if args.host != "0.0.0.0" else "127.0.0.1", args.port))
    print(" 接口自检 : http://%s:%d/api/health" % (args.host if args.host != "0.0.0.0" else "127.0.0.1", args.port))
    print(" 房源列表 : http://%s:%d/api/houses?type=sale&size=6"
          % (args.host if args.host != "0.0.0.0" else "127.0.0.1", args.port))
    print(" 数据量   : 房源 %d / 楼盘 %d / 资讯 %d" % (len(ds["houses"]), len(ds["projects"]), len(ds["news"])))
    print(" 数据库   : %s" % DB_PATH)
    print(" 按 Ctrl + C 停止")
    print("=" * 58)

    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()