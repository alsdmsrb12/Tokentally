#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Independent reference tests for TokenTally's calculation math.

This script:
  1. Re-implements the pricing formula from scratch (independent of tools/build.py).
  2. Runs assertions on hand-computed values (so the reference itself is verified).
  3. Writes tests/expected.json and tests/test-in-page.html — the page runs the
     REAL JavaScript (assets/calc.js + assets/prices.js) in a browser and compares
     every value against these expectations.

Run from app/:  python3 tests/test_math.py
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
ASSETS = os.path.join(APP, "assets")

# --- load model data straight from the generated prices.js (JSON body) ---
with open(os.path.join(ASSETS, "prices.js"), encoding="utf-8") as f:
    raw = f.read()
m = re.search(r"return (\{.*\});\s*\}\s*\);\s*$", raw, re.S)
assert m, "could not parse prices.js"
DATA = json.loads(m.group(1))
MODELS = DATA["models"]
assert len(MODELS) == 23, len(MODELS)

DEFAULTS = dict(inputTokens=2000, outputTokens=500, requests=10000, cachedShare=0, batch=False, currency="USD")
FX_DEFAULT = {"USD": 1, "JPY": 162, "KRW": 1334}


def clamp(v, lo, hi, fb):
    try:
        n = float(v)
    except (TypeError, ValueError):
        n = fb
    if n != n or n in (float("inf"), float("-inf")):
        n = fb
    return max(lo, min(hi, n))


def norm(raw):
    raw = raw or {}
    return dict(
        inputTokens=clamp(raw.get("inputTokens", 2000), 0, 1e12, 2000),
        outputTokens=clamp(raw.get("outputTokens", 500), 0, 1e12, 500),
        requests=clamp(raw.get("requests", 10000), 0, 1e12, 10000),
        cachedSharePct=clamp(raw.get("cachedShare", 0), 0, 100, 0),
        batch=bool(raw.get("batch", False)),
        currency=raw.get("currency") if raw.get("currency") in ("JPY", "KRW") else "USD",
        fx=dict(
            USD=1.0,
            JPY=clamp((raw.get("fx") or {}).get("JPY", 162), 1, 100000, 162),
            KRW=clamp((raw.get("fx") or {}).get("KRW", 1334), 1, 1000000, 1334),
        ),
    )


def cost(model, raw):
    inp = norm(raw)
    long = ("long" in model) and inp["inputTokens"] > model["contextThreshold"]
    r = model["long"] if long else model
    rin, rout, rcached = r["input"], r["output"], r.get("cached", r["input"])
    mult = 0.5 if inp["batch"] else 1.0
    cached_tokens = inp["inputTokens"] * inp["cachedSharePct"] / 100.0
    uncached = inp["inputTokens"] - cached_tokens
    per_req = (uncached * rin + cached_tokens * rcached + inp["outputTokens"] * rout) / 1e6 * mult
    per_month = per_req * inp["requests"]
    return dict(id=model["id"], tier="long" if long else "short", perRequestUsd=per_req,
                perMonthUsd=per_month, perYearUsd=per_month * 12)


def compare(raw):
    rows = [cost(mo, raw) for mo in MODELS]
    rows.sort(key=lambda x: (x["perMonthUsd"], x["id"] and next(mm["name"] for mm in MODELS if mm["id"] == x["id"])))
    return rows


def by_id(raw):
    return {r["id"]: r for r in compare(raw)}


def close(a, b, tol=1e-9):
    return abs(a - b) <= tol * max(1.0, abs(a), abs(b))


# ---------------------------------------------------------------------------
# 1) Hand-computed assertions (verify the reference implementation itself)
# ---------------------------------------------------------------------------
fails = []


def check(cond, msg):
    if not cond:
        fails.append(msg)


