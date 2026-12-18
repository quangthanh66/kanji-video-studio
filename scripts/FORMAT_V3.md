# KanjiCrack Format V3 — learned from a frame-by-frame study of Japan Logic (2026-12-18)

Studied on Facebook (read only): 33 reels, 20K–2.3M views. Frame-by-frame review of
the ramen ticket machine reel (2.3M, 46s), the sushi wasabi reel (1.7M, 49s) and the
tattoo onsen reel (274K, 57s). The same structure appears in all three.
We learn the structure. We do NOT copy their art, characters, sets, stamp card design or videos.

## 1. Japan Logic's structure (what we saw)

| Time | Part | What is on screen |
|---|---|---|
| 0–3s | Cold open IN the mistake | POV hands doing the wrong thing in close-up (cash held out to the chef, wasabi stirred into soy, tattooed arms in the bath). 2–3 NPC faces staring straight at the camera. No narration |
| ~2s | Reaction line | NPC speech bubble right next to the speaker's head: big Japanese + small English in brackets ("先に食券を！ (ticket first!)") |
| 3–5s | Rewind | Fast whip pan + VHS glitch |
| 5–28s | Silent walkthrough of the RIGHT way, step by step | Establishing shot outside (shop front, noren, 営業中), then every step with hands: machine close-up (each button readable, with English under it), insert ¥1000, press, give ticket, chef "はい、ラーメン一丁！", eat (food close-up), empty bowl. Satisfying "life sim" pacing |
| ~28s | Beauty shot | Scenic B-roll (maple trees at night, shop exterior) as a breath before the lesson |
| 29–42s | "WHY" explainer WITH narration | Dark background. Header styled like a station sign: number + kanji + romaji ("P3 食券機 SHOKKEN MACHINE"). Big dot-matrix LED title ("THE MACHINE", "WASABI IN"). Flat illustrated cards and ✓ / ✗ comparison cards. A "SOURCE · JNTO" credibility bar. Word-by-word karaoke subtitles of the voice-over |
| 42–46s | Branded end card | Collectible "stamp rally" card No. P3 + series logo + "Follow for more" or "Comment CHECKLIST" |

Visual style: cel-shaded toon with black outlines, warm saturated palette (cream, wood,
orange, red, navy), round expressive heads. The camera sits 1–1.5m from faces: characters
fill the frame. POV hands and sleeves are visible in almost every shot.

Caption: one short POV line. Their page is FB-first.

Their numbers are also dropping: newest reels are 20K–93K versus 1–2.3M for the older ones.
Copies of this format already exist (Hamza Noman / JCL clone, 1K followers).

## 2. Why it goes viral (our reading)

1. **Frame 0 is social tension, not a sign.** Shocked faces looking AT you plus your own hands
   doing something wrong. You understand the problem with the sound off in under one second.
2. **Embodiment.** Visible hands make it "me". Close faces make reactions readable on a phone.
3. **The whole procedure, not one fact.** Viewers get a satisfying step-by-step "how it works"
   (buy, press, hand over, eat). That is why people save it before a trip.
4. **A second payoff for the brain.** The explainer gives the "why" with sources, so it feels
   trustworthy and worth sharing.
5. **A series ritual.** Numbered episodes plus a collectible stamp: follow to collect them all.
   The comment-keyword CTA ("Comment CHECKLIST") farms comments.
6. **A food or embarrassment topic that applies to almost every traveller.**

## 3. KanjiCrack V3: keep our identity, adopt the structure

Our angle stays: **the kanji on the sign is the key.** The explainer becomes a **KANJI
BREAKDOWN** (radicals → meaning), which Japan Logic does not do.

Target length about 35–40s. Their 46–57s works because the middle is a satisfying
walkthrough, not explanation. Our 42s Ep12 failed because it was slow explanation in 3D
with no new action.

