import asyncio
import functools
import http.server
import json
import math
import os
import shutil
import socketserver
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import edge_tts
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

KANJIO_DIST = Path(r"C:\Users\Admin\Downloads\kanjio\work\kanji-pop-site\dist")
KANJIO_AUDIO = KANJIO_DIST / "audio"
STUDIO_DIR = Path(r"C:\Users\Admin\.gemini\antigravity\scratch\kanji-video-studio")
OUT_VIDEO = STUDIO_DIR / "output" / "kanjio_pr01_real_gameplay.mp4"
CHROME_EXE = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

FONT_EN_BOLD = r"C:\Windows\Fonts\segoeuib.ttf"
W, H = 1080, 1920


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def start_local_server(directory: Path):
    handler = functools.partial(QuietHandler, directory=str(directory))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd, port


def drag_tile(page, at_idx: int, direction: str, duration_ms: int = 180):
    loc = page.locator(f'#tiles [data-at="{at_idx}"]')
    box = loc.bounding_box()
    if not box:
        return False
    cx = box["x"] + box["width"] / 2
    cy = box["y"] + box["height"] / 2
    dx = {"left": -55, "right": 55}.get(direction, 0)
    dy = {"up": -55, "down": 55}.get(direction, 0)
    page.mouse.move(cx, cy)
    page.mouse.down()
    page.mouse.move(cx + dx, cy + dy, steps=8)
    page.wait_for_timeout(duration_ms)
    page.mouse.up()
    return True


