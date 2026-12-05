# AGENTS.md: instructions for any AI agent working in this repo

This repo makes short vertical videos (9:16 Reels/TikTok) for two channels:
- **KanjiCrack**: kanji lessons in English, rendered by `engine_v4.py`.
- **Japan Playbook**: Japan etiquette POV, rendered by `engine_pov.py`.

The owner is Vietnamese. **Always reply in Vietnamese**, in plain words, and explain any English or Japanese text shown on screen.

## 1. When the user asks to set up / reinstall the environment
("setup lại môi trường", "cài đặt", "chuẩn bị máy", "set up", or any first use on a new machine)

Do all of this yourself, without asking the user to run commands:

1. From the repo root run:
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File setup.ps1
   ```
   It is idempotent. It:
   - installs Python 3.12 and FFmpeg with `winget` only if missing
   - creates `.venv` and installs `requirements.txt`
   - checks the fonts
   - generates `assets/sfx/*.wav`
   - renders `scripts/day06_buy_sell_v4.json` as a smoke test

   It needs internet (winget, pip, edge-tts voice). Allow up to ~10 minutes.
2. If it says Python or FFmpeg is "still not on PATH", the install worked but the shell has the old PATH. Run it again in a fresh shell, or call the absolute path:
   - Python: `%LOCALAPPDATA%\Programs\Python\Python312\python.exe`
   - FFmpeg: `%LOCALAPPDATA%\Microsoft\WinGet\Links`
3. If `winget` is missing, tell the user to install "App Installer" from the Microsoft Store. This is the only manual step.
4. Check the smoke test output visually. Extract a few frames with FFmpeg and look at them:
   ```powershell
   ffmpeg -v error -y -i output\day06_en_buy_sell_v4.mp4 -vf "fps=1,scale=270:-1,tile=8x1" -frames:v 1 check.png
   ```
   Look for boxes (□) instead of Japanese, which means fonts are missing, and for overlapping text.
5. Report to the user in Vietnamese: what was installed, any warnings, and that the test video rendered.
6. Then read `HANDOFF.md`. It holds channel strategy, analytics, the progress log, the next episode to make, and the QA rules.

Requirements outside the script: Windows 10/11 and Git (already there if the repo was cloned). `kanjio_pr_studio.py` also needs Google Chrome; the video engines do not.

## 2. Making a video
- **KanjiCrack (current template, Day 6+).** Copy `scripts/day06_buy_sell_v4.json`. Scene order:
  1. `duel_hook`: the kanji are big from frame 0, with ONE question.
  2. `v4_story` (one or more), with `"beat_punch": true`.
  3. `trio_recap`.
  - New illustrations are added as a new `vector_art` kind in `draw_vector_art_card()` in `engine_v4.py`.
  - Keep it to about 15–16s. The reason, from real retention data, is in `HANDOFF.md` section 6.
- **Japan Playbook.** Copy `scripts/ep02_cash_tray.json`. Images come from Google Flow; their prompts live in `scripts/*_prompts.md`. Ask the user before making a new episode, because that channel is being re-planned.
- Render:
  ```powershell
  .\.venv\Scripts\python.exe engine_v4.py scripts\<file>.json
  ```
  The output goes to `output/`. It is git-ignored, so re-render it on each machine.
- QA after every render (mandatory, see `HANDOFF.md` section 3):
  - The automatic length check must print `QA PASSED`.
  - Look at the frame sheets.
  - Never cut off speech.
  - No tofu boxes.
  - Non-Japanese on-screen text must use the English font path. `draw_centered_text` cannot render kanji, so use `draw_centered_mixed` / `draw_mixed_left`.

## 3. Owner's rules
- Show the script, on-screen text and caption to the user BEFORE rendering a new episode, unless they already said to build it.
- Never post, like, comment or follow on Instagram or Facebook automatically. The user posts manually or through Meta Business Suite; an Instagram account was banned after automation before.
- Captions: no website URLs, at most 5 hashtags, give the Vietnamese meaning. Never switch on the AI-content label.
- Avoid sensitive words in titles and captions (depression, suicide, pervert…), because they throttle reach.
- Commit and push only when the user asks. End commit messages with the agent's co-author line if your tool adds one.
