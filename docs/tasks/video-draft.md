# Demo video draft (milestone 8)

**The script is approved (user, 2026-12-27): six scenes, these lines, about 60 seconds.** It is the plan for the video; the real video will be a recording of the app running.

![Storyboard](video-storyboard.jpg)

| Time | Scene | Line (caption or voice) |
|---|---|---|
| 0:00 | The wrong answer: a chart with rain on top (3.96, snow 3.52, sun 2.91, fog 2.90) | "I planted mistakes in this weather file. Now rain looks windiest, and that's wrong." |
| 0:12 | Upload and ask: "which kind of weather has the strongest wind?" | "I give the file to my agent and ask one question." |
| 0:25 | You approve the fixes | "The AI finds impossible values, like wind below zero. Nothing changes until I say yes." |
| 0:45 | The right answer: snow, 4.31 | "Now the answer is snow, and that's right. Code checked the number." |
| 0:55 + | The evidence: a dot chart drawn for this video, one dot per day, the ten planted mistakes in red (line and picture changed by the user on 2026-12-27) | "Now look at every day. Almost all are below 10, yet ten jump as high as 50." |
| 1:05 | Ask for more: "clean the data again: wind above 15 cannot be right, empty those cells" (line changed by the user on 2026-12-27) | "The AI missed that. I tell it, and it cleans again." |
| 1:05 + | Ask for more, after cleaning again: chart 1 (added by the user on 2026-12-27) | "Rain drops to 3.68. Snow stays on top." |
| 1:20 | The proof: the test score | "I tested the cleaning on 12 tables with planted mistakes." |