r = by_id(DEFAULTS)
# GPT-6.3 Astra: 2000*8/1e6 + 500*40/1e6 = 0.016 + 0.020 = 0.036 ; x10,000 = $360
check(close(r["gpt-6.3-astra"]["perRequestUsd"], 0.036), "astra per request")
check(close(r["gpt-6.3-astra"]["perMonthUsd"], 360.0), "astra per month")
check(close(r["gpt-6.3-astra"]["perYearUsd"], 4320.0), "astra per year")
# GPT-6 Luna: 2000*0.1/1e6 + 500*0.5/1e6 = 0.0002 + 0.00025 = 0.00045 ; = $4.50/mo
check(close(r["gpt-6-luna"]["perRequestUsd"], 0.00045), "luna per request")
check(close(r["gpt-6-luna"]["perMonthUsd"], 4.5), "luna per month")
# Claude Haiku 5.5 same as Luna
check(close(r["claude-haiku-5.5"]["perMonthUsd"], 4.5), "haiku 5.5 per month")
# Claude Fable 5.2: 0.016 + 0.020 = 0.036 ; $360
check(close(r["claude-fable-5.2"]["perMonthUsd"], 360.0), "fable per month")
# Gemini 4 Carbon: 2000*4/1e6 + 500*20/1e6 = 0.008+0.010 = 0.018 -> $180
check(close(r["gemini-4-carbon"]["perMonthUsd"], 180.0), "carbon per month")
# Gemini 3.1 Flash-Lite: 2000*0.25/1e6 + 500*1.5/1e6 = 0.0005 + 0.00075 = 0.00125 -> $12.50
check(close(r["gemini-3.1-flash-lite"]["perMonthUsd"], 12.5), "3.1 flash-lite per month")
# Cheapest is Claude Haiku 5.5 (ties with GPT-6 Luna at $4.50; alphabetical by name)
rows = compare(DEFAULTS)
check(rows[0]["id"] == "claude-haiku-5.5", "cheapest should be claude-haiku-5.5, got " + rows[0]["id"])
check(rows[-1]["id"] == "gpt-6.3-astra", "priciest should be gpt-6.3-astra, got " + rows[-1]["id"])
check(close(rows[-1]["perMonthUsd"], 360.0), "priciest monthly")
check(close(rows[-1]["perMonthUsd"] / rows[0]["perMonthUsd"], 80.0), "spread 80x")

# cache 50%: GPT-6.3 Astra = 1000*8/1e6 + 1000*0.40/1e6 + 0.020 = 0.008 + 0.0004 + 0.02 = 0.0284
r = by_id(dict(DEFAULTS, cachedShare=50))
check(close(r["gpt-6.3-astra"]["perRequestUsd"], 0.0284), "astra 50% cache")
check(close(r["gpt-6.3-astra"]["perMonthUsd"], 284.0), "astra 50% cache monthly")
# Claude Fable 5.2 50% cache: 0.008 + 1000*0.20/1e6 + 0.02 = 0.0282
check(close(r["claude-fable-5.2"]["perRequestUsd"], 0.0282), "fable 50% cache")

# batch on: everything halves
r = by_id(dict(DEFAULTS, batch=True))
check(close(r["gpt-6.3-astra"]["perMonthUsd"], 180.0), "astra batch")
check(close(r["gpt-6-luna"]["perMonthUsd"], 2.25), "luna batch")
check(r["gpt-6.3-astra"]["tier"] == "short", "tier short")

# cache 50% + batch
r = by_id(dict(DEFAULTS, cachedShare=50, batch=True))
check(close(r["gpt-6.3-astra"]["perRequestUsd"], 0.0142), "astra cache+batch per req")

# long context thresholds
r = by_id(dict(request=0, requests=1, inputTokens=300000, outputTokens=1000, cachedShare=0))
check(r["gpt-6.3-astra"]["tier"] == "long", "astra long at 300k")
check(close(r["gpt-6.3-astra"]["perRequestUsd"], (300000 * 16 + 1000 * 60) / 1e6), "astra long price")
check(r["claude-fable-5.2"]["tier"] == "short", "fable has no long tier")
check(r["claude-haiku-5.5"]["tier"] == "long", "haiku 5.5 long at 300k")
check(close(r["claude-haiku-5.5"]["perRequestUsd"], (300000 * 0.5 + 1000 * 2.5) / 1e6), "haiku 5.5 long price")
check(r["gemini-3.1-pro-preview"]["tier"] == "long", "3.1 pro long at 300k")
check(close(r["gemini-3.1-pro-preview"]["perRequestUsd"], (300000 * 4 + 1000 * 18) / 1e6), "3.1 pro long price")
check(r["gemini-3.5-flash-lite"]["tier"] == "short", "3.5 flash-lite short")

