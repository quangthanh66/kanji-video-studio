import asyncio
import json
import math
import os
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

# Windows built-in fonts (verified on local machine)
FONT_JP_BOLD = r"C:\Windows\Fonts\YuGothB.ttc"
FONT_VI_BOLD = r"C:\Windows\Fonts\segoeuib.ttf"
FONT_VI_REG = r"C:\Windows\Fonts\segoeui.ttf"

BG_COLOR = (250, 248, 242)      # Warm cream notebook paper #FAF8F2
GRID_COLOR = (234, 228, 215)    # Subtle notebook grid
INK_COLOR = (24, 27, 36)        # Deep comic ink #181B24
WHITE = (255, 255, 255)
YELLOW = (255, 214, 10)         # Viral highlight yellow #FFD60A
RED = (230, 57, 70)             # Crimson #E63946
TEAL = (42, 157, 143)           # Teal #2A9D8F
MUTED = (100, 110, 125)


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


def create_animated_bg(t_global: float, fonts: dict, watermark_chars: str = "漢語恋変鬱休体聞問") -> Image.Image:
    """Full-bleed animated notebook grid + drifting Kanji watermarks (eliminates Meta 'border' warnings)."""
    img = Image.new("RGB", (W, H), BG_COLOR)
    draw = ImageDraw.Draw(img)

    # Subtle drifting diagonal comic grid from edge to edge (0..W, 0..H)
    step = 56
    ox = int((t_global * 24.0) % step)
    oy = int((t_global * 24.0) % step)
    for x in range(ox - step, W + step, step):
        draw.line([(x, 0), (x, H)], fill=GRID_COLOR, width=2)
    for y in range(oy - step, H + step, step):
        draw.line([(0, y), (W, y)], fill=GRID_COLOR, width=2)

    # Soft moving accent circles near top/bottom edges so edges are visually active (zero static letterbox)
    wm_color = (238, 232, 220)
    f_wm = fonts["jp_md"]
    positions = [
        (110, 40), (960, 120), (85, 620), (990, 840),
        (120, 1340), (950, 1460), (220, 1740), (620, 1810), (920, 1730),
    ]
    for i, (bx, by) in enumerate(positions):
        ch = watermark_chars[i % len(watermark_chars)]
        dy = int(math.sin(t_global * 1.1 + i * 0.9) * 26)
        dx = int(math.cos(t_global * 0.8 + i * 1.3) * 18)
        draw.text((bx + dx - 40, by + dy - 40), ch, font=f_wm, fill=wm_color)

    return img


def draw_comic_box(draw: ImageDraw.ImageDraw, xy, fill, outline=INK_COLOR, radius=32, border=5, shadow=10):
    x0, y0, x1, y1 = xy
    if x1 <= x0 or y1 <= y0:
        return
    if shadow > 0:
        draw.rounded_rectangle(
            [x0 + shadow, y0 + shadow, x1 + shadow, y1 + shadow],
            radius=radius,
            fill=INK_COLOR,
        )
    draw.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=fill, outline=outline, width=border)


