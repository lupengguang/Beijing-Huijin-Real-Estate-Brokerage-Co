/* 页脚「精选房源」五类入口：点击提示「敬请期待」，不跳转 */
(function () {
  'use strict';

  var BLOCKS = {
    '精选房源': ['独栋别墅', '城市公寓', '商业物业', '庄园宅邸', '海景住宅'],
    '快速链接': ['品牌战略', '房贷试算', '税费试算', '开发者团队'],
    '支持': ['房源委托', '我要卖房', '投诉建议', '加入绘锦']
  };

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

  /* 在页脚「快速链接」列末尾补上「开发者团队」入口。
     必须在 React 水合完成后写入，直接改静态快照会导致水合不一致（React #418）。 */
  function addTeamLink() {
    var nav = document.querySelector('nav.footer-col[aria-label="快速链接"]');
    if (!nav) return;
    var exists = false;
    Array.prototype.forEach.call(nav.querySelectorAll('a'), function (a) {
      if (a.textContent.trim() === '开发者团队') exists = true;
    });
    if (exists) return;
    var a = document.createElement('a');
    a.href = '#developers';
    a.textContent = '开发者团队';
    nav.appendChild(a);
  }

  document.addEventListener('click', function (e) {
    var a = e.target.closest && e.target.closest('nav.footer-col a');
    if (!a) return;
    var nav = a.closest('nav.footer-col');
    if (!nav) return;
    var labels = BLOCKS[nav.getAttribute('aria-label') || ''];
    if (!labels) return;
    if (labels.indexOf(a.textContent.trim()) < 0) return;
    e.preventDefault();
    e.stopPropagation();
    show();
  }, true);

  function start() {
    setTimeout(addTeamLink, 600);
  }

  if (document.readyState === 'complete') start();
  else window.addEventListener('load', start, { once: true });
})();
