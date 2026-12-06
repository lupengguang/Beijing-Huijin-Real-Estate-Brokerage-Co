/* 绘锦官网 · 前后端桥接脚本
   依赖 assets/js/api.js。
   后端可用时：列表页数据改由 /api/* 提供，预约表单写入 instance/house.db；
   后端不可用时：什么也不做，页面保持原有静态内容（GitHub Pages 兜底）。 */
(function () {
  'use strict';

  var API = window.HuijinAPI;
  if (!API) return;

  var PREFIX = API.prefix;
  var apiReady = false;

  /* ---------- 工具 ---------- */
  function esc(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function siteUrl(path) {
    var url = API.url(path || '');
    return String(url).replace(/\/+$/, '');
  }

  function setText(selector, text) {
    var el = document.querySelector(selector);
    if (el) el.textContent = text;
  }

  function statusClass(status) {
    var map = {
      '在售': 'ui-status--available',
      '在租': 'ui-status--available',
      '待开盘': 'ui-status--available',
      '已预订': 'ui-status--reserved',
      '已成交': 'ui-status--sold',
      '已出租': 'ui-status--rented',
      '已下架': 'ui-status--offline'
    };
    return map[status] || 'ui-status--unknown';
  }

  /* ---------- 卡片模板 ---------- */
  function houseCard(h) {
    var url = siteUrl(h.url || ('/houses/' + h.id));
    var cover = h.cover || PREFIX + '/images/prop-1.webp';
    var tags = (h.tags || []).map(function (t) { return '<li>' + esc(t) + '</li>'; }).join('');
    var meta = '';
    if (h.layout) {
      meta += '<li><svg class="ico" aria-hidden="true"><use href="#i-bed"></use></svg><span>' + esc(h.layout) + '</span></li>';
    }
    if (h.area_text) {
      meta += '<li><svg class="ico" aria-hidden="true"><use href="#i-area"></use></svg><span>' + esc(h.area_text) + '</span></li>';
    }
    return '<article class="prop-card prop-card--listing" data-api-card="1">' +
        '<figure class="prop-media">' +
          '<a href="' + esc(url) + '" class="prop-media__link" aria-label="查看' + esc(h.title) + '详情">' +
            '<img alt="' + esc(h.cover_alt || h.title) + '" data-original-src="' + esc(cover) + '" src="' + esc(cover) + '" loading="lazy" decoding="async">' +
          '</a>' +
          '<span class="ui-status ' + statusClass(h.status) + ' prop-status" aria-label="房源状态：' + esc(h.status) + '">' + esc(h.status) + '</span>' +
          '<span class="shine"></span>' +
        '</figure>' +
        '<div class="prop-info">' +
          '<div class="prop-title"><h3><a href="' + esc(url) + '" class="prop-title__link">' + esc(h.title) + '</a></h3><span>' + esc(h.district) + '</span></div>' +
          '<ul class="prop-meta">' + meta + '</ul>' +
          '<div class="prop-foot">' +
            '<div class="prop-price"><span>' + esc(h.price_label) + '</span><strong>' + esc(h.price_text) + '</strong></div>' +
            '<a href="' + esc(url) + '" class="prop-more">查看详情 <svg class="ico" aria-hidden="true"><use href="#i-arrow-up"></use></svg></a>' +
          '</div>' +
          (tags ? '<ul class="prop-tags">' + tags + '</ul>' : '') +
          '<p class="prop-updated">更新于 ' + esc(h.updated || '—') + '</p>' +
        '</div>' +
      '</article>';
  }

  function projectCard(p) {
    var url = siteUrl(p.url || ('/projects/' + p.id));
    var cover = p.cover || PREFIX + '/images/prop-1.webp';
    var meta = '';
    if (p.rooms_text) meta += '<li><svg class="ico" aria-hidden="true"><use href="#i-bed"></use></svg><span>' + esc(p.rooms_text) + '</span></li>';
    if (p.area_text) meta += '<li><svg class="ico" aria-hidden="true"><use href="#i-area"></use></svg><span>' + esc(p.area_text) + '</span></li>';
    if (p.property_type) meta += '<li><svg class="ico" aria-hidden="true"><use href="#i-house"></use></svg><span>' + esc(p.property_type) + '</span></li>';
    var tags = (p.tags || []).map(function (t) { return '<li>' + esc(t) + '</li>'; }).join('');
    return '<article class="project-card" data-api-card="1">' +
        '<figure class="project-card__media">' +
          '<a href="' + esc(url) + '" class="project-card__media-link" aria-label="查看' + esc(p.title) + '详情">' +
            '<img alt="' + esc(p.cover_alt || p.title) + '" data-original-src="' + esc(cover) + '" src="' + esc(cover) + '" loading="lazy" decoding="async">' +
          '</a>' +
          '<span class="project-status project-card__status" data-tone="on-sale">' + esc(p.status) + '</span>' +
        '</figure>' +
        '<div class="project-card__body">' +
          '<div class="project-card__title"><h3><a href="' + esc(url) + '">' + esc(p.title) + '</a></h3><span>' + esc(p.district) + '</span></div>' +
          '<div class="project-card__price"><span>' + esc(p.price_label || '参考均价') + '</span><strong>' + esc(p.price_text) + '</strong></div>' +
          (p.total_text ? '<p class="project-card__total">' + esc(p.total_text) + '</p>' : '') +
          (meta ? '<ul class="project-card__meta">' + meta + '</ul>' : '') +
          (tags ? '<ul class="project-card__tags">' + tags + '</ul>' : '') +
          '<div class="project-card__foot"><span>更新于 ' + esc(p.updated || '—') + '</span>' +
            '<a class="project-card__more" href="' + esc(url) + '">查看楼盘 <svg class="ico" aria-hidden="true"><use href="#i-arrow-up"></use></svg></a>' +
          '</div>' +
        '</div>' +
      '</article>';
  }

  function newsCard(n) {
    var url = siteUrl(n.url || ('/news/' + n.id));
    var cover = n.cover || PREFIX + '/images/blog-1.webp';
    var tags = (n.tags || []).map(function (t) { return '<li class="news-card__tag">' + esc(t) + '</li>'; }).join('');
    return '<article class="news-card" data-api-card="1">' +
        '<div class="news-card__media">' +
          '<img alt="' + esc(n.cover_alt || n.title) + '" data-original-src="' + esc(cover) + '" src="' + esc(cover) + '" loading="lazy" decoding="async" class="news-card__image">' +
          (n.category ? '<span class="news-card__category">' + esc(n.category) + '</span>' : '') +
        '</div>' +
        '<div class="news-card__body">' +
          '<h3 class="news-card__title"><a class="news-card__link" href="' + esc(url) + '">' + esc(n.title) + '</a></h3>' +
          (n.subtitle ? '<p class="news-card__subtitle">' + esc(n.subtitle) + '</p>' : '') +
          (n.summary ? '<p class="news-card__summary">' + esc(n.summary) + '</p>' : '') +
          '<div class="news-card__meta"><time class="news-card__time" datetime="' + esc(n.datetime || '') + '">' + esc(n.date) + '</time>' +
            (tags ? '<ul class="news-card__tags">' + tags + '</ul>' : '') +
          '</div>' +
          '<a class="news-card__more" href="' + esc(url) + '">阅读全文<span aria-hidden="true">→</span></a>' +
        '</div>' +
      '</article>';
  }

  /* ---------- 列表页 ---------- */
  function renderHouses() {
    API.get('/houses', { size: 100 }).then(function (data) {
      var grid = document.querySelector('.houses-grid');
      if (!grid || !data || !data.list) return;
      var extra = grid.querySelector('[data-listing-id]');
      grid.innerHTML = data.list.map(houseCard).join('');
      if (extra) grid.appendChild(extra);
      var count = document.querySelector('.houses-count strong');
      if (count) count.textContent = String(data.list.length + (extra ? 1 : 0));
    }).catch(function () {});
  }

  function renderProjects() {
    API.get('/projects', { size: 100 }).then(function (data) {
      var grid = document.querySelector('.projects-grid');
      if (!grid || !data || !data.list) return;
      grid.innerHTML = data.list.map(projectCard).join('');
      setText('.houses-count strong', String(data.total || data.list.length));
    }).catch(function () {});
  }

  function renderNews() {
    API.get('/news', { size: 100 }).then(function (data) {
      var grid = document.querySelector('.news-grid');
      if (!grid || !data || !data.list) return;
      grid.innerHTML = data.list.map(newsCard).join('');
      setText('.news-toolbar__count strong', String(data.total || data.list.length));
    }).catch(function () {});
  }

  /* ---------- 搜索页 ---------- */
  function renderSearch() {
    var params = new URLSearchParams(location.search);
    var keyword = (params.get('q') || '').trim();
    if (!keyword) return;
    API.get('/search', { q: keyword, limit: 20 }).then(function (data) {
      var box = document.querySelector('.search-results');
      if (!box || !data) return;
      var houses = data.houses || [];
      var projects = data.projects || [];
      var news = data.news || [];
      var total = houses.length + projects.length + news.length;
      var html = '<div class="search-toolbar"><p class="search-toolbar__count" role="status">' +
        (total ? '共 ' + total + ' 条与“' + esc(keyword) + '”相关的结果' : '没有找到与“' + esc(keyword) + '”相关的结果') +
        '</p></div>';
      if (houses.length) html += '<h3 class="eyebrow">房源</h3><div class="houses-grid">' + houses.map(houseCard).join('') + '</div>';
      if (projects.length) html += '<h3 class="eyebrow">楼盘</h3><div class="projects-grid">' + projects.map(projectCard).join('') + '</div>';
      if (news.length) html += '<h3 class="eyebrow">资讯</h3><div class="news-grid">' + news.map(newsCard).join('') + '</div>';
      box.innerHTML = html;
    }).catch(function () {});
  }

  /* ---------- 表单：写入本地接口 ---------- */
  function activeLeadType() {
    var label = document.querySelector('.lead-type-tab.is-active .lead-type-tab__label');
    return (label && label.textContent.trim()) || '通用咨询';
  }

  function leadNote(text, isError) {
    var note = document.querySelector('.lead-submit__note');
    if (!note) return;
    note.textContent = text;
    note.style.color = isError ? '#b42318' : '';
  }

  function submitLead(form) {
    var nameEl = form.querySelector('[name="name"]');
    var phoneEl = form.querySelector('[name="phone"]');
    var noteEl = form.querySelector('[name="note"]');
    var dateEl = form.querySelector('[name="visitDate"]');
    var slotEl = form.querySelector('[name="visitTimeSlot"]');
    var name = nameEl ? nameEl.value.trim() : '';
    var phone = phoneEl ? phoneEl.value.trim() : '';
    var content = noteEl ? noteEl.value.trim() : '';
    if (dateEl && dateEl.value) {
      var slotText = slotEl && slotEl.options && slotEl.selectedIndex > 0 ? slotEl.options[slotEl.selectedIndex].text : '';
      content = ('意向看房：' + dateEl.value + (slotText ? ' ' + slotText : '') + '。' + content).trim();
    }
    var button = form.querySelector('button[type="submit"]');
    leadNote('正在提交…', false);
    if (button) button.disabled = true;
    API.post('/lead', {
      type: activeLeadType(),
      name: name,
      phone: phone,
      content: content
    }).then(function () {
      leadNote('提交成功，顾问会在 24 小时内联系您。', false);
      form.reset();
    }).catch(function (err) {
      leadNote('提交失败：' + (err && err.message ? err.message : '请稍后重试'), true);
    }).then(function () {
      if (button) button.disabled = false;
    });
  }

  function submitBooking(form) {
    var get = function (name) {
      var el = form.querySelector('[name="' + name + '"]');
      return el ? el.value.trim() : '';
    };
    var name = get('name');
    var phone = get('phone');
    if (!name || !phone) return;
    API.post('/book', {
      name: name,
      phone: phone,
      house: get('intent'),
      time: '',
      remark: get('note')
    }).catch(function () {});
  }

  document.addEventListener('submit', function (event) {
    if (!apiReady) return;
    var form = event.target;
    if (!form || !form.classList) return;

    // 预约、咨询与委托页：接管提交，避免“接口未接入”的旧提示
    if (form.id === 'lead-form-panel') {
      if (!form.checkValidity()) return;
      event.preventDefault();
      event.stopPropagation();
      submitLead(form);
      return;
    }

    // 全站预约弹窗：保留原有成功提示，同时写入接口
    if (form.classList.contains('booking-form') && !form.classList.contains('auth-form')) {
      submitBooking(form);
    }
  }, true);

  /* ---------- 文案：告知已接入本地接口 ---------- */
  function updateCopy() {
    var bookingTip = document.querySelector('.booking-view .booking-head p:last-child');
    if (bookingTip && /不会提交|仅做表单校验/.test(bookingTip.textContent)) {
      bookingTip.textContent = '提交后将同步至本地数据接口（instance/house.db），顾问会通过你填写的手机号与你联系。';
    }
    var banner = document.querySelector('.apply-banner--unavailable');
    if (banner) {
      banner.textContent = '已接入本地数据接口：提交后将写入 instance/house.db（本地演示环境）。';
      banner.classList.remove('apply-banner--unavailable');
    }
    var notice = document.querySelector('.apply-hero__notice');
    if (notice) notice.textContent = '已接入本地留资接口：提交后由顾问电话确认，具体安排以电话沟通为准。';
  }

  /* ---------- 启动 ---------- */
  function boot() {
    updateCopy();
    var path = location.pathname.replace(/\/+$/, '');
    if (/\/houses(\/index\.html)?$/.test(path)) renderHouses();
    else if (/\/projects(\/index\.html)?$/.test(path)) renderProjects();
    else if (/\/news(\/index\.html)?$/.test(path)) renderNews();
    else if (/\/search(\/index\.html)?$/.test(path)) renderSearch();
  }

  API.ready().then(function (ok) {
    apiReady = ok;
    if (!ok) return;
    // 等待 React 水合完成后再改 DOM，避免 hydration mismatch
    var run = function () { setTimeout(boot, 600); };
    if (document.readyState === 'complete') run();
    else window.addEventListener('load', run, { once: true });
  });
})();
