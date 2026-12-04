import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

BASE = Path(r"C:\Users\Admin\.gemini\antigravity\scratch\kanji-video-studio")
OUT = BASE / "brand"
OUT.mkdir(parents=True, exist_ok=True)

FONT_JP = r"C:\Windows\Fonts\YuGothB.ttc"
FONT_EN = r"C:\Windows\Fonts\segoeuib.ttf"

BG = (250, 248, 242)
GRID = (234, 228, 215)
INK = (24, 27, 36)
YELLOW = (255, 214, 10)
RED = (230, 57, 70)
TEAL = (42, 157, 143)
WHITE = (255, 255, 255)


def make_grid(w, h, step=40):
    img = Image.new("RGB", (w, h), BG)
    d = ImageDraw.Draw(img)
    for x in range(0, w, step):
        d.line([(x, 0), (x, h)], fill=GRID, width=2)
    for y in range(0, h, step):
        d.line([(0, y), (w, y)], fill=GRID, width=2)
    return img


def box(d, xy, fill, radius=36, border=8, shadow=14):
    x0, y0, x1, y1 = xy
    if shadow:
        d.rounded_rectangle([x0 + shadow, y0 + shadow, x1 + shadow, y1 + shadow], radius=radius, fill=INK)
    d.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=fill, outline=INK, width=border)


def centered(d, cx, cy, text, font, fill):
    bb = d.textbbox((0, 0), text, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    d.text((cx - tw // 2 - bb[0], cy - th // 2 - bb[1]), text, font=font, fill=fill)


def build_avatar():
    W, H = 1080, 1080
    img = make_grid(W, H, step=45)
    d = ImageDraw.Draw(img)

    # Bold comic card in center (safe inside TikTok/FB circular crop)
    box(d, [160, 145, 920, 770], fill=YELLOW, radius=72, border=12, shadow=18)
    # Decorative lightning crack lines at top-right
    f_jp = ImageFont.truetype(FONT_JP, 430)
    centered(d, W // 2, 445, "漢", f_jp, INK)

    # Red brand pill at bottom
    box(d, [150, 720, 930, 925], fill=RED, radius=50, border=10, shadow=14)
    f_en = ImageFont.truetype(FONT_EN, 118)
    centered(d, W // 2, 822, "KANJICRACK", f_en, WHITE)

    img.save(OUT / "avatar_kanjicrack_1080x1080.png")


def build_fb_banner():
    W, H = 1640, 624
    img = make_grid(W, H, step=36)
    d = ImageDraw.Draw(img)

    # Left icon badge
    box(d, [75, 132, 405, 492], fill=YELLOW, radius=44, border=9, shadow=14)
    f_jp = ImageFont.truetype(FONT_JP, 220)
    centered(d, 240, 312, "漢", f_jp, INK)

    # Center text block
    f_title = ImageFont.truetype(FONT_EN, 104)
    f_sub = ImageFont.truetype(FONT_EN, 34)
    f_tag = ImageFont.truetype(FONT_EN, 30)

    d.text((460, 145), "KANJICRACK", font=f_title, fill=INK)
    box(d, [460, 290, 1080, 372], fill=RED, radius=22, border=6, shadow=9)
    centered(d, 770, 331, "1 KANJI A DAY • 30s MEMORY HACKS", f_tag, WHITE)

    d.text((464, 412), "No boring textbooks. Just chaotic stories!", font=f_sub, fill=TEAL)

    # Right chibi character sticker
    chibi_path = BASE / "assets" / "day1" / "love_heart.jpg"
    if chibi_path.exists():
        chibi = Image.open(chibi_path).convert("RGB")
        chibi.thumbnail((290, 290), Image.Resampling.LANCZOS)
        cw, ch = chibi.size
        cx, cy = 1410, 312
        x0, y0 = cx - cw // 2, cy - ch // 2
        box(d, [x0 - 12, y0 - 12, x0 + cw + 12, y0 + ch + 12], fill=BG, radius=32, border=7, shadow=12)
        img.paste(chibi, (x0, y0))

    img.save(OUT / "banner_fanpage_kanjicrack_1640x624.png")


if __name__ == "__main__":
    build_avatar()
    build_fb_banner()
    print("Brand kit generated successfully!")
