import asyncio
import http.server
import math
import os
import shutil
import socketserver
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
CAP_W, CAP_H = 1080, 1920
FPS = 30
SR = 44100


def _pick_font(candidates):
    for p in candidates:
        if os.path.exists(p):
            return p
    return candidates[0]


FONT_JP_BOLD = _pick_font([
    r"C:\Windows\Fonts\YuGothB.ttc",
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


def draw_centered(draw, cx, cy, txt, font, fill, stroke=0, sfill=INK):
    bb = draw.textbbox((0, 0), txt, font=font, stroke_width=stroke)
    draw.text((cx - (bb[2] - bb[0]) // 2 - bb[0], cy - (bb[3] - bb[1]) // 2 - bb[1]), txt, font=font, fill=fill, stroke_width=stroke, stroke_fill=sfill)


def draw_centered_mixed(draw, cx, cy, txt, fe, fj, fill, stroke=0, sfill=INK):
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


def ease_back(t):
    t = max(0.0, min(1.0, t))
    return 1.0 + 2.70158 * ((t - 1.0) ** 3) + 1.70158 * ((t - 1.0) ** 2)


def save_wav(path: Path, sig: np.ndarray):
    sig = np.clip(sig, -1.0, 1.0)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes((sig * 32767.0).astype(np.int16).tobytes())


def ensure_konbini_foley(sfx_dir: Path):
    sfx_dir.mkdir(parents=True, exist_ok=True)
    # 1. Iconic Japanese Konbini 5-note entry chime (bright cheerful melody!)
    chime = sfx_dir / "konbini_chime.wav"
    if not chime.exists():
        notes = [(740.0, 0.0, 0.24), (587.3, 0.22, 0.24), (440.0, 0.44, 0.24), (587.3, 0.66, 0.24), (659.3, 0.88, 0.24), (880.0, 1.10, 0.55)]
        dur = 1.75
        t = np.linspace(0, dur, int(SR * dur), endpoint=False)
        sig = np.zeros_like(t)
        for freq, st, nd in notes:
            mask = (t >= st) & (t < st + nd)
            lt = t[mask] - st
            env = np.exp(-lt * 5.0) * np.minimum(1.0, lt / 0.005)
            sig[mask] += (0.6 * np.sin(2 * np.pi * freq * lt) + 0.25 * np.sin(2 * np.pi * freq * 2 * lt)) * env
        save_wav(chime, sig * 0.65)

    # 2. Dull glass door thud/rattle when pushing a pull door!
    thud = sfx_dir / "door_thud.wav"
    if not thud.exists():
        dur = 0.28
        t = np.linspace(0, dur, int(SR * dur), endpoint=False)
        env = np.exp(-t * 18.0) * np.minimum(1.0, t / 0.004)
        rng = np.random.default_rng(11)
        sig = (0.7 * np.sin(2 * np.pi * 92 * t) + 0.35 * np.sin(2 * np.pi * 145 * t) + 0.25 * rng.uniform(-1, 1, len(t)) * np.exp(-t * 32.0)) * env
        save_wav(thud, sig * 0.85)


def get_dur(path: str) -> float:
    return float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", path],
        text=True,
    ).strip())


async def synth(text, voice, rate, out_mp3):
    comm = edge_tts.Communicate(text, voice=voice, rate=rate)
    await comm.save(out_mp3)
    return get_dur(out_mp3)


def start_server(root: Path):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=str(root), **kw)

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def draw_overlay(canvas: Image.Image, t: float, subtitle_lines):
    draw = ImageDraw.Draw(canvas)

    # Top sleek location pill (Japan Logic / Tokyo POV aesthetic)
    if t < 16.5:
        draw_card(draw, [210, 118, 870, 186], fill=(15, 23, 42), radius=34, border=WHITE, bw=3, shadow=8)
        draw_centered(draw, W // 2, 152, "TOKYO KONBINI  •  POV", fnt(FONT_EN_BOLD, 34), WHITE)

    # Phase 2 (3.6 - 7.0s): Mistake indicator!
    if 3.65 <= t < 7.0:
        p = ease_back((t - 3.65) / 0.22)
        bw, bh = int(760 * min(1.02, p)), int(116 * min(1.02, p))
        draw_card(draw, [W // 2 - bw // 2, 235, W // 2 + bw // 2, 235 + bh], fill=RED, radius=28, border=WHITE, bw=5, shadow=10)
        draw_centered(draw, W // 2, 235 + bh // 2, "✕  WRONG! DON'T PUSH!", fnt(FONT_EN_BOLD, 48), WHITE)

    # Phase 3 (7.1 - 12.6s): Sleek Kanji Breakdown Floating Card (引 PULL vs 押 PUSH)
    if 7.1 <= t < 12.6:
        p = ease_back((t - 7.1) / 0.25)
        cy = 435
        cw, ch = int(430 * min(1.02, p)), int(370 * min(1.02, p))
        # Left: 引 (PULL)
        lx, rx = 285, 795
        draw_card(draw, [lx - cw // 2, cy - ch // 2, lx + cw // 2, cy + ch // 2], fill=WHITE, radius=32, border=SKY, bw=8, shadow=12)
        draw_card(draw, [lx - 130, cy - ch // 2 + 18, lx + 130, cy - ch // 2 + 78], fill=SKY, radius=18, shadow=0)
        draw_centered(draw, lx, cy - ch // 2 + 48, "PULL  ✓", fnt(FONT_EN_BOLD, 38), WHITE)
        draw_centered(draw, lx, cy + 12, "引", fnt(FONT_JP_BOLD, 178), INK)
        draw_centered_mixed(draw, lx, cy + ch // 2 - 38, "Hiku (ひく) • Bow", fnt(FONT_EN_BOLD, 30), fnt(FONT_JP_BOLD, 30), SKY)

        # Right: 押 (PUSH)
        draw_card(draw, [rx - cw // 2, cy - ch // 2, rx + cw // 2, cy + ch // 2], fill=WHITE, radius=32, border=RED, bw=8, shadow=12)
        draw_card(draw, [rx - 130, cy - ch // 2 + 18, rx + 130, cy - ch // 2 + 78], fill=RED, radius=18, shadow=0)
        draw_centered(draw, rx, cy - ch // 2 + 48, "PUSH", fnt(FONT_EN_BOLD, 38), WHITE)
        draw_centered(draw, rx, cy + 12, "押", fnt(FONT_JP_BOLD, 178), INK)
        draw_centered_mixed(draw, rx, cy + ch // 2 - 38, "Osu (おす) • Hand", fnt(FONT_EN_BOLD, 30), fnt(FONT_JP_BOLD, 30), RED)

    # Phase 4-5 (13.3s+): Success badge + Share CTA
    if t >= 13.3:
        p = ease_back((t - 13.3) / 0.25)
        bw, bh = int(760 * min(1.02, p)), int(108 * min(1.02, p))
        draw_card(draw, [W // 2 - bw // 2, 235, W // 2 + bw // 2, 235 + bh], fill=GREEN, radius=28, border=WHITE, bw=5, shadow=10)
        draw_centered_mixed(draw, W // 2, 235 + bh // 2, "✓  引く (Hiku) = PULL!", fnt(FONT_EN_BOLD, 46), fnt(FONT_JP_BOLD, 46), WHITE)

    if t >= 16.8:
        p = ease_back((t - 16.8) / 0.25)
        bw = int(900 * min(1.02, p))
        draw_card(draw, [W // 2 - bw // 2, 1345, W // 2 + bw // 2, 1445], fill=YELLOW, radius=28, border=INK, bw=6, shadow=10)
        draw_centered(draw, W // 2, 1395, "SEND TO YOUR JAPAN TRIP BUDDY!", fnt(FONT_EN_BOLD, 42), INK)

    # Active clean modern subtitle pill at bottom
    for ln in subtitle_lines:
        if ln["start"] <= t <= ln["end"] + 0.15:
            by = 1580
            draw_card(draw, [65, by - 54, 1015, by + 54], fill=(15, 23, 42), radius=28, border=ln["col"], bw=5, shadow=10)
            draw_centered_mixed(draw, W // 2, by, ln["display"], fnt(FONT_EN_BOLD, 34), fnt(FONT_JP_BOLD, 34), WHITE)
            break

    return canvas


def main():
    out_mp4 = Path("output/day13_konbini_pov_pull_push.mp4").resolve()
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    sfx_dir = Path("assets/sfx")
    ensure_all_sfx(str(sfx_dir))
    ensure_konbini_foley(sfx_dir)

    # Bilingual native EN+JP script:
    # AvaMultilingualNeural speaks fluent American English AND native Japanese kana seamlessly!
    # NanamiNeural speaks native Japanese clerk greeting!
    script_lines = [
        {
            "at": 0.35,
            "voice": "en-US-AvaMultilingualNeural",
            "rate": "+10%",
            "text": "Every tourist in Japan makes this awkward mistake at the convenience store.",
            "display": "Every tourist makes this mistake in Japan...",
            "col": SKY,
        },
        {
            "at": 3.75,
            "voice": "en-US-AvaMultilingualNeural",
            "rate": "+12%",
            "text": "Wait—why won't it open? You're pushing a pull door!",
            "display": "Wait—why won't it open? You're pushing!",
            "col": RED,
        },
        {
            "at": 7.15,
            "voice": "en-US-AvaMultilingualNeural",
            "rate": "+8%",
            "text": "Look at this kanji: 引く. It looks like a bow pulling a string back, so 引く means PULL. Pushing is 押す.",
            "display": "引く (hiku) = PULL • 押す (osu) = PUSH",
            "col": YELLOW,
        },
        {
            "at": 13.0,
            "voice": "en-US-AvaMultilingualNeural",
            "rate": "+10%",
            "text": "Now pull it!",
            "display": "Now pull it!",
            "col": GREEN,
        },
        {
            "at": 14.9,
            "voice": "ja-JP-NanamiNeural",
            "rate": "+4%",
            "text": "いらっしゃいませ！",
            "display": "Hana: いらっしゃいませ! (Welcome!)",
            "col": GREEN,
        },
        {
            "at": 16.8,
            "voice": "en-US-AvaMultilingualNeural",
            "rate": "+8%",
            "text": "Smooth! Save this so you never push a 引く door in Japan.",
            "display": "Never push a 引く door in Japan!",
            "col": YELLOW,
        },
    ]

    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)
        print("1/3 Synthesizing bilingual EN+JP voiceover (AvaMultilingual + Nanami JP)...")
        placed = []
        cursor = 0.0
        for i, ln in enumerate(script_lines):
            mp3 = str(tmpdir / f"l_{i}.mp3")
            dur = asyncio.run(synth(ln["text"], ln["voice"], ln["rate"], mp3))
            st = max(ln["at"], cursor + 0.10)
            placed.append({**ln, "mp3": mp3, "start": st, "end": st + dur})
            cursor = st + dur
        speech_end = cursor
        total_dur = max(19.6, speech_end + 0.65)
        print(f"Speech ends at {speech_end:.2f}s -> Total continuous 3D POV duration: {total_dur:.2f}s")

        print("2/3 Mixing Konbini chime, door thud, bilingual voices & light BGM...")
        mixed_audio = str(tmpdir / "mixed.m4a")
        ffmpeg_inputs = ["-stream_loop", "-1", "-i", str(sfx_dir / "bgm.wav")]
        filter_parts = [f"[0:a]atrim=0:{total_dur:.3f},volume=0.14[bgm]"]
        mix_labels = ["[bgm]"]
        idx = 1

        sfx_events = [
            ("door_thud", 3.65, 0.95),
            ("door_thud", 5.10, 0.95),
            ("pop", 7.10, 0.70),
            ("konbini_chime", 13.45, 0.85),
            ("ding", 16.75, 0.60),
        ]
        for sname, at, vol in sfx_events:
            d_ms = int(at * 1000)
            ffmpeg_inputs += ["-i", str(sfx_dir / f"{sname}.wav")]
            filter_parts.append(f"[{idx}:a]adelay={d_ms}|{d_ms},volume={vol}[s{idx}]")
            mix_labels.append(f"[s{idx}]")
            idx += 1

        for ln in placed:
            d_ms = int(ln["start"] * 1000)
            ffmpeg_inputs += ["-i", ln["mp3"]]
            filter_parts.append(f"[{idx}:a]adelay={d_ms}|{d_ms},volume=1.35[v{idx}]")
            mix_labels.append(f"[v{idx}]")
            idx += 1

        filter_parts.append(f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=0:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=9,aresample=48000[aout]")
        subprocess.run(
            ["ffmpeg", "-y", *ffmpeg_inputs, "-filter_complex", ";".join(filter_parts), "-map", "[aout]", "-c:a", "aac", "-b:a", "192k", "-t", f"{total_dur:.3f}", mixed_audio],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

        print("3/3 Rendering continuous 1-shot HD 3D VRM Konbini POV (resumable 2-worker cache)...")
        srv, port = start_server(Path("pov3d_scenes").resolve())
        url = f"http://127.0.0.1:{port}/konbini_pov.html"
        cover_png = out_mp4.with_name(f"{out_mp4.stem}_cover.png")

        from concurrent.futures import ThreadPoolExecutor
        import base64
        from io import BytesIO

        n_frames = int(math.ceil(total_dur * FPS))
        frames_dir = (tmpdir / "frames") if sys.platform == "win32" else Path("output/_vrm_frames").resolve()
        frames_dir.mkdir(parents=True, exist_ok=True)
        missing = [fi for fi in range(n_frames) if not (frames_dir / f"f_{fi:05d}.jpg").exists()]
        print(f"  Total frames: {n_frames} ({CAP_W}x{CAP_H} @ {FPS}fps) | Remaining: {len(missing)}")

        if missing:
            n_workers = 2
            chunks = [missing[i::n_workers] for i in range(n_workers)]
            chrome_path = "/usr/bin/google-chrome" if os.path.exists("/usr/bin/google-chrome") else None
            chrome_args = ["--enable-webgl", "--ignore-gpu-blocklist", "--no-sandbox"]
            if sys.platform != "win32" and shutil.which("nvidia-smi") is None:
                chrome_args += ["--use-gl=angle", "--use-angle=swiftshader"]

            def worker(wi, indices):
                if not indices:
                    return
                with sync_playwright() as p:
                    kw = {"headless": True, "args": chrome_args}
                    if chrome_path:
                        kw["executable_path"] = chrome_path
                    else:
                        kw["channel"] = "chrome"
                    browser = p.chromium.launch(**kw)
                    page = browser.new_page(viewport={"width": CAP_W, "height": CAP_H})
                    page.goto(url, wait_until="networkidle")
                    page.wait_for_function("window.__READY === true", timeout=60000)
                    for cnt, fi in enumerate(indices, 1):
                        t = fi / FPS
                        b64 = page.evaluate(f"() => {{ window.renderAt({t:.4f}); return document.querySelector('canvas').toDataURL('image/jpeg', 0.92).split(',')[1]; }}")
                        im = Image.open(BytesIO(base64.b64decode(b64))).convert("RGB")
                        if im.size != (W, H):
                            im = im.resize((W, H), Image.Resampling.LANCZOS)
                        im = draw_overlay(im, t, placed)
                        if fi == 16:
                            im.save(str(cover_png))
                        im.save(str(frames_dir / f"f_{fi:05d}.jpg"), quality=92)
                        if cnt % 40 == 0 or cnt == len(indices):
                            print(f"  Worker {wi + 1}: {cnt}/{len(indices)} frames")
                    browser.close()

            with ThreadPoolExecutor(max_workers=n_workers) as ex:
                for f in [ex.submit(worker, wi, ch) for wi, ch in enumerate(chunks)]:
                    f.result()
        srv.shutdown()

        use_nvenc = shutil.which("nvidia-smi") is not None
        vcodec = ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "20"] if use_nvenc else ["-c:v", "libx264", "-preset", "fast", "-crf", "20"]
        ffmpeg_log = tmpdir / "ffmpeg_err.log"
        cmd = [
            "ffmpeg", "-y",
            "-framerate", str(FPS), "-i", str(frames_dir / "f_%05d.jpg"),
            "-i", mixed_audio,
            *vcodec, "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", "-t", f"{total_dur:.3f}",
            str(out_mp4),
        ]
        with open(ffmpeg_log, "wb") as errf:
            res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=errf)
            if res.returncode != 0:
                raise RuntimeError(f"FFmpeg failed:\n{ffmpeg_log.read_text(errors='ignore')}")

    final_dur = get_dur(str(out_mp4))
    assert final_dur >= speech_end + 0.35, f"QA FAILED: {final_dur:.2f}s < {speech_end + 0.35:.2f}s"
    print(f"QA PASSED! SpeechEnd={speech_end:.2f}s | FinalVideo={final_dur:.2f}s (+{final_dur - speech_end:.2f}s clean tail)")
    print(f"DONE KONBINI POV! Saved to: {out_mp4}")


if __name__ == "__main__":
    main()
