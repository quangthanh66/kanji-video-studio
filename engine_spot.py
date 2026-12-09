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
INK = (12, 16, 28)
YELLOW = (255, 214, 16)
RED = (234, 56, 76)
TEAL = (24, 178, 158)
GREEN = (34, 197, 94)
SLATE = (30, 41, 68)
MUTED = (148, 163, 184)

_FONT_CACHE = {}


def font_cached(path: str, size: int):
    key = (path, int(size))
    f = _FONT_CACHE.get(key)
    if f is None:
        try:
            f = ImageFont.truetype(path, int(size))
        except Exception:
            f = ImageFont.load_default()
        _FONT_CACHE[key] = f
    return f


def hex_to_rgb(h: str):
    h = h.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))


def ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def ease_out_back(t: float) -> float:
    t = max(0.0, min(1.0, t))
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * ((t - 1.0) ** 3) + c1 * ((t - 1.0) ** 2)


def ease_in_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def is_jp_char(ch: str) -> bool:
    code = ord(ch)
    return 0x3040 <= code <= 0x30FF or 0x4E00 <= code <= 0x9FFF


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


def draw_centered_text(draw, cx, cy, text, font, fill, stroke=0, stroke_fill=INK):
    bb = draw.textbbox((0, 0), text, font=font, stroke_width=stroke)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    draw.text((cx - tw // 2 - bb[0], cy - th // 2 - bb[1]), text, font=font, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)


def fit_font(draw, text, path, max_size, max_w, stroke=0, min_size=28):
    sz = max_size
    while sz > min_size:
        f = font_cached(path, sz)
        bb = draw.textbbox((0, 0), text, font=f, stroke_width=stroke)
        if (bb[2] - bb[0]) <= max_w:
            return f
        sz -= 2
    return font_cached(path, min_size)


def make_gradient(top_rgb, bot_rgb) -> Image.Image:
    t = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    arr = np.zeros((H, W, 3), dtype=np.uint8)
    for c in range(3):
        arr[:, :, c] = np.clip(top_rgb[c] * (1.0 - t) + bot_rgb[c] * t, 0, 255).astype(np.uint8)
    return Image.fromarray(arr, mode="RGB")


def draw_card(draw, xy, fill=WHITE, radius=28, border_col=None, border_w=0, shadow=10):
    x0, y0, x1, y1 = [int(v) for v in xy]
    if shadow > 0:
        draw.rounded_rectangle([x0 + 6, y0 + shadow, x1 + 6, y1 + shadow], radius=radius, fill=(5, 8, 18))
    draw.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=fill, outline=border_col if border_w else None, width=border_w)


def paste_sticker(canvas, im, cx, base_y, h, dx=0, dy=0, rot=0.0):
    if im is None:
        return
    w = max(1, int(im.width * (h / im.height)))
    s = im.resize((w, int(h)), Image.Resampling.LANCZOS)
    if abs(rot) > 0.3:
        s = s.rotate(rot, resample=Image.Resampling.BICUBIC, expand=True)
    canvas.paste(s, (int(cx - s.width / 2 + dx), int(base_y - s.height + dy)), s)


def draw_confetti(draw, t, origin, seed=12, n=70):
    if t <= 0 or t > 1.6:
        return
    rng = np.random.default_rng(seed)
    cols = [YELLOW, RED, TEAL, GREEN, (96, 165, 250), WHITE]
    ox, oy = origin
    for i in range(n):
        ang = rng.uniform(-math.pi, 0) + rng.uniform(-0.4, 0.4)
        spd = rng.uniform(380, 1150)
        vx, vy = math.cos(ang) * spd, math.sin(ang) * spd
        px = ox + vx * t
        py = oy + vy * t + 0.5 * 1900 * (t ** 2)
        if 0 <= px <= W and 0 <= py <= H:
            sz = int(rng.uniform(10, 22))
            draw.rounded_rectangle([px - sz // 2, py - sz // 2, px + sz // 2, py + sz // 2], radius=3, fill=cols[i % len(cols)])


def get_dur(path: str) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", path],
        text=True,
    ).strip()
    return float(out)


async def synth_voice(text: str, voice: str, rate: str, out_mp3: str, say_map=None):
    spoken = text
    if say_map:
        for k, v in say_map.items():
            spoken = spoken.replace(k, v)
    comm = edge_tts.Communicate(spoken, voice=voice, rate=rate)
    await comm.save(out_mp3)
    return get_dur(out_mp3)


def render_grid_canvas(cfg, t_global, hunt_dur, reveal_dur, base_bg, stickers):
    """Renders Phase 1 (Hunt) and Phase 2 (Zoom Reveal) on a 1080x1920 frame."""
    cols = cfg.get("cols", 5)
    rows = cfg.get("rows", 7)
    odd_col = cfg["odd_col"]  # 0-indexed
    odd_row = cfg["odd_row"]  # 0-indexed
    common_k = cfg["common_kanji"]
    odd_k = cfg["odd_kanji"]
    col_labels = [chr(ord("A") + c) for c in range(cols)]
    coord_str = f"{col_labels[odd_col]}{odd_row + 1}"

    canvas = base_bg.copy()
    draw = ImageDraw.Draw(canvas)

    in_reveal = t_global >= hunt_dur
    t_rev = max(0.0, t_global - hunt_dur)

    # Board geometry (centered cleanly inside 9:16 safe zone)
    board_x0, board_y0 = 108, 475
    board_w, board_h = 890, 1045
    cell_w = board_w / cols
    cell_h = board_h / rows

    # Subtle ambient moving glow circles
    for i in range(6):
        gx = int((W * (0.15 + 0.16 * i) + math.sin(t_global * 0.8 + i) * 60) % W)
        gy = int((H * (0.12 + 0.15 * i) + math.cos(t_global * 0.6 + i * 1.4) * 50) % H)
        draw.ellipse([gx - 12, gy - 12, gx + 12, gy + 12], fill=(45, 62, 102))

    # Top pill + headline
    pill_txt = cfg.get("top_pill", "90% FAIL IN 4 SECONDS")
    pill_f = fit_font(draw, pill_txt, FONT_EN_BOLD, 38, 660)
    draw_card(draw, [W // 2 - 350, 162, W // 2 + 350, 232], fill=RED, radius=34, border_col=YELLOW, border_w=4, shadow=8)
    draw_centered_text(draw, W // 2, 197, pill_txt, pill_f, WHITE)

    headline = cfg.get("headline", "FIND THE ODD KANJI!")
    if in_reveal:
        headline = f"IT WAS AT {coord_str}!"
    hf = fit_font(draw, headline, FONT_EN_BOLD, 82, 960, stroke=8)
    draw_centered_text(draw, W // 2, 296, headline, hf, YELLOW if not in_reveal else GREEN, stroke=8, stroke_fill=INK)

    # Sub-hint bar (e.g. "34 BIG (大) • 1 ODD KANJI")
    sub_hint = cfg.get("sub_hint", "")
    if sub_hint and not in_reveal:
        draw_centered_mixed(draw, W // 2, 368, sub_hint, font_cached(FONT_EN_BOLD, 34), font_cached(FONT_JP_BOLD, 34), (203, 213, 225))

    # Board outer frame
    draw_card(draw, [board_x0 - 20, board_y0 - 20, board_x0 + board_w + 20, board_y0 + board_h + 20],
              fill=(15, 23, 42), radius=34, border_col=(51, 65, 85), border_w=4, shadow=14)

    # Column labels A-E & Row labels 1-7
    f_lbl = font_cached(FONT_EN_BOLD, 34)
    for c in range(cols):
        lx = int(board_x0 + (c + 0.5) * cell_w)
        col_c = GREEN if (in_reveal and c == odd_col) else MUTED
        draw_centered_text(draw, lx, board_y0 - 44, col_labels[c], f_lbl, col_c)
    for r in range(rows):
        ly = int(board_y0 + (r + 0.5) * cell_h)
        row_c = GREEN if (in_reveal and r == odd_row) else MUTED
        draw_centered_text(draw, board_x0 - 44, ly, str(r + 1), f_lbl, row_c)

    # Draw 5x7 Kanji tiles
    f_kanji = font_cached(FONT_JP_BOLD, int(min(cell_w, cell_h) * 0.64))
    odd_cx, odd_cy = 0, 0
    for r in range(rows):
        for c in range(cols):
            is_odd = (r == odd_row and c == odd_col)
            tx0 = int(board_x0 + c * cell_w + 8)
            ty0 = int(board_y0 + r * cell_h + 8)
            tx1 = int(board_x0 + (c + 1) * cell_w - 8)
            ty1 = int(board_y0 + (r + 1) * cell_h - 8)
            cx, cy = (tx0 + tx1) // 2, (ty0 + ty1) // 2
            if is_odd:
                odd_cx, odd_cy = cx, cy

            # Subtle diagonal shimmer during hunt so frame is visibly alive
            wave = math.sin(t_global * 4.5 - (c + r) * 0.55)
            if not in_reveal:
                bg_c = (32, 44, 72) if wave < 0.65 else (40, 56, 90)
                bd_c = (60, 78, 118)
                fg_c = WHITE
                bw = 3
            else:
                if is_odd:
                    pulse = 1.0 + 0.08 * math.sin(t_rev * 16.0)
                    pad = int(6 * pulse)
                    tx0, ty0, tx1, ty1 = tx0 - pad, ty0 - pad, tx1 + pad, ty1 + pad
                    bg_c = (20, 83, 45)
                    bd_c = YELLOW
                    fg_c = YELLOW
                    bw = 8
                else:
                    bg_c = (18, 25, 42)
                    bd_c = (30, 40, 62)
                    fg_c = (72, 85, 110)
                    bw = 2

            draw.rounded_rectangle([tx0, ty0, tx1, ty1], radius=18, fill=bg_c, outline=bd_c, width=bw)
            draw_centered_text(draw, cx, cy - 2, odd_k if is_odd else common_k, f_kanji, fg_c)

    # Bottom HUD during Hunt: countdown bar + big timer + Kracky shivering
    if not in_reveal:
        rem = max(0.0, 1.0 - t_global / hunt_dur)
        secs_left = max(1, int(math.ceil(hunt_dur - t_global)))
        bar_x0, bar_y0, bar_x1, bar_y1 = 270, 1615, 960, 1665
        draw.rounded_rectangle([bar_x0, bar_y0, bar_x1, bar_y1], radius=25, fill=(24, 34, 58), outline=(71, 85, 105), width=3)
        fill_w = int((bar_x1 - bar_x0 - 8) * rem)
        bar_col = GREEN if rem > 0.5 else (YELLOW if rem > 0.25 else RED)
        if fill_w > 10:
            draw.rounded_rectangle([bar_x0 + 4, bar_y0 + 4, bar_x0 + 4 + fill_w, bar_y1 - 4], radius=21, fill=bar_col)
        # Timer badge
        urg = 1.0 + (0.12 * abs(math.sin(t_global * 14.0)) if rem < 0.35 else 0.0)
        f_tm = font_cached(FONT_EN_BOLD, int(74 * urg))
        draw_centered_text(draw, 615, 1735, f"{max(0.0, hunt_dur - t_global):.1f}s", f_tm, bar_col, stroke=6, stroke_fill=INK)
        # Kracky shivering bottom-left
        shx = math.sin(t_global * 40.0) * (6 if rem > 0.35 else 11)
        paste_sticker(canvas, stickers.get("shock"), 155, 1815, 255, dx=shx)
    else:
        # Smooth camera zoom toward the odd tile during reveal!
        z_prog = ease_in_out(min(1.0, t_rev / 0.55))
        zoom = 1.0 + 0.52 * z_prog
        # Compute crop centered smoothly between canvas center and odd tile
        focus_x = W / 2 * (1.0 - z_prog) + odd_cx * z_prog
        focus_y = H / 2 * (1.0 - z_prog) + odd_cy * z_prog
        cw, ch = W / zoom, H / zoom
        x0 = max(0.0, min(W - cw, focus_x - cw / 2))
        y0 = max(0.0, min(H - ch, focus_y - ch / 2))
        canvas = canvas.crop((int(x0), int(y0), int(x0 + cw), int(y0 + ch))).resize((W, H), Image.Resampling.BILINEAR)
        draw = ImageDraw.Draw(canvas)
        # Confetti + floating "FOUND IT! D5" pill on top of zoomed view
        draw_confetti(draw, t_rev, (W // 2, H // 2 - 80), seed=cfg.get("day", 12))
        sp = ease_out_back(min(1.0, t_rev / 0.30))
        pw = int(560 * sp)
        if pw > 80:
            draw_card(draw, [W // 2 - pw // 2, 1480, W // 2 + pw // 2, 1605], fill=GREEN, radius=34, border_col=WHITE, border_w=6, shadow=14)
            draw_centered_text(draw, W // 2, 1542, f"SPOT: {coord_str}!", font_cached(FONT_EN_BOLD, 66), WHITE, stroke=4, stroke_fill=INK)
        paste_sticker(canvas, stickers.get("cheer"), 165, 1840, 260, dy=-abs(math.sin(t_rev * 9.0)) * 32)
        # Brief white flash at reveal start
        if t_rev < 0.16:
            a = 0.55 * (1.0 - t_rev / 0.16)
            canvas = Image.blend(canvas, Image.new("RGB", (W, H), WHITE), a)

    return canvas


def render_explain_canvas(cfg, t_exp, exp_dur, base_bg, stickers):
    """Renders Phase 3 & 4: Instant 1-Dot Visual Breakdown + Ego Comment CTA."""
    canvas = base_bg.copy()
    draw = ImageDraw.Draw(canvas)
    col_labels = [chr(ord("A") + c) for c in range(cfg.get("cols", 5))]
    coord_str = f"{col_labels[cfg['odd_col']]}{cfg['odd_row'] + 1}"

    # Top series header
    draw_centered_text(draw, W // 2, 125, f"{cfg['series_tag']}  •  JLPT {cfg['level']}", font_cached(FONT_EN_BOLD, 34), MUTED)

    # Top punchline headline
    p1 = ease_out_back(min(1.0, t_exp / 0.28))
    h_txt = cfg["explain_title"]
    draw_centered_text(draw, W // 2, 265, h_txt, fit_font(draw, h_txt, FONT_EN_BOLD, 74, 960, stroke=8), YELLOW, stroke=8, stroke_fill=INK)

    # Side-by-side comparison cards: Common Kanji -> Odd Kanji
    cy = 670
    card_w, card_h = int(410 * min(1.02, p1)), int(500 * min(1.02, p1))
    xs = [275, 805]
    # Left card: Common kanji
    draw_card(draw, [xs[0] - card_w // 2, cy - card_h // 2, xs[0] + card_w // 2, cy + card_h // 2],
              fill=WHITE, radius=38, border_col=(100, 116, 139), border_w=7, shadow=14)
    draw_card(draw, [xs[0] - 140, cy - card_h // 2 + 24, xs[0] + 140, cy - card_h // 2 + 98], fill=SLATE, radius=20, shadow=0)
    draw_centered_text(draw, xs[0], cy - card_h // 2 + 61, cfg["common_label"], fit_font(draw, cfg["common_label"], FONT_EN_BOLD, 44, 240), WHITE)
    draw_centered_text(draw, xs[0], cy + 25, cfg["common_kanji"], font_cached(FONT_JP_BOLD, 250), INK)
    draw_centered_mixed(draw, xs[0], cy + card_h // 2 - 46, cfg["common_reading"], font_cached(FONT_EN_BOLD, 34), font_cached(FONT_JP_BOLD, 34), (71, 85, 105))

    # Right card: Odd kanji (with pulsing red highlight circle around the 1 different stroke/dot!)
    draw_card(draw, [xs[1] - card_w // 2, cy - card_h // 2, xs[1] + card_w // 2, cy + card_h // 2],
              fill=WHITE, radius=38, border_col=RED, border_w=9, shadow=14)
    draw_card(draw, [xs[1] - 140, cy - card_h // 2 + 24, xs[1] + 140, cy - card_h // 2 + 98], fill=RED, radius=20, shadow=0)
    draw_centered_text(draw, xs[1], cy - card_h // 2 + 61, cfg["odd_label"], fit_font(draw, cfg["odd_label"], FONT_EN_BOLD, 44, 240), WHITE)
    draw_centered_text(draw, xs[1], cy + 25, cfg["odd_kanji"], font_cached(FONT_JP_BOLD, 250), INK)
    draw_centered_mixed(draw, xs[1], cy + card_h // 2 - 46, cfg["odd_reading"], font_cached(FONT_EN_BOLD, 34), font_cached(FONT_JP_BOLD, 34), RED)

    # Pulsing red circle pointing to the exact differing dot/stroke on the odd kanji
    hx_off, hy_off = cfg.get("highlight_offset", [58, -68])
    hr = int(cfg.get("highlight_radius", 46) * (1.0 + 0.12 * math.sin(t_exp * 12.0)))
    hcx, hcy = xs[1] + hx_off, cy + 25 + hy_off
    draw.ellipse([hcx - hr, hcy - hr, hcx + hr, hcy + hr], outline=RED, width=9)

    # Center arrow badge
    draw.ellipse([W // 2 - 52, cy - 52, W // 2 + 52, cy + 52], fill=YELLOW, outline=INK, width=6)
    draw_centered_text(draw, W // 2, cy - 4, "→", font_cached(FONT_EN_BOLD, 66), INK)

    # Memory trick pill right under cards
    trick = cfg["trick_line"]
    draw_card(draw, [90, 975, 990, 1085], fill=(22, 34, 62), radius=28, border_col=TEAL, border_w=5, shadow=10)
    draw_centered_mixed(draw, W // 2, 1030, trick, font_cached(FONT_EN_BOLD, 44), font_cached(FONT_JP_BOLD, 44), WHITE)

    # Single Ego Comment CTA card (pops in cleanly at 0.6s into explain phase)
    if t_exp >= 0.55:
        cp = ease_out_back(min(1.0, (t_exp - 0.55) / 0.28))
        pulse = 1.0 + 0.028 * math.sin(t_exp * 8.0)
        bw, bh = int(900 * cp * pulse), int(215 * cp * pulse)
        cta_y = 1285
        draw_card(draw, [W // 2 - bw // 2, cta_y - bh // 2, W // 2 + bw // 2, cta_y + bh // 2],
                  fill=YELLOW, radius=36, border_col=INK, border_w=7, shadow=14)
        cta_top = cfg.get("cta_top", f"SPOTTED {coord_str} IN TIME?")
        cta_bot = cfg.get("cta_bot", 'COMMENT YOUR TIME! (e.g. "2s!")')
        draw_centered_text(draw, W // 2, cta_y - 38, cta_top, fit_font(draw, cta_top, FONT_EN_BOLD, 54, bw - 60), INK)
        draw_centered_text(draw, W // 2, cta_y + 42, cta_bot, fit_font(draw, cta_bot, FONT_EN_BOLD, 44, bw - 60), RED)

    # Kracky cheering at bottom-left
    paste_sticker(canvas, stickers.get("cheer"), 175, 1745, 250, dy=-abs(math.sin(t_exp * 7.5)) * 22)

    return canvas


def build_spot_video(script_path: str):
    cfg = json.loads(Path(script_path).read_text(encoding="utf-8"))
    out_mp4 = Path(cfg["output"]).resolve()
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    sfx_dir = Path("assets/sfx")
    ensure_all_sfx(str(sfx_dir))

    hunt_dur = float(cfg.get("hunt_dur", 4.2))
    reveal_dur = float(cfg.get("reveal_dur", 1.8))
    min_exp_dur = float(cfg.get("explain_dur", 4.2))

    # Load Kracky stickers
    stickers = {}
    for k, p in [("shock", "assets/kracky/kracky_shock.png"), ("cheer", "assets/kracky/kracky_cheer.png")]:
        if os.path.exists(p):
            stickers[k] = Image.open(p).convert("RGBA")

    base_bg = make_gradient(hex_to_rgb(cfg.get("bg_top", "#0B1120")), hex_to_rgb(cfg.get("bg_bot", "#172038")))

    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)
        print("1/3 Synthesizing short punchline voiceover (hunt phase is pure SFX!)...")
        voice_mp3 = str(tmpdir / "explain.mp3")
        raw_voice_dur = asyncio.run(
            synth_voice(
                cfg["voice_text"],
                voice=cfg.get("voice", "en-US-AndrewMultilingualNeural"),
                rate=cfg.get("voice_rate", "+14%"),
                out_mp3=voice_mp3,
                say_map=cfg.get("say"),
            )
        )
        exp_start = hunt_dur + reveal_dur
        exp_dur = max(min_exp_dur, raw_voice_dur + 0.65)
        total_dur = exp_start + exp_dur
        speech_end = exp_start + raw_voice_dur
        print(f"Hunt=0..{hunt_dur:.2f}s | Reveal={hunt_dur:.2f}..{exp_start:.2f}s | Explain={exp_start:.2f}..{total_dur:.2f}s (SpeechEnd={speech_end:.2f}s)")

        print("2/3 Mixing accelerating ticks, ding reveal, short voiceover & BGM...")
        mixed_audio = str(tmpdir / "mixed.m4a")
        ffmpeg_inputs = ["-stream_loop", "-1", "-i", str(sfx_dir / "bgm.wav")]
        filter_parts = [f"[0:a]atrim=0:{total_dur:.3f},volume={cfg.get('bgm_volume', 0.25)}[bgm]"]
        mix_labels = ["[bgm]"]
        inp_idx = 1

        # Accelerating clock ticks during hunt (every 0.5s early, every 0.25s in final 1.2s)
        tick_times = []
        t_tk = 0.2
        while t_tk < hunt_dur - 0.15:
            tick_times.append(t_tk)
            t_tk += 0.25 if (hunt_dur - t_tk) <= 1.25 else 0.50
        for tk in tick_times:
            d_ms = int(tk * 1000)
            ffmpeg_inputs += ["-i", str(sfx_dir / "tick.wav")]
            filter_parts.append(f"[{inp_idx}:a]adelay={d_ms}|{d_ms},volume=0.75[t{inp_idx}]")
            mix_labels.append(f"[t{inp_idx}]")
            inp_idx += 1

        # Reveal ding + boom at hunt_dur
        rev_ms = int(hunt_dur * 1000)
        for sname, vol in [("ding", 0.95), ("whoosh", 0.55)]:
            ffmpeg_inputs += ["-i", str(sfx_dir / f"{sname}.wav")]
            filter_parts.append(f"[{inp_idx}:a]adelay={rev_ms}|{rev_ms},volume={vol}[r{inp_idx}]")
            mix_labels.append(f"[r{inp_idx}]")
            inp_idx += 1

        # Pop + Voiceover at exp_start
        exp_ms = int(exp_start * 1000)
        ffmpeg_inputs += ["-i", str(sfx_dir / "pop.wav")]
        filter_parts.append(f"[{inp_idx}:a]adelay={exp_ms}|{exp_ms},volume=0.65[p{inp_idx}]")
        mix_labels.append(f"[p{inp_idx}]")
        inp_idx += 1

        ffmpeg_inputs += ["-i", voice_mp3]
        filter_parts.append(f"[{inp_idx}:a]adelay={exp_ms}|{exp_ms},volume=1.30[v{inp_idx}]")
        mix_labels.append(f"[v{inp_idx}]")
        inp_idx += 1

        filter_parts.append(f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=0:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=9,aresample=48000[aout]")
        subprocess.run(
            ["ffmpeg", "-y", *ffmpeg_inputs, "-filter_complex", ";".join(filter_parts), "-map", "[aout]", "-c:a", "aac", "-b:a", "192k", "-t", f"{total_dur:.3f}", mixed_audio],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

        # Save Frame 0 cover PNG
        cover_png = out_mp4.with_name(f"{out_mp4.stem}_cover.png")
        f0 = render_grid_canvas(cfg, 0.0, hunt_dur, reveal_dur, base_bg, stickers)
        f0.save(str(cover_png))

        use_nvenc = shutil.which("nvidia-smi") is not None
        vcodec = ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "20"] if use_nvenc else ["-c:v", "libx264", "-preset", "fast", "-crf", "20"]
        print(f"3/3 Rendering Spot-the-Odd-Kanji mini-game ({vcodec[1]})...")
        ffmpeg_log = tmpdir / "ffmpeg_err.log"
        cmd = [
            "ffmpeg", "-y",
            "-f", "rawvideo", "-vcodec", "rawvideo", "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS), "-i", "-",
            "-i", mixed_audio,
            *vcodec, "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", "-t", f"{total_dur:.3f}",
            str(out_mp4),
        ]
        n_frames = int(math.ceil(total_dur * FPS))
        with open(ffmpeg_log, "wb") as errf:
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=errf)
            for fi in range(n_frames):
                t = fi / FPS
                if t < exp_start:
                    frame = render_grid_canvas(cfg, t, hunt_dur, reveal_dur, base_bg, stickers)
                else:
                    frame = render_explain_canvas(cfg, t - exp_start, exp_dur, base_bg, stickers)
                proc.stdin.write(frame.tobytes())
            proc.stdin.close()
            if proc.wait() != 0:
                raise RuntimeError(f"FFmpeg failed:\n{ffmpeg_log.read_text(errors='ignore')}")

    final_dur = get_dur(str(out_mp4))
    assert final_dur >= speech_end + 0.35, f"QA FAILED: FinalVideo={final_dur:.2f}s < SpeechEnd+0.35 ({speech_end + 0.35:.2f}s)"
    print(f"QA PASSED! SpeechEnd={speech_end:.2f}s | FinalVideo={final_dur:.2f}s (+{final_dur - speech_end:.2f}s clean tail)")
    print(f"DONE SPOT! Saved to: {out_mp4}")
    print(f"Cover saved to: {cover_png}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python engine_spot.py scripts/<file>.json")
        sys.exit(1)
    build_spot_video(sys.argv[1])
