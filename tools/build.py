#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TokenTally static site generator.

Single source of truth for model prices (MODELS) and page copy (CONTENT).
Run from the app/ directory:  python3 tools/build.py
Writes: index.html, ja/index.html, ko/index.html, 404.html, sitemap.xml,
robots.txt, ads.txt, assets/prices.js
"""
from __future__ import annotations

import json
import os
import re
import html

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)

BASE = "https://alsdmsrb12.github.io/Tokentally"  # no trailing slash (repo: alsdmsrb12/Tokentally)
VERIFIED = "2026-12-26"
VERIFIED_HUMAN = {"en": "December 26, 2026", "ja": "2026年12月26日", "ko": "2026년 12월 26일"}
FX = {"JPY": 162, "KRW": 1334}  # reference rates, editable in the UI
ADSENSE_PUB = "pub-2401042525579221"
ADSENSE_CLIENT = "ca-" + ADSENSE_PUB
ADS_TXT_LINE = "google.com, pub-2401042525579221, DIRECT, f08c47fec0942fa0"
BATCH_MULT = 0.5

SOURCES = {
    "openai": "https://developers.openai.com/api/docs/pricing",
    "anthropic": "https://platform.claude.com/docs/en/about-claude/pricing",
    "google": "https://ai.google.dev/gemini-api/docs/pricing",
}

# ---------------------------------------------------------------------------
# Model prices: USD per 1M tokens, standard (non-batch) tier.
# Verified 2026-12-26 from the official pages listed in SOURCES.
# contextThreshold + long: rate applied to the whole request when input tokens >
# contextThreshold.
# ---------------------------------------------------------------------------
MODELS = [
    # OpenAI
    dict(id="gpt-6.3-astra", provider="openai", name="GPT-6.3 Astra", input=8.00, output=40.00, cached=0.40,
         contextThreshold=272000, long=dict(input=16.00, output=60.00, cached=0.80)),
    dict(id="gpt-6.2-astra", provider="openai", name="GPT-6.2 Astra", input=8.00, output=40.00, cached=0.40,
         contextThreshold=272000, long=dict(input=16.00, output=60.00, cached=0.80)),
    dict(id="gpt-6.2-sol", provider="openai", name="GPT-6.2 Sol", input=2.00, output=10.00, cached=0.10,
         contextThreshold=272000, long=dict(input=4.00, output=15.00, cached=0.20)),
    dict(id="gpt-6.1-terra", provider="openai", name="GPT-6.1 Terra", input=1.00, output=5.00, cached=0.05,
         contextThreshold=272000, long=dict(input=2.00, output=7.50, cached=0.10)),
    dict(id="gpt-6-luna", provider="openai", name="GPT-6 Luna", input=0.10, output=0.50, cached=0.01,
         contextThreshold=272000, long=dict(input=0.20, output=0.75, cached=0.02)),
    # Anthropic
    dict(id="claude-fable-5.2", provider="anthropic", name="Claude Fable 5.2", input=8.00, output=40.00, cached=0.20),
    dict(id="claude-opus-5.6", provider="anthropic", name="Claude Opus 5.6", input=4.00, output=20.00, cached=0.20),
    dict(id="claude-sonnet-5.6", provider="anthropic", name="Claude Sonnet 5.6", input=2.00, output=10.00, cached=0.10),
    dict(id="claude-haiku-5.5", provider="anthropic", name="Claude Haiku 5.5", input=0.10, output=0.50, cached=0.01,
         contextThreshold=100000, long=dict(input=0.50, output=2.50, cached=0.05)),
    dict(id="claude-opus-5.5", provider="anthropic", name="Claude Opus 5.5", input=4.00, output=20.00, cached=0.20),
    dict(id="claude-sonnet-5.5", provider="anthropic", name="Claude Sonnet 5.5", input=2.00, output=10.00, cached=0.10),
    dict(id="claude-sonnet-4.6", provider="anthropic", name="Claude Sonnet 4.6", input=3.00, output=15.00, cached=0.30),
    dict(id="claude-opus-4.8", provider="anthropic", name="Claude Opus 4.8", input=5.00, output=25.00, cached=0.50),
    dict(id="claude-haiku-4.5", provider="anthropic", name="Claude Haiku 4.5", input=1.00, output=5.00, cached=0.10),
    # Google
    dict(id="gemini-4-carbon", provider="google", name="Gemini 4 Carbon", input=4.00, output=20.00, cached=0.20),
    dict(id="gemini-4-neon", provider="google", name="Gemini 4 Neon", input=3.00, output=15.00, cached=0.15),
    dict(id="gemini-helium", provider="google", name="Gemini Helium", input=1.50, output=7.50, cached=0.075),
    dict(id="gemini-4-hydrogen", provider="google", name="Gemini 4 Hydrogen", input=1.50, output=7.50, cached=0.075),
    dict(id="gemini-3.8-flash", provider="google", name="Gemini 3.8 Flash", input=0.75, output=3.75, cached=0.075, note="priceUp2027"),
    dict(id="gemini-3.6-flash", provider="google", name="Gemini 3.6 Flash", input=0.75, output=3.75, cached=0.075, note="priceUp2027"),
    dict(id="gemini-3.5-flash-lite", provider="google", name="Gemini 3.5 Flash-Lite", input=0.30, output=2.50, cached=0.03),
    dict(id="gemini-3.1-flash-lite", provider="google", name="Gemini 3.1 Flash-Lite", input=0.25, output=1.50, cached=0.025),
    dict(id="gemini-3.1-pro-preview", provider="google", name="Gemini 3.1 Pro Preview", input=2.00, output=12.00, cached=0.20,
         contextThreshold=200000, long=dict(input=4.00, output=18.00, cached=0.40)),
]

PROVIDER_LABEL = {"openai": "OpenAI", "anthropic": "Anthropic", "google": "Google"}
PROVIDER_COUNTS = {p: sum(1 for m in MODELS if m["provider"] == p) for p in PROVIDER_LABEL}
TOTAL_MODELS = len(MODELS)

# ---------------------------------------------------------------------------
# Reference implementation (mirrors assets/calc.js) used for static pre-render
# ---------------------------------------------------------------------------
def rates_for(model, input_tokens):
    if model.get("long") and model.get("contextThreshold") and input_tokens > model["contextThreshold"]:
        r = model["long"]
        return "long", r["input"], r["output"], r["cached"]
    return "short", model["input"], model["output"], model["cached"]


def compute(model, requests, input_tokens, output_tokens, cached_share_pct=0.0, batch=False):
    tier, rin, rout, rcached = rates_for(model, input_tokens)
    mult = BATCH_MULT if batch else 1.0
    cached_tokens = input_tokens * cached_share_pct / 100.0
    uncached = input_tokens - cached_tokens
    per_req = ((uncached * rin + cached_tokens * rcached + output_tokens * rout) / 1e6) * mult
    per_month = per_req * requests
    return dict(id=model["id"], name=model["name"], provider=model["provider"], tier=tier,
                rin=rin, rout=rout, rcached=rcached, per_req=per_req, per_month=per_month,
                per_year=per_month * 12)


def compare(requests, input_tokens, output_tokens, cached_share_pct=0.0, batch=False):
    rows = [compute(m, requests, input_tokens, output_tokens, cached_share_pct, batch) for m in MODELS]
    rows.sort(key=lambda r: (r["per_month"], r["name"]))
    mx = rows[-1]["per_month"] if rows else 0
    for i, r in enumerate(rows):
        r["rank"] = i + 1
        r["is_cheapest"] = i == 0
        r["relative"] = (r["per_month"] / mx) if mx > 0 else 0
    return rows


def money(amount, currency="USD"):
    if currency == "USD":
        return f"${amount:,.2f}"
    sym = "¥" if currency == "JPY" else "₩"
    return f"{sym}{amount:,.0f}"


def usd_rate(amount):
    """Compact USD formatting for rate columns: $8.00, $0.075, $0.40."""
    if amount >= 0.1:
        s = f"{amount:,.2f}"
        if float(s.replace(',', '')) != amount:
            s = f"{amount:,.3f}"
    else:
        s = f"{amount:.3f}".rstrip("0").rstrip(".")
        if "." not in s:
            s += ".00"
        elif len(s.split(".")[1]) == 1:
            s += "0"
    return "$" + s


def threshold_label(th):
    if th % 1000 == 0 and th >= 100000:
        return f"{th // 1000}K"
    return f"{th:,}"


# ---------------------------------------------------------------------------
# Page copy
# ---------------------------------------------------------------------------
NAV = {
    "en": {"calc": "Calculator", "how": "How it works", "faq": "FAQ", "brandSub": "LLM cost calculator"},
    "ja": {"calc": "計算ツール", "how": "計算方法", "faq": "よくある質問", "brandSub": "LLM 料金計算"},
    "ko": {"calc": "계산기", "how": "계산 방식", "faq": "자주 묻는 질문", "brandSub": "LLM 비용 계산"},
}

CONTENT = {
    "en": {
        "lang": "en", "htmlLang": "en", "locale": "en_US", "path": "", "hreflang": "en",
        "title": "LLM API Cost Calculator — OpenAI, Claude & Gemini Token Pricing (2026)",
        "description": "Free LLM API cost calculator. Estimate monthly spend for GPT-6.3 Astra, Claude Fable 5.2, Gemini 4 Carbon and 19 more models — with prompt caching, Batch API discounts and USD / JPY / KRW. Prices verified Dec 26, 2026.",
        "keywords": "LLM API cost calculator, OpenAI API pricing calculator, Claude API cost calculator, Gemini API pricing calculator, token cost calculator, GPT-6.3 Astra pricing, Claude Fable 5.2 price, Gemini 4 Carbon price, prompt caching calculator, Batch API discount",
        "ogTitle": "LLM API Cost Calculator — 23 models, cache & batch pricing",
        "ogDescription": "See what your AI workload costs on OpenAI, Anthropic and Google models. Prompt caching, Batch API 50% discount, USD/JPY/KRW. Free and instant.",
        "eyebrow": "Free · No sign-up · Runs in your browser",
        "h1": "LLM API cost calculator",
        "lead": "Estimate what your AI workload costs on OpenAI, Anthropic and Google models — with prompt caching, Batch API discounts, and USD / JPY / KRW conversion. Every calculation runs in your browser; nothing you type is sent anywhere.",
        "heroNote": "Standard list prices in USD per 1M tokens, verified December 26, 2026 against each provider's official pricing page.",
        "panelTitle": "Your workload",
        "panelSub": "Change any number — the table updates instantly.",
        "lblRequests": "Requests per month",
        "hintRequests": "Total API calls in a month.",
        "lblInput": "Input tokens per request",
        "hintInput": "System prompt + context + user message.",
        "lblOutput": "Output tokens per request",
        "hintOutput": "The answer, including reasoning (thinking) tokens.",
        "lblCache": "Cached input share",
        "hintCache": "Part of the input served from the prompt cache, billed at the cheaper cache-read rate.",
        "lblBatch": "Batch API (50% off)",
        "subBatch": "For non-urgent jobs; results usually within 24 hours.",
        "lblCurrency": "Display currency",
        "fxPrefix": "1 USD =",
        "reset": "Reset to defaults",
        "resultsTitle": f"Monthly cost across {TOTAL_MODELS} models",
        "resultsSub": "Sorted from cheapest to most expensive. Prices are per 1M tokens in USD; costs are shown in your chosen currency.",
        "colModel": "Model", "colInput": "Input /1M", "colCache": "Cache /1M", "colOutput": "Output /1M",
        "colPerReq": "Per request", "colPerMonth": "Per month", "colPerYear": "Per year",
        "filterAll": "All models", "sortLabel": "Sort",
        "sortMonthly": "Monthly cost (low to high)", "sortInput": "Input price", "sortOutput": "Output price", "sortName": "Name (A–Z)",
        "tableNote": "**How to read this table:** Input, cache-read and output prices are USD per 1M tokens. A row marked **Long context** means the request is large enough that the provider's higher long-context rate is billed on the whole request. Cache writes, cache storage, tool fees (e.g. web search), image and audio tokens, taxes and negotiated discounts are not included. Batch pricing is shown as a flat 50% discount for all three providers.",
        "pricingKicker": "Pricing data",
        "pricingH2": "Model prices (USD per 1M tokens)",
        "pricingP": "List prices from the official pricing pages, collected on December 26, 2026. All three providers offer a 50% Batch API discount on the models below.",
        "staticModel": "Model", "staticProvider": "Provider", "staticInput": "Input", "staticCache": "Cache read", "staticOutput": "Output", "staticLong": "Long context (above threshold)",
        "pricingNote": "**Scheduled changes:** Gemini 3.8 Flash and Gemini 3.6 Flash double to $1.50 input / $7.50 output (cache read $0.15) on January 1, 2027. From January 12, 2027, Gemini 4 cache writes cost 1.25× the input rate. Anthropic's Claude 4.7-and-later tokenizer produces about 30% more tokens for the same text than older models. Sources: OpenAI API pricing, Claude Platform pricing docs, Gemini Developer API pricing.",
        "methodKicker": "How it works",
        "methodH2": "How your LLM API bill is calculated",
        "methodP": "Every provider in this calculator bills per token, with input and output priced separately and cached input priced lower. The calculator applies the same formula to all 23 models:",
        "formula": "cost per request = ( uncached input tokens × input price\n                   + cached input tokens  × cache-read price\n                   + output tokens        × output price ) ÷ 1,000,000\n                   × 0.5 when Batch API is on\n\nmonthly cost = cost per request × requests per month",
        "methodBullets": [
            "**Input tokens** include your system prompt, conversation history, retrieved context and the user message.",
            "**Output tokens** include reasoning or thinking tokens, which providers bill at the output rate.",
            "**Prompt caching**: the cached share of input is billed at the cache-read price — about 5–10% of the input price for most models (2.5% on Claude Fable 5.2). Cache writes and storage are excluded.",
            "**Long context**: once input crosses the threshold, the provider's long-context rate applies to the entire request — GPT models above 272,000 tokens, Claude Haiku 5.5 above 100,000, and Gemini 3.1 Pro Preview above 200,000. Other models have one price.",
            "**Batch API**: all three providers take 50% off for asynchronous batch jobs.",
            "**Currency**: JPY and KRW use a reference rate you can edit. Your card issuer's rate and fees will differ.",
        ],
        "saveKicker": "Cost control",
        "saveH2": "Six ways to lower your LLM API bill",
        "saveItems": [
            ("Use the prompt cache", "Put anything that repeats — system prompt, tool definitions, documents — first and keep it identical, so later calls read it at the cache-read rate instead of the input rate."),
            ("Batch what can wait", "Non-urgent jobs such as overnight summaries, backfills and evaluations run at 50% off through the Batch API on all three providers."),
            ("Route by task", "Send classification and extraction to a low-cost model such as GPT-6 Luna, Claude Haiku 5.5 or Gemini 3.1 Flash-Lite, and save flagship models for work that needs them."),
            ("Cap output tokens", "Output costs 4–5× the input price on most flagship models. Setting max output tokens and trimming verbose prompts often saves more than switching models."),
            ("Watch the long-context threshold", "Crossing 272K tokens (GPT), 100K (Claude Haiku 5.5) or 200K (Gemini 3.1 Pro Preview) re-prices the whole request. Retrieve less context when you can."),
            ("Count reasoning tokens", "Thinking tokens are billed as output. If a reasoning model is verbose, lower its reasoning effort or budget."),
        ],
        "tokenKicker": "Token cheat sheet",
        "tokenH2": "How many tokens is your text?",
        "tokenCards": [
            ("English", "About 4 characters per token, or roughly 0.75 words."),
            ("Japanese", "Roughly 0.7–1 token per character — about 1.4–2× the tokens of the same content in English."),
            ("Claude 4.7 and newer", "These models count about 30% more tokens for the same text than earlier Claude models."),
        ],
        "tokenCard4": ("Code, URLs, emoji", "Numbers vary widely. Check the usage field in the API response for exact counts."),
        "faqKicker": "FAQ",
        "faqH2": "Frequently asked questions",
        "faq": [
            ("How do I calculate LLM API cost?",
             "Multiply input tokens by the input price, cached input tokens by the cache-read price, and output tokens by the output price; divide by 1,000,000 and multiply by the number of requests. If you use the Batch API, halve the result. That is exactly what this calculator does for every model in the table."),
            ("How much does 1,000 requests cost?",
             "At the default workload of 2,000 input and 500 output tokens per request, 1,000 requests cost from about $0.45 on GPT-6 Luna or Claude Haiku 5.5 up to $36 on GPT-6.3 Astra, GPT-6.2 Astra or Claude Fable 5.2 at standard rates. Caching and batch discounts lower those figures."),
            ("Which LLM API is the cheapest?",
             "At standard short-context rates, GPT-6 Luna and Claude Haiku 5.5 tie at $0.10 input / $0.50 output per 1M tokens. Gemini 3.1 Flash-Lite is $0.25 / $1.50 and Gemini 3.5 Flash-Lite is $0.30 / $2.50. The cheapest model for your workload also depends on how much input you cache and how long your outputs are."),
            ("How much does prompt caching save?",
             "Cache reads are billed at a fraction of the input price: 5% on most OpenAI models, Claude Opus 5.6, Claude Sonnet 5.6 and Gemini 4 models; 10% on Claude Haiku 5.5, GPT-6 Luna and Gemini 3.1 Flash-Lite; and 2.5% on Claude Fable 5.2. Move the cached-input slider to see the effect. Cache writes and storage fees are not included in this estimate."),
            ("Does the Batch API really cut the price in half?",
             "Yes. OpenAI, Anthropic and Google all discount asynchronous batch jobs by 50%, and results usually arrive within 24 hours. Turn on the Batch API switch to see batch pricing for every model. Some special models are not available for batch processing, so confirm on the provider's pricing page before planning around it."),
            ("When does a long-context rate apply?",
             "When a single request exceeds the model's threshold, the higher rate applies to all tokens in that request: GPT models above 272,000 input tokens (GPT-6.3 Astra goes from $8 / $40 to $16 / $60 per 1M), Claude Haiku 5.5 above 100,000 tokens ($0.10 / $0.50 becomes $0.50 / $2.50) and Gemini 3.1 Pro Preview above 200,000 tokens ($2 / $12 becomes $4 / $18). The calculator switches automatically and marks the row Long context."),
            ("How many tokens is my prompt?",
             "As a rough guide, English is about 4 characters per token and Japanese is roughly 0.7–1 token per character. Claude 4.7 and later models use a newer tokenizer that produces about 30% more tokens for the same text. Code, URLs and emoji vary widely, so check the usage field in the API response for exact counts."),
            ("Are these prices current?",
             "Prices were verified on December 26, 2026 from each provider's official pricing page. Known scheduled changes are listed above — Gemini 3.8 Flash and 3.6 Flash double on January 1, 2027. Providers change prices often, so confirm on the official page before committing to a budget."),
            ("Is my data sent anywhere?",
             "No. The calculator is a static page: all calculations run in your browser with JavaScript, and your inputs are kept only in your browser's local storage so they are restored on your next visit. Nothing is uploaded."),
        ],
        "footerAbout": "TokenTally is a free, independent LLM API cost calculator for developers, founders and finance teams. It is not affiliated with OpenAI, Anthropic or Google. Prices are list prices and estimates only — check your invoice or the official pricing pages before making decisions.",
        "footerSourcesH": "Pricing sources",
        "footerChecked": "All sources checked December 26, 2026.",
        "footerPageH": "On this page",
        "footerLangH": "Languages",
        "footerBottom": "© 2026 TokenTally · Estimates only, not billing advice.",
        "langNames": {"en": "English", "ja": "日本語", "ko": "한국어"},
        "defaultCurrency": "USD",
    },
    "ja": {
        "lang": "ja", "htmlLang": "ja", "locale": "ja_JP", "path": "ja/", "hreflang": "ja",
        "title": "LLM API 料金計算ツール｜GPT・Claude・Gemini のトークン費用を円で試算（2026年12月）",
        "description": "GPT-6.3 Astra・Claude Fable 5.2・Gemini 4 Carbon など23モデルのAPI料金を、プロンプトキャッシュ・Batch API 50%割引・円換算に対応して試算できる無料ツール。2026年12月26日時点の公式料金で計算。登録不要、ブラウザ内だけで動作します。",
        "keywords": "LLM API 料金 計算, AI API 料金 比較, ChatGPT API 料金 計算, Claude API 料金, Gemini API 料金, トークン 料金 計算, GPT-6.3 Astra 料金, Claude Fable 5.2, Gemini 4 Carbon, プロンプトキャッシュ, Batch API 割引, 円 換算",
        "ogTitle": "LLM API 料金計算ツール｜23モデルを円で比較",
        "ogDescription": "GPT・Claude・Gemini のAPI費用をトークン数から試算。プロンプトキャッシュ、Batch API 50%割引、円換算に対応。無料・登録不要。",
        "eyebrow": "無料・登録不要・ブラウザ内で完結",
        "h1": "LLM API 料金計算ツール",
        "lead": "OpenAI・Anthropic・Google の23モデルについて、月あたりの API 費用をトークン数から試算します。プロンプトキャッシュ、Batch API の50%割引、ドル・円・ウォン換算に対応。計算はすべてブラウザ内で行われ、入力した内容はどこにも送信されません。",
        "heroNote": "米ドル建ての標準料金（100万トークンあたり）を、2026年12月26日に各社公式料金ページで確認したものです。",
        "panelTitle": "利用量を入力",
        "panelSub": "数字を変えると、結果はその場で更新されます。",
        "lblRequests": "月のリクエスト数",
        "hintRequests": "1か月に API を呼び出す回数。",
        "lblInput": "1リクエストあたりの入力トークン",
        "hintInput": "システムプロンプト＋文脈＋ユーザーのメッセージ。",
        "lblOutput": "1リクエストあたりの出力トークン",
        "hintOutput": "回答のトークン数（推論・思考トークンを含む）。",
        "lblCache": "キャッシュ済み入力の割合",
        "hintCache": "入力のうちプロンプトキャッシュから読み込む割合。割安なキャッシュ読み込み単価で計算されます。",
        "lblBatch": "Batch API（50%オフ）",
        "subBatch": "急がない処理向け。通常24時間以内に結果が返ります。",
        "lblCurrency": "表示通貨",
        "fxPrefix": "1 USD =",
        "reset": "初期値に戻す",
        "resultsTitle": f"{TOTAL_MODELS}モデルの月額費用",
        "resultsSub": "安い順に並んでいます。単価は100万トークンあたりの米ドル、費用は選択した通貨で表示します。",
        "colModel": "モデル", "colInput": "入力 /100万", "colCache": "キャッシュ /100万", "colOutput": "出力 /100万",
        "colPerReq": "1回あたり", "colPerMonth": "月額", "colPerYear": "年額",
        "filterAll": "すべて", "sortLabel": "並び替え",
        "sortMonthly": "月額が安い順", "sortInput": "入力単価", "sortOutput": "出力単価", "sortName": "名前順",
        "tableNote": "**表の見方：** 入力・キャッシュ読込・出力の単価は100万トークンあたりの米ドルです。**長文料金** の印が付いた行は、1リクエストの入力がしきい値を超えたため、リクエスト全体に割高な長文料金が適用されています。キャッシュ書き込み・保存料、ツール利用料（Web検索など）、画像・音声トークン、税金、個別割引は含みません。Batch は3社とも50%割引として計算しています。",
        "pricingKicker": "料金データ",
        "pricingH2": "モデル別料金（100万トークンあたり・米ドル）",
        "pricingP": "各社の公式料金ページから2026年12月26日に取得した標準料金です。下記の全モデルで Batch API の50%割引が利用できます。",
        "staticModel": "モデル", "staticProvider": "提供元", "staticInput": "入力", "staticCache": "キャッシュ読込", "staticOutput": "出力", "staticLong": "長文料金（しきい値超）",
        "pricingNote": "**予定されている変更：** Gemini 3.8 Flash と 3.6 Flash は2027年1月1日から入力 $1.50／出力 $7.50（キャッシュ読込 $0.15）に値上げされます。2027年1月12日からは Gemini 4 系のキャッシュ書き込みが入力単価の1.25倍になります。また Claude 4.7 以降のトークナイザーは、同じ文章でも従来モデルより約30%多くトークンを数えます。出典：OpenAI API Pricing／Claude Platform Pricing／Gemini Developer API Pricing。",
        "methodKicker": "計算方法",
        "methodH2": "LLM API の料金はこう計算します",
        "methodP": "このツールの23モデルはすべて、トークン単位の従量課金です。入力と出力で単価が異なり、キャッシュから読み込んだ入力は割安な単価になります。計算式は全モデル共通です。",
        "formula": "1リクエストの費用 = （ キャッシュ外の入力トークン × 入力単価\n                 ＋ キャッシュ読込トークン × キャッシュ読込単価\n                 ＋ 出力トークン         × 出力単価 ）÷ 100万\n                 × Batch API 利用時は 0.5\n\n月額 = 1リクエストの費用 × 月のリクエスト数",
        "methodBullets": [
            "**入力トークン** には、システムプロンプト、会話履歴、検索した文脈、ユーザーのメッセージが含まれます。",
            "**出力トークン** には推論・思考トークンも含まれ、出力単価で課金されます。",
            "**プロンプトキャッシュ**：キャッシュから読む入力はキャッシュ読込単価で課金されます。多くのモデルで入力単価の5〜10%（Claude Fable 5.2 は2.5%）です。キャッシュ書き込みと保存料は含みません。",
            "**長文料金**：入力がしきい値を超えると、リクエスト全体に長文料金が適用されます。GPT系は272,000トークン超、Claude Haiku 5.5 は100,000超、Gemini 3.1 Pro Preview は200,000超。それ以外のモデルは単一料金です。",
            "**Batch API**：3社とも非同期のバッチ処理は50%割引です。",
            "**通貨換算**：円・ウォンは編集できる参考レートで換算しています。カード会社のレートや手数料とは異なります。",
        ],
        "saveKicker": "コスト管理",
        "saveH2": "API 代を下げる6つの方法",
        "saveItems": [
            ("プロンプトキャッシュを使う", "繰り返す部分（システムプロンプト、ツール定義、資料）を前にまとめ、毎回同じ内容にする。2回目以降は入力単価ではなくキャッシュ読込単価で課金されます。"),
            ("待てる処理はバッチに回す", "夜間の要約、過去データの一括処理、評価などは、Batch API なら3社とも半額です。"),
            ("用途でモデルを分ける", "分類や抽出は GPT-6 Luna、Claude Haiku 5.5、Gemini 3.1 Flash-Lite などの低価格モデルへ。最上位モデルは本当に必要な処理だけに使う。"),
            ("出力トークンを抑える", "上位モデルは出力単価が入力単価の4〜5倍です。最大出力トークンの設定や、くどい指示文の見直しは、モデルを替えるより効くことがあります。"),
            ("長文しきい値に注意する", "GPTは272K、Claude Haiku 5.5 は100K、Gemini 3.1 Pro Preview は200Kを超えると、リクエスト全体が割高になります。渡す文脈を削れるときは削る。"),
            ("思考トークンを数える", "推論モデルの思考トークンは出力として課金されます。冗長なら推論量（reasoning effort）を下げるか上限を設けます。"),
        ],
        "tokenKicker": "トークンの目安",
        "tokenH2": "文章は何トークンになる？",
        "tokenCards": [
            ("英語", "およそ4文字で1トークン（約0.75語）。"),
            ("日本語", "1文字あたり約0.7〜1トークン。同じ内容の英語より1.4〜2倍ほど多くなります。"),
            ("Claude 4.7 以降", "同じ文章でも従来モデルより約30%多くトークンを数えます。"),
        ],
        "tokenCard4": ("コード・URL・絵文字", "変動が大きいため、正確な数は API レスポンスの usage で確認してください。"),
        "faqKicker": "よくある質問",
        "faqH2": "よくある質問",
        "faq": [
            ("LLM API の料金はどう計算しますか？",
             "入力トークン×入力単価＋キャッシュ読込トークン×キャッシュ読込単価＋出力トークン×出力単価を出し、100万で割ってリクエスト数を掛けます。Batch API を使う場合はさらに半分にします。このツールは表の全モデルを同じ式で計算しています。"),
            ("1,000リクエストの費用はどのくらい？",
             "初期条件（1回あたり入力2,000・出力500トークン）では、1,000リクエストの費用は GPT-6 Luna や Claude Haiku 5.5 の約0.45ドルから、GPT-6.3 Astra・GPT-6.2 Astra・Claude Fable 5.2 の36ドルまで幅があります。キャッシュやバッチを使うと下がります。"),
            ("一番安い LLM API はどれ？",
             "通常の短い文脈では、GPT-6 Luna と Claude Haiku 5.5 が入力 $0.10／出力 $0.50（100万トークンあたり）で同額です。Gemini 3.1 Flash-Lite は $0.25／$1.50、Gemini 3.5 Flash-Lite は $0.30／$2.50 です。実際に安いモデルは、キャッシュの割合や出力の長さでも変わります。"),
            ("プロンプトキャッシュでいくら節約できますか？",
             "キャッシュからの読み込みは入力単価の一部で済みます。OpenAI の大半・Claude Opus 5.6／Sonnet 5.6・Gemini 4 は5%、Claude Haiku 5.5・GPT-6 Luna・Gemini 3.1 Flash-Lite は10%、Claude Fable 5.2 は2.5%です。キャッシュ読み込みのスライダーを動かすと効果がわかります。キャッシュの書き込み・保存料は含みません。"),
            ("Batch API は本当に半額になりますか？",
             "はい。OpenAI・Anthropic・Google はいずれも非同期のバッチ処理を50%割引にしています（結果は通常24時間以内）。Batch のスイッチをオンにすると全モデルのバッチ料金を確認できます。一部の特殊なモデルは対象外のことがあるため、計画前に公式ページで確認してください。"),
            ("長文料金はいつ適用されますか？",
             "1リクエストの入力がしきい値を超えると、そのリクエストの全トークンに割高な料金が適用されます。GPT系は272,000トークン超（例：GPT-6.3 Astra は $8／$40 から $16／$60）、Claude Haiku 5.5 は100,000超（$0.10／$0.50 が $0.50／$2.50）、Gemini 3.1 Pro Preview は200,000超（$2／$12 が $4／$18）です。ツールは自動で切り替え、「長文料金」の印を付けます。"),
            ("プロンプトは何トークンくらい？",
             "目安として、英語は約4文字で1トークン、日本語は1文字あたり約0.7〜1トークンです。Claude 4.7 以降のトークナイザーは同じ文章で約30%多く数えます。コード・URL・絵文字は変動が大きいため、正確な数は API の usage で確認してください。"),
            ("料金は最新ですか？",
             "2026年12月26日に各社の公式料金ページで確認しました。予定されている変更は上に記載のとおりで、Gemini 3.8 Flash と 3.6 Flash は2027年1月1日から倍になります。料金は頻繁に見直されるため、予算を決める前に公式ページで確認してください。"),
            ("入力したデータは送信されますか？",
             "いいえ。このツールは静的ページで、計算はすべてブラウザ内の JavaScript で完結します。入力値はブラウザのローカルストレージにだけ保存され、次回訪問時に復元されます。どこにも送信されません。"),
        ],
        "footerAbout": "TokenTally は、開発者・経営者・財務担当者のための無料・独立の LLM API 料金計算ツールです。OpenAI・Anthropic・Google とは提携していません。表示は定価ベースの概算です。契約や予算の判断の前に、請求書または各社公式の料金ページでご確認ください。",
        "footerSourcesH": "料金の出典",
        "footerChecked": "2026年12月26日確認。",
        "footerPageH": "このページ",
        "footerLangH": "言語",
        "footerBottom": "© 2026 TokenTally · 概算であり、請求額を保証するものではありません。",
        "langNames": {"en": "English", "ja": "日本語", "ko": "한국어"},
        "defaultCurrency": "JPY",
    },
    "ko": {
        "lang": "ko", "htmlLang": "ko", "locale": "ko_KR", "path": "ko/", "hreflang": "ko",
        "title": "LLM API 비용 계산기 — OpenAI·Claude·Gemini 토큰 요금 계산 (2026)",
        "description": "GPT-6.3 Astra, Claude Fable 5.2, Gemini 4 Carbon 등 23개 모델의 API 비용을 프롬프트 캐시·Batch API 50% 할인·원/달러/엔 환산까지 반영해 계산하는 무료 도구. 2026년 12월 26일 공식 가격 기준. 가입 없이 브라우저에서 바로 계산합니다.",
        "keywords": "LLM API 비용 계산기, 챗GPT API 가격 계산, Claude API 요금, Gemini API 가격, 토큰 비용 계산기, GPT-6.3 Astra 가격, Claude Fable 5.2, Gemini 4 Carbon, 프롬프트 캐시 절약, Batch API 할인, AI API 요금 계산",
        "ogTitle": "LLM API 비용 계산기 — 23개 모델, 캐시·배치 요금 반영",
        "ogDescription": "OpenAI·Anthropic·Google 모델의 API 비용을 토큰 사용량으로 계산하세요. 프롬프트 캐시, Batch 50% 할인, 원/달러 환산 지원. 무료·가입 불필요.",
        "eyebrow": "무료 · 가입 불필요 · 브라우저에서 실행",
        "h1": "LLM API 비용 계산기",
        "lead": "OpenAI·Anthropic·Google의 23개 모델을 대상으로 월 API 비용을 토큰 사용량으로 계산합니다. 프롬프트 캐싱, Batch API 50% 할인, USD·JPY·KRW 환산을 지원합니다. 계산은 전부 브라우저에서 이루어지며 입력한 값은 어디에도 전송되지 않습니다.",
        "heroNote": "USD 기준 표준 정가(100만 토큰당)이며 2026년 12월 26일 각 사 공식 가격 페이지에서 확인했습니다.",
        "panelTitle": "사용량 입력",
        "panelSub": "숫자를 바꾸면 결과가 바로 갱신됩니다.",
        "lblRequests": "월 요청 수",
        "hintRequests": "한 달 동안 API를 호출하는 횟수.",
        "lblInput": "요청당 입력 토큰",
        "hintInput": "시스템 프롬프트 + 문맥 + 사용자 메시지.",
        "lblOutput": "요청당 출력 토큰",
        "hintOutput": "응답 토큰 수(추론·생각 토큰 포함).",
        "lblCache": "캐시 입력 비율",
        "hintCache": "입력 중 프롬프트 캐시에서 읽어오는 비율. 더 싼 캐시 읽기 단가로 계산됩니다.",
        "lblBatch": "Batch API (50% 할인)",
        "subBatch": "급하지 않은 작업용. 보통 24시간 이내에 결과가 반환됩니다.",
        "lblCurrency": "표시 통화",
        "fxPrefix": "1 USD =",
        "reset": "기본값으로 초기화",
        "resultsTitle": f"{TOTAL_MODELS}개 모델의 월 비용",
        "resultsSub": "저렴한 순서입니다. 단가는 100만 토큰당 USD, 비용은 선택한 통화로 표시합니다.",
        "colModel": "모델", "colInput": "입력 /100만", "colCache": "캐시 /100만", "colOutput": "출력 /100만",
        "colPerReq": "요청당", "colPerMonth": "월 비용", "colPerYear": "연 비용",
        "filterAll": "전체", "sortLabel": "정렬",
        "sortMonthly": "월 비용 낮은 순", "sortInput": "입력 단가", "sortOutput": "출력 단가", "sortName": "이름순",
        "tableNote": "**표 읽는 법:** 입력·캐시 읽기·출력 단가는 100만 토큰당 USD입니다. **장문 요금** 배지가 붙은 행은 요청의 입력이 기준선을 넘어 요청 전체에 더 비싼 장문 요금이 적용된 것입니다. 캐시 쓰기·저장 비용, 도구 사용료(웹 검색 등), 이미지·오디오 토큰, 세금, 개별 할인은 포함하지 않았습니다. Batch 가격은 세 제공자 모두 50% 할인으로 계산했습니다.",
        "pricingKicker": "가격 데이터",
        "pricingH2": "모델별 가격 (100만 토큰당 USD)",
        "pricingP": "각 사 공식 가격 페이지에서 2026년 12월 26일에 수집한 표준 정가입니다. 아래 모든 모델은 Batch API 50% 할인을 지원합니다.",
        "staticModel": "모델", "staticProvider": "제공자", "staticInput": "입력", "staticCache": "캐시 읽기", "staticOutput": "출력", "staticLong": "장문 요금(기준선 초과)",
        "pricingNote": "**예정된 변경:** Gemini 3.8 Flash와 3.6 Flash는 2027년 1월 1일부터 입력 $1.50·출력 $7.50(캐시 읽기 $0.15)로 인상됩니다. 2027년 1월 12일부터 Gemini 4 캐시 쓰기는 입력 단가의 1.25배가 됩니다. 또한 Claude 4.7 이상의 토크나이저는 같은 텍스트를 이전 모델보다 약 30% 더 많은 토큰으로 셉니다. 출처: OpenAI API Pricing · Claude Platform Pricing · Gemini Developer API Pricing.",
        "methodKicker": "계산 방식",
        "methodH2": "LLM API 요금은 이렇게 계산합니다",
        "methodP": "이 계산기의 23개 모델은 모두 토큰 단위 종량제이며, 입력과 출력 단가가 다르고 캐시에서 읽은 입력은 더 싼 단가로 청구됩니다. 모든 모델에 같은 식을 적용합니다.",
        "formula": "요청당 비용 = ( 캐시 밖 입력 토큰 × 입력 단가\n             + 캐시 읽기 토큰 × 캐시 읽기 단가\n             + 출력 토큰      × 출력 단가 ) ÷ 1,000,000\n             × Batch API 사용 시 0.5\n\n월 비용 = 요청당 비용 × 월 요청 수",
        "methodBullets": [
            "**입력 토큰**에는 시스템 프롬프트, 대화 기록, 검색된 문맥, 사용자 메시지가 포함됩니다.",
            "**출력 토큰**에는 추론·생각 토큰이 포함되며 출력 단가로 청구됩니다.",
            "**프롬프트 캐시**: 캐시에서 읽은 입력은 캐시 읽기 단가로 청구됩니다. 대부분 모델에서 입력 단가의 5~10%(Claude Fable 5.2는 2.5%)입니다. 캐시 쓰기와 저장 비용은 제외했습니다.",
            "**장문 요금**: 입력이 기준선을 넘으면 요청 전체에 장문 요금이 적용됩니다. GPT 계열 272,000토큰 초과, Claude Haiku 5.5 100,000 초과, Gemini 3.1 Pro Preview 200,000 초과이며 그 외 모델은 단일 요금입니다.",
            "**Batch API**: 세 제공자 모두 비동기 배치 작업에 50% 할인을 적용합니다.",
            "**환율**: JPY·KRW는 직접 수정할 수 있는 참고 환율로 환산합니다. 카드사 환율·수수료와는 다릅니다.",
        ],
        "saveKicker": "비용 관리",
        "saveH2": "API 비용을 줄이는 6가지 방법",
        "saveItems": [
            ("프롬프트 캐시 활용", "반복되는 부분(시스템 프롬프트, 도구 정의, 문서)을 앞쪽에 두고 매번 똑같이 유지하세요. 다음 호출부터 입력 단가 대신 캐시 읽기 단가로 청구됩니다."),
            ("기다려도 되는 작업은 배치로", "야간 요약, 과거 데이터 일괄 처리, 평가 작업은 Batch API로 50% 할인을 받으세요."),
            ("용도별로 모델 나누기", "분류·추출은 GPT-6 Luna, Claude Haiku 5.5, Gemini 3.1 Flash-Lite 같은 저가 모델로 보내고, 최상위 모델은 꼭 필요한 작업에만 쓰세요."),
            ("출력 토큰 제한", "상위 모델은 출력 단가가 입력 단가의 4~5배입니다. 최대 출력 토큰을 설정하고 장황한 프롬프트를 다듬는 것이 모델을 바꾸는 것보다 더 많이 아낄 때가 많습니다."),
            ("장문 기준선 주의", "GPT 272K, Claude Haiku 5.5 100K, Gemini 3.1 Pro Preview 200K를 넘으면 요청 전체가 비싸집니다. 줄일 수 있는 문맥은 줄이세요."),
            ("생각 토큰도 계산", "추론 모델의 생각 토큰은 출력으로 청구됩니다. 장황하면 추론 강도(reasoning effort)를 낮추거나 상한을 두세요."),
        ],
        "tokenKicker": "토큰 감각",
        "tokenH2": "내 텍스트는 토큰이 몇 개일까?",
        "tokenCards": [
            ("영어", "대략 4글자에 1토큰(약 0.75단어)."),
            ("일본어", "글자당 약 0.7~1토큰으로 같은 내용의 영어보다 1.4~2배 많아집니다."),
            ("Claude 4.7 이상", "같은 텍스트도 이전 모델보다 약 30% 더 많은 토큰으로 셉니다."),
        ],
        "tokenCard4": ("코드·URL·이모지", "편차가 커서 정확한 수치는 API 응답의 usage에서 확인하세요."),
        "faqKicker": "자주 묻는 질문",
        "faqH2": "자주 묻는 질문",
        "faq": [
            ("LLM API 비용은 어떻게 계산하나요?",
             "입력 토큰×입력 단가 + 캐시 읽기 토큰×캐시 읽기 단가 + 출력 토큰×출력 단가를 구한 뒤 100만으로 나누고 요청 수를 곱합니다. Batch API를 쓰면 결과를 절반으로 합니다. 이 계산기는 표의 모든 모델에 같은 식을 적용합니다."),
            ("1,000건 요청은 얼마인가요?",
             "기본 조건(요청당 입력 2,000·출력 500토큰)에서 1,000건 비용은 GPT-6 Luna·Claude Haiku 5.5의 약 $0.45부터 GPT-6.3 Astra·GPT-6.2 Astra·Claude Fable 5.2의 $36까지 차이가 납니다. 캐시와 배치 할인을 쓰면 더 낮아집니다."),
            ("가장 싼 LLM API는 무엇인가요?",
             "표준 단문맥 기준으로 GPT-6 Luna와 Claude Haiku 5.5가 입력 $0.10·출력 $0.50(100만 토큰당)으로 공동 최저입니다. Gemini 3.1 Flash-Lite는 $0.25·$1.50, Gemini 3.5 Flash-Lite는 $0.30·$2.50입니다. 실제로 싼 모델은 캐시 비율과 출력 길이에 따라 달라집니다."),
            ("프롬프트 캐시로 얼마나 아낄 수 있나요?",
             "캐시 읽기는 입력 단가의 일부만 냅니다. OpenAI 대부분·Claude Opus 5.6/Sonnet 5.6·Gemini 4는 5%, Claude Haiku 5.5·GPT-6 Luna·Gemini 3.1 Flash-Lite는 10%, Claude Fable 5.2는 2.5%입니다. 캐시 입력 슬라이더를 움직여 효과를 확인해 보세요. 캐시 쓰기·저장 비용은 포함되지 않습니다."),
            ("Batch API는 정말 반값인가요?",
             "네. OpenAI·Anthropic·Google 모두 비동기 배치 작업을 50% 할인합니다(결과는 보통 24시간 이내). Batch 스위치를 켜면 모든 모델의 배치 요금을 볼 수 있습니다. 일부 특수 모델은 지원하지 않을 수 있으니 계획 전 공식 페이지에서 확인하세요."),
            ("장문 요금은 언제 적용되나요?",
             "한 요청의 입력이 기준선을 넘으면 그 요청의 모든 토큰에 더 비싼 요금이 적용됩니다. GPT 계열은 272,000토큰 초과(예: GPT-6.3 Astra $8/$40 → $16/$60), Claude Haiku 5.5는 100,000 초과($0.10/$0.50 → $0.50/$2.50), Gemini 3.1 Pro Preview는 200,000 초과($2/$12 → $4/$18)입니다. 계산기가 자동으로 전환하며 '장문 요금' 배지를 붙입니다."),
            ("프롬프트는 토큰이 몇 개인가요?",
             "대략 영어는 4글자당 1토큰, 일본어는 글자당 0.7~1토큰입니다. Claude 4.7 이상 토크나이저는 같은 텍스트를 약 30% 더 많이 셉니다. 코드·URL·이모지는 편차가 크므로 정확한 수치는 API 응답의 usage를 확인하세요."),
            ("가격은 최신인가요?",
             "2026년 12월 26일 각 사 공식 가격 페이지에서 확인했습니다. 예정된 변경은 위에 적었으며 Gemini 3.8 Flash·3.6 Flash는 2027년 1월 1일부터 두 배가 됩니다. 가격은 자주 바뀌므로 예산을 정하기 전에 공식 페이지를 확인하세요."),
            ("입력한 데이터가 전송되나요?",
             "아니요. 정적 페이지이며 모든 계산은 브라우저의 JavaScript에서 처리됩니다. 입력값은 브라우저 로컬 스토리지에만 저장되어 다음 방문 때 복원되며 어디에도 전송되지 않습니다."),
        ],
        "footerAbout": "TokenTally는 개발자·창업자·재무 담당자를 위한 무료 독립 LLM API 비용 계산기입니다. OpenAI·Anthropic·Google과 제휴 관계가 없습니다. 표시 금액은 정가 기준 추정치이므로 계약·예산 결정 전에 청구서나 각 사 공식 가격 페이지를 확인하세요.",
        "footerSourcesH": "가격 출처",
        "footerChecked": "2026년 12월 26일 확인.",
        "footerPageH": "이 페이지",
        "footerLangH": "언어",
        "footerBottom": "© 2026 TokenTally · 추정치이며 실제 청구액을 보장하지 않습니다.",
        "langNames": {"en": "English", "ja": "日本語", "ko": "한국어"},
        "defaultCurrency": "KRW",
    },
}

# JS fallback strings for the dynamic table (must match assets/app.js STR)
JS_STR = {
    "en": {"lowest": "Lowest cost", "long": "Long context",
           "summary": "With <strong>{requests}</strong> requests a month at <strong>{inTok}</strong> input and <strong>{outTok}</strong> output tokens each, one month costs between <strong>{min}</strong> and <strong>{max}</strong> across {n} models.",
           "bestStat": "Cheapest per month", "highStat": "Most expensive per month", "spreadStat": "Cheapest vs priciest",
           "perRequestShort": "per request", "spreadSub": "{x}× difference", "shown": "Showing {shown} of {total} models", "empty": "No models match this filter."},
    "ja": {"lowest": "最安", "long": "長文料金",
           "summary": "月 <strong>{requests}</strong> 回、1回あたり入力 <strong>{inTok}</strong> トークン・出力 <strong>{outTok}</strong> トークンの場合、{n} モデルの月額は <strong>{min}</strong>〜<strong>{max}</strong> です。",
           "bestStat": "月額が最も安いモデル", "highStat": "月額が最も高いモデル", "spreadStat": "最安と最高の差",
           "perRequestShort": "1回あたり", "spreadSub": "{x}倍の差", "shown": "{total} モデル中 {shown} を表示", "empty": "条件に一致するモデルがありません。"},
    "ko": {"lowest": "최저 비용", "long": "장문 요금",
           "summary": "월 <strong>{requests}</strong>회, 요청당 입력 <strong>{inTok}</strong> 토큰·출력 <strong>{outTok}</strong> 토큰이면 {n}개 모델의 월 비용은 <strong>{min}</strong>~<strong>{max}</strong>입니다.",
           "bestStat": "월 비용 최저", "highStat": "월 비용 최고", "spreadStat": "최저 대 최고",
           "perRequestShort": "요청당", "spreadSub": "{x}배 차이", "shown": "{total}개 모델 중 {shown}개 표시", "empty": "조건에 맞는 모델이 없습니다."},
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def inline_md(text):
    """Convert **bold** to <strong> and escape the rest."""
    parts = re.split(r"(\*\*[^*]+\*\*)", text)
    out = []
    for p in parts:
        if p.startswith("**") and p.endswith("**") and len(p) > 4:
            out.append("<strong>" + html.escape(p[2:-2]) + "</strong>")
        else:
            out.append(html.escape(p))
    return "".join(out)


def strip_md(text):
    return text.replace("**", "")


def rel(lang, target):
    """Relative URL from a page of `lang` to target ('index', 'ja', 'ko', 'assets/..')."""
    depth = "" if lang == "en" else "../"
    return depth + target


def page_url(lang):
    c = CONTENT[lang]
    return BASE + "/" + c["path"]


def asset_url(path):
    return BASE + "/" + path


def js_json(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


# ---------------------------------------------------------------------------
# Assets: prices.js
# ---------------------------------------------------------------------------
def build_prices_js():
    models = []
    for m in MODELS:
        d = dict(id=m["id"], provider=m["provider"], name=m["name"],
                 input=m["input"], output=m["output"], cached=m["cached"], batch=True)
        if m.get("long"):
            d["contextThreshold"] = m["contextThreshold"]
            d["long"] = dict(input=m["long"]["input"], output=m["long"]["output"], cached=m["long"]["cached"])
        if m.get("note"):
            d["note"] = m["note"]
        models.append(d)
    data = {
        "verified": VERIFIED,
        "fx": FX,
        "providers": {
            "openai": {"name": "OpenAI", "url": SOURCES["openai"]},
            "anthropic": {"name": "Anthropic", "url": SOURCES["anthropic"]},
            "google": {"name": "Google", "url": SOURCES["google"]},
        },
        "models": models,
    }
    js = (
        "/* Generated by tools/build.py — do not edit by hand. */\n"
        "/* Standard list prices in USD per 1M tokens, verified " + VERIFIED + ". */\n"
        "(function (root, factory) {\n"
        "  if (typeof module === 'object' && module.exports) module.exports = factory();\n"
        "  else root.TOKENTALLY_DATA = factory();\n"
        "})(typeof self !== 'undefined' ? self : this, function () {\n"
        "  return " + json.dumps(data, ensure_ascii=False, indent=2) + ";\n"
        "});\n"
    )
    with open(os.path.join(APP, "assets", "prices.js"), "w", encoding="utf-8") as f:
        f.write(js)
    return data


# ---------------------------------------------------------------------------
# HTML
# ---------------------------------------------------------------------------
def static_rate_cell(m, field):
    v = m[field]
    return usd_rate(v)


def long_cell(m, lang):
    if not m.get("long"):
        return '<span aria-hidden="true">—</span>'
    th = threshold_label(m["contextThreshold"])
    L = m["long"]
    return f'{th}+: {usd_rate(L["input"])} / {usd_rate(L["output"])}'


def build_static_price_table(lang):
    c = CONTENT[lang]
    rows = []
    for m in MODELS:
        note = ""
        if m.get("note") == "priceUp2027":
            note = ' <span class="tier-note">↑ 2027-01-01</span>'
        rows.append(
            "<tr>"
            f'<td><div class="model-cell"><span class="prov-dot prov-{m["provider"]}"></span><span class="mname">{html.escape(m["name"])}</span>{note}</div></td>'
            f'<td>{PROVIDER_LABEL[m["provider"]]}</td>'
            f'<td>{usd_rate(m["input"])}</td>'
            f'<td>{usd_rate(m["cached"])}</td>'
            f'<td>{usd_rate(m["output"])}</td>'
            f'<td>{long_cell(m, lang)}</td>'
            "</tr>"
        )
    return (
        '<div class="static-wrap"><table class="static-table">'
        "<thead><tr>"
        f'<th>{c["staticModel"]}</th><th>{c["staticProvider"]}</th><th>{c["staticInput"]}</th><th>{c["staticCache"]}</th><th>{c["staticOutput"]}</th><th>{c["staticLong"]}</th>'
        "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>"
    )


def build_initial_tbody(lang):
    """Server-render the default scenario so the page is useful without JS."""
    c = CONTENT[lang]
    cur = c["defaultCurrency"]
    fx = {"USD": 1.0, "JPY": float(FX["JPY"]), "KRW": float(FX["KRW"])}
    rows = compare(10000, 2000, 500)
    js = JS_STR[lang]
    out = []
    for r in rows:
        badges = ""
        if r["is_cheapest"]:
            badges += f'<span class="badge best">{html.escape(js["lowest"])}</span>'
        if r["tier"] == "long":
            badges += f'<span class="badge long">{html.escape(js["long"])}</span>'
        bar = max(2, round(r["relative"] * 100))
        out.append(
            f'<tr class="prov-{r["provider"]}{" is-cheapest" if r["is_cheapest"] else ""}" data-model="{html.escape(r["id"])}">'
            f'<td><div class="model-cell"><span class="prov-dot prov-{r["provider"]}"></span><span class="mname">{html.escape(r["name"])}</span>{badges}</div></td>'
            f'<td class="num rate-cell col-rate">{usd_rate(r["rin"])}</td>'
            f'<td class="num rate-cell col-rate">{usd_rate(r["rcached"])}</td>'
            f'<td class="num rate-cell col-rate">{usd_rate(r["rout"])}</td>'
            f'<td class="num">{money(r["per_req"] * fx[cur], cur)}</td>'
            f'<td class="num cost-cell"><span class="v">{money(r["per_month"] * fx[cur], cur)}</span><span class="bar" style="width:{bar}%"></span></td>'
            f'<td class="num col-year">{money(r["per_year"] * fx[cur], cur)}</td>'
            "</tr>"
        )
    return "".join(out)


def build_initial_summary(lang):
    c = CONTENT[lang]
    cur = c["defaultCurrency"]
    fx = {"USD": 1.0, "JPY": float(FX["JPY"]), "KRW": float(FX["KRW"])}
    rows = compare(10000, 2000, 500)
    lo = money(rows[0]["per_month"] * fx[cur], cur)
    hi = money(rows[-1]["per_month"] * fx[cur], cur)
    tmpl = JS_STR[lang]["summary"]
    return (tmpl.replace("{requests}", "10,000").replace("{inTok}", "2,000").replace("{outTok}", "500")
            .replace("{min}", lo).replace("{max}", hi).replace("{n}", str(TOTAL_MODELS)))


def build_faq_html(lang):
    c = CONTENT[lang]
    out = []
    for q, a in c["faq"]:
        out.append(
            '<details class="faq">'
            f'<summary>{html.escape(q)}</summary>'
            f'<div class="faq-a"><p>{html.escape(a)}</p></div>'
            "</details>"
        )
    return "\n".join(out)


def build_faq_jsonld(lang):
    c = CONTENT[lang]
    entities = []
    for q, a in c["faq"]:
        entities.append({
            "@type": "Question",
            "name": q,
            "acceptedAnswer": {"@type": "Answer", "text": a},
        })
    return {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "inLanguage": c["htmlLang"],
        "mainEntity": entities,
    }


def build_webapp_jsonld(lang):
    c = CONTENT[lang]
    url = page_url(lang)
    return {
        "@context": "https://schema.org",
        "@type": "WebApplication",
        "name": "TokenTally — " + c["h1"],
        "url": url,
        "applicationCategory": "FinanceApplication",
        "operatingSystem": "Any modern web browser",
        "browserRequirements": "Requires JavaScript",
        "inLanguage": c["htmlLang"],
        "isAccessibleForFree": True,
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
        "description": c["description"],
        "featureList": [
            "Compare 23 OpenAI, Anthropic and Google LLM API models",
            "Prompt caching (cache-read) pricing",
            "Batch API 50% discount toggle",
            "Long-context pricing tiers",
            "USD, JPY and KRW display",
        ],
        "publisher": {"@type": "Organization", "name": "TokenTally", "url": BASE + "/"},
    }


def build_html(lang):
    c = CONTENT[lang]
    nav = NAV[lang]
    url = page_url(lang)
    r = lambda t: rel(lang, t)

    hreflang_links = []
    for l2 in ("en", "ja", "ko"):
        hreflang_links.append(f'<link rel="alternate" hreflang="{CONTENT[l2]["hreflang"]}" href="{page_url(l2)}">')
    hreflang_links.append(f'<link rel="alternate" hreflang="x-default" href="{page_url("en")}">')

    og_locales = []
    for l2 in ("en", "ja", "ko"):
        if l2 != lang:
            og_locales.append(f'<meta property="og:locale:alternate" content="{CONTENT[l2]["locale"]}">')

    lang_links = []
    for l2 in ("en", "ja", "ko"):
        href = r("") if l2 == "en" and lang != "en" else ("../" if l2 == "en" else r(l2 + "/"))
        if lang == "en":
            href = "" if l2 == "en" else l2 + "/"
        cur_attr = ' aria-current="page"' if l2 == lang else ""
        lang_links.append(f'<a href="{href or "./"}"{cur_attr} hreflang="{CONTENT[l2]["hreflang"]}">{CONTENT[l2]["langNames"][l2]}</a>')

    footer_lang_links = []
    for l2 in ("en", "ja", "ko"):
        if lang == "en":
            href = "./" if l2 == "en" else l2 + "/"
        else:
            href = "../" if l2 == "en" else "../" + l2 + "/"
        footer_lang_links.append(f'<li><a href="{href}" hreflang="{CONTENT[l2]["hreflang"]}">{CONTENT[l2]["langNames"][l2]}</a></li>')

    save_items = "\n".join(
        f'<div class="feature"><div class="num">{i + 1}</div><h3>{html.escape(t)}</h3><p>{html.escape(d)}</p></div>'
        for i, (t, d) in enumerate(c["saveItems"])
    )
    token_cards = list(c["tokenCards"])
    token_cards.append(c["tokenCard4"])
    token_html = "\n".join(
        f'<div class="feature"><h3>{html.escape(t)}</h3><p>{html.escape(d)}</p></div>' for t, d in token_cards
    )
    bullets = "\n".join(f"<li>{inline_md(b)}</li>" for b in c["methodBullets"])
    faq_json = js_json(build_faq_jsonld(lang))
    app_json = js_json(build_webapp_jsonld(lang))

    chips_requests = [1000, 10000, 100000, 1000000]
    chips_input = [500, 2000, 8000, 32000]
    chips_output = [200, 500, 2000, 8000]

    def chips_html(kind, values, labels=None):
        btns = []
        for i, v in enumerate(values):
            lab = labels[i] if labels else (str(v // 1000) + "K" if v >= 1000 else str(v))
            btns.append(f'<button type="button" class="chip" data-set="{kind}" data-val="{v}" aria-pressed="false">{lab}</button>')
        return "".join(btns)

    html_out = f"""<!DOCTYPE html>
