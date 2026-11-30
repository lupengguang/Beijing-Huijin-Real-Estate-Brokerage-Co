/* 首页「探索区域」六区卡片：把海外城市卡替换为北京六区指南入口
   说明：首页由 Next 静态导出并带 RSC 水合，直接改静态 HTML 可能被水合覆盖，
   因此沿用 home-six.js 的做法——加载完成后整段替换 section.cities。 */
(() => {
  'use strict';

  const PREFIX = '/Beijing-Huijin-Real-Estate-Brokerage-Co';

  const DISTRICTS = [
    { name: '石景山区', short: '西部山水 · 改善', href: PREFIX + '/district-shijingshan.html', img: PREFIX + '/images/shijingshan-hero.jpg' },
    { name: '朝阳区', short: '商务核心 · 租赁', href: PREFIX + '/district-chaoyang.html', img: PREFIX + '/images/chaoyang-hero.jpg' },
    { name: '丰台区', short: '南城改善 · 性价比', href: PREFIX + '/district-fengtai.html', img: PREFIX + '/images/fengtai-hero.jpg' },
    { name: '海淀区', short: '教育产业 · 稀缺', href: PREFIX + '/district-haidian.html', img: PREFIX + '/images/haidian-hero.jpg' },
    { name: '门头沟区', short: '生态低密 · 山居', href: PREFIX + '/district-mentougou.html', img: PREFIX + '/images/mentougou-hero.jpg' },
    { name: '大兴区', short: '临空产业 · 刚改', href: PREFIX + '/district-daxing.html', img: PREFIX + '/images/daxing-hero.jpg' }
  ];

  const cardHtml = (d) => `
        <article class="city-card" data-cursor="drag">
          <img alt="${d.name}区域景观" data-original-src="${d.img}" loading="lazy" width="900" height="1200" decoding="async" src="${d.img}">
          <div class="city-shade"></div>
          <div class="city-info">
            <span class="city-count">${d.short}</span>
            <h3>${d.name}</h3>
            <a href="${d.href}" class="city-link" aria-label="查看${d.name}区域指南">
              <svg class="ico" aria-hidden="true"><use href="#i-arrow-up"></use></svg>
            </a>
          </div>
        </article>`;

  const sectionHtml = `
      <div class="container">
        <div class="cities-head">
          <div>
            <p class="eyebrow" data-reveal="true">探索区域</p>
            <h2 class="display" data-reveal="true" data-delay="80">发现值得安家的北京区域</h2>
            <p class="cities-note" data-reveal="true" data-delay="140">从长安街西延到东部 CBD，从西山脚下到南城新城，我们为你在北京六大城区梳理地段、风景、楼盘与市场。</p>
          </div>
          <div class="slider-nav" data-reveal="true" data-delay="200">
            <button class="slider-btn" type="button" aria-label="上一个区域" data-city-prev><svg class="ico" aria-hidden="true"><use href="#i-chev-l"></use></svg></button>
            <button class="slider-btn" type="button" aria-label="下一个区域" data-city-next><svg class="ico" aria-hidden="true"><use href="#i-chev-r"></use></svg></button>
          </div>
        </div>
        <div class="city-track" id="cityTrack" tabindex="0" aria-label="区域指南轮播">${DISTRICTS.map(cardHtml).join('')}</div>
        <div class="city-controls">
          <button class="slider-btn" type="button" aria-label="向左滑动区域卡片" data-city-prev><svg class="ico" aria-hidden="true"><use href="#i-chev-l"></use></svg></button>
          <button class="slider-btn" type="button" aria-label="向右滑动区域卡片" data-city-next><svg class="ico" aria-hidden="true"><use href="#i-chev-r"></use></svg></button>
        </div>
      </div>`;

  const bindSlider = (section) => {
    const track = section.querySelector('#cityTrack');
    if (!track) return;
    const step = () => Math.max(260, Math.min(track.clientWidth * 0.8, 560));
    const prevs = section.querySelectorAll('[data-city-prev]');
    const nexts = section.querySelectorAll('[data-city-next]');
    prevs.forEach((btn) => btn.addEventListener('click', () => track.scrollBy({ left: -step(), behavior: 'smooth' })));
    nexts.forEach((btn) => btn.addEventListener('click', () => track.scrollBy({ left: step(), behavior: 'smooth' })));

    // 到两端时禁用对应按钮
    const syncButtons = () => {
      const max = track.scrollWidth - track.clientWidth;
      prevs.forEach((btn) => { btn.disabled = track.scrollLeft <= 2; });
      nexts.forEach((btn) => { btn.disabled = track.scrollLeft >= max - 2; });
    };
    track.addEventListener('scroll', syncButtons, { passive: true });
    window.addEventListener('resize', syncButtons);
    setTimeout(syncButtons, 500);
    syncButtons();

    // 桌面端拖拽横向滚动
    let dragging = false, startX = 0, startLeft = 0;
    track.addEventListener('pointerdown', (e) => {
      dragging = true;
      startX = e.clientX;
      startLeft = track.scrollLeft;
    });
    track.addEventListener('pointermove', (e) => {
      if (!dragging) return;
      track.scrollLeft = startLeft - (e.clientX - startX);
    });
    ['pointerup', 'pointercancel', 'pointerleave'].forEach((ev) =>
      track.addEventListener(ev, () => { dragging = false; })
    );
  };

  const ensureStyle = () => {
    if (document.getElementById('district-cards-extra-style')) return;
    const style = document.createElement('style');
    style.id = 'district-cards-extra-style';
    style.textContent =
      '.cities .city-controls{display:flex;align-items:center;justify-content:center;gap:12px;margin-top:26px}' +
      '.cities .city-controls .slider-btn{flex:none}' +
      '@media (max-width:640px){.cities .city-controls{margin-top:18px;gap:10px}}';
    document.head.appendChild(style);
  };

  const replaceSection = () => {
    const old = document.querySelector('section.cities#cities');
    if (!old || old.dataset.districts === 'done') return;
    ensureStyle();
    const section = document.createElement('section');
    section.className = 'section cities';
    section.id = 'cities';
    section.dataset.districts = 'done';
    section.innerHTML = sectionHtml;
    old.replaceWith(section);
    bindSlider(section);
  };

  const start = () => setTimeout(replaceSection, 600);
  if (document.readyState === 'complete') start();
  else window.addEventListener('load', start, { once: true });
  // 兜底：若水合发生在首次替换之后，再确认一次
  window.addEventListener('load', () => setTimeout(replaceSection, 1600), { once: true });
})();
