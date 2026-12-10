r"""
KanjiCrack — Portable Local-GPU 3D POV Renderer (Full HD 1080x1920 @ 30fps)
Usage:
    .\.venv\Scripts\python.exe render_pov3d.py scripts/ep03_men_women.json

Upgraded Viral Reels Pacing & Polish:
- Snappy 15-17s pacing (ZERO dead air) with proportional 3D scene timeline remapping
- Bold kinetic subtitles synced to every voice line (catches muted scrollers in 0.5s)
- Subtle cozy Japanese pentatonic marimba BGM underneath dialogue & Foley
- Auto-detects local dedicated GPU: Hardware WebGL + h264_nvenc / h264_amf / h264_qsv / libx264
- Bilingual neural voice: en-US-AvaMultilingualNeural (native EN + inline JP) + ja-JP-NanamiNeural
- Mandatory QA PASSED assertion (FinalVideo >= SpeechEnd + 0.35s); no cover PNG exported
"""
import asyncio
import http.server
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import wave
from pathlib import Path

import edge_tts
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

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
INK = (15, 23, 42)
YELLOW = (255, 214, 16)
RED = (239, 68, 68)
GREEN = (16, 185, 129)
SKY = (2, 132, 199)

_FC = {}


def fnt(path, size):
    k = (path, int(size))
    if k not in _FC:
        _FC[k] = ImageFont.truetype(path, int(size))
    return _FC[k]


def is_jp(ch):
    c = ord(ch)
    return 0x3040 <= c <= 0x30FF or 0x4E00 <= c <= 0x9FFF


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
    tw, mh = 0, 0
    for s, jp in runs:
        bb = draw.textbbox((0, 0), s, font=fj if jp else fe, stroke_width=stroke)
        tw += bb[2] - bb[0]
        mh = max(mh, bb[3] - bb[1])
    x = cx - tw // 2
    y = cy - mh // 2 - 4
    for s, jp in runs:
        f = fj if jp else fe
        bb = draw.textbbox((0, 0), s, font=f, stroke_width=stroke)
        if stroke > 0:
            # 2-pass broadcast rendering: outline first, then clean solid fill on top (zero internal stroke artifacts!)
            draw.text((x, y), s, font=f, fill=sfill, stroke_width=stroke, stroke_fill=sfill)
        draw.text((x, y), s, font=f, fill=fill)
        x += bb[2] - bb[0]


def wrap_mixed_lines(draw, text, fe, fj, max_w=920, stroke=5):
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


def draw_card(draw, xy, fill=WHITE, radius=28, border=None, bw=0, shadow=10):
    x0, y0, x1, y1 = [int(v) for v in xy]
    if shadow > 0:
        draw.rounded_rectangle([x0 + 5, y0 + shadow, x1 + 5, y1 + shadow], radius=radius, fill=(10, 15, 28))
    draw.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=fill, outline=border if bw else None, width=bw)


def save_wav(path: Path, sig: np.ndarray):
    sig = np.clip(sig, -1.0, 1.0)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes((sig * 32767.0).astype(np.int16).tobytes())


