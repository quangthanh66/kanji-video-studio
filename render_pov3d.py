r"""
KanjiCrack — Portable Local-GPU 3D POV Renderer (Full HD 1080x1920 @ 30fps)
Usage:
    .\.venv\Scripts\python.exe render_pov3d.py scripts/ep01_pull_push.json

Features:
- Auto-detects dedicated GPU on Windows/Linux:
  * Hardware-accelerated WebGL in Chrome / Playwright Chromium (no SwiftShader on GPU PCs)
  * Auto-selects best hardware H.264 encoder: h264_nvenc (NVIDIA) -> h264_amf (AMD) -> h264_qsv (Intel) -> libx264
- Bilingual neural voice: en-US-AvaMultilingualNeural (native EN + inline JP kana/kanji) + ja-JP-NanamiNeural for NPCs
- Crisp PIL kinetic overlay cards (Hook, Mistake, Kanji Breakdown, Fix, Ending Recap) with mixed EN/JP font rendering
- Mandatory QA PASSED assertion (never cuts off speech)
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
        draw.text((x, y), s, font=f, fill=fill, stroke_width=stroke, stroke_fill=sfill)
        x += bb[2] - bb[0]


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
        notes = [(740, 0.24), (587.3, 0.24), (440, 0.24), (587.3, 0.24), (659.3, 0.42)]
        segs = []
        for freq, dur in notes:
            n = int(SR * dur)
            t = np.linspace(0, dur, n, False)
            env = np.minimum(1.0, t / 0.012) * np.exp(-t * 5.2)
            tone = (0.7 * np.sin(2 * math.pi * freq * t) + 0.25 * np.sin(2 * math.pi * freq * 2 * t)) * env
            segs.append(tone)
        save_wav(chime_p, np.concatenate(segs) * 0.65)

    # Crisp alert/thud
    thud_p = sfx_dir / "door_thud.wav"
    if not thud_p.exists():
        dur = 0.28
        t = np.linspace(0, dur, int(SR * dur), False)
        sig = np.sin(2 * math.pi * (120 * np.exp(-t * 14) + 45) * t) * np.exp(-t * 18)
        rattle = np.random.default_rng(42).normal(0, 1, len(t)) * np.exp(-t * 25) * 0.22
        save_wav(thud_p, (sig * 0.8 + rattle) * 0.85)

    # Tokyo Metro ticket gate error double-beep ("BEEP-BEEP!")
    err_p = sfx_dir / "gate_error_beep.wav"
    if not err_p.exists():
        segs = []
        for _ in range(2):
            dur = 0.14
            t = np.linspace(0, dur, int(SR * dur), False)
            tone = (0.65 * np.sin(2 * math.pi * 620 * t) + 0.35 * np.sin(2 * math.pi * 930 * t)) * np.exp(-t * 6.0)
            segs.append(tone)
            segs.append(np.zeros(int(SR * 0.06)))
        save_wav(err_p, np.concatenate(segs) * 0.72)

    # Iconic Japanese IC card (Suica/Pasmo) happy "PI-PI!" ping
    ic_p = sfx_dir / "ic_card_ping.wav"
    if not ic_p.exists():
        segs = []
        for freq in [1760.0, 2349.3]:
            dur = 0.085
            t = np.linspace(0, dur, int(SR * dur), False)
            env = np.minimum(1.0, t / 0.006) * np.exp(-t * 18.0)
            segs.append(np.sin(2 * math.pi * freq * t) * env)
            segs.append(np.zeros(int(SR * 0.025)))
        save_wav(ic_p, np.concatenate(segs) * 0.68)

    # Comic halt / record scratch alert
    scr_p = sfx_dir / "record_scratch.wav"
    if not scr_p.exists():
        dur = 0.30
        t = np.linspace(0, dur, int(SR * dur), False)
        freq = 920.0 * np.exp(-t * 6.5) + 180.0
        sig = np.sin(2 * math.pi * np.cumsum(freq) / SR) * np.exp(-t * 5.0)
        save_wav(scr_p, sig * 0.72)

    # Cozy Japanese Onsen zen water-bell chime
    wc_p = sfx_dir / "water_chime.wav"
    if not wc_p.exists():
        notes = [(523.25, 0.28), (659.25, 0.28), (783.99, 0.50)]
        segs = []
        for freq, dur in notes:
            t = np.linspace(0, dur, int(SR * dur), False)
            env = np.minimum(1.0, t / 0.015) * np.exp(-t * 4.5)
            segs.append((0.75 * np.sin(2 * math.pi * freq * t) + 0.2 * np.sin(2 * math.pi * freq * 2 * t)) * env)
        save_wav(wc_p, np.concatenate(segs) * 0.60)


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


def render_three_frames(scene_html: Path, total_frames: int, frames_dir: Path):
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

    url = f"http://127.0.0.1:{port}/{scene_html.name}"
    on_win = sys.platform == "win32"

    # On Windows/macOS local GPU machines, use real hardware GPU WebGL!
    launch_args = []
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
            t = i / FPS
            page.evaluate(f"window.renderAt({t:.4f})")
            page.screenshot(path=str(out_p))
            if i % 60 == 0 or i == total_frames - 1:
                pct = int((i + 1) * 100 / total_frames)
                print(f"    3D GPU frame {i+1}/{total_frames} ({pct}%)")

        browser.close()
    srv.shutdown()


def composite_overlays(frames_dir: Path, out_dir: Path, total_frames: int, ep: dict, timeline: dict):
    out_dir.mkdir(parents=True, exist_ok=True)
    k1, k2 = ep["kanji_pair"][0], ep["kanji_pair"][1]
    hook_txt = ep["story_beats"]["hook_en"]
    npc_jp = ep["story_beats"]["npc_line"]["jp"]
    npc_rom = ep["story_beats"]["npc_line"]["romaji"]

    fe_pill = fnt(FONT_EN_BOLD, 34)
    fj_pill = fnt(FONT_JP_BOLD, 34)
    fe_sub = fnt(FONT_EN_BOLD, 42)
    fj_sub = fnt(FONT_JP_BOLD, 42)
    fj_big = fnt(FONT_JP_BOLD, 120)
    fe_lbl = fnt(FONT_EN_BOLD, 38)
    fj_lbl = fnt(FONT_JP_BOLD, 34)

    t_mistake = timeline["mistake"]
    t_break = timeline["breakdown"]
    t_fix = timeline["fix"]
    t_end = timeline["end"]

    for i in range(total_frames):
        t = i / FPS
        im = Image.open(frames_dir / f"f_{i:05d}.png").convert("RGB")
        draw = ImageDraw.Draw(im)

        # Top pill badge
        if t < t_mistake:
            draw_card(draw, (70, 96, W - 70, 178), fill=(15, 23, 42), radius=41, border=YELLOW, bw=4, shadow=8)
            draw_centered_mixed(draw, W // 2, 137, hook_txt, fe_pill, fj_pill, WHITE)
        elif t < t_break:
            draw_card(draw, (140, 96, W - 140, 178), fill=RED, radius=41, border=WHITE, bw=4, shadow=8)
            draw_centered_mixed(draw, W // 2, 137, f"OOPS! Check the Kanji!", fe_pill, fj_pill, WHITE)
        elif t < t_fix:
            draw_card(draw, (90, 96, W - 90, 178), fill=(15, 23, 42), radius=41, border=SKY, bw=4, shadow=8)
            draw_centered_mixed(draw, W // 2, 137, "1-SECOND KANJI TRICK", fe_pill, fj_pill, YELLOW)
        elif t < t_end:
            draw_card(draw, (140, 96, W - 140, 178), fill=GREEN, radius=41, border=WHITE, bw=4, shadow=8)
            draw_centered_mixed(draw, W // 2, 137, f"{k1['kanji']} ({k1['romaji']})  vs  {k2['kanji']} ({k2['romaji']})", fe_pill, fj_pill, WHITE)
        else:
            draw_card(draw, (110, 96, W - 110, 178), fill=(15, 23, 42), radius=41, border=YELLOW, bw=4, shadow=8)
            draw_centered_mixed(draw, W // 2, 137, f"SAVE THIS FOR JAPAN!", fe_pill, fj_pill, YELLOW)

        # Kanji Breakdown Cards (lower third during breakdown & recap)
        if (t_break <= t < t_fix) or (t >= t_end):
            cy0, cy1 = 1320, 1650
            draw_card(draw, (56, cy0, 520, cy1), fill=WHITE, radius=32, border=SKY, bw=6, shadow=12)
            draw_centered_mixed(draw, 288, cy0 + 96, k1["kanji"], fe_lbl, fj_big, INK)
            draw_centered_mixed(draw, 288, cy0 + 210, f"{k1['kana']} ({k1['romaji']})", fe_lbl, fj_lbl, SKY)
            draw_centered_mixed(draw, 288, cy0 + 275, k1["meaning"], fe_lbl, fj_lbl, INK)

            draw_card(draw, (560, cy0, W - 56, cy1), fill=WHITE, radius=32, border=RED, bw=6, shadow=12)
            draw_centered_mixed(draw, 792, cy0 + 96, k2["kanji"], fe_lbl, fj_big, INK)
            draw_centered_mixed(draw, 792, cy0 + 210, f"{k2['kana']} ({k2['romaji']})", fe_lbl, fj_lbl, RED)
            draw_centered_mixed(draw, 792, cy0 + 275, k2["meaning"], fe_lbl, fj_lbl, INK)

        # NPC Japanese Speech Bubble during resolution
        if t_fix + 1.2 <= t < t_end:
            draw_card(draw, (110, 1460, W - 110, 1615), fill=WHITE, radius=30, border=GREEN, bw=5, shadow=10)
            draw_centered_mixed(draw, W // 2, 1512, npc_jp, fe_sub, fj_sub, INK)
            draw_centered_mixed(draw, W // 2, 1572, npc_rom, fe_pill, fj_pill, GREEN)

        im.save(out_dir / f"c_{i:05d}.png")


def main():
    if len(sys.argv) < 2:
        print("Usage: python render_pov3d.py scripts/ep01_pull_push.json")
        sys.exit(1)

    root = Path(__file__).resolve().parent
    ep_path = Path(sys.argv[1])
    if not ep_path.is_absolute():
        ep_path = root / ep_path
    ep = json.loads(ep_path.read_text(encoding="utf-8"))

    scene_html = root / ep["scene_html"]
    if not scene_html.exists():
        print(f"ERROR: 3D scene file not built yet: {scene_html}")
        print("Ask your AI agent to generate this episode's Style 3 Three.js scene HTML first.")
        sys.exit(2)

    out_dir = root / "output"
    out_dir.mkdir(exist_ok=True)
    sfx_dir = root / "assets" / "sfx"
    ensure_all_sfx(str(sfx_dir))
    ensure_pov_foley(sfx_dir)

    enc_name, enc_args = detect_gpu_encoder()
    print(f"=== KanjiCrack 3D POV Renderer ({ep['id'].upper()}: {ep['title']}) ===")
    print(f"    Resolution: {W}x{H} @ {FPS}fps | Encoder: {enc_name}")

    with tempfile.TemporaryDirectory(prefix=f"kc_{ep['id']}_") as tmp_str:
        tmp = Path(tmp_str)
        v_cfg = ep["voice"]
        narrator = v_cfg.get("narrator_voice", "en-US-AvaMultilingualNeural")
        npc_voice = v_cfg.get("npc_voice", "ja-JP-NanamiNeural")
        lines = v_cfg["narration_lines"]

        print("1/4 Generating bilingual EN+JP neural voices...")
        durs = []
        wavs = []
        for idx, line in enumerate(lines):
            wp = tmp / f"v_{idx}.wav"
            d = synth_voice(line, narrator, "+4%", wp)
            durs.append(d)
            wavs.append(wp)
        npc_wav = tmp / "v_npc.wav"
        npc_dur = synth_voice(v_cfg["npc_jp_line"], npc_voice, "+0%", npc_wav)

        # Build clean non-overlapping speech timeline
        t0 = 0.35
        t_mistake = max(3.2, t0 + durs[0] + 0.35)
        t_break = max(7.0, t_mistake + 0.4)
        t_fix = max(12.8, t_break + durs[1] + 0.45)
        t_npc = t_fix + durs[2] + 0.25
        t_end = max(17.0, t_npc + npc_dur + 0.30)
        speech_end = t_end + durs[3]
        total_dur = speech_end + 0.85
        total_frames = int(math.ceil(total_dur * FPS))

        timeline = {"mistake": t_mistake, "breakdown": t_break, "fix": t_fix, "end": t_end}
        print(f"    Speech ends at {speech_end:.2f}s -> Video duration: {total_dur:.2f}s ({total_frames} frames)")

        # Mix audio track
        print("2/4 Mixing bilingual dialogue + Foley + subtle BGM...")
        audio = np.zeros(int(total_dur * SR), dtype=np.float32)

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
        place_wav(success_sfx, t_fix + 0.95, 0.65)
        place_wav(npc_wav, t_npc, 0.95)
        place_wav(wavs[3], t_end, 1.0)

        mix_wav = tmp / "mix.wav"
        save_wav(mix_wav, audio)

        # Render 3D frames on local GPU
        print("3/4 Rendering Style 3 3D frames via Three.js...")
        raw_dir = tmp / "raw_frames"
        comp_dir = tmp / "comp_frames"
        render_three_frames(scene_html, total_frames, raw_dir)
        composite_overlays(raw_dir, comp_dir, total_frames, ep, timeline)

        # Encode Full HD MP4 + Cover PNG
        print(f"4/4 Encoding Full HD MP4 ({enc_name})...")
        out_mp4 = out_dir / f"{ep['output_name']}.mp4"
        out_cov = out_dir / f"{ep['output_name']}_cover.png"
        shutil.copy2(comp_dir / f"c_{int(min(total_frames - 1, (t_break + 1.0) * FPS)):05d}.png", out_cov)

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
        print(f"Cover saved to:       {out_cov}")


if __name__ == "__main__":
    main()