<html lang="{c["htmlLang"]}" data-theme="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="robots" content="index,follow,max-image-preview:large">
<title>{html.escape(c["title"])}</title>
<meta name="description" content="{html.escape(c["description"])}">
<meta name="keywords" content="{html.escape(c["keywords"])}">
<link rel="canonical" href="{url}">
{chr(10).join(hreflang_links)}
<meta property="og:type" content="website">
<meta property="og:site_name" content="TokenTally">
<meta property="og:title" content="{html.escape(c["ogTitle"])}">
<meta property="og:description" content="{html.escape(c["ogDescription"])}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{asset_url("assets/og.png")}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:locale" content="{c["locale"]}">
{chr(10).join(og_locales)}
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{html.escape(c["ogTitle"])}">
<meta name="twitter:description" content="{html.escape(c["ogDescription"])}">
<meta name="twitter:image" content="{asset_url("assets/og.png")}">
<meta name="theme-color" content="#f4f6fa" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0a1020" media="(prefers-color-scheme: dark)">
<link rel="icon" href="{r("assets/favicon.svg")}" type="image/svg+xml">
<link rel="icon" href="{r("assets/favicon-32.png")}" sizes="32x32" type="image/png">
<link rel="apple-touch-icon" href="{r("assets/apple-touch-icon.png")}">
<link rel="stylesheet" href="{r("assets/style.css")}">
<script>(function(){{try{{var t=localStorage.getItem('tokentally.theme');if(t==='dark'||t==='light'){{document.documentElement.setAttribute('data-theme',t);}}else if(window.matchMedia&&window.matchMedia('(prefers-color-scheme: dark)').matches){{document.documentElement.setAttribute('data-theme','dark');}}}}catch(e){{}}}})();</script>
<meta name="google-adsense-account" content="{ADSENSE_CLIENT}">
<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={ADSENSE_CLIENT}" crossorigin="anonymous"></script>
<script type="application/ld+json">{app_json}</script>
<script type="application/ld+json">{faq_json}</script>
</head>
<body>

