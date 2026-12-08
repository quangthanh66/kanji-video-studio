import asyncio
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import edge_tts
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from sfx_gen import ensure_all_sfx

W, H = 1080, 1920
FPS = 30

def _pick_font(candidates):
    for p in candidates:
        if os.path.exists(p):
            return p
    return candidates[0]


FONT_JP_BOLD = _pick_font([
    r"C:\Windows\Fonts\YuGothB.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
])
FONT_EN_BOLD = _pick_font([
    r"C:\Windows\Fonts\segoeuib.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
])

WHITE = (255, 255, 255)
INK = (16, 20, 32)
YELLOW = (255, 214, 16)
RED = (234, 56, 76)
TEAL = (24, 178, 158)
PURPLE = (139, 92, 246)
MUTED = (100, 112, 132)


def hex_to_rgb(h: str):
    h = h.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))


def load_font(path: str, size: int):
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()


def ease_out_back(t: float) -> float:
    t = max(0.0, min(1.0, t))
    c1 = 1.70158
    c3 = c1 + 1
    return 1 + c3 * ((t - 1) ** 3) + c1 * ((t - 1) ** 2)


def ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def is_jp_char(ch: str) -> bool:
    code = ord(ch)
    return (
        0x3040 <= code <= 0x30FF
        or 0x4E00 <= code <= 0x9FFF
        or 0x3400 <= code <= 0x4DBF
        or 0x2E80 <= code <= 0x2FDF
    )


def split_font_runs(text: str):
    if not text:
        return []
    runs = []
    cur_jp = is_jp_char(text[0])
    buf = text[0]
    for ch in text[1:]:
        jp = is_jp_char(ch)
        if jp == cur_jp:
            buf += ch
        else:
            runs.append((buf, cur_jp))
            buf = ch
            cur_jp = jp
    runs.append((buf, cur_jp))
    return runs


def measure_mixed(draw, text, f_en, f_jp, stroke=0):
    tw, mh = 0, 0
    for seg, jp in split_font_runs(text):
        f = f_jp if jp else f_en
        bb = draw.textbbox((0, 0), seg, font=f, stroke_width=stroke)
        tw += bb[2] - bb[0]
        mh = max(mh, bb[3] - bb[1])
    return tw, mh


def draw_centered_mixed(draw, cx, cy, text, f_en, f_jp, fill, stroke=0, stroke_fill=INK):
    tw, mh = measure_mixed(draw, text, f_en, f_jp, stroke)
    cur_x = cx - tw // 2
    y = cy - mh // 2 - 4
    for seg, jp in split_font_runs(text):
        f = f_jp if jp else f_en
        bb = draw.textbbox((0, 0), seg, font=f, stroke_width=stroke)
        draw.text((cur_x, y), seg, font=f, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)
        cur_x += bb[2] - bb[0]


def draw_mixed_left(draw, x, y, text, f_en, f_jp, fill):
    cur_x = x
    for seg, jp in split_font_runs(text):
        f = f_jp if jp else f_en
        bb = draw.textbbox((0, 0), seg, font=f)
        draw.text((cur_x, y), seg, font=f, fill=fill)
        cur_x += bb[2] - bb[0]


def draw_centered_text(draw, cx, cy, text, font, fill, stroke=0, stroke_fill=INK):
    bb = draw.textbbox((0, 0), text, font=font, stroke_width=stroke)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    draw.text((cx - tw // 2 - bb[0], cy - th // 2 - bb[1]), text, font=font, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)


def fit_font(draw, text, path, max_size, max_w, stroke=0, min_size=40):
    """Largest font size (<= max_size) whose rendered width fits max_w."""
    size = max_size
    while size > min_size:
        f = load_font(path, size)
        bb = draw.textbbox((0, 0), text, font=f, stroke_width=stroke)
        if bb[2] - bb[0] <= max_w:
            return f
        size -= 4
    return load_font(path, min_size)


def chunk_punch(sub_chunks, t_local, amount=0.06, dur=0.22):
    """Small scale 'punch' at the start of every subtitle chunk, so something moves every ~1s."""
    for ch in sub_chunks:
        if ch["start"] <= t_local <= ch["end"]:
            d = t_local - ch["start"]
            return 1.0 + amount * max(0.0, 1.0 - d / dur)
    return 1.0


def make_rich_gradient(top_rgb, bot_rgb) -> Image.Image:
    """Rich full-bleed dark gradient (NO plaid grid, NO pale border margins!)."""
    arr = np.zeros((H, W, 3), dtype=np.uint8)
    for c in range(3):
        arr[:, :, c] = np.linspace(top_rgb[c], bot_rgb[c], H, dtype=np.float32)[:, None].astype(np.uint8)
    return Image.fromarray(arr, mode="RGB")


def draw_ambient_motion(draw, t_global: float, accent_rgb):
    """Subtle glowing bokeh dots drifting across the full 0..1920 height."""
    for i in range(22):
        px = int((i * 197 + t_global * (22 + (i % 4) * 10)) % W)
        py = int((i * 283 - t_global * (35 + (i % 5) * 14)) % H)
        r = 6 + (i % 4) * 4
        col = tuple(min(255, int(c * 0.45 + 65)) for c in accent_rgb)
        draw.ellipse([px - r, py - r, px + r, py + r], fill=col)


def draw_sleek_card(draw, xy, fill=WHITE, radius=36, border_col=None, border_w=0, shadow=12):
    x0, y0, x1, y1 = xy
    if x1 <= x0 or y1 <= y0:
        return
    if shadow > 0:
        draw.rounded_rectangle([x0 + 4, y0 + shadow, x1 + 4, y1 + shadow], radius=radius, fill=(8, 10, 18))
    if border_w > 0 and border_col:
        draw.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=fill, outline=border_col, width=border_w)
    else:
        draw.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=fill)


