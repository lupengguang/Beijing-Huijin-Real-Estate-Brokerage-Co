/* 绘锦官网 · 接口适配层
   后端：api_server.py（Python 标准库，同源 /api）
   规则：
   1. 默认走同源 /api，可用 window.HUIJIN_API_BASE 覆盖（例如 http://127.0.0.1:5000/api）；
   2. 后端不可用时（例如 GitHub Pages 纯静态环境）静默失败，页面保留原有静态内容；
   3. 所有请求带超时，避免静态环境下长时间挂起。 */
(function () {
  'use strict';

  var PREFIX = '/Beijing-Huijin-Real-Estate-Brokerage-Co';
  var BASE = String(window.HUIJIN_API_BASE || '/api').replace(/\/+$/, '');
  var CACHE_KEY = 'hj-api-availability';

  function request(path, opts) {
    opts = opts || {};
    var controller = typeof AbortController !== 'undefined' ? new AbortController() : null;
    var timer = setTimeout(function () {
      if (controller) controller.abort();
    }, opts.timeout || 4000);

    var init = {
      method: opts.method || 'GET',
      headers: {},
      signal: controller ? controller.signal : undefined
    };
    if (opts.body !== undefined) {
      init.headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(opts.body);
    }

    return fetch(BASE + path, init).then(function (res) {
      clearTimeout(timer);
      return res.json().catch(function () { return null; }).then(function (json) {
        if (!res.ok || !json || json.code !== 200) {
          throw new Error((json && json.msg) || ('HTTP ' + res.status));
        }
        return json.data;
      });
    }, function (err) {
      clearTimeout(timer);
      throw err;
    });
  }

  var readyPromise = null;
  function available() {
    if (readyPromise) return readyPromise;

    // 静态环境下避免每次翻页都探测一次
    try {
      var cached = sessionStorage.getItem(CACHE_KEY);
      if (cached) {
        var hit = JSON.parse(cached);
        if (Date.now() - hit.ts < 5 * 60 * 1000) {
          readyPromise = Promise.resolve(!!hit.ok);
          return readyPromise;
        }
      }
    } catch (err) {}

    readyPromise = request('/health', { timeout: 2500 })
      .then(function (data) {
        var ok = !!(data && data.status === 'ok');
        cache(ok);
        return ok;
      })
      .catch(function () {
        cache(false);
        return false;
      });
    return readyPromise;
  }

  function cache(ok) {
    try {
      sessionStorage.setItem(CACHE_KEY, JSON.stringify({ ok: ok, ts: Date.now() }));
    } catch (err) {}
  }

  /* 后端返回的站内路径统一补上 GitHub Pages 子路径前缀 */
  function withPrefix(url) {
    if (!url) return '';
    if (/^(https?:)?\/\//.test(url) || url.indexOf(PREFIX + '/') === 0) return url;
    return PREFIX + (url.charAt(0) === '/' ? url : '/' + url);
  }

  window.HuijinAPI = {
    base: BASE,
    prefix: PREFIX,
    ready: available,
    url: withPrefix,
    get: function (path, params) {
      var qs = '';
      if (params) {
        qs = Object.keys(params).filter(function (key) {
          var value = params[key];
          return value !== undefined && value !== null && value !== '';
        }).map(function (key) {
          return encodeURIComponent(key) + '=' + encodeURIComponent(params[key]);
        }).join('&');
        qs = qs ? '?' + qs : '';
      }
      return request(path + qs);
    },
    post: function (path, body) {
      return request(path, { method: 'POST', body: body || {} });
    }
  };
})();