def ensure_pov_foley(sfx_dir: Path):
    sfx_dir.mkdir(parents=True, exist_ok=True)
    # Cheerful Japanese shop chime
    chime_p = sfx_dir / "konbini_chime.wav"
    if not chime_p.exists():
        notes = [(740, 0.22), (587.3, 0.22), (440, 0.22), (587.3, 0.22), (659.3, 0.36)]
        segs = []
        for freq, dur in notes:
            t = np.linspace(0, dur, int(SR * dur), False)
            env = np.minimum(1.0, t / 0.012) * np.exp(-t * 5.2)
            tone = (0.7 * np.sin(2 * math.pi * freq * t) + 0.25 * np.sin(2 * math.pi * freq * 2 * t)) * env
            segs.append(tone)
        save_wav(chime_p, np.concatenate(segs) * 0.65)

    # Crisp alert/thud
    thud_p = sfx_dir / "door_thud.wav"
    if not thud_p.exists():
        dur = 0.26
        t = np.linspace(0, dur, int(SR * dur), False)
        sig = np.sin(2 * math.pi * (120 * np.exp(-t * 14) + 45) * t) * np.exp(-t * 18)
        rattle = np.random.default_rng(42).normal(0, 1, len(t)) * np.exp(-t * 25) * 0.22
        save_wav(thud_p, (sig * 0.8 + rattle) * 0.85)

    # Tokyo Metro ticket gate error double-beep ("BEEP-BEEP!")
    err_p = sfx_dir / "gate_error_beep.wav"
    if not err_p.exists():
        segs = []
        for _ in range(2):
            dur = 0.13
            t = np.linspace(0, dur, int(SR * dur), False)
            tone = (0.65 * np.sin(2 * math.pi * 620 * t) + 0.35 * np.sin(2 * math.pi * 930 * t)) * np.exp(-t * 6.0)
            segs.append(tone)
            segs.append(np.zeros(int(SR * 0.05)))
        save_wav(err_p, np.concatenate(segs) * 0.72)

    # Iconic Japanese IC card (Suica/Pasmo) happy "PI-PI!" ping
    ic_p = sfx_dir / "ic_card_ping.wav"
    if not ic_p.exists():
        segs = []
        for freq in [1760.0, 2349.3]:
            dur = 0.08
            t = np.linspace(0, dur, int(SR * dur), False)
            env = np.minimum(1.0, t / 0.006) * np.exp(-t * 18.0)
            segs.append(np.sin(2 * math.pi * freq * t) * env)
            segs.append(np.zeros(int(SR * 0.02)))
        save_wav(ic_p, np.concatenate(segs) * 0.68)

    # Comic halt / record scratch alert
    scr_p = sfx_dir / "record_scratch.wav"
    if not scr_p.exists():
        dur = 0.28
        t = np.linspace(0, dur, int(SR * dur), False)
        freq = 920.0 * np.exp(-t * 6.5) + 180.0
        sig = np.sin(2 * math.pi * np.cumsum(freq) / SR) * np.exp(-t * 5.0)
        save_wav(scr_p, sig * 0.72)

    # Cozy Japanese Onsen zen water-bell chime
    wc_p = sfx_dir / "water_chime.wav"
    if not wc_p.exists():
        notes = [(523.25, 0.24), (659.25, 0.24), (783.99, 0.44)]
        segs = []
        for freq, dur in notes:
            t = np.linspace(0, dur, int(SR * dur), False)
            env = np.minimum(1.0, t / 0.015) * np.exp(-t * 4.5)
            segs.append((0.75 * np.sin(2 * math.pi * freq * t) + 0.2 * np.sin(2 * math.pi * freq * 2 * t)) * env)
        save_wav(wc_p, np.concatenate(segs) * 0.60)


def synth_upbeat_bgm(total_dur: float) -> np.ndarray:
    """Generate a light, cheerful Japanese pentatonic marimba + warm pad BGM bed."""
    n_total = int(total_dur * SR)
    bgm = np.zeros(n_total, dtype=np.float32)
    # 118 BPM eighth-note bouncy Japanese pentatonic groove (C5, D5, E5, G5, A5)
    step = 60.0 / 118.0 / 2.0
    melody = [523.25, 659.25, 783.99, 659.25, 880.00, 783.99, 659.25, 587.33,
              523.25, 659.25, 783.99, 880.00, 783.99, 659.25, 587.33, 523.25]
    bass = [261.63, 220.00, 174.61, 196.00]
    n_steps = int(total_dur / step) + 1
    for i in range(n_steps):
        t0 = i * step
        i0 = int(t0 * SR)
        if i0 >= n_total:
            break
        # Soft marimba pluck
        f = melody[i % len(melody)]
        dur = min(step * 1.4, (n_total - i0) / SR)
        n = int(dur * SR)
        t = np.linspace(0, dur, n, False)
        env = np.minimum(1.0, t / 0.008) * np.exp(-t * 9.5)
        pluck = (0.75 * np.sin(2 * math.pi * f * t) + 0.2 * np.sin(2 * math.pi * f * 2 * t)) * env
        bgm[i0:i0 + n] += pluck * 0.35

        # Gentle warm bass pulse on every 4th step
        if i % 4 == 0:
            bf = bass[(i // 4) % len(bass)]
            bdur = min(step * 3.8, (n_total - i0) / SR)
            bn = int(bdur * SR)
            bt = np.linspace(0, bdur, bn, False)
            benv = np.minimum(1.0, bt / 0.03) * np.exp(-bt * 2.5)
            bgm[i0:i0 + bn] += np.sin(2 * math.pi * bf * bt) * benv * 0.28

    # Smooth fade-out on last 0.6s
    fade_n = min(int(0.6 * SR), n_total)
    bgm[-fade_n:] *= np.linspace(1.0, 0.0, fade_n)
    return bgm


def detect_gpu_encoder() -> tuple[str, list[str]]:
    """Auto-detect the fastest working hardware H.264 encoder on this local machine."""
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


def synth_voice(text, voice, rate, out_wav: Path):
    mp3 = out_wav.with_suffix(".mp3")
    asyncio.run(_gen_tts(text, voice, rate, mp3))
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", str(mp3), "-ar", str(SR), "-ac", "1", str(out_wav)],
        check=True,
    )
    with wave.open(str(out_wav), "rb") as wf:
        return wf.getnframes() / wf.getframerate()


def map_scene_time(t: float, tl: dict, total_dur: float) -> float:
    """
    Proportionally remap fast real-world audio time (15-17s) onto the 3D scene's
    canonical timeline [0 -> 3.4 -> 7.0 -> 12.8 -> 16.8 -> 21.0] so every 3D beat
    stays 100% synced with zero dead air!
    """
    src = [0.0, tl["mistake"], tl["breakdown"], tl["fix"], tl["end"], total_dur]
    dst = [0.0, 3.4,           7.0,             12.8,      16.8,      21.0]
    if t <= src[0]:
        return dst[0]
    for i in range(len(src) - 1):
        if t <= src[i + 1]:
            span = max(1e-5, src[i + 1] - src[i])
            return dst[i] + (t - src[i]) / span * (dst[i + 1] - dst[i])
    return dst[-1]


def render_three_frames(scene_html: Path, total_frames: int, frames_dir: Path, tl: dict, total_dur: float, theme: str = "japan_logic"):
    frames_dir.mkdir(parents=True, exist_ok=True)

    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(scene_html.parent), **kwargs)

        def log_message(self, format, *args):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()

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

        for i in range(total_frames):
            out_p = frames_dir / f"f_{i:05d}.png"
            t_real = i / FPS
            t_scene = map_scene_time(t_real, tl, total_dur)
            page.evaluate(f"window.renderAt({t_scene:.4f})")
            page.screenshot(path=str(out_p))
            if i % 60 == 0 or i == total_frames - 1:
                pct = int((i + 1) * 100 / total_frames)
                print(f"    3D GPU frame {i+1}/{total_frames} ({pct}%)")

        browser.close()
    srv.shutdown()