| Time | Part | Our version |
|---|---|---|
| 0–3s | Cold open in the mistake | **POV hands** in shot doing the wrong thing. 2–3 NPCs **close (1.4–1.8m)**, looking at the camera, shocked. Bubble next to the speaker's head |
| 1.2s | WRONG stamp | Keep (the owner wants ĐÚNG/SAI), but smaller and to one side, so faces stay visible |
| 3–4s | Rewind | Keep the VHS rewind |
| 4–22s | Right-way walkthrough | Establishing shot, then 3–5 concrete steps with hands. The kanji sign appears IN the scene as a big readable prop with small English under it, like their machine buttons. RIGHT stamp at the success moment. Happy NPC line |
| 22–24s | Beauty shot | A short scenic shot of the venue (night street, lanterns, station at dusk) |
| 24–34s | KANJI BREAKDOWN (2D graphics, narrated) | Dark navy card with our own header (a hanko-red series tag "K13" + kanji + romaji). Big kanji, then the radicals split apart with labels (流 = 氵 water + 㐬). ✓ / ✗ cards (blue button ✓ / red button ✗). One "SOURCE" line when a fact needs it. Ava narrates one sentence at a time with **word-by-word subtitles** (edge-tts word timings) |
| 34–37s | Collectible end card | Our own design: a red **hanko** (Japanese name seal) stamp with the kanji of the episode, "KANJI CRACK No. 13 · collect all 30", and **"Comment KANJI"** |

### Graphic system (ours, not theirs)
- Explainer background: deep navy #14213d. Kanji cream #f6efe2. Accent hanko red #c8102e. Correct ✓ green #2e9e5b, wrong ✗ red #d62828.
- Kanji in Yu Gothic Bold, very large (40% of the frame width). Radicals pop out with a short scale animation.
- The header looks like a Japanese **name seal / ticket stub**, not a station sign.
- Subtitles: white bold with a black stroke, centred at y about 1150. Never below the safe line at 1450.

### 3D changes
- **Toon look:** MeshToonMaterial plus an outline (inverted hull) on characters and key props, so the 3D reads like a cartoon. Locked Style 3 proportions stay.
- **Camera:** reaction close-ups at 1.4–1.8m. The current AGENTS.md rule is ≥2.4m, so this **needs the owner's OK**.
- **POV hands** (v2_kit makePovHand) in every interaction shot: holding, pressing, giving.
- **Bubbles anchored near the speaker's head** (scene reports a screen position). Today they sit fixed at the bottom.
- Warmer, more saturated palettes. More real Japanese props with small English under them.

### Caption (owner's short format)
`<hook question> <emoji>` / `POV: <situation + consequence>.` / 5 hashtags.

## 4. Next episode candidate (Ep14, V3 pilot)

**Bus in Japan: 整理券 (seiriken, numbered boarding ticket).** You board a local bus at the
back door without taking the ticket. At the front, the fare board shows a different price for
every number, the driver stops you and the people behind you wait. Applies to most travellers
outside Tokyo (Kyoto, Nara, Hokkaido). It involves money and embarrassment, and it is a
procedure: board at the back → take 整理券 → watch your number on the board → pay at the front.

- Kanji breakdown: 整理 (sort out / arrange) + 券 (ticket); 運賃 (fare) on the board.
- ✓ / ✗ cards: "take the ticket" vs "no ticket = pay the max fare".
- No known Japan Logic reel on this topic (their 33 titles were checked via thumbnails only,
  so check again before building).

## 5. How to build a V3 episode (renderer support, added with Ep14)

`render_format: "v3"` uses the V2 renderer plus these optional keys in `v2`:
- `wrong_stamp_x/_y/_scale`, `right_stamp_x/_y/_scale`: smaller stamps placed to one side so faces stay visible.
- bubble `cx`, `cy`, `tail` ("up" | "down" | "none"), `max_w`: put the bubble next to the speaker's head
  (get the head position from the scene with `window.__proj(obj, dy)`).
- `explainer` {t0, t1, tag, word, romaji, slides[]}: full-screen 2D KANJI BREAKDOWN on navy.
  Slide types: `split` (word → parts with meaning cards + yellow result bar), `check` (✓ / ✗ cards),
  `family` (other words that share the kanji, shared kanji in hanko red).
- `narration` [{t0, text, rate}]: Ava (en-US-AvaMultilingualNeural) with word-by-word karaoke subtitles
  (edge-tts WordBoundary). Write Japanese words in **romaji** in the narration text so Ava never reads kanji
  with a Chinese reading. BGM ducks to 45% under the explainer.
- `end_card` {t0, kanji, no, meaning, cta}: hanko seal collectible card.

Scene side (`v2_kit.js`): `addOutline(root, thick)` gives the cartoon outline; `sitPose(ch)` seats a
Style 3 character (lower root.y to about 0). Reaction close-ups 1.4–1.8m are allowed from V3 (AGENTS.md).
