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
INK = (15, 19, 30)
YELLOW = (255, 214, 24)
RED = (232, 49, 64)
GREEN = (22, 184, 118)
TEAL = (20, 184, 166)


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


def draw_centered_text(draw, cx, cy, text, font, fill, stroke=0, stroke_fill=INK):
    bb = draw.textbbox((0, 0), text, font=font, stroke_width=stroke)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    draw.text((cx - tw // 2 - bb[0], cy - th // 2 - bb[1]), text, font=font, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)


def make_vignette_overlay() -> Image.Image:
    alpha = np.zeros((H, W), dtype=np.float32)
    top_h = int(H * 0.36)
    alpha[:top_h, :] = np.linspace(195, 0, top_h)[:, None]
    bot_h = int(H * 0.36)
    alpha[H - bot_h :, :] = np.linspace(0, 225, bot_h)[:, None]
    rgba = np.zeros((H, W, 4), dtype=np.uint8)
    rgba[:, :, 0] = 10
    rgba[:, :, 1] = 14
    rgba[:, :, 2] = 24
    rgba[:, :, 3] = alpha.astype(np.uint8)
    return Image.fromarray(rgba, mode="RGBA")


def crop_cover_ken_burns(img_src: Image.Image, progress: float, zoom_from=1.02, zoom_to=1.13) -> Image.Image:
    iw, ih = img_src.size
    target_ratio = W / H
    src_ratio = iw / ih
    if src_ratio > target_ratio:
        base_h = ih
        base_w = int(ih * target_ratio)
    else:
        base_w = iw
        base_h = int(iw / target_ratio)

    zoom = zoom_from + (zoom_to - zoom_from) * ease_out_cubic(progress)
    cw = max(10, int(base_w / zoom))
    ch = max(10, int(base_h / zoom))
    x0 = max(0, (iw - cw) // 2)
    y0 = max(0, (ih - ch) // 2)
    return img_src.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.Resampling.BILINEAR)


def draw_respect_hud(canvas: Image.Image, respect_pct: int, mode: str, t_local: float, fonts: dict):
    """Original RPG-style LOCAL RESPECT HUD bar floating cleanly over full-bleed POV art."""
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)

    # Frosted dark HUD bar at top safe area (y = 145..225)
    bar_x0, bar_y0, bar_x1, bar_y1 = 64, 150, 1016, 226
    d.rounded_rectangle([bar_x0, bar_y0, bar_x1, bar_y1], radius=24, fill=(14, 18, 30, 210), outline=(255, 255, 255, 90), width=3)

    # Label left
    d.text((92, 168), "LOCAL RESPECT", font=fonts["hud"], fill=WHITE)

    # Progress meter track
    mx0, my0, mx1, my1 = 370, 174, 830, 202
    d.rounded_rectangle([mx0, my0, mx1, my1], radius=14, fill=(45, 52, 70, 230))

    # Fill color based on mode
    if mode == "trap":
        fill_col = (*RED, 255)
        pct_text = f"{respect_pct}%"
        pct_col = (*RED, 255)
        fill_ratio = max(0.08, (respect_pct + 100) / 200.0)
    elif mode == "local":
        fill_col = (*GREEN, 255)
        pct_text = f"+{respect_pct}%"
        pct_col = (*GREEN, 255)
        fill_ratio = min(1.0, respect_pct / 100.0)
    else:
        fill_col = (*YELLOW, 255)
        pct_text = f"{respect_pct}%"
        pct_col = (*YELLOW, 255)
        fill_ratio = 0.5

    fw = int((mx1 - mx0) * fill_ratio)
    d.rounded_rectangle([mx0, my0, mx0 + max(24, fw), my1], radius=14, fill=fill_col)
    d.text((852, 167), pct_text, font=fonts["hud_val"], fill=pct_col)

    return Image.alpha_composite(canvas.convert("RGBA"), overlay).convert("RGB")


def draw_status_badge(canvas: Image.Image, text: str, bg_rgb, t_local: float, fonts: dict, y_center=315):
    """Snappy bouncing badge: 'TOURIST TRAP' (red) or 'LOCAL MOVE' (green)."""
    s = ease_out_back(t_local / 0.25)
    if s < 0.1:
        return canvas
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    bw = int(680 * min(1.05, s))
    bh = int(84 * min(1.05, s))
    x0, y0 = W // 2 - bw // 2, y_center - bh // 2
    d.rounded_rectangle([x0 + 6, y0 + 8, x0 + bw + 6, y0 + bh + 8], radius=24, fill=(10, 12, 20, 190))
    d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=24, fill=(*bg_rgb, 245), outline=(255, 255, 255, 230), width=4)
    draw_centered_text(d, W // 2, y_center, text, fonts["badge"], WHITE)
    return Image.alpha_composite(canvas.convert("RGBA"), overlay).convert("RGB")


def draw_say_this_card(canvas: Image.Image, jp_romaji: str, jp_meaning: str, t_local: float, fonts: dict):
    """High-Save 'SAY THIS' survival Japanese overlay floating cleanly at mid-screen."""
    s = ease_out_back(t_local / 0.30)
    if s < 0.1:
        return canvas
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    bw = int(940 * min(1.03, s))
    bh = int(250 * min(1.03, s))
    cx, cy = W // 2, 1190
    x0, y0 = cx - bw // 2, cy - bh // 2
    d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=32, fill=(14, 20, 34, 225), outline=(*YELLOW, 255), width=5)
    draw_centered_text(d, cx, y0 + 52, "SURVIVAL JAPANESE • SAY THIS:", fonts["hud"], YELLOW)
    draw_centered_text(d, cx, y0 + 128, f'"{jp_romaji}"', fonts["phrase"], WHITE)
    draw_centered_text(d, cx, y0 + 202, jp_meaning, fonts["meaning"], (180, 235, 225))
    return Image.alpha_composite(canvas.convert("RGBA"), overlay).convert("RGB")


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

    cy = 1525
    x = W // 2 - total_w // 2
    for txt, ww, wh, is_act, top_off in metrics:
        col = YELLOW if is_act else WHITE
        y = cy - wh // 2 - top_off - (8 if is_act else 0)
        draw.text((x + 4, y + 6), txt, font=font_sub, fill=INK, stroke_width=12, stroke_fill=INK)
        draw.text((x, y), txt, font=font_sub, fill=col, stroke_width=10, stroke_fill=INK)
        x += ww + space_w


async def synthesize_scene_audio(text: str, voice: str, rate: str, out_mp3: str):
    last_err = None
    for attempt in range(3):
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

    res = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", out_mp3],
        capture_output=True, text=True, check=True,
    )
    dur = float(res.stdout.strip())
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


