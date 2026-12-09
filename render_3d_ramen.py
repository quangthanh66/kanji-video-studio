import http.server
import json
import math
import socketserver
import subprocess
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

FPS = 30
CAP_W, CAP_H = 540, 960
OUT_W, OUT_H = 1080, 1920


def start_static_server(root_dir: Path):
    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(root_dir), **kwargs)

        def log_message(self, format, *args):
            pass

    httpd = socketserver.TCPServer(("127.0.0.1", 0), QuietHandler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd, port


def render_all_shots():
    scene_dir = Path("pov3d_scenes").resolve()
    out_dir = Path("assets/pov3d/ramen_spicy").resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    httpd, port = start_static_server(scene_dir)
    url = f"http://127.0.0.1:{port}/ramen_3d.html"

    shots = [
        (0, 6.2, out_dir / "shot1.mp4"),
        (1, 6.8, out_dir / "shot2.mp4"),
        (2, 6.5, out_dir / "shot3.mp4"),
    ]

    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path="/usr/bin/google-chrome",
            headless=True,
            args=[
                "--use-gl=angle",
                "--use-angle=swiftshader",
                "--enable-webgl",
                "--ignore-gpu-blocklist",
                "--no-sandbox",
            ],
        )
        page = browser.new_page(viewport={"width": CAP_W, "height": CAP_H})
        page.goto(url, wait_until="networkidle")
        page.wait_for_function("window.__READY === true", timeout=15000)

        btn_xy = page.evaluate("window.getRedButton1080()")
        print(f"Projected 3D red button center (1080x1920): {btn_xy}")

        # Update kanji_button coordinates in day12_pov3d_ramen.json automatically!
        sc_path = Path("scripts/day12_pov3d_ramen.json")
        cfg = json.loads(sc_path.read_text(encoding="utf-8"))
        cfg["scenes"][0]["kanji_button"]["x"] = btn_xy[0]
        cfg["scenes"][0]["kanji_button"]["y"] = btn_xy[1]
        cfg["scenes"][0]["kanji_button"]["size"] = 84
        sc_path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

        for shot_idx, dur, out_mp4 in shots:
            n_frames = int(math.ceil(dur * FPS))
            print(f"Rendering TRUE 3D Animation Shot {shot_idx + 1} ({n_frames} frames @ 30fps) -> {out_mp4.name}...")
            cmd = [
                "ffmpeg", "-y",
                "-f", "image2pipe", "-vcodec", "png", "-r", str(FPS), "-i", "-",
                "-vf", f"scale={OUT_W}:{OUT_H}:flags=lanczos",
                "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
                str(out_mp4),
            ]
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for fi in range(n_frames):
                t = fi / FPS
                page.evaluate(f"window.renderAt({shot_idx}, {t:.4f})")
                png_bytes = page.screenshot(type="png")
                proc.stdin.write(png_bytes)
            proc.stdin.close()
            if proc.wait() != 0:
                raise RuntimeError(f"FFmpeg failed on shot {shot_idx + 1}")
            print(f"  -> Saved {out_mp4.name} ({out_mp4.stat().st_size // 1024} KB)")

        browser.close()
    httpd.shutdown()
    print("ALL 3 TRUE 3D ANIMATED SHOTS RENDERED!")


if __name__ == "__main__":
    render_all_shots()