def composite_overlays(frames_dir: Path, out_dir: Path, total_frames: int, ep: dict, tl: dict, sub_events: list, theme: str = "japan_logic"):
    out_dir.mkdir(parents=True, exist_ok=True)
    k1, k2 = ep["kanji_pair"][0], ep["kanji_pair"][1]
    hook_txt = ep["story_beats"]["hook_en"]
    npc_jp = ep["story_beats"]["npc_line"]["jp"]
    npc_rom = ep["story_beats"]["npc_line"]["romaji"]
    is_jl = (theme == "japan_logic")

    # Theme-calibrated UI colors (Japan Logic = calm matte high-contrast; Vivid = original backup)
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
    fj_big = fnt(FONT_JP_BOLD, 118)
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

        # Compact top status pill (Japan Logic: clean matte dark charcoal pill with crisp white text)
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
            draw_card(draw, (150, 82, W - 150, 152), fill=c_ok, radius=24 if is_jl else 35, border=c_bubble_border if is_jl else WHITE, bw=4, shadow=0 if is_jl else 6)
            draw_centered_mixed(draw, W // 2, 117, f"{k1['kanji']} ({k1['romaji']})  vs  {k2['kanji']} ({k2['romaji']})", fe_pill, fj_pill, WHITE)
        else:
            draw_card(draw, (140, 82, W - 140, 152), fill=c_pill_bg, radius=24 if is_jl else 35, border=c_pill_border, bw=c_pill_bw, shadow=0 if is_jl else 6)
            draw_centered_mixed(draw, W // 2, 117, "SAVE THIS FOR JAPAN!", fe_pill, fj_pill, WHITE if is_jl else YELLOW)

        show_cards = (t_break <= t < t_fix) or (t >= t_end)
        show_npc = (t_npc <= t < t_end)

        # Bold Kinetic Subtitles synced to active narrator line (ZERO overlap with cards/bubbles!)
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

        # Kanji Breakdown Cards (lower third during breakdown & ending recap)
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

        # NPC Japanese Speech Bubble (Japan Logic: crisp white comic bubble with dark charcoal border!)
        if show_npc:
            draw_card(draw, (110, 1465, W - 110, 1625), fill=c_card_bg, radius=32, border=c_bubble_border, bw=5, shadow=4 if is_jl else 10)
            draw_centered_mixed(draw, W // 2, 1518, npc_jp, fe_sub, fj_sub, c_pill_bg)
            draw_centered_mixed(draw, W // 2, 1580, f"({npc_rom})", fe_pill, fj_pill, c_sky if is_jl else GREEN)

        im.save(out_dir / f"c_{i:05d}.png")


def main():
    args = sys.argv[1:]
    theme = "japan_logic"  # Default: calm matte Japan Logic tone; pass --theme vivid to revert to original backup!
    if "--theme" in args:
        idx = args.index("--theme")
        theme = args[idx + 1]
        args = args[:idx] + args[idx + 2:]

    if len(args) < 1:
        print("Usage: python render_pov3d.py scripts/ep03_men_women.json [--theme japan_logic|vivid]")
        sys.exit(1)

    root = Path(__file__).resolve().parent
    ep_path = Path(args[0])
    if not ep_path.is_absolute():
        ep_path = root / ep_path
    ep = json.loads(ep_path.read_text(encoding="utf-8"))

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
    print(f"    Resolution: {W}x{H} @ {FPS}fps | Encoder: {enc_name} | Theme: {theme}")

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
            d = synth_voice(line, narrator, "+14%", wp)
            durs.append(d)
            wavs.append(wp)
        npc_wav = tmp / "v_npc.wav"
        npc_dur = synth_voice(v_cfg["npc_jp_line"], npc_voice, "+4%", npc_wav)

        # Snappy ZERO-dead-air Reels timeline (~15-18s total!)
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
        sub_events = [
            (t0, t0 + durs[0] + 0.10, lines[0]),
            (t_break, t_break + durs[1] + 0.10, lines[1]),
            (t_fix, t_fix + durs[2] + 0.10, lines[2]),
            (t_end, speech_end + 0.35, lines[3]),
        ]
        print(f"    Snappy Reels Pace -> SpeechEnd={speech_end:.2f}s | Video={total_dur:.2f}s ({total_frames} frames)")

        # Mix audio track (Dialogue + Foley + Light Upbeat Japanese BGM!)
        print("2/4 Mixing bilingual dialogue + Foley + upbeat Japanese BGM...")
        audio = synth_upbeat_bgm(total_dur) * 0.11

        def place_wav(path: Path, start_s: float, gain: float = 1.0):
            with wave.open(str(path), "rb") as wf:
                raw = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32767.0
            i0 = int(start_s * SR)
            i1 = min(len(audio), i0 + len(raw))
            if i1 > i0:
                audio[i0:i1] += raw[: i1 - i0] * gain

        sfx_list = ep.get("sfx", [])
        if "gate_error_beep" in sfx_list:
            mistake_sfx = sfx_dir / "gate_error_beep.wav"
        elif "record_scratch" in sfx_list:
            mistake_sfx = sfx_dir / "record_scratch.wav"
        else:
            mistake_sfx = sfx_dir / "door_thud.wav"

        if "ic_card_ping" in sfx_list:
            success_sfx = sfx_dir / "ic_card_ping.wav"
        elif "water_chime" in sfx_list:
            success_sfx = sfx_dir / "water_chime.wav"
        else:
            success_sfx = sfx_dir / "konbini_chime.wav"

        place_wav(wavs[0], t0, 1.0)
        place_wav(mistake_sfx, t_mistake, 0.78)
        place_wav(wavs[1], t_break, 1.0)
        place_wav(wavs[2], t_fix, 1.0)
        place_wav(success_sfx, t_fix + 0.55, 0.62)
        place_wav(npc_wav, t_npc, 0.96)
        place_wav(wavs[3], t_end, 1.0)

        mix_wav = tmp / "mix.wav"
        save_wav(mix_wav, audio)

        # Render 3D frames on local GPU
        print("3/4 Rendering Style 3 3D frames via Three.js...")
        raw_dir = tmp / "raw_frames"
        comp_dir = tmp / "comp_frames"
        render_three_frames(scene_html, total_frames, raw_dir, tl, total_dur, theme=theme)
        composite_overlays(raw_dir, comp_dir, total_frames, ep, tl, sub_events, theme=theme)

        # Encode Full HD MP4 (NO cover PNG exported per owner's preference)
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

        # Mandatory QA assertion
        final_dur = float(
            subprocess.check_output(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out_mp4)],
                text=True,
            ).strip()
        )
        assert final_dur >= speech_end + 0.35, f"QA FAILED: {final_dur:.2f}s < {speech_end + 0.35:.2f}s"
        print(f"QA PASSED! SpeechEnd={speech_end:.2f}s | FinalVideo={final_dur:.2f}s (+{final_dur - speech_end:.2f}s clean tail)")
        print(f"DONE! Video saved to: {out_mp4}")


if __name__ == "__main__":
    main()