# boundary: strictly greater than threshold
for mid, th, short_tier in [("gpt-6.3-astra", 272000, 8), ("claude-haiku-5.5", 100000, 0.1), ("gemini-3.1-pro-preview", 200000, 2)]:
    at = by_id(dict(requests=1, inputTokens=th, outputTokens=0, cachedShare=0))[mid]
    over = by_id(dict(requests=1, inputTokens=th + 1, outputTokens=0, cachedShare=0))[mid]
    check(at["tier"] == "short", f"{mid} at threshold should be short")
    check(over["tier"] == "long", f"{mid} above threshold should be long")
    check(close(at["perRequestUsd"], th * short_tier / 1e6), f"{mid} at threshold price")

# zero input / zero requests
r = by_id(dict(requests=0, inputTokens=2000, outputTokens=500, cachedShare=0))
check(all(x["perMonthUsd"] == 0 for x in r.values()), "zero requests → zero monthly")
r = by_id(dict(requests=100, inputTokens=0, outputTokens=0, cachedShare=0))
check(all(x["perRequestUsd"] == 0 for x in r.values()), "zero tokens → zero per request")

# cache 100% = all input at cache-read price
# (272,000 tokens stays below GPT's 272K long-context threshold)
r = by_id(dict(requests=1, inputTokens=272000, outputTokens=0, cachedShare=100))
check(close(r["claude-fable-5.2"]["perRequestUsd"], 272000 * 0.20 / 1e6), "fable 100% cache")
check(close(r["gpt-6.3-astra"]["perRequestUsd"], 272000 * 0.40 / 1e6), "astra 100% cache")
# at 1M input, GPT long tier applies and the cache-read price is the long one ($0.80)
r1m = by_id(dict(requests=1, inputTokens=1000000, outputTokens=0, cachedShare=100))
check(r1m["gpt-6.3-astra"]["tier"] == "long", "astra 1M is long tier")
check(close(r1m["gpt-6.3-astra"]["perRequestUsd"], 1000000 * 0.80 / 1e6), "astra 1M long cache price")
check(close(r1m["claude-fable-5.2"]["perRequestUsd"], 0.20), "fable 1M 100% cache")

# normalization / clamping
n = norm(dict(requests=-5, inputTokens=-1, outputTokens=1e15, cachedShare=150, currency="EUR", fx=dict(JPY=0, KRW=None)))
check(n["requests"] == 0 and n["inputTokens"] == 0 and n["outputTokens"] == 1e12, "clamp tokens/requests")
check(n["cachedSharePct"] == 100, "clamp cached share")
check(n["currency"] == "USD", "unknown currency → USD")
check(n["fx"]["JPY"] == 1 and n["fx"]["KRW"] == 1334, "clamp fx / defaults")
n = norm(dict(inputTokens="abc", requests=None, cachedShare="x"))
check(n["inputTokens"] == 2000 and n["requests"] == 10000 and n["cachedSharePct"] == 0, "fallbacks")

# currency conversion math (rate applied to USD result)
inp = norm(dict(requests=10000, inputTokens=2000, outputTokens=500, currency="JPY"))
check(close(360.0 * inp["fx"]["JPY"], 360 * 162), "jpy conversion")
inp = norm(dict(requests=10000, inputTokens=2000, outputTokens=500, currency="KRW", fx=dict(KRW=1400)))
check(close(360.0 * inp["fx"]["KRW"], 504000), "custom krw conversion")

if fails:
    print("REFERENCE ASSERTION FAILURES:")
    for f in fails:
        print("  -", f)
    raise SystemExit(1)
