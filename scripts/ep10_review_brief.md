# Ep10 review brief (時価, sushi bar), draft for the 10-reviewer pass

Under review: `scripts/ep10_market_price.json` (status `draft_review`). The 3D scene `pov3d_scenes/ep10_sushi_jika.html` is still the old 44s version and will be rebuilt to match the JSON after the review. Judge the plan, not the old scene timing.

## Channel facts (real data, 2026-12-14)
- Channel: KanjiCrack (@kanji.crack). IG 46 followers, FB 28. Reels are cross-posted IG→FB.
- Audience (per-reel FB country data): Philippines > Malaysia > US > India/Bangladesh/Singapore > Japan/Vietnam/Australia/Canada. 62% male, age 25–34 largest. English-speaking, mostly not Japanese speakers, many watch on mute.
- Best reel Ep03 (onsen 男/女, 22s): FB 10.5K views, 3s hold 36.6%, completion 11.4%, 39 saves, 18 shares, 4 comments, 29 new follows. FB push started ~7h after posting and climbed for 3 days. Its first frame / cover = two huge single kanji side by side (男 | 女). A "That's Chinese" comment started a thread.
- Ep08 (ryokan, 44s): 3s hold 29.0%, biggest drop at sec 3, 14% avg viewed. Ep09 (buffet, 18s): 3s hold 32.9%, 33% avg viewed, drop-off point ~0:10, 0 comments, 3 shares, 4 saves. 93–97% of views come from Recommended/Suggested (non-followers).
- No AI label on recent reels. Never switch the AI label on.

## Locked rules
- 18–22s. Frame 0.0s: the 1–2 core kanji huge, centred, with the consequence. Max 1–2 core kanji on screen. Fix (RIGHT WAY) before ~10s.
- Format V2: no narrator; Japanese NPC voices (edge-tts ja-JP-NanamiNeural / KeitaNeural) in speech bubbles with an English line; WRONG WAY stamp → VHS rewind → correct replay → RIGHT WAY.
- Safe zone: all overlays in x 120–960, y 290–1450. Bubble band y 1230–1430, callout y≈1120, WRONG stamp y≈1000, RIGHT stamp y≈560, POV pill y≈339. No emoji in on-screen text (font has none → tofu box).
- Caption: hook + 1–2 kanji meaning + debate question + tag/share line + ≤5 hashtags, no URLs, no sensitive words, Vietnamese explanation for the owner.
- Characters (AGENTS.md): male always wears one of 6 hats (cap_clerk, cap_baseball, beanie, bucket, beret, chef_hat); female only f_bun or f_long; nobody faces away from camera; camera-to-NPC ≥ 2.4m; FOV 56–58°; counters 0.68–0.74m.
- Originality: competitor "Japan Logic" (FB, 67K followers) uses the same mistake→rewind→fix structure; do not copy any of their specific scenarios (ramen ticket, wasabi sushi, shrine ladle, Shinkansen seat, escalator…), art or characters.

## Key files
- `render_pov3d.py` → `render_v2()` (how the JSON `v2` block is rendered; bubble end is auto-extended to fit the voice; QA needs final ≥ last voice end + 0.35s)
- `pov3d_scenes/v2_kit.js`, `pov3d_scenes/style3_char.js`, `pov3d_scenes/ep10_sushi_jika.html` (current scene assets: counter, glass case, chef, waitress, hanging menu tags, bill tray, geta with salmon)
- `scripts/ep09_leftovers_fee.json` (the 18s reference episode), `scripts/FORMAT_V2.md`, `HANDOFF.md`, `AGENTS.md`