def record_real_gameplay(tmp_dir: Path):
    """Launches real Kanjio game in 9:16 mobile portrait, plays 2 fusions with 1 playful mistake, and records exact event timestamps."""
    httpd, port = start_local_server(KANJIO_DIST)
    url = f"http://127.0.0.1:{port}/"
    raw_vid_dir = tmp_dir / "pw_video"
    raw_vid_dir.mkdir(parents=True, exist_ok=True)

    events = []  # list of (timestamp_sec, sfx_type)

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=CHROME_EXE)
            # First prepare a saved state 4 moves before a fusion on Level 1 (mobile 5x7)
            ctx_prep = browser.new_context(viewport={"width": 405, "height": 720})
            pg = ctx_prep.new_page()
            pg.goto(url, wait_until="networkidle")
            pg.wait_for_function("() => window.KanjiN5 && window.KanjiN5.C && window.KanjiN5.C.levels", timeout=15000)
            prep = pg.evaluate(
                """() => {
                const E = window.KanjiN5;
                // Find a crisp 4-move sequence leading to a fusion in Level 1 (mobile 5x7)
                let s = E.fresh(1, 1266, 'mobile', {noGuide: true});
                const states = [JSON.parse(JSON.stringify(s))];
                const moves = [];
                for (let i = 0; i < 60; i++) {
                    const h = E.hint(s);
                    if (!h) break;
                    const r = E.move(s, h.at, h.dir);
                    moves.push({at: h.at, dir: h.dir, match: !!r.match, recipe: r.match ? r.match.recipe : null});
                    if (r.match) {
                        const startIdx = Math.max(0, i - 6);
                        const startState = states[startIdx];
                        // Also find a valid adjacent wrong/decoy move from startState (different from moves[startIdx])
                        const emptyIdx = startState.board.indexOf(null);
                        const er = Math.floor(emptyIdx / 5), ec = emptyIdx % 5;
                        const candidates = [];
                        const dirs = [[-1,0,'down'],[1,0,'up'],[0,-1,'right'],[0,1,'left']];
                        for (const [dr, dc, dname] of dirs) {
                            const nr = er + dr, nc = ec + dc;
                            if (nr >= 0 && nr < 7 && nc >= 0 && nc < 5) {
                                const idx = nr * 5 + nc;
                                if (idx !== moves[startIdx].at) {
                                    const testR = E.move(startState, idx, dname);
                                    if (testR && testR.moved && !testR.match) {
                                        candidates.push({at: idx, dir: dname, undoAt: emptyIdx, undoDir: {left:'right',right:'left',up:'down',down:'up'}[dname]});
                                    }
                                }
                            }
                        }
                        return {
                            fixture: JSON.stringify({
                                course: E.C.id,
                                state: startState,
                                profile: { collected: [], results: {} },
                                history: [],
                                undos: 3,
                                view: 'play',
                                sound: false,
                                lang: 'en'
                            }),
                            decoy: candidates[0] || null,
                            route: moves.slice(startIdx, i + 1),
                            recipe: r.match.recipe
                        };
                    }
                    s = r.state;
                    states.push(JSON.parse(JSON.stringify(s)));
                }
                return null;
            }"""
            )
            ctx_prep.close()
            if not prep:
                raise RuntimeError("Could not find Kanjio fusion route.")

            # Now open the REAL recording context directly on the active 5x7 board (exact 1:1 9:16 viewport = record_video_size!)
            ctx = browser.new_context(
                viewport={"width": 450, "height": 800},
                device_scale_factor=1,
                record_video_dir=str(raw_vid_dir),
                record_video_size={"width": 450, "height": 800},
            )
            page = ctx.new_page()
            t0 = time.perf_counter()
            page.goto(url, wait_until="networkidle")
            page.evaluate(
                f"""() => {{
                localStorage.setItem('kanji-pop-lang', 'en');
                localStorage.setItem('kanji-pop-n5-v1', {json.dumps(prep['fixture'])});
            }}"""
            )
            page.reload(wait_until="networkidle")
            page.wait_for_timeout(700)

            # Click Play or Begin Level if needed
            for _ in range(3):
                if page.locator('#tiles [data-at]').count() > 0 and page.locator('#tiles [data-at]').first.is_visible():
                    break
                if page.locator('[data-action="begin-level"]').is_visible():
                    page.locator('[data-action="begin-level"]').click()
                elif page.locator('#nav-play').is_visible():
                    page.locator('#nav-play').click()
                page.wait_for_timeout(500)

            page.locator('#tiles [data-at]').first.wait_for(state="visible", timeout=10000)

            # Set epic fireworks/elemental VFX & English language
            page.evaluate(
                """() => {
                if (window.KanjiI18n && window.KanjiI18n.setLang) window.KanjiI18n.setLang('en');
                if (window.KanjiExperience && window.KanjiExperience.settings) {
                    window.KanjiExperience.settings.effect = 'fireworks';
                    window.KanjiExperience.settings.pacing = 'balanced';
                }
                // Hide coach/tutorial banner at bottom so pure board + our subtitles shine cleanly
                const coach = document.getElementById('coach');
                if (coach) coach.style.display = 'none';
            }"""
            )

            # Record trim start right as board is live and clean!
            trim_start = time.perf_counter() - t0
            page.wait_for_timeout(550)

            # Live-driven gameplay loop: plays real moves via KanjiN5.hint until 2 fusions or ~15s!
            fusions_done = 0
            for step_i in range(22):
                nxt = page.evaluate(
                    """() => {
                    const raw = localStorage.getItem('kanji-pop-n5-v1');
                    if (!raw) return null;
                    const saved = JSON.parse(raw);
                    if (!saved.state || saved.state.pending) return null;
                    const h = window.KanjiN5.hint(saved.state);
                    if (!h) return null;
                    const r = window.KanjiN5.move(saved.state, h.at, h.dir);
                    return { at: h.at, dir: h.dir, match: !!r.match, recipe: r.match ? r.match.recipe : null };
                }"""
                )
                if not nxt:
                    break
                events.append((time.perf_counter() - t0 - trim_start, "slide"))
                drag_tile(page, nxt["at"], nxt["dir"], 120)
                if nxt["match"]:
                    fusions_done += 1
                    events.append((time.perf_counter() - t0 - trim_start + 0.15, "fusion"))
                    # Let Elemental Fusion VFX + Kanji Reveal Card shine!
                    page.wait_for_timeout(3800 if fusions_done == 1 else 2800)
                    if fusions_done >= 2:
                        break
                    cont = page.locator('[data-action="continue"]')
                    if cont.is_visible():
                        events.append((time.perf_counter() - t0 - trim_start, "click"))
                        cont.click()
                        page.wait_for_timeout(600)
                else:
                    page.wait_for_timeout(420)
            # Small breathing hold at the end for CTA banner
            page.wait_for_timeout(1200)

            total_play_dur = time.perf_counter() - t0 - trim_start
            video_obj = page.video
            ctx.close()
            browser.close()
            raw_webm = Path(video_obj.path())
            return raw_webm, trim_start, total_play_dur, events, prep["recipe"]
    finally:
        httpd.shutdown()