def draw_vector_art_card(canvas: Image.Image, kind: str, cx: int, cy: int, size: int, scale: float, accent_rgb, t_local: float):
    """Crisp Kurzgesagt/Duolingo-style bold comic vector illustrations (100% local, zero API dependency!)."""
    if scale <= 0.1:
        return
    s = int(size * scale)
    x0, y0 = cx - s // 2, cy - s // 2
    draw = ImageDraw.Draw(canvas)
    draw_sleek_card(draw, [x0, y0, x0 + s, y0 + s], fill=(248, 250, 255), radius=40, border_col=accent_rgb, border_w=7, shadow=14)

    # Subtle colored aura circle inside card
    r_bg = int(s * 0.36)
    soft_bg = tuple(min(255, int(c * 0.22 + 205)) for c in accent_rgb)
    draw.ellipse([cx - r_bg, cy - r_bg, cx + r_bg, cy + r_bg], fill=soft_bg)

    bob = int(math.sin(t_local * 5.0) * 10)
    u = s / 500.0  # normalized unit

    def draw_mini_temple(tx, ty, ts):
        # Pagoda roof
        draw.polygon([(tx - 115 * ts, ty - 35 * ts), (tx, ty - 110 * ts), (tx + 115 * ts, ty - 35 * ts)], fill=RED, outline=INK, width=6)
        draw.rounded_rectangle([tx - 95 * ts, ty - 38 * ts, tx + 95 * ts, ty - 16 * ts], radius=6, fill=YELLOW, outline=INK, width=5)
        # Pillars & doorway
        draw.rectangle([tx - 75 * ts, ty - 16 * ts, tx + 75 * ts, ty + 85 * ts], fill=WHITE, outline=INK, width=6)
        draw.rectangle([tx - 26 * ts, ty + 18 * ts, tx + 26 * ts, ty + 85 * ts], fill=INK)
        # Base steps
        draw.rounded_rectangle([tx - 95 * ts, ty + 82 * ts, tx + 95 * ts, ty + 104 * ts], radius=6, fill=(180, 190, 205), outline=INK, width=5)

    if kind == "wait_temple":
        # Temple on right + animated pacing footsteps + clock on left
        draw_mini_temple(cx + int(75 * u), cy - int(25 * u), u * 0.95)
        # Clock icon popping on top-left
        clx, cly = cx - int(115 * u), cy - int(95 * u) + bob
        cr = int(58 * u)
        draw.ellipse([clx - cr, cly - cr, clx + cr, cly + cr], fill=YELLOW, outline=INK, width=6)
        draw.line([(clx, cly), (clx, cly - int(32 * u))], fill=INK, width=6)
        draw.line([(clx, cly), (clx + int(24 * u), cly + int(10 * u))], fill=RED, width=6)
        # Animated walking footsteps trail at bottom-left
        for fi in range(3):
            fx = cx - int((145 - fi * 62) * u)
            fy = cy + int((95 - (fi % 2) * 28) * u)
            draw.ellipse([fx - 18 * u, fy - 11 * u, fx + 18 * u, fy + 11 * u], fill=TEAL, outline=INK, width=4)
            draw.ellipse([fx + 14 * u, fy - 7 * u, fx + 28 * u, fy + 7 * u], fill=TEAL, outline=INK, width=4)

    elif kind == "hold_lantern":
        # Glowing Japanese Cho-chin Red Lantern floating/held in center
        lx, ly = cx, cy - int(15 * u) + bob
        # Golden glow rays
        for ang in range(0, 360, 45):
            rad = math.radians(ang + t_local * 25)
            draw.line(
                [(lx + math.cos(rad) * 110 * u, ly + math.sin(rad) * 110 * u),
                 (lx + math.cos(rad) * 145 * u, ly + math.sin(rad) * 145 * u)],
                fill=YELLOW, width=6,
            )
        # Lantern body
        draw.rounded_rectangle([lx - 82 * u, ly - 105 * u, lx + 82 * u, ly + 95 * u], radius=int(65 * u), fill=RED, outline=INK, width=7)
        # Ribbing lines
        for ry in (-55, -15, 25, 60):
            draw.line([(lx - 78 * u, ly + ry * u), (lx + 78 * u, ly + ry * u)], fill=(175, 25, 40), width=4)
        # Top & bottom caps
        draw.rounded_rectangle([lx - 46 * u, ly - 122 * u, lx + 46 * u, ly - 92 * u], radius=8, fill=INK)
        draw.rounded_rectangle([lx - 46 * u, ly + 82 * u, lx + 46 * u, ly + 110 * u], radius=8, fill=INK)
        # Two supportive hands holding below
        draw.rounded_rectangle([cx - 115 * u, cy + 115 * u, cx - 20 * u, cy + 155 * u], radius=18, fill=(255, 214, 170), outline=INK, width=6)
        draw.rounded_rectangle([cx + 20 * u, cy + 115 * u, cx + 115 * u, cy + 155 * u], radius=18, fill=(255, 214, 170), outline=INK, width=6)

    elif kind == "samurai_guard":
        # Epic Stylized Samurai Kabuto Helmet + Crossed Katanas!
        kx, ky = cx, cy + int(10 * u) + bob
        # Crossed Katanas behind helmet
        draw.line([(kx - 165 * u, ky - 145 * u), (kx + 165 * u, ky + 135 * u)], fill=(195, 205, 220), width=16)
        draw.line([(kx + 165 * u, ky - 145 * u), (kx - 165 * u, ky + 135 * u)], fill=(195, 205, 220), width=16)
        draw.line([(kx - 165 * u, ky - 145 * u), (kx + 165 * u, ky + 135 * u)], fill=INK, width=4)
        draw.line([(kx + 165 * u, ky - 145 * u), (kx - 165 * u, ky + 135 * u)], fill=INK, width=4)
        # Golden Crescent Crest (Maedate)
        draw.polygon([(kx, ky - 45 * u), (kx - 125 * u, ky - 165 * u), (kx - 45 * u, ky - 65 * u)], fill=YELLOW, outline=INK, width=6)
        draw.polygon([(kx, ky - 45 * u), (kx + 125 * u, ky - 165 * u), (kx + 45 * u, ky - 65 * u)], fill=YELLOW, outline=INK, width=6)
        # Helmet Dome
        draw.pieslice([kx - 105 * u, ky - 95 * u, kx + 105 * u, ky + 115 * u], 180, 360, fill=RED, outline=INK, width=7)
        # Cheek armor flaps
        draw.polygon([(kx - 105 * u, ky + 8 * u), (kx - 135 * u, ky + 105 * u), (kx - 65 * u, ky + 105 * u), (kx - 55 * u, ky + 8 * u)], fill=INK)
        draw.polygon([(kx + 105 * u, ky + 8 * u), (kx + 135 * u, ky + 105 * u), (kx + 65 * u, ky + 105 * u), (kx + 55 * u, ky + 8 * u)], fill=INK)
        # Visor & fierce glowing eyes
        draw.rounded_rectangle([kx - 75 * u, ky + 5 * u, kx + 75 * u, ky + 95 * u], radius=24, fill=(30, 36, 52), outline=INK, width=6)
        draw.polygon([(kx - 48 * u, ky + 38 * u), (kx - 15 * u, ky + 48 * u), (kx - 42 * u, ky + 56 * u)], fill=YELLOW)
        draw.polygon([(kx + 48 * u, ky + 38 * u), (kx + 15 * u, ky + 48 * u), (kx + 42 * u, ky + 56 * u)], fill=YELLOW)

    elif kind == "net_shell":
        # 買 (BUY) = 罒 net on top + 貝 shell (ancient money) at the bottom
        nx0, ny0, nx1, ny1 = cx - 150 * u, cy - 165 * u, cx + 150 * u, cy - 70 * u
        draw.rounded_rectangle([nx0, ny0, nx1, ny1], radius=14, fill=(205, 228, 255), outline=INK, width=7)
        for k in (1, 2):
            lx = nx0 + (nx1 - nx0) * k / 3
            draw.line([(lx, ny0 + 6), (lx, ny1 - 6)], fill=INK, width=6)
        # coins dropping from the net onto the shell (loops every 0.9s)
        for ci in range(2):
            ph = ((t_local + ci * 0.45) % 0.9) / 0.9
            ccx = cx + (-55 + ci * 110) * u
            ccy = ny1 + (10 + ph * 70) * u
            cr = 20 * u
            draw.ellipse([ccx - cr, ccy - cr, ccx + cr, ccy + cr], fill=YELLOW, outline=INK, width=4)
        # scallop shell (money)
        sx, sy = cx, cy + int(70 * u) + bob
        draw.pieslice([sx - 125 * u, sy - 95 * u, sx + 125 * u, sy + 155 * u], 180, 360, fill=(255, 196, 150), outline=INK, width=7)
        for ang in range(200, 341, 28):
            rad = math.radians(ang)
            draw.line([(sx, sy + 30 * u), (sx + math.cos(rad) * 118 * u, sy + 30 * u + math.sin(rad) * 118 * u)], fill=INK, width=4)
        draw.rounded_rectangle([sx - 34 * u, sy + 22 * u, sx + 34 * u, sy + 58 * u], radius=8, fill=(240, 170, 120), outline=INK, width=5)

    elif kind == "sell_out":
        # 売 (SELL): old form 賣 = 出 (OUT) + 買 (BUY) -> the goods you bought go back OUT
        bx0, by0, bx1, by1 = cx - 175 * u, cy - 40 * u, cx - 15 * u, cy + 130 * u
        draw.rounded_rectangle([bx0, by0, bx1, by1], radius=12, fill=(215, 165, 105), outline=INK, width=7)
        draw.rectangle([bx0 + 6, by0 + 40 * u, bx1 - 6, by0 + 62 * u], fill=(175, 120, 68))
        # big arrow pointing OUT
        ay = cy - 95 * u
        draw.polygon([(cx - 120 * u, ay - 24 * u), (cx + 95 * u, ay - 24 * u), (cx + 95 * u, ay - 58 * u),
                      (cx + 175 * u, ay), (cx + 95 * u, ay + 58 * u), (cx + 95 * u, ay + 24 * u),
                      (cx - 120 * u, ay + 24 * u)], fill=YELLOW, outline=INK, width=6)
        # gift box sliding OUT of the crate (loops every 1.0s)
        off = ease_out_cubic(t_local % 1.0) * 150 * u
        gx0 = cx - 85 * u + off
        gy0 = cy + 10 * u + bob
        draw.rounded_rectangle([gx0, gy0, gx0 + 95 * u, gy0 + 85 * u], radius=10, fill=RED, outline=INK, width=6)
        draw.rectangle([gx0 + 40 * u, gy0, gx0 + 55 * u, gy0 + 85 * u], fill=YELLOW)

    elif kind in ("gate_ear", "gate_mouth", "gate_flash"):
        # Shared sleek wooden Japanese Gate (門) frame
        gx, gy = cx, cy + int(5 * u)
        # Left & right gate doors
        draw.rounded_rectangle([gx - 155 * u, gy - 135 * u, gx - 18 * u, gy + 135 * u], radius=14, fill=(215, 165, 105), outline=INK, width=7)
        draw.rounded_rectangle([gx + 18 * u, gy - 135 * u, gx + 155 * u, gy + 135 * u], radius=14, fill=(215, 165, 105), outline=INK, width=7)
        # Crossbeams on doors
        draw.rectangle([gx - 150 * u, gy - 80 * u, gx - 23 * u, gy - 55 * u], fill=(175, 120, 68), outline=INK, width=4)
        draw.rectangle([gx + 23 * u, gy - 80 * u, gx + 150 * u, gy - 55 * u], fill=(175, 120, 68), outline=INK, width=4)
        # Top gate beam
        draw.rounded_rectangle([gx - 175 * u, gy - 158 * u, gx + 175 * u, gy - 122 * u], radius=12, fill=RED, outline=INK, width=7)

        if kind == "gate_ear":
            # Cute big ear pressed up against the gate + teal sound waves!
            ex, ey = gx, gy + int(15 * u) + bob
            draw.ellipse([ex - 62 * u, ey - 80 * u, ex + 62 * u, ey + 80 * u], fill=(255, 210, 170), outline=INK, width=7)
            draw.arc([ex - 38 * u, ey - 48 * u, ex + 38 * u, ey + 48 * u], 110, 320, fill=INK, width=6)
            # Animated sound wave arcs
            for wi in range(2):
                wr = int((85 + wi * 32) * u)
                draw.arc([ex - wr, ey - wr, ex + wr, ey + wr], 315, 45, fill=TEAL, width=8)
                draw.arc([ex - wr, ey - wr, ex + wr, ey + wr], 135, 225, fill=TEAL, width=8)

        elif kind == "gate_mouth":
            # Comic shouting mouth + bright purple/yellow speech shout lines!
            mx, my = gx, gy + int(20 * u) + bob
            draw.ellipse([mx - 76 * u, my - 56 * u, mx + 76 * u, my + 56 * u], fill=RED, outline=INK, width=7)
            # Teeth & tongue
            draw.rounded_rectangle([mx - 54 * u, my - 46 * u, mx + 54 * u, my - 18 * u], radius=8, fill=WHITE, outline=INK, width=4)
            draw.ellipse([mx - 42 * u, my + 12 * u, mx + 42 * u, my + 50 * u], fill=(255, 130, 150), outline=INK, width=4)
            # Comic exclamation marks shouting out
            for ang in (-35, 0, 35):
                rad = math.radians(ang - 90)
                draw.line(
                    [(mx + math.cos(rad) * 85 * u, my + math.sin(rad) * 85 * u),
                     (mx + math.cos(rad) * 125 * u, my + math.sin(rad) * 125 * u)],
                    fill=YELLOW, width=9,
                )

        elif kind == "gate_flash":
            # Glowing golden lightning bolt flashing through the gate!
            fx, fy = gx, gy + int(5 * u) + bob
            bolt = [
                (fx + 22 * u, fy - 125 * u),
                (fx - 68 * u, fy + 10 * u),
                (fx - 8 * u, fy + 10 * u),
                (fx - 32 * u, fy + 125 * u),
                (fx + 68 * u, fy - 15 * u),
                (fx + 10 * u, fy - 15 * u),
            ]
            draw.polygon(bolt, fill=YELLOW, outline=INK, width=7)

    elif kind == "right_mouth":
        # 右 (RIGHT): Right arrow + chopsticks bringing a cute rice ball to a smiling MOUTH (口)
        # Bold right-pointing arrow at top
        ay = cy - 115 * u
        draw.polygon([
            (cx - 125 * u, ay - 22 * u), (cx + 70 * u, ay - 22 * u), (cx + 70 * u, ay - 52 * u),
            (cx + 150 * u, ay), (cx + 70 * u, ay + 52 * u), (cx + 70 * u, ay + 22 * u),
            (cx - 125 * u, ay + 22 * u),
        ], fill=TEAL, outline=INK, width=6)
        # Cute open mouth (口) on left-bottom
        mx, my = cx - 65 * u, cy + 58 * u
        draw.ellipse([mx - 86 * u, my - 66 * u, mx + 86 * u, my + 66 * u], fill=RED, outline=INK, width=7)
        draw.rounded_rectangle([mx - 58 * u, my - 54 * u, mx + 58 * u, my - 22 * u], radius=8, fill=WHITE, outline=INK, width=4)
        draw.ellipse([mx - 46 * u, my + 16 * u, mx + 46 * u, my + 56 * u], fill=(255, 130, 150), outline=INK, width=4)
        # Animated chopsticks + rice ball moving gently toward the mouth
        slide = int(math.sin(t_local * 5.5) * 18 * u)
        rx, ry = cx + 82 * u - slide, cy + 45 * u + bob // 2
        # Chopsticks from right
        draw.line([(rx - 15 * u, ry - 12 * u), (cx + 178 * u, ry - 75 * u)], fill=(175, 110, 55), width=max(5, int(11 * u)))
        draw.line([(rx - 10 * u, ry + 18 * u), (cx + 178 * u, ry - 25 * u)], fill=(175, 110, 55), width=max(5, int(11 * u)))
        # Cute onigiri rice ball held by chopsticks
        onigiri = [(rx, ry - 48 * u), (rx - 46 * u, ry + 34 * u), (rx + 46 * u, ry + 34 * u)]
        draw.polygon(onigiri, fill=WHITE, outline=INK, width=6)
        draw.rounded_rectangle([rx - 20 * u, ry + 6 * u, rx + 20 * u, ry + 34 * u], radius=5, fill=INK)

    elif kind == "left_tool":
        # 左 (LEFT): Left arrow + bold 工 craft tool / carpenter square & wrench
        ay = cy - 115 * u
        draw.polygon([
            (cx + 125 * u, ay - 22 * u), (cx - 70 * u, ay - 22 * u), (cx - 70 * u, ay - 52 * u),
            (cx - 150 * u, ay), (cx - 70 * u, ay + 52 * u), (cx - 70 * u, ay + 22 * u),
            (cx + 125 * u, ay + 22 * u),
        ], fill=RED, outline=INK, width=6)
        # Bold golden-steel I-beam / craft tool shaped unmistakably like 工
        tx, ty = cx - 45 * u, cy + 52 * u + bob // 2
        draw.rounded_rectangle([tx - 95 * u, ty - 82 * u, tx + 95 * u, ty - 42 * u], radius=10, fill=YELLOW, outline=INK, width=7)
        draw.rectangle([tx - 24 * u, ty - 44 * u, tx + 24 * u, ty + 44 * u], fill=(235, 175, 20), outline=INK, width=7)
        draw.rounded_rectangle([tx - 105 * u, ty + 42 * u, tx + 105 * u, ty + 84 * u], radius=10, fill=YELLOW, outline=INK, width=7)
        # Cute animated wrench / hammer badge popping on the right
        wx, wy = cx + 108 * u, cy + 46 * u - bob
        draw.rounded_rectangle([wx - 22 * u, wy - 62 * u, wx + 22 * u, wy + 78 * u], radius=12, fill=(140, 155, 175), outline=INK, width=6)
        draw.ellipse([wx - 44 * u, wy - 92 * u, wx + 44 * u, wy - 18 * u], fill=(175, 190, 210), outline=INK, width=6)
        draw.rectangle([wx - 16 * u, wy - 96 * u, wx + 16 * u, wy - 56 * u], fill=(248, 250, 255))

    elif kind == "drink_thirsty":
        # 飲 (DRINK): Iced Japanese drink cup with straw + cute thirsty open mouth (欠) + animated droplets
        cx_cup, cy_cup = cx + 65 * u, cy + 25 * u + bob // 2
        # Straw
        draw.line([(cx_cup + 10 * u, cy_cup - 85 * u), (cx_cup + 48 * u, cy_cup - 165 * u)], fill=RED, width=max(6, int(14 * u)))
        # Cup body (trapezoid)
        cup = [
            (cx_cup - 78 * u, cy_cup - 88 * u), (cx_cup + 78 * u, cy_cup - 88 * u),
            (cx_cup + 56 * u, cy_cup + 105 * u), (cx_cup - 56 * u, cy_cup + 105 * u),
        ]
        draw.polygon(cup, fill=(90, 205, 245), outline=INK, width=7)
        # Ice cubes floating inside
        draw.rounded_rectangle([cx_cup - 42 * u, cy_cup - 62 * u, cx_cup - 4 * u, cy_cup - 24 * u], radius=6, fill=WHITE, outline=INK, width=4)
        draw.rounded_rectangle([cx_cup + 8 * u, cy_cup - 46 * u, cx_cup + 44 * u, cy_cup - 10 * u], radius=6, fill=WHITE, outline=INK, width=4)
        # Cup rim
        draw.rounded_rectangle([cx_cup - 90 * u, cy_cup - 104 * u, cx_cup + 90 * u, cy_cup - 78 * u], radius=10, fill=WHITE, outline=INK, width=6)
        # Wide-open thirsty mouth (欠) on the left
        mx, my = cx - 95 * u, cy + 35 * u - bob // 2
        draw.ellipse([mx - 68 * u, my - 56 * u, mx + 68 * u, my + 56 * u], fill=RED, outline=INK, width=7)
        draw.rounded_rectangle([mx - 44 * u, my - 44 * u, mx + 44 * u, my - 18 * u], radius=6, fill=WHITE, outline=INK, width=4)
        draw.ellipse([mx - 36 * u, my + 14 * u, mx + 36 * u, my + 46 * u], fill=(255, 135, 155), outline=INK, width=4)
        # Sparkling water drops
        for di, (dx, dy) in enumerate([(-125, -85), (-55, -110), (145, -95)]):
            dy_anim = int(math.sin(t_local * 7.0 + di * 2.0) * 12 * u)
            draw.ellipse([cx + dx * u - 14 * u, cy + dy * u + dy_anim - 14 * u,
                          cx + dx * u + 14 * u, cy + dy * u + dy_anim + 14 * u], fill=TEAL, outline=INK, width=4)

    elif kind == "rice_bowl":
        # 飯 (RICE / MEAL): Classic Japanese rice bowl (ご飯) with fluffy rice mound + rising steam
        bx, by = cx, cy + 45 * u + bob // 2
        # Fluffy white rice mound on top
        draw.ellipse([bx - 120 * u, by - 105 * u, bx + 120 * u, by + 35 * u], fill=WHITE, outline=INK, width=7)
        # Subtle rice grain texture dots
        for gx, gy in [(-55, -55), (0, -72), (52, -50), (-24, -30), (32, -28)]:
            draw.ellipse([bx + gx * u - 7 * u, by + gy * u - 4 * u, bx + gx * u + 7 * u, by + gy * u + 4 * u], fill=(210, 218, 232))
        # Crimson ceramic bowl body
        draw.chord([bx - 145 * u, by - 125 * u, bx + 145 * u, by + 115 * u], 0, 180, fill=RED, outline=INK, width=7)
        draw.rectangle([bx - 145 * u, by - 18 * u, bx + 145 * u, by + 8 * u], fill=YELLOW, outline=INK, width=6)
        # Bowl base foot
        draw.rounded_rectangle([bx - 62 * u, by + 102 * u, bx + 62 * u, by + 132 * u], radius=8, fill=RED, outline=INK, width=6)
        # Animated rising steam lines
        for si, sx in enumerate([-68, 0, 68]):
            sy_off = int(math.sin(t_local * 5.0 + si * 1.5) * 12 * u)
            draw.arc([bx + sx * u - 18 * u, by - 188 * u + sy_off, bx + sx * u + 18 * u, by - 118 * u + sy_off],
                     240, 100, fill=(140, 155, 175), width=max(4, int(7 * u)))

    elif kind == "exit_foot":
        # 出 (OUT): an open box (凵) at the bottom + a foot stepping UP and OUT of it, with an up arrow
        rise = int((0.5 + 0.5 * math.sin(t_local * 4.0)) * 34 * u)
        lw = max(8, int(22 * u))
        bx, by = cx, cy + 95 * u
        # Open box 凵 (thick U shape)
        draw.line([(bx - 150 * u, by - 95 * u), (bx - 150 * u, by + 70 * u)], fill=INK, width=lw)
        draw.line([(bx - 150 * u, by + 70 * u), (bx + 150 * u, by + 70 * u)], fill=INK, width=lw)
        draw.line([(bx + 150 * u, by + 70 * u), (bx + 150 * u, by - 95 * u)], fill=INK, width=lw)
        # Side-view leg + sneaker stepping UP over the rim of the box (reads as a foot, not a thumb)
        # Shoe sole sits just above the rim; leg goes up out of frame-top of the card
        fx, fy = bx - 110 * u, by - 110 * u - rise
        draw.rounded_rectangle([fx + 8 * u, fy - 250 * u, fx + 72 * u, fy - 70 * u], radius=int(22 * u), fill=(255, 205, 170), outline=INK, width=6)
        shoe = [(fx, fy - 95 * u), (fx + 80 * u, fy - 95 * u), (fx + 105 * u, fy - 55 * u), (fx + 190 * u, fy - 40 * u),
                (fx + 225 * u, fy - 12 * u), (fx + 225 * u, fy), (fx, fy)]
        draw.polygon([(int(x), int(y)) for x, y in shoe], fill=TEAL, outline=INK, width=7)
        draw.rounded_rectangle([fx - 6 * u, fy - 4 * u, fx + 231 * u, fy + 26 * u], radius=int(12 * u), fill=WHITE, outline=INK, width=6)
        for lx in (95, 125, 155):
            draw.line([(fx + lx * u, fy - 50 * u), (fx + (lx + 14) * u, fy - 30 * u)], fill=WHITE, width=max(3, int(7 * u)))
        # Big UP / OUT arrow
        ax, ay = bx + 120 * u, cy - 150 * u - rise // 2
        draw.polygon([
            (ax - 20 * u, ay + 95 * u), (ax - 20 * u, ay + 5 * u), (ax - 50 * u, ay + 5 * u),
            (ax, ay - 55 * u), (ax + 50 * u, ay + 5 * u), (ax + 20 * u, ay + 5 * u), (ax + 20 * u, ay + 95 * u),
        ], fill=YELLOW, outline=INK, width=6)

    elif kind == "enter_wedge":
        # 入 (IN): the glyph's own shape as an arrowhead/wedge pushing INTO a doorway (口 drawn as an opening)
        push = ease_out_cubic(min(1.0, (t_local % 1.6) / 1.1))
        dx0, dy0 = cx, cy + 40 * u
        # Doorway: a 口-shaped frame with a dark opening
        draw.rounded_rectangle([dx0 - 130 * u, dy0 - 60 * u, dx0 + 130 * u, dy0 + 170 * u], radius=int(12 * u), fill=(30, 36, 52), outline=INK, width=8)
        draw.rectangle([dx0 - 130 * u, dy0 - 60 * u, dx0 + 130 * u, dy0 - 30 * u], fill=(120, 80, 50))
        # 入-shaped wedge (long left stroke crossing over the short right one), sliding down into the opening
        wy = dy0 - 175 * u + push * 120 * u
        lw = max(12, int(34 * u))
        draw.line([(dx0 + 20 * u, wy - 70 * u), (dx0 - 95 * u, wy + 95 * u)], fill=RED, width=lw)
        draw.line([(dx0 - 25 * u, wy - 30 * u), (dx0 + 100 * u, wy + 95 * u)], fill=RED, width=lw)
        draw.line([(dx0 - 20 * u, wy - 105 * u), (dx0 + 20 * u, wy - 70 * u)], fill=RED, width=lw)
        # Down/IN arrow on the side
        ax, ay = dx0 + 185 * u, dy0 - 70 * u
        draw.polygon([
            (ax - 20 * u, ay - 95 * u), (ax + 20 * u, ay - 95 * u), (ax + 20 * u, ay - 5 * u), (ax + 50 * u, ay - 5 * u),
            (ax, ay + 55 * u), (ax - 50 * u, ay - 5 * u), (ax - 20 * u, ay - 5 * u),
        ], fill=YELLOW, outline=INK, width=6)

    elif kind == "enter_door":
        # 入 (IN): two legs walking INTO an open doorway, with an arrow pointing in
        walk = (t_local * 0.9) % 1.0
        dx0, dy0 = cx + 70 * u, cy + 10 * u
        # Door frame + dark inside
        draw.rounded_rectangle([dx0 - 95 * u, dy0 - 160 * u, dx0 + 95 * u, dy0 + 150 * u], radius=int(14 * u), fill=(120, 80, 50), outline=INK, width=7)
        draw.rectangle([dx0 - 70 * u, dy0 - 135 * u, dx0 + 70 * u, dy0 + 150 * u], fill=(30, 36, 52))
        # Walker: head + body + two legs shaped like 入
        px = cx - 150 * u + walk * 120 * u
        py = cy + 20 * u
        step = math.sin(t_local * 10.0) * 18 * u
        draw.ellipse([px - 30 * u, py - 150 * u, px + 30 * u, py - 90 * u], fill=(255, 205, 170), outline=INK, width=6)
        draw.line([(px, py - 90 * u), (px, py - 5 * u)], fill=RED, width=max(10, int(26 * u)))
        draw.line([(px, py - 5 * u), (px - 45 * u - step, py + 110 * u)], fill=INK, width=max(8, int(20 * u)))
        draw.line([(px, py - 5 * u), (px + 45 * u + step, py + 110 * u)], fill=INK, width=max(8, int(20 * u)))
        # Arrow pointing INTO the door
        ay = cy - 185 * u
        draw.polygon([
            (cx - 170 * u, ay - 18 * u), (cx - 10 * u, ay - 18 * u), (cx - 10 * u, ay - 44 * u),
            (cx + 60 * u, ay), (cx - 10 * u, ay + 44 * u), (cx - 10 * u, ay + 18 * u), (cx - 170 * u, ay + 18 * u),
        ], fill=RED, outline=INK, width=6)

    elif kind == "free_fire":
        # 無 (ZERO / FREE): Big ¥0 price tag above 4 glowing flame drops (echoing the 灬 radical at bottom of 無)
        tag_y = cy - 55 * u + bob // 2
        # Big ¥0 badge card
        draw.rounded_rectangle(
            [cx - 145 * u, tag_y - 105 * u, cx + 145 * u, tag_y + 75 * u],
            radius=int(28 * u), fill=TEAL, outline=INK, width=7,
        )
        # Inner white ticket highlight + punch hole
        draw.rounded_rectangle(
            [cx - 125 * u, tag_y - 85 * u, cx + 125 * u, tag_y + 55 * u],
            radius=int(18 * u), fill=WHITE, outline=INK, width=4,
        )
        f_zero = font_cached(FONT_EN_BOLD, max(36, int(112 * u)))
        draw_centered_text(draw, cx, tag_y - 18 * u, "¥0", f_zero, TEAL, stroke=4, stroke_fill=INK)
        # 4 glowing fire drops at bottom (灬 = fire burns price to zero)
        for fi, fx_off in enumerate([-135, -45, 45, 135]):
            fx = cx + fx_off * u
            flicker = math.sin(t_local * 9.0 + fi * 1.4) * 14 * u
            fy = cy + 120 * u - flicker * 0.5
            # Outer orange-red flame
            flame = [
                (fx, fy - 72 * u - flicker * 0.4),
                (fx + 32 * u, fy - 5 * u),
                (fx + 22 * u, fy + 44 * u),
                (fx, fy + 56 * u),
                (fx - 22 * u, fy + 44 * u),
                (fx - 32 * u, fy - 5 * u),
            ]
            draw.polygon([(int(x), int(y)) for x, y in flame], fill=(249, 115, 22), outline=INK, width=6)
            # Inner yellow flame core
            core = [
                (fx, fy - 34 * u - flicker * 0.2),
                (fx + 14 * u, fy + 8 * u),
                (fx, fy + 34 * u),
                (fx - 14 * u, fy + 8 * u),
            ]
            draw.polygon([(int(x), int(y)) for x, y in core], fill=YELLOW)

    elif kind == "paid_hand":
        # 有 (HAVE / PAID): Comic hand (ナ) holding a golden ¥ coin + red price tag (肉/月 = having value)
        gy = cy + bob // 2
        # Big golden ¥ coin
        cx_c, cy_c = cx - 45 * u, gy - 45 * u
        draw.ellipse([cx_c - 108 * u, cy_c - 108 * u, cx_c + 108 * u, cy_c + 108 * u], fill=YELLOW, outline=INK, width=7)
        draw.ellipse([cx_c - 82 * u, cy_c - 82 * u, cx_c + 82 * u, cy_c + 82 * u], fill=(255, 232, 102), outline=INK, width=4)
        f_yen = font_cached(FONT_EN_BOLD, max(36, int(116 * u)))
        draw_centered_text(draw, cx_c, cy_c - 4 * u, "¥", f_yen, INK)
        # Red price tag leaning on the right
        tx, ty = cx + 105 * u, gy - 65 * u
        draw.rounded_rectangle([tx - 68 * u, ty - 78 * u, tx + 68 * u, ty + 78 * u], radius=int(18 * u), fill=RED, outline=INK, width=6)
        draw.ellipse([tx - 12 * u, ty - 56 * u, tx + 12 * u, ty - 32 * u], fill=WHITE, outline=INK, width=4)
        f_tag = font_cached(FONT_EN_BOLD, max(24, int(44 * u)))
        draw_centered_text(draw, tx, ty + 16 * u, "PAY", f_tag, WHITE)
        # Open cartoon hand underneath holding them up
        hx, hy = cx - 10 * u, gy + 105 * u
        draw.rounded_rectangle([hx - 125 * u, hy - 34 * u, hx + 115 * u, hy + 46 * u], radius=int(26 * u), fill=(255, 205, 170), outline=INK, width=7)
        # Thumb curling up on the left
        draw.rounded_rectangle([hx - 145 * u, hy - 86 * u, hx - 78 * u, hy - 8 * u], radius=int(22 * u), fill=(255, 205, 170), outline=INK, width=6)
        # Cuff on the right
        draw.rounded_rectangle([hx + 88 * u, hy - 42 * u, hx + 165 * u, hy + 54 * u], radius=int(14 * u), fill=(30, 41, 68), outline=INK, width=6)

    elif kind == "busy_heart":
        # 忙 (BUSY = 忄 heart + 亡 gone): Fading/vanishing heart next to a frantic ticking clock
        gy = cy + bob // 2
        # Left: Heart fading out into rising sparkles (heart = gone)
        hx, hy = cx - 82 * u, gy + 10 * u
        fade = 0.5 + 0.5 * math.sin(t_local * 5.0)
        heart_col = (244, 114, 152) if fade > 0.5 else (255, 165, 190)
        draw.ellipse([hx - 78 * u, hy - 72 * u, hx + 6 * u, hy + 12 * u], fill=heart_col, outline=INK, width=6)
        draw.ellipse([hx - 6 * u, hy - 72 * u, hx + 78 * u, hy + 12 * u], fill=heart_col, outline=INK, width=6)
        draw.polygon([(hx - 74 * u, hy - 18 * u), (hx + 74 * u, hy - 18 * u), (hx, hy + 88 * u)], fill=heart_col, outline=INK, width=6)
        # Cover inner seam of heart
        draw.ellipse([hx - 72 * u, hy - 66 * u, hx + 2 * u, hy + 6 * u], fill=heart_col)
        draw.ellipse([hx - 2 * u, hy - 66 * u, hx + 72 * u, hy + 6 * u], fill=heart_col)
        # Floating vanishing pixels drifting upward from heart
        for pi, (pdx, pdy) in enumerate([(-38, -110), (10, -135), (52, -98), (-12, -165)]):
            drift = int(((t_local * 45 + pi * 18) % 36) * u)
            ps = max(6, int(14 * u))
            draw.rounded_rectangle([hx + pdx * u - ps, hy + pdy * u - drift - ps,
                                    hx + pdx * u + ps, hy + pdy * u - drift + ps],
                                   radius=4, fill=(255, 180, 200), outline=INK, width=3)
        # Right: Frantic spinning clock (too busy!)
        kx, ky = cx + 108 * u, gy + 16 * u
        draw.ellipse([kx - 82 * u, ky - 82 * u, kx + 82 * u, ky + 82 * u], fill=WHITE, outline=TEAL, width=9)
        draw.ellipse([kx - 86 * u, ky - 86 * u, kx + 86 * u, ky + 86 * u], outline=INK, width=5)
        ang_fast = t_local * 8.0
        ang_slow = t_local * 1.4
        draw.line([(kx, ky), (kx + math.cos(ang_fast) * 56 * u, ky + math.sin(ang_fast) * 56 * u)], fill=RED, width=max(5, int(9 * u)))
        draw.line([(kx, ky), (kx + math.cos(ang_slow) * 38 * u, ky + math.sin(ang_slow) * 38 * u)], fill=INK, width=max(6, int(11 * u)))
        draw.ellipse([kx - 10 * u, ky - 10 * u, kx + 10 * u, ky + 10 * u], fill=INK)
        # Alarm bells on top of clock
        draw.ellipse([kx - 82 * u, ky - 108 * u, kx - 30 * u, ky - 56 * u], fill=YELLOW, outline=INK, width=5)
        draw.ellipse([kx + 30 * u, ky - 108 * u, kx + 82 * u, ky - 56 * u], fill=YELLOW, outline=INK, width=5)

    elif kind == "forget_heart":
        # 忘 (FORGET = 亡 gone OVER 心 heart): Heart at bottom + thought bubble "?" drifting away above
        gy = cy + bob // 2
        # Bottom: Warm red heart (心)
        hx, hy = cx, gy + 82 * u
        draw.ellipse([hx - 82 * u, hy - 68 * u, hx + 6 * u, hy + 20 * u], fill=RED, outline=INK, width=6)
        draw.ellipse([hx - 6 * u, hy - 68 * u, hx + 82 * u, hy + 20 * u], fill=RED, outline=INK, width=6)
        draw.polygon([(hx - 78 * u, hy - 14 * u), (hx + 78 * u, hy - 14 * u), (hx, hy + 88 * u)], fill=RED, outline=INK, width=6)
        draw.ellipse([hx - 76 * u, hy - 62 * u, hx + 2 * u, hy + 14 * u], fill=RED)
        draw.ellipse([hx - 2 * u, hy - 62 * u, hx + 76 * u, hy + 14 * u], fill=RED)
        # Rising trail dots from heart to cloud
        for di, (ddx, ddy, dr) in enumerate([(-12, -16, 12), (8, -48, 16)]):
            draw.ellipse([cx + ddx * u - dr * u, gy + ddy * u - dr * u,
                          cx + ddx * u + dr * u, gy + ddy * u + dr * u], fill=(226, 232, 240), outline=INK, width=4)
        # Top: Drifting thought cloud with "?" slipping away (亡 = gone)
        drift_x = math.sin(t_local * 3.5) * 18 * u
        drift_y = -abs(math.sin(t_local * 2.5)) * 14 * u
        qx, qy = cx + drift_x, gy - 118 * u + drift_y
        for ox, oy, r in [(-58, 12, 46), (58, 12, 46), (-22, -18, 52), (24, -14, 50), (0, 14, 52)]:
            draw.ellipse([qx + ox * u - r * u, qy + oy * u - r * u,
                          qx + ox * u + r * u, qy + oy * u + r * u], fill=(241, 245, 249), outline=INK, width=5)
        for ox, oy, r in [(-54, 12, 41), (54, 12, 41), (-20, -16, 47), (22, -12, 45), (0, 14, 47)]:
            draw.ellipse([qx + ox * u - r * u, qy + oy * u - r * u,
                          qx + ox * u + r * u, qy + oy * u + r * u], fill=(241, 245, 249))
        f_q = font_cached(FONT_EN_BOLD, max(36, int(92 * u)))
        draw_centered_text(draw, qx, qy + 2 * u, "?", f_q, PURPLE, stroke=4, stroke_fill=INK)


