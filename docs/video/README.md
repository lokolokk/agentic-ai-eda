# The demo video

Six scenes, about 49 seconds, 1920x1080. Scene 5 opens on a dot chart drawn for the video (it says so on screen): the app has no chart with one dot per day. The script and the choices behind it: [video-draft.md](../tasks/video-draft.md). The finished file is `runs/video/agentic-eda-demo.mp4` (not in git). No Qwen calls: the app plays the saved answers.

| File | What it is |
|---|---|
| `opening-chart.html`, `end-card.html` | Scenes 1 and 6 |
| `dot-chart.html` | The evidence in scene 5, made by `dot-chart.py.txt` |
| `dot-chart.py.txt` | Draws it from the saved run, with the source of every number (`uv run python docs/video/dot-chart.py.txt`) |
| `cards.cjs` | Screenshots the three pages |
| `app.json` | The Screenplay steps for scenes 2 to 5, filmed in one take |
| `join.cjs` | Cuts the take into scenes, joins them with the cards, adds captions and the voice |

The caption lines are read from the script table in `video-draft.md`.

## Make it again

Keep the tools in a temporary folder. Never run Screenplay's `init`.

1. Install Screenplay: `npm install --ignore-scripts --omit=optional agent-screenplay@0.1.7`, plus `@napi-rs/canvas-win32-x64-msvc` in the version of `@napi-rs/canvas`.
2. Change two files of that temporary copy, in `node_modules/agent-screenplay/dist/`:
   - `drivers/web.js`, before `// ---- capture`: if `SCREENPLAY_UPLOAD` is set, `page.locator("input[type=file]").setInputFiles(...)` with it, wait for the file name, wait 2 seconds. Screenplay has no upload step.
   - `render/render.js`, after `planTake(...)`: write `plan.pieces` to `plan-pieces.json` in `loaded.takeDir`. `join.cjs` needs it to find each step in the video.
3. Read the voice with Phonon (voice Easton), one file per line: `01.wav` to `04.wav` and `06.wav` as in the script table, then for scene 5 `10.wav` ("Now look at every day. ..."), `09.wav` ("The AI missed that. ...") and `07.wav` ("Rain drops to 3.68. ...").
4. Start the app without `--env-file`, so no Qwen call is possible:

   ```
   EDA_AGENT_REPLIES=tests/replies/recorded/weather_story uv run streamlit run app/main.py --server.port 8599
   ```

5. Film, in a temporary folder with a copy of `app.json`. Set `SCREENPLAY_CHROME`, `SCREENPLAY_FFMPEG` and `SCREENPLAY_UPLOAD` (the messy weather table).

   ```
   node <screenplay>/dist/cli.js record app.json
   ```

6. Draw the cards and join (with `playwright-core` from the Screenplay folder on `NODE_PATH`):

   ```
   node docs/video/cards.cjs <cards folder>
   node docs/video/join.cjs <film folder> <cards folder> <voice folder> runs/video/agentic-eda-demo.mp4
   ```

The messy weather table comes from `uv run python -m eval.full run --version ab --cleaners rules --tables seattle-weather --seeds 14`.

## Check before using it

- A still from every scene and from both sides of every cut: captions readable, no card cut through its text, "Saved replies from weather_story" visible, every number as in the script.
- Each voice line sits in its own scene (`join.cjs` stops if one runs past it).
- No quiet part longer than about 3 seconds: `ffmpeg -i <video> -af silencedetect=noise=-45dB:d=1 -f null -`.
- Under 10 MB, H.264.
