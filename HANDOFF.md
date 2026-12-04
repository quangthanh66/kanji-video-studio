# KanjiCrack & Japan Playbook — Project Handoff Guide

> **Instructions for AI Agent on a new machine:** Read this entire file first before taking action. It contains all validated strategy, channel decisions, real analytics, video engine architecture, and mandatory QA rules from the previous session.

---

## 1. Active Channels & Brand Kits

### Channel A: `KanjiCrack` (Primary Kanji Learning Channel — Aligned with `Kanjio` Game)
- **Handle:** `@kanjicrack` / `@kanjicrack.jp`
- **Brand Assets:** `brand/avatar_kanjicrack_1080x1080.png`, `brand/banner_fanpage_kanjicrack_1640x624.png`
- **Language:** Global English voiceover (`en-US-AndrewMultilingualNeural`, rate `+16%` to `+17%`) teaching Japanese Kanji.
- **Validated Analytics & Evolution:**
  - **V1 (`day01_en`, 38.4s, cream grid):** IG Reels `1,223 views | 17 likes (1.39%) | 15 saves | 8 shares | 2 follows`. FB Reels flagged `"video có viền"` (borders).
  - **V2 (`day02_en`, 42.7s, "Depression"):** IG `189 views | 1 like`. Too long + `"Depression"` triggered safety/health reach throttling.
  - **V3 (`day03_en`, 20.5s, Full-Screen 9:16 Anime):** IG `~1,100 views | ~40 likes (3.64% — ~3x jump!)`. Fixed FB border warning!
  - **V4 (`engine_v4.py`, CURRENT WINNING TEMPLATE):** Combines V1's clean readable Comic Cards + V3's fast pacing (`~20–25s`) + **NO plaid/grid lines, NO cream margins** (uses rich full-bleed dark gradients per scene + drifting bokeh + upgraded Hero Hook + crisp 2D vector/chibi comic art). **Do NOT turn on AI-content label** when posting.

### Channel B: `Japan Playbook` (Japan Travel / Unspoken Rules POV Channel)
- **Handle:** `@japanplaybook`
- **Brand Assets:** `brand_japan_playbook/avatar_japan_playbook_1080x1080.png`, `brand_japan_playbook/banner_japan_playbook_1640x624.png`
- **Format (`engine_pov.py`):** 100% Full-Screen 9:16 Makoto Shinkai-style Anime POV + original RPG **`LOCAL RESPECT` HUD** (`50%` → `-50% TOURIST TRAP!` → `+100% LOCAL MOVE!`) + **`SURVIVAL JAPANESE • SAY THIS`** card at the end.
- **Status:** Episode 1 (`ep01_tipping.json` — *POV: Tipping in Japan*, 26.84s) is already getting organic views on a brand-new Page.

### Monetization Product: `Kanjio` Web Game
- **URL:** `https://kanjio.netlify.app` (Free N5 browser demo + `$9.99` VIP All-Access Pass for 2,032 JLPT N5–N1 Kanji).
- **Real Gameplay Recorder:** `kanjio_pr_studio.py` (uses Playwright + Chrome + Kanjio's own Foley audio assets to record 100% real 9:16 gameplay).

---

## 2. Master Google Sheet (30-Day Scripts)
- **Spreadsheet URL:** https://docs.google.com/spreadsheets/d/17mzhCMrtIMn84rEvVIFZsKqD9uVBvwHQOfLWD5Fb6fI/edit
- **Tab 1 (`Kịch bản 30 ngày`, gid `0`):** 30-day Kanji Storytelling plan (Days 1–30, Vietnamese reference).
- **Tab 2 (`POV Japan (30 Days)`, gid `1848494126`):** 30-day original `Japan Playbook` POV scripts (`TOURIST TRAP ❌` → `LOCAL MOVE ✅` + `SAY THIS`).

---

## 3. Mandatory Engineering & QA Rules (NON-NEGOTIABLE)
1. **Audio-Video Length QA (CRITICAL):** Always synthesize & measure voiceover duration FIRST, add at least **`+0.50s` clean tail** after the last spoken word, and run an automated `ffprobe` assertion verifying `FinalVideo >= SpeechEnd + 0.35s` so speech is **NEVER** cut off at the end.
2. **Visual QA:** Always extract 3–4 preview PNG frames with FFmpeg and visually inspect them after rendering to verify zero tofu boxes (`□`), zero text overlap, and zero white/grid borders.
3. **No Sensitive Keywords:** Avoid words like *"Depression"*, *"Pervert"*, *"Suicide"* in titles/captions/scripts on new accounts.
4. **No AI Disclosure Label Needed:** Neither V4 vector motion graphics nor 2D anime POV requires toggling Meta/TikTok's photorealistic AI label.
5. **GPU Acceleration:** Engines use FFmpeg `h264_nvenc` (NVIDIA GPU). On a machine without an NVIDIA GPU, change `h264_nvenc` to `libx264` (`-preset fast -crf 20`).

---

## 4. Quick Setup on a New Machine
```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
# Run V4 Kanji video:
.\.venv\Scripts\python.exe engine_v4.py scripts/day04_samurai_v4.json
# Run Japan Playbook POV video:
.\.venv\Scripts\python.exe engine_pov.py scripts/ep01_tipping.json
```
*(Requires FFmpeg on PATH and Windows fonts `YuGothB.ttc` & `segoeuib.ttf` — or swap font paths on macOS/Linux).*

---

## 5. Immediate Next Steps
- **For `KanjiCrack` (V4):** Produce **Day 5 (`聞 Listen vs 問 Ask`)**, **Day 6 (`買 Buy vs 売 Sell`)**, **Day 7 (`右 Right vs 左 Left`)** using `engine_v4.py` (keeping 20–25s pacing, no grid, upgraded Hero Hook).
- **For `Japan Playbook`:** Produce **Ep 2 (`The Blue Money Tray`)** and **Ep 3 (`Automatic Taxi Doors`)** using `engine_pov.py`.
