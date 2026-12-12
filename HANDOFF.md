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

_Last updated: 2026-12-12_

| Ep | Kanji | Scene HTML | Status |
|----|-------|------------|--------|
| 01 | 引 / 押 (Pull / Push) | `konbini_pov.html` | ✅ Rendered & approved |
| 02 | 入口 / 出口 (Entrance / Exit) | `ep02_station_gate.html` | ✅ Rendered (`output/ep02_entrance_exit_pov3d.mp4`) |
| 03 | 男 / 女 (Men / Women) | `ep03_onsen_noren.html` | ✅ Rendered — **reference format (10K views)** |
| 04 | 冷 / 温 (Cold / Hot) | `ep04_vending_machine.html` | ✅ Rendered (`output/ep04_cold_hot_pov3d.mp4`) |
| 05 | 開 / 閉 (Open / Close) | `ep05_elevator.html` | ✅ Rendered (`output/ep05_open_close_pov3d.mp4`) |
| 06 | 無料 / 有料 (Free / Paid) | `ep06_self_checkout.html` | 🟡 Scene built & pushed — **needs local GPU render** |
| 07 | 空き / 使用中 (Vacant / Occupied) | `ep07_restroom_door.html` | ✅ Rendered (`output/ep07_vacant_occupied_pov3d.mp4`, QA PASSED 22.5s) |
| 08 | 土足厳禁 (No shoes inside) — **first Format V2** | `ep08_ryokan_genkan.html` | ✅ Rendered (`output/ep08_shoes_off_pov3d.mp4`, 44s, no narrator) |
| 09 | お残しは別料金 (Leftovers cost extra) | `ep09_buffet_leftovers.html` | ✅ Rendered (`output/ep09_leftovers_fee_pov3d.mp4`, V2, 44s) |
| 10 | 時価 (Market price) | `ep10_sushi_jika.html` | ✅ Rendered (`output/ep10_market_price_pov3d.mp4`, V2, 44s) |
| 11–17 | New Japan-Logic-style topic set, see `scripts/FORMAT_V2.md` | — | ⏭️ Ep11 next. Old JSON for ep11–16 is the previous high-stakes set and must be rewritten to `render_format: "v2"`. New V2 scenes can reuse `pov3d_scenes/v2_kit.js` |
| 17–30 | see `scripts/SERIES_30_PLAN.md` | — | ⬜ Not started |

- **Posting status (2026-12-12):** Ep07 posted 12/12 09:52 VN (IG ~1.27K views at +4h, plateaued after ~2h; FB 228). Ep08, Ep09, Ep10 rendered, not posted yet. Plan: 1–2 reels/day, alternate ~8h and ~20h VN to test which slot works; audience country data stays locked by Meta until 100 followers.
- **Render Ep 06 now:** `.\.venv\Scripts\python.exe render_pov3d.py scripts\ep06_free_paid.json`
- **Topic rule (from Ep01–06 data):** pick high-stakes mistakes (embarrassment, privacy, fines, refusal, getting stranded), hide the outcome in the hook, and end every caption with a comment question.
- **Hook text on screen:** no emoji in `hook_en` (font has no emoji glyphs → tofu box). Emoji are fine in captions.
- **Format from Ep08 on: Format V2** (`render_format: "v2"`, spec in `scripts/FORMAT_V2.md`): ~44s, opens in the mistake + WRONG WAY, VHS rewind, correct replay with the kanji sign glowing + yellow callout, NPC bubbles (JP + EN, voiced by Nanami/Keita), RIGHT WAY, no narrator. The scene's `renderAt(t)` takes real seconds; all overlays/SFX/voices live in the JSON `v2` block.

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