def build_pov_video(script_path: str):
    base_dir = Path(script_path).resolve().parent.parent
    with open(script_path, "r", encoding="utf-8") as f:
        meta = json.load(f)

    sfx_dir = base_dir / "assets" / "sfx"
    ensure_all_sfx(str(sfx_dir))

    out_path = base_dir / meta["output"]
    out_path.parent.mkdir(parents=True, exist_ok=True)

    fonts = {
        "brand": load_font(FONT_EN_BOLD, 34),
        "hud": load_font(FONT_EN_BOLD, 30),
        "hud_val": load_font(FONT_EN_BOLD, 34),
        "badge": load_font(FONT_EN_BOLD, 44),
        "phrase": load_font(FONT_EN_BOLD, 48),
        "meaning": load_font(FONT_EN_BOLD, 34),
        "sub": load_font(FONT_EN_BOLD, 60),
    }

    loaded_images = {}
    for sc in meta["scenes"]:
        img_rel = sc["image"]
        p = base_dir / img_rel
        if not p.exists():
            raise FileNotFoundError(f"Missing scene image: {p}")
        loaded_images[img_rel] = Image.open(p).convert("RGB")

    vignette = make_vignette_overlay()

    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)
        scene_infos = []
        t_cursor = 0.0

        print("1/3 Synthesizing crisp POV voiceover...")
        for idx, sc in enumerate(meta["scenes"]):
            raw_mp3 = str(tmpdir / f"s_{idx}.mp3")
            words, raw_dur = asyncio.run(
                synthesize_scene_audio(
                    sc["voice_text"],
                    voice=meta.get("voice", "en-US-AndrewMultilingualNeural"),
                    rate=meta.get("voice_rate", "+15%"),
                    out_mp3=raw_mp3,
                )
            )
            # Last scene gets a +0.55s clean tail so speech is never cut off (HANDOFF QA rule 1).
            pad = 0.55 if idx == len(meta["scenes"]) - 1 else 0.08
            dur = raw_dur + pad
            scene_infos.append({"scene": sc, "audio_path": raw_mp3, "start": t_cursor, "dur": dur, "raw_dur": raw_dur, "chunks": build_chunks(words, 3)})
            t_cursor += dur

        total_dur = t_cursor
        speech_end = scene_infos[-1]["start"] + scene_infos[-1]["raw_dur"]
        print(f"Speech ends at {speech_end:.2f}s -> Total POV video duration: {total_dur:.2f}s across {len(scene_infos)} scenes.")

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
                filter_parts.append(f"[{inp_idx}:a]adelay={delay_ms}|{delay_ms},volume=0.48[s{inp_idx}]")
                mix_labels.append(f"[s{inp_idx}]")
                inp_idx += 1

        filter_parts.append(f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=0:normalize=0,alimiter=limit=0.95[aout]")
        subprocess.run(
            ["ffmpeg", "-y", *ffmpeg_inputs, "-filter_complex", ";".join(filter_parts), "-map", "[aout]", "-c:a", "aac", "-b:a", "192k", "-t", f"{total_dur:.3f}", mixed_audio],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

        # NVIDIA GPU (nvidia-smi on PATH) -> h264_nvenc; otherwise (e.g. AMD Radeon) -> CPU libx264.
        if shutil.which("nvidia-smi"):
            video_codec = ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "20"]
        else:
            video_codec = ["-c:v", "libx264", "-preset", "fast", "-crf", "20"]
        print(f"3/3 Rendering Full-Screen 9:16 Anime POV ({video_codec[1]})...")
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
                sc = cur["scene"]
                t_local = max(0.0, t_global - cur["start"])
                prog = t_local / max(cur["dur"], 0.1)

                # Full-bleed 9:16 Anime scene with smooth Ken Burns zoom
                canvas = crop_cover_ken_burns(loaded_images[sc["image"]], prog, zoom_from=1.02, zoom_to=1.13)
                canvas = Image.alpha_composite(canvas.convert("RGBA"), vignette).convert("RGB")

                # Original RPG Local Respect HUD
                canvas = draw_respect_hud(canvas, sc["respect_pct"], sc["mode"], t_local, fonts)

                # Badge (TOURIST TRAP / LOCAL MOVE / POV)
                if sc.get("badge"):
                    bcol = RED if sc["mode"] == "trap" else (GREEN if sc["mode"] == "local" else (24, 34, 58))
                    canvas = draw_status_badge(canvas, sc["badge"], bcol, t_local, fonts, y_center=305)

                # Optional Survival Japanese "SAY THIS" card on final scene
                if sc.get("say_this"):
                    canvas = draw_say_this_card(canvas, sc["say_this"]["romaji"], sc["say_this"]["meaning"], t_local, fonts)

                draw = ImageDraw.Draw(canvas)
                # Subtle brand handle watermark
                draw_centered_text(draw, W // 2, 102, meta.get("handle", "@japanplaybook"), fonts["brand"], WHITE, stroke=6, stroke_fill=INK)
                # Hormozi subtitles
                draw_hormozi_subs(draw, cur["chunks"], t_local, fonts["sub"])

                # Comedic shake on trap/impact scenes (zoomed so ZERO border ever appears)
                if sc.get("shake") and t_local < 0.28:
                    decay = 1.0 - (t_local / 0.28)
                    dx = int(math.sin(t_local * 90.0) * 16 * decay)
                    dy = int(math.cos(t_local * 75.0) * 12 * decay)
                    zoomed = canvas.resize((W + 40, H + 40), Image.Resampling.BILINEAR)
                    canvas = zoomed.crop((20 - dx, 20 - dy, 20 - dx + W, 20 - dy + H))

                proc.stdin.write(canvas.tobytes())
        finally:
            if proc.stdin:
                proc.stdin.close()
            ret = proc.wait()
            ffmpeg_log.close()
            err = ffmpeg_log_path.read_text(encoding="utf-8", errors="ignore")
            if ret != 0:
                raise RuntimeError(f"FFmpeg failed ({ret}):\n{err}")

    # Mandatory automated QA: final MP4 must outlast the last spoken word by >= 0.35s.
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(out_path)],
        capture_output=True, text=True, check=True,
    )
    final_dur = float(res.stdout.strip())
    if final_dur < speech_end + 0.35:
        raise RuntimeError(f"QA FAILED: Video ({final_dur:.2f}s) cut off speech ({speech_end:.2f}s)!")
    print(f"QA PASSED! SpeechEnd={speech_end:.2f}s | FinalVideo={final_dur:.2f}s (+{final_dur - speech_end:.2f}s clean tail)")
    print(f"DONE POV! Saved to: {out_path}")


if __name__ == "__main__":
    build_pov_video(sys.argv[1])