<header class="topbar">
  <div class="wrap topbar-inner">
    <a class="brand" href="{("./" if lang == "en" else "../")}">
      <svg class="brand-mark" viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="9" fill="var(--accent)"/><path d="M9 11.5h14M9 16h14M9 20.5h9" stroke="var(--accent-ink)" stroke-width="2.4" stroke-linecap="round"/><circle cx="22.5" cy="20.5" r="2.1" fill="var(--accent-ink)"/></svg>
      <span>TokenTally<small>{html.escape(nav["brandSub"])}</small></span>
    </a>
    <nav class="topnav" aria-label="Primary">
      <a href="#calculator">{html.escape(nav["calc"])}</a>
      <a href="#how">{html.escape(nav["how"])}</a>
      <a href="#faq">{html.escape(nav["faq"])}</a>
    </nav>
    <span class="topbar-spacer"></span>
    <nav class="lang-switch" aria-label="Language">{''.join(lang_links)}</nav>
    <button class="icon-btn" id="themeToggle" type="button" aria-label="Toggle dark mode" title="Toggle dark mode">◐</button>
  </div>
</header>

<main>
<div class="wrap">

  <section class="hero">
    <span class="eyebrow"><span class="dot"></span>{html.escape(c["eyebrow"])}</span>
    <h1>{html.escape(c["h1"])}</h1>
    <p class="lead">{html.escape(c["lead"])}</p>
    <p class="hero-note">{html.escape(c["heroNote"])}</p>
  </section>

  <section class="calc-grid" id="calculator" aria-label="{html.escape(c["panelTitle"])}">
    <form class="card panel" id="inputPanel" autocomplete="off" onsubmit="return false;">
      <h2 class="panel-title">{html.escape(c["panelTitle"])}</h2>
      <p class="panel-sub">{html.escape(c["panelSub"])}</p>

      <div class="field">
        <div class="field-head"><label class="field-label" for="req">{html.escape(c["lblRequests"])}</label></div>
        <input class="num-input" id="req" name="req" type="number" inputmode="numeric" min="0" max="1000000000000" step="1" value="10000">
        <div class="chips">{chips_html("requests", chips_requests)}</div>
        <p class="field-hint">{html.escape(c["hintRequests"])}</p>
      </div>

      <div class="field">
        <div class="field-head"><label class="field-label" for="inTok">{html.escape(c["lblInput"])}</label></div>
        <input class="num-input" id="inTok" name="inTok" type="number" inputmode="numeric" min="0" max="1000000000000" step="1" value="2000">
        <div class="chips">{chips_html("inputTokens", chips_input)}</div>
        <p class="field-hint">{html.escape(c["hintInput"])}</p>
      </div>

      <div class="field">
        <div class="field-head"><label class="field-label" for="outTok">{html.escape(c["lblOutput"])}</label></div>
        <input class="num-input" id="outTok" name="outTok" type="number" inputmode="numeric" min="0" max="1000000000000" step="1" value="500">
        <div class="chips">{chips_html("outputTokens", chips_output)}</div>
        <p class="field-hint">{html.escape(c["hintOutput"])}</p>
      </div>

      <div class="field">
        <div class="field-head"><label class="field-label" for="cache">{html.escape(c["lblCache"])}</label></div>
        <div class="range-row">
          <input id="cache" name="cache" type="range" min="0" max="100" step="5" value="0">
          <output class="range-val" id="cacheVal" for="cache">0%</output>
        </div>
        <p class="field-hint">{html.escape(c["hintCache"])}</p>
      </div>

      <div class="field">
        <label class="switch" for="batch">
          <input id="batch" name="batch" type="checkbox">
          <span class="track" aria-hidden="true"></span>
          <span class="switch-text">{html.escape(c["lblBatch"])}<small>{html.escape(c["subBatch"])}</small></span>
        </label>
      </div>

      <div class="field" style="margin-bottom:8px">
        <div class="field-head"><span class="field-label">{html.escape(c["lblCurrency"])}</span></div>
        <div class="seg" id="currency" role="group" aria-label="{html.escape(c["lblCurrency"])}">
          <button type="button" data-cur="USD" aria-pressed="false">USD</button>
          <button type="button" data-cur="JPY" aria-pressed="false">JPY</button>
          <button type="button" data-cur="KRW" aria-pressed="false">KRW</button>
        </div>
        <div class="fx-wrap" id="fxWrap" hidden>
          <div class="fx-line"><label for="fx">{html.escape(c["fxPrefix"])}</label><input class="num-input" id="fx" type="number" inputmode="decimal" min="1" step="0.01" value="162"><span id="fxCur">JPY</span></div>
        </div>
      </div>

      <button class="link-btn" id="reset" type="button">{html.escape(c["reset"])}</button>
    </form>

    <section class="card panel" aria-live="polite">
      <div class="results-head">
        <div>
          <h2 class="panel-title">{html.escape(c["resultsTitle"])}</h2>
          <p class="panel-sub" style="margin-bottom:0">{html.escape(c["resultsSub"])}</p>
        </div>
      </div>
      <p class="summary-line" id="summaryLine" style="margin-top:14px">{build_initial_summary(lang)}</p>
      <div class="stat-grid">
        <div class="stat best"><div class="k">{html.escape(JS_STR[lang]["bestStat"])}</div><div class="v" id="statBestVal">—</div><div class="s" id="statBestSub"></div></div>
        <div class="stat"><div class="k">{html.escape(JS_STR[lang]["highStat"])}</div><div class="v" id="statHighVal">—</div><div class="s" id="statHighSub"></div></div>
        <div class="stat"><div class="k">{html.escape(JS_STR[lang]["spreadStat"])}</div><div class="v" id="statSpreadVal">—</div><div class="s" id="statSpreadSub"></div></div>
      </div>

      <div class="toolbar">
        <div class="filter-chips" id="providerChips" role="group" aria-label="Provider filter">
          <button type="button" class="chip" data-provider="all" aria-pressed="true">{html.escape(c["filterAll"])} ({TOTAL_MODELS})</button>
          <button type="button" class="chip" data-provider="openai" aria-pressed="false">OpenAI ({PROVIDER_COUNTS["openai"]})</button>
          <button type="button" class="chip" data-provider="anthropic" aria-pressed="false">Anthropic ({PROVIDER_COUNTS["anthropic"]})</button>
          <button type="button" class="chip" data-provider="google" aria-pressed="false">Google ({PROVIDER_COUNTS["google"]})</button>
        </div>
        <div class="sort-wrap">
          <span class="sr-only" id="tableCount"></span>
          <label for="sort">{html.escape(c["sortLabel"])}</label>
          <select id="sort" class="select">
            <option value="monthly">{html.escape(c["sortMonthly"])}</option>
            <option value="input">{html.escape(c["sortInput"])}</option>
            <option value="output">{html.escape(c["sortOutput"])}</option>
            <option value="name">{html.escape(c["sortName"])}</option>
          </select>
        </div>
      </div>

      <div class="table-scroll">
        <table class="cost-table">
          <thead>
            <tr>
              <th scope="col">{html.escape(c["colModel"])}</th>
              <th scope="col" class="col-rate">{html.escape(c["colInput"])}</th>
              <th scope="col" class="col-rate">{html.escape(c["colCache"])}</th>
              <th scope="col" class="col-rate">{html.escape(c["colOutput"])}</th>
              <th scope="col">{html.escape(c["colPerReq"])}</th>
              <th scope="col">{html.escape(c["colPerMonth"])}</th>
              <th scope="col" class="col-year">{html.escape(c["colPerYear"])}</th>
            </tr>
          </thead>
          <tbody id="tableBody">{build_initial_tbody(lang)}</tbody>
        </table>
      </div>
      <p class="table-note">{inline_md(c["tableNote"])}</p>
    </section>
  </section>

  <section class="section" id="pricing">
    <div class="section-head">
      <p class="kicker">{html.escape(c["pricingKicker"])}</p>
      <h2>{html.escape(c["pricingH2"])}</h2>
      <p>{html.escape(c["pricingP"])}</p>
    </div>
    <div class="card table-card" style="margin-top:14px">
      {build_static_price_table(lang)}
    </div>
    <p class="table-note">{inline_md(c["pricingNote"])}</p>
  </section>

  <section class="section" id="how">
    <div class="section-head">
      <p class="kicker">{html.escape(c["methodKicker"])}</p>
      <h2>{html.escape(c["methodH2"])}</h2>
      <p>{html.escape(c["methodP"])}</p>
    </div>
    <pre class="formula" aria-label="formula">{html.escape(c["formula"])}</pre>
    <ul class="prose">{bullets}</ul>
  </section>

  <section class="section" id="save">
    <div class="section-head">
      <p class="kicker">{html.escape(c["saveKicker"])}</p>
      <h2>{html.escape(c["saveH2"])}</h2>
    </div>
    <div class="feature-grid">{save_items}</div>
  </section>

  <section class="section" id="tokens">
    <div class="section-head">
      <p class="kicker">{html.escape(c["tokenKicker"])}</p>
      <h2>{html.escape(c["tokenH2"])}</h2>
    </div>
    <div class="feature-grid" style="grid-template-columns:repeat(auto-fit,minmax(220px,1fr))">{token_html}</div>
  </section>

  <section class="section" id="faq">
    <div class="section-head">
      <p class="kicker">{html.escape(c["faqKicker"])}</p>
      <h2>{html.escape(c["faqH2"])}</h2>
    </div>
    <div class="faq-list">{build_faq_html(lang)}</div>
  </section>

