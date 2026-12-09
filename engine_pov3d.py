import asyncio
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import edge_tts
import numpy as np
from PIL import Image, ImageDraw, ImageFont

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
INK = (14, 18, 28)
YELLOW = (255, 214, 16)
RED = (234, 56, 76)
TEAL = (24, 178, 158)
ORANGE = (249, 115, 22)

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


def fit_font(draw, text, path, max_size, max_w, stroke=0, min_size=26):
    sz = max_size
    while sz > min_size:
        f = font_cached(path, sz)
        bb = draw.textbbox((0, 0), text, font=f, stroke_width=stroke)
        if (bb[2] - bb[0]) <= max_w:
            return f
        sz -= 2
    return font_cached(path, min_size)


def draw_card(draw, xy, fill=WHITE, radius=28, border_col=None, border_w=0, shadow=10):
    x0, y0, x1, y1 = [int(v) for v in xy]
    if shadow > 0:
        draw.rounded_rectangle([x0 + 6, y0 + shadow, x1 + 6, y1 + shadow], radius=radius, fill=(8, 10, 18))
    draw.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=fill, outline=border_col if border_w else None, width=border_w)


def _save_wav(path: Path, sig: np.ndarray):
    sig = np.clip(sig, -1.0, 1.0)
    data = (sig * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(data.tobytes())


def ensure_pov3d_foley(sfx_dir: Path):
    """Generates crisp Japanese shop Foley SFX (shop door chime, ticket beep, ramen sizzle)."""
    sfx_dir.mkdir(parents=True, exist_ok=True)
    bell = sfx_dir / "shop_bell.wav"
    if not bell.exists():
        dur = 0.85
        t = np.linspace(0, dur, int(SR * dur), endpoint=False)
        # Warm brass Japanese shop door chime (two-tone harmonic shimmer)
        env1 = np.exp(-t * 5.2) * np.minimum(1.0, t / 0.004)
        s1 = (0.55 * np.sin(2 * np.pi * 1318.5 * t) + 0.30 * np.sin(2 * np.pi * 2637.0 * t) + 0.15 * np.sin(2 * np.pi * 3951.0 * t)) * env1
        t2 = np.maximum(0.0, t - 0.16)
        env2 = np.where(t >= 0.16, np.exp(-t2 * 4.5) * np.minimum(1.0, t2 / 0.004), 0.0)
        s2 = (0.55 * np.sin(2 * np.pi * 1568.0 * t2) + 0.30 * np.sin(2 * np.pi * 3136.0 * t2)) * env2
        _save_wav(bell, 0.75 * (s1 + s2))

    beep = sfx_dir / "ticket_beep.wav"
    if not beep.exists():
        dur = 0.18
        t = np.linspace(0, dur, int(SR * dur), endpoint=False)
        env = np.minimum(1.0, t / 0.003) * np.minimum(1.0, (dur - t) / 0.015)
        sig = 0.65 * np.sin(2 * np.pi * 1980.0 * t) * env
        _save_wav(beep, sig)

    sizzle = sfx_dir / "ramen_sizzle.wav"
    if not sizzle.exists():
        dur = 6.0
        n = int(SR * dur)
        rng = np.random.default_rng(77)
        noise = rng.uniform(-1.0, 1.0, n)
        # High-pass-ish sizzle via simple difference + gentle crackle bursts
        hp = np.diff(noise, prepend=0.0) * 0.45
        t = np.linspace(0, dur, n, endpoint=False)
        mod = 0.65 + 0.35 * np.sin(2 * np.pi * 1.3 * t)
        fade = np.minimum(1.0, t / 0.25) * np.minimum(1.0, (dur - t) / 0.35)
        _save_wav(sizzle, hp * mod * fade * 0.28)


def get_dur(path: str) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", path],
        text=True,
    ).strip()
    return float(out)


async def synth_line(text: str, voice: str, rate: str, pitch: str, out_mp3: str, say_map=None):
    spoken = text
    if say_map:
        for k, v in say_map.items():
            spoken = spoken.replace(k, v)
    comm = edge_tts.Communicate(spoken, voice=voice, rate=rate, pitch=pitch)
    await comm.save(out_mp3)
    return get_dur(out_mp3)