def paste_chibi_card(canvas: Image.Image, img_src: Image.Image, cx: int, cy: int, size: int, scale: float, accent_rgb):
    if img_src is None or scale <= 0.08:
        return
    target = int(size * scale)
    if target < 16:
        return
    im = img_src.copy()
    im.thumbnail((target, target), Image.Resampling.LANCZOS)
    iw, ih = im.size
    x0, y0 = cx - iw // 2, cy - ih // 2
    draw = ImageDraw.Draw(canvas)
    pad = 16
    draw_sleek_card(draw, [x0 - pad, y0 - pad, x0 + iw + pad, y0 + ih + pad], fill=WHITE, radius=36, border_col=accent_rgb, border_w=6, shadow=14)
    canvas.paste(im, (x0, y0))


def ease_in_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


_STICKER_CACHE = {}


def paste_sticker(canvas, im, cx, base_y, h, scale=1.0, rot=0, flip=False, dx=0, dy=0, sx=1.0, sy=1.0):
    """Alpha-paste an RGBA sprite with its feet at base_y. Sizes/rotations are quantized and cached."""
    hh = int(round(h * scale * sy / 4.0)) * 4
    if im is None or hh < 8:
        return
    ww = int(round(im.width * (h * scale * sx) / im.height / 4.0)) * 4
    key = (id(im), ww, hh, flip, int(rot))
    spr = _STICKER_CACHE.get(key)
    if spr is None:
        spr = im.resize((max(4, ww), hh), Image.Resampling.LANCZOS)
        if flip:
            spr = spr.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        if int(rot):
            spr = spr.rotate(int(rot), resample=Image.Resampling.BICUBIC, expand=True)
        if len(_STICKER_CACHE) > 600:
            _STICKER_CACHE.clear()
        _STICKER_CACHE[key] = spr
    canvas.paste(spr, (int(cx - spr.width / 2 + dx), int(base_y - spr.height + dy)), spr)


