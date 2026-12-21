# AGENTS.md: instructions for any AI agent working in this repo

This repo produces vertical 9:16 Reels/TikTok videos for **KanjiCrack** (`@kanji.crack`) — everyday Japan **Style 3 3D Continuous 1-Shot POV** Kanji lessons in English + Japanese, rendered at **Full HD 1080×1920 @ 30fps** via `render_pov3d.py` using local dedicated GPU acceleration.

The owner is Vietnamese. **Always reply in Vietnamese**, in plain words, and explain any English or Japanese text shown on screen.

---

## 1. Portable Setup on ANY New Machine with Dedicated GPU
("setup lại môi trường", "cài đặt", "chuẩn bị máy mới", or first run on any new GPU PC)

Give the user (or run if local) this single idempotent setup command from the repo root:
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File setup.ps1
```
What `setup.ps1` automatically handles:
- Installs Python 3.12 and FFmpeg via `winget` only if missing
- Creates `.venv` and installs `requirements.txt` (`pillow`, `numpy`, `edge-tts`, `playwright`)
- Verifies Japanese & English fonts (`YuGothB.ttc`, `segoeuib.ttf`)
- Verifies Google Chrome (or installs Playwright Chromium automatically) for Hardware WebGL 3D rendering
- Auto-detects local GPU hardware encoder (`h264_nvenc` / `h264_amf` / `h264_qsv` / `libx264` fallback)
- Generates `assets/sfx/*.wav` and runs a smoke test on `scripts/ep01_pull_push.json`

---

## 2. Locked Production Standard — Style 3 3D POV (30-Episode Series)
The full 30-day episode roadmap lives in `scripts/SERIES_30_PLAN.md` and `scripts/ep01_*.json` .. `scripts/ep30_*.json`.

### Mandatory Visual & Anatomy Rules (Check on EVERY Episode)
1. **Character Style Locked (`pov3d_scenes/style3_char.js`):**
   - Always import `createStyle3Character` from `./style3_char.js` (soft-vinyl stylized 3D human with audited pelvis bridge, 2-segment legs grounded at `y = 0`, shoulder→elbow→cuff→wrist→**4-finger+anatomical thumb hand**, diverse outfits).
   - **Hand orientation:** Resting/hanging arms ALWAYS show **natural side-profile hands** (palms facing inward toward thighs, thumbs forward — default in `style3_char.js`); waving arms set `hand.rotation.y = 0` so the palm opens toward the camera.
   - **Male characters:** **100% wear one of the 6 approved hats** (`cap_clerk`, `cap_baseball`, `beanie`, `bucket`, `beret`, `chef_hat`) — never bare male hair.
   - **Female characters:** ONLY **`f_bun`** (top bun) or **`f_long`** (shoulder-length hair), with **NO front bangs**.
   - **Character staging (NO back-turned characters):** **NEVER pose any character with their back turned (`rotation.y = Math.PI`) toward the camera.** Always face characters front or 3/4 toward the viewer.
   - Never use VRM anime models, flat 2D slides, or detached floating limbs.
2. **Spacious, Airy 3D Environments (Anti-Cramped Rule):**
   - Camera vertical **FOV = `56°–58°`** (natural wide 9:16 POV).
   - Room dimensions must be **spacious**: minimum width `7.5m–12m`, ceiling `≥ 3.6m` (or open sky).
   - **Camera distance:** establishing/medium shots `2.4m–3.4m`. **Format V3 (Ep14 onward, owner approved 2026-12-18):** reaction close-ups may go to **`1.4m–1.8m`** so faces read on a phone (head + shoulders fully in frame, never cropped at the chin or forehead).
   - Counters/tables scaled logically to Style 3 characters (`0.68m–0.74m` height) so characters aren't buried up to their necks.
3. **Variety Across All 30 Episodes:**
   - Even if a venue category repeats (e.g., Konbini, Ramen, Train Station, Café, Supermarket), **change the layout, camera angle, lighting/time of day, color palette, and character cast/outfits** so every episode feels fresh.
4. **Bilingual Voice Standard:**
   - Narrator: `en-US-AvaMultilingualNeural` with native Japanese kana/kanji inline (fluent English + native Japanese pitch accent).
   - Japanese NPCs: `ja-JP-NanamiNeural` or `ja-JP-KeitaNeural`. These Microsoft voices (and Ava) come from edge-tts (free, online) and are the **main voices** (owner decision 2026-12-21). Only if edge-tts fails does `render_pov3d.py` fall back to the local GPU engines in `gpu_tts.py` (VOICEVOX for Japanese, Piper for English); if that happens it prints a VOICEVOX credit line that must then go in the caption.
   - **Format V2 (Ep08 onward, `render_format: "v2"`): no narrator at all.** Only BGM, SFX and Japanese NPC voices in speech bubbles with an English line. See `scripts/FORMAT_V2.md`.

---

## 3. Workflow When User Says "xuất video tiếp theo" (Produce Next Episode)
Because the owner always renders on a **local PC with a dedicated GPU** (fast, crisp 1080p), do NOT waste 10+ minutes rendering full 1080p video on a CPU-only cloud VM. Instead:
1. Check `scripts/SERIES_30_PLAN.md` & `HANDOFF.md` to identify the next unbuilt episode (`epXX_*.json`).
2. Show the user the episode summary (story, Kanji pair, location/layout, on-screen text, caption) if they haven't already approved starting it.
3. Build `pov3d_scenes/epXX_*.html` reusing `pov3d_scenes/style3_char.js` and obeying all spaciousness, anatomy, and lighting rules.
4. **Mandatory Visual QA before handing off**: capture a quick 4-frame contact sheet at key timestamps (`approach`, `mistake`, `breakdown`, `resolution`) and visually inspect it yourself to verify:
   - Zero face cropping (`≥ 2.4m`, or `≥ 1.4m` for V3 reaction close-ups with the whole head in frame)
   - Zero limb/cap/prop clipping or floating parts
   - Crisp readable Japanese signage (zero `□` tofu boxes)
   - Balanced, harmonious colors & spacious composition
5. Commit & push the new scene HTML (when ready for user to pull on their GPU PC) and provide the exact 1-line local GPU render command:
   ```bat
   git pull
   .\.venv\Scripts\python.exe render_pov3d.py scripts\epXX_<slug>.json
   ```
   *(On a brand-new PC, remind them to run `powershell -NoProfile -ExecutionPolicy Bypass -File setup.ps1 -SkipSmokeTest` once first.)*
6. Provide the ready-to-post caption (with Vietnamese explanation).

---

## 4. Owner's Rules
- Always reply in **Vietnamese** and explain all English/Japanese on-screen text.
- Never post, like, comment, or follow on Instagram/Facebook/TikTok automatically.
- Captions: **no website URLs**, **at most 5 hashtags**, include Vietnamese meaning, **never switch on the AI-content label**.
- Avoid sensitive words in titles/captions (depression, suicide, pervert, dead, blade…).
- Mandatory render QA: `render_pov3d.py` must print `QA PASSED` (`FinalVideo >= SpeechEnd + 0.35s`).