def transform_pov_image(img: Image.Image, t_local: float, dur: float, cam: dict) -> Image.Image:
    """Applies smooth POV handheld breathing, zoom push-in, pan, and optional spicy shake."""
    frac = ease_in_out(min(1.0, t_local / max(dur, 0.1)))
    z0, z1 = cam.get("z0", 1.03), cam.get("z1", 1.12)
    zoom = z0 + (z1 - z0) * frac
    pan_x0, pan_x1 = cam.get("pan_x0", 0.0), cam.get("pan_x1", 0.0)
    pan_y0, pan_y1 = cam.get("pan_y0", 0.0), cam.get("pan_y1", 0.0)
    px = pan_x0 + (pan_x1 - pan_x0) * frac
    py = pan_y0 + (pan_y1 - pan_y0) * frac

    # Subtle natural handheld POV breathing sway
    sway_x = math.sin(t_local * 2.4) * 6.0
    sway_y = math.cos(t_local * 1.9) * 5.0

    # Spicy shock camera shake window
    sh_start = cam.get("shake_start")
    sh_dur = cam.get("shake_dur", 0.9)
    if sh_start is not None and sh_start <= t_local <= sh_start + sh_dur:
        st = (t_local - sh_start) / max(sh_dur, 0.05)
        amp = cam.get("shake_px", 24.0) * (1.0 - 0.55 * st)
        sway_x += math.sin(t_local * 68.0) * amp
        sway_y += math.cos(t_local * 54.0) * amp * 0.8

    iw, ih = img.size
    cw, ch = iw / zoom, ih / zoom
    cx = iw / 2.0 + px * (iw / W) + sway_x * (iw / W)
    cy = ih / 2.0 + py * (ih / H) + sway_y * (ih / H)
    x0 = max(0.0, min(iw - cw, cx - cw / 2.0))
    y0 = max(0.0, min(ih - ch, cy - ch / 2.0))
    return img.crop((int(x0), int(y0), int(x0 + cw), int(y0 + ch))).resize((W, H), Image.Resampling.BILINEAR)