def render_stickers(canvas, scene, t_local, loaded_images):
    """Mascot / prop sprites. Every motion is a pure function of t_local so the loop frame equals frame 0."""
    for st in scene.get("stickers", []):
        im = loaded_images.get(st["img"])
        if im is None:
            continue
        t = t_local - st.get("t_in", 0.0)
        if t < 0:
            continue
        anim = st.get("anim", "bob")
        scale, rot, dx, dy, sx, sy = 1.0, 0, 0, 0, 1.0, 1.0
        if st.get("pop"):
            scale = min(1.06, ease_out_back(t / 0.28))
            if scale < 0.1:
                continue
        if anim == "bob":
            dy = int(math.sin(t * 5.0) * 10)
            rot = int(round(math.sin(t * 5.0) * 3))
        elif anim == "shiver":
            dx = int(math.sin(t * 70.0) * 6)
            sy = 1.0 + 0.03 * math.sin(t * 9.0)
        elif anim == "hop":
            ph = (t * 2.4) % 1.0
            dy = -int(math.sin(ph * math.pi) * st.get("hop_px", 90))
            if ph < 0.12 or ph > 0.92:  # squash on landing
                sx, sy = 1.08, 0.92
        paste_sticker(canvas, im, st["x"], st["y"], st["h"], scale=scale, rot=rot, flip=st.get("flip", False),
                      dx=dx, dy=dy, sx=sx, sy=sy)


_BG_CACHE = {}


def render_bg_image(scene, cam_t, loaded_images):
    """Illustrated background with a slow camera push-in + horizontal drift (parallax: the foreground stays put)."""
    src = loaded_images.get(scene["bg_image"])
    cam = scene.get("cam", {})
    z0, z1, cd = cam.get("z0", 1.0), cam.get("z1", 1.0), max(0.05, cam.get("dur", 1.0))
    p = ease_in_out(cam_t / cd)
    z = z0 + (z1 - z0) * p
    pan = cam.get("pan0", 0.0) + (cam.get("pan1", 0.0) - cam.get("pan0", 0.0)) * p
    key = (scene["bg_image"], scene.get("bg_blur", 0), json.dumps(scene.get("bg_tint")), round(z, 4), int(pan))
    hit = _BG_CACHE.get(key)
    if hit is not None:
        return hit.copy()
    base_key = (scene["bg_image"], scene.get("bg_blur", 0), json.dumps(scene.get("bg_tint")))
    base = _BG_CACHE.get(base_key)
    if base is None:
        base = src
        if scene.get("bg_blur"):
            from PIL import ImageFilter
            base = base.filter(ImageFilter.GaussianBlur(scene["bg_blur"]))
        if scene.get("bg_tint"):
            tint = scene["bg_tint"]
            base = Image.blend(base, Image.new("RGB", base.size, hex_to_rgb(tint["color"])), tint.get("alpha", 0.3))
        _BG_CACHE[base_key] = base
    bw, bh = base.size
    # Visible window in source pixels: cover the 1080x1920 frame, then shrink by the zoom
    s = max(W / bw, H / bh)
    vw, vh = W / s / z, H / s / z
    cx = bw / 2 + pan / s
    cy = bh / 2 + cam.get("y_focus", 0.0) * (bh - vh) / 2
    x0 = min(max(0.0, cx - vw / 2), bw - vw)
    y0 = min(max(0.0, cy - vh / 2), bh - vh)
    frame = base.resize((W, H), Image.Resampling.BILINEAR, box=(x0, y0, x0 + vw, y0 + vh))
    if len(_BG_CACHE) > 400:
        _BG_CACHE.clear()
    _BG_CACHE[key] = frame
    return frame.copy()


def draw_confetti(draw, t, origin, seed=9, n=80):
    """Seeded confetti burst: fixed per-piece params, position is a pure function of t."""
    if t < 0 or t > 1.4:
        return
    rng = np.random.default_rng(seed)
    cols = [(255, 212, 0), (20, 184, 166), (255, 255, 255), (244, 63, 94), (99, 102, 241)]
    ang = rng.uniform(-math.pi * 0.95, -math.pi * 0.05, n)
    spd = rng.uniform(900, 1600, n)
    life = rng.uniform(0.9, 1.3, n)
    spin = rng.uniform(-14, 14, n)
    ci = rng.integers(0, len(cols), n)
    ox = rng.uniform(-60, 60, n)
    for i in range(n):
        if t > life[i]:
            continue
        x = origin[0] + ox[i] + math.cos(ang[i]) * spd[i] * t
        y = origin[1] + math.sin(ang[i]) * spd[i] * t + 0.5 * 2400 * t * t
        a = spin[i] * t + i
        hw, hh = 5 * abs(math.cos(a * 0.7)) + 2, 10
        ca, sa = math.cos(a), math.sin(a)
        pts = [(x + ca * px - sa * py, y + sa * px + ca * py) for px, py in ((-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh))]
        draw.polygon(pts, fill=cols[ci[i]], outline=INK)


_STAMP = {}


