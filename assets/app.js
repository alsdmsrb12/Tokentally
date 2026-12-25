/* TokenTally — UI controller. All calculations happen in the browser. */
(function () {
  'use strict';

  var DATA = window.TOKENTALLY_DATA;
  var Calc = window.TokenTallyCalc;
  if (!DATA || !Calc) return;

  var LOCALE = (document.documentElement.lang || 'en').toLowerCase();
  var TAG = { en: 'en-US', ja: 'ja-JP', ko: 'ko-KR' }[LOCALE] || 'en-US';
  var DEFAULT_CURRENCY = { en: 'USD', ja: 'JPY', ko: 'KRW' }[LOCALE] || 'USD';
  var STORAGE_KEY = 'tokentally.state.v1.' + LOCALE;

  var STR = {
    en: {
      lowest: 'Lowest cost',
      long: 'Long context',
      summary: 'With <strong>{requests}</strong> requests a month at <strong>{inTok}</strong> input and <strong>{outTok}</strong> output tokens each, one month costs between <strong>{min}</strong> and <strong>{max}</strong> across {n} models.',
      bestStat: 'Cheapest per month',
      highStat: 'Most expensive per month',
      spreadStat: 'Cheapest vs priciest',
      perRequestShort: 'per request',
      spreadSub: '{x}× difference',
      shown: 'Showing {shown} of {total} models',
      empty: 'No models match this filter.'
    },
    ja: {
      lowest: '最安',
      long: '長文料金',
      summary: '月 <strong>{requests}</strong> 回、1回あたり入力 <strong>{inTok}</strong> トークン・出力 <strong>{outTok}</strong> トークンの場合、{n} モデルの月額は <strong>{min}</strong>〜<strong>{max}</strong> です。',
      bestStat: '月額が最も安いモデル',
      highStat: '月額が最も高いモデル',
      spreadStat: '最安と最高の差',
      perRequestShort: '1回あたり',
      spreadSub: '{x}倍の差',
      shown: '{total} モデル中 {shown} を表示',
      empty: '条件に一致するモデルがありません。'
    },
    ko: {
      lowest: '최저 비용',
      long: '장문 요금',
      summary: '월 <strong>{requests}</strong>회, 요청당 입력 <strong>{inTok}</strong> 토큰·출력 <strong>{outTok}</strong> 토큰이면 {n}개 모델의 월 비용은 <strong>{min}</strong>~<strong>{max}</strong>입니다.',
      bestStat: '월 비용 최저',
      highStat: '월 비용 최고',
      spreadStat: '최저 대 최고',
      perRequestShort: '요청당',
      spreadSub: '{x}배 차이',
      shown: '{total}개 모델 중 {shown}개 표시',
      empty: '조건에 맞는 모델이 없습니다.'
    }
  }[LOCALE] || null;
  STR = STR || {
    lowest: 'Lowest cost', long: 'Long context',
    summary: 'With <strong>{requests}</strong> requests a month at <strong>{inTok}</strong> input and <strong>{outTok}</strong> output tokens each, one month costs between <strong>{min}</strong> and <strong>{max}</strong> across {n} models.',
    bestStat: 'Cheapest per month', highStat: 'Most expensive per month', spreadStat: 'Cheapest vs priciest',
    perRequestShort: 'per request', spreadSub: '{x}× difference', shown: 'Showing {shown} of {total} models', empty: 'No models match this filter.'
  };

  function t(key, vars) {
    var s = STR[key] || key;
    if (vars) {
      Object.keys(vars).forEach(function (k) {
        s = s.split('{' + k + '}').join(vars[k]);
      });
    }
    return s;
  }

  function $(id) { return document.getElementById(id); }
  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  var state = {
    requests: 10000,
    inputTokens: 2000,
    outputTokens: 500,
    cachedShare: 0,
    batch: false,
    currency: DEFAULT_CURRENCY,
    fx: { JPY: DATA.fx.JPY, KRW: DATA.fx.KRW },
    provider: 'all',
    sort: 'monthly'
  };

  try {
    var saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || 'null');
    if (saved && typeof saved === 'object') {
      ['requests', 'inputTokens', 'outputTokens', 'cachedShare'].forEach(function (k) {
        if (typeof saved[k] === 'number' && isFinite(saved[k])) state[k] = saved[k];
      });
      if (typeof saved.batch === 'boolean') state.batch = saved.batch;
      if (saved.currency === 'USD' || saved.currency === 'JPY' || saved.currency === 'KRW') state.currency = saved.currency;
      if (saved.fx) {
        if (typeof saved.fx.JPY === 'number' && isFinite(saved.fx.JPY)) state.fx.JPY = saved.fx.JPY;
        if (typeof saved.fx.KRW === 'number' && isFinite(saved.fx.KRW)) state.fx.KRW = saved.fx.KRW;
      }
      if (['all', 'openai', 'anthropic', 'google'].indexOf(saved.provider) >= 0) state.provider = saved.provider;
      if (['monthly', 'input', 'output', 'name'].indexOf(saved.sort) >= 0) state.sort = saved.sort;
    }
  } catch (e) { /* storage unavailable: use defaults */ }

  function persist() {
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(state)); } catch (e) {}
  }

  var el = {
    req: $('req'), inTok: $('inTok'), outTok: $('outTok'),
    cache: $('cache'), cacheVal: $('cacheVal'), batch: $('batch'),
    currency: $('currency'), fxWrap: $('fxWrap'), fx: $('fx'), fxCur: $('fxCur'),
    reset: $('reset'),
    summary: $('summaryLine'),
    statBestVal: $('statBestVal'), statBestSub: $('statBestSub'),
    statHighVal: $('statHighVal'), statHighSub: $('statHighSub'),
    statSpreadVal: $('statSpreadVal'), statSpreadSub: $('statSpreadSub'),
    providerChips: $('providerChips'), sort: $('sort'),
    tableBody: $('tableBody'), tableCount: $('tableCount'),
    themeBtn: $('themeToggle')
  };

  function money(usd) {
    var inp = Calc.normalizeInputs({ inputTokens: state.inputTokens, outputTokens: state.outputTokens, requests: state.requests, cachedShare: state.cachedShare, batch: state.batch, currency: state.currency, fx: state.fx });
    var v = Calc.convert(usd, inp.currency, inp.rates);
    return Calc.formatMoney(v, inp.currency, TAG);
  }
  function moneyUSD(usd) {
    return Calc.formatMoney(usd, 'USD', 'en-US');
  }
  function num(v) { return Calc.formatNumber(v, TAG); }

  function syncInputsFromState() {
    el.req.value = state.requests;
    el.inTok.value = state.inputTokens;
    el.outTok.value = state.outputTokens;
    el.cache.value = state.cachedShare;
    el.cacheVal.textContent = Calc.formatPercent(state.cachedShare / 100, TAG);
    el.batch.checked = state.batch;
    Array.prototype.forEach.call(el.currency.querySelectorAll('button'), function (b) {
      b.setAttribute('aria-pressed', String(b.dataset.cur === state.currency));
    });
    if (state.currency === 'USD') {
      el.fxWrap.hidden = true;
    } else {
      el.fxWrap.hidden = false;
      el.fxCur.textContent = state.currency;
      el.fx.value = state.currency === 'JPY' ? state.fx.JPY : state.fx.KRW;
    }
    Array.prototype.forEach.call(el.providerChips.querySelectorAll('button'), function (b) {
      b.setAttribute('aria-pressed', String(b.dataset.provider === state.provider));
    });
    el.sort.value = state.sort;
    Array.prototype.forEach.call(document.querySelectorAll('.chip[data-set]'), function (b) {
      var cur = state[b.dataset.set];
      b.setAttribute('aria-pressed', String(Number(b.dataset.val) === cur));
    });
  }

  function render() {
    var inputs = {
      inputTokens: state.inputTokens, outputTokens: state.outputTokens,
      requests: state.requests, cachedShare: state.cachedShare,
      batch: state.batch, currency: state.currency, fx: state.fx
    };
    var res = Calc.compareAll(DATA.models, inputs);
    var norm = Calc.normalizeInputs(inputs);

    el.summary.innerHTML = t('summary', {
      requests: num(norm.requests),
      inTok: num(norm.inputTokens),
      outTok: num(norm.outputTokens),
      min: money(res.minMonthlyUsd),
      max: money(res.maxMonthlyUsd),
      n: res.rows.length
    });
    if (res.cheapest) {
      el.statBestVal.textContent = money(res.cheapest.perMonthUsd);
      el.statBestSub.textContent = res.cheapest.name + ' · ' + money(res.cheapest.perRequestUsd) + ' ' + t('perRequestShort');
    }
    if (res.priciest) {
      el.statHighVal.textContent = money(res.priciest.perMonthUsd);
      el.statHighSub.textContent = res.priciest.name + ' · ' + money(res.priciest.perRequestUsd) + ' ' + t('perRequestShort');
    }
    el.statSpreadVal.textContent = (res.spreadMultiple ? res.spreadMultiple.toFixed(1) : '0') + '×';
    el.statSpreadSub.textContent = t('spreadSub', { x: res.spreadMultiple ? res.spreadMultiple.toFixed(1) : '0' });

    var rows = res.rows.slice();
    if (state.provider !== 'all') {
      rows = rows.filter(function (r) { return r.provider === state.provider; });
    }
    if (state.sort === 'input') {
      rows.sort(function (a, b) { return a.rates.input - b.rates.input || a.rates.output - b.rates.output; });
    } else if (state.sort === 'output') {
      rows.sort(function (a, b) { return a.rates.output - b.rates.output || a.rates.input - b.rates.input; });
    } else if (state.sort === 'name') {
      rows.sort(function (a, b) { return a.name < b.name ? -1 : a.name > b.name ? 1 : 0; });
    }

    var html = '';
    rows.forEach(function (r) {
      var badges = '';
      if (r.isCheapest) badges += '<span class="badge best">' + esc(t('lowest')) + '</span>';
      if (r.tier === 'long') badges += '<span class="badge long">' + esc(t('long')) + '</span>';
      var barW = Math.max(2, Math.round(r.relative * 100));
      html += '<tr class="prov-' + esc(r.provider) + (r.isCheapest ? ' is-cheapest' : '') + '" data-model="' + esc(r.id) + '">' +
        '<td><div class="model-cell"><span class="prov-dot prov-' + esc(r.provider) + '"></span><span class="mname">' + esc(r.name) + '</span>' + badges + '</div></td>' +
        '<td class="num rate-cell col-rate">' + moneyUSD(r.rates.input) + '</td>' +
        '<td class="num rate-cell col-rate">' + moneyUSD(r.rates.cached) + '</td>' +
        '<td class="num rate-cell col-rate">' + moneyUSD(r.rates.output) + '</td>' +
        '<td class="num">' + money(r.perRequestUsd) + '</td>' +
        '<td class="num cost-cell"><span class="v">' + money(r.perMonthUsd) + '</span><span class="bar" style="width:' + barW + '%"></span></td>' +
        '<td class="num col-year">' + money(r.perYearUsd) + '</td>' +
        '</tr>';
    });
    if (!rows.length) {
      html = '<tr><td colspan="7">' + esc(t('empty')) + '</td></tr>';
    }
    el.tableBody.innerHTML = html;
    el.tableCount.textContent = t('shown', { shown: rows.length, total: res.rows.length });
  }

  function updateFromInputs() {
    state.requests = Calc.normalizeInputs({ requests: el.req.value }).requests;
    state.inputTokens = Calc.normalizeInputs({ inputTokens: el.inTok.value, outputTokens: 0, requests: 0 }).inputTokens;
    state.outputTokens = Calc.normalizeInputs({ outputTokens: el.outTok.value, inputTokens: 0, requests: 0 }).outputTokens;
    state.cachedShare = Number(el.cache.value);
    state.batch = !!el.batch.checked;
    if (state.currency !== 'USD' && el.fx.value !== '') {
      var fxVal = parseFloat(el.fx.value);
      if (isFinite(fxVal) && fxVal >= 1) {
        state.fx[state.currency] = fxVal;
      }
    }
    el.cacheVal.textContent = Calc.formatPercent(state.cachedShare / 100, TAG);
    persist();
    render();
  }

  // field inputs
  [el.req, el.inTok, el.outTok].forEach(function (input) {
    input.addEventListener('input', updateFromInputs);
    input.addEventListener('blur', syncInputsFromState);
  });
  el.cache.addEventListener('input', updateFromInputs);
  el.batch.addEventListener('change', updateFromInputs);
  el.fx.addEventListener('input', updateFromInputs);
  el.fx.addEventListener('blur', syncInputsFromState);

  // quick chips
  Array.prototype.forEach.call(document.querySelectorAll('.chip[data-set]'), function (btn) {
    btn.addEventListener('click', function () {
      state[btn.dataset.set] = Number(btn.dataset.val);
      syncInputsFromState();
      persist();
      render();
    });
  });

  // currency segmented control
  Array.prototype.forEach.call(el.currency.querySelectorAll('button'), function (btn) {
    btn.addEventListener('click', function () {
      state.currency = btn.dataset.cur;
      syncInputsFromState();
      persist();
      render();
    });
  });

  // provider filter
  Array.prototype.forEach.call(el.providerChips.querySelectorAll('button'), function (btn) {
    btn.addEventListener('click', function () {
      state.provider = btn.dataset.provider;
      syncInputsFromState();
      persist();
      render();
    });
  });

  el.sort.addEventListener('change', function () {
    state.sort = el.sort.value;
    persist();
    render();
  });

  el.reset.addEventListener('click', function () {
    state.requests = 10000;
    state.inputTokens = 2000;
    state.outputTokens = 500;
    state.cachedShare = 0;
    state.batch = false;
    state.currency = DEFAULT_CURRENCY;
    state.fx = { JPY: DATA.fx.JPY, KRW: DATA.fx.KRW };
    state.provider = 'all';
    state.sort = 'monthly';
    syncInputsFromState();
    persist();
    render();
  });

  // theme toggle
  if (el.themeBtn) {
    el.themeBtn.addEventListener('click', function () {
      var cur = document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
      document.documentElement.setAttribute('data-theme', cur);
      try { localStorage.setItem('tokentally.theme', cur); } catch (e) {}
      el.themeBtn.setAttribute('aria-label', cur === 'dark' ? 'Switch to light theme' : 'Switch to dark theme');
    });
  }

  syncInputsFromState();
  render();

  // expose for the in-page test harness
  window.TokenTallyApp = { state: state, render: render, reRender: function () { syncInputsFromState(); render(); } };
})();