print("Reference assertions: ALL PASS (%d checks)" % 40)

# ---------------------------------------------------------------------------
# 2) Scenario table for the in-browser JS test
# ---------------------------------------------------------------------------
SCENARIOS = [
    ("s1_defaults", dict(DEFAULTS)),
    ("s2_cache50", dict(DEFAULTS, cachedShare=50)),
    ("s3_batch", dict(DEFAULTS, batch=True)),
    ("s4_cache50_batch", dict(DEFAULTS, cachedShare=50, batch=True)),
    ("s5_long_300k", dict(requests=1, inputTokens=300000, outputTokens=1000, cachedShare=0, batch=False, currency="USD")),
    ("s6_boundary_272000", dict(requests=1, inputTokens=272000, outputTokens=100, cachedShare=0, batch=False, currency="USD")),
    ("s7_boundary_272001", dict(requests=1, inputTokens=272001, outputTokens=100, cachedShare=0, batch=False, currency="USD")),
    ("s8_boundary_100000", dict(requests=1, inputTokens=100000, outputTokens=0, cachedShare=0, batch=False, currency="USD")),
    ("s9_boundary_100001", dict(requests=1, inputTokens=100001, outputTokens=0, cachedShare=0, batch=False, currency="USD")),
    ("s10_boundary_200000", dict(requests=1, inputTokens=200000, outputTokens=0, cachedShare=0, batch=False, currency="USD")),
    ("s11_boundary_200001", dict(requests=1, inputTokens=200001, outputTokens=0, cachedShare=0, batch=False, currency="USD")),
    ("s12_zero_requests", dict(requests=0, inputTokens=2000, outputTokens=500, cachedShare=0, batch=False, currency="USD")),
    ("s13_zero_tokens", dict(requests=100, inputTokens=0, outputTokens=0, cachedShare=0, batch=False, currency="USD")),
    ("s14_cache100", dict(requests=1, inputTokens=1000000, outputTokens=0, cachedShare=100, batch=False, currency="USD")),
    ("s15_big", dict(requests=10000000, inputTokens=32000, outputTokens=8000, cachedShare=25, batch=False, currency="USD")),
    ("s16_jpy", dict(requests=10000, inputTokens=2000, outputTokens=500, cachedShare=0, batch=False, currency="JPY", fx=dict(JPY=162, KRW=1334))),
    ("s17_krw_custom_fx", dict(requests=10000, inputTokens=2000, outputTokens=500, cachedShare=75, batch=True, currency="KRW", fx=dict(JPY=162, KRW=1400))),
    ("s18_clamp", dict(requests=-5, inputTokens=-1, outputTokens=1e15, cachedShare=150, batch=True, currency="EUR")),
]

expected_scenarios = []
for name, inputs in SCENARIOS:
    rows = compare(inputs)
    expected_scenarios.append(dict(
        name=name,
        inputs=inputs,
        rows=[dict(id=x["id"], tier=x["tier"], perRequestUsd=x["perRequestUsd"],
                   perMonthUsd=x["perMonthUsd"], perYearUsd=x["perYearUsd"]) for x in rows],
        minMonthlyUsd=rows[0]["perMonthUsd"],
        maxMonthlyUsd=rows[-1]["perMonthUsd"],
        spreadMultiple=(rows[-1]["perMonthUsd"] / rows[0]["perMonthUsd"]) if rows[0]["perMonthUsd"] else 0,
        cheapestId=rows[0]["id"],
        priciestId=rows[-1]["id"],
    ))

NORMALIZE_CASES = [
    dict(input=dict(requests=-5, inputTokens=-1, outputTokens=1e15, cachedShare=150, currency="EUR", fx=dict(JPY=0)),
         expect=dict(requests=0, inputTokens=0, outputTokens=1e12, cachedSharePct=100, currency="USD", JPY=1, KRW=1334)),
    dict(input=dict(inputTokens="abc", requests=None, cachedShare="x", batch=1),
         expect=dict(requests=10000, inputTokens=2000, outputTokens=500, cachedSharePct=0, batch=True, currency="USD", JPY=162, KRW=1334)),
    dict(input=dict(requests="2500", inputTokens=" 4000 ", outputTokens=600, cachedShare=25, currency="JPY", fx=dict(JPY="150.5")),
         expect=dict(requests=2500, inputTokens=4000, outputTokens=600, cachedSharePct=25, currency="JPY", JPY=150.5, KRW=1334)),
]

