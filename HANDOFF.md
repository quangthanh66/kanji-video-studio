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

## Insights check 2026-12-19 (Meta Business Suite, read only)

Combined views (IG + FB) as shown in the content table, 28-day window:

| Ep | Topic | Posted | Views | FB viewers | Likes | Shares | Avg watch |
|---|---|---|---|---|---|---|---|
| 07 | restroom 空き/使用中 | 12/12 09:52 | 1,611 | 243 | 31 | 0 | 7s |
| 08 | ryokan 土足厳禁 | 12/12 14:53 | 1,512 | 211 | 29 | 3 | 6s |
| 09 | buffet お残し | 13/12 10:24 | 2,139 | 457 | 33 | 3 | 6s |
| 10 | sushi 時価 | 14/12 07:32 | **4,306** | 300 | 59 | 13 | 6s |
| 11 | women-only car | 15/12 07:21 | 1,685 | 224 | 29 | 4 | 4s |
| 12 | toilet 流す/呼出 (42s) | 16/12 08:10 | IG 1,360 + FB native 266 | 239 | 46 | 1 | IG 17s / FB 7s |
| 13 | onsen 男/女 night remake | 17/12 07:52 | 1,862 | 236 | 8 | 0 | 7s |
| 14 | bus 整理券 (V3 pilot, 39s) | 18/12 08:10 | 519 (IG 238 + FB 281) | 260 | 20 | 4 | 8s |
| carousel | 5 Japanese signs | 13/12 19:34 | 77 | 14 | 1 | 1 | – |

Ep14 detail at ~1 day:
- **Instagram:** views tile and graph say **238** (flat after the first hour: 0→125 at ~1h, 214 at 4h, 238 at 16h),
  but **reach 1,201**, and Instagram says it reached more people than recent reels. Avg watch **16s of 39s**,
  9 saves, 2 shares, 19 likes, 0 comments, 3 new follows. Audience 52% male / 48% female, mostly 18–34.
  The 238 vs 1,201 mismatch looks like a reporting glitch (views tiles were stale before); re-check before judging.
- **Facebook (cross-post):** 281 views, 260 viewers, avg watch 8s, 2 shares, 0 saves. Retention stays near 100%
  to 0:15, 50% at 0:29, 30% at 0:36 (based on 3s+ viewers). 83.7% of watch time from recommendations.
- **Read:** the V3 walkthrough holds people who stay (best Instagram avg watch so far, 16s; FB retention 50% at 0:29),
  but the first impression did not earn a second wave. Ep13 (onsen remake) also stayed at the 1.5–2K baseline.
- **Next:** re-read Ep14 on 2026-12-21 (FB pushed Ep03 late). If IG views stay near 240 while reach is 1.2K,
  ask Meta AI / check the app's per-reel insights to settle which number is real before changing the format again.

## Insights check 2026-12-21 (read only)

- **Ep14 bus 整理券 (V3, 39s), day 3:** combined 567. IG views 243 / reach 1,203 / avg watch 16s / 9 saves / 0 comments.
  FB 286 viewers, avg 8s. IG views went 0 → 125 in the first hour, then almost flat.
  Watch time agrees with ~240 IG plays (58 min / 16s), so **238–243 is the real IG view count**.
  The 1,203 reach means people saw the reel (cover / feed) but only ~1 in 5 started it: **the first frame lost them**.
- **Ep15 ramen 食券 (posted 19/12 09:21, 28s, built outside this session):** combined 1,612. IG views 1.2K (1,245) /
  reach 1,126 / avg watch 10s / 2 saves. IG went 0 → 1,116 in the first ~75 min, then flat.
  FB 365 views, 308 viewers, avg 8s, 96.8% from recommendations, retention ~100% to 0:16 then 50% at 0:25.
  This version has **no Japanese voice** (gpu_tts.py maps Nanami/Keita to English Piper voices) and English-only bubbles.
- **Read:** both reels stop growing after the first 1–2 hours. The first push on IG decides everything.
  Ep15's opening (cash to a ramen chef, food) was started by ~110% of reach; Ep14's opening (driver + fare box) by ~20%.
  The long V3 explainer is not the problem: people who start Ep14 stay longer than any other episode.
- **Next:** keep V3's walkthrough, but the first frame must be food / money / a clear choice readable in 0.5s.
  Do not keep gpu_tts.py as is: it removes the Japanese voices (AGENTS.md bilingual standard).

## Voice engine (owner decision 2026-12-21)
- **Keep the local GPU voice** (`gpu_tts.py`, Piper ONNX on DirectML/CUDA). `render_pov3d.py` no longer calls edge-tts.
- Only English voices exist (amy = female, ryan = male); `ja-JP-*` names map to them. NPC lines are therefore voiced in
  English; Japanese stays on screen (bubble top line, signs, kanji explainer).
