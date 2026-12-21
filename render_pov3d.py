r"""
KanjiCrack — Portable Local-GPU 3D POV Renderer (Full HD 1080x1920 @ 30fps)
Usage:
    .\.venv\Scripts\python.exe render_pov3d.py scripts/ep04_cold_hot.json [--theme japan_logic|vivid]

Viral 4-Act Japan-Logic Structure:
  Act 1 (Mistake):     Continuous 3D POV wrong action -> tilted red "WRONG WAY" stamp + thud SFX
  Act 2 (VHS Rewind):  Real backward 3D frame rewind with horizontal VHS glitch slices + rewind SFX
  Act 3 (Right Way):   Green "THE RIGHT WAY" banner -> 3D POV correct action + NPC speech bubble -> tilted green "RIGHT WAY" stamp
  Act 4 (Explanation): Dedicated dark-grid Kanji breakdown screen (Station Header + LED board + Kanji visual card + bottom takeaway)

Features:
- Dual theme: --theme japan_logic (default matte muted warm tone) | --theme vivid (original backup)
- Auto-detects local dedicated GPU: Hardware WebGL + h264_nvenc / h264_amf / h264_qsv / libx264
- Bilingual neural voice: en-US-AvaMultilingualNeural (EN + inline JP) + ja-JP-NanamiNeural
- 2-pass crisp stroke typography (zero Pillow stroke artifacts), upbeat Japanese BGM, no cover PNG
- Mandatory QA PASSED assertion (FinalVideo >= SpeechEnd + 0.35s)
"""
import asyncio
import edge_tts
import http.server
import json
import math
import re
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

from gpu_tts import synth_gpu_voice, synth_gpu_voice_words, VOICEVOX_CREDITS
from sfx_gen import ensure_all_sfx

W, H = 1080, 1920
FPS = 30
SR = 44100


def _pick_font(candidates):
    for p in candidates:
        if os.path.exists(p):
            return p
    return candidates[0]


FONT_JP_BOLD = _pick_font([
    r"C:\Windows\Fonts\YuGothB.ttc",
    r"C:\Windows\Fonts\meiryob.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc",
])
FONT_EN_BOLD = _pick_font([
    r"C:\Windows\Fonts\segoeuib.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
])

WHITE = (255, 255, 255)
INK = (24, 32, 48)
YELLOW = (255, 214, 16)
RED = (218, 48, 42)
GREEN = (22, 163, 74)
SKY = (44, 74, 130)

_FC = {}


def fnt(path, size):
    k = (path, int(size))
    if k not in _FC:
        _FC[k] = ImageFont.truetype(path, int(size))
    return _FC[k]


def is_jp(ch):
    c = ord(ch)
    return (0x3000 <= c <= 0x30FF) or (0x4E00 <= c <= 0x9FFF) or (0xFF00 <= c <= 0xFFEF)


def measure_mixed(draw, txt, fe, fj, stroke=0):
    if not txt:
        return 0, 0
    runs = []
    cur = is_jp(txt[0])
    buf = txt[0]
    for ch in txt[1:]:
        jp = is_jp(ch)
        if jp == cur:
            buf += ch
        else:
            runs.append((buf, cur))
            buf, cur = ch, jp
    runs.append((buf, cur))
    tw, mh = 0, 0
    for s, jp in runs:
        bb = draw.textbbox((0, 0), s, font=fj if jp else fe, stroke_width=stroke)
        tw += bb[2] - bb[0]
        mh = max(mh, bb[3] - bb[1])
    return tw, mh


def draw_centered_mixed(draw, cx, cy, txt, fe, fj, fill, stroke=0, sfill=INK):
    if not txt:
        return
    runs = []
    cur = is_jp(txt[0])
    buf = txt[0]
    for ch in txt[1:]:
        jp = is_jp(ch)
        if jp == cur:
            buf += ch
        else:
            runs.append((buf, cur))
            buf, cur = ch, jp
    runs.append((buf, cur))
    tw = 0
    min_top, max_bot = 10**9, -10**9
    run_bbs = []
    for s, jp in runs:
        f = fj if jp else fe
        bb = draw.textbbox((0, 0), s, font=f, stroke_width=stroke)
        run_bbs.append((s, f, bb))
        tw += bb[2] - bb[0]
        min_top = min(min_top, bb[1])
        max_bot = max(max_bot, bb[3])
    x = cx - tw // 2
    y = cy - (min_top + max_bot) // 2
    for s, f, bb in run_bbs:
        if stroke > 0:
            # 2-pass broadcast rendering: outline first, clean solid fill on top
            draw.text((x - bb[0], y), s, font=f, fill=sfill, stroke_width=stroke, stroke_fill=sfill)
        draw.text((x - bb[0], y), s, font=f, fill=fill)
        x += bb[2] - bb[0]


def wrap_mixed_lines(draw, text, fe, fj, max_w=900, stroke=5):
    words = text.split()
    lines = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip()
        if measure_mixed(draw, cand, fe, fj, stroke=stroke)[0] <= max_w or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def draw_card(draw, xy, fill=WHITE, radius=24, border=None, bw=0, shadow=0):
    x0, y0, x1, y1 = [int(v) for v in xy]
    if shadow > 0:
        draw.rounded_rectangle([x0 + 4, y0 + shadow, x1 + 4, y1 + shadow], radius=radius, fill=(10, 15, 28))
    draw.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=fill, outline=border if bw else None, width=bw)