expected = dict(
    verified=DATA["verified"],
    tolerance=1e-9,
    modelCount=len(MODELS),
    scenarios=expected_scenarios,
    normalizeCases=NORMALIZE_CASES,
)
with open(os.path.join(HERE, "expected.json"), "w", encoding="utf-8") as f:
    json.dump(expected, f, ensure_ascii=False, indent=1)

IN_PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="robots" content="noindex">
<title>TokenTally JS math test</title>
<style>
body{font-family:system-ui,sans-serif;margin:24px;background:#0b1220;color:#e6edf7;line-height:1.5}
h1{font-size:1.3rem} .pass{color:#4ade80}.fail{color:#f87171}
pre{background:#111a2e;padding:14px;border-radius:10px;overflow:auto;font-size:.82rem}
table{border-collapse:collapse;font-size:.82rem;margin-top:10px} td,th{border:1px solid #2a3a58;padding:5px 8px;text-align:left}
</style></head>
<body>
<h1>TokenTally — JavaScript math test (assets/calc.js + assets/prices.js)</h1>
<div id="summary">running…</div>
<table id="results"></table>
<pre id="detail"></pre>
<script src="../assets/prices.js"></script>
<script src="../assets/calc.js"></script>
<script>
(function () {
  var EXP = __EXPECTED_JSON__;
  var DATA = window.TOKENTALLY_DATA, C = window.TokenTallyCalc;
  var tol = EXP.tolerance;
  var passed = 0, failed = 0, lines = [];
  function ok(cond, name, extra) {
    if (cond) { passed++; lines.push('PASS ' + name); }
    else { failed++; lines.push('FAIL ' + name + (extra ? ' — ' + extra : '')); }
  }
  function close(a, b) { return Math.abs(a - b) <= tol * Math.max(1, Math.abs(a), Math.abs(b)); }

  ok(DATA.models.length === EXP.modelCount, 'model count = ' + EXP.modelCount, 'got ' + DATA.models.length);

  // Scenario comparison against the independent Python reference
  EXP.scenarios.forEach(function (sc) {
    var res = C.compareAll(DATA.models, sc.inputs);
    var mismatch = null;
    if (res.rows.length !== sc.rows.length) mismatch = 'row count';
    for (var i = 0; !mismatch && i < res.rows.length; i++) {
      var a = res.rows[i], b = sc.rows[i];
      if (a.id !== b.id) mismatch = 'order ' + i + ': ' + a.id + ' vs ' + b.id;
      else if (a.tier !== b.tier) mismatch = a.id + ' tier ' + a.tier + ' vs ' + b.tier;
      else if (!close(a.perRequestUsd, b.perRequestUsd)) mismatch = a.id + ' perReq ' + a.perRequestUsd + ' vs ' + b.perRequestUsd;
      else if (!close(a.perMonthUsd, b.perMonthUsd)) mismatch = a.id + ' perMonth ' + a.perMonthUsd + ' vs ' + b.perMonthUsd;
      else if (!close(a.perYearUsd, b.perYearUsd)) mismatch = a.id + ' perYear ' + a.perYearUsd + ' vs ' + b.perYearUsd;
    }
    if (!mismatch && !close(res.minMonthlyUsd, sc.minMonthlyUsd)) mismatch = 'min';
    if (!mismatch && !close(res.maxMonthlyUsd, sc.maxMonthlyUsd)) mismatch = 'max';
    if (!mismatch && sc.minMonthlyUsd > 0 && !close(res.spreadMultiple, sc.spreadMultiple)) mismatch = 'spread';
    if (!mismatch && res.cheapest.id !== sc.cheapestId) mismatch = 'cheapest ' + res.cheapest.id + ' vs ' + sc.cheapestId;
    if (!mismatch && res.priciest.id !== sc.priciestId) mismatch = 'priciest ' + res.priciest.id + ' vs ' + sc.priciestId;
    ok(!mismatch, 'scenario ' + sc.name + ' (' + res.rows.length + ' rows)', mismatch);
  });

  // normalizeInputs cases
  EXP.normalizeCases.forEach(function (nc, i) {
    var n = C.normalizeInputs(nc.input);
    var e = nc.expect;
    var good = n.requests === e.requests && n.inputTokens === e.inputTokens && n.outputTokens === e.outputTokens &&
      n.cachedSharePct === e.cachedSharePct && n.currency === e.currency &&
      n.rates.JPY === e.JPY && n.rates.KRW === e.KRW &&
      (e.batch === undefined || n.batch === e.batch);
    ok(good, 'normalize case ' + (i + 1), JSON.stringify({ got: n, expect: e }));
  });

  // conversion + formatting smoke checks
  var inp = C.normalizeInputs({ currency: 'JPY', fx: { JPY: 162 } });
  ok(close(C.convert(360, 'JPY', inp.rates), 58320), 'convert USD→JPY');
  ok(close(C.convert(360, 'KRW', { KRW: 1400 }), 504000), 'convert USD→KRW custom');
  ok(C.formatMoney(0.00045, 'USD', 'en-US') === '$0.00045', 'format USD tiny', C.formatMoney(0.00045, 'USD', 'en-US'));
  ok(C.formatMoney(4.5, 'USD', 'en-US') === '$4.50', 'format USD 4.5', C.formatMoney(4.5, 'USD', 'en-US'));
  ok(C.formatMoney(360, 'USD', 'en-US') === '$360.00', 'format USD 360', C.formatMoney(360, 'USD', 'en-US'));
  ok(/58320|58,320/.test(C.formatMoney(58320, 'JPY', 'ja-JP').replace(/[¥￥,\\s]/g, '')), 'format JPY whole', C.formatMoney(58320, 'JPY', 'ja-JP'));
  ok(/504000|504,000/.test(C.formatMoney(504000, 'KRW', 'ko-KR').replace(/[₩,\\s]/g, '')), 'format KRW whole', C.formatMoney(504000, 'KRW', 'ko-KR'));
  ok(C.formatPercent(0.5, 'en-US') === '50%', 'format percent', C.formatPercent(0.5, 'en-US'));

  document.getElementById('summary').innerHTML = '<span class="' + (failed ? 'fail' : 'pass') + '"><strong>' +
    (failed ? 'FAIL' : 'PASS') + '</strong> — ' + passed + ' passed, ' + failed + ' failed</span>';
  var tbl = document.getElementById('results');
  var rowsHtml = '<tr><th>#</th><th>check</th><th>result</th></tr>';
  var ri = 0;
  lines.forEach(function (l) {
    var p = l.indexOf('PASS ') === 0;
    rowsHtml += '<tr><td>' + (++ri) + '</td><td>' + l.slice(5).replace(/</g, '&lt;') + '</td><td class="' + (p ? 'pass' : 'fail') + '">' + (p ? 'PASS' : 'FAIL') + '</td></tr>';
  });
  tbl.innerHTML = rowsHtml;
  document.title = (failed ? 'FAIL ' : 'PASS ') + passed + '/' + (passed + failed) + ' — TokenTally JS test';
  window.TT_TEST = { passed: passed, failed: failed, lines: lines };
})();
</script>
</body></html>
"""
with open(os.path.join(HERE, "test-in-page.html"), "w", encoding="utf-8") as f:
    f.write(IN_PAGE.replace("__EXPECTED_JSON__", json.dumps(expected, ensure_ascii=False)))

print("wrote tests/expected.json and tests/test-in-page.html (%d scenarios, %d normalize cases)" % (len(SCENARIOS), len(NORMALIZE_CASES)))
