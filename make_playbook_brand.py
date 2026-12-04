from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

BASE = Path(r"C:\Users\Admin\.gemini\antigravity\scratch\kanji-video-studio")
OUT = BASE / "brand_japan_playbook"
OUT.mkdir(parents=True, exist_ok=True)

FONT_EN = r"C:\Windows\Fonts\segoeuib.ttf"
FONT_JP = r"C:\Windows\Fonts\YuGothB.ttc"

NAVY = (15, 23, 42)
DEEP_RED = (220, 38, 56)
GOLD = (255, 209, 64)
CREAM = (252, 248, 240)
WHITE = (255, 255, 255)
TEAL = (20, 184, 166)


def make_grad(w, h, c1, c2):
    arr = np.zeros((h, w, 3), dtype=np.uint8)
    for c in range(3):
        arr[:, :, c] = np.linspace(c1[c], c2[c], h)[:, None].astype(np.uint8)
    return Image.fromarray(arr, mode="RGB")


def centered(d, cx, cy, text, font, fill):
    bb = d.textbbox((0, 0), text, font=font)
    d.text((cx - (bb[2] - bb[0]) // 2 - bb[0], cy - (bb[3] - bb[1]) // 2 - bb[1]), text, font=font, fill=fill)


def draw_torii(d, cx, cy, scale=1.0, color=DEEP_RED):
    """Minimalist geometric Japanese Torii gate icon (distinctive, sleek brand emblem)."""
    s = scale
    # Top curved lintel (kasagi)
    d.rounded_rectangle([cx - int(190 * s), cy - int(125 * s), cx + int(190 * s), cy - int(92 * s)], radius=int(14 * s), fill=color)
    # Second tie beam (nuki)
    d.rounded_rectangle([cx - int(155 * s), cy - int(62 * s), cx + int(155 * s), cy - int(36 * s)], radius=int(10 * s), fill=color)
    # Two pillars
    d.rounded_rectangle([cx - int(108 * s), cy - int(100 * s), cx - int(76 * s), cy + int(130 * s)], radius=int(8 * s), fill=color)
    d.rounded_rectangle([cx + int(76 * s), cy - int(100 * s), cx + int(108 * s), cy + int(130 * s)], radius=int(8 * s), fill=color)
    # Center strut
    d.rectangle([cx - int(14 * s), cy - int(95 * s), cx + int(14 * s), cy - int(55 * s)], fill=color)


def build_avatar():
    W, H = 1080, 1080
    img = make_grad(W, H, (15, 23, 42), (30, 41, 68))
    d = ImageDraw.Draw(img)

    # Subtle glowing rising sun circle behind Torii gate (cleanly above JAPAN text)
    d.ellipse([280, 100, 800, 620], fill=(235, 64, 78))
    d.ellipse([315, 135, 765, 585], fill=CREAM)

    # Sleek Torii emblem
    draw_torii(d, W // 2, 365, scale=0.92, color=NAVY)

    # Bold brand text cleanly inside circular safe zone
    f_top = ImageFont.truetype(FONT_EN, 112)
    f_bot = ImageFont.truetype(FONT_EN, 96)
    centered(d, W // 2, 725, "JAPAN", f_top, GOLD)
    centered(d, W // 2, 845, "PLAYBOOK", f_bot, WHITE)

    img.save(OUT / "avatar_japan_playbook_1080x1080.png")


def build_banner():
    W, H = 1640, 624
    img = make_grad(W, H, (15, 23, 42), (24, 38, 66))
    d = ImageDraw.Draw(img)

    # Decorative rising sun + Torii on left
    d.ellipse([115, 112, 515, 512], fill=CREAM)
    draw_torii(d, 315, 320, scale=0.82, color=DEEP_RED)

    # Right bold editorial typography
    f_title = ImageFont.truetype(FONT_EN, 110)
    f_sub = ImageFont.truetype(FONT_EN, 36)
    f_pill = ImageFont.truetype(FONT_EN, 30)

    d.text((585, 125), "JAPAN PLAYBOOK", font=f_title, fill=WHITE)
    # Accent pill
    d.rounded_rectangle([585, 280, 1345, 355], radius=22, fill=DEEP_RED)
    centered(d, 965, 317, "TOURIST TRAPS  →  LOCAL MOVES", f_pill, WHITE)

    d.text((588, 395), "Unspoken rules, travel hacks & survival Japanese in 30s", font=f_sub, fill=GOLD)

    img.save(OUT / "banner_japan_playbook_1640x624.png")


if __name__ == "__main__":
    build_avatar()
    build_banner()
    print("Japan Playbook brand kit created!")
