/* TokenTally — pure calculation module (no DOM, no network).
 * Works in the browser (window.TokenTallyCalc) and in CommonJS.
 *
 * Formula (per request):
 *   uncached input tokens x input rate
 * + cached input tokens  x cache-read rate
 * + output tokens        x output rate
 *   all divided by 1,000,000, then x 0.5 when the Batch API toggle is on.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.TokenTallyCalc = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  var BATCH_MULTIPLIER = 0.5;
  var MAX_TOKENS = 1e12;
  var MAX_REQUESTS = 1e12;
  var DEFAULT_RATES = { USD: 1, JPY: 162, KRW: 1334 };

  function clampNumber(v, min, max, fallback) {
    var n = typeof v === 'number' ? v : parseFloat(v);
    if (!isFinite(n)) n = fallback;
    if (n < min) n = min;
    if (n > max) n = max;
    return n;
  }

  function normalizeInputs(raw) {
    raw = raw || {};
    var inputTokens = clampNumber(raw.inputTokens, 0, MAX_TOKENS, 2000);
    var outputTokens = clampNumber(raw.outputTokens, 0, MAX_TOKENS, 500);
    var requests = clampNumber(raw.requests, 0, MAX_REQUESTS, 10000);
    // cachedShare is a percentage (0–100); the UI sends e.g. 40 for "40%".
    var cachedSharePct = clampNumber(raw.cachedShare, 0, 100, 0);
    var batch = !!raw.batch;
    var currency = raw.currency === 'JPY' || raw.currency === 'KRW' ? raw.currency : 'USD';
    var fx = raw.fx || {};
    var rates = {
      USD: 1,
      JPY: clampNumber(fx.JPY, 1, 100000, DEFAULT_RATES.JPY),
      KRW: clampNumber(fx.KRW, 1, 1000000, DEFAULT_RATES.KRW)
    };
    return {
      inputTokens: inputTokens,
      outputTokens: outputTokens,
      requests: requests,
      cachedSharePct: cachedSharePct,
      cachedShare: cachedSharePct / 100,
      batch: batch,
      currency: currency,
      rates: rates
    };
  }

  /* Returns the price tier that applies to a request of inputTokens tokens.
   * Long-context tiers are billed on the WHOLE request once the threshold is
   * crossed (GPT > 272,000; Claude Haiku 5.5 > 100,000; Gemini 3.1 Pro Preview > 200,000). */
  function ratesFor(model, inputTokens) {
    var isLong = !!(model.long && model.contextThreshold && inputTokens > model.contextThreshold);
    var r = isLong ? model.long : model;
    return {
      tier: isLong ? 'long' : 'short',
      input: r.input,
      output: r.output,
      cached: typeof r.cached === 'number' ? r.cached : r.input
    };
  }

  function computeCost(model, inputs) {
    var inp = normalizeInputs(inputs);
    var r = ratesFor(model, inp.inputTokens);
    var mult = inp.batch && model.batch !== false ? BATCH_MULTIPLIER : 1;

    var cachedTokens = inp.inputTokens * inp.cachedShare;
    var uncachedTokens = inp.inputTokens - cachedTokens;
    var inputUsd = (uncachedTokens * r.input) / 1e6 * mult;
    var cachedUsd = (cachedTokens * r.cached) / 1e6 * mult;
    var outputUsd = (inp.outputTokens * r.output) / 1e6 * mult;
    var perRequestUsd = inputUsd + cachedUsd + outputUsd;
    var perMonthUsd = perRequestUsd * inp.requests;

    return {
      id: model.id,
      provider: model.provider,
      name: model.name,
      tier: r.tier,
      rates: r,
      appliedBatch: mult !== 1,
      tokens: {
        input: inp.inputTokens,
        cached: cachedTokens,
        uncached: uncachedTokens,
        output: inp.outputTokens
      },
      breakdownUsd: { input: inputUsd, cached: cachedUsd, output: outputUsd },
      perRequestUsd: perRequestUsd,
      perMonthUsd: perMonthUsd,
      perYearUsd: perMonthUsd * 12,
      per1kRequestsUsd: perRequestUsd * 1000
    };
  }

  function compareAll(models, inputs) {
    var rows = (models || []).map(function (m) {
      return computeCost(m, inputs);
    });
    rows.sort(function (a, b) {
      if (a.perMonthUsd !== b.perMonthUsd) return a.perMonthUsd - b.perMonthUsd;
      return a.name < b.name ? -1 : a.name > b.name ? 1 : 0;
    });
    var min = rows.length ? rows[0].perMonthUsd : 0;
    var max = rows.length ? rows[rows.length - 1].perMonthUsd : 0;
    rows.forEach(function (row, i) {
      row.rank = i + 1;
      row.isCheapest = i === 0;
      row.relative = max > 0 ? row.perMonthUsd / max : 0;
      row.multipleOfCheapest = min > 0 ? row.perMonthUsd / min : 0;
    });
    return {
      rows: rows,
      cheapest: rows[0] || null,
      priciest: rows[rows.length - 1] || null,
      minMonthlyUsd: min,
      maxMonthlyUsd: max,
      spreadMultiple: min > 0 ? max / min : 0
    };
  }

  function convert(usd, currency, rates) {
    var rate = rates && rates[currency] ? rates[currency] : 1;
    return usd * rate;
  }

  /* Formats a money amount for display.
   * USD keeps enough decimals to stay meaningful for tiny per-request costs.
   * JPY / KRW are shown as whole units. */
  function formatMoney(value, currency, locale, opts) {
    opts = opts || {};
    var cur = currency || 'USD';
    var abs = Math.abs(value);
    var minFrac;
    var maxFrac;
    if (cur === 'USD') {
      minFrac = 2;
      maxFrac = 2;
      if (abs > 0 && abs < 0.0001) { minFrac = 6; maxFrac = 8; }
      else if (abs < 0.01) { minFrac = 4; maxFrac = 6; }
      else if (abs < 1) { minFrac = 2; maxFrac = 4; }
      else if (abs < 1000) { minFrac = 2; maxFrac = 2; }
    } else {
      minFrac = 0;
      maxFrac = 0;
      if (abs > 0 && abs < 1) { minFrac = 2; maxFrac = 2; }
    }
    try {
      return new Intl.NumberFormat(locale || 'en-US', {
        style: 'currency',
        currency: cur,
        currencyDisplay: 'narrowSymbol',
        minimumFractionDigits: minFrac,
        maximumFractionDigits: maxFrac
      }).format(value);
    } catch (e) {
      return cur + ' ' + value.toFixed(maxFrac);
    }
  }

  function formatNumber(value, locale) {
    try {
      return new Intl.NumberFormat(locale || 'en-US').format(value);
    } catch (e) {
      return String(value);
    }
  }

  function formatPercent(fraction, locale) {
    try {
      return new Intl.NumberFormat(locale || 'en-US', {
        style: 'percent',
        maximumFractionDigits: 1
      }).format(fraction);
    } catch (e) {
      return Math.round(fraction * 1000) / 10 + '%';
    }
  }

  return {
    BATCH_MULTIPLIER: BATCH_MULTIPLIER,
    DEFAULT_RATES: DEFAULT_RATES,
    normalizeInputs: normalizeInputs,
    ratesFor: ratesFor,
    computeCost: computeCost,
    compareAll: compareAll,
    convert: convert,
    formatMoney: formatMoney,
    formatNumber: formatNumber,
    formatPercent: formatPercent
  };
});
