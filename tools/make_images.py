#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate TokenTally's OG image, favicons and apple-touch icon.

Run from the app/ directory: python3 tools/make_images.py
"""
import os
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
ASSETS = os.path.join(APP, "assets")

LATIN_BOLD = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
LATIN_REG = "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"
CJK_REG = "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf"
CJK_BOLD = "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf"


def font(path, size):
    return ImageFont.truetype(path, size)


def rounded(draw, box, radius, fill=None, outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def make_og():
    W, H = 1200, 630
    img = Image.new("RGB", (W, H), "#0a1020")
    # gradient background
    grad = Image.new("L", (1, H))
    for y in range(H):
        grad.putpixel((0, y), int(255 * (y / H)))
    top = Image.new("RGB", (W, H), "#0a1124")
    bottom = Image.new("RGB", (W, H), "#0e2233")
    mask = grad.resize((W, H))
    img = Image.composite(bottom, top, mask)

    # glow blobs
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((760, -180, 1300, 360), fill=(45, 212, 191, 90))
    gd.ellipse((-160, 380, 420, 820), fill=(96, 165, 250, 70))
    glow = glow.filter(ImageFilter.GaussianBlur(120))
    img = Image.alpha_composite(img.convert("RGBA"), glow).convert("RGB")

    d = ImageDraw.Draw(img)

    # brand mark
    rounded(d, (72, 60, 120, 108), 13, fill="#2dd4bf")
    d.line((85, 76, 107, 76), fill="#04211d", width=5)
    d.line((85, 84, 107, 84), fill="#04211d", width=5)
    d.line((85, 92, 99, 92), fill="#04211d", width=5)
    d.ellipse((103, 89, 110, 96), fill="#04211d")

    d.text((134, 64), "TokenTally", font=font(LATIN_BOLD, 34), fill="#e9eef8")
    d.text((134, 100), "LLM API cost calculator", font=font(LATIN_REG, 20), fill="#8fa0bc")

    # headline
    d.text((72, 170), "LLM API Cost", font=font(LATIN_BOLD, 88), fill="#ffffff")
    d.text((72, 262), "Calculator", font=font(LATIN_BOLD, 88), fill="#2dd4bf")
    d.text((76, 376), "OpenAI · Anthropic · Google — 23 models",
           font=font(LATIN_REG, 28), fill="#c3cfe3")

    # feature chips (keep clear of the receipt card at x=742)
    chips = ["Prompt caching", "Batch API −50%", "Long context"]
    x = 76
    y = 438
    for c in chips:
        f = font(LATIN_REG, 20)
        tw = d.textlength(c, font=f)
        rounded(d, (x, y, x + tw + 36, y + 42), 21, fill=(23, 35, 60), outline=(49, 69, 107), width=2)
        d.text((x + 18, y + 9), c, font=f, fill="#c3cfe3")
        x += tw + 36 + 12
    x = 76
    y = 492
    for c in ["USD · JPY · KRW"]:
        f = font(LATIN_REG, 20)
        tw = d.textlength(c, font=f)
        rounded(d, (x, y, x + tw + 36, y + 42), 21, fill=(23, 35, 60), outline=(49, 69, 107), width=2)
        d.text((x + 18, y + 9), c, font=f, fill="#c3cfe3")
        x += tw + 36 + 12

    # right receipt card
    cx0, cy0, cx1, cy1 = 742, 150, 1128, 552
    rounded(d, (cx0, cy0, cx1, cy1), 26, fill="#111a2e", outline="#31456b", width=2)
    d.text((cx0 + 30, cy0 + 26), "MONTHLY COST", font=font(LATIN_BOLD, 17), fill="#8fa0bc")
    d.text((cx0 + 30, cy0 + 52), "10,000 requests / month", font=font(LATIN_REG, 21), fill="#e9eef8")
    rows = [
        ("Claude Haiku 5.5", "$4.50", "#d97757", True),
        ("Gemini 3.1 Flash-Lite", "$12.50", "#4285f4", False),
        ("Claude Sonnet 5.6", "$60.00", "#d97757", False),
        ("GPT-6.3 Astra", "$360.00", "#10a37f", False),
    ]
    ry = cy0 + 108
    for name, price, color, best in rows:
        if best:
            rounded(d, (cx0 + 20, ry - 6, cx1 - 20, ry + 46), 12, fill="#123a3a", outline="#2dd4bf", width=1)
        d.ellipse((cx0 + 34, ry + 12, cx0 + 48, ry + 26), fill=color)
        d.text((cx0 + 58, ry + 8), name, font=font(LATIN_BOLD, 21), fill="#e9eef8")
        pw = d.textlength(price, font=font(LATIN_BOLD, 23))
        d.text((cx1 - 34 - pw, ry + 6), price, font=font(LATIN_BOLD, 23),
               fill="#2dd4bf" if best else "#e9eef8")
        ry += 66
    d.text((cx0 + 30, cy1 - 42), "Prices verified 2026-12-26", font=font(LATIN_REG, 18), fill="#8fa0bc")

    # footer
    d.text((72, 574), "Free · no sign-up · runs entirely in your browser", font=font(LATIN_REG, 22), fill="#8fa0bc")
    img.save(os.path.join(ASSETS, "og.png"), "PNG", optimize=True)
    print("wrote assets/og.png", img.size)


def make_icons():
    # SVG favicon (same mark as the header)
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
        '<rect width="32" height="32" rx="9" fill="#0d9488"/>'
        '<path d="M9 11.5h14M9 16h14M9 20.5h9" stroke="#ffffff" stroke-width="2.4" stroke-linecap="round"/>'
        '<circle cx="22.5" cy="20.5" r="2.1" fill="#ffffff"/>'
        "</svg>\n"
    )
    with open(os.path.join(ASSETS, "favicon.svg"), "w", encoding="utf-8") as f:
        f.write(svg)

    def draw_icon(size, radius_ratio=0.28, pad_ratio=0.0):
        S = size * 4  # supersample
        img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        r = int(S * radius_ratio)
        d.rounded_rectangle((0, 0, S - 1, S - 1), radius=r, fill="#0d9488")
        pad = int(S * 0.28)
        lw = max(2, int(S * 0.078))
        # three lines + dot, matching the 32-unit SVG mark
        def U(u):
            return pad + (S - 2 * pad) * u / 16.0
        d.line((U(0), U(2.5), U(16), U(2.5)), fill="white", width=lw)
        d.line((U(0), U(8), U(16), U(8)), fill="white", width=lw)
        d.line((U(0), U(13.5), U(10.5), U(13.5)), fill="white", width=lw)
        cd = (S - 2 * pad) * 2.4 / 16.0
        cx, cy = U(14.4), U(13.5)
        d.ellipse((cx - cd / 2, cy - cd / 2, cx + cd / 2, cy + cd / 2), fill="white")
        return img.resize((size, size), Image.LANCZOS)

    draw_icon(32).save(os.path.join(ASSETS, "favicon-32.png"))
    draw_icon(180, radius_ratio=0.0).save(os.path.join(ASSETS, "apple-touch-icon.png"))
    print("wrote assets/favicon.svg, favicon-32.png, apple-touch-icon.png")


if __name__ == "__main__":
    make_og()
    make_icons()
