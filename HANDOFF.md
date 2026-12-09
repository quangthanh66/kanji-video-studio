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

### Done (as of 2026-12-07)
| Channel | Episode | Script | Notes |
|---|---|---|---|
| KanjiCrack | Day 5 聞・問・閃 (gate trio) | `scripts/day05_gate_trio_v4.json` | Posted FB 5 Dec 08:02. 25.4s, old `trio_hook`. Views: see the cross-platform table below. |
| KanjiCrack | Day 6 買・売 (buy / sell) | `scripts/day06_buy_sell_v4.json` | 16.0s, new `duel_hook`. Posted FB 5 Dec 18:49. |
| KanjiCrack | **Day 7 右・左 (right / left)** | `scripts/day07_right_left_v4.json` | 14.68s, `duel_hook` + `right_mouth` & `left_tool` vector arts. Posted FB 6 Dec 09:38. **IG 1,597 views (channel record)**. |
| KanjiCrack | **Day 8 飲・飯 (drink / rice)** | `scripts/day08_drink_rice_v4.json` | 18.40s, upgraded `duel_hook` (`context_pill: TOKYO MENU TRAP`, `countdown_321: true`, alternating bounce) + `drink_thirsty` & `rice_bowl` vector arts + `COMMENT 1/2` CTA + `BONUS: 飲食` rewatch flash. Posted FB 6 Dec 18:30. Best FB avg watch so far (5s). |
| KanjiCrack | **Day 9 入口・出口 (entrance / exit)** | `scripts/day09_exit_entrance_v6.json` | Station concourse BG (`assets/bg/station_concourse.png`), yellow JR-style station signs (`sign_style: "station"`), **Kracky** chick mascot (`assets/kracky/`), 3-beat hook (question → giant 3-2-1 + `tick.wav` → reveal stamp/confetti). Posted IG 7 Dec: **1,357 views, 18 likes (1.33%), 0 comments** in 6h (plateaued after 4h). |
| KanjiCrack | **Day 10 無料・有料 (free / paid)** | `scripts/day10_free_paid_v6.json` | 16.57s, `v6` station signs + Kracky + `free_fire` & `paid_hand`. Posted IG 7 Dec: **600 views** (dropped due to identical station-sign visual template as Day 9 + slow 3-2-1 quiz hook + narrow travel topic). |
| KanjiCrack | **Day 11 忙・忘 (busy / forget)** | `scripts/day11_busy_forget_v6.json` | 17.80s, dark gradient + bokeh + Kracky. Posted IG 8 Dec: **506 views** (confirmed static-card + continuous AI-voice format has hit severe fatigue / cold-start skip-rate wall). |
| KanjiCrack | **Day 12 大・犬 (Spot the Odd Kanji #1)** | `scripts/day12_spot_dog.json` | 11.83s, **NEW FORMAT (`engine_spot.py`)** chosen by 2-team research (10 web scouts + 5 format experts): 5×7 grid mini-game (34 `大` + 1 `犬` at `D5`), 4.2s accelerating tick SFX hunt (ZERO AI voice during hunt), smooth zoom reveal + confetti, pulsing red ring around the 1 dot (`大` → `犬`), single ego comment CTA (`COMMENT YOUR TIME!`). |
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

### KanjiCrack cross-platform views (snapshot 2026-12-09)
Accounts:
- Instagram `@kanji.crack` (30 followers)
- TikTok `@kanji.crack` (3 followers, 87 likes)
- Facebook Page "Kanji Crack", read in Meta Business Suite → Insights → Content (`asset_id=1428146443724616`)

Where to read the numbers:
- IG and TikTok: the view counts on the public profile grid.
- FB: views, average watch time and the retention chart per reel.
- The TikTok account logged in on the Chrome of the main machine is a personal one, NOT `@kanji.crack`, so use the public profile.

| Day | Kanji | Hook | IG views | TikTok views | FB views | FB avg watch | FB retention at 0:03 |
|---|---|---|---|---|---|---|---|
| 1 | 恋・変 | old | 1,289 | 470 | 233 | 4s | – |
| 2 | 鬱 | old | 1,332 | 465 | 238 | 3s | – |
| 3 | 休・体 | old | 1,257 | 417 | 198 | 4s | – |
| 4 | 待・持・侍 | `trio_hook` | 291 | 314 | 299 (11 shares) | 4s | ~80% |
| 5 | 聞・問・閃 | `trio_hook` | 1,279 | 461 | 238 | 3s | ~70% |
| 6 | 買・売 | `duel_hook` | 1,107 | 409 | 246 (3 shares) | 4s | ~38% |
| 7 | 右・左 | `duel_hook` | **1,597** | 401 | 184 | 4s | ~35% |
| 8 | 飲・飯 | `duel_hook` + pill + 3-2-1 | 392 (posted 6 Dec 18:30, still growing) | 268 | 259 | **5s** | ~55% |
| 9 | 入口・出口 | `v6` station signs + Kracky | 1,357 (18 likes, 0 comments at 6h) | – | – | – | – |
| 10 | 無料・有料 | `v6` station signs + Kracky (repeat template) | 672 | – | – | – | – |
| 11 | 忙・忘 | dark cards + AI voice | 506 | – | – | – | – |
| **Total** | | | **11,079** | **3,205** | **1,895** | | |

What the numbers say:
- Instagram is the main channel, at about 1.1–1.6K views per reel on Days 1–9, but dropped sharply to 672 (Day 10) and 506 (Day 11).
- Root cause (2-team research, 9 Dec): static 2D flashcards + continuous 16–18s AI TTS trigger high 3s skip rates on IG Reels (especially muted viewers) and zero comments.
- New 7-day test strategy: **70% `Spot the Odd Kanji` (`engine_spot.py`, 10–12s pure visual mini-game, SFX-driven hunt, zero AI voice in first 6s)** to break the 500-view cold-start wall + get real comments/rewatches, paired with **30% copyright-clean `Anime Name = SPOILER`** breakdowns (`夜神 月`, `焦凍`, etc.) for fandom shares & follows.

### Next
- **Post KanjiCrack Day 12 (`Spot the Odd Kanji #1`: `大` vs `犬`, `scripts/day12_spot_dog.json`)** rendered via `engine_spot.py` and measure 48h IG views, watch time (>110% target), and comments (`D5` / speed).
- **If Day 12 lifts comments & views**, roll out the 7-day test batch: `木 vs 本` (tree/book), `待 vs 持` (wait/hold), `日 vs 目` (sun/eye), plus copyright-clean Anime Spoiler (`夜神 月` Light Yagami).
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