</div>
</main>

<footer class="site-footer">
  <div class="wrap">
    <div class="footer-grid">
      <div>
        <h4>TokenTally</h4>
        <p class="disclaimer">{html.escape(c["footerAbout"])}</p>
      </div>
      <div>
        <h4>{html.escape(c["footerSourcesH"])}</h4>
        <ul>
          <li><a href="{SOURCES["openai"]}" rel="noopener nofollow" target="_blank">OpenAI API Pricing</a></li>
          <li><a href="{SOURCES["anthropic"]}" rel="noopener nofollow" target="_blank">Claude Platform Pricing</a></li>
          <li><a href="{SOURCES["google"]}" rel="noopener nofollow" target="_blank">Gemini Developer API Pricing</a></li>
        </ul>
        <p style="margin-top:8px">{html.escape(c["footerChecked"])}</p>
      </div>
      <div>
        <h4>{html.escape(c["footerLangH"])}</h4>
        <ul>{''.join(footer_lang_links)}</ul>
        <h4 style="margin-top:14px">{html.escape(c["footerPageH"])}</h4>
        <ul>
          <li><a href="#calculator">{html.escape(nav["calc"])}</a></li>
          <li><a href="#how">{html.escape(nav["how"])}</a></li>
          <li><a href="#faq">{html.escape(nav["faq"])}</a></li>
        </ul>
      </div>
    </div>
    <div class="footer-bottom">
      <span>{html.escape(c["footerBottom"])}</span>
      <span>Prices verified {VERIFIED}</span>
    </div>
  </div>
