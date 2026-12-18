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

_Last updated: 2026-12-13_

| Ep | Kanji | Scene HTML | Status |
|----|-------|------------|--------|
| 01 | 引 / 押 (Pull / Push) | `konbini_pov.html` | ✅ Rendered & posted |
| 02 | 入口 / 出口 (Entrance / Exit) | `ep02_station_gate.html` | ✅ Rendered & posted |
| 03 | 男 / 女 (Men / Women) | `ep03_onsen_noren.html` | ✅ Rendered & posted — **reference hit (10.4K IG / 9.7K FB)** |
| 04 | 冷 / 温 (Cold / Hot) | `ep04_vending_machine.html` | ✅ Rendered & posted |
| 05 | 開 / 閉 (Open / Close) | `ep05_elevator.html` | ✅ Rendered & posted (1.79K IG / 280 FB) |
| 06 | 無料 / 有料 (Free / Paid) | `ep06_self_checkout.html` | ✅ Rendered & posted (1.49K IG / 255 FB) |
| 07 | 空き / 使用中 (Vacant / Occupied) | `ep07_restroom_door.html` | ✅ Rendered & posted (1.27K IG / 281 FB) |
| 08 | 土足厳禁 (No shoes inside — V2 44s) | `ep08_ryokan_genkan.html` | ✅ Rendered & posted (1.25K IG / 225 FB — 44s too long: 14% avg viewed) |
| 09 | 残 / 別 — お残しは別料金 (Leftovers cost extra — V2 18.0s) | `ep09_buffet_leftovers.html` | ✅ Tightened to 18.0s & posted 13/12 10:24 AM VN (33.3% avg viewed, 296 FB in 2h) |
| C1 | 5 Japanese Signs Carousel (6 slides 4:5) | `carousels/carousel_01_5_signs/` | ✅ Built, QA'd & pushed — ready to post 17:00–20:00 VN |
| 10 | 時価 (Market price — Sushi Bar, V2 16.3s) | `ep10_sushi_jika.html` | ✅ Rebuilt after 10-reviewer pass & rendered (`output/ep10_market_price_pov3d.mp4`, QA PASSED, frame 0 = サーモン ¥500 \| 大トロ 時価 + bill ¥12,000). Post 8–10h VN, cover = frame 0 |
| 11 | 女性専用車 (Women-only car — Tokyo platform, V2 16.5s) | `ep11_women_only_car.html` | ✅ Rendered (`output/ep11_women_only_car_pov3d.mp4`, QA PASSED). Facebook experiment 1/3: upload directly to the Page with `caption_fb`, not a cross-post. Cover = frame 0 |
| 12 | 流す / 呼出 (Toilet panel: flush vs staff call — station accessible restroom, V2 16.5s) | `ep12_flush_call.html` | ✅ Rendered (`output/ep12_flush_call_pov3d.mp4`, QA PASSED). Lesson from Ep11 (IG 1.4K, 2 saves): frame 0 = a two-way choice (blue 流す | red 呼出) + end cheat-sheet 'SAVE THIS!'. Ep11's IG post went out with the FB caption for ~75 min: check the caption before posting. FB experiment: post natively with `caption_fb` |
| 13 | 男 / 女 + 本日入替 (Onsen night remake of Ep03, V2 18.5s, daily side swap twist) | `ep13_onsen_swap.html` | ✅ Rendered (`output/ep13_onsen_swap_pov3d.mp4`, QA PASSED). Decision 2026-12-17: back to the Ep10 length (16-20s) after Ep12's 42s cut held only ~40% of the video; remake the only FB-proven topic. One short caption for IG+FB |
| 11–17 | New Japan-Logic-style topic set, see `scripts/FORMAT_V2.md` | — | ⬜ Rewrite to **18–22s** V2 with Frame `0.0s` Kanji hook |
| 17–30 | see `scripts/SERIES_30_PLAN.md` | — | ⬜ Not started |

- **Verified Meta / FB AI Growth Rules (2026-12-13 — LOCKED):**
  1. **Target duration: `18–22 seconds` MAX** (Ep08 44s dropped to 14% avg viewed / 4.3% completion; Ep09 18s jumped to 33.3% avg viewed!). Never make 30–45s reels.
  2. **Frame `0.0s` Mandatory Rule:** Always visually inspect `t = 0.0s` before pushing! The **1–2 core Kanji MUST be huge, centered, and unmistakable at `t = 0.0s`**, paired immediately with the **consequence/risk** (to hold ≥ 35–38% past 3s like Ep03 Onsen).
  3. **Max 1–2 core Kanji on screen** (never 4–7 character phrases on screen; put full romaji/details in caption).
  4. **Golden Posting Slot:** **1 Reel/day at `8:00–10:00 AM` VN time** (29–32% retention vs 14–15% at 6–8 PM). Supplement 2–3x/week in the evening (`17:00–20:00` VN) with a **6-slide `4:5` Carousel** for saves/follows.
  5. **Caption formula:** Hook + 1–2 Kanji meaning + **debate question for comments** + **save/send line** (never "tag a friend" or "comment YES/NO": Meta demotes that as engagement bait) + ≤ 5 hashtags (no URLs, no AI label).
  7. **Safe zone (2026-12-14):** IG/FB UI covers the top ~270px, bottom ~420px (caption/username/audio) and the right ~120px icon column. All V2 overlays now sit in x 120–960, y 290–1450 (constants `SAFE_*` / `V2_*_Y` in `render_pov3d.py`). Ep08/09 as posted had bubbles/callouts at y≈1545–1560, partly hidden under the caption. Keep each scene's key sign out of the bubble band (y 1230–1430).
  6. **Hook text on screen:** Zero emoji in on-screen text (prevents `□` tofu boxes). Emoji are fine in captions.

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

- **Ep14 (V3 pilot, 2026-12-18):** local bus 整理券. First episode in Format V3 (scripts/FORMAT_V3.md):
  cold open with POV hand + driver/passenger reacting, step-by-step walkthrough (rear door → ticket 6 → fare board → STOP →
  pay), golden-hour beauty shot, 2D KANJI BREAKDOWN with Ava + karaoke subtitles, hanko end card "Comment 券".
  38.6s. The bus is a stylized roomy bus (3.8m wide, 2.9m roof, big windows): a real bus cannot meet the 7.5m room rule.
  Old ep14_reserved_seat (same topic as a Japan Logic reel) moved to scripts/backlog/.