def paste_stamp(canvas, text, cx, cy, t, color=(225, 29, 72)):
    """Rubber 'CORRECT!' stamp: slams from 300% at -18deg to 90% at -8deg by frame 5, settles 100% by frame 9."""
    if t < 0:
        return
    if "base" not in _STAMP:
        f = load_font(FONT_EN_BOLD, 96)
        tmp = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
        bb = tmp.textbbox((0, 0), text, font=f)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        pad = 34
        im = Image.new("RGBA", (tw + pad * 2 + 20, th + pad * 2 + 20), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([10, 10, im.width - 10, im.height - 10], radius=26, fill=(255, 255, 255, 235), outline=color + (255,), width=12)
        d.text((im.width // 2 - tw // 2 - bb[0], im.height // 2 - th // 2 - bb[1]), text, font=f, fill=color + (255,))
        _STAMP["base"] = im
    fr = t * FPS
    if fr < 5:
        k = ease_out_cubic(fr / 5.0)
        sc, rot = 2.4 + (0.9 - 2.4) * k, -18 + 10 * k
    elif fr < 9:
        k = ease_out_cubic((fr - 5) / 4.0)
        sc, rot = 0.9 + 0.1 * k, -8
    else:
        sc, rot = 1.0, -8
    key = (round(sc, 2), int(round(rot)))
    spr = _STAMP.get(key)
    if spr is None:
        b = _STAMP["base"]
        spr = b.resize((max(4, int(b.width * sc)), max(4, int(b.height * sc))), Image.Resampling.BILINEAR)
        spr = spr.rotate(-int(round(rot)), resample=Image.Resampling.BICUBIC, expand=True)
        _STAMP[key] = spr
    canvas.paste(spr, (int(cx - spr.width / 2), int(cy - spr.height / 2)), spr)


def draw_hormozi_subs(draw, chunks, t_local, font_sub, cy=1520):
    active = None
    for ch in chunks:
        if ch["start"] <= t_local <= ch["end"]:
            active = ch
            break
    if not active:
        return

    space_w = 18
    metrics = []
    total_w = 0
    for w in active["words"]:
        txt = w["text"].upper()
        bb = draw.textbbox((0, 0), txt, font=font_sub, stroke_width=10)
        ww, wh = bb[2] - bb[0], bb[3] - bb[1]
        is_act = w["start"] <= t_local <= (w["end"] + 0.08)
        metrics.append((txt, ww, wh, is_act, bb[1]))
        total_w += ww + space_w
    total_w -= space_w

    x = W // 2 - total_w // 2
    for txt, ww, wh, is_act, top_off in metrics:
        col = YELLOW if is_act else WHITE
        y = cy - wh // 2 - top_off - (8 if is_act else 0)
        draw.text((x + 4, y + 6), txt, font=font_sub, fill=INK, stroke_width=12, stroke_fill=INK)
        draw.text((x, y), txt, font=font_sub, fill=col, stroke_width=10, stroke_fill=INK)
        x += ww + space_w


def get_dur(path: str) -> float:
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", path],
        capture_output=True, text=True, check=True,
    )
    return float(res.stdout.strip())


async def synthesize_scene_audio(text: str, voice: str, rate: str, out_mp3: str, say_map=None):
    # Captions use `text`; the TTS gets respellings (e.g. Deguchi -> Deh-goo-chee) so the voice says them right.
    tts_text = text
    for k, v in (say_map or {}).items():
        tts_text = tts_text.replace(k, v)
    last_err = None
    bounds = []
    for attempt in range(4):
        try:
            bounds = []
            comm = edge_tts.Communicate(tts_text, voice=voice, rate=rate, boundary="WordBoundary")
            with open(out_mp3, "wb") as fh:
                async for chunk in comm.stream():
                    if chunk["type"] == "audio":
                        fh.write(chunk["data"])
                    elif chunk["type"] == "WordBoundary":
                        bounds.append((chunk["offset"] / 1e7, (chunk["offset"] + chunk["duration"]) / 1e7))
            last_err = None
            break
        except Exception as e:
            last_err = e
            await asyncio.sleep(0.8 * (attempt + 1))
    if last_err:
        raise last_err

    trimmed = out_mp3.replace(".mp3", "_trim.mp3")
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", out_mp3,
            "-af", "silenceremove=start_periods=1:start_silence=0.03:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_silence=0.05:start_threshold=-45dB,areverse",
            trimmed,
        ],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
    )
    os.replace(trimmed, out_mp3)

    dur = get_dur(out_mp3)
    raw_words = text.split()
    # Real word timings from the TTS (shifted by the trimmed lead-in) when they map 1:1 onto the caption words
    if bounds and len(bounds) == len(raw_words):
        shift = bounds[0][0] - 0.03
        words = []
        for i, (w, (b0, b1)) in enumerate(zip(raw_words, bounds)):
            nxt = bounds[i + 1][0] - shift if i + 1 < len(bounds) else dur
            words.append({"text": w, "start": max(0.0, b0 - shift), "end": max(b1 - shift, min(nxt, dur) - 0.02)})
        return words, dur
    weights = [max(2, len(w)) + (2 if w[-1:] in ".,!?…" else 0) for w in raw_words]
    total_w = sum(weights) or 1
    words = []
    cur = 0.02
    for w, wt in zip(raw_words, weights):
        wdur = max(0.08, (dur - 0.04) * (wt / total_w))
        words.append({"text": w, "start": cur, "end": cur + wdur})
        cur += wdur
    return words, dur


def build_chunks(words, max_words=3):
    """Phrase captions: a chunk ends at sentence punctuation or after max_words, never across a sentence."""
    chunks, grp = [], []
    for w in words:
        grp.append(w)
        if len(grp) >= max_words or w["text"][-1:] in ".,!?:;…":
            chunks.append(grp)
            grp = []
    if grp:
        chunks.append(grp)
    out = []
    for i, g in enumerate(chunks):
        # A chunk hands over exactly when the next one starts (never overlaps it -> no 0.1s stale caption)
        end = chunks[i + 1][0]["start"] - 0.01 if i + 1 < len(chunks) else g[-1]["end"] + 0.12
        out.append({"words": g, "start": g[0]["start"], "end": end})
    return out


SIGN_GREY = (150, 160, 180)


