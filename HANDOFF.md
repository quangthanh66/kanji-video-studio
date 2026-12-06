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
5. **GPU Acceleration (automatic):** `engine_v4.py` and `engine_pov.py` pick `h264_nvenc` when `nvidia-smi` is on PATH, otherwise CPU `libx264` (`-preset fast -crf 20`). No manual edit needed on AMD/Intel machines. FFmpeg stderr goes to a temp log file (a PIPE deadlocks on Windows).
6. **Hook rule (from real FB retention data, Dec 2026):** the first frame must already show the most interesting visual plus ONE question (max 2 text blocks, no header). Something must move every ~1s. Target ~15–16s total. See section 6.

---

## 4. Quick Setup on a New Machine
One command does everything (installs Python/FFmpeg via winget if missing, venv, packages, fonts check, SFX, test render). See `AGENTS.md` section 1.
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File setup.ps1
```
Manual equivalent:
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

## 5. Progress Log & Immediate Next Steps

### Done (as of 2026-12-06)
| Channel | Episode | Script | Notes |
|---|---|---|---|
| KanjiCrack | Day 5 聞・問・閃 (gate trio) | `scripts/day05_gate_trio_v4.json` | Posted FB 5 Dec 08:02. 25.4s, old `trio_hook`. IG: 1,278 views. |
| KanjiCrack | Day 6 買・売 (buy / sell) | `scripts/day06_buy_sell_v4.json` | 16.0s, new `duel_hook`. IG: 1,076 views. |
| KanjiCrack | **Day 7 右・左 (right / left)** | `scripts/day07_right_left_v4.json` | 14.68s, `duel_hook` + `right_mouth` & `left_tool` vector arts. **IG spiked to 1,576 views (channel record!)**. |
| KanjiCrack | **Day 8 飲・飯 (drink / rice)** | `scripts/day08_drink_rice_v4.json` | 18.40s, upgraded `duel_hook` (`context_pill: TOKYO MENU TRAP`, `countdown_321: true`, alternating bounce) + `drink_thirsty` & `rice_bowl` vector arts + `COMMENT 1/2` CTA + `BONUS: 飲食` rewatch flash. Ready for 20:30 VN prime-time drop. |
| Japan Playbook | Ep 2 The Cash Tray | `scripts/ep02_cash_tray.json` | 26.2s. Images: Google Flow (Nano Banana), watermark removed with `delogo`. |

Day 6 caption (approved draft):
```
Buy or sell? 買 vs 売 🛒 Did you guess right?
買 kau = to buy → a shell (貝) at the bottom. Ancient shells were money 🐚
売 uru = to sell → its old form 賣 was literally OUT (出) + BUY (買) 📦
Bonus: 売り切れ (urikire) = sold out
Save it for your next review 📌
#kanjicrack #learnjapanese #kanji #japanese #jlpt
```

### Next
- **KanjiCrack Day 9 (`晴 Sunny · 清 Clean · 静 Quiet` or `入口 Entrance vs 出口 Exit`)**: continue the upgraded `duel_hook` (`context_pill` + `countdown_321` + `COMMENT 1/2` CTA + `bonus_flash`) once Day 8's cross-platform numbers (IG, TikTok, FB Reels) come in.
- **Check Day 8 cross-platform breakout** (IG Reels + TikTok Top Territories + FB Reels comments) vs Day 7's 1,576 IG record.
- **New Sister Channel (`Aoi-senpai • kanji60s.com`)**: 60-episode 30-day script plan written to Google Sheet tab `Aoi Kanji60s` (`gid=1293097925`); Ep. 1 V3 rendered in `../kanji60s-aoi-ep1/`.
- **Japan Playbook Ep 3 (`Automatic Taxi Doors`)**: ask the user first. The channel direction is being re-planned in a separate project (3D village game + cutscene channel), not in this repo.

## 6. Retention Lesson (FB Reels, KanjiCrack, 28 days to 5 Dec 2026)
- Every reel got ~195–290 views; 95–96% came from Facebook recommendations to non-followers. Avg watch time only 3–4s.
- Retention curve (Day 4 and Day 5 identical in shape): 100% to 0:02 → ~50–60% at 0:04 → ~27–37% at 0:06 → flat ~25% until 0:10 → ~5–8% at the end.
- Cause: the old `trio_hook` shows the SAME static info card for 0–5s (6 text blocks, only subtitles change), and the opening line is a statement, not a question. Viewers who get past 0:06 mostly stay, so the story scenes themselves work.
- Fix shipped in `engine_v4.py`:
  - `duel_hook` scene type: both kanji big from frame 0, one question (`question`, auto-fit width), "?" pills, shrinking countdown bar; header hidden.
  - `"beat_punch": true` on `v4_story`: the illustration punches (+6% scale) at each subtitle chunk.
  - Vector arts `net_shell` (買) and `sell_out` (売).
  - `trio_recap` CTA now sits right under the cards (works with 2 items).
- Keep voice lines short: Day 6 = hook ~2.5s, each story ~5s, recap ~3s → 16s.
