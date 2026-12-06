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

FONT_JP_BOLD = r"C:\Windows\Fonts\YuGothB.ttc"
FONT_EN_BOLD = r"C:\Windows\Fonts\segoeuib.ttf"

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


def draw_hormozi_subs(draw, chunks, t_local, font_sub):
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

    cy = 1520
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


async def synthesize_scene_audio(text: str, voice: str, rate: str, out_mp3: str):
    last_err = None
    for attempt in range(4):
        try:
            comm = edge_tts.Communicate(text, voice=voice, rate=rate)
            await comm.save(out_mp3)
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
    chunks = []
    for i in range(0, len(words), max_words):
        grp = words[i : i + max_words]
        chunks.append({"words": grp, "start": grp[0]["start"], "end": grp[-1]["end"] + 0.12})
    return chunks


def render_v4_frame(scene, t_local, scene_dur, t_global, total_dur, meta, loaded_images, grad_cache, fonts, sub_chunks):
    bg_top = hex_to_rgb(scene.get("bg_top", "#11182C"))
    bg_bot = hex_to_rgb(scene.get("bg_bot", "#1D3557"))
    gkey = (bg_top, bg_bot)
    if gkey not in grad_cache:
        grad_cache[gkey] = make_rich_gradient(bg_top, bg_bot)

    canvas = grad_cache[gkey].copy()
    draw = ImageDraw.Draw(canvas)
    accent = hex_to_rgb(scene.get("accent", "#FFD610"))
    draw_ambient_motion(draw, t_global, accent)

    stype = scene["type"]
    # Clean floating top header (NO edge bar, NO white border!). Hidden on the hook: max 2 text blocks there.
    if stype != "duel_hook":
        draw_centered_text(draw, W // 2, 118, f"{meta['series_tag']}  •  JLPT {meta['level']}", fonts["vi_sm"], WHITE, stroke=5, stroke_fill=INK)
    # Sleek glowing progress bar inside safe zone
    prog = min(1.0, max(0.0, t_global / max(total_dur, 0.1)))
    draw.rounded_rectangle([120, 158, 960, 170], radius=6, fill=(40, 52, 78))
    if prog > 0.02:
        draw.rounded_rectangle([120, 158, 120 + int(840 * prog), 170], radius=6, fill=YELLOW)

    p_in = ease_out_back(t_local / 0.28)
    p_in2 = ease_out_back(max(0.0, (t_local - 0.15) / 0.28))
    pulse = 1.0 + 0.025 * math.sin(t_local * 6.0)

    if stype == "duel_hook":
        # RETENTION HOOK (Day 6+ / Upgraded Day 8+):
        # Both kanji visible from FRAME 0 + optional real-world context pill + pulsing 3-2-1 countdown.
        ctx_pill = scene.get("context_pill")
        if ctx_pill:
            pill_f = fit_font(draw, ctx_pill, FONT_EN_BOLD, 42, 680)
            draw_sleek_card(draw, [W // 2 - 320, 195, W // 2 + 320, 272], fill=RED, radius=36, border_col=YELLOW, border_w=4, shadow=8)
            draw_centered_text(draw, W // 2, 233, ctx_pill, pill_f, WHITE)
            q_y = 355
        else:
            q_y = 330
        q_font = fit_font(draw, scene["question"], FONT_EN_BOLD, 96, 980, stroke=10)
        draw_centered_text(draw, W // 2, q_y, scene["question"], q_font, YELLOW, stroke=10, stroke_fill=INK)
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
            draw_sleek_card(draw, [ccx - 70, ccy - ch // 2 + 26, ccx + 70, ccy - ch // 2 + 116], fill=ic, radius=24, shadow=0)
            draw_centered_text(draw, ccx, ccy - ch // 2 + 71, "?", fonts["vi_lg"], WHITE)
            draw_centered_text(draw, ccx, ccy + 50, item["kanji"], fonts["jp_xl"], INK)
        # countdown bar + optional pulsing 3-2-1 badge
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
        draw_sleek_card(draw, [70, 210, 1010, 296], fill=accent, radius=26, shadow=10)
        draw_centered_text(draw, W // 2, 253, scene["top_callout"], fonts["vi_md"], WHITE if accent != YELLOW else INK)

        # Crisp White Breakdown Card
        draw_sleek_card(draw, [65, 330, 1015, 650], fill=WHITE, radius=38, border_col=accent, border_w=6, shadow=14)
        draw_centered_text(draw, 240, 490, scene["kanji"], fonts["jp_xl"], INK)
        draw_centered_text(draw, 415, 490, "=", fonts["vi_xl"], accent)

        # Right side equation pill inside card
        rw, rh = int(475 * min(1.04, p_in2) * pulse), int(235 * min(1.04, p_in2) * pulse)
        rcx, rcy = 720, 490
        draw_sleek_card(draw, [rcx - rw // 2, rcy - rh // 2, rcx + rw // 2, rcy + rh // 2], fill=accent, radius=28, shadow=8)
        draw_centered_mixed(draw, rcx, rcy - 36, scene["equation"], fonts["vi_lg"], fonts["jp_md"], WHITE)
        draw_centered_mixed(draw, rcx, rcy + 68, scene["meaning"], fonts["vi_xs"], fonts["jp_xs"], YELLOW)

        # Chibi comic sticker or Crisp Vector Comic Illustration below!
        img_rel = scene.get("image")
        kb = 1.0 + 0.05 * ease_out_cubic(t_local / max(scene_dur, 0.1))
        punch = chunk_punch(sub_chunks, t_local) if scene.get("beat_punch") else 1.0
        if img_rel and img_rel in loaded_images:
            paste_chibi_card(canvas, loaded_images[img_rel], W // 2, 1015, size=560, scale=min(1.05, p_in) * kb * punch, accent_rgb=accent)
        elif scene.get("vector_art"):
            draw_vector_art_card(canvas, scene["vector_art"], W // 2, 1015, size=560, scale=min(1.04, p_in) * kb * punch, accent_rgb=accent, t_local=t_local)

    elif stype == "trio_recap":
        # Ultra-clean High-Save 3-in-1 Summary Card
        draw_centered_text(draw, W // 2, 255, scene["top_callout"], fonts["vi_lg"], YELLOW, stroke=8, stroke_fill=INK)
        y_cur = 340
        for idx, item in enumerate(scene["items"]):
            sp = ease_out_back(max(0.0, (t_local - idx * 0.16) / 0.28))
            if sp > 0.1:
                ic = hex_to_rgb(item["color"])
                x_off = int((1.0 - min(1.0, sp)) * 160) * (-1 if idx % 2 == 0 else 1)
                draw_sleek_card(draw, [65 + x_off, y_cur, 1015 + x_off, y_cur + 225], fill=WHITE, radius=32, border_col=ic, border_w=6, shadow=12)
                draw_sleek_card(draw, [95 + x_off, y_cur + 25, 290 + x_off, y_cur + 200], fill=ic, radius=24, shadow=0)
                draw_centered_text(draw, 192 + x_off, y_cur + 112, item["kanji"], fonts["jp_md"], WHITE)
                draw_mixed_left(draw, 330 + x_off, y_cur + 38, item["reading"], fonts["vi_md"], fonts["jp_sm"], INK)
                draw.text((330 + x_off, y_cur + 118), item["meaning"], font=fonts["vi_sm"], fill=ic)
            y_cur += 255

        # Crisp Yellow CTA pill (auto-fit width for comment-bait CTAs)
        btn_s = 1.0 + 0.03 * math.sin(t_local * 7.0)
        bw, bh = int(900 * btn_s), int(130 * btn_s)
        cta_y = min(1180, y_cur + 105)  # sits right under the cards (2-item recaps leave no gap)
        draw_sleek_card(draw, [W // 2 - bw // 2, cta_y - bh // 2, W // 2 + bw // 2, cta_y + bh // 2], fill=YELLOW, radius=32, shadow=12)
        cta_font = fit_font(draw, scene["cta_main"], FONT_EN_BOLD, 48, 840)
        draw_centered_text(draw, W // 2, cta_y, scene["cta_main"], cta_font, INK)

        # Optional Bonus Flash in final 1.6s to trigger subconscious Rewatch (>100% Watch Time!)
        bonus_flash = scene.get("bonus_flash")
        if bonus_flash and t_local >= max(0.8, scene_dur - 1.65):
            bp = ease_out_back((t_local - max(0.8, scene_dur - 1.65)) / 0.25)
            by = cta_y + 128 + int(20 * (1.0 - bp))
            draw_sleek_card(draw, [W // 2 - 410, by - 46, W // 2 + 410, by + 46], fill=(30, 41, 68), radius=24, border_col=TEAL, border_w=4, shadow=8)
            draw_centered_mixed(draw, W // 2, by, bonus_flash, fonts["vi_sm"], fonts["jp_sm"], WHITE)

    draw_hormozi_subs(draw, sub_chunks, t_local, fonts["sub"])

    if scene.get("shake") and t_local < 0.28:
        decay = 1.0 - (t_local / 0.28)
        dx = int(math.sin(t_local * 90.0) * 16 * decay)
        dy = int(math.cos(t_local * 75.0) * 12 * decay)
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
        "sub": load_font(FONT_EN_BOLD, 58),
    }

    loaded_images = {}
    for sc in meta["scenes"]:
        img_rel = sc.get("image")
        if img_rel:
            p = base_dir / img_rel
            if p.exists():
                loaded_images[img_rel] = Image.open(p).convert("RGB")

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
                    rate=meta.get("voice_rate", "+16%"),
                    out_mp3=mp3,
                )
            )
            # Last scene gets +0.55s breathing tail so speech is NEVER cut off!
            pad = 0.55 if idx == len(meta["scenes"]) - 1 else 0.10
            dur = raw_dur + pad
            scene_infos.append({"scene": sc, "audio_path": mp3, "start": t_cursor, "dur": dur, "raw_dur": raw_dur, "chunks": build_chunks(words, 3)})
            t_cursor += dur

        total_dur = t_cursor
        speech_end = scene_infos[-1]["start"] + scene_infos[-1]["raw_dur"]
        print(f"Speech ends at {speech_end:.2f}s -> Total V4 video duration: {total_dur:.2f}s")

        print("2/3 Mixing voice, SFX, and upbeat BGM...")
        mixed_audio = str(tmpdir / "mixed.m4a")
        ffmpeg_inputs = ["-stream_loop", "-1", "-i", str(sfx_dir / "bgm.wav")]
        filter_parts = [f"[0:a]atrim=0:{total_dur:.3f},volume=0.14[bgm]"]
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
                filter_parts.append(f"[{inp_idx}:a]adelay={delay_ms}|{delay_ms},volume=0.45[s{inp_idx}]")
                mix_labels.append(f"[s{inp_idx}]")
                inp_idx += 1

        filter_parts.append(f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=0:normalize=0,alimiter=limit=0.95[aout]")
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
                    sub_chunks=cur["chunks"],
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


if __name__ == "__main__":
    build_v4_video(sys.argv[1])