def draw_sign_word(draw, cx, cy, word, diff_idx, diff_col, font, other_col=SIGN_GREY):
    """Draw a kanji word centred at (cx, cy); the differing character gets its own colour.
    Returns the (x0, x1) span of the differing character for underline effects."""
    widths = []
    for ch in word:
        bb = draw.textbbox((0, 0), ch, font=font)
        widths.append((bb[2] - bb[0], bb))
    gap = 16
    total = sum(w for w, _ in widths) + gap * (len(word) - 1)
    x = cx - total // 2
    span = (cx, cx)
    for i, ch in enumerate(word):
        w, bb = widths[i]
        th = bb[3] - bb[1]
        draw.text((x - bb[0], cy - th // 2 - bb[1]), ch, font=font, fill=diff_col if i == diff_idx else other_col)
        if i == diff_idx:
            span = (x, x + w)
        x += w + gap
    return span


def render_stacked_signs(canvas, draw, scene, t_local, scene_dur, fonts):
    """Duel hook as two real-looking Japanese station sign plates (black plate, white/colour kanji).
    Optional reveal_idx turns it into the answer beat (winner glows, loser greys out)."""
    ys = scene.get("plate_ys", [610, 960])
    pw, ph = 900, 330
    reveal = scene.get("reveal_idx")
    rp = ease_out_back(t_local / 0.25) if reveal is not None else 0.0
    for idx, item in enumerate(scene["items"]):
        ic = hex_to_rgb(item["color"])
        cy = ys[idx]
        win = reveal is not None and idx == reveal
        lose = reveal is not None and idx != reveal
        sc = 1.0 + (0.05 * min(1.0, rp) if win else 0.0)
        w2, h2 = int(pw * sc) // 2, int(ph * sc) // 2
        plate = (70, 76, 92) if lose else INK
        border = TEAL if win else ((110, 118, 136) if lose else (60, 66, 84))
        draw_sleek_card(draw, [W // 2 - w2, cy - h2, W // 2 + w2, cy + h2], fill=plate, radius=30,
                        border_col=border, border_w=12 if win else 6, shadow=14)
        dcol = (125, 132, 150) if lose else ic
        ocol = (110, 118, 136) if lose else SIGN_GREY
        span = draw_sign_word(draw, W // 2, cy - 6, item["kanji"], item.get("diff", 0), dcol, fonts["jp_sign"], ocol)
        # Underline wipe under the differing character (0.35s -> 0.8s) on the question beat
        if reveal is None and t_local >= 0.35:
            wp = ease_out_cubic((t_local - 0.35) / 0.45)
            ux0, ux1 = span
            draw.rounded_rectangle([ux0, cy + 118, ux0 + int((ux1 - ux0) * wp), cy + 130], radius=6, fill=ic)
        # Answer tags on the reveal beat
        if reveal is not None and item.get("tag"):
            tw = 560
            tcol = TEAL if win else (110, 118, 136)
            ty = cy + h2 - 6
            draw_sleek_card(draw, [W // 2 - tw // 2, ty - 36, W // 2 + tw // 2, ty + 36], fill=tcol, radius=36, shadow=6)
            tag_f = fit_font(draw, item["tag"], FONT_EN_BOLD, 44, tw - 60)
            draw_centered_text(draw, W // 2, ty, item["tag"], tag_f, WHITE)
    # "口 = opening" helper pill pops between the plates (0.8s -> 1.5s)
    helper = scene.get("helper_pill")
    if helper and reveal is None and t_local >= 0.8:
        hp = min(1.05, ease_out_back((t_local - 0.8) / 0.3))
        hw, hh = int(400 * hp), int(76 * hp)
        hy = (ys[0] + ys[1]) // 2
        draw_sleek_card(draw, [W // 2 - hw // 2, hy - hh // 2, W // 2 + hw // 2, hy + hh // 2], fill=WHITE, radius=38, border_col=INK, border_w=5, shadow=6)
        if hp > 0.6:
            draw_centered_mixed(draw, W // 2, hy + 2, helper, fonts["vi_md"], fonts["jp_sm"], INK)
    # Countdown bar + 3-2-1 badge (question beat only)
    if reveal is None:
        rem = max(0.0, 1.0 - t_local / max(scene_dur, 0.1))
        by = scene.get("timer_y", 1190)
        draw.rounded_rectangle([190, by - 14, 890, by + 14], radius=14, fill=(40, 52, 78))
        if rem > 0.02:
            bw = int(700 * rem)
            draw.rounded_rectangle([W // 2 - bw // 2, by - 14, W // 2 + bw // 2, by + 14], radius=14, fill=RED)
        if scene.get("countdown_321"):
            step = max(1, min(3, int(math.ceil(rem * 3.0))))
            frac = (rem * 3.0) % 1.0
            cr = int(54 * (1.0 + 0.14 * max(0.0, frac - 0.5) * 2.0))
            draw.ellipse([W // 2 - cr, by - cr, W // 2 + cr, by + cr], fill=RED, outline=INK, width=6)
            draw_centered_text(draw, W // 2, by - 3, str(step), fonts["vi_lg"], WHITE, stroke=4, stroke_fill=INK)


SIGN_YELLOW = (255, 212, 0)
CHECK_GREEN = (22, 163, 74)


def draw_paving(draw, y0=1450, y1=1620):
    """Japanese tactile paving strip: grey band with yellow dot rows (real station-floor anchor)."""
    draw.rectangle([0, y0, W, y1], fill=(75, 85, 99))
    draw.rectangle([0, y0, W, y0 + 8], fill=(55, 65, 81))
    for ry in range(y0 + 40, y1 - 20, 60):
        for rx in range(30, W, 60):
            draw.ellipse([rx - 14, ry - 14, rx + 14, ry + 14], fill=SIGN_YELLOW, outline=(180, 150, 0), width=2)


_FONT_CACHE = {}


def font_cached(path, size):
    key = (path, int(size))
    f = _FONT_CACHE.get(key)
    if f is None:
        f = _FONT_CACHE[key] = load_font(path, int(size))
    return f


def _draw_plate(d, x0, y0, x1, y1, item, state, fonts, sign_font, ring=False, mark=None, neutral=False):
    """One yellow station plate drawn into draw context d. state = normal | win | lose."""
    cy = (y0 + y1) // 2
    lose, win = state == "lose", state == "win"
    plate = (190, 190, 190) if lose else SIGN_YELLOW
    draw_sleek_card(d, [x0, y0, x1, y1], fill=plate, radius=18,
                    border_col=CHECK_GREEN if win else INK, border_w=14 if win else 8, shadow=14)
    lx = x0 + 95
    if ring:
        d.ellipse([lx - 76, cy - 76, lx + 76, cy + 76], fill=WHITE, outline=INK, width=6)
    d.ellipse([lx - 58, cy - 58, lx + 58, cy + 58], fill=INK)
    draw_centered_text(d, lx, cy - 3, item["letter"], fonts["vi_lg"], plate)
    if lose:
        dcol = ocol = (120, 120, 120)
    elif neutral and not win:
        dcol = ocol = INK  # no colour hint before the reveal
    else:
        dcol, ocol = hex_to_rgb(item.get("sign_color", item["color"])), INK
    draw_sign_word(d, (x0 + x1) // 2 + 10, cy - 4, item["kanji"], item.get("diff", 0), dcol, sign_font, ocol)
    ax, ay = x1 - 100, cy
    d.polygon([(ax - 50, ay - 16), (ax + 4, ay - 16), (ax + 4, ay - 46), (ax + 56, ay),
               (ax + 4, ay + 46), (ax + 4, ay + 16), (ax - 50, ay + 16)], fill=ocol)
    if mark:
        mx, my = x1 - 20, y0 + 10
        d.ellipse([mx - 52, my - 52, mx + 52, my + 52], fill=CHECK_GREEN if mark == "ok" else RED, outline=WHITE, width=6)
        if mark == "ok":
            d.line([(mx - 24, my + 2), (mx - 6, my + 22), (mx + 26, my - 20)], fill=WHITE, width=12)
        else:
            d.line([(mx - 20, my - 20), (mx + 20, my + 20)], fill=WHITE, width=12)
            d.line([(mx - 20, my + 20), (mx + 20, my - 20)], fill=WHITE, width=12)


def draw_giant_number(draw, cx, cy, txt, size):
    f = font_cached(FONT_EN_BOLD, max(20, int(size / 8) * 8))
    draw_centered_text(draw, cx + 8, cy + 12, txt, f, INK, stroke=24, stroke_fill=INK)
    draw_centered_text(draw, cx, cy, txt, f, INK, stroke=24, stroke_fill=INK)
    draw_centered_text(draw, cx, cy, txt, f, RED, stroke=13, stroke_fill=WHITE)


def render_station_signs(canvas, draw, scene, t_local, scene_dur, fonts, sub_chunks):
    """Two ceiling-hung yellow/black station sign plates labelled A/B.
    beat = question | countdown (number synced to the spoken 3-2-1 words) | reveal (loser drops, CORRECT stamp)."""
    beat = scene.get("beat", "question")
    ys = scene.get("plate_ys", [690, 1030])
    pw, ph = scene.get("plate_w", 900), scene.get("plate_h", 290)
    rod = scene.get("rod_len", 60)
    sign_font = font_cached(FONT_JP_BOLD, scene["sign_size"]) if scene.get("sign_size") else fonts["jp_sign"]
    neutral = scene.get("neutral_glyphs", False)
    reveal = scene.get("reveal_idx") if beat == "reveal" else None
    rp = min(1.0, ease_out_back(t_local / 0.25)) if reveal is not None else 0.0
    drop = reveal is not None and scene.get("drop_loser")
    falling = [(i, it, ys[i]) for i, it in enumerate(scene["items"]) if drop and i != reveal]
    # Loser plate: squash, snap off its rods, tilt and fall out of frame (drawn first: it falls behind the winner)
    for idx, item, cy in falling:
        tf = t_local - 0.10
        dy = 0.5 * 2600 * max(0.0, tf) ** 2
        if cy - ph // 2 + dy > H:
            continue
        pad = 120
        layer = Image.new("RGBA", (pw + pad * 2, ph + pad * 2), (0, 0, 0, 0))
        _draw_plate(ImageDraw.Draw(layer), pad, pad, pad + pw, pad + ph, item, "lose", fonts, sign_font, mark="no")
        if tf < 0:
            k = math.sin(math.pi * min(1.0, t_local / 0.10))
            layer = layer.resize((int(layer.width * (1 + 0.10 * k)), int(layer.height * (1 - 0.15 * k))), Image.Resampling.BILINEAR)
            rot = 0.0
        else:
            rot = -12 * min(1.0, tf / 0.2) - 30 * max(0.0, tf - 0.2)
        if rot:
            layer = layer.rotate(rot, resample=Image.Resampling.BILINEAR, expand=True)
        canvas.paste(layer, (int(W // 2 - layer.width / 2), int(cy + dy - layer.height / 2)), layer)
    for idx, item in enumerate(scene["items"]):
        cy = ys[idx]
        win = reveal is not None and idx == reveal
        lose = reveal is not None and idx != reveal
        sc = 1.0 + (0.05 * rp if win else 0.0)
        w2, h2 = int(pw * sc) // 2, int(ph * sc) // 2
        x0, x1, y0, y1 = W // 2 - w2, W // 2 + w2, cy - h2, cy + h2
        for rx in (W // 2 - pw // 2 + 140, W // 2 + pw // 2 - 140):  # rods stay even when the plate drops
            draw.rectangle([rx - 7, cy - ph // 2 - rod, rx + 7, cy - ph // 2], fill=(120, 128, 140))
        state = "win" if win else ("lose" if lose else "normal")
        ring = beat == "question" and t_local >= 1.0 and int((t_local - 1.0) / 0.55) % 2 == idx
        if lose and drop:
            continue
        _draw_plate(draw, x0, y0, x1, y1, item, state, fonts, sign_font, ring=ring,
                    mark=("ok" if win else "no") if (reveal is not None and not scene.get("stamp")) else None, neutral=neutral)
        if reveal is not None and item.get("tag") and (win or not drop):
            tw = scene.get("tag_w", 640)
            tcx = scene.get("tag_cx", W // 2)
            ty = y1 - 6
            draw_sleek_card(draw, [tcx - tw // 2, ty - 38, tcx + tw // 2, ty + 38],
                            fill=CHECK_GREEN if win else (75, 85, 99), radius=38, shadow=6)
            draw_centered_text(draw, tcx, ty, item["tag"], fit_font(draw, item["tag"], FONT_EN_BOLD, 46, tw - 60), WHITE)
        if win and scene.get("stamp"):
            paste_stamp(canvas, scene["stamp"], scene.get("stamp_xy", [x1 - 200, y0 - 20])[0],
                        scene.get("stamp_xy", [x1 - 200, y0 - 20])[1], t_local - scene.get("stamp_t", 0.12))
    # Comment ask (question beat; also countdown unless a giant countdown takes its place)
    giant = scene.get("giant_count")
    if scene.get("ask_pill") and (beat == "question" or (beat == "countdown" and not giant)):
        ask = scene["ask_pill"]
        aw = scene.get("ask_w", 560)
        acx, ay = scene.get("ask_xy", [W // 2 - (110 if beat == "countdown" else 0), ys[1] + ph // 2 + 70])
        draw_sleek_card(draw, [acx - aw // 2, ay - 40, acx + aw // 2, ay + 40], fill=WHITE, radius=40, border_col=INK, border_w=5, shadow=8)
        draw_centered_text(draw, acx, ay, ask, fit_font(draw, ask, FONT_EN_BOLD, 48, aw - 60), INK)
    if beat == "countdown":
        # Number follows the spoken words: before word 1 -> 3, after "two" starts -> 2, etc.
        words = [w for ch in sub_chunks for w in ch["words"]]
        idx = -1
        for i, w in enumerate(words):
            if t_local >= w["start"] - 0.02:
                idx = i
        step = max(1, 3 - max(0, idx))
        since = t_local - (words[idx]["start"] if idx >= 0 and words else 0.0)
        if giant:
            gx, gy = scene.get("count_xy", [W // 2, (ys[0] + ys[1]) // 2])
            gs = scene.get("count_size", 300)
            if since < 0.12:
                s = 1.25 * ease_out_cubic(since / 0.12)
            elif since < 0.20:
                s = 1.25 - 0.25 * ease_out_cubic((since - 0.12) / 0.08)
            else:
                s = 1.0
            if idx < 0:
                s = 1.0
            if s > 0.15:
                draw_giant_number(draw, gx, gy, str(step), gs * s)
        else:
            cr = int(72 * (1.0 + 0.22 * max(0.0, 1.0 - since / 0.18)))
            bx_, by_ = W // 2 + 290, ys[1] + ph // 2 + 70
            draw.ellipse([bx_ - cr, by_ - cr, bx_ + cr, by_ + cr], fill=RED, outline=WHITE, width=8)
            draw_centered_text(draw, bx_, by_ - 5, str(step), font_cached(FONT_EN_BOLD, 104), WHITE, stroke=4, stroke_fill=INK)
    if reveal is not None and scene.get("confetti"):
        cxy = scene.get("confetti_xy", [W // 2, ys[reveal] - ph // 2])
        draw_confetti(draw, t_local - 0.08, cxy, seed=scene.get("confetti_seed", 9))


def render_cover(meta, out_png):
    """Grid cover: same yellow sign look every day, kanji in the same spot, inside the 3:4 crop."""
    cv = meta["cover"]
    canvas = make_rich_gradient(hex_to_rgb(cv.get("bg_top", "#FFE45C")), hex_to_rgb(cv.get("bg_bot", "#FFC928")))
    draw = ImageDraw.Draw(canvas)
    if cv.get("badge"):
        f_b = load_font(FONT_EN_BOLD, 52)
        draw_sleek_card(draw, [120, 300 - 44, 120 + 260, 300 + 44], fill=INK, radius=30, shadow=0)
        draw_centered_text(draw, 250, 298, cv["badge"], f_b, YELLOW)
    if cv.get("pill"):
        f_p = fit_font(draw, cv["pill"], FONT_EN_BOLD, 50, 560)
        draw_sleek_card(draw, [W - 120 - 600, 300 - 44, W - 120, 300 + 44], fill=RED, radius=40, shadow=0)
        draw_centered_text(draw, W - 120 - 300, 298, cv["pill"], f_p, WHITE)
    draw_sleek_card(draw, [W // 2 - 420, 900 - 230, W // 2 + 420, 900 + 230], fill=INK, radius=40, shadow=16)
    draw_sign_word(draw, W // 2, 892, cv["kanji"], cv.get("diff", 0), hex_to_rgb(cv.get("diff_color", "#18B29E")),
                   load_font(FONT_JP_BOLD, 300), WHITE)
    f_q = load_font(FONT_EN_BOLD, 96)
    draw_centered_text(draw, W // 2, 1250, cv["question"], f_q, INK)
    canvas.save(out_png)


def render_v4_frame(scene, t_local, scene_dur, t_global, total_dur, meta, loaded_images, grad_cache, fonts, sub_chunks, cam_t=None):
    if scene.get("bg_image") and scene["bg_image"] in loaded_images:
        canvas = render_bg_image(scene, t_local if cam_t is None else cam_t, loaded_images)
    else:
        bg_top = hex_to_rgb(scene.get("bg_top", "#11182C"))
        bg_bot = hex_to_rgb(scene.get("bg_bot", "#1D3557"))
        gkey = (bg_top, bg_bot)
        if gkey not in grad_cache:
            grad_cache[gkey] = make_rich_gradient(bg_top, bg_bot)
        canvas = grad_cache[gkey].copy()
    draw = ImageDraw.Draw(canvas)
    accent = hex_to_rgb(scene.get("accent", "#FFD610"))
    if scene.get("bokeh", True):
        draw_ambient_motion(draw, t_global, accent)

    stype = scene["type"]
    # Clean floating top header (NO edge bar, NO white border!). Hidden on the hook: max 2 text blocks there.
    if stype != "duel_hook":
        draw_centered_text(draw, W // 2, 118, f"{meta['series_tag']}  •  JLPT {meta['level']}", fonts["vi_sm"], WHITE, stroke=5, stroke_fill=INK)
    # Sleek glowing progress bar inside safe zone
    prog = min(1.0, max(0.0, t_global / max(total_dur, 0.1)))
    bar_fill = hex_to_rgb(scene["bar_color"]) if scene.get("bar_color") else YELLOW
    # Station-sign hook beats skip the progress bar so the loop-tail frame is identical to frame 0
    if scene.get("sign_style") != "station":
        draw.rounded_rectangle([120, 158, 960, 170], radius=6, fill=(40, 52, 78))
        if prog > 0.02:
            draw.rounded_rectangle([120, 158, 120 + int(840 * prog), 170], radius=6, fill=bar_fill)
    if scene.get("paving"):
        draw_paving(draw)
    safe = bool(meta.get("safe_layout"))

    p_in = ease_out_back(t_local / 0.28)
    p_in2 = ease_out_back(max(0.0, (t_local - 0.15) / 0.28))
    pulse = 1.0 + 0.025 * math.sin(t_local * 6.0)

    if stype == "duel_hook":
        # RETENTION HOOK (Day 6+ / Upgraded Day 8+):
        # Both kanji visible from FRAME 0 + optional real-world context pill + pulsing 3-2-1 countdown.
        ctx_pill = scene.get("context_pill")
        station = scene.get("sign_style") == "station"
        if ctx_pill:
            # Station layout keeps all text below the platform top tabs (y >= 300)
            py = scene.get("pill_y", 330 if station else 233)
            pw2 = 380 if station else 320
            pill_f = fit_font(draw, ctx_pill, FONT_EN_BOLD, 44 if station else 42, pw2 * 2 - 60)
            draw_sleek_card(draw, [W // 2 - pw2, py - 39, W // 2 + pw2, py + 39], fill=RED, radius=36, border_col=YELLOW, border_w=4, shadow=8)
            draw_centered_text(draw, W // 2, py, ctx_pill, pill_f, WHITE)
            q_y = 440 if station else 355
        else:
            q_y = 330
        q_col = hex_to_rgb(scene["q_color"]) if scene.get("q_color") else YELLOW
        if scene.get("q_color"):
            # Dark question on a bright background: no heavy stroke needed
            qs = 8 if scene.get("q_stroke") else 0
            q_font = fit_font(draw, scene["question"], FONT_EN_BOLD, 96, 960, stroke=qs)
            draw_centered_text(draw, W // 2, scene.get("q_y", q_y), scene["question"], q_font, q_col, stroke=qs,
                               stroke_fill=hex_to_rgb(scene["q_stroke"]) if qs else INK)
        else:
            q_font = fit_font(draw, scene["question"], FONT_EN_BOLD, 96, 980, stroke=10)
            draw_centered_text(draw, W // 2, q_y, scene["question"], q_font, YELLOW, stroke=10, stroke_fill=INK)
        if station:
            render_station_signs(canvas, draw, scene, t_local, scene_dur, fonts, sub_chunks)
            stype = "_done"
        elif scene.get("layout") == "stacked":
            render_stacked_signs(canvas, draw, scene, t_local, scene_dur, fonts)
            stype = "_done"
    if stype == "duel_hook":
        s0 = 0.9 + 0.1 * min(1.05, ease_out_back(t_local / 0.30))  # never starts empty
        card_w, card_h = 440, 585
        xs = [W // 2 - 250, W // 2 + 250]
        cy = 900
        for idx, item in enumerate(scene["items"]):
            ic = hex_to_rgb(item["color"])
            bob = int(math.sin(t_local * 5.5 + idx * math.pi) * 16)
            alt_pulse = 1.0 + 0.03 * math.sin(t_local * 6.5 + idx * math.pi)
            cw, ch = int(card_w * s0 * pulse * alt_pulse), int(card_h * s0 * pulse * alt_pulse)
            ccx, ccy = xs[idx], cy + bob
            draw_sleek_card(draw, [ccx - cw // 2, ccy - ch // 2, ccx + cw // 2, ccy + ch // 2], fill=WHITE, radius=40, border_col=ic, border_w=8, shadow=16)
            lbl = item.get("label", "?")
            bw_lbl = 165 if len(lbl) > 2 else 70
            draw_sleek_card(draw, [ccx - bw_lbl, ccy - ch // 2 + 26, ccx + bw_lbl, ccy - ch // 2 + 116], fill=ic, radius=24, shadow=0)
            lbl_font = fit_font(draw, lbl, FONT_EN_BOLD, 56 if len(lbl) > 2 else 68, bw_lbl * 2 - 36)
            draw_centered_text(draw, ccx, ccy - ch // 2 + 71, lbl, lbl_font, WHITE)
            draw_centered_text(draw, ccx, ccy + 50, item["kanji"], fonts["jp_xl"], INK)
        if scene.get("center_badge"):
            cb = scene["center_badge"]
            cr = int(62 * pulse)
            draw.ellipse([W // 2 - cr, cy - cr, W // 2 + cr, cy + cr], fill=YELLOW, outline=INK, width=7)
            draw_centered_text(draw, W // 2, cy - 2, cb, fit_font(draw, cb, FONT_EN_BOLD, 74, 96), INK)
        # countdown bar + optional pulsing 3-2-1 badge
        if not scene.get("hide_countdown"):
            rem = max(0.0, 1.0 - t_local / max(scene_dur, 0.1))
            draw.rounded_rectangle([190, 1256, 890, 1284], radius=14, fill=(40, 52, 78))
            if rem > 0.02:
                bw = int(700 * rem)
                draw.rounded_rectangle([W // 2 - bw // 2, 1256, W // 2 + bw // 2, 1284], radius=14, fill=YELLOW)
            if scene.get("countdown_321"):
                step = max(1, min(3, int(math.ceil(rem * 3.0))))
                frac = (rem * 3.0) % 1.0
                cr = int(56 * (1.0 + 0.14 * max(0.0, frac - 0.5) * 2.0))
                draw.ellipse([W // 2 - cr, 1270 - cr, W // 2 + cr, 1270 + cr], fill=RED, outline=YELLOW, width=6)
                draw_centered_text(draw, W // 2, 1267, str(step), fonts["vi_lg"], WHITE, stroke=4, stroke_fill=INK)

    elif stype == "trio_hook":
        # GORGEOUS HERO HOOK: Glowing shared radical badge + 3 vibrant staggered Kanji cards!
        draw_centered_text(draw, W // 2, 265, scene["top_callout"], fonts["vi_lg"], YELLOW, stroke=8, stroke_fill=INK)
        draw_centered_mixed(draw, W // 2, 355, scene["sub_callout"], fonts["vi_md"], fonts["jp_sm"], WHITE, stroke=6, stroke_fill=INK)

        # Shared Radical Hero Emblem (寺 = TEMPLE)
        s_em = ease_out_back(t_local / 0.25)
        ew, eh = int(520 * min(1.05, s_em)), int(185 * min(1.05, s_em))
        draw_sleek_card(draw, [W // 2 - ew // 2, 525 - eh // 2, W // 2 + ew // 2, 525 + eh // 2], fill=RED, radius=34, border_col=YELLOW, border_w=6, shadow=14)
        draw_centered_mixed(draw, W // 2, 525, scene["shared_badge"], fonts["vi_lg"], fonts["jp_md"], WHITE)

        # 3 Vibrant Kanji Cards popping in sequentially!
        card_w, card_h = 296, 470
        xs = [205, 540, 875]
        cy = 940
        for idx, item in enumerate(scene["items"]):
            sp = ease_out_back(max(0.0, (t_local - 0.12 * (idx + 1)) / 0.30))
            if sp > 0.05:
                cw = int(card_w * min(1.05, sp))
                ch = int(card_h * min(1.05, sp))
                cx = xs[idx]
                ic = hex_to_rgb(item["color"])
                draw_sleek_card(draw, [cx - cw // 2, cy - ch // 2, cx + cw // 2, cy + ch // 2], fill=WHITE, radius=34, border_col=ic, border_w=6, shadow=14)
                # Colored top pill inside card
                draw_sleek_card(draw, [cx - cw // 2 + 18, cy - ch // 2 + 20, cx + cw // 2 - 18, cy - ch // 2 + 94], fill=ic, radius=20, shadow=0)
                draw_centered_text(draw, cx, cy - ch // 2 + 57, item["label"], fonts["vi_sm"], WHITE)
                # Giant crisp Kanji
                draw_centered_text(draw, cx, cy + 45, item["kanji"], fonts["jp_lg"], INK)
                # Reading at bottom
                draw_centered_text(draw, cx, cy + 175, item["reading"], fonts["vi_xs"], ic)

        # Bottom exciting teaser pill
        draw_sleek_card(draw, [140, 1245, 940, 1335], fill=YELLOW, radius=28, shadow=10)
        draw_centered_text(draw, W // 2, 1290, scene["teaser"], fonts["vi_sm"], INK)

    elif stype == "v4_story":
        # Clean Video-1 style Radical Breakdown Card + Cute Chibi Illustration on Rich Gradient!
        oy = scene.get("y_offset", 0)
        draw_sleek_card(draw, [70, 210 + oy, 1010, 296 + oy], fill=accent, radius=26, shadow=10)
        # Mixed EN/JP renderer: a kanji inside the callout must never fall back to the EN font (tofu).
        draw_centered_mixed(draw, W // 2, 257 + oy, scene["top_callout"], fonts["vi_md"], fonts["jp_sm"], WHITE if accent != YELLOW else INK)

        # Crisp White Breakdown Card
        draw_sleek_card(draw, [65, 330 + oy, 1015, 650 + oy], fill=WHITE, radius=38, border_col=accent, border_w=6, shadow=14)
        if scene.get("eq_full"):
            # Whole-word equation (出口 = 出 + 口) + meaning on a dark pill (white text passes 4.5:1)
            draw_centered_mixed(draw, W // 2, 440 + oy, scene["equation"], fonts["vi_xl"], fonts["jp_eq"], INK)
            if p_in2 > 0.15:
                mw = int(800 * min(1.04, p_in2))
                mbg = hex_to_rgb(scene.get("meaning_bg", "#0F172A"))
                draw_sleek_card(draw, [W // 2 - mw // 2, 548 + oy, W // 2 + mw // 2, 628 + oy], fill=mbg, radius=40, shadow=0)
                if p_in2 > 0.6:
                    draw_centered_mixed(draw, W // 2, 588 + oy, scene["meaning"], fonts["vi_lg"], fonts["jp_sm"], WHITE)
        else:
            draw_centered_text(draw, 225 if safe else 240, 490, scene["kanji"], fonts["jp_xl"], INK)
            draw_centered_text(draw, 395 if safe else 415, 490, "=", fonts["vi_xl"], accent)

        # Right side equation pill inside card (safe layout: parts >=140px, meaning 44px)
        base_w = 540 if safe else 475
        rw, rh = int(base_w * min(1.04, p_in2) * pulse), int(250 * min(1.04, p_in2) * pulse)
        rcx, rcy = (720, 490)
        if not scene.get("eq_full"):
            draw_sleek_card(draw, [rcx - rw // 2, rcy - rh // 2, rcx + rw // 2, rcy + rh // 2], fill=accent, radius=28, shadow=8)
        if scene.get("eq_full"):
            pass
        elif safe:
            draw_centered_mixed(draw, rcx, rcy - 30, scene["equation"], fonts["vi_xl"], fonts["jp_eq"], WHITE)
            draw_centered_mixed(draw, rcx, rcy + 84, scene["meaning"], fonts["vi_md"], fonts["jp_sm"], YELLOW if accent != YELLOW else INK)
        else:
            draw_centered_mixed(draw, rcx, rcy - 36, scene["equation"], fonts["vi_lg"], fonts["jp_md"], WHITE)
            draw_centered_mixed(draw, rcx, rcy + 68, scene["meaning"], fonts["vi_xs"], fonts["jp_xs"], YELLOW)

        # Chibi comic sticker or Crisp Vector Comic Illustration below!
        img_rel = scene.get("image")
        kb = 1.0 + 0.05 * ease_out_cubic(t_local / max(scene_dur, 0.1))
        punch = chunk_punch(sub_chunks, t_local) if scene.get("beat_punch") else 1.0
        art_y, art_s = (975, 500) if safe else (1015, 560)
        art_y += oy
        art_s = scene.get("art_size", art_s)
        if img_rel and img_rel in loaded_images:
            paste_chibi_card(canvas, loaded_images[img_rel], W // 2, art_y, size=art_s, scale=min(1.05, p_in) * kb * punch, accent_rgb=accent)
        elif scene.get("vector_art"):
            draw_vector_art_card(canvas, scene["vector_art"], W // 2, art_y, size=art_s, scale=min(1.04, p_in) * kb * punch, accent_rgb=accent, t_local=t_local)
        if scene.get("trick_label"):
            draw_sleek_card(draw, [W // 2 - 190, art_y + art_s // 2 - 24, W // 2 + 190, art_y + art_s // 2 + 30], fill=INK, radius=26, shadow=0)
            draw_centered_text(draw, W // 2, art_y + art_s // 2 + 3, scene["trick_label"], fonts["vi_sm"], WHITE)

    elif stype == "trio_recap":
        # Ultra-clean High-Save 3-in-1 Summary Card
        roy = scene.get("y_offset", 0)
        draw_centered_text(draw, W // 2, 255 + roy, scene["top_callout"], fonts["vi_lg"], YELLOW, stroke=8, stroke_fill=INK)
        y_cur = 340 + roy
        for idx, item in enumerate(scene["items"]):
            sp = ease_out_back(max(0.0, (t_local - idx * 0.16) / 0.28))
            if sp > 0.1:
                ic = hex_to_rgb(item["color"])
                x_off = int((1.0 - min(1.0, sp)) * 160) * (-1 if idx % 2 == 0 else 1)
                draw_sleek_card(draw, [65 + x_off, y_cur, 1015 + x_off, y_cur + 225], fill=WHITE, radius=32, border_col=ic, border_w=6, shadow=12)
                draw_sleek_card(draw, [95 + x_off, y_cur + 25, 290 + x_off, y_cur + 200], fill=ic, radius=24, shadow=0)
                draw_centered_text(draw, 192 + x_off, y_cur + 112, item["kanji"], fonts["jp_md"], WHITE)
                draw_mixed_left(draw, 330 + x_off, y_cur + 38, item["reading"], fonts["vi_md"], fonts["jp_sm"], INK)
                mcol = hex_to_rgb(item["meaning_color"]) if item.get("meaning_color") else ic
                draw.text((330 + x_off, y_cur + 118), item["meaning"], font=fonts["vi_md"] if item.get("meaning_color") else fonts["vi_sm"], fill=mcol)
            y_cur += 255

        # Crisp Yellow CTA pill (auto-fit width for comment-bait CTAs)
        btn_s = 1.0 + 0.03 * math.sin(t_local * 7.0)
        bw, bh = int(900 * btn_s), int(130 * btn_s)
        cta_y = min(1180 + roy, y_cur + 105)  # sits right under the cards (2-item recaps leave no gap)
        draw_sleek_card(draw, [W // 2 - bw // 2, cta_y - bh // 2, W // 2 + bw // 2, cta_y + bh // 2], fill=YELLOW, radius=32, shadow=12)
        cta_txt = scene["cta_main"]
        if any(is_jp_char(c) for c in cta_txt):
            # Auto-fit mixed EN + JP CTA inside yellow pill
            sz = 46
            while sz > 28:
                f_e = font_cached(FONT_EN_BOLD, sz)
                f_j = font_cached(FONT_JP_BOLD, sz)
                if measure_mixed(draw, cta_txt, f_e, f_j)[0] <= 840:
                    break
                sz -= 2
            draw_centered_mixed(draw, W // 2, cta_y, cta_txt, font_cached(FONT_EN_BOLD, sz), font_cached(FONT_JP_BOLD, sz), INK)
        else:
            cta_font = fit_font(draw, cta_txt, FONT_EN_BOLD, 48, 840)
            draw_centered_text(draw, W // 2, cta_y, cta_txt, cta_font, INK)

        # Optional Bonus Flash in final 1.6s to trigger subconscious Rewatch (>100% Watch Time!)
        bonus_flash = scene.get("bonus_flash")
        b_start = scene_dur * scene["bonus_at_frac"] if scene.get("bonus_at_frac") else max(0.8, scene_dur - 1.65)
        if bonus_flash and t_local >= b_start:
            bp = ease_out_back((t_local - b_start) / 0.25)
            by = cta_y + 128 + int(20 * (1.0 - bp))
            draw_sleek_card(draw, [W // 2 - 410, by - 46, W // 2 + 410, by + 46], fill=(30, 41, 68), radius=24, border_col=TEAL, border_w=4, shadow=8)
            draw_centered_mixed(draw, W // 2, by, bonus_flash, fonts["vi_md"], fonts["jp_sm"], WHITE)

    render_stickers(canvas, scene, t_local, loaded_images)
    draw_hormozi_subs(draw, sub_chunks, t_local, fonts["sub"], cy=scene.get("sub_y", meta.get("sub_y", 1520)))

    if scene.get("flash") and t_local < 0.18:
        a = scene.get("flash_alpha", 0.75) * (1.0 - t_local / 0.18)
        canvas = Image.blend(canvas, Image.new("RGB", (W, H), hex_to_rgb(scene["flash"])), a)

    sh_dur = 6 / FPS
    if scene.get("shake") and t_local < sh_dur:
        decay = 1.0 - (t_local / sh_dur)
        amp = scene.get("shake_px", 18)
        dx = int(math.sin(t_local * 90.0) * amp * decay)
        dy = int(math.cos(t_local * 75.0) * amp * 0.75 * decay)
        zoomed = canvas.resize((W + 40, H + 40), Image.Resampling.BILINEAR)
        canvas = zoomed.crop((20 - dx, 20 - dy, 20 - dx + W, 20 - dy + H))

    return canvas


def build_v4_video(script_path: str):
    base_dir = Path(script_path).resolve().parent.parent
    with open(script_path, "r", encoding="utf-8") as f:
        meta = json.load(f)

    sfx_dir = base_dir / "assets" / "sfx"
    ensure_all_sfx(str(sfx_dir))

    out_path = base_dir / meta["output"]
    out_path.parent.mkdir(parents=True, exist_ok=True)

    fonts = {
        "jp_xl": load_font(FONT_JP_BOLD, 230),
        "jp_lg": load_font(FONT_JP_BOLD, 155),
        "jp_md": load_font(FONT_JP_BOLD, 88),
        "jp_sm": load_font(FONT_JP_BOLD, 44),
        "jp_xs": load_font(FONT_JP_BOLD, 30),
        "vi_xl": load_font(FONT_EN_BOLD, 92),
        "vi_lg": load_font(FONT_EN_BOLD, 58),
        "vi_md": load_font(FONT_EN_BOLD, 44),
        "vi_sm": load_font(FONT_EN_BOLD, 34),
        "vi_xs": load_font(FONT_EN_BOLD, 28),
        "sub": load_font(FONT_EN_BOLD, meta.get("sub_size", 58)),
        "jp_eq": load_font(FONT_JP_BOLD, 140),
        "jp_sign": load_font(FONT_JP_BOLD, 220),
    }

    loaded_images = {}
    for sc in meta["scenes"]:
        for img_rel, mode in [(sc.get("image"), "RGB"), (sc.get("bg_image"), "RGB")] + [(st["img"], "RGBA") for st in sc.get("stickers", [])]:
            if img_rel and img_rel not in loaded_images:
                p = base_dir / img_rel
                if not p.exists():
                    raise FileNotFoundError(f"Missing asset: {p}")
                loaded_images[img_rel] = Image.open(p).convert(mode)

    grad_cache = {}
    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)
        scene_infos = []
        t_cursor = 0.0

        print("1/3 Synthesizing crisp voiceover (measuring exact speech duration first)...")
        for idx, sc in enumerate(meta["scenes"]):
            mp3 = str(tmpdir / f"s_{idx}.mp3")
            words, raw_dur = asyncio.run(
                synthesize_scene_audio(
                    sc["voice_text"],
                    voice=meta.get("voice", "en-US-AndrewMultilingualNeural"),
                    rate=sc.get("voice_rate", meta.get("voice_rate", "+16%")),
                    out_mp3=mp3,
                    say_map=meta.get("say"),
                )
            )
            # Last scene gets +0.55s breathing tail so speech is NEVER cut off!
            pad = 0.55 if idx == len(meta["scenes"]) - 1 else 0.10
            dur = raw_dur + pad
            scene_infos.append({"scene": sc, "audio_path": mp3, "start": t_cursor, "dur": dur, "raw_dur": raw_dur,
                                "words": words, "chunks": build_chunks(words, 3)})
            t_cursor += dur

        total_dur = t_cursor
        # Camera groups: scenes sharing cam.group keep one continuous camera clock (push-in across hook + countdown)
        grp_start = {}
        for info in scene_infos:
            g = info["scene"].get("cam", {}).get("group")
            if g and g not in grp_start:
                grp_start[g] = info["start"]
            info["cam_off"] = (info["start"] - grp_start[g]) if g else 0.0
        speech_end = scene_infos[-1]["start"] + scene_infos[-1]["raw_dur"]
        print(f"Speech ends at {speech_end:.2f}s -> Total V4 video duration: {total_dur:.2f}s")

        print("2/3 Mixing voice, SFX, and upbeat BGM...")
        mixed_audio = str(tmpdir / "mixed.m4a")
        ffmpeg_inputs = ["-stream_loop", "-1", "-i", str(sfx_dir / "bgm.wav")]
        bgm_drops = []
        for info in scene_infos:
            if info["scene"].get("bgm_drop"):
                ds = max(0.0, info["start"] - 0.12)
                de = info["start"] + 0.15
                bgm_drops.append(f"volume=enable='between(t,{ds:.3f},{de:.3f})':volume=0")
        bgm_chain = f"[0:a]atrim=0:{total_dur:.3f},volume={meta.get('bgm_volume', 0.14)}"
        if bgm_drops:
            bgm_chain += "," + ",".join(bgm_drops)
        filter_parts = [f"{bgm_chain}[bgm]"]
        mix_labels = ["[bgm]"]
        inp_idx = 1

        for info in scene_infos:
            delay_ms = int(info["start"] * 1000)
            ffmpeg_inputs += ["-i", info["audio_path"]]
            filter_parts.append(f"[{inp_idx}:a]adelay={delay_ms}|{delay_ms},volume=1.25[v{inp_idx}]")
            mix_labels.append(f"[v{inp_idx}]")
            inp_idx += 1

            sfx = info["scene"].get("sfx")
            if sfx and (sfx_dir / f"{sfx}.wav").exists():
                ffmpeg_inputs += ["-i", str(sfx_dir / f"{sfx}.wav")]
                filter_parts.append(f"[{inp_idx}:a]adelay={delay_ms}|{delay_ms},volume={info['scene'].get('sfx_volume', 0.45)}[s{inp_idx}]")
                mix_labels.append(f"[s{inp_idx}]")
                inp_idx += 1

            # One SFX on every spoken word of the scene (e.g. clock ticks on "Three! Two! One!")
            wsfx = info["scene"].get("word_sfx")
            if wsfx and (sfx_dir / f"{wsfx}.wav").exists():
                for w in info["words"]:
                    wd = int((info["start"] + w["start"]) * 1000)
                    ffmpeg_inputs += ["-i", str(sfx_dir / f"{wsfx}.wav")]
                    filter_parts.append(f"[{inp_idx}:a]adelay={wd}|{wd},volume=0.5[w{inp_idx}]")
                    mix_labels.append(f"[w{inp_idx}]")
                    inp_idx += 1

        master = "loudnorm=I=-14:TP=-1.5:LRA=9,aresample=48000" if meta.get("loudnorm") else "alimiter=limit=0.95"
        filter_parts.append(f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=0:normalize=0,{master}[aout]")
        subprocess.run(
            ["ffmpeg", "-y", *ffmpeg_inputs, "-filter_complex", ";".join(filter_parts), "-map", "[aout]", "-c:a", "aac", "-b:a", "192k", "-t", f"{total_dur:.3f}", mixed_audio],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

        # NVIDIA GPU (nvidia-smi on PATH) -> h264_nvenc; otherwise (e.g. AMD Radeon) -> CPU libx264.
        if shutil.which("nvidia-smi"):
            video_codec = ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "19"]
        else:
            video_codec = ["-c:v", "libx264", "-preset", "fast", "-crf", "20"]
        print(f"3/3 Rendering V4 Full-Bleed Gradient + Comic Cards ({video_codec[1]})...")
        total_frames = int(math.ceil(total_dur * FPS))
        cmd = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "rawvideo", "-vcodec", "rawvideo", "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS), "-i", "-",
            "-i", mixed_audio,
            *video_codec, "-pix_fmt", "yuv420p",
            "-c:a", "copy", "-t", f"{total_dur:.3f}", "-movflags", "+faststart",
            str(out_path),
        ]
        # stderr goes to a file, not a PIPE: on Windows the pipe buffer is tiny (~4KB), so a chatty
        # FFmpeg blocks writing its log while we block writing frames -> deadlock.
        ffmpeg_log_path = tmpdir / "ffmpeg_render.log"
        ffmpeg_log = open(ffmpeg_log_path, "wb")
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=ffmpeg_log)
        try:
            for f_idx in range(total_frames):
                t_global = f_idx / FPS
                cur = scene_infos[-1]
                for info in scene_infos:
                    if info["start"] <= t_global < info["start"] + info["dur"]:
                        cur = info
                        break
                t_local = max(0.0, t_global - cur["start"])
                chunks = cur["chunks"]
                cam_t = cur["cam_off"] + t_local
                # Seamless loop: after the last word, cut back to the hook frame so the replay feels continuous
                if meta.get("loop_tail") and t_global >= speech_end + 0.15:
                    cur = scene_infos[0]
                    t_local = meta.get("loop_tail_t", 1.6)
                    chunks = []
                    cam_t = t_local
                frame = render_v4_frame(
                    scene=cur["scene"],
                    t_local=t_local,
                    scene_dur=cur["dur"],
                    t_global=t_global,
                    total_dur=total_dur,
                    meta=meta,
                    loaded_images=loaded_images,
                    grad_cache=grad_cache,
                    fonts=fonts,
                    sub_chunks=chunks,
                    cam_t=cam_t,
                )
                proc.stdin.write(frame.tobytes())
        finally:
            if proc.stdin:
                proc.stdin.close()
            ret = proc.wait()
            ffmpeg_log.close()
            err = ffmpeg_log_path.read_text(encoding="utf-8", errors="ignore")
            if ret != 0:
                raise RuntimeError(f"FFmpeg failed ({ret}):\n{err}")

    # Mandatory Automated QA Check: verify final MP4 >= speech_end + 0.35s!
    final_dur = get_dur(str(out_path))
    if final_dur < speech_end + 0.35:
        raise RuntimeError(f"QA FAILED: Video ({final_dur:.2f}s) cut off speech ({speech_end:.2f}s)!")
    print(f"QA PASSED! SpeechEnd={speech_end:.2f}s | FinalVideo={final_dur:.2f}s (+{final_dur - speech_end:.2f}s clean tail)")
    print(f"DONE V4! Saved to: {out_path}")
    if meta.get("cover"):
        cover_png = out_path.with_name(out_path.stem + "_cover.png")
        if meta["cover"] == "frame0":
            # Cover = the exact hook frame (no captions) so grid, first frame and loop seam all match
            render_v4_frame(scene_infos[0]["scene"], 0.0, scene_infos[0]["dur"], 0.0, total_dur, meta,
                            loaded_images, grad_cache, fonts, []).save(str(cover_png))
        else:
            render_cover(meta, str(cover_png))
        print(f"Cover saved to: {cover_png}")


if __name__ == "__main__":
    build_v4_video(sys.argv[1])
