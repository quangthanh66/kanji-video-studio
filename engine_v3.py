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
from PIL import Image, ImageDraw, ImageFont, ImageEnhance

from sfx_gen import ensure_all_sfx

W, H = 1080, 1920
FPS = 30

FONT_JP_BOLD = r"C:\Windows\Fonts\YuGothB.ttc"
FONT_VI_BOLD = r"C:\Windows\Fonts\segoeuib.ttf"

WHITE = (255, 255, 255)
INK = (16, 19, 28)
YELLOW = (255, 218, 20)
RED = (230, 57, 70)
TEAL = (20, 155, 138)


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
    y = cy - mh // 2 - 6
    for seg, jp in split_font_runs(text):
        f = f_jp if jp else f_en
        bb = draw.textbbox((0, 0), seg, font=f, stroke_width=stroke)
        draw.text((cur_x, y), seg, font=f, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)
        cur_x += bb[2] - bb[0]


def draw_centered_text(draw, cx, cy, text, font, fill, stroke=0, stroke_fill=INK):
    bb = draw.textbbox((0, 0), text, font=font, stroke_width=stroke)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    draw.text((cx - tw // 2 - bb[0], cy - th // 2 - bb[1]), text, font=font, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)


def make_gradient_bg(top_rgb, bot_rgb) -> Image.Image:
    """Precomputes a smooth vertical gradient 1080x1920 image."""
    arr = np.zeros((H, W, 3), dtype=np.uint8)
    for c in range(3):
        col = np.linspace(top_rgb[c], bot_rgb[c], H, dtype=np.float32)
        arr[:, :, c] = col[:, None].astype(np.uint8)
    return Image.fromarray(arr, mode="RGB")


def make_vignette_overlay() -> Image.Image:
    """Dark gradient at top & bottom for ultra-crisp text legibility over full-bleed art."""
    alpha = np.zeros((H, W), dtype=np.float32)
    # Top 42% gentle dark gradient for Kanji header
    top_h = int(H * 0.44)
    alpha[:top_h, :] = np.linspace(200, 0, top_h)[:, None]
    # Bottom 32% dark gradient for Hormozi subtitles
    bot_h = int(H * 0.34)
    alpha[H - bot_h :, :] = np.linspace(0, 215, bot_h)[:, None]
    rgba = np.zeros((H, W, 4), dtype=np.uint8)
    rgba[:, :, 0] = 10
    rgba[:, :, 1] = 12
    rgba[:, :, 2] = 20
    rgba[:, :, 3] = alpha.astype(np.uint8)
    return Image.fromarray(rgba, mode="RGBA")


def crop_cover_ken_burns(img_src: Image.Image, progress: float, zoom_from=1.02, zoom_to=1.14, pan_y=0.0) -> Image.Image:
    """Fills 100% of 1080x1920 edge-to-edge with smooth Ken Burns zoom (ZERO borders!)."""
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

    cx = iw // 2
    cy = ih // 2 + int(pan_y * progress * ih)
    x0 = max(0, min(iw - cw, cx - cw // 2))
    y0 = max(0, min(ih - ch, cy - ch // 2))
    cropped = img_src.crop((x0, y0, x0 + cw, y0 + ch))
    return cropped.resize((W, H), Image.Resampling.BILINEAR)


def draw_floating_particles(draw, t_global, color=(255, 255, 255)):
    """Subtle drifting sparkles across full screen so every edge is organically alive."""
    for i in range(18):
        px = int((i * 173 + t_global * (25 + (i % 4) * 12)) % W)
        py = int((i * 257 - t_global * (40 + (i % 5) * 15)) % H)
        r = 4 + (i % 3) * 3
        draw.ellipse([px - r, py - r, px + r, py + r], fill=color)


async def synthesize_scene_audio(text: str, voice: str, rate: str, out_mp3: str):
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

    # Trim trailing silence tightly for snappy TikTok pacing
    trimmed = out_mp3.replace(".mp3", "_trim.mp3")
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            out_mp3,
            "-af",
            "silenceremove=start_periods=1:start_silence=0.03:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_silence=0.05:start_threshold=-45dB,areverse",
            trimmed,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=True,
    )
    os.replace(trimmed, out_mp3)

    dur = get_audio_duration(out_mp3)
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


def build_subtitle_chunks(words, max_words=3):
    chunks = []
    i = 0
    while i < len(words):
        grp = words[i : i + max_words]
        chunks.append({"words": grp, "start": grp[0]["start"], "end": grp[-1]["end"] + 0.12})
        i += max_words
    return chunks


def draw_clean_hormozi_subs(draw, chunks, t_local, font_sub):
    """Borderless bold stroked subtitles (no black box frame!) — crisp & native Reels style."""
    active = None
    for ch in chunks:
        if ch["start"] <= t_local <= ch["end"]:
            active = ch
            break
    if not active:
        return

    space_w = 20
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
        # Drop shadow + thick clean stroke (no rectangular container!)
        draw.text((x + 4, y + 6), txt, font=font_sub, fill=INK, stroke_width=12, stroke_fill=INK)
        draw.text((x, y), txt, font=font_sub, fill=col, stroke_width=10, stroke_fill=INK)
        x += ww + space_w


def render_v3_frame(
    scene: dict,
    t_local: float,
    scene_dur: float,
    t_global: float,
    total_dur: float,
    meta: dict,
    loaded_images: dict,
    vignette: Image.Image,
    grad_cache: dict,
    fonts: dict,
    sub_chunks: list,
) -> Image.Image:
    stype = scene["type"]
    p_in = ease_out_back(t_local / 0.28)
    p_in2 = ease_out_back(max(0.0, (t_local - 0.14) / 0.28))
    pulse = 1.0 + 0.03 * math.sin(t_local * 6.5)

    if stype == "split_hook":
        # 100% Edge-to-Edge Split Screen (Left Teal / Right Red — ZERO borders or white margins!)
        lc = hex_to_rgb(scene["left"]["color"])
        rc = hex_to_rgb(scene["right"]["color"])
        canvas = Image.new("RGB", (W, H), lc)
        draw = ImageDraw.Draw(canvas)
        # Right half full bleed
        draw.rectangle([W // 2, 0, W, H], fill=rc)
        # Subtle dynamic diagonal sheen strips
        offset = int((t_global * 110) % 240)
        for y in range(-240, H + 240, 240):
            draw.polygon([(0, y + offset), (W // 2, y + offset - 90), (W // 2, y + offset - 40), (0, y + offset + 50)], fill=tuple(min(255, c + 12) for c in lc))
            draw.polygon([(W // 2, y + offset - 90), (W, y + offset - 180), (W, y + offset - 130), (W // 2, y + offset - 40)], fill=tuple(min(255, c + 12) for c in rc))
        # Center divider line
        draw.line([(W // 2, 0), (W // 2, H)], fill=INK, width=10)

        # Giant Kanji popping in on each full-bleed half
        draw_centered_text(draw, W // 4, 830, scene["left"]["kanji"], fonts["jp_xxl"], WHITE, stroke=14, stroke_fill=INK)
        draw_centered_text(draw, W // 4, 1110, scene["left"]["label"], fonts["vi_lg"], YELLOW, stroke=8, stroke_fill=INK)

        draw_centered_text(draw, 3 * W // 4, 830, scene["right"]["kanji"], fonts["jp_xxl"], WHITE, stroke=14, stroke_fill=INK)
        draw_centered_text(draw, 3 * W // 4, 1110, scene["right"]["label"], fonts["vi_lg"], YELLOW, stroke=8, stroke_fill=INK)

        # Bouncing VS circle
        r = int(86 * pulse * min(1.05, p_in))
        draw.ellipse([W // 2 - r, 830 - r, W // 2 + r, 830 + r], fill=YELLOW, outline=INK, width=8)
        draw_centered_text(draw, W // 2, 830, "VS", fonts["vi_lg"], INK)

        # Top punchy callout text directly over full-bleed color (no boxed frame!)
        draw_centered_text(draw, W // 2, 310, scene["top_callout"], fonts["vi_lg"], WHITE, stroke=10, stroke_fill=INK)

    elif stype == "full_art_story":
        # 100% Full-Screen 9:16 Anime Illustration + Ken Burns motion + Vignette + Floating Kanji!
        img_src = loaded_images[scene["image"]]
        canvas = crop_cover_ken_burns(img_src, t_local / max(scene_dur, 0.1), zoom_from=1.02, zoom_to=1.12)
        canvas = Image.alpha_composite(canvas.convert("RGBA"), vignette).convert("RGB")
        draw = ImageDraw.Draw(canvas)

        accent = hex_to_rgb(scene.get("accent", "#FFD60A"))
        # Top bold formula directly floating over sky vignette (NO white box!)
        draw_centered_text(draw, W // 2, 240, scene["top_callout"], fonts["vi_md"], YELLOW, stroke=8, stroke_fill=INK)
        # Giant Kanji + Radical equation floating cleanly
        draw_centered_text(draw, 260, 460, scene["kanji"], fonts["jp_xl"], WHITE, stroke=14, stroke_fill=INK)
        draw_centered_text(draw, 445, 460, "=", fonts["vi_xl"], YELLOW, stroke=8, stroke_fill=INK)
        draw_centered_mixed(draw, 735, 430, scene["equation"], fonts["vi_lg"], fonts["jp_md"], WHITE, stroke=10, stroke_fill=INK)
        draw_centered_mixed(draw, 735, 535, scene["meaning"], fonts["vi_md"], fonts["jp_sm"], accent, stroke=7, stroke_fill=INK)

    elif stype == "split_recap":
        # Full-Bleed Horizontal Split Recap (Top half Teal / Bottom half Red — ZERO outer margins!)
        tc = hex_to_rgb(scene["top"]["color"])
        bc = hex_to_rgb(scene["bottom"]["color"])
        canvas = Image.new("RGB", (W, H), tc)
        draw = ImageDraw.Draw(canvas)
        draw.rectangle([0, H // 2, W, H], fill=bc)
        draw.line([(0, H // 2), (W, H // 2)], fill=INK, width=12)
        draw_floating_particles(draw, t_global, (255, 255, 255))

        draw_centered_text(draw, W // 2, 230, scene["top_callout"], fonts["vi_lg"], YELLOW, stroke=9, stroke_fill=INK)

        # Top item
        t_item = scene["top"]
        draw_centered_text(draw, 280, 620, t_item["kanji"], fonts["jp_xl"], WHITE, stroke=14, stroke_fill=INK)
        draw_centered_mixed(draw, 720, 560, t_item["reading"], fonts["vi_lg"], fonts["jp_sm"], YELLOW, stroke=8, stroke_fill=INK)
        draw_centered_text(draw, 720, 670, t_item["meaning"], fonts["vi_lg"], WHITE, stroke=8, stroke_fill=INK)

        # Bottom item
        b_item = scene["bottom"]
        draw_centered_text(draw, 280, 1180, b_item["kanji"], fonts["jp_xl"], WHITE, stroke=14, stroke_fill=INK)
        draw_centered_mixed(draw, 720, 1120, b_item["reading"], fonts["vi_lg"], fonts["jp_sm"], YELLOW, stroke=8, stroke_fill=INK)
        draw_centered_text(draw, 720, 1230, b_item["meaning"], fonts["vi_lg"], WHITE, stroke=8, stroke_fill=INK)

    elif stype == "cta_full":
        key = "cta_grad"
        if key not in grad_cache:
            grad_cache[key] = make_gradient_bg((26, 30, 56), (16, 82, 92))
        canvas = grad_cache[key].copy()
        draw = ImageDraw.Draw(canvas)
        draw_floating_particles(draw, t_global, (120, 220, 210))

        draw_centered_text(draw, W // 2, 420, scene["top_callout"], fonts["vi_lg"], YELLOW, stroke=9, stroke_fill=INK)
        draw_centered_text(draw, W // 2, 740, scene["kanji_pair"], fonts["jp_xl"], WHITE, stroke=14, stroke_fill=INK)
        draw_centered_mixed(draw, W // 2, 1080, scene["cta_main"], fonts["vi_lg"], fonts["jp_md"], YELLOW, stroke=9, stroke_fill=INK)
        draw_centered_mixed(draw, W // 2, 1210, scene["cta_sub"], fonts["vi_md"], fonts["jp_sm"], WHITE, stroke=7, stroke_fill=INK)

    # Subtle brand watermark at top safe area (clean text, no heavy box)
    draw_centered_text(draw, W // 2, 130, f"{meta['series_tag']}  •  JLPT {meta['level']}", fonts["vi_sm"], WHITE, stroke=6, stroke_fill=INK)

    # Hormozi-style borderless subtitles
    draw_clean_hormozi_subs(draw, sub_chunks, t_local, fonts["sub"])

    # Camera shake on beat (first 0.28s)
    if scene.get("shake") and t_local < 0.28:
        decay = 1.0 - (t_local / 0.28)
        dx = int(math.sin(t_local * 90.0) * 16 * decay)
        dy = int(math.cos(t_local * 75.0) * 12 * decay)
        # Zoom slightly before shifting so shake NEVER reveals a 1px edge border!
        zoomed = canvas.resize((W + 40, H + 40), Image.Resampling.BILINEAR)
        canvas = zoomed.crop((20 - dx, 20 - dy, 20 - dx + W, 20 - dy + H))

    return canvas


def build_video_v3(script_path: str):
    base_dir = Path(script_path).resolve().parent.parent
    with open(script_path, "r", encoding="utf-8") as f:
        meta = json.load(f)

    sfx_dir = base_dir / "assets" / "sfx"
    ensure_all_sfx(str(sfx_dir))

    out_path = base_dir / meta["output"]
    out_path.parent.mkdir(parents=True, exist_ok=True)

    fonts = {
        "jp_xxl": load_font(FONT_JP_BOLD, 340),
        "jp_xl": load_font(FONT_JP_BOLD, 240),
        "jp_md": load_font(FONT_JP_BOLD, 90),
        "jp_sm": load_font(FONT_JP_BOLD, 56),
        "vi_xl": load_font(FONT_VI_BOLD, 100),
        "vi_lg": load_font(FONT_VI_BOLD, 62),
        "vi_md": load_font(FONT_VI_BOLD, 46),
        "vi_sm": load_font(FONT_VI_BOLD, 34),
        "sub": load_font(FONT_VI_BOLD, 62),
    }

    loaded_images = {}
    for sc in meta["scenes"]:
        img_rel = sc.get("image")
        if img_rel:
            p = base_dir / img_rel
            if p.exists():
                loaded_images[img_rel] = Image.open(p).convert("RGB")

    vignette = make_vignette_overlay()
    grad_cache = {}

    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)
        scene_infos = []
        t_cursor = 0.0

        print("1/3 Synthesizing crisp fast-paced voiceover...")
        for idx, sc in enumerate(meta["scenes"]):
            raw_mp3 = str(tmpdir / f"scene_{idx}.mp3")
            words, raw_dur = asyncio.run(
                synthesize_scene_audio(
                    sc["voice_text"],
                    voice=meta.get("voice", "en-US-AndrewMultilingualNeural"),
                    rate=meta.get("voice_rate", "+18%"),
                    out_mp3=raw_mp3,
                )
            )
            dur = raw_dur + 0.08  # ultra-tight zero-dead-air pacing!
            chunks = build_subtitle_chunks(words, max_words=3)
            scene_infos.append({"scene": sc, "audio_path": raw_mp3, "start": t_cursor, "dur": dur, "chunks": chunks})
            t_cursor += dur

        total_dur = t_cursor
        print(f"Total V3 video duration: {total_dur:.2f}s across {len(scene_infos)} scenes.")

        print("2/3 Mixing voice, SFX, and upbeat BGM...")
        mixed_audio = str(tmpdir / "mixed_audio.m4a")
        ffmpeg_inputs = ["-stream_loop", "-1", "-i", str(sfx_dir / "bgm.wav")]
        filter_parts = [f"[0:a]atrim=0:{total_dur:.3f},volume=0.14[bgm]"]
        mix_labels = ["[bgm]"]
        inp_idx = 1

        for info in scene_infos:
            delay_ms = int(info["start"] * 1000)
            ffmpeg_inputs += ["-i", info["audio_path"]]
            v_lbl = f"[v{inp_idx}]"
            filter_parts.append(f"[{inp_idx}:a]adelay={delay_ms}|{delay_ms},volume=1.25{v_lbl}")
            mix_labels.append(v_lbl)
            inp_idx += 1

            sfx_name = info["scene"].get("sfx")
            if sfx_name and (sfx_dir / f"{sfx_name}.wav").exists():
                ffmpeg_inputs += ["-i", str(sfx_dir / f"{sfx_name}.wav")]
                s_lbl = f"[s{inp_idx}]"
                filter_parts.append(f"[{inp_idx}:a]adelay={delay_ms}|{delay_ms},volume=0.45{s_lbl}")
                mix_labels.append(s_lbl)
                inp_idx += 1

        amix_in = "".join(mix_labels)
        filter_parts.append(f"{amix_in}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=0:normalize=0,alimiter=limit=0.95[aout]")
        subprocess.run(
            ["ffmpeg", "-y", *ffmpeg_inputs, "-filter_complex", ";".join(filter_parts), "-map", "[aout]", "-c:a", "aac", "-b:a", "192k", "-t", f"{total_dur:.3f}", mixed_audio],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        print("3/3 Rendering Full-Screen 1080x1920 @ 30fps on RTX 3050 (h264_nvenc)...")
        total_frames = int(math.ceil(total_dur * FPS))
        cmd = [
            "ffmpeg", "-y",
            "-f", "rawvideo", "-vcodec", "rawvideo", "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS), "-i", "-",
            "-i", mixed_audio,
            "-c:v", "h264_nvenc", "-preset", "p4", "-cq", "20", "-pix_fmt", "yuv420p",
            "-c:a", "copy", "-shortest", "-movflags", "+faststart",
            str(out_path),
        ]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        try:
            for f_idx in range(total_frames):
                t_global = f_idx / FPS
                cur_info = scene_infos[-1]
                for info in scene_infos:
                    if info["start"] <= t_global < info["start"] + info["dur"]:
                        cur_info = info
                        break
                t_local = max(0.0, t_global - cur_info["start"])
                frame = render_v3_frame(
                    scene=cur_info["scene"],
                    t_local=t_local,
                    scene_dur=cur_info["dur"],
                    t_global=t_global,
                    total_dur=total_dur,
                    meta=meta,
                    loaded_images=loaded_images,
                    vignette=vignette,
                    grad_cache=grad_cache,
                    fonts=fonts,
                    sub_chunks=cur_info["chunks"],
                )
                proc.stdin.write(frame.tobytes())
        finally:
            if proc.stdin:
                proc.stdin.close()
            err = proc.stderr.read().decode("utf-8", errors="ignore")
            ret = proc.wait()
            if ret != 0:
                raise RuntimeError(f"FFmpeg failed ({ret}):\n{err}")

    print(f"DONE V3! Saved to: {out_path}")


if __name__ == "__main__":
    build_video_v3(sys.argv[1])