- **Length:** about 60 seconds (user, 2026-12-27; it was 90). The six lines take 25.5 seconds to say. The times in the table are from the 90-second version: keep the order, not the seconds.
- **Changed (user, 2026-12-27), after seeing the first join:** quiet parts shortened to about 3 seconds at most, and one line added to scene 5, shown on chart 1. The video is shorter than 60 seconds.
- **Why the dot chart comes first (user, 2026-12-27):** a claim needs its evidence on screen first, and the app's chart 3 never said that one row is one day.
- **GitHub limit** ([docs](https://docs.github.com/en/get-started/writing-on-github/working-with-advanced-formatting/attaching-files), read 2026-12-27): 10 MB per video on a free plan, `.mp4` with H.264 is safest.
- **Still to make:** the chart in scene 1 (label it "only the spelling fixed") and the end card. The chart needs all five kinds of weather: the picture leaves out drizzle (2.37). Scenes 3 to 5 in the picture are old screenshots; scenes 1, 2 and 6 are drawings.
- **The weather run is saved (2026-12-27, the user said yes):** 11 calls, 34,580 tokens on `qwen4-max`. The answers are in `tests/replies/recorded/weather_story`; no test uses them yet. My estimate is that about 15,000 free tokens are left, so no second run without asking.
- **To play it, free:** start the app with `EDA_AGENT_REPLIES=tests/replies/recorded/weather_story`, upload `messy_weather.csv` (a copy is in `runs/weather-rec/`, not in git), type exactly `which kind of weather has the strongest wind?`, Yes to all 6 fixes, then in the chat exactly `clean the data again: wind above 15 cannot be right, empty those cells`, Yes to all 6 cards. Any other answer or wording stops it with "stale". Played through in the real app on 2026-12-27.
- **What it shows:** first answer snow 4.31, eight fixes (six approved, two that lose no data), 6 claims checked, 0 dropped. After the second cleaning snow 4.31, rain 3.68. These match the script and the README.
- **Scene 5 has six cards, not one:** Qwen planned again from the start. Show the first card ("Empty wind cells where wind > 15") and speed up the rest.

## The tool to record it (researched 2026-12-27)

The user asked for open-source skills that let an AI agent record the video. Read from their docs only, except Screenplay, tested below:

| Tool | Stars | For | Against | Verdict |
|---|---|---|---|---|
| [Screenplay](https://github.com/gmpetrov/agent-screenplay) `agent-screenplay` 0.1.7, MIT | 155 | Agent writes steps in a JSON file; it clicks through the web app, films it, adds zooms, cursor, callouts, captions. No key. `render` re-edits without filming again. Own voice files possible | Very new (repo created 2026-11-02) | **First choice** |
| [OpenScreen](https://github.com/getopenscreen/openscreen), MIT | 10k | Runs on Windows, the user can record by hand, has an agent skill and a command line | Full app to install, unsigned `.exe`, "rough edges" | Backup |
| [aidemo](https://github.com/tandryukha/aidemo), MIT | 47 | Free offline computer voice | Developed on macOS, Windows not confirmed | Third |
| [ui-demo](https://github.com/affaan-m/ECC) in ECC, MIT | 330k for the whole collection | One text file, simple | No automatic zoom | No |
| [Agent Video Toolkit](https://github.com/digitalsamba/agent-video-toolkit), MIT | 3k | Full marketing videos | Cloud account for voices | No |

## The test (2026-12-27, the user said yes)

**Screenplay 0.1.7 works with our app.** It filmed a 21-second clip of the shop sample with saved replies, no Qwen calls: `runs/video-test/shop-test.mp4` with its step file beside it (worktree `m8-plan-video-e6a576`, not in git). 1920x1080, H.264, 4.2 MB. **The user chose Screenplay for the real video (2026-12-27);** voiceover comes later.

- **Worked:** the Yes buttons, "Send answers", scrolling, zoom, captions. Changing a caption took 8 seconds without filming again.
- **Watch out:** the app scrolls back to the step bar shortly after the fixes appear, so put `"pause": 1.5` before the first Yes. `check` skips pauses, so it fails at the second Yes; `record` works.
- **Watch out:** a strong zoom cuts off text at the side (1.25 is better than 1.6), and captions can cover the page. To end on the results, use `zoomTo` with `css=.st-key-results .part >> nth=0`, not `scroll`.
- **Size:** 21 seconds is 4.2 MB, so 60 seconds may pass GitHub's 10 MB and need stronger compression.
- **Not tested:** uploading a file (there is no upload step, so scene 2 must open with the file already chosen, as in the picture; Playwright alone can upload with `setInputFiles`, tried on 2026-12-27), typing a question, the chat, own voice files.
- **Yes buttons:** `css=:nth-match(.st-key-approve_screen label:has-text('Yes'), 1)`, then `2`, and so on.
- **Installed only in a temporary folder:** `npm install --ignore-scripts --omit=optional agent-screenplay@0.1.7`, plus `@napi-rs/canvas-win32-x64-msvc` in the version of `@napi-rs/canvas`. It used this computer's Chrome and ffmpeg through `SCREENPLAY_CHROME` and `SCREENPLAY_FFMPEG`. Never run its `init`.
- **Voice:** none built in. Either own audio files, one per line (`"audio"` on a step: MP3, WAV, M4A), or Cartesia or ElevenLabs with a key (prices not checked). Can be added with `render`, without filming again. Read in its code and guide, not tested.

## The voice (researched and tested 2026-12-27)

The user wants a free, open-source voice, or one that works with the Claude subscription. Claude itself makes no audio; the Claude skills found all call one of the tools below. This computer has no NVIDIA card, so the voice must run on the processor.

| Tool | Licence | Download | For | Against | Verdict |
|---|---|---|---|---|---|
| [Phonon 31M](https://github.com/gradium-ai/xn-ptts), package `ptts` 0.10.2 | Apache 2.0 | about 75 MB | About 100 voices, Windows package, reads numbers out; people ranked it above Kokoro ([comparison](https://micdrop.dev/blog/top-open-source-text-to-speech-models)) | New (model from October 2026) | **First choice** |
| [Kokoro](https://github.com/thewh1teagle/kokoro-onnx), package `kokoro-onnx` 0.7.0 | MIT, model Apache 2.0 | about 375 MB | Most used by far (14 million downloads a month), 54 voices | Flatter; two GPL helper packages (not in our repo) | Second |
| [Pocket TTS](https://github.com/kyutai-labs/pocket-tts) 4.0.1 | MIT | not checked | Can copy the user's own voice from a short clip | Needs PyTorch | If the user wants their own voice without recording every line |
| [edge-tts](https://github.com/rany2/edge-tts) 7.4.3 | LGPL and MIT | under 1 MB | Good Microsoft voices, no key | Not local: uses the service behind the Edge browser, not an official offer | Backup |
| Chatterbox, Qwen3-TTS | MIT, Apache 2.0 | large | Expressive, can copy a voice | Made for an NVIDIA card | No |

With a key, if all of these fail: Google Cloud (1 million characters a month free) or Azure (500,000). Our six lines are about 450 characters. ElevenLabs and Cartesia keep commercial use for paid plans ([overview by Cartesia](https://www.cartesia.ai/learn/free-text-to-speech-api)).

Claude skills looked at: `claude-demo-video` (2 stars) and `explainer-video` (29) use edge-tts, `stickman-skill` (173) uses Kokoro. None is needed: Screenplay already takes one audio file per line.

**Tested with the user's yes (2026-12-27): both work on this computer, without a key.** Samples of the first two lines, set to the same loudness, are in `runs/voice-test/`: Phonon with the voices Easton and Harper, Kokoro with Michael and Heart. The script is there too (`make.py.txt`). **The user chose Easton (2026-12-27).** All six lines are read in `runs/voice-test/easton/`.

- **Speed:** 2 to 4 seconds for two lines. The two lines last 8 to 10 seconds.
- **Installed only in a temporary folder,** with `HF_HOME` set there: `uv pip install --only-binary :all: ptts==0.10.2 kokoro-onnx==0.7.0 soundfile`. Phonon took about 200 MB in full quality, Kokoro about 340 MB.
- **The voice works in Screenplay:** one audio file per line (`"audio"` on the step, `"voice": {"enabled": true}`), then `render`. No new filming. Example: `clip-with-voice.mp4`.
- **Only checked by measuring** (length, loudness, where the speech starts): Claude cannot hear it, so the user judges the sound.