def is_jp_char(ch: str) -> bool:
    code = ord(ch)
    return (
        0x3040 <= code <= 0x30FF  # Hiragana & Katakana
        or 0x4E00 <= code <= 0x9FFF  # CJK Unified Ideographs
        or 0x3400 <= code <= 0x4DBF  # CJK Ext A
        or 0x2E80 <= code <= 0x2FDF  # CJK Radicals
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


def measure_mixed_text(draw: ImageDraw.ImageDraw, text: str, font_vi, font_jp):
    total_w = 0
    max_h = 0
    for seg, jp in split_font_runs(text):
        f = font_jp if jp else font_vi
        bbox = draw.textbbox((0, 0), seg, font=f)
        total_w += bbox[2] - bbox[0]
        max_h = max(max_h, bbox[3] - bbox[1])
    return total_w, max_h


def draw_mixed_text(draw: ImageDraw.ImageDraw, x: int, y: int, text: str, font_vi, font_jp, fill):
    cur_x = x
    for seg, jp in split_font_runs(text):
        f = font_jp if jp else font_vi
        bbox = draw.textbbox((0, 0), seg, font=f)
        draw.text((cur_x, y), seg, font=f, fill=fill)
        cur_x += bbox[2] - bbox[0]


def draw_centered_mixed_text(draw: ImageDraw.ImageDraw, cx: int, cy: int, text: str, font_vi, font_jp, fill):
    tw, th = measure_mixed_text(draw, text, font_vi, font_jp)
    draw_mixed_text(draw, cx - tw // 2, cy - th // 2 - 4, text, font_vi, font_jp, fill)


def draw_centered_text(draw: ImageDraw.ImageDraw, cx: int, cy: int, text: str, font, fill, stroke_width=0, stroke_fill=INK_COLOR):
    bbox = draw.textbbox((0, 0), text, font=font, stroke_width=stroke_width)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    x = cx - tw // 2 - bbox[0]
    y = cy - th // 2 - bbox[1]
    draw.text((x, y), text, font=font, fill=fill, stroke_width=stroke_width, stroke_fill=stroke_fill)


def draw_wrapped_mixed_lines(draw: ImageDraw.ImageDraw, cx: int, top_y: int, lines: list, font_vi, font_jp, fill, line_gap=18):
    y = top_y
    for line in lines:
        tw, th = measure_mixed_text(draw, line, font_vi, font_jp)
        draw_mixed_text(draw, cx - tw // 2, y, line, font_vi, font_jp, fill)
        y += th + line_gap
    return y


async def synthesize_scene_audio(text: str, voice: str, rate: str, out_mp3: str):
    """Generates TTS audio via edge-tts (with retry) and estimates tight word timings."""
    last_err = None
    for attempt in range(3):
        try:
            communicate = edge_tts.Communicate(text, voice=voice, rate=rate)
            await communicate.save(out_mp3)
            last_err = None
            break
        except Exception as e:
            last_err = e
            await asyncio.sleep(0.8 * (attempt + 1))
    if last_err:
        raise last_err

    dur = get_audio_duration(out_mp3)
    # Build character-weighted word timings across the spoken span (trim slight trailing silence)
    spoken_dur = max(0.2, dur - 0.12)
    raw_words = text.split()
    weights = [max(2, len(w)) + (3 if w[-1:] in ".,!?…" else 0) for w in raw_words]
    total_w = sum(weights) or 1
    words = []
    cur = 0.04
    for w, wt in zip(raw_words, weights):
        wdur = spoken_dur * (wt / total_w)
        words.append({"text": w, "start": cur, "end": cur + wdur})
        cur += wdur
    return words, dur


def get_audio_duration(path: str) -> float:
    res = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            path,
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(res.stdout.strip())


def build_subtitle_chunks(words, max_words=4):
    """Groups word boundaries into punchy 3-4 word TikTok subtitle chunks."""
    chunks = []
    i = 0
    while i < len(words):
        grp = words[i : i + max_words]
        chunks.append(
            {
                "words": grp,
                "start": grp[0]["start"],
                "end": grp[-1]["end"] + 0.15,
            }
        )
        i += max_words
    return chunks


def draw_hormozi_subtitles(draw: ImageDraw.ImageDraw, chunks, t_local: float, font_sub):
    active_chunk = None
    for ch in chunks:
        if ch["start"] <= t_local <= ch["end"]:
            active_chunk = ch
            break
    if not active_chunk:
        return

    # Measure total width of the chunk
    space_w = 18
    word_metrics = []
    total_w = 0
    for w in active_chunk["words"]:
        txt = w["text"].upper()
        bbox = draw.textbbox((0, 0), txt, font=font_sub, stroke_width=8)
        ww = bbox[2] - bbox[0]
        wh = bbox[3] - bbox[1]
        is_active = w["start"] <= t_local <= (w["end"] + 0.08)
        word_metrics.append((txt, ww, wh, is_active, bbox[1]))
        total_w += ww + space_w
    total_w -= space_w

    # Safe zone for TikTok/Reels/Shorts: y = 1480 (above description/buttons)
    cy = 1490
    pad_x, pad_y = 34, 22
    box_w = min(W - 80, total_w + pad_x * 2)
    # Draw subtle dark backdrop pill for ultra readability
    draw_comic_box(
        draw,
        [W // 2 - box_w // 2, cy - 52, W // 2 + box_w // 2, cy + 52],
        fill=(24, 27, 36),
        outline=INK_COLOR,
        radius=26,
        border=4,
        shadow=6,
    )

    x = W // 2 - total_w // 2
    for txt, ww, wh, is_active, top_off in word_metrics:
        color = YELLOW if is_active else WHITE
        y = cy - wh // 2 - top_off - (4 if is_active else 0)
        draw.text((x, y), txt, font=font_sub, fill=color, stroke_width=6, stroke_fill=INK_COLOR)
        x += ww + space_w


def paste_comic_image(canvas: Image.Image, img_src: Image.Image, cx: int, cy: int, max_size: int, scale: float = 1.0):
    if img_src is None or scale <= 0.05:
        return
    target = int(max_size * scale)
    if target < 10:
        return
    im = img_src.copy()
    im.thumbnail((target, target), Image.Resampling.LANCZOS)
    iw, ih = im.size
    x0 = cx - iw // 2
    y0 = cy - ih // 2

    # Clean comic frame around illustration
    draw = ImageDraw.Draw(canvas)
    pad = 12
    draw_comic_box(
        draw,
        [x0 - pad, y0 - pad, x0 + iw + pad, y0 + ih + pad],
        fill=BG_COLOR,
        outline=INK_COLOR,
        radius=28,
        border=5,
        shadow=10,
    )
    canvas.paste(im, (x0, y0))


def render_scene_frame(
    scene: dict,
    t_local: float,
    scene_dur: float,
    t_global: float,
    total_dur: float,
    meta: dict,
    loaded_images: dict,
    fonts: dict,
    sub_chunks: list,
) -> Image.Image:
    canvas = create_animated_bg(t_global, fonts, meta.get("watermark_chars", "漢語恋変鬱休体聞問"))
    draw = ImageDraw.Draw(canvas)

    # Top header pills (Clean full-bleed top, no hard edge bar)
    draw_comic_box(draw, [50, 72, 745, 148], fill=WHITE, radius=26, border=4, shadow=6)
    draw_centered_text(draw, 398, 110, meta["series_tag"], fonts["vi_sm"], INK_COLOR)

    draw_comic_box(draw, [775, 72, 1030, 148], fill=YELLOW, radius=26, border=4, shadow=6)
    draw_centered_text(draw, 902, 110, f"JLPT {meta['level']}", fonts["vi_sm"], INK_COLOR)

    # Sleek rounded progress bar floating cleanly inside safe zone (NOT touching top edge)
    prog = min(1.0, max(0.0, t_global / max(total_dur, 0.1)))
    draw.rounded_rectangle([50, 168, 1030, 182], radius=7, fill=(228, 222, 210))
    if prog > 0.02:
        draw.rounded_rectangle([50, 168, 50 + int(980 * prog), 182], radius=7, fill=RED)

    # Top callout banner (pops in cleanly)
    callout = scene.get("top_callout")
    if callout:
        s_call = ease_out_back(t_local / 0.28)
        bw = int(980 * min(1.04, s_call))
        bh = int(94 * min(1.04, s_call))
        if bw > 20 and bh > 10:
            accent = hex_to_rgb(scene.get("accent", "#E63946"))
            draw_comic_box(
                draw,
                [W // 2 - bw // 2, 248 - bh // 2, W // 2 + bw // 2, 248 + bh // 2],
                fill=accent if scene.get("shake") else INK_COLOR,
                radius=26,
                border=4,
                shadow=8,
            )
            draw_centered_text(draw, W // 2, 248, callout, fonts["vi_md"], WHITE)

    stype = scene["type"]
    p_in = ease_out_back(t_local / 0.35)
    p_in2 = ease_out_back(max(0.0, (t_local - 0.18) / 0.35))
    pulse = 1.0 + 0.025 * math.sin(t_local * 5.0)

    if stype == "big_hook":
        # Single giant jaw-dropping Kanji hook (great for 29-stroke 鬱, Ninja 忍, Oni 鬼...)
        accent = hex_to_rgb(scene.get("accent", "#E63946"))
        cw, ch = int(880 * min(1.05, p_in)), int(740 * min(1.05, p_in))
        cx, cy = W // 2, 745
        draw_comic_box(draw, [cx - cw // 2, cy - ch // 2, cx + cw // 2, cy + ch // 2], fill=WHITE, radius=44, border=7, shadow=14)
        # Giant Kanji with subtle breathing pulse
        draw_centered_text(draw, cx, cy - 35, scene["kanji"], fonts["jp_xxl"], INK_COLOR)
        # Bottom meaning/tag ribbon inside card
        draw_comic_box(draw, [cx - 340, cy + 210, cx + 340, cy + 310], fill=accent, radius=24, border=5, shadow=0)
        draw_centered_text(draw, cx, cy + 260, scene["badge_text"], fonts["vi_md"], WHITE)
        # Floating teaser pill below
        teaser = scene.get("hook_teaser", "Can you even count the strokes?!")
        draw_comic_box(draw, [120, 1185, 960, 1280], fill=YELLOW, radius=26, border=5, shadow=8)
        draw_centered_text(draw, W // 2, 1232, teaser, fonts["vi_sm"], INK_COLOR)

    elif stype == "compare_hook":
        left = scene["left"]
        right = scene["right"]
        lc = hex_to_rgb(left["color"])
        rc = hex_to_rgb(right["color"])

        # Left card
        cw, ch = int(430 * min(1.04, p_in)), int(640 * min(1.04, p_in))
        lx, ly = 285, 760
        draw_comic_box(draw, [lx - cw // 2, ly - ch // 2, lx + cw // 2, ly + ch // 2], fill=WHITE, radius=36, border=6, shadow=12)
        draw_comic_box(draw, [lx - cw // 2 + 24, ly - ch // 2 + 24, lx + cw // 2 - 24, ly - ch // 2 + 104], fill=lc, radius=20, border=4, shadow=0)
        draw_centered_text(draw, lx, ly - ch // 2 + 64, left["label"], fonts["vi_sm"], WHITE)
        draw_centered_text(draw, lx, ly + 60, left["kanji"], fonts["jp_xl"], INK_COLOR)

        # Right card
        cw2, ch2 = int(430 * min(1.04, p_in2)), int(640 * min(1.04, p_in2))
        rx, ry = 795, 760
        draw_comic_box(draw, [rx - cw2 // 2, ry - ch2 // 2, rx + cw2 // 2, ry + ch2 // 2], fill=WHITE, radius=36, border=6, shadow=12)
        draw_comic_box(draw, [rx - cw2 // 2 + 24, ry - ch2 // 2 + 24, rx + cw2 // 2 - 24, ry - ch2 // 2 + 104], fill=rc, radius=20, border=4, shadow=0)
        draw_centered_text(draw, rx, ry - ch2 // 2 + 64, right["label"], fonts["vi_sm"], WHITE)
        draw_centered_text(draw, rx, ry + 60, right["kanji"], fonts["jp_xl"], INK_COLOR)

        # Bouncing VS badge in center
        vs_r = int(78 * pulse * min(1.05, p_in2))
        draw.ellipse([W // 2 - vs_r + 6, ly - vs_r + 6, W // 2 + vs_r + 6, ly + vs_r + 6], fill=INK_COLOR)
        draw.ellipse([W // 2 - vs_r, ly - vs_r, W // 2 + vs_r, ly + vs_r], fill=YELLOW, outline=INK_COLOR, width=6)
        draw_centered_text(draw, W // 2, ly, "VS", fonts["vi_lg"], INK_COLOR)

        # Bottom teaser pill
        teaser = scene.get("hook_teaser", "Đừng chớp mắt — xem ngay bên dưới!")
        draw_comic_box(draw, [160, 1170, 920, 1265], fill=WHITE, radius=24, border=4, shadow=8)
        draw_centered_text(draw, W // 2, 1217, teaser, fonts["vi_sm"], RED)

    elif stype == "compare_highlight":
        left = scene["left"]
        right = scene["right"]
        lc = hex_to_rgb(left["color"])
        rc = hex_to_rgb(right["color"])

        # Top similarity banner
        sim_label = scene.get("sim_label", "PHẦN TRÊN: GIỐNG Y CHANG NHAU")
        diff_label = scene.get("diff_label", "CHỈ KHÁC ĐÚNG PHẦN DƯỚI:")
        draw_comic_box(draw, [120, 340, 960, 560], fill=(235, 238, 244), radius=32, border=5, shadow=10)
        draw_centered_text(draw, W // 2, 395, sim_label, fonts["vi_sm"], MUTED)
        draw_centered_text(draw, 330, 485, left["top_part"], fonts["jp_md"], INK_COLOR)
        draw_centered_text(draw, W // 2, 485, "=", fonts["vi_lg"], MUTED)
        draw_centered_text(draw, 750, 485, right["top_part"], fonts["jp_md"], INK_COLOR)

        # Bottom difference cards (pulsing!)
        draw_centered_text(draw, W // 2, 635, diff_label, fonts["vi_md"], RED)

        bw, bh = int(420 * pulse), int(480 * pulse)
        lx, ly = 285, 955
        draw_comic_box(draw, [lx - bw // 2, ly - bh // 2, lx + bw // 2, ly + bh // 2], fill=lc, radius=36, border=6, shadow=12)
        draw_centered_text(draw, lx, ly - 150, left.get("card_title", f"Chữ {left['kanji']}"), fonts["jp_sm"], WHITE)
        draw_comic_box(draw, [lx - 130, ly - 70, lx + 130, ly + 170], fill=WHITE, radius=28, border=5, shadow=0)
        draw_centered_text(draw, lx, ly + 50, left["bottom_part"], fonts["jp_lg"], lc)

        rx, ry = 795, 955
        draw_comic_box(draw, [rx - bw // 2, ry - bh // 2, rx + bw // 2, ry + bh // 2], fill=rc, radius=36, border=6, shadow=12)
        draw_centered_text(draw, rx, ry - 150, right.get("card_title", f"Chữ {right['kanji']}"), fonts["jp_sm"], WHITE)
        draw_comic_box(draw, [rx - 130, ry - 70, rx + 130, ry + 170], fill=WHITE, radius=28, border=5, shadow=0)
        draw_centered_text(draw, rx, ry + 50, right["bottom_part"], fonts["jp_lg"], rc)

    elif stype == "radical_story":
        accent = hex_to_rgb(scene["accent"])
        # Top Kanji breakdown card
        draw_comic_box(draw, [75, 315, 1005, 650], fill=WHITE, radius=36, border=6, shadow=12)
        # Main Kanji on left
        draw_centered_text(draw, 255, 485, scene["kanji"], fonts["jp_xl"], INK_COLOR)
        # Arrow
        draw_centered_text(draw, 445, 485, "→", fonts["vi_xl"], accent)
        # Radical highlight card on right
        rad_s = 1.0 + 0.04 * math.sin(t_local * 6.0)
        rw, rh = int(420 * min(1.05, p_in2) * rad_s), int(260 * min(1.05, p_in2) * rad_s)
        rcx, rcy = 745, 485
        draw_comic_box(draw, [rcx - rw // 2, rcy - rh // 2, rcx + rw // 2, rcy + rh // 2], fill=accent, radius=28, border=5, shadow=8)
        rad_txt = scene["radical"]
        rad_font = fonts["jp_md"] if len(rad_txt) >= 3 else fonts["jp_lg"]
        draw_centered_text(draw, rcx, rcy - 32, rad_txt, rad_font, WHITE)
        draw_centered_text(draw, rcx, rcy + 85, scene["radical_meaning"], fonts["vi_xs"], YELLOW)

        # Comic illustration bouncing + subtle Ken Burns zoom
        img_path = scene.get("image")
        if img_path and img_path in loaded_images:
            kb = 1.0 + 0.06 * ease_out_cubic(t_local / max(scene_dur, 0.1))
            paste_comic_image(canvas, loaded_images[img_path], W // 2, 1015, max_size=560, scale=min(1.06, p_in) * kb)

    elif stype == "vocab_cards":
        # Two crisp high-save vocabulary cards on top
        y_cursor = 320
        for idx, item in enumerate(scene["items"]):
            ic = hex_to_rgb(item["color"])
            sp = ease_out_back(max(0.0, (t_local - idx * 0.25) / 0.32))
            if sp > 0.1:
                x_off = int((1.0 - min(1.0, sp)) * 180) * (-1 if idx % 2 == 0 else 1)
                draw_comic_box(draw, [75 + x_off, y_cursor, 1005 + x_off, y_cursor + 210], fill=WHITE, radius=30, border=5, shadow=10)
                draw_comic_box(draw, [105 + x_off, y_cursor + 25, 365 + x_off, y_cursor + 185], fill=ic, radius=22, border=4, shadow=0)
                draw_centered_text(draw, 235 + x_off, y_cursor + 105, item["jp"], fonts["jp_md"], WHITE)
                draw_mixed_text(draw, 400 + x_off, y_cursor + 38, item["reading"], fonts["vi_md"], fonts["jp_xs"], INK_COLOR)
                draw.text((400 + x_off, y_cursor + 112), f"= {item['vi']}", font=fonts["vi_md"], fill=ic)
            y_cursor += 245

        # Bottom funny illustration or high-save warning box
        img_path = scene.get("image")
        if img_path and img_path in loaded_images:
            paste_comic_image(canvas, loaded_images[img_path], W // 2, 1085, max_size=460, scale=min(1.03, p_in2))
        else:
            tip_title = scene.get("tip_title", "MẸO NHỚ 1 GIÂY")
            tip_lines = scene.get("tip_lines", ["恋 có TIM (心) = Yêu thương", "変 có ROI (攵) = Biến thái!"])
            draw_comic_box(draw, [75, 860, 1005, 1180], fill=YELLOW, radius=32, border=6, shadow=12)
            draw_centered_text(draw, W // 2, 935, tip_title, fonts["vi_md"], RED)
            draw_wrapped_mixed_lines(
                draw,
                W // 2,
                1000,
                tip_lines,
                fonts["vi_md"],
                fonts["jp_xs"],
                INK_COLOR,
                line_gap=20,
            )

    elif stype == "cta_card":
        # Big recap card
        recap_label = scene.get("recap_label", "BẠN ĐÃ NHỚ CHƯA?")
        draw_comic_box(draw, [95, 340, 985, 760], fill=WHITE, radius=40, border=6, shadow=14)
        draw_centered_text(draw, W // 2, 430, recap_label, fonts["vi_md"], MUTED)
        kp = scene["kanji_pair"]
        if len(kp) > 8:
            draw_centered_mixed_text(draw, W // 2, 595, kp, fonts["vi_lg"], fonts["jp_md"], INK_COLOR)
        else:
            draw_centered_text(draw, W // 2, 595, kp, fonts["jp_lg"], INK_COLOR)

        # Bouncing Yellow CTA pill
        btn_s = 1.0 + 0.04 * math.sin(t_local * 7.0)
        bw, bh = int(840 * btn_s), int(165 * btn_s)
        draw_comic_box(draw, [W // 2 - bw // 2, 930 - bh // 2, W // 2 + bw // 2, 930 + bh // 2], fill=YELLOW, radius=36, border=6, shadow=12)
        draw_centered_text(draw, W // 2, 930, scene["cta_main"], fonts["vi_lg"], INK_COLOR)

        # Teaser for tomorrow
        draw_comic_box(draw, [110, 1110, 970, 1245], fill=INK_COLOR, radius=28, border=4, shadow=8)
        draw_centered_mixed_text(draw, W // 2, 1178, scene["cta_sub"], fonts["vi_sm"], fonts["jp_xxs"], WHITE)

    # Hormozi-style dynamic subtitles
    draw_hormozi_subtitles(draw, sub_chunks, t_local, fonts["sub"])

    # Comedic camera shake on impact scenes (first 0.35s)
    if scene.get("shake") and t_local < 0.35:
        decay = 1.0 - (t_local / 0.35)
        dx = int(math.sin(t_local * 85.0) * 18 * decay)
        dy = int(math.cos(t_local * 70.0) * 14 * decay)
        shifted = Image.new("RGB", (W, H), BG_COLOR)
        shifted.paste(canvas, (dx, dy))
        canvas = shifted

    return canvas


def build_video(script_path: str):
    base_dir = Path(script_path).resolve().parent.parent
    with open(script_path, "r", encoding="utf-8") as f:
        meta = json.load(f)

    sfx_dir = base_dir / "assets" / "sfx"
    ensure_all_sfx(str(sfx_dir))

    out_path = base_dir / meta["output"]
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Preload fonts
    fonts = {
        "jp_xxl": load_font(FONT_JP_BOLD, 380),
        "jp_xl": load_font(FONT_JP_BOLD, 240),
        "jp_lg": load_font(FONT_JP_BOLD, 145),
        "jp_md": load_font(FONT_JP_BOLD, 92),
        "jp_sm": load_font(FONT_JP_BOLD, 56),
        "jp_xs": load_font(FONT_JP_BOLD, 46),
        "jp_xxs": load_font(FONT_JP_BOLD, 36),
        "vi_xl": load_font(FONT_VI_BOLD, 96),
        "vi_lg": load_font(FONT_VI_BOLD, 66),
        "vi_md": load_font(FONT_VI_BOLD, 46),
        "vi_sm": load_font(FONT_VI_BOLD, 36),
        "vi_xs": load_font(FONT_VI_BOLD, 30),
        "sub": load_font(FONT_VI_BOLD, 54),
    }

    # Preload comic images
    loaded_images = {}
    for sc in meta["scenes"]:
        img_rel = sc.get("image")
        if img_rel:
            p = base_dir / img_rel
            if p.exists():
                loaded_images[img_rel] = Image.open(p).convert("RGB")

    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)
        scene_infos = []
        t_cursor = 0.0

        print("1/3 Synthesizing Vietnamese voiceover & word timings...")
        for idx, sc in enumerate(meta["scenes"]):
            raw_mp3 = str(tmpdir / f"scene_{idx}_raw.mp3")
            words, raw_dur = asyncio.run(
                synthesize_scene_audio(
                    sc["voice_text"],
                    voice=meta.get("voice", "vi-VN-NamMinhNeural"),
                    rate=meta.get("voice_rate", "+15%"),
                    out_mp3=raw_mp3,
                )
            )
            dur = raw_dur + 0.14  # tiny crisp breath between scenes
            chunks = build_subtitle_chunks(words, max_words=3)
            scene_infos.append(
                {
                    "scene": sc,
                    "audio_path": raw_mp3,
                    "start": t_cursor,
                    "dur": dur,
                    "chunks": chunks,
                }
            )
            t_cursor += dur

        total_dur = t_cursor
        print(f"Total video duration: {total_dur:.2f}s across {len(scene_infos)} scenes.")

        # 2/3 Mix Audio (Voice + SFX + Subtle BGM) via FFmpeg
        print("2/3 Mixing voice, SFX, and copyright-free BGM...")
        mixed_audio = str(tmpdir / "mixed_audio.m4a")
        ffmpeg_inputs = []
        filter_parts = []
        mix_labels = []

        # Input 0: BGM loop
        bgm_path = str(sfx_dir / "bgm.wav")
        ffmpeg_inputs += ["-stream_loop", "-1", "-i", bgm_path]
        filter_parts.append(f"[0:a]atrim=0:{total_dur:.3f},volume=0.14[bgm]")
        mix_labels.append("[bgm]")

        inp_idx = 1
        for info in scene_infos:
            delay_ms = int(info["start"] * 1000)
            # Voice track
            ffmpeg_inputs += ["-i", info["audio_path"]]
            v_lbl = f"[v{inp_idx}]"
            filter_parts.append(f"[{inp_idx}:a]adelay={delay_ms}|{delay_ms},volume=1.25{v_lbl}")
            mix_labels.append(v_lbl)
            inp_idx += 1

            # SFX track at scene start
            sfx_name = info["scene"].get("sfx")
            if sfx_name:
                sfx_file = sfx_dir / f"{sfx_name}.wav"
                if sfx_file.exists():
                    ffmpeg_inputs += ["-i", str(sfx_file)]
                    s_lbl = f"[s{inp_idx}]"
                    filter_parts.append(f"[{inp_idx}:a]adelay={delay_ms}|{delay_ms},volume=0.45{s_lbl}")
                    mix_labels.append(s_lbl)
                    inp_idx += 1

        amix_in = "".join(mix_labels)
        filter_parts.append(
            f"{amix_in}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=0:normalize=0,alimiter=limit=0.95[aout]"
        )
        filter_complex = ";".join(filter_parts)

        subprocess.run(
            [
                "ffmpeg",
                "-y",
                *ffmpeg_inputs,
                "-filter_complex",
                filter_complex,
                "-map",
                "[aout]",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-t",
                f"{total_dur:.3f}",
                mixed_audio,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        # 3/3 Render Video Frames & Pipe directly to FFmpeg NVENC GPU encoder
        print("3/3 Rendering 1080x1920 @ 30fps using RTX 3050 (h264_nvenc)...")
        total_frames = int(math.ceil(total_dur * FPS))

        cmd = [
            "ffmpeg",
            "-y",
            "-f",
            "rawvideo",
            "-vcodec",
            "rawvideo",
            "-s",
            f"{W}x{H}",
            "-pix_fmt",
            "rgb24",
            "-r",
            str(FPS),
            "-i",
            "-",
            "-i",
            mixed_audio,
            "-c:v",
            "h264_nvenc",
            "-preset",
            "p4",
            "-cq",
            "20",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "copy",
            "-shortest",
            "-movflags",
            "+faststart",
            str(out_path),
        ]

        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        try:
            for f_idx in range(total_frames):
                t_global = f_idx / FPS
                # Find active scene
                cur_info = scene_infos[-1]
                for info in scene_infos:
                    if info["start"] <= t_global < info["start"] + info["dur"]:
                        cur_info = info
                        break
                t_local = max(0.0, t_global - cur_info["start"])
                frame = render_scene_frame(
                    scene=cur_info["scene"],
                    t_local=t_local,
                    scene_dur=cur_info["dur"],
                    t_global=t_global,
                    total_dur=total_dur,
                    meta=meta,
                    loaded_images=loaded_images,
                    fonts=fonts,
                    sub_chunks=cur_info["chunks"],
                )
                proc.stdin.write(frame.tobytes())
        finally:
            if proc.stdin:
                proc.stdin.close()
            stderr_out = proc.stderr.read().decode("utf-8", errors="ignore")
            ret = proc.wait()
            if ret != 0:
                raise RuntimeError(f"FFmpeg failed ({ret}):\n{stderr_out}")

    print(f"DONE! Saved viral video to: {out_path}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python engine.py scripts/day01.json")
        sys.exit(1)
    build_video(sys.argv[1])