def draw_speech_bubble(draw, cx, cy, speaker, text, speaker_col, t_since):
    if t_since < 0:
        return
    sp = ease_out_back(min(1.0, t_since / 0.20))
    if sp < 0.15:
        return
    f_txt = fit_font(draw, text, FONT_EN_BOLD, 48, 860) if not any(is_jp_char(c) for c in text) else font_cached(FONT_JP_BOLD, 44)
    if any(is_jp_char(c) for c in text):
        tw, th = measure_mixed(draw, text, font_cached(FONT_EN_BOLD, 44), font_cached(FONT_JP_BOLD, 44))
    else:
        bb = draw.textbbox((0, 0), text, font=f_txt)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
    bw = int(max(360, tw + 90) * min(1.02, sp))
    bh = int((th + 66) * min(1.02, sp))
    x0, y0, x1, y1 = cx - bw // 2, cy - bh // 2, cx + bw // 2, cy + bh // 2
    draw_card(draw, [x0, y0, x1, y1], fill=WHITE, radius=32, border_col=speaker_col, border_w=7, shadow=12)
    # Speaker tag pill on top-left of bubble
    if speaker:
        f_sp = font_cached(FONT_EN_BOLD, 28)
        sbb = draw.textbbox((0, 0), speaker, font=f_sp)
        sw = (sbb[2] - sbb[0]) + 42
        draw.rounded_rectangle([x0 + 26, y0 - 24, x0 + 26 + sw, y0 + 20], radius=18, fill=speaker_col, outline=INK, width=4)
        draw_centered_text(draw, x0 + 26 + sw // 2, y0 - 2, speaker, f_sp, WHITE)
    if any(is_jp_char(c) for c in text):
        draw_centered_mixed(draw, cx, cy + 4, text, font_cached(FONT_EN_BOLD, 44), font_cached(FONT_JP_BOLD, 44), INK)
    else:
        draw_centered_text(draw, cx, cy + 4, text, f_txt, INK)


class RawVideoClip:
    """Streams 1080x1920 RGB24 frames from a decoded temp file with near-zero RAM."""
    def __init__(self, video_path: str, tmp_raw: Path):
        self.frame_bytes = W * H * 3
        vf = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS}"
        subprocess.run(
            ["ffmpeg", "-y", "-i", video_path, "-vf", vf, "-f", "rawvideo", "-pix_fmt", "rgb24", str(tmp_raw)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        self.n_frames = max(1, tmp_raw.stat().st_size // self.frame_bytes)
        self.fh = open(tmp_raw, "rb")

    def get_frame(self, t_local: float) -> Image.Image:
        idx = min(self.n_frames - 1, max(0, int(t_local * FPS)))
        self.fh.seek(idx * self.frame_bytes)
        buf = self.fh.read(self.frame_bytes)
        if len(buf) < self.frame_bytes:
            return Image.new("RGB", (W, H), INK)
        return Image.frombytes("RGB", (W, H), buf)

    def close(self):
        try:
            self.fh.close()
        except Exception:
            pass


def render_pov3d_frame(shot, t_local, dur, base_img, active_line, line_elapsed, is_video=False):
    if is_video:
        canvas = base_img.copy()
        cam = shot.get("cam", {})
        sh_start = cam.get("shake_start")
        sh_dur = cam.get("shake_dur", 0.9)
        if sh_start is not None and sh_start <= t_local <= sh_start + sh_dur:
            st = (t_local - sh_start) / max(sh_dur, 0.05)
            amp = cam.get("shake_px", 24.0) * (1.0 - 0.55 * st)
            dx = int(math.sin(t_local * 68.0) * amp)
            dy = int(math.cos(t_local * 54.0) * amp * 0.8)
            zoomed = canvas.resize((W + 60, H + 60), Image.Resampling.BILINEAR)
            canvas = zoomed.crop((30 - dx, 30 - dy, 30 - dx + W, 30 - dy + H))
    else:
        canvas = transform_pov_image(base_img, t_local, dur, shot.get("cam", {}))

    # Optional spicy red heat vignette pulse
    if shot.get("heat_pulse"):
        hs = shot.get("heat_start", 0.5)
        if t_local >= hs:
            ht = t_local - hs
            alpha = 0.22 + 0.12 * abs(math.sin(ht * 9.0))
            red_tint = Image.new("RGB", (W, H), (220, 28, 38))
            canvas = Image.blend(canvas, red_tint, alpha * min(1.0, ht / 0.25))

    draw = ImageDraw.Draw(canvas)

    # Top context POV pill
    if shot.get("top_pill"):
        pt = shot["top_pill"]
        pf = fit_font(draw, pt, FONT_EN_BOLD, 38, 760)
        draw_card(draw, [W // 2 - 410, 130, W // 2 + 410, 206], fill=RED, radius=36, border_col=YELLOW, border_w=4, shadow=10)
        draw_centered_text(draw, W // 2, 168, pt, pf, WHITE)

    # Floating Kanji badge overlaid directly onto a blank button/sign in the 3D scene!
    kb = shot.get("kanji_button")
    if kb:
        if is_video:
            zoom = 1.0
        else:
            cam = shot.get("cam", {})
            frac = ease_in_out(min(1.0, t_local / max(dur, 0.1)))
            zoom = cam.get("z0", 1.03) + (cam.get("z1", 1.12) - cam.get("z0", 1.03)) * frac
        bx = int(W / 2 + (kb["x"] - W / 2) * zoom)
        by = int(H / 2 + (kb["y"] - H / 2) * zoom)
        sz = int(kb.get("size", 110) * zoom)
        draw_centered_text(draw, bx, by, kb["kanji"], font_cached(FONT_JP_BOLD, sz), WHITE, stroke=6, stroke_fill=(120, 12, 24))
        # Optional floating callout tag pointing to the button
        if kb.get("tag") and t_local >= kb.get("tag_t", 0.4):
            tp = ease_out_back(min(1.0, (t_local - kb.get("tag_t", 0.4)) / 0.25))
            tw = int(380 * tp)
            ty = by - int(140 * zoom)
            draw_card(draw, [bx - tw // 2, ty - 42, bx + tw // 2, ty + 42], fill=YELLOW, radius=24, border_col=INK, border_w=5, shadow=8)
            draw_centered_mixed(draw, bx, ty, kb["tag"], font_cached(FONT_EN_BOLD, 38), font_cached(FONT_JP_BOLD, 38), INK)

    # Animated rising steam particles for fiery ramen shot
    if shot.get("steam_particles"):
        for si in range(9):
            phase = (t_local * 0.9 + si * 0.37) % 1.0
            sx = int(560 + math.sin(t_local * 3.0 + si * 1.7) * 90 + (si - 4) * 32)
            sy = int(1240 - phase * 420)
            r = int(18 + phase * 32)
            col = (255, 240, 230)
            draw.ellipse([sx - r, sy - r, sx + r, sy + r], outline=col, width=4)

    # Impact stamp (e.g. "辛 = SPICY!!")
    st = shot.get("impact_stamp")
    if st and t_local >= st.get("t", 1.0):
        dt = t_local - st["t"]
        sp = ease_out_back(min(1.0, dt / 0.22))
        bw, bh = int(680 * sp), int(145 * sp)
        sx, sy = st.get("x", W // 2), st.get("y", 340)
        draw_card(draw, [sx - bw // 2, sy - bh // 2, sx + bw // 2, sy + bh // 2], fill=RED, radius=34, border_col=YELLOW, border_w=7, shadow=14)
        draw_centered_mixed(draw, sx, sy, st["text"], font_cached(FONT_EN_BOLD, 66), font_cached(FONT_JP_BOLD, 66), WHITE, stroke=5, stroke_fill=INK)

    # Shot 3: Crisp 2-Kanji 1-Stroke Comparison Card floating in upper empty space above Kracky!
    cmp = shot.get("compare_card")
    if cmp:
        p1 = ease_out_back(min(1.0, t_local / 0.28))
        cy = cmp.get("y", 480)
        cw, ch = int(420 * min(1.02, p1)), int(430 * min(1.02, p1))
        xs = [285, 795]
        # Left card: Spicy (辛)
        draw_card(draw, [xs[0] - cw // 2, cy - ch // 2, xs[0] + cw // 2, cy + ch // 2], fill=WHITE, radius=34, border_col=RED, border_w=8, shadow=14)
        draw_card(draw, [xs[0] - 135, cy - ch // 2 + 20, xs[0] + 135, cy - ch // 2 + 86], fill=RED, radius=20, shadow=0)
        draw_centered_text(draw, xs[0], cy - ch // 2 + 53, cmp["left_label"], font_cached(FONT_EN_BOLD, 42), WHITE)
        draw_centered_text(draw, xs[0], cy + 20, cmp["left_kanji"], font_cached(FONT_JP_BOLD, 215), INK)
        draw_centered_mixed(draw, xs[0], cy + ch // 2 - 42, cmp["left_read"], font_cached(FONT_EN_BOLD, 32), font_cached(FONT_JP_BOLD, 32), RED)

        # Right card: Happy (幸) with pulsing circle on the 1 extra top stroke!
        draw_card(draw, [xs[1] - cw // 2, cy - ch // 2, xs[1] + cw // 2, cy + ch // 2], fill=WHITE, radius=34, border_col=TEAL, border_w=8, shadow=14)
        draw_card(draw, [xs[1] - 135, cy - ch // 2 + 20, xs[1] + 135, cy - ch // 2 + 86], fill=TEAL, radius=20, shadow=0)
        draw_centered_text(draw, xs[1], cy - ch // 2 + 53, cmp["right_label"], font_cached(FONT_EN_BOLD, 42), WHITE)
        draw_centered_text(draw, xs[1], cy + 20, cmp["right_kanji"], font_cached(FONT_JP_BOLD, 215), INK)
        draw_centered_mixed(draw, xs[1], cy + ch // 2 - 42, cmp["right_read"], font_cached(FONT_EN_BOLD, 32), font_cached(FONT_JP_BOLD, 32), TEAL)

        # Highlight oval around the 1 extra horizontal stroke at top of 幸
        hx, hy = xs[1] + cmp.get("hl_dx", 0), cy + 20 + cmp.get("hl_dy", -56)
        pulse = 1.0 + 0.10 * math.sin(t_local * 12.0)
        rx, ry = int(84 * pulse), int(34 * pulse)
        draw.ellipse([hx - rx, hy - ry, hx + rx, hy + ry], outline=YELLOW, width=11)
        draw.ellipse([hx - rx, hy - ry, hx + rx, hy + ry], outline=RED, width=5)

        # Center VS badge
        draw.ellipse([W // 2 - 48, cy - 48, W // 2 + 48, cy + 48], fill=YELLOW, outline=INK, width=6)
        draw_centered_text(draw, W // 2, cy - 2, "VS", font_cached(FONT_EN_BOLD, 42), INK)

        # 1-Stroke Punchline + Share CTA pill right below cards (still above Kracky!)
        cta_y = cy + ch // 2 + 88
        draw_card(draw, [70, cta_y - 52, 1010, cta_y + 52], fill=YELLOW, radius=28, border_col=INK, border_w=6, shadow=12)
        cta_txt = cmp["cta"]
        draw_centered_text(draw, W // 2, cta_y, cta_txt, fit_font(draw, cta_txt, FONT_EN_BOLD, 44, 880), INK)

    # Active Dialogue Speech Bubble (clean bottom-safe placement so it never hides Kracky's face!)
    if active_line and active_line.get("bubble", True):
        by = shot.get("bubble_y", 1540)
        draw_speech_bubble(draw, W // 2, by, active_line.get("speaker", ""), active_line["display"], hex_to_rgb(active_line.get("color", "#EA384C")), line_elapsed)

    # Brief white cut flash at shot start if requested
    if shot.get("flash") and t_local < 0.14:
        a = 0.50 * (1.0 - t_local / 0.14)
        canvas = Image.blend(canvas, Image.new("RGB", (W, H), WHITE), a)

    return canvas


def build_pov3d_video(script_path: str):
    cfg = json.loads(Path(script_path).read_text(encoding="utf-8"))
    out_mp4 = Path(cfg["output"]).resolve()
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    sfx_dir = Path("assets/sfx")
    ensure_all_sfx(str(sfx_dir))
    ensure_pov3d_foley(sfx_dir)

    cast = cfg["cast"]
    say_map = cfg.get("say", {})

    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)
        print("1/3 Synthesizing multi-character dialogue (Japanese Chef + Tourist + Kracky)...")
        shots_meta = []
        t_cursor = 0.0
        last_speech_end = 0.0

        for si, sh in enumerate(cfg["scenes"]):
            shot_start = t_cursor
            line_cursor = float(sh.get("lead_in", 0.35))
            lines_meta = []
            for li, ln in enumerate(sh.get("lines", [])):
                actor = cast[ln["actor"]]
                mp3 = str(tmpdir / f"s{si}_l{li}.mp3")
                dur_l = asyncio.run(
                    synth_line(
                        ln["text"],
                        voice=actor["voice"],
                        rate=ln.get("rate", actor.get("rate", "+8%")),
                        pitch=ln.get("pitch", actor.get("pitch", "+0Hz")),
                        out_mp3=mp3,
                        say_map=say_map,
                    )
                )
                l_start = line_cursor + float(ln.get("gap", 0.0))
                l_end = l_start + dur_l
                lines_meta.append({
                    **ln,
                    "speaker": actor.get("label", ln["actor"]),
                    "color": actor.get("color", "#EA384C"),
                    "mp3": mp3,
                    "start_local": l_start,
                    "end_local": l_end,
                    "start_global": shot_start + l_start,
                })
                last_speech_end = max(last_speech_end, shot_start + l_end)
                line_cursor = l_end + 0.14

            tail = 0.65 if si == len(cfg["scenes"]) - 1 else float(sh.get("tail", 0.25))
            shot_dur = max(float(sh.get("min_dur", 2.0)), line_cursor + tail)
            vid_path = sh.get("video")
            clip, img = None, None
            if vid_path and os.path.exists(vid_path):
                print(f"  -> Shot {si + 1}: Using REAL 3D animated clip: {vid_path}")
                clip = RawVideoClip(vid_path, tmpdir / f"shot_{si}.rgb")
            else:
                print(f"  -> Shot {si + 1}: Using still keyframe (drop {vid_path or 'video.mp4'} to animate): {sh['image']}")
                img = Image.open(sh["image"]).convert("RGB")
            shots_meta.append({
                "scene": sh,
                "image": img,
                "clip": clip,
                "start": shot_start,
                "dur": shot_dur,
                "lines": lines_meta,
            })
            t_cursor += shot_dur

        total_dur = t_cursor
        print(f"Speech ends at {last_speech_end:.2f}s -> Total 3D POV duration: {total_dur:.2f}s")

        print("2/3 Mixing Japanese shop Foley, multi-voice dialogue, silence drop & light BGM...")
        mixed_audio = str(tmpdir / "mixed.m4a")
        ffmpeg_inputs = ["-stream_loop", "-1", "-i", str(sfx_dir / "bgm.wav")]

        # BGM with optional 0.35s dramatic silence drop on twist shot
        bgm_drops = []
        for sm in shots_meta:
            if sm["scene"].get("bgm_drop"):
                ds = max(0.0, sm["start"] - 0.15)
                de = sm["start"] + 0.28
                bgm_drops.append(f"volume=enable='between(t,{ds:.3f},{de:.3f})':volume=0")
        bgm_chain = f"[0:a]atrim=0:{total_dur:.3f},volume={cfg.get('bgm_volume', 0.16)}"
        if bgm_drops:
            bgm_chain += "," + ",".join(bgm_drops)
        filter_parts = [f"{bgm_chain}[bgm]"]
        mix_labels = ["[bgm]"]
        inp_idx = 1

        # Global / per-shot Foley & SFX events
        for sm in shots_meta:
            for fx in sm["scene"].get("sfx_events", []):
                fp = sfx_dir / f"{fx['name']}.wav"
                if fp.exists():
                    d_ms = int((sm["start"] + float(fx.get("at", 0.0))) * 1000)
                    ffmpeg_inputs += ["-i", str(fp)]
                    filter_parts.append(f"[{inp_idx}:a]adelay={d_ms}|{d_ms},volume={fx.get('vol', 0.65)}[fx{inp_idx}]")
                    mix_labels.append(f"[fx{inp_idx}]")
                    inp_idx += 1
            for ln in sm["lines"]:
                d_ms = int(ln["start_global"] * 1000)
                ffmpeg_inputs += ["-i", ln["mp3"]]
                filter_parts.append(f"[{inp_idx}:a]adelay={d_ms}|{d_ms},volume=1.35[v{inp_idx}]")
                mix_labels.append(f"[v{inp_idx}]")
                inp_idx += 1

        filter_parts.append(f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=0:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=9,aresample=48000[aout]")
        subprocess.run(
            ["ffmpeg", "-y", *ffmpeg_inputs, "-filter_complex", ";".join(filter_parts), "-map", "[aout]", "-c:a", "aac", "-b:a", "192k", "-t", f"{total_dur:.3f}", mixed_audio],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

        # Save Frame 0 cover PNG
        cover_png = out_mp4.with_name(f"{out_mp4.stem}_cover.png")
        sm0 = shots_meta[0]
        base0 = sm0["clip"].get_frame(0.1) if sm0["clip"] else sm0["image"]
        f0 = render_pov3d_frame(sm0["scene"], 0.1, sm0["dur"], base0, None, -1.0, is_video=sm0["clip"] is not None)
        f0.save(str(cover_png))

        use_nvenc = shutil.which("nvidia-smi") is not None
        vcodec = ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "20"] if use_nvenc else ["-c:v", "libx264", "-preset", "fast", "-crf", "20"]
        print(f"3/3 Rendering 3D POV Cinematic Video ({vcodec[1]})...")
        ffmpeg_log = tmpdir / "ffmpeg_err.log"
        cmd = [
            "ffmpeg", "-y",
            "-f", "rawvideo", "-vcodec", "rawvideo", "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS), "-i", "-",
            "-i", mixed_audio,
            *vcodec, "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", "-t", f"{total_dur:.3f}",
            str(out_mp4),
        ]
        n_frames = int(math.ceil(total_dur * FPS))
        try:
            with open(ffmpeg_log, "wb") as errf:
                proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=errf)
                for fi in range(n_frames):
                    t = fi / FPS
                    sm = shots_meta[-1]
                    for cand in shots_meta:
                        if cand["start"] <= t < cand["start"] + cand["dur"]:
                            sm = cand
                            break
                    t_local = max(0.0, t - sm["start"])
                    active_line, line_elapsed = None, -1.0
                    for ln in sm["lines"]:
                        if ln["start_local"] <= t_local <= ln["end_local"] + 0.18:
                            active_line = ln
                            line_elapsed = t_local - ln["start_local"]
                            break
                    base_im = sm["clip"].get_frame(t_local) if sm["clip"] else sm["image"]
                    frame = render_pov3d_frame(sm["scene"], t_local, sm["dur"], base_im, active_line, line_elapsed, is_video=sm["clip"] is not None)
                    proc.stdin.write(frame.tobytes())
                proc.stdin.close()
                if proc.wait() != 0:
                    raise RuntimeError(f"FFmpeg failed:\n{ffmpeg_log.read_text(errors='ignore')}")
        finally:
            for sm in shots_meta:
                if sm["clip"]:
                    sm["clip"].close()

    final_dur = get_dur(str(out_mp4))
    assert final_dur >= last_speech_end + 0.35, f"QA FAILED: FinalVideo={final_dur:.2f}s < SpeechEnd+0.35 ({last_speech_end + 0.35:.2f}s)"
    print(f"QA PASSED! SpeechEnd={last_speech_end:.2f}s | FinalVideo={final_dur:.2f}s (+{final_dur - last_speech_end:.2f}s clean tail)")
    print(f"DONE POV3D! Saved to: {out_mp4}")
    print(f"Cover saved to: {cover_png}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python engine_pov3d.py scripts/<file>.json")
        sys.exit(1)
    build_pov3d_video(sys.argv[1])