</footer>

<script>
window.TT_LOCALE = "{c["lang"]}";
window.TT_DEFAULT_CURRENCY = "{c["defaultCurrency"]}";
</script>
<script src="{r("assets/prices.js")}"></script>
<script src="{r("assets/calc.js")}"></script>
<script src="{r("assets/app.js")}"></script>
</body>
</html>
"""
    out_path = os.path.join(APP, c["path"], "index.html") if c["path"] else os.path.join(APP, "index.html")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html_out)
    return out_path


def build_404():
    content = """<!DOCTYPE html>
<html lang="en" data-theme="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Page not found — TokenTally</title>
<link rel="stylesheet" href="/Tokentally/assets/style.css">
</head>
<body>
<main class="wrap" style="padding:80px 20px;max-width:640px">
  <p class="kicker">404</p>
  <h1 style="font-size:2rem">Page not found</h1>
  <p>That page does not exist. Go back to the <a href="/Tokentally/">LLM API cost calculator</a> · <a href="/Tokentally/ja/">日本語</a> · <a href="/Tokentally/ko/">한국어</a>.</p>
</main>
</body>
</html>
"""
    with open(os.path.join(APP, "404.html"), "w", encoding="utf-8") as f:
        f.write(content)


def build_sitemap():
    links = "".join(
        f'    <xhtml:link rel="alternate" hreflang="{CONTENT[l]["hreflang"]}" href="{page_url(l)}"/>\n'
        for l in ("en", "ja", "ko")
    ) + f'    <xhtml:link rel="alternate" hreflang="x-default" href="{page_url("en")}"/>\n'
    urls = []
    for l in ("en", "ja", "ko"):
        prio = "1.0" if l == "en" else "0.9"
        urls.append(
            "  <url>\n"
            f"    <loc>{page_url(l)}</loc>\n"
            f"    <lastmod>{VERIFIED}</lastmod>\n"
            "    <changefreq>weekly</changefreq>\n"
            f"    <priority>{prio}</priority>\n"
            + links +
            "  </url>\n"
        )
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'
           + "".join(urls) + "</urlset>\n")
    with open(os.path.join(APP, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write(xml)


def build_robots():
    with open(os.path.join(APP, "robots.txt"), "w", encoding="utf-8") as f:
        f.write("User-agent: *\nAllow: /\nDisallow: /tests/\n\nSitemap: " + BASE + "/sitemap.xml\n")


def build_ads():
    with open(os.path.join(APP, "ads.txt"), "w", encoding="utf-8") as f:
        f.write(ADS_TXT_LINE + "\n")


def main():
    build_prices_js()
    for lang in ("en", "ja", "ko"):
        p = build_html(lang)
        print("wrote", os.path.relpath(p, APP))
    build_404()
    build_sitemap()
    build_robots()
    build_ads()
    with open(os.path.join(APP, ".nojekyll"), "w", encoding="utf-8") as f:
        f.write("")
    print("wrote 404.html, sitemap.xml, robots.txt, ads.txt, .nojekyll")


if __name__ == "__main__":
    main()