# Reels/TikTok safe zone (1080x1920): the app UI covers the top ~270px (Reels header, camera),
# the bottom ~420px (caption, username, audio) and the right ~120px column (like/comment/share).
# Keep every V2 overlay inside x 120..960, y 290..1450.
SAFE_TOP, SAFE_BOTTOM, SAFE_RIGHT = 290, 1450, 960
V2_POV_Y, V2_RIGHT_STAMP_Y, V2_WRONG_STAMP_Y, V2_CALLOUT_Y, V2_BUBBLE_Y = 339, 560, 1000, 1120, 1330
V2_MAX_W = 2 * (SAFE_RIGHT - W // 2)  # 840: centred overlays never reach the right icon column


def paste_tilted_stamp(im: Image.Image, text: str, color: tuple, angle: float = 8.0, cy: int = 860, scale: float = 1.0, cx: int = None):
    """Draw a crisp Japan-Logic style tilted white stamp with bold colored border & text."""
    bw, bh = int(680 * scale), int(170 * scale)
    stamp = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    d = ImageDraw.Draw(stamp)
    d.rounded_rectangle([8, 8, bw - 8, bh - 8], radius=24, fill=(252, 250, 244, 248), outline=color + (255,), width=14)
    fe = fnt(FONT_EN_BOLD, int(80 * scale))
    fj = fnt(FONT_JP_BOLD, int(80 * scale))
    draw_centered_mixed(d, bw // 2, bh // 2, text, fe, fj, color + (255,))
    rot = stamp.rotate(angle, resample=Image.BICUBIC, expand=True)
    px = (W - rot.width) // 2 if cx is None else int(cx - rot.width // 2)
    py = cy - rot.height // 2
    im.paste(rot, (px, py), rot)


def apply_vhs_rewind_glitch(im: Image.Image, frame_idx: int) -> Image.Image:
    """Apply authentic horizontal scanline glitch displacement like Japan Logic's rewind transition."""
    arr = np.array(im)
    out = arr.copy()
    rng = np.random.default_rng(frame_idx * 131 + 17)
    # Horizontal block slice shifts
    y = 0
    while y < H:
        h = int(rng.integers(14, 48))
        shift = int(rng.integers(-42, 43))
        if abs(shift) > 10:
            out[y:min(H, y + h)] = np.roll(arr[y:min(H, y + h)], shift, axis=1)
        y += h
    # Subtle desaturated VHS scanlines
    out[::4] = (out[::4].astype(np.float32) * 0.82).astype(np.uint8)
    # Slight RGB chromatic shift
    out[:, 6:, 0] = out[:, :-6, 0]
    res = Image.fromarray(out)
    d = ImageDraw.Draw(res)
    # Crisp "<< REWIND" indicator in top-left corner
    draw_card(d, (W // 2 - 138, V2_POV_Y - 32, W // 2 + 138, V2_POV_Y + 32), fill=(24, 32, 48), radius=18)
    draw_centered_mixed(d, W // 2, V2_POV_Y, "<< REWIND", fnt(FONT_EN_BOLD, 34), fnt(FONT_JP_BOLD, 34), WHITE)
    return res


def apply_vhs_rewind_smooth(im: Image.Image, p: float) -> Image.Image:
    """One continuous rewind pass (p = 0..1): steady scanlines and colour shift, one tracking band that
    rolls smoothly down the frame, no per-frame random jumps (the owner found those choppy)."""
    arr = np.array(im).astype(np.float32)
    out = arr.copy()
    env = math.sin(math.pi * max(0.0, min(1.0, p)))           # 0 -> 1 -> 0 across the pass
    out[::3] *= 0.80                                             # scanlines
    sh = int(4 + 6 * env)
    out[:, sh:, 0] = arr[:, :-sh, 0]                             # red channel shift
    out[:, :-sh, 2] = arr[:, sh:, 2]                             # blue channel shift the other way
    band_h = 150
    by = int((p * 1.6 % 1.0) * (H + band_h)) - band_h            # band rolls down ~1.6 times per pass
    y0, y1 = max(0, by), min(H, by + band_h)
    if y1 > y0:
        shift = int(26 * env + 10)
        out[y0:y1] = np.roll(out[y0:y1], shift, axis=1)
        out[y0:y1] = out[y0:y1] * 0.75 + 255 * 0.25
    out = out * (0.92 - 0.08 * env)
    res = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(res)
    draw_card(d, (W // 2 - 150, V2_POV_Y - 34, W // 2 + 150, V2_POV_Y + 34), fill=(24, 32, 48), radius=18)
    draw_centered_mixed(d, W // 2, V2_POV_Y, "<< REWIND", fnt(FONT_EN_BOLD, 36), fnt(FONT_JP_BOLD, 36), WHITE)
    return res


def synth_rewind_sweep(dur: float) -> np.ndarray:
    """One continuous tape-rewind sound of exactly `dur` seconds (a single pass, no repeats)."""
    n = int(SR * dur)
    t = np.arange(n) / SR
    pr = t / max(dur, 1e-3)
    freq = 180 + 900 * pr ** 1.4 + 40 * np.sin(2 * math.pi * 11 * t)        # pitch climbs as the tape speeds up
    phase = 2 * math.pi * np.cumsum(freq) / SR
    tone = 0.55 * np.sign(np.sin(phase)) * 0.5 + 0.35 * np.sin(phase * 2)
    rng = np.random.default_rng(7)
    hiss = rng.normal(0, 1, n) * 0.22
    sig = (tone + hiss) * (0.7 + 0.3 * np.sin(2 * math.pi * 23 * t) ** 2)
    fade = np.minimum(1.0, np.minimum(t / 0.08, (dur - t) / 0.12))
    return (sig * np.clip(fade, 0, 1) * 0.42).astype(np.float32)


def render_explanation_frame(ep: dict, active_sub: str | None) -> Image.Image:
    """
    Act 4: Dedicated Japan-Logic style Dark-Grid Explanation Screen!
    - Dark matte grid background (#13171D with subtle #1E242E gridlines)
    - Top Japanese Station-Sign Header (KC XX | Japanese + English | KANJICRACK)
    - Glowing Dot-Matrix LED strip (e.g. COLD vs HOT)
    - Crisp White Visual Kanji Comparison Card in center
    - Bottom Takeaway Bar with green accent stripe
    """
    im = Image.new("RGB", (W, H), (19, 23, 29))
    d = ImageDraw.Draw(im)

    # Subtle dark gridlines
    grid_c = (28, 34, 43)
    for x in range(0, W, 54):
        d.line([(x, 0), (x, H)], fill=grid_c, width=2)
    for y in range(0, H, 54):
        d.line([(0, y), (W, y)], fill=grid_c, width=2)

    k1, k2 = ep["kanji_pair"][0], ep["kanji_pair"][1]
    ep_code = f"KC{ep['day']:02d}"

    # 1. Japanese Station-Sign Header Card (y = 220..365)
    draw_card(d, (86, 220, W - 86, 365), fill=(249, 247, 242), radius=20)
    # Green bottom accent stripe on header card
    d.rounded_rectangle([86, 346, W - 86, 365], radius=6, fill=(22, 163, 74))
    # Green station badge on left
    draw_card(d, (112, 242, 228, 330), fill=(249, 247, 242), radius=16, border=(22, 163, 74), bw=6)
    draw_centered_mixed(d, 170, 286, ep_code, fnt(FONT_EN_BOLD, 34), fnt(FONT_JP_BOLD, 34), INK)
    # Center title (JP + EN)
    d.text((254, 246), f"{k1['kanji']}・{k2['kanji']}", font=fnt(FONT_JP_BOLD, 44), fill=INK)
    d.text((254, 302), ep["location"]["venue"].upper()[:28], font=fnt(FONT_EN_BOLD, 22), fill=(90, 102, 120))
    # Right brand mark
    d.text((W - 295, 256), "KANJI CRACK", font=fnt(FONT_EN_BOLD, 24), fill=(65, 76, 92))
    d.text((W - 295, 290), "カンジ・クラック", font=fnt(FONT_JP_BOLD, 22), fill=(110, 122, 140))

    # 2. Glowing LED Dot-Matrix Strip (y = 398..505)
    draw_card(d, (86, 398, W - 86, 505), fill=(26, 31, 38), radius=18, border=(50, 58, 70), bw=3)
    led_txt = f"{k1['meaning']}   vs   {k2['meaning']}"
    draw_centered_mixed(d, W // 2, 452, led_txt, fnt(FONT_EN_BOLD, 48), fnt(FONT_JP_BOLD, 48), (245, 190, 66))

    # 3. Location Pill (y = 532..598)
    draw_card(d, (300, 532, W - 300, 598), fill=(249, 247, 242), radius=33)
    draw_centered_mixed(d, W // 2, 565, "日本 JAPAN GUIDE", fnt(FONT_EN_BOLD, 30), fnt(FONT_JP_BOLD, 30), INK)

    # 4. Center White Visual Kanji Breakdown Card (y = 635..1230)
    draw_card(d, (86, 635, W - 86, 1230), fill=(249, 247, 242), radius=28, border=(46, 54, 66), bw=5)

    # Vertical divider inside card
    d.line([(W // 2, 680), (W // 2, 1185)], fill=(215, 212, 204), width=4)

    # Left Kanji Column (k1)
    lx = 86 + (W - 172) // 4
    draw_card(d, (lx - 155, 670, lx + 155, 732), fill=(44, 74, 130), radius=16)
    draw_centered_mixed(d, lx, 701, k1["meaning"], fnt(FONT_EN_BOLD, 32), fnt(FONT_JP_BOLD, 32), WHITE)
    draw_centered_mixed(d, lx, 865, k1["kanji"], fnt(FONT_EN_BOLD, 165), fnt(FONT_JP_BOLD, 165), INK)
    draw_centered_mixed(d, lx, 1005, f"{k1['kana']} ({k1['romaji']})", fnt(FONT_EN_BOLD, 32), fnt(FONT_JP_BOLD, 32), (44, 74, 130))
    m1_lines = wrap_mixed_lines(d, k1["mnemonic"], fnt(FONT_EN_BOLD, 25), fnt(FONT_JP_BOLD, 25), max_w=380, stroke=0)
    for idx, ln in enumerate(m1_lines[:3]):
        draw_centered_mixed(d, lx, 1072 + idx * 36, ln, fnt(FONT_EN_BOLD, 25), fnt(FONT_JP_BOLD, 25), (72, 82, 98))

    # Right Kanji Column (k2)
    rx = 86 + 3 * (W - 172) // 4
    draw_card(d, (rx - 155, 670, rx + 155, 732), fill=(181, 64, 54), radius=16)
    draw_centered_mixed(d, rx, 701, k2["meaning"], fnt(FONT_EN_BOLD, 32), fnt(FONT_JP_BOLD, 32), WHITE)
    draw_centered_mixed(d, rx, 865, k2["kanji"], fnt(FONT_EN_BOLD, 165), fnt(FONT_JP_BOLD, 165), INK)
    draw_centered_mixed(d, rx, 1005, f"{k2['kana']} ({k2['romaji']})", fnt(FONT_EN_BOLD, 32), fnt(FONT_JP_BOLD, 32), (181, 64, 54))
    m2_lines = wrap_mixed_lines(d, k2["mnemonic"], fnt(FONT_EN_BOLD, 25), fnt(FONT_JP_BOLD, 25), max_w=380, stroke=0)
    for idx, ln in enumerate(m2_lines[:3]):
        draw_centered_mixed(d, rx, 1072 + idx * 36, ln, fnt(FONT_EN_BOLD, 25), fnt(FONT_JP_BOLD, 25), (72, 82, 98))

    # 5. Active Subtitle Pill (y = 1320..1450)
    if active_sub:
        sub_lines = wrap_mixed_lines(d, active_sub, fnt(FONT_EN_BOLD, 38), fnt(FONT_JP_BOLD, 38), max_w=860, stroke=0)
        box_h = 34 + len(sub_lines) * 50
        y0 = 1390 - box_h // 2
        draw_card(d, (100, y0, W - 100, y0 + box_h), fill=(28, 33, 41), radius=20)
        for idx, ln in enumerate(sub_lines):
            draw_centered_mixed(d, W // 2, y0 + 40 + idx * 50, ln, fnt(FONT_EN_BOLD, 38), fnt(FONT_JP_BOLD, 38), WHITE)

    # 6. Bottom Takeaway Source Bar (y = 1515..1645)
    draw_card(d, (86, 1515, W - 86, 1645), fill=(249, 247, 242), radius=18)
    d.rounded_rectangle([86, 1515, 110, 1645], radius=6, fill=(22, 163, 74))
    d.text((134, 1536), "QUICK RULE  •  JAPAN TRAVEL KANJI", font=fnt(FONT_EN_BOLD, 22), fill=(110, 120, 134))
    rule_txt = f"{k1['kanji']} ({k1['romaji']}) = {k1['meaning']}   |   {k2['kanji']} ({k2['romaji']}) = {k2['meaning']}"
    draw_centered_mixed(d, W // 2 + 12, 1602, rule_txt, fnt(FONT_EN_BOLD, 25), fnt(FONT_JP_BOLD, 25), INK)

    return im


def save_wav(path: Path, sig: np.ndarray):
    sig = np.clip(sig, -1.0, 1.0)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes((sig * 32767.0).astype(np.int16).tobytes())


def ensure_pov_foley(sfx_dir: Path):
    sfx_dir.mkdir(parents=True, exist_ok=True)

    # Stamp thud ("WRONG WAY!" / "RIGHT WAY!")
    stamp_p = sfx_dir / "stamp_slam.wav"
    if not stamp_p.exists():
        dur = 0.22
        t = np.linspace(0, dur, int(SR * dur), False)
        sig = np.sin(2 * math.pi * (150 * np.exp(-t * 22) + 48) * t) * np.exp(-t * 16)
        save_wav(stamp_p, sig * 0.90)

    # VHS Tape Rewind ("BZZ-ZIIIP!")
    rew_p = sfx_dir / "vhs_rewind.wav"
    if not rew_p.exists():
        dur = 0.72
        t = np.linspace(0, dur, int(SR * dur), False)
        freq = 320.0 + 1450.0 * (t / dur) + 180.0 * np.sin(2 * math.pi * 28 * t)
        chirp = np.sin(2 * math.pi * np.cumsum(freq) / SR) * 0.45
        noise = np.random.default_rng(77).normal(0, 1, len(t)) * 0.16
        env = np.minimum(1.0, t / 0.04) * np.minimum(1.0, (dur - t) / 0.06)
        save_wav(rew_p, (chirp + noise) * env * 0.72)

    # Vending machine clunk / cold drop
    clunk_p = sfx_dir / "vending_clunk.wav"
    if not clunk_p.exists():
        dur = 0.34
        t = np.linspace(0, dur, int(SR * dur), False)
        hit1 = np.sin(2 * math.pi * 190 * t) * np.exp(-t * 28)
        hit2 = np.sin(2 * math.pi * 115 * np.maximum(0, t - 0.12)) * np.exp(-np.maximum(0, t - 0.12) * 20) * (t >= 0.12)
        save_wav(clunk_p, (hit1 * 0.7 + hit2 * 0.85) * 0.82)

    # Crisp happy ding
    ding_p = sfx_dir / "happy_ding.wav"
    if not ding_p.exists():
        notes = [(880.0, 0.18), (1174.66, 0.36)]
        segs = []
        for freq, dur in notes:
            t = np.linspace(0, dur, int(SR * dur), False)
            env = np.minimum(1.0, t / 0.008) * np.exp(-t * 7.5)
            segs.append((0.75 * np.sin(2 * math.pi * freq * t) + 0.25 * np.sin(2 * math.pi * freq * 2 * t)) * env)
        save_wav(ding_p, np.concatenate(segs) * 0.65)

    # Supermarket self-checkout scanner beep + gentle error double-beep
    scan_p = sfx_dir / "scanner_beep.wav"
    if not scan_p.exists():
        notes = [(1850.0, 0.09), (0.0, 0.05), (920.0, 0.14), (0.0, 0.04), (920.0, 0.16)]
        segs = []
        for freq, dur in notes:
            t = np.linspace(0, dur, int(SR * dur), False)
            if freq <= 0:
                segs.append(np.zeros_like(t))
            else:
                env = np.minimum(1.0, t / 0.005) * np.minimum(1.0, (dur - t) / 0.015)
                segs.append(np.sin(2 * math.pi * freq * t) * env * 0.55)
        save_wav(scan_p, np.concatenate(segs))

    # Keep earlier SFX too
    thud_p = sfx_dir / "door_thud.wav"
    if not thud_p.exists():
        dur = 0.26
        t = np.linspace(0, dur, int(SR * dur), False)
        sig = np.sin(2 * math.pi * (120 * np.exp(-t * 14) + 45) * t) * np.exp(-t * 18)
        save_wav(thud_p, sig * 0.85)


def synth_upbeat_bgm(total_dur: float) -> np.ndarray:
    n_total = int(total_dur * SR)
    bgm = np.zeros(n_total, dtype=np.float32)
    step = 60.0 / 118.0 / 2.0
    melody = [523.25, 659.25, 783.99, 659.25, 880.00, 783.99, 659.25, 587.33,
              523.25, 659.25, 783.99, 880.00, 783.99, 659.25, 587.33, 523.25]
    bass = [261.63, 220.00, 174.61, 196.00]
    for i in range(int(total_dur / step) + 1):
        i0 = int(i * step * SR)
        if i0 >= n_total:
            break
        f = melody[i % len(melody)]
        dur = min(step * 1.4, (n_total - i0) / SR)
        n = int(dur * SR)
        t = np.linspace(0, dur, n, False)
        env = np.minimum(1.0, t / 0.008) * np.exp(-t * 9.5)
        bgm[i0:i0 + n] += (0.75 * np.sin(2 * math.pi * f * t) + 0.2 * np.sin(2 * math.pi * f * 2 * t)) * env * 0.32
        if i % 4 == 0:
            bf = bass[(i // 4) % len(bass)]
            bdur = min(step * 3.8, (n_total - i0) / SR)
            bn = int(bdur * SR)
            bt = np.linspace(0, bdur, bn, False)
            benv = np.minimum(1.0, bt / 0.03) * np.exp(-bt * 2.5)
            bgm[i0:i0 + bn] += np.sin(2 * math.pi * bf * bt) * benv * 0.25
    fade_n = min(int(0.6 * SR), n_total)
    bgm[-fade_n:] *= np.linspace(1.0, 0.0, fade_n)
    return bgm


def detect_gpu_encoder() -> tuple[str, list[str]]:
    candidates = [
        ("h264_nvenc", ["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "19"]),
        ("h264_amf", ["-c:v", "h264_amf", "-quality", "quality"]),
        ("h264_qsv", ["-c:v", "h264_qsv", "-global_quality", "20"]),
    ]
    for enc, args in candidates:
        try:
            r = subprocess.run(
                ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=128x128:d=0.1",
                 *args, "-f", "null", "-"],
                capture_output=True, timeout=6
            )
            if r.returncode == 0:
                return enc, args
        except Exception:
            pass
    return "libx264", ["-c:v", "libx264", "-preset", "medium", "-crf", "19"]


async def _gen_tts(text, voice, rate, out_mp3):
    comm = edge_tts.Communicate(text, voice=voice, rate=rate)
    await comm.save(str(out_mp3))


JP_RUN = re.compile(r"([\u3040-\u30ff\u3005\u4e00-\u9fff\uff01-\uff0f]+)")
NARRATOR_JP_VOICE = "ja-JP-NanamiNeural"


def jp_reading(seg: str, ep: dict) -> str:
    """Known kana reading for a Japanese run (kanji_pair kana, then voice.tts_readings)."""
    pairs = sorted(ep.get("kanji_pair", []), key=lambda k: -len(k["kanji"]))
    for k in pairs:
        seg = seg.replace(k["kanji"], k["kana"])
    for src, kana in sorted(ep["voice"].get("tts_readings", {}).items(), key=lambda kv: -len(kv[0])):
        seg = seg.replace(src, kana)
    return seg


def _read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wf:
        return np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32767.0


def _trim(sig: np.ndarray, thr: float = 0.012, pad_s: float = 0.03) -> np.ndarray:
    idx = np.where(np.abs(sig) > thr)[0]
    if len(idx) == 0:
        return sig[:0]
    pad = int(pad_s * SR)
    return sig[max(0, idx[0] - pad): idx[-1] + pad]


def synth_narration(line: str, ep: dict, narrator: str, rate: str, out_wav: Path) -> float:
    """Narrator line with every Japanese run spoken by a native ja-JP voice.

    The English multilingual voice gives bare CJK text (even kana inside an
    English sentence) Chinese readings, so Japanese runs are synthesized
    separately and spliced in. Subtitles keep the original text.
    """
    parts = [p for p in JP_RUN.split(line) if p.strip()]
    if len(parts) == 1 and not JP_RUN.fullmatch(parts[0]):
        return synth_voice(line, narrator, rate, out_wav)
    pieces = []
    for i, part in enumerate(parts):
        is_jp = bool(JP_RUN.fullmatch(part))
        if not is_jp and not any(c.isalnum() for c in part):
            continue
        seg_wav = out_wav.with_name(f"{out_wav.stem}_p{i}.wav")
        if is_jp:
            synth_voice(jp_reading(part, ep), NARRATOR_JP_VOICE, "+6%", seg_wav)
        else:
            synth_voice(part.strip(), narrator, rate, seg_wav)
        sig = _trim(_read_wav(seg_wav))
        if len(sig):
            rms = float(np.sqrt(np.mean(sig ** 2))) or 1.0
            pieces.append(sig * (0.11 / rms))
    gap = np.zeros(int(0.07 * SR), dtype=np.float32)
    lead = np.zeros(int(0.05 * SR), dtype=np.float32)
    out = [lead]
    for k, sig in enumerate(pieces):
        if k:
            out.append(gap)
        out.append(sig)
    out.append(lead)
    full = np.clip(np.concatenate(out), -0.98, 0.98)
    save_wav(out_wav, full)
    return len(full) / SR


# Voice policy (owner decision 2026-12-21): Microsoft voices (Nanami / Keita / Ava) through edge-tts are the
# main voices: free, natural. If edge-tts fails (offline, blocked) we fall back to the local GPU engines in
# gpu_tts.py (VOICEVOX for ja-JP, Piper for English). Any non-Microsoft voice name goes straight to gpu_tts.
def _is_ms_voice(voice):
    return isinstance(voice, str) and voice.endswith("Neural")


async def _edge_words(text, voice, rate, out_mp3):
    comm = edge_tts.Communicate(text, voice=voice, rate=rate, boundary="WordBoundary")
    words = []
    with open(out_mp3, "wb") as f:
        async for ch in comm.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                words.append((ch["offset"] / 1e7, ch["duration"] / 1e7, ch["text"]))
    return words


def _edge_to_wav(text, voice, rate, out_wav: Path):
    mp3 = out_wav.with_suffix(".mp3")
    words = asyncio.run(_edge_words(text, voice, rate, mp3))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(mp3), "-ar", str(SR), "-ac", "1", str(out_wav)], check=True)
    with wave.open(str(out_wav), "rb") as wf:
        pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32767.0
        loud = np.nonzero(np.abs(pcm) > 0.02)[0]
        dur = (loud[-1] + 1) / wf.getframerate() if len(loud) else wf.getnframes() / wf.getframerate()
    return dur, words


def synth_voice(text, voice, rate, out_wav: Path):
    if _is_ms_voice(voice):
        try:
            return _edge_to_wav(text, voice, rate, out_wav)[0]
        except Exception as e:
            print(f"    WARN edge-tts failed ({e}); falling back to local GPU voice")
    return synth_gpu_voice(text, voice, rate, out_wav)


def map_ep3_scene_time(t: float, tl: dict, total_dur: float) -> float:
    """Exact 10K-view Ep 03 continuous 1-shot time remapping onto [0..21s]."""
    src = [0.0, tl["mistake"], tl["breakdown"], tl["fix"], tl["end"], total_dur]
    dst = [0.0, 3.4,           7.0,             12.8,      16.8,      21.0]
    if t <= src[0]:
        return dst[0]
    for i in range(len(src) - 1):
        if t <= src[i + 1]:
            span = max(1e-5, src[i + 1] - src[i])
            return dst[i] + (t - src[i]) / span * (dst[i + 1] - dst[i])
    return dst[-1]


def composite_ep3_overlays(frames_dir: Path, out_dir: Path, total_frames: int, ep: dict, tl: dict, sub_events: list, theme: str = "japan_logic"):
    """Exact 10K-view Ep 03 continuous 1-shot overlay composer (zero dark-screen cut!)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    k1, k2 = ep["kanji_pair"][0], ep["kanji_pair"][1]
    hook_txt = ep["story_beats"]["hook_en"]
    npc_jp = ep["story_beats"]["npc_line"]["jp"]
    npc_rom = ep["story_beats"]["npc_line"]["romaji"]
    is_jl = (theme == "japan_logic")

    c_pill_bg = (24, 32, 48) if is_jl else (15, 23, 42)
    c_pill_border = None if is_jl else YELLOW
    c_pill_bw = 0 if is_jl else 4
    c_err = (181, 64, 54) if is_jl else RED
    c_ok = (61, 138, 108) if is_jl else GREEN
    c_sky = (44, 74, 130) if is_jl else SKY
    c_card_bg = (249, 246, 238) if is_jl else WHITE
    c_bubble_border = (30, 36, 48) if is_jl else GREEN
    c_sub_accent = (248, 224, 142) if is_jl else YELLOW

    fe_pill = fnt(FONT_EN_BOLD, 32)
    fj_pill = fnt(FONT_JP_BOLD, 32)
    fe_sub = fnt(FONT_EN_BOLD, 46)
    fj_sub = fnt(FONT_JP_BOLD, 46)
    # Slightly compact Kanji size for 2-character compounds (e.g. 無料 / 有料) so they fit cleanly in cards!
    kanji_sz = 104 if max(len(k1["kanji"]), len(k2["kanji"])) >= 2 else 118
    fj_big = fnt(FONT_JP_BOLD, kanji_sz)
    fe_lbl = fnt(FONT_EN_BOLD, 36)
    fj_lbl = fnt(FONT_JP_BOLD, 32)

    t_mistake = tl["mistake"]
    t_break = tl["breakdown"]
    t_fix = tl["fix"]
    t_npc = tl["npc"]
    t_end = tl["end"]

    for i in range(total_frames):
        t = i / FPS
        im = Image.open(frames_dir / f"f_{i:05d}.png").convert("RGB")
        draw = ImageDraw.Draw(im)

        # Compact top status pill (exact Ep 03 layout!)
        if t < t_mistake:
            draw_card(draw, (76, 82, W - 76, 152), fill=c_pill_bg, radius=24 if is_jl else 35, border=c_pill_border, bw=c_pill_bw, shadow=0 if is_jl else 6)
            draw_centered_mixed(draw, W // 2, 117, hook_txt, fe_pill, fj_pill, WHITE)
        elif t < t_break:
            draw_card(draw, (170, 82, W - 170, 152), fill=c_err, radius=24 if is_jl else 35, border=WHITE if not is_jl else c_bubble_border, bw=4, shadow=0 if is_jl else 6)
            draw_centered_mixed(draw, W // 2, 117, "WAIT! CHECK THE KANJI!", fe_pill, fj_pill, WHITE)
        elif t < t_fix:
            draw_card(draw, (150, 82, W - 150, 152), fill=c_pill_bg, radius=24 if is_jl else 35, border=None if is_jl else SKY, bw=0 if is_jl else 4, shadow=0 if is_jl else 6)
            draw_centered_mixed(draw, W // 2, 117, "1-SECOND KANJI TRICK", fe_pill, fj_pill, WHITE if is_jl else YELLOW)
        elif t < t_end:
            draw_card(draw, (120, 82, W - 120, 152), fill=c_ok, radius=24 if is_jl else 35, border=c_bubble_border if is_jl else WHITE, bw=4, shadow=0 if is_jl else 6)
            draw_centered_mixed(draw, W // 2, 117, f"{k1['kanji']} ({k1['romaji']})  vs  {k2['kanji']} ({k2['romaji']})", fe_pill, fj_pill, WHITE)
        else:
            draw_card(draw, (140, 82, W - 140, 152), fill=c_pill_bg, radius=24 if is_jl else 35, border=c_pill_border, bw=c_pill_bw, shadow=0 if is_jl else 6)
            draw_centered_mixed(draw, W // 2, 117, "SAVE THIS FOR JAPAN!", fe_pill, fj_pill, WHITE if is_jl else YELLOW)

        show_cards = (t_break <= t < t_fix) or (t >= t_end)
        show_npc = (t_npc <= t < t_end)

        active_sub = None
        for s0, s1, txt in sub_events:
            if s0 <= t <= s1:
                active_sub = txt
                break

        if active_sub and not show_npc:
            sub_lines = wrap_mixed_lines(draw, active_sub, fe_sub, fj_sub, max_w=930, stroke=6)
            base_y = 1190 if show_cards else 1480
            line_h = 62
            start_y = base_y - (len(sub_lines) - 1) * line_h // 2
            for idx, ln in enumerate(sub_lines):
                draw_centered_mixed(
                    draw, W // 2, start_y + idx * line_h, ln,
                    fe_sub, fj_sub, c_sub_accent if (t >= t_break and t < t_fix) else WHITE,
                    stroke=7, sfill=c_pill_bg
                )

        if show_cards:
            cy0, cy1 = 1330, 1660
            draw_card(draw, (56, cy0, 520, cy1), fill=c_card_bg, radius=28, border=c_sky, bw=5, shadow=6 if is_jl else 12)
            draw_centered_mixed(draw, 288, cy0 + 96, k1["kanji"], fe_lbl, fj_big, c_pill_bg)
            draw_centered_mixed(draw, 288, cy0 + 210, f"{k1['kana']} ({k1['romaji']})", fe_lbl, fj_lbl, c_sky)
            draw_centered_mixed(draw, 288, cy0 + 275, k1["meaning"], fe_lbl, fj_lbl, c_pill_bg)

            draw_card(draw, (560, cy0, W - 56, cy1), fill=c_card_bg, radius=28, border=c_err, bw=5, shadow=6 if is_jl else 12)
            draw_centered_mixed(draw, 792, cy0 + 96, k2["kanji"], fe_lbl, fj_big, c_pill_bg)
            draw_centered_mixed(draw, 792, cy0 + 210, f"{k2['kana']} ({k2['romaji']})", fe_lbl, fj_lbl, c_err)
            draw_centered_mixed(draw, 792, cy0 + 275, k2["meaning"], fe_lbl, fj_lbl, c_pill_bg)

        t_ws = tl.get("wrong_stamp")
        if t_ws is not None and t_ws <= t < t_break:
            p = min(1.0, (t - t_ws) / 0.14)
            paste_tilted_stamp(im, "WRONG WAY", c_err, angle=7.5, cy=1265, scale=1.18 - 0.18 * p)
            draw = ImageDraw.Draw(im)
        t_rs = tl.get("right_stamp")
        if t_rs is not None and t >= t_rs:
            p = min(1.0, (t - t_rs) / 0.14)
            paste_tilted_stamp(im, "RIGHT WAY", c_ok, angle=-6.5, cy=300, scale=0.98 - 0.14 * p)
            draw = ImageDraw.Draw(im)

        if show_npc:
            draw_card(draw, (110, 1465, W - 110, 1625), fill=c_card_bg, radius=32, border=c_bubble_border, bw=5, shadow=4 if is_jl else 10)
            draw_centered_mixed(draw, W // 2, 1518, npc_jp, fe_sub, fj_sub, c_pill_bg)
            draw_centered_mixed(draw, W // 2, 1580, f"({npc_rom})", fe_pill, fj_pill, c_sky if is_jl else GREEN)

        im.save(out_dir / f"c_{i:05d}.png")


def map_4act_scene_time(t: float, tl: dict) -> float:
    """
    Maps 4-Act viral timeline onto the 3D scene's canonical [0..21s]:
      Act 1 (0 -> t_rewind_start):       3D plays forward 0.0 -> 6.8s (approach + wrong action!)
      Act 2 (t_rewind_start -> t_fix):   3D REWINDS BACKWARD 6.8s -> 2.8s (fast VHS glitch rewind!)
      Act 3 (t_fix -> t_explain):        3D plays forward 12.8s -> 20.5s (correct action + happy NPC!)
    """
    if t < tl["rewind_start"]:
        return (t / max(1e-5, tl["rewind_start"])) * 6.8
    if t < tl["right_banner_end"]:
        p = (t - tl["rewind_start"]) / max(1e-5, tl["right_banner_end"] - tl["rewind_start"])
        rp = min(1.0, p / 0.65)
        return 6.8 - rp * 4.2
    p = (t - tl["right_banner_end"]) / max(1e-5, tl["explain_start"] - tl["right_banner_end"])
    return 12.8 + min(1.0, p) * 7.8


def render_three_frames(scene_html: Path, n_3d_frames: int, frames_dir: Path, tl: dict, theme: str, time_mapper):
    frames_dir.mkdir(parents=True, exist_ok=True)

    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(scene_html.parent), **kwargs)

        def log_message(self, format, *args):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    url = f"http://127.0.0.1:{port}/{scene_html.name}?theme={theme}"
    on_win = sys.platform == "win32"
    if not on_win and not shutil.which("nvidia-smi"):
        launch_args = ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"]
        print("  -> Headless CPU mode (SwiftShader WebGL)")
    else:
        launch_args = ["--ignore-gpu-blocklist", "--enable-webgl"]
        print("  -> Local Dedicated GPU Hardware WebGL ENABLED!")

    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(headless=True, channel="chrome", args=launch_args)
        except Exception:
            browser = p.chromium.launch(headless=True, args=launch_args)

        page = browser.new_page(viewport={"width": W, "height": H})
        page.goto(url, wait_until="domcontentloaded")
        page.wait_for_function("window.__READY === true", timeout=30000)

        for i in range(n_3d_frames):
            t_real = i / FPS
            t_scene = time_mapper(t_real)
            page.evaluate(f"window.renderAt({t_scene:.4f})")
            page.screenshot(path=str(frames_dir / f"f_{i:05d}.png"))
            if i % 60 == 0 or i == n_3d_frames - 1:
                pct = int((i + 1) * 100 / n_3d_frames)
                print(f"    3D GPU frame {i+1}/{n_3d_frames} ({pct}%)")

        browser.close()
    srv.shutdown()


# ======================================================================
# FORMAT V2 — "Wrong -> Rewind -> Right way" (~45s, no narrator)
# Scene HTML owns the whole real-time timeline via renderAt(t) (identity
# time map). The JSON "v2" block drives overlays, NPC voices and SFX.
# ======================================================================
def ensure_v2_sfx(sfx_dir: Path):
    rng = np.random.default_rng(2024)
    step_p = sfx_dir / "wood_step.wav"
    if not step_p.exists():
        dur = 0.16
        t = np.linspace(0, dur, int(SR * dur), False)
        knock = np.sin(2 * math.pi * 210 * t) * np.exp(-t * 38) + np.sin(2 * math.pi * 430 * t) * np.exp(-t * 60) * 0.4
        noise = rng.normal(0, 1, len(t)) * np.exp(-t * 70) * 0.25
        save_wav(step_p, (knock + noise) * 0.55)
    gasp_p = sfx_dir / "crowd_gasp.wav"
    if not gasp_p.exists():
        dur = 0.9
        t = np.linspace(0, dur, int(SR * dur), False)
        noise = rng.normal(0, 1, len(t))
        # crude band-pass: difference of two moving averages
        a = np.convolve(noise, np.ones(6) / 6, mode="same")
        b = np.convolve(noise, np.ones(40) / 40, mode="same")
        breath = (a - b)
        env = np.minimum(1.0, t / 0.06) * np.exp(-np.maximum(0, t - 0.12) * 4.5)
        tone = np.sin(2 * math.pi * (520 + 140 * t) * t) * 0.18
        save_wav(gasp_p, (breath * 1.6 + tone) * env * 0.6)
    place_p = sfx_dir / "shoe_place.wav"
    if not place_p.exists():
        dur = 0.3
        t = np.linspace(0, dur, int(SR * dur), False)
        hit = np.sin(2 * math.pi * 160 * t) * np.exp(-t * 30)
        hit2 = np.sin(2 * math.pi * 180 * np.maximum(0, t - 0.11)) * np.exp(-np.maximum(0, t - 0.11) * 30) * (t >= 0.11)
        save_wav(place_p, (hit + hit2 * 0.9) * 0.6)


def draw_v2_bubble(im: Image.Image, jp: str, en: str, appear: float, cx: int = None, cy: int = None, tail: str = "up", max_w: int = None):
    """White speech card in the lower third: big JP line + smaller EN line."""
    d = ImageDraw.Draw(im)
    s1, s2 = 58, 38
    while True:
        fj, fe = fnt(FONT_JP_BOLD, s1), fnt(FONT_EN_BOLD, s1)
        fj2, fe2 = fnt(FONT_JP_BOLD, s2), fnt(FONT_EN_BOLD, s2)
        w1 = measure_mixed(d, jp, fe, fj)[0]
        w2 = measure_mixed(d, en, fe2, fj2)[0]
        if max(w1, w2) + 90 <= (max_w or V2_MAX_W) or s1 <= 36:
            break
        s1, s2 = s1 - 2, s2 - 1
    bw = min(max_w or V2_MAX_W, max(w1, w2) + 90)
    s = 0.86 + 0.14 * min(1.0, appear / 0.16)
    bw_s, bh_s = int(bw * s), int(200 * s)
    cx = W // 2 if cx is None else int(min(SAFE_RIGHT - bw // 2, max(60 + bw // 2, cx)))
    cy = V2_BUBBLE_Y if cy is None else int(cy)
    x0, y0 = cx - bw_s // 2, cy - bh_s // 2
    draw_card(d, (x0, y0, x0 + bw_s, y0 + bh_s), fill=(252, 250, 244), radius=34, border=INK, bw=6, shadow=6)
    if tail == "down":  # bubble sits above the speaker's head
        yb = y0 + bh_s
        d.polygon([(cx - 26, yb - 3), (cx + 26, yb - 3), (cx, yb + 34)], fill=INK)
        d.polygon([(cx - 17, yb - 8), (cx + 17, yb - 8), (cx, yb + 22)], fill=(252, 250, 244))
    elif tail == "up":  # tail pointing up toward the speaker
        d.polygon([(cx - 26, y0 + 3), (cx + 26, y0 + 3), (cx, y0 - 34)], fill=INK)
        d.polygon([(cx - 17, y0 + 8), (cx + 17, y0 + 8), (cx, y0 - 22)], fill=(252, 250, 244))
    if s > 0.97:
        draw_centered_mixed(d, cx, cy - 34, jp, fe, fj, INK)
        draw_centered_mixed(d, cx, cy + 48, en, fe2, fj2, (58, 92, 140))


def draw_v2_callout(im: Image.Image, text: str, appear: float, cy: int = V2_CALLOUT_Y):
    d = ImageDraw.Draw(im)
    size = 50
    while True:
        fj, fe = fnt(FONT_JP_BOLD, size), fnt(FONT_EN_BOLD, size)
        w = measure_mixed(d, text, fe, fj)[0] + 90
        if w <= V2_MAX_W or size <= 28:
            break
        size -= 2
    s = 0.8 + 0.2 * min(1.0, appear / 0.16)
    w_s, h_s = int(w * s), int(104 * s)
    cx = W // 2
    draw_card(d, (cx - w_s // 2, cy - h_s // 2, cx + w_s // 2, cy + h_s // 2), fill=YELLOW, radius=28, border=INK, bw=6, shadow=6)
    if s > 0.97:
        draw_centered_mixed(d, cx, cy, text, fe, fj, INK)


# ---------------- Format V3: KANJI BREAKDOWN explainer, word-by-word narration, hanko end card ----------------
NAVY = (20, 33, 61)
CREAM = (246, 239, 226)
HANKO = (200, 16, 46)
OK_GREEN = (46, 158, 91)
NG_RED = (214, 40, 40)


def synth_voice_words(text, voice, rate, out_wav: Path):
    if _is_ms_voice(voice):
        try:
            return _edge_to_wav(text, voice, rate, out_wav)
        except Exception as e:
            print(f"    WARN edge-tts failed ({e}); falling back to local GPU voice")
    return synth_gpu_voice_words(text, voice, rate, out_wav)


def _ease(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def _pop(x):
    """0..1 -> overshoot scale for pop-in."""
    x = max(0.0, min(1.0, x))
    return 1 + 0.12 * math.sin(x * math.pi) if x < 1 else 1.0


def draw_v3_bg(im, color=NAVY):
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, H], fill=color)
    # faint washi dot grid
    for y in range(40, H, 56):
        for x in range(40, W, 56):
            d.ellipse([x - 2, y - 2, x + 2, y + 2], fill=tuple(min(255, c + 14) for c in color))
    return d


def draw_v3_header(d, ex):
    """Ticket-stub header: red tag + topic title + subtitle + brand."""
    y0, y1 = 300, 420
    draw_card(d, (90, y0, W - 120, y1), fill=CREAM, radius=18, border=None, shadow=0)
    for y in range(y0 + 12, y1 - 8, 16):
        d.ellipse([268, y, 276, y + 8], fill=NAVY)
    d.rounded_rectangle([112, y0 + 18, 250, y1 - 18], radius=12, fill=HANKO)
    draw_centered_mixed(d, 181, (y0 + y1) // 2, ex["tag"], fnt(FONT_EN_BOLD, 44), fnt(FONT_JP_BOLD, 44), WHITE)
    title_txt = ex["word"]
    fe_t = fnt(FONT_EN_BOLD, 44 if len(title_txt) > 8 else 52)
    fj_t = fnt(FONT_JP_BOLD, 44 if len(title_txt) > 8 else 52)
    d.text((300, y0 + 18), title_txt, font=fj_t if any(is_jp(c) for c in title_txt) else fe_t, fill=NAVY)
    d.text((302, y0 + 78), ex["romaji"].upper(), font=fnt(FONT_EN_BOLD, 24), fill=(90, 102, 120))
    brand = ex.get("brand", "KANJI CRACK")
    brand_sub = ex.get("brand_sub", "カンジ・クラック")
    d.text((W - 340, y0 + 30), brand, font=fnt(FONT_EN_BOLD, 25), fill=HANKO)
    d.text((W - 340, y0 + 66), brand_sub, font=fnt(FONT_JP_BOLD, 22), fill=(110, 122, 140))


def draw_v3_slide(im, d, sl, ts):
    kind = sl["type"]
    if kind == "split":
        word, parts = sl["word"], sl["parts"]
        a = _ease(ts / 0.35)
        sp = _ease((ts - 1.0) / 0.5)  # split starts after 1s
        size = int(250 * (0.85 + 0.15 * a))
        if sp <= 0:
            draw_centered_mixed(d, W // 2, 690, word, fnt(FONT_EN_BOLD, size), fnt(FONT_JP_BOLD, size), CREAM)
        else:
            n = len(parts)
            for k, pt in enumerate(parts):
                tx = W // 2 + (k - (n - 1) / 2) * 470 * sp
                ksz = {1: 230, 2: 170}.get(len(pt["k"]), 128)  # 3+ kana/kanji must not touch the "+"
                draw_centered_mixed(d, int(tx), 660, pt["k"], fnt(FONT_EN_BOLD, ksz), fnt(FONT_JP_BOLD, ksz),
                                    (255, 214, 16) if k == sl.get("hi", -1) else CREAM)
                la = _ease((ts - 1.3 - 0.35 * k) / 0.3)
                if la > 0:
                    lw = 330
                    draw_card(d, (int(tx) - lw // 2, 815, int(tx) + lw // 2, 965), fill=CREAM, radius=22, border=None, shadow=0)
                    draw_centered_mixed(d, int(tx), 857, pt["m"], fnt(FONT_EN_BOLD, 46), fnt(FONT_JP_BOLD, 46), NAVY)
                    draw_centered_mixed(d, int(tx), 922, pt["r"], fnt(FONT_EN_BOLD, 30), fnt(FONT_JP_BOLD, 30), (90, 102, 120))
            if len(parts) > 1:
                pa = _ease((ts - 2.2) / 0.3)
                if pa > 0:
                    draw_centered_mixed(d, W // 2, 660, "+", fnt(FONT_EN_BOLD, 110), fnt(FONT_JP_BOLD, 110), (255, 214, 16))
            if sl.get("result"):
                ra = _ease((ts - 2.6) / 0.3)
                if ra > 0:
                    draw_card(d, (150, 1010, W - 150, 1110), fill=(255, 214, 16), radius=26, border=None, shadow=0)
                    draw_centered_mixed(d, W // 2, 1060, sl["result"], fnt(FONT_EN_BOLD, 46), fnt(FONT_JP_BOLD, 46), NAVY)
    elif kind == "check":
        for k, side in enumerate(["ok", "ng"]):
            c = sl[side]
            a = _ease((ts - 0.45 * k) / 0.3)
            if a <= 0:
                continue
            x0 = 110 + k * 440
            x1 = x0 + 410
            y0 = int(520 + (1 - a) * 60)
            col = OK_GREEN if side == "ok" else NG_RED
            draw_card(d, (x0, y0, x1, y0 + 560), fill=CREAM, radius=28, border=col, bw=10, shadow=0)
            cxk = (x0 + x1) // 2
            d.ellipse([cxk - 62, y0 + 40, cxk + 62, y0 + 164], fill=col)
            if side == "ok":
                d.line([(cxk - 32, y0 + 104), (cxk - 8, y0 + 130), (cxk + 36, y0 + 78)], fill=WHITE, width=16, joint="curve")
            else:
                d.line([(cxk - 30, y0 + 72), (cxk + 30, y0 + 132)], fill=WHITE, width=16)
                d.line([(cxk + 30, y0 + 72), (cxk - 30, y0 + 132)], fill=WHITE, width=16)
            jsz = 92 if len(c["jp"]) <= 3 else 64
            draw_centered_mixed(d, cxk, y0 + 250, c["jp"], fnt(FONT_EN_BOLD, jsz), fnt(FONT_JP_BOLD, jsz), NAVY)
            lines = c["en"].split("\n")
            for li, ln in enumerate(lines):
                draw_centered_mixed(d, cxk, y0 + 370 + li * 56, ln, fnt(FONT_EN_BOLD, 40), fnt(FONT_JP_BOLD, 40), col)
    elif kind == "family":
        draw_centered_mixed(d, W // 2, 520, sl["title"], fnt(FONT_EN_BOLD, 44), fnt(FONT_JP_BOLD, 44), (255, 214, 16))
        for k, (kj, rj, en) in enumerate(sl["items"]):
            a = _ease((ts - 0.35 * k) / 0.3)
            if a <= 0:
                continue
            y = 640 + k * 170
            x0 = int(130 + (1 - a) * 80)
            draw_card(d, (x0, y - 70, x0 + 820, y + 70), fill=CREAM, radius=24, border=None, shadow=0)
            d.text((x0 + 36, y - 52), kj, font=fnt(FONT_JP_BOLD, 84), fill=NAVY)
            # highlight the shared kanji in hanko red
            hk = sl["k"]
            idx = kj.find(hk)
            if idx >= 0:
                pre = d.textlength(kj[:idx], font=fnt(FONT_JP_BOLD, 84))
                d.text((x0 + 36 + pre, y - 52), hk, font=fnt(FONT_JP_BOLD, 84), fill=HANKO)
            d.text((x0 + 420, y - 44), en, font=fnt(FONT_EN_BOLD, 40), fill=NAVY)
            d.text((x0 + 420, y + 6), rj, font=fnt(FONT_EN_BOLD, 30), fill=(90, 102, 120))
    elif kind == "compare":
        if sl.get("title"):
            draw_centered_mixed(d, W // 2, 485, sl["title"], fnt(FONT_EN_BOLD, 42), fnt(FONT_JP_BOLD, 42), (255, 214, 16))
        for k, side in enumerate(["left", "right"]):
            c = sl[side]
            a = _ease((ts - 0.35 * k) / 0.3)
            if a <= 0:
                continue
            x0 = 96 + k * 452
            x1 = x0 + 424
            y0 = int(535 + (1 - a) * 55)
            col = OK_GREEN if c.get("tone", "ok") == "ok" else NG_RED
            draw_card(d, (x0, y0, x1, y0 + 505), fill=CREAM, radius=26, border=col, bw=10, shadow=0)
            cxk = (x0 + x1) // 2
            d.rounded_rectangle([x0 + 28, y0 + 26, x1 - 28, y0 + 106], radius=16, fill=col)
            draw_centered_mixed(d, cxk, y0 + 66, c["badge"], fnt(FONT_EN_BOLD, 36), fnt(FONT_JP_BOLD, 36), WHITE)
            draw_centered_mixed(d, cxk, y0 + 185, c["big"], fnt(FONT_EN_BOLD, 66), fnt(FONT_JP_BOLD, 74), NAVY)
            for li, ln in enumerate(c.get("bullets", [])):
                draw_centered_mixed(d, cxk, y0 + 285 + li * 62, ln, fnt(FONT_EN_BOLD, 32), fnt(FONT_JP_BOLD, 32), (55, 68, 86))
        if sl.get("result"):
            ra = _ease((ts - 1.2) / 0.3)
            if ra > 0:
                draw_card(d, (96, 1075, W - 108, 1165), fill=(255, 214, 16), radius=24, border=None, shadow=0)
                draw_centered_mixed(d, W // 2 - 6, 1120, sl["result"], fnt(FONT_EN_BOLD, 38), fnt(FONT_JP_BOLD, 38), NAVY)
    elif kind == "steps":
        if sl.get("title"):
            draw_centered_mixed(d, W // 2, 485, sl["title"], fnt(FONT_EN_BOLD, 42), fnt(FONT_JP_BOLD, 42), (255, 214, 16))
        for k, item in enumerate(sl["items"]):
            a = _ease((ts - 0.4 * k) / 0.3)
            if a <= 0:
                continue
            y0 = 540 + k * 175
            x0 = int(96 + (1 - a) * 70)
            draw_card(d, (x0, y0, x0 + 868, y0 + 145), fill=CREAM, radius=24, border=None, shadow=0)
            col = OK_GREEN if k == len(sl["items"]) - 1 else HANKO
            d.rounded_rectangle([x0 + 24, y0 + 28, x0 + 122, y0 + 118], radius=16, fill=col)
            draw_centered_mixed(d, x0 + 73, y0 + 73, f"0{k + 1}", fnt(FONT_EN_BOLD, 44), fnt(FONT_JP_BOLD, 44), WHITE)
            d.text((x0 + 150, y0 + 24), item["head"], font=fnt(FONT_EN_BOLD, 38), fill=NAVY)
            d.text((x0 + 150, y0 + 78), item["sub"], font=fnt(FONT_EN_BOLD, 28), fill=(80, 94, 114))
        if sl.get("source"):
            draw_card(d, (96, 1085, W - 116, 1155), fill=(26, 42, 74), radius=18, border=(72, 92, 130), bw=2, shadow=0)
            draw_centered_mixed(d, W // 2 - 10, 1120, f"SOURCE  ·  {sl['source']}", fnt(FONT_EN_BOLD, 26), fnt(FONT_JP_BOLD, 26), (195, 210, 232))


def draw_v3_subtitle(d, words, t_rel, max_w=840, cy=1290):
    """Karaoke subtitle: show the current phrase (<= max_w), spoken words white, upcoming words grey."""
    if not words:
        return
    f = fnt(FONT_EN_BOLD, 52)
    # group words into phrases that fit max_w
    phrases, cur, cw = [], [], 0
    for w in words:
        ww = d.textlength(w[2] + " ", font=f)
        if cur and cw + ww > max_w:
            phrases.append(cur); cur, cw = [], 0
        cur.append(w); cw += ww
    if cur:
        phrases.append(cur)
    ph = phrases[0]
    for p_ in phrases:
        if t_rel >= p_[0][0] - 0.05:
            ph = p_
    total = sum(d.textlength(w[2] + " ", font=f) for w in ph) - d.textlength(" ", font=f)
    x = W // 2 - total / 2
    for w in ph:
        spoken = t_rel >= w[0] - 0.02
        col = WHITE if spoken else (150, 160, 180)
        d.text((x, cy - 30), w[2], font=f, fill=col, stroke_width=5, stroke_fill=(8, 12, 24))
        x += d.textlength(w[2] + " ", font=f)


def draw_v3_end_card(im, ec, ts):
    d = draw_v3_bg(im, CREAM)
    a = _ease(ts / 0.3)
    sz = int(340 * (1.22 - 0.22 * a))
    seal = Image.new("RGBA", (sz + 40, sz + 40), (0, 0, 0, 0))
    sd = ImageDraw.Draw(seal)
    sd.rounded_rectangle([20, 20, sz + 20, sz + 20], radius=int(sz * 0.16), fill=HANKO + (255,))
    sd.rounded_rectangle([20 + sz * 0.07, 20 + sz * 0.07, sz + 20 - sz * 0.07, sz + 20 - sz * 0.07], radius=int(sz * 0.12), outline=CREAM + (255,), width=max(4, sz // 40))
    badge_txt = ec.get("badge", ec.get("kanji", "15"))
    bsz = int(sz * (0.62 if len(badge_txt) <= 1 else (0.44 if len(badge_txt) == 2 else 0.30)))
    draw_centered_mixed(sd, (sz + 40) // 2, (sz + 40) // 2, badge_txt, fnt(FONT_EN_BOLD, bsz), fnt(FONT_JP_BOLD, bsz), CREAM + (255,))
    seal = seal.rotate(-8, resample=Image.BICUBIC, expand=True)
    im.paste(seal, (W // 2 - seal.width // 2, 640 - seal.height // 2), seal)
    d = ImageDraw.Draw(im)
    brand = ec.get("brand", "KANJI CRACK")
    sub = ec.get("sub", "collect all 30 kanji seals")
    draw_centered_mixed(d, W // 2, 380, brand, fnt(FONT_EN_BOLD, 62), fnt(FONT_JP_BOLD, 62), NAVY)
    draw_centered_mixed(d, W // 2, 900, f"No. {ec['no']}  ·  {ec['meaning']}", fnt(FONT_EN_BOLD, 46), fnt(FONT_JP_BOLD, 46), NAVY)
    draw_centered_mixed(d, W // 2, 975, sub, fnt(FONT_EN_BOLD, 36), fnt(FONT_JP_BOLD, 36), (90, 102, 120))
    b = _ease((ts - 0.5) / 0.3)
    if b > 0:
        cta = ec["cta"]
        f1, f2 = fnt(FONT_EN_BOLD, 52), fnt(FONT_JP_BOLD, 52)
        cw = measure_mixed(d, cta, f1, f2)[0] + 100
        draw_card(d, (W // 2 - cw // 2, 1090, W // 2 + cw // 2, 1200), fill=NAVY, radius=55, border=None, shadow=0)
        draw_centered_mixed(d, W // 2, 1145, cta, f1, f2, WHITE)


def render_v2(ep: dict, scene_html: Path, out_dir: Path, sfx_dir: Path, enc_name: str, enc_args: list, theme: str):
    v2 = ep["v2"]
    total_dur = float(v2["duration"])
    total_frames = int(math.ceil(total_dur * FPS))
    rw0, rw1 = v2["rewind"]
    # "reverse": the rewind really plays the cold open backwards (scene time rw0 -> 0) in one smooth pass
    reverse_rw = v2.get("rewind_mode") == "reverse"
    ensure_v2_sfx(sfx_dir)

    with tempfile.TemporaryDirectory(prefix=f"kc_{ep['id']}_") as tmp_str:
        tmp = Path(tmp_str)
        print("1/4 Generating native Japanese NPC voices (no narrator, Format V2)...")
        bubbles = []
        voice_end = 0.0
        for k, b in enumerate(v2["bubbles"]):
            b = dict(b)
            if b.get("voice"):
                wp = tmp / f"npc_{k}.wav"
                d = synth_voice(b.get("tts", b["jp"]), b["voice"], b.get("rate", "+0%"), wp)
                b["wav"], b["dur"] = wp, d
                # edge-tts pads 0.3-1.3s of silence after the speech: fit the bubble to the audible part
                with wave.open(str(wp), "rb") as wf:
                    pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32767.0
                    loud = np.nonzero(np.abs(pcm) > 0.02)[0]
                    if len(loud):
                        d = min(d, (loud[-1] + 1) / wf.getframerate())
                v_end = b["t0"] + 0.12 + d
                b["v_end"] = v_end
                voice_end = max(voice_end, v_end)
                if b["t1"] < v_end + 0.25:
                    print(f"    note: bubble {k} extended {b['t1']:.2f}s -> {v_end + 0.25:.2f}s to fit voice")
                    b["t1"] = v_end + 0.25
            bubbles.append(b)
        # a bubble never stays up under the next one (same y band)
        for k in range(len(bubbles) - 1):
            nxt = bubbles[k + 1]["t0"] - 0.02
            if bubbles[k]["t1"] > nxt:
                if bubbles[k].get("v_end", 0) > bubbles[k + 1]["t0"] + 0.12:
                    print(f"    WARN bubble {k} voice runs into bubble {k + 1}: re-space the timings")
                bubbles[k]["t1"] = nxt
        narr = []
        for k, nline in enumerate(v2.get("narration", [])):
            wp = tmp / f"narr_{k}.wav"
            dur, words = synth_voice_words(nline["text"], nline.get("voice", "en-US-AvaMultilingualNeural"), nline.get("rate", "+0%"), wp)
            narr.append({**nline, "wav": wp, "dur": dur, "words": words})
            voice_end = max(voice_end, nline["t0"] + dur)
            if k + 1 < len(v2["narration"]) and nline["t0"] + dur > v2["narration"][k + 1]["t0"] - 0.1:
                print(f"    WARN narration {k} ({dur:.2f}s) runs into narration {k + 1}: re-space the timings")
            print(f"    narration {k}: {nline['t0']:.2f}s + {dur:.2f}s")
        speech_end = voice_end
        assert total_dur >= speech_end + 0.35, f"v2 duration {total_dur}s too short for last voice ending {speech_end:.2f}s"

        print("2/4 Mixing NPC voices + Foley + BGM...")
        bgm = synth_upbeat_bgm(total_dur) * 0.085
        # music stops on the record scratch, comes back after the rewind
        n = len(bgm)
        tt = np.arange(n) / SR
        stop0 = v2.get("music_stop", 0.35)
        gate = np.ones(n, dtype=np.float32)
        gate[(tt >= stop0) & (tt < rw1)] = 0.0
        ramp = (tt >= rw1) & (tt < rw1 + 0.5)
        gate[ramp] = (tt[ramp] - rw1) / 0.5
        ex = v2.get("explainer")
        if ex:  # music ducks under the narrated explainer
            duck = (tt >= ex["t0"]) & (tt < ex["t1"])
            gate[duck] *= 0.45
        audio = (bgm * gate).astype(np.float32)

        def place(path: Path, start_s: float, gain: float = 1.0):
            if not path.exists():
                print(f"    WARN missing sfx {path.name}")
                return
            with wave.open(str(path), "rb") as wf:
                raw = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32767.0
            i0 = int(start_s * SR)
            i1 = min(len(audio), i0 + len(raw))
            if i1 > i0:
                audio[i0:i1] += raw[: i1 - i0] * gain

        for b in bubbles:
            if b.get("wav"):
                place(b["wav"], b["t0"] + 0.12, 0.98)
        for nl in narr:
            place(nl["wav"], nl["t0"], 1.0)
        for s in v2.get("sfx", []):
            place(sfx_dir / f"{s['name']}.wav", s["t"], s.get("gain", 0.7))
        if "wrong_stamp" in v2:
            place(sfx_dir / "stamp_slam.wav", v2["wrong_stamp"], 0.85)
        if reverse_rw:   # ONE continuous rewind sound for the whole pass
            sw = synth_rewind_sweep(rw1 - rw0)
            i0 = int(rw0 * SR); i1 = min(len(audio), i0 + len(sw))
            audio[i0:i1] += sw[: i1 - i0]
        else:
            place(sfx_dir / "vhs_rewind.wav", rw0, 0.75)
            place(sfx_dir / "vhs_rewind.wav", rw0 + 0.7, 0.6)
        if "right_stamp" in v2:
            place(sfx_dir / "stamp_slam.wav", v2["right_stamp"], 0.75)
            place(sfx_dir / "happy_ding.wav", v2["right_stamp"] + 0.06, 0.55)
        mix_wav = tmp / "mix.wav"
        save_wav(mix_wav, audio)

        print(f"3/4 Rendering {total_frames} Style 3 3D frames on GPU ({total_dur:.1f}s)...")
        raw_dir, comp_dir = tmp / "raw", tmp / "comp"
        comp_dir.mkdir(parents=True, exist_ok=True)
        def _tmap(t):
            if reverse_rw and rw0 <= t < rw1:
                return rw0 * (1.0 - (t - rw0) / (rw1 - rw0))
            return t
        render_three_frames(scene_html, total_frames, raw_dir, {}, theme=theme, time_mapper=_tmap)

        label = v2["pov_label"]
        pill_size = 38
        while True:
            fe_pill, fj_pill = fnt(FONT_EN_BOLD, pill_size), fnt(FONT_JP_BOLD, pill_size)
            _probe = ImageDraw.Draw(Image.new("RGB", (8, 8)))
            if measure_mixed(_probe, label, fe_pill, fj_pill)[0] + 70 <= V2_MAX_W or pill_size <= 28:
                break
            pill_size -= 2
        for i in range(total_frames):
            t = i / FPS
            im = Image.open(raw_dir / f"f_{i:05d}.png").convert("RGB")
            if rw0 <= t < rw1:
                im = apply_vhs_rewind_smooth(im, (t - rw0) / (rw1 - rw0)) if reverse_rw else apply_vhs_rewind_glitch(im, i)
                im.save(comp_dir / f"c_{i:05d}.png")
                continue
            ec = v2.get("end_card")
            if ec and ec["t0"] <= t < ec.get("t1", total_dur + 1):
                draw_v3_end_card(im, ec, t - ec["t0"])
                im.save(comp_dir / f"c_{i:05d}.png")
                continue
            if ex and ex["t0"] <= t < ex["t1"]:
                d = draw_v3_bg(im)
                draw_v3_header(d, ex)
                for sl in ex["slides"]:
                    if sl["t0"] <= t < sl["t1"]:
                        draw_v3_slide(im, d, sl, t - sl["t0"])
                for nl in narr:
                    if nl["t0"] <= t < nl["t0"] + nl["dur"] + 0.25:
                        draw_v3_subtitle(d, nl["words"], t - nl["t0"])
                im.save(comp_dir / f"c_{i:05d}.png")
                continue
            d = ImageDraw.Draw(im)
            lw = measure_mixed(d, label, fe_pill, fj_pill)[0] + 70
            draw_card(d, (W // 2 - lw // 2, V2_POV_Y - 39, W // 2 + lw // 2, V2_POV_Y + 39), fill=INK, radius=24)
            draw_centered_mixed(d, W // 2, V2_POV_Y, label, fe_pill, fj_pill, WHITE)
            for c in v2.get("callouts", []):
                if c["t0"] <= t < c["t1"]:
                    draw_v2_callout(im, c["text"], t - c["t0"], c.get("y", V2_CALLOUT_Y))
            if "wrong_stamp" in v2 and v2["wrong_stamp"] <= t < rw0:
                p = min(1.0, (t - v2["wrong_stamp"]) / 0.14)
                ws = v2.get("wrong_stamp_scale", 1.0)
                paste_tilted_stamp(im, "WRONG WAY", RED, angle=7.5, cy=v2.get("wrong_stamp_y", V2_WRONG_STAMP_Y), scale=ws * (1.18 - 0.18 * p), cx=v2.get("wrong_stamp_x"))
            if "right_stamp" in v2 and v2["right_stamp"] <= t < v2.get("right_stamp_end", total_dur + 1):
                p = min(1.0, (t - v2["right_stamp"]) / 0.14)
                rs = v2.get("right_stamp_scale", 1.0)
                paste_tilted_stamp(im, "RIGHT WAY", GREEN, angle=-6.5, cy=v2.get("right_stamp_y", V2_RIGHT_STAMP_Y), scale=rs * (0.98 - 0.14 * p), cx=v2.get("right_stamp_x"))
            for b in bubbles:
                if b["t0"] <= t < b["t1"]:
                    # a bubble that opens the video is shown fully on frame 0 (it is the cover)
                    draw_v2_bubble(im, b["jp"], b["en"], t - b["t0"] if b["t0"] > 0 else 1.0,
                                   cx=b.get("cx"), cy=b.get("cy"), tail=b.get("tail", "up"), max_w=b.get("max_w"))
            im.save(comp_dir / f"c_{i:05d}.png")

        print(f"4/4 Encoding Full HD MP4 ({enc_name})...")
        out_mp4 = out_dir / f"{ep['output_name']}.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-i", str(comp_dir / "c_%05d.png"),
                        "-i", str(mix_wav), *enc_args, "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                        "-shortest", str(out_mp4)], check=True)
        final_dur = float(subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out_mp4)], text=True).strip())
        assert final_dur >= speech_end + 0.35, f"QA FAILED: {final_dur:.2f}s < {speech_end + 0.35:.2f}s"
        print(f"QA PASSED! SpeechEnd={speech_end:.2f}s | FinalVideo={final_dur:.2f}s (+{final_dur - speech_end:.2f}s clean tail)")
        print(f"DONE! Video saved to: {out_mp4}")
        if VOICEVOX_CREDITS:
            print("CAPTION CREDIT (required): " + " / ".join("VOICEVOX:" + c for c in sorted(VOICEVOX_CREDITS)))


def main():
    for _s in (sys.stdout, sys.stderr):   # kanji in titles must not crash a cp1252 console / redirected log
        try:
            _s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    args = sys.argv[1:]
    theme = "japan_logic"
    if "--theme" in args:
        idx = args.index("--theme")
        theme = args[idx + 1]
        args = args[:idx] + args[idx + 2:]

    fmt_override = None
    if "--format" in args:
        idx = args.index("--format")
        fmt_override = args[idx + 1]
        args = args[:idx] + args[idx + 2:]

    if len(args) < 1:
        print("Usage: python render_pov3d.py scripts/ep06_free_paid.json [--theme japan_logic|vivid] [--format ep3|4act|v2]")
        sys.exit(1)

    root = Path(__file__).resolve().parent
    ep_path = Path(args[0])
    if not ep_path.is_absolute():
        ep_path = root / ep_path
    ep = json.loads(ep_path.read_text(encoding="utf-8"))
    fmt = fmt_override or ep.get("render_format", "ep3")
    if fmt == "v3":  # V3 = V2 renderer + explainer / narration / end card keys
        fmt = "v2"

    scene_html = root / ep["scene_html"]
    if not scene_html.exists():
        print(f"ERROR: 3D scene file not built yet: {scene_html}")
        sys.exit(2)

    out_dir = root / "output"
    out_dir.mkdir(exist_ok=True)
    sfx_dir = root / "assets" / "sfx"
    ensure_all_sfx(str(sfx_dir))
    ensure_pov_foley(sfx_dir)

    enc_name, enc_args = detect_gpu_encoder()
    print(f"=== KanjiCrack 3D POV Renderer ({ep['id'].upper()}: {ep['title']}) ===")
    print(f"    Resolution: {W}x{H} @ {FPS}fps | Encoder: {enc_name} | Theme: {theme} | Format: {fmt}")

    if fmt == "v2":
        render_v2(ep, scene_html, out_dir, sfx_dir, enc_name, enc_args, theme)
        return

    with tempfile.TemporaryDirectory(prefix=f"kc_{ep['id']}_") as tmp_str:
        tmp = Path(tmp_str)
        v_cfg = ep["voice"]
        narrator = v_cfg.get("narrator_voice", "en-US-AvaMultilingualNeural")
        npc_voice = v_cfg.get("npc_voice", "ja-JP-NanamiNeural")
        lines = v_cfg["narration_lines"]

        print("1/4 Generating snappy bilingual EN+JP neural voices (+14% Reels pace)...")
        durs = []
        wavs = []
        for idx, line in enumerate(lines):
            wp = tmp / f"v_{idx}.wav"
            d = synth_narration(line, ep, narrator, "+14%", wp)
            durs.append(d)
            wavs.append(wp)
        npc_wav = tmp / "v_npc.wav"
        npc_dur = synth_voice(v_cfg["npc_jp_line"], npc_voice, "+4%", npc_wav)

        raw_dir = tmp / "raw_frames"
        comp_dir = tmp / "comp_frames"
        comp_dir.mkdir(parents=True, exist_ok=True)
        mix_wav = tmp / "mix.wav"

        def make_placer(audio_buf):
            def place_wav(path: Path, start_s: float, gain: float = 1.0):
                if not path.exists():
                    return
                with wave.open(str(path), "rb") as wf:
                    raw = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32767.0
                i0 = int(start_s * SR)
                i1 = min(len(audio_buf), i0 + len(raw))
                if i1 > i0:
                    audio_buf[i0:i1] += raw[: i1 - i0] * gain
            return place_wav

        if fmt == "ep3":
            # ------------------------------------------------------------------
            # EXACT 10K-VIEW EP 03 CONTINUOUS 1-SHOT 3D POV TIMELINE (~16-20s)
            # ------------------------------------------------------------------
            t0 = 0.20
            t_mistake = max(1.65, t0 + durs[0] * 0.62)
            t_break = t0 + durs[0] + 0.24
            t_fix = t_break + durs[1] + 0.22
            t_npc = t_fix + durs[2] + 0.16
            t_end = t_npc + npc_dur + 0.18
            speech_end = t_end + durs[3]
            total_dur = speech_end + 0.60
            total_frames = int(math.ceil(total_dur * FPS))

            tl = {"mistake": t_mistake, "breakdown": t_break, "fix": t_fix, "npc": t_npc, "end": t_end}
            # WRONG / RIGHT stamps: wrong lands just after the mistake starts, right when the fix action completes
            tl["wrong_stamp"] = t_mistake + 0.30
            tl["right_stamp"] = t_fix + (t_end - t_fix) * 0.62
            sub_events = [
                (t0, t0 + durs[0] + 0.10, lines[0]),
                (t_break, t_break + durs[1] + 0.10, lines[1]),
                (t_fix, t_fix + durs[2] + 0.10, lines[2]),
                (t_end, speech_end + 0.35, lines[3]),
            ]
            print(f"    Ep03 Continuous Pace -> SpeechEnd={speech_end:.2f}s | Video={total_dur:.2f}s ({total_frames} frames)")

            print("2/4 Mixing bilingual dialogue + Foley + upbeat Japanese BGM...")
            audio = synth_upbeat_bgm(total_dur) * 0.11
            place_wav = make_placer(audio)

            sfx_list = ep.get("sfx", [])
            if "scanner_beep" in sfx_list:
                mistake_sfx = sfx_dir / "scanner_beep.wav"
            elif "gate_error_beep" in sfx_list:
                mistake_sfx = sfx_dir / "gate_error_beep.wav"
            elif "record_scratch" in sfx_list:
                mistake_sfx = sfx_dir / "record_scratch.wav"
            else:
                mistake_sfx = sfx_dir / "door_thud.wav"

            if "cash_chime" in sfx_list:
                success_sfx = sfx_dir / "happy_ding.wav"
            elif "ic_card_ping" in sfx_list:
                success_sfx = sfx_dir / "ic_card_ping.wav"
            elif "water_chime" in sfx_list:
                success_sfx = sfx_dir / "water_chime.wav"
            else:
                success_sfx = sfx_dir / "konbini_chime.wav"

            place_wav(wavs[0], t0, 1.0)
            place_wav(mistake_sfx, t_mistake, 0.78)
            place_wav(sfx_dir / "stamp_slam.wav", tl["wrong_stamp"], 0.80)
            place_wav(sfx_dir / "stamp_slam.wav", tl["right_stamp"], 0.70)
            place_wav(wavs[1], t_break, 1.0)
            place_wav(wavs[2], t_fix, 1.0)
            place_wav(success_sfx, t_fix + 0.55, 0.62)
            place_wav(npc_wav, t_npc, 0.96)
            place_wav(wavs[3], t_end, 1.0)
            save_wav(mix_wav, audio)

            print("3/4 Rendering continuous Style 3 3D frames via Three.js...")
            render_three_frames(
                scene_html, total_frames, raw_dir, tl, theme=theme,
                time_mapper=lambda t_real: map_ep3_scene_time(t_real, tl, total_dur),
            )
            composite_ep3_overlays(raw_dir, comp_dir, total_frames, ep, tl, sub_events, theme=theme)
        else:
            # ------------------------------------------------------------------
            # 4-ACT VIRAL TIMELINE (Optional --format 4act)
            # ------------------------------------------------------------------
            t0 = 0.16
            t_wrong_stamp = t0 + durs[0] * 0.66
            t_rewind_start = t0 + durs[0] + 0.30
            t_rewind_end = t_rewind_start + 0.55
            t_right_banner_end = t_rewind_end + 0.45
            t_act3_voice = t_right_banner_end + 0.06
            t_npc = t_act3_voice + durs[2] + 0.12
            t_right_stamp = t_npc + npc_dur * 0.45
            t_explain_start = t_npc + npc_dur + 0.38
            speech_end = t_explain_start + 0.06 + durs[1]
            total_dur = speech_end + 0.55
            total_frames = int(math.ceil(total_dur * FPS))
            n_3d_frames = int(math.ceil(t_explain_start * FPS))

            tl = {
                "wrong_stamp": t_wrong_stamp,
                "rewind_start": t_rewind_start,
                "rewind_end": t_rewind_end,
                "right_banner_end": t_right_banner_end,
                "npc": t_npc,
                "right_stamp": t_right_stamp,
                "explain_start": t_explain_start,
            }
            sub_events = [
                (t0, t_rewind_start - 0.05, lines[0]),
                (t_act3_voice, t_npc - 0.05, lines[2]),
                (t_explain_start, speech_end + 0.35, lines[1]),
            ]
            print(f"    4-Act Pace: Mistake(0-{t_rewind_start:.1f}s) -> Rewind({t_rewind_start:.1f}-{t_rewind_end:.1f}s) -> RightWay({t_right_banner_end:.1f}-{t_explain_start:.1f}s) -> Explain({t_explain_start:.1f}-{total_dur:.1f}s)")

            print("2/4 Mixing bilingual dialogue + Stamp/Rewind Foley + Japanese BGM...")
            audio = synth_upbeat_bgm(total_dur) * 0.10
            place_wav = make_placer(audio)

            wrong_sfx = "vending_clunk.wav" if ep["id"] == "ep04" else "door_thud.wav"
            place_wav(wavs[0], t0, 1.0)
            place_wav(sfx_dir / wrong_sfx, t_wrong_stamp - 0.22, 0.78)
            place_wav(sfx_dir / "stamp_slam.wav", t_wrong_stamp, 0.85)
            place_wav(sfx_dir / "vhs_rewind.wav", t_rewind_start, 0.75)
            place_wav(sfx_dir / "happy_ding.wav", t_rewind_end, 0.55)
            place_wav(wavs[2], t_act3_voice, 1.0)
            place_wav(npc_wav, t_npc, 0.96)
            place_wav(sfx_dir / "stamp_slam.wav", t_right_stamp, 0.72)
            place_wav(sfx_dir / "happy_ding.wav", t_right_stamp + 0.05, 0.58)
            place_wav(wavs[1], t_explain_start + 0.06, 1.0)
            save_wav(mix_wav, audio)

            print("3/4 Rendering Style 3 3D frames + VHS Rewind + Explanation Track...")
            render_three_frames(
                scene_html, n_3d_frames, raw_dir, tl, theme=theme,
                time_mapper=lambda t_real: map_4act_scene_time(t_real, tl),
            )

            hook_txt = ep["story_beats"]["hook_en"]
            npc_jp = ep["story_beats"]["npc_line"]["jp"]
            npc_rom = ep["story_beats"]["npc_line"]["romaji"]
            npc_vi_en = ep["story_beats"]["npc_line"].get("en", npc_rom)

            fe_pill = fnt(FONT_EN_BOLD, 34)
            fj_pill = fnt(FONT_JP_BOLD, 34)
            fe_sub = fnt(FONT_EN_BOLD, 44)
            fj_sub = fnt(FONT_JP_BOLD, 44)

            for i in range(total_frames):
                t = i / FPS
                active_sub = None
                for s0, s1, txt in sub_events:
                    if s0 <= t <= s1:
                        active_sub = txt
                        break

                if t >= t_explain_start:
                    im = render_explanation_frame(ep, active_sub)
                    im.save(comp_dir / f"c_{i:05d}.png")
                    continue

                im = Image.open(raw_dir / f"f_{min(i, n_3d_frames - 1):05d}.png").convert("RGB")

                if t_rewind_start <= t < t_rewind_end:
                    im = apply_vhs_rewind_glitch(im, i)
                    im.save(comp_dir / f"c_{i:05d}.png")
                    continue

                draw = ImageDraw.Draw(im)

                if t < t_rewind_start:
                    draw_card(draw, (76, 185, W - 76, 258), fill=INK, radius=22)
                    draw_centered_mixed(draw, W // 2, 221, hook_txt, fe_pill, fj_pill, WHITE)

                if t_wrong_stamp <= t < t_rewind_start:
                    p = min(1.0, (t - t_wrong_stamp) / 0.14)
                    sc = 1.18 - 0.18 * p
                    paste_tilted_stamp(im, "WRONG WAY", RED, angle=7.5, cy=880, scale=sc)
                    draw = ImageDraw.Draw(im)

                if t_rewind_end <= t < t_right_banner_end:
                    draw_card(draw, (86, 860, W - 86, 1025), fill=GREEN, radius=26, border=INK, bw=8)
                    draw_centered_mixed(draw, W // 2, 942, "THE RIGHT WAY", fnt(FONT_EN_BOLD, 82), fnt(FONT_JP_BOLD, 82), WHITE)

                if t >= t_right_stamp:
                    p = min(1.0, (t - t_right_stamp) / 0.14)
                    sc = 1.16 - 0.16 * p
                    paste_tilted_stamp(im, "RIGHT WAY", GREEN, angle=7.5, cy=540, scale=sc)
                    draw = ImageDraw.Draw(im)

                if t_npc <= t < t_explain_start:
                    draw_card(draw, (110, 1445, W - 110, 1605), fill=(250, 248, 242), radius=30, border=INK, bw=5)
                    draw_centered_mixed(draw, W // 2, 1498, npc_jp, fnt(FONT_EN_BOLD, 44), fnt(FONT_JP_BOLD, 44), INK)
                    draw_centered_mixed(draw, W // 2, 1560, f"({npc_vi_en})", fnt(FONT_EN_BOLD, 32), fnt(FONT_JP_BOLD, 32), (65, 76, 92))
                elif active_sub and not (t_rewind_end <= t < t_right_banner_end):
                    sub_lines = wrap_mixed_lines(draw, active_sub, fe_sub, fj_sub, max_w=920, stroke=6)
                    line_h = 58
                    start_y = 1490 - (len(sub_lines) - 1) * line_h // 2
                    for idx, ln in enumerate(sub_lines):
                        draw_centered_mixed(draw, W // 2, start_y + idx * line_h, ln, fe_sub, fj_sub, WHITE, stroke=7, sfill=INK)

                im.save(comp_dir / f"c_{i:05d}.png")

        # Encode Full HD MP4 (NO cover PNG)
        print(f"4/4 Encoding Full HD MP4 ({enc_name})...")
        out_mp4 = out_dir / f"{ep['output_name']}.mp4"
        subprocess.run(
            [
                "ffmpeg", "-v", "error", "-y",
                "-framerate", str(FPS),
                "-i", str(comp_dir / "c_%05d.png"),
                "-i", str(mix_wav),
                *enc_args,
                "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k",
                "-shortest",
                str(out_mp4),
            ],
            check=True,
        )

        final_dur = float(
            subprocess.check_output(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out_mp4)],
                text=True,
            ).strip()
        )
        assert final_dur >= speech_end + 0.35, f"QA FAILED: {final_dur:.2f}s < {speech_end + 0.35:.2f}s"
        print(f"QA PASSED! SpeechEnd={speech_end:.2f}s | FinalVideo={final_dur:.2f}s (+{final_dur - speech_end:.2f}s clean tail)")
        print(f"DONE! Video saved to: {out_mp4}")
        if VOICEVOX_CREDITS:
            print("CAPTION CREDIT (required): " + " / ".join("VOICEVOX:" + c for c in sorted(VOICEVOX_CREDITS)))


if __name__ == "__main__":
    main()