- `setup.ps1` downloads the two Piper models into `assets/tts/` (ignored by git); requirements gained
  onnxruntime-directml, phonemizer, espeakng-loader.
- Ep15 has two builds: `ep15_ramen_ticket` (posted 19/12) and `ep15_express_local` (built, not posted, backlog).

- **Ep16 izakaya お通し代 (2026-12-21, V3, 31.4s, GPU voice):** cold open = bill in hand showing お通し×2 ¥1,000 with the
  edamame dish, staff + friend reacting (food + money in frame 1, per the Ep15 lesson). Street at dusk, A-board sign
  お通し代 お一人様 ¥500, walk in through the 居酒屋 noren, otoshi served, kanpai, KANJI BREAKDOWN (お通し + 代, family
  席代 / 電気代 / 食事代), hanko end card 代 No.16. Not posted yet.

## Voice engine update (owner decision 2026-12-21, later the same day)
- Japanese NPC lines now use **VOICEVOX core 0.17.1 on DirectML** (`gpu_tts.py`, models in `assets/voicevox/`, ~1.8 GB,
  ignored by git; `setup.ps1` downloads them and asks you to accept the VOICEVOX terms).
  `ja-JP-NanamiNeural` -> 冥鳴ひまり (style 14), `ja-JP-KeitaNeural` -> 玄野武宏 (style 11). Piper (English) stays for Ava/narration.
- The bundled DirectML.dll is preloaded by full path (the System32 copy fails with 887A0004).
- **Every caption needs the credit line** printed after the render, e.g. `Voice: VOICEVOX:冥鳴ひまり / VOICEVOX:玄野武宏`
  (VOICEVOX terms). It is not a URL, so it fits the caption rules.
- Ep16 re-rendered with Japanese staff/friend voices (お通し代です！ / いらっしゃいませ！ / お通しです。どうぞ！ / かんぱーい！).

## Voice engine, final (owner decision 2026-12-21, evening)
- The owner preferred the original Microsoft voices after listening to 15 samples (output/voice_samples, not in git).
- **Main voices = edge-tts:** ja-JP-NanamiNeural / ja-JP-KeitaNeural for NPCs, en-US-AvaMultilingualNeural for narration
  (default when a narration line has no "voice"). Free, no account; unofficial endpoint, so it could be blocked one day.
- **Fallback only:** gpu_tts.py (VOICEVOX ja / Piper en) runs if edge-tts throws. No VOICEVOX credit needed while edge-tts works.
- Write Japanese NPC "tts" in kana when a reading is ambiguous (e.g. おとおしだいです).
- Ep16 re-rendered with Nanami / Keita / Ava; caption back to the 3-line version without the credit line.

## Insights check 2026-12-21 (Ep16 izakaya お通し, posted 09:47)
- IG: 1,269 views / 1,103 reach, avg watch 13s (of 31s), 15 likes, 6 saves, 2 shares, **0 comments**, 3 follows.
  Curve: 68 (15m) -> 365 (1h) -> 1,189 (1h30) -> 1,256 (1h45) -> 1,260 (2h), then flat.
  Meta's "usual range" band at 2h: P25 ~200, P75 ~1,255, so Ep16 sits at the TOP of the channel's normal range, not below it.
- FB: 200 views / 191 viewers, avg watch **4s**, 13 min total. FB viewers swipe away almost at once.
- Pattern again (Ep14/15/16): IG gives a ~1.1-1.3K test pool in the first 90 min, then stops unless shares/saves are high.
  Ep16 shares+saves = 8 / 1,103 reach = 0.7%. The "Comment 代" CTA got 0 comments.
- Next: the lever is sending/sharing (a reason to tag a friend), and a FB-specific first frame.

## Ep17 self-service udon セルフ (built 2026-12-21, Japan Logic structure 1:1)
- Owner: "make Ep17 exactly like Japan Logic, change nothing on your own"; rewind must be ONE smooth pass.
- Structure (46s): 0-3 cold open in the mistake (hand up waiting for a waiter, staff セルフです！, 2 customers with trays staring)
  -> 3-5 ONE rewind (`"rewind_mode": "reverse"`: cold open plays backwards, one continuous rewind sound, rolling tracking band)
  -> 5-28.5 silent walkthrough (shop front + SELF-SERVICE steps sign, tray, order, tempura, pay ¥550, free toppings, eat, 返却口)
  -> 28.5-30.5 beauty shot -> 30.5-42.5 narrated WHY explainer (steps + source line, ✓/✗) -> 42.5-46 collectible card "Follow for more".
- No WRONG/RIGHT stamps (Japan Logic has none; stamps are now optional keys), no kanji breakdown, question CTA in the caption.
- Own art, scene and script (we copy their structure, not a specific video).
