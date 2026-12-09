# HANDOFF.md — KanjiCrack 3D POV Studio (30-Episode Series)

## 1. Current Channel Strategy (Locked)
- **Channel:** **KanjiCrack** (`@kanji.crack`) — Reels / TikTok / Shorts (9:16 vertical, Full HD `1080×1920 @ 30fps`).
- **Format:** **Style 3 Stylized 3D Continuous 1-Shot POV** (inspired by everyday Japan etiquette & *Japan Logic*):
  1. Walk up in a **bright, spacious** everyday Japanese setting (`FOV 56°–58°`)
  2. Relatable **real-life mistake** + funny/awkward Style 3 NPC reaction
  3. **1-second visual Kanji breakdown** (contrasting a useful everyday Kanji pair)
  4. **Instant fix** + happy Japanese NPC response + quick saveable recap
- **Voice:** Bilingual `en-US-AvaMultilingualNeural` (English + native Japanese inline) + `ja-JP-NanamiNeural` / `ja-JP-KeitaNeural` for NPCs.
- **Character Engine:** `pov3d_scenes/style3_char.js` (audited anatomical rig: pelvis bridge, 2-segment grounded legs, shoulder→elbow→cuff→wrist→hand+thumb, clean cap/hairstyles, diverse outfits).
- **Renderer:** `render_pov3d.py` — unified portable GPU renderer (auto-detects Hardware WebGL + `h264_nvenc` / `h264_amf` / `h264_qsv` / `libx264`).

---

## 2. 30-Episode Series Progress
All 30 everyday Japan scripts live in `scripts/ep01_pull_push.json` through `scripts/ep30_first_last_train.json` (master index: `scripts/SERIES_30_PLAN.md`).

- **Completed Pilot:**
  - **Ep 01 (`scripts/ep01_pull_push.json`)** — `引` (Pull) vs `押` (Push) at Tokyo Konbini (`pov3d_scenes/konbini_pov.html`) — **Approved & ready to post!**
- **Next Episode to Build:**
  - **Ep 02 (`scripts/ep02_entrance_exit.json`)** — `入口` (Entrance) vs `出口` (Exit) at Tokyo Metro Ticket Gate (`pov3d_scenes/ep02_station_gate.html`).

---

## 3. Mandatory QA Rules (Every Episode)
1. **Spaciousness:** Minimum room width `7.5m–12m`, ceiling `≥ 3.6m`, `FOV = 56°–58°`. Never cramped.
2. **No Close-Up Face Zoom:** Camera-to-NPC distance always **`≥ 2.4m`** (ideal `2.8m–3.4m`).
3. **Anatomy & Proportions:** Always use `createStyle3Character` from `pov3d_scenes/style3_char.js`. Counters `0.68m–0.74m` high. Check 4-frame contact sheet visually before handing off.
4. **Audio / Duration QA:** `render_pov3d.py` must print `QA PASSED` (`FinalVideo >= SpeechEnd + 0.35s`). Never cut off speech.
5. **Typography:** Zero `□` tofu boxes; all mixed EN/JP text uses `draw_centered_mixed`.
6. **Posting Rules:** No URLs in captions, ≤ 5 hashtags, include Vietnamese translation, **never enable AI-content label**, manual upload only.

---

## 4. Portable GPU Render Commands (Any Windows PC with Dedicated GPU)

### First time on a brand-new PC:
```powershell
git clone https://github.com/quangthanh66/kanji-video-studio.git
cd kanji-video-studio
powershell -NoProfile -ExecutionPolicy Bypass -File setup.ps1 -SkipSmokeTest
```

### Every time you pull & render the next episode:
```bat
git pull
.\.venv\Scripts\python.exe render_pov3d.py scripts\epXX_<slug>.json
```
Output goes to `output\epXX_<slug>_pov3d.mp4` + `output\epXX_<slug>_pov3d_cover.png`.
