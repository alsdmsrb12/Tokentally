#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run TokenTally's browser tests + capture screenshots with headless Chromium.

Usage (from app/):
    python3 tests/run_browser_tests.py [--out ../screenshots] [--shots-only]

Requires: pip install playwright && playwright install chromium
Starts its own local HTTP server on a free port, so no deploy is needed.
"""
import argparse
import functools
import http.server
import json
import os
import socketserver
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve():
    handler = functools.partial(Quiet, directory=APP)
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
    srv.daemon_threads = True
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, port


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(os.path.dirname(APP), "screenshots"))
    ap.add_argument("--shots-only", action="store_true")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    from playwright.sync_api import sync_playwright

    srv, port = serve()
    base = f"http://127.0.0.1:{port}"
    summary = {"math": None, "ui": None, "console_errors": [], "page_errors": [], "shots": []}

    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
        ctx = browser.new_context(viewport={"width": 1366, "height": 900}, device_scale_factor=1)
        page = ctx.new_page()
        errors = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))

        # ---------- math test page ----------
        if not args.shots_only:
            page.goto(base + "/tests/test-in-page.html", wait_until="load")
            page.wait_for_function("() => window.TT_TEST !== undefined", timeout=15000)
            res = page.evaluate("() => window.TT_TEST")
            summary["math"] = res
            page.screenshot(path=os.path.join(args.out, "test-js-math.png"), full_page=True)
            print(f"[math] {'PASS' if res['failed'] == 0 else 'FAIL'} — {res['passed']} passed, {res['failed']} failed")
            for line in res["lines"]:
                if line.startswith("FAIL"):
                    print("   ", line)

            # ---------- UI test page ----------
            page.goto(base + "/tests/ui-test.html", wait_until="load")
            page.wait_for_function("() => window.TT_UI_TEST !== undefined", timeout=60000)
            res = page.evaluate("() => window.TT_UI_TEST")
            summary["ui"] = res
            page.screenshot(path=os.path.join(args.out, "test-ui.png"), full_page=True)
            print(f"[ui] {'PASS' if res['failed'] == 0 else 'FAIL'} — {res['passed']} passed, {res['failed']} failed")
            for line in res["lines"]:
                if line[0] == "FAIL":
                    print("    FAIL:", line[1], "|", line[2])

        # ---------- screenshots: desktop ----------
        def shot(page_, name, url, wait=600, full=False, theme=None):
            page_.goto(base + url, wait_until="networkidle")
            page_.wait_for_timeout(wait)
            if theme:
                page_.evaluate("(t) => document.documentElement.setAttribute('data-theme', t)", theme)
                page_.wait_for_timeout(200)
            path = os.path.join(args.out, name)
            page_.screenshot(path=path, full_page=full)
            summary["shots"].append(name)
            print("shot", name)

        # block the AdSense script so local screenshots do not wait on it
        page.route("**/pagead2.googlesyndication.com/**", lambda route: route.abort())
        ctx.route("**/pagead2.googlesyndication.com/**", lambda route: route.abort())

        shot(page, "desktop-en-light.png", "/index.html", full=True)
        shot(page, "desktop-en-dark.png", "/index.html", theme="dark", full=True)
        shot(page, "desktop-ja-light.png", "/ja/index.html", full=True)
        shot(page, "desktop-ko-light.png", "/ko/index.html", full=True)

        # viewport-only hero shot (above the fold)
        page.set_viewport_size({"width": 1366, "height": 900})
        page.goto(base + "/index.html", wait_until="networkidle")
        page.wait_for_timeout(500)
        page.screenshot(path=os.path.join(args.out, "desktop-en-hero.png"))
        summary["shots"].append("desktop-en-hero.png")

        # ---------- screenshots: mobile 390×844 ----------
        mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                   is_mobile=True, has_touch=True,
                                   user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1")
        mctx.route("**/pagead2.googlesyndication.com/**", lambda route: route.abort())
        mp = mctx.new_page()
        mp.on("console", lambda m: errors.append("mobile console: " + m.text) if m.type == "error" else None)
        mp.on("pageerror", lambda e: errors.append("mobile pageerror: " + str(e)))

        def mshot(name, url, full=False, theme=None):
            mp.goto(base + url, wait_until="networkidle")
            mp.wait_for_timeout(500)
            if theme:
                mp.evaluate("(t) => document.documentElement.setAttribute('data-theme', t)", theme)
                mp.wait_for_timeout(200)
            mp.screenshot(path=os.path.join(args.out, name), full_page=full)
            summary["shots"].append(name)
            print("shot", name)

        mshot("mobile-en-light-hero.png", "/index.html")
        mshot("mobile-en-light-full.png", "/index.html", full=True)
        mshot("mobile-en-dark-hero.png", "/index.html", theme="dark")
        mshot("mobile-ja-hero.png", "/ja/index.html")
        mshot("mobile-ko-hero.png", "/ko/index.html")

        # mobile: white-screen / horizontal overflow check + footer check
        over = mp.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
        print("mobile scrollWidth/innerWidth:", over)
        summary["mobile_overflow"] = over
        if over["sw"] > over["iw"] + 1:
            print("WARNING: horizontal overflow on mobile:", over)

        # interactive state screenshot: 50% cache + batch + JPY on desktop
        page.set_viewport_size({"width": 1366, "height": 900})
        page.goto(base + "/ja/index.html", wait_until="networkidle")
        page.wait_for_timeout(400)
        page.evaluate("""() => {
          const c = document.getElementById('cache'); c.value = 50; c.dispatchEvent(new Event('input', {bubbles: true}));
          const b = document.getElementById('batch'); b.checked = true; b.dispatchEvent(new Event('change', {bubbles: true}));
        }""")
        page.wait_for_timeout(300)
        page.screenshot(path=os.path.join(args.out, "desktop-ja-cache50-batch.png"))
        summary["shots"].append("desktop-ja-cache50-batch.png")

        summary["console_errors"] = [e for e in errors if "pagead2" not in e and "ERR_" not in e]
        browser.close()
    srv.shutdown()

    with open(os.path.join(args.out, "test-results.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)

    ok = True
    if summary["math"] is not None and summary["math"]["failed"] > 0:
        ok = False
    if summary["ui"] is not None and summary["ui"]["failed"] > 0:
        ok = False
    print("overall:", "PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
