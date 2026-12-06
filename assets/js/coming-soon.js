/* 页脚 + 首页房源卡片：未开放入口统一弹出「敬请期待」 */
(function () {
  'use strict';

  var PREFIX = '/Beijing-Huijin-Real-Estate-Brokerage-Co';

  /* 需要拦截弹「敬请期待」的页脚链接（精确匹配文本） */
  var BLOCKS = {
    '精选房源': ['独栋别墅', '城市公寓', '商业物业', '庄园宅邸', '海景住宅'],
    '快速链接': ['品牌战略', '房贷试算', '税费试算'],
    '支持': ['工单支持', '在线顾问']
  };

  /* 首页 coming-soon 房源卡片上的链接也弹出「敬请期待」 */
  function ensureToast() {
    var el = document.getElementById('comingSoonToast');
    if (el) return el;

    var style = document.createElement('style');
    style.textContent =
      '.cs-toast{position:fixed;left:50%;bottom:96px;transform:translate(-50%,12px);' +
      'padding:12px 22px;border-radius:999px;font-size:13px;letter-spacing:.08em;color:#F6F1E7;' +
      'background:rgba(28,20,17,.92);border:1px solid rgba(255,255,255,.14);' +
      'box-shadow:0 20px 44px -20px rgba(0,0,0,.55);backdrop-filter:blur(10px);' +
      'opacity:0;pointer-events:none;transition:opacity .28s ease,transform .28s ease;z-index:9999}' +
      '.cs-toast.is-show{opacity:1;transform:translate(-50%,0)}' +
      '@media (prefers-reduced-motion:reduce){.cs-toast{transition:none}}';
    document.head.appendChild(style);

    el = document.createElement('div');
    el.id = 'comingSoonToast';
    el.className = 'cs-toast';
    el.setAttribute('role', 'status');
    el.setAttribute('aria-live', 'polite');
    document.body.appendChild(el);
    return el;
  }

  function show() {
    var el = ensureToast();
    el.textContent = '敬请期待';
    el.classList.add('is-show');
    clearTimeout(el._timer);
    el._timer = setTimeout(function () {
      el.classList.remove('is-show');
    }, 1800);
  }

  /* 在页脚「快速链接」列末尾补上「开发者团队」入口（React 水合完成后写入） */
  function addTeamLink() {
    var nav = document.querySelector('nav.footer-col[aria-label="快速链接"]');
    if (!nav) return;
    var exists = false;
    Array.prototype.forEach.call(nav.querySelectorAll('a'), function (a) {
      if (a.textContent.trim() === '开发者团队') exists = true;
    });
    if (exists) return;
    var a = document.createElement('a');
    a.href = PREFIX + '/developers.html';
    a.textContent = '开发者团队';
    nav.appendChild(a);
  }

  /* 改造页脚「支持」列为图二那样的 5 项：
     帮助中心 → help.html
     常见问题 → help.html#faq
     联系我们 → contact
     工单支持 → 敬请期待
     在线顾问 → 敬请期待 */
  function rebuildSupportCol() {
    var nav = document.querySelector('nav.footer-col[aria-label="支持"]');
    if (!nav || nav.dataset.rebuilt === '1') return;

    /* 清空现有链接（保留 <h4>） */
    Array.prototype.forEach.call(nav.querySelectorAll('a'), function (a) {
      a.remove();
    });

    var realItems = [
      { label: '帮助中心',   href: PREFIX + '/help.html' },
      { label: '常见问题',   href: PREFIX + '/help.html#faq' },
      { label: '联系我们',   href: PREFIX + '/contact' }
    ];
    var soonItems = [
      { label: '工单支持',   comingSoon: true },
      { label: '在线顾问',   comingSoon: true }
    ];

    realItems.concat(soonItems).forEach(function (it) {
      var a = document.createElement('a');
      a.textContent = it.label;
      if (it.comingSoon) {
        a.href = '#';
        a.setAttribute('data-coming-soon', 'true');
      } else {
        a.href = it.href;
      }
      nav.appendChild(a);
    });

    nav.dataset.rebuilt = '1';
  }

  /* 总点击拦截：页脚链接 + 首页 coming-soon 房源卡片 + 页脚 coming-soon 入口 */
  document.addEventListener('click', function (e) {
    var a = e.target.closest && e.target.closest('a');
    if (!a) return;

    /* 1. 首页 coming-soon 房源卡片的链接 */
    if (a.getAttribute('data-coming-soon') === 'true' ||
        (a.closest && a.closest('[data-coming-soon="true"]'))) {
      e.preventDefault();
      e.stopPropagation();
      show();
      return;
    }

    /* 2. 页脚 BLOCKS 里列出的链接 */
    var nav = a.closest && a.closest('nav.footer-col');
    if (nav) {
      var labels = BLOCKS[nav.getAttribute('aria-label') || ''];
      if (labels && labels.indexOf(a.textContent.trim()) >= 0) {
        e.preventDefault();
        e.stopPropagation();
        show();
        return;
      }
    }
  }, true);

  function start() {
    setTimeout(function () {
      addTeamLink();
      rebuildSupportCol();
    }, 600);
  }

  if (document.readyState === 'complete') start();
  else window.addEventListener('load', start, { once: true });
})();