async def make_voiceover(text: str, out_mp3: Path):
    last_err = None
    for attempt in range(4):
        try:
            comm = edge_tts.Communicate(text, voice="en-US-AndrewMultilingualNeural", rate="+18%")
            await comm.save(str(out_mp3))
            return
        except Exception as e:
            last_err = e
            await asyncio.sleep(0.8 * (attempt + 1))
    raise last_err


def create_overlay_png(path: Path, top_text: str, bottom_text: str = ""):
    """Creates a crisp transparent 1080x1920 PNG with viral hook / CTA in Reels safe zones."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f_hook = ImageFont.truetype(FONT_EN_BOLD, 56)
    f_cta = ImageFont.truetype(FONT_EN_BOLD, 44)

    def draw_centered_pill(cy, lines, font, bg_rgba, text_rgb, border_rgba):
        max_w = 0
        line_h = 0
        for ln in lines:
            bb = d.textbbox((0, 0), ln, font=font)
            max_w = max(max_w, bb[2] - bb[0])
            line_h = max(line_h, bb[3] - bb[1])
        pad_x, pad_y, gap = 36, 22, 14
        bw = min(W - 80, max_w + pad_x * 2)
        bh = len(lines) * line_h + (len(lines) - 1) * gap + pad_y * 2
        x0, y0 = W // 2 - bw // 2, cy - bh // 2
        d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=28, fill=bg_rgba, outline=border_rgba, width=4)
        cur_y = y0 + pad_y
        for ln in lines:
            bb = d.textbbox((0, 0), ln, font=font)
            tw = bb[2] - bb[0]
            d.text((W // 2 - tw // 2 - bb[0], cur_y - bb[1]), ln, font=font, fill=text_rgb)
            cur_y += line_h + gap

    if top_text:
        draw_centered_pill(250, top_text.split("\n"), f_hook, (12, 16, 30, 225), (255, 218, 24, 255), (255, 218, 24, 255))
    if bottom_text:
        draw_centered_pill(1610, bottom_text.split("\n"), f_cta, (16, 185, 129, 235), (255, 255, 255, 255), (255, 255, 255, 240))

    img.save(path)


def get_dur(path: Path) -> float:
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True, check=True,
    )
    return float(res.stdout.strip())


def build_kanjio_pr_video():
    OUT_VIDEO.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        print("1/4 Generating voiceover FIRST so video is guaranteed longer than speech...")
        vo_mp3 = tmp / "vo.mp3"
        vo_text = (
            "Kanji flashcards put me to sleep, so I built this crystal sliding game! "
            "Slide matching radicals together... boom! Crystal fusion! "
            "Play Kanjio free in your browser — link in bio!"
        )
        asyncio.run(make_voiceover(vo_text, vo_mp3))
        vo_dur = get_dur(vo_mp3)
        target_dur = vo_dur + 0.55  # Always leave clean 0.55s tail after last spoken word!
        print(f"Voiceover duration: {vo_dur:.2f}s -> Target video duration: {target_dur:.2f}s")

        print("2/4 Recording 100% REAL 9:16 Kanjio gameplay via Playwright...")
        raw_webm, trim_start, play_dur, events, recipe = record_real_gameplay(tmp)
        print(f"Captured real gameplay ({play_dur:.2f}s, unlocked Kanji: {recipe}, {len(events)} Foley events)")

        print("3/4 Mixing voiceover + REAL Kanjio ASMR Foley sounds...")
        mixed_audio = tmp / "mixed.m4a"
        slide_sfx = KANJIO_AUDIO / "tile_slide.mp3"
        clink_sfx = KANJIO_AUDIO / "gem_clink.ogg"
        fusion_sfx = KANJIO_AUDIO / "bell_1.ogg"
        bgm_wav = STUDIO_DIR / "assets" / "sfx" / "bgm.wav"

        inputs = ["-i", str(vo_mp3)]
        filters = [f"[0:a]apad=whole_dur={target_dur:.3f},volume=1.15[vo]"]
        labels = ["[vo]"]
        idx = 1

        if bgm_wav.exists():
            inputs += ["-stream_loop", "-1", "-i", str(bgm_wav)]
            filters.append(f"[{idx}:a]atrim=0:{target_dur:.3f},volume=0.10[bgm]")
            labels.append("[bgm]")
            idx += 1

        for ev_t, ev_kind in events:
            if ev_t < 0 or ev_t > target_dur - 0.2:
                continue
            delay_ms = int(ev_t * 1000)
            if ev_kind == "slide" and slide_sfx.exists():
                inputs += ["-i", str(slide_sfx)]
                filters.append(f"[{idx}:a]adelay={delay_ms}|{delay_ms},volume=0.85[s{idx}]")
                labels.append(f"[s{idx}]")
                idx += 1
            elif ev_kind == "fusion" and fusion_sfx.exists():
                inputs += ["-i", str(fusion_sfx)]
                filters.append(f"[{idx}:a]adelay={delay_ms}|{delay_ms},volume=0.95[s{idx}]")
                labels.append(f"[s{idx}]")
                idx += 1
            elif ev_kind == "click" and clink_sfx.exists():
                inputs += ["-i", str(clink_sfx)]
                filters.append(f"[{idx}:a]adelay={delay_ms}|{delay_ms},volume=0.75[s{idx}]")
                labels.append(f"[s{idx}]")
                idx += 1

        filters.append(f"{''.join(labels)}amix=inputs={len(labels)}:duration=first:dropout_transition=0:normalize=0,alimiter=limit=0.95[aout]")
        subprocess.run(
            ["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(filters), "-map", "[aout]", "-c:a", "aac", "-b:a", "192k", "-t", f"{target_dur:.3f}", str(mixed_audio)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

        # Create 3 crisp timed overlay PNGs
        ov1 = tmp / "ov1.png"
        ov2 = tmp / "ov2.png"
        ov3 = tmp / "ov3.png"
        create_overlay_png(ov1, "ONLY 1 EMPTY TILE...\nCAN YOU SOLVE THIS?")
        create_overlay_png(ov2, "WAIT FOR THE\nCRYSTAL FUSION VFX!")
        create_overlay_png(ov3, "2,032 KANJI • FREE IN BROWSER", "PLAY KANJIO FREE — LINK IN BIO!")

        print("4/4 Compositing & encoding 1080x1920 MP4 on RTX 3050 (h264_nvenc)...")
        pad_needed = max(0.0, target_dur - play_dur + 0.5)
        t_mid = target_dur * 0.34
        t_cta = target_dur * 0.68
        vf = (
            f"[0:v]trim=start={trim_start:.3f},setpts=PTS-STARTPTS,"
            f"tpad=stop_mode=clone:stop_duration={pad_needed:.3f},"
            f"trim=duration={target_dur:.3f},"
            f"scale=1080:1920:flags=lanczos[base];"
            f"[base][1:v]overlay=0:0:enable='between(t,0,{t_mid:.2f})'[v1];"
            f"[v1][2:v]overlay=0:0:enable='between(t,{t_mid:.2f},{t_cta:.2f})'[v2];"
            f"[v2][3:v]overlay=0:0:enable='gte(t,{t_cta:.2f})'[vout]"
        )
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-i", str(raw_webm),
                "-i", str(ov1),
                "-i", str(ov2),
                "-i", str(ov3),
                "-i", str(mixed_audio),
                "-filter_complex", vf,
                "-map", "[vout]",
                "-map", "4:a",
                "-c:v", "h264_nvenc", "-preset", "p4", "-cq", "19", "-pix_fmt", "yuv420p", "-r", "30",
                "-c:a", "copy", "-t", f"{target_dur:.3f}", "-movflags", "+faststart",
                str(OUT_VIDEO),
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

        # Mandatory post-render QA check: verify final video is strictly longer than voiceover!
        final_dur = get_dur(OUT_VIDEO)
        if final_dur < vo_dur + 0.2:
            raise RuntimeError(f"QA FAILED: Video ({final_dur:.2f}s) shorter than voiceover ({vo_dur:.2f}s)!")
        print(f"QA PASSED! Voiceover={vo_dur:.2f}s | Final Video={final_dur:.2f}s (clean +{final_dur - vo_dur:.2f}s tail)")
        print(f"DONE! Saved REAL Kanjio Gameplay PR video to: {OUT_VIDEO}")


if __name__ == "__main__":
    build_kanjio_pr_video()
