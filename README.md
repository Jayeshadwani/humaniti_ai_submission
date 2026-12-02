# Class quality assessor

Assess one 8x8 class recording as Excellent, Good, Average, or Poor, with specific evidence. Excellent must rank above Good, Good above Average, Average above Poor.

## Run

Requires Python 3.11.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

`ffmpeg` must be on `PATH` (`brew install ffmpeg` on a Mac). The soft judge also needs `OPENAI_API_KEY`. The steps are below. Do not commit the key.

## OpenAI key

The key stays on your machine. It is not written into the repo, the page, or an error message.

1. Create a key at [platform.openai.com/api-keys](https://platform.openai.com/api-keys).
2. In the repo root, copy the example file and put the key on one line. `.env` is gitignored.

```bash
cp .env.example .env
```

`.env` then looks like this, with your own key after the equals sign:

```bash
OPENAI_API_KEY=sk-your-key-here
```

Quotes are optional. `export OPENAI_API_KEY=...` on that line is also fine. A variable already set in the shell is left as it is.

3. Or skip the file and export it in the same terminal you use to start the app:

```bash
export OPENAI_API_KEY='sk-your-key-here'
```

4. Check that it is set without printing it:

```bash
test -n "$OPENAI_API_KEY" && echo "key is set" || echo "key is missing"
```

If you used only `.env`, the shell check above stays "missing" until you start the app. The app reads `.env` itself. To check the file without showing the key:

```bash
grep -q '^OPENAI_API_KEY=.\+' .env && echo "key is in .env" || echo "key is missing"
```

5. Start the app from the repo root, with the virtualenv active:

```bash
python app.py
```

6. Open the local URL Gradio prints. Upload a recording and press Process. A pasted URL is not downloaded.

If the key is missing, the page says `OpenAI API key is not configured` and does not return a class. Transcription uses the OpenAI Whisper API. Frame labels still run on this machine. The video file is not sent. A compressed audio file is sent for transcription, and the transcript plus the visual facts are sent to the soft judge.

Open the local URL that Gradio prints. Upload a class recording and press Process. The page transcribes it, labels frames, scores, and shows the class with one evidence bullet per dimension. A pasted URL is not downloaded. The page does not open a public link.

`extract_audio` and `transcribe` live in `src/class_quality/audio/transcribe.py`. `ffmpeg` must be on `PATH`. It writes a local wav, then a 32 kbps mono mp3, and sends that mp3 to `https://api.openai.com/v1/audio/transcriptions` as `whisper-1`. The video file is not sent. Render's free instance has 512 MB of RAM, so Whisper is not loaded on that machine. The same API is used locally. `OPENAI_API_KEY` is required. It is not written into the repo or an error.

Local visual labels are `sample_frames` in `src/class_quality/visual/frames.py`. Frames are taken on `frame_sampling_interval_seconds` from `scoring_schema.json`, across the whole file. A signal is a majority when its rate is at least `visual_majority_threshold` from that file. Face labels use OpenCV YuNet (`face_detection_yunet_2023mar.onnx`) on CPU. Lighting is the face-box luminance. Background is border uniformity. No hosted vision API.

Hard scores are `score_hard` in `src/class_quality/scoring/hard.py`. Homework phrases count anywhere. Homework single words count only in the close, the longer of the two windows described in the schema. Visual points come from the schema bands for how many signals are a majority. The function does not score soft dimensions, call a model, or assign a class.

Soft scores are `score_soft` in `src/class_quality/scoring/soft.py`. One call scores every soft dimension. The prompt is the schema instruction, each `prompt_guidance`, the full transcript, and the visual facts. It is not shortened. The judge is `soft_judge` in `scoring_schema.json`: `gpt-6-luna` at `https://api.openai.com/v1/responses`, reasoning effort `medium`. The request does not send temperature or `top_p`. Set `OPENAI_API_KEY` in the environment. Do not put the key in the repo, the page, or an error. The raw video is not sent. Do not call Ollama at `http://127.0.0.1:11434`. If the packet does not fit, the run fails. If the key is missing, the page shows the error and does not invent a class.

The class is `aggregate` in `src/class_quality/scoring/aggregate.py`. It adds the dimension points, rounds half-up to the schema's decimal places, then applies `class_thresholds` in order. If the cutoff is Excellent and `face_visible` is below `visual_majority_threshold`, the class is capped at the schema's face ceiling and the evidence says so. No frames is not a face majority. A class name from the model is not an input.

The user-facing packet is `package_output` in `src/class_quality/output.py`. `run` in `src/class_quality/pipeline.py` is what the page calls. Each dimension gets one evidence bullet taken from the hard-rule sentence or the soft judgment. A generic observation such as "good interaction" is not kept. While the pipeline runs, the page shows progress from transcription through packaging.

```bash
PYTHONPATH=src python -m unittest tests.test_transcribe tests.test_frames tests.test_hard tests.test_soft tests.test_aggregate tests.test_output tests.test_pipeline
```

Do not commit recordings, transcripts, or `.env` files. The app does not publish a public Gradio link.

## Deploy

`app.py` plus `requirements.txt` is a Gradio app, which is the layout a Hugging Face Space (`sdk: gradio`) or a similar host runs with `python app.py`. `packages.txt` installs `ffmpeg` on a Space.

- Do not put API keys, tokens, or `.env` in the repo. Set `OPENAI_API_KEY` in the environment of the machine that runs the app.
- Do not call Ollama at `http://127.0.0.1:11434`. The soft judge is the Responses API model named in the schema. Transcription is the OpenAI Whisper API. Frame labels stay on this machine.
- Recordings are processed on the machine that runs the app. `share` stays off unless you set a host yourself. The default bind is `127.0.0.1`. A Space can set `GRADIO_SERVER_NAME`.
- A missing file, a video with no audio, or a model failure is shown on the page. The app does not substitute Average.

## Render

The free Render web service is in [render.yaml](render.yaml). It builds the [Dockerfile](Dockerfile), which installs `ffmpeg`. The page binds to Render's `PORT` only when that variable is set. Locally it still binds to `127.0.0.1`.

The free instance has 512 MB of RAM and sleeps after 15 minutes. Transcription is the OpenAI Whisper API, so the service does not load Whisper weights. Frame labels still run there. The first request after sleep takes about a minute.

Do not put the API key in the repo. In the Render dashboard, set `OPENAI_API_KEY` on the service. A class uploaded there is stored on that machine until it sleeps, and the transcript is sent to OpenAI. Do not use a public URL for a recording you cannot share.

1. Push this branch, or merge it, so GitHub has `render.yaml`.
2. In [the Render dashboard](https://dashboard.render.com), choose **New**, then **Blueprint**.
3. Connect `Jayeshadwani/humaniti_ai_submission` and select this repo.
4. When Render asks for `OPENAI_API_KEY`, paste the key there. Do not commit it.
5. Deploy. The service URL is the Gradio page. `share` stays off.

## Read in this order

1. [AGENT.md](AGENT.md) — what the developer agent and the tester agent may and may not do
2. [RULES.md](RULES.md) — product rules
3. [ARCHITECTURE.md](ARCHITECTURE.md) — flow, modules, contracts
4. [scoring_schema.json](scoring_schema.json) — every weight, keyword, and cutoff
5. [PROJECT_BOARD.md](PROJECT_BOARD.md) — pickup order
6. `tickets/` — acceptance criteria for each slice

## Status

TICKET-001 is the Gradio skeleton. TICKET-002 adds local audio extraction and a timestamped transcript. TICKET-003 adds local frame sampling and visual labels. TICKET-004 scores homework and visual production from the schema. TICKET-005 scores the soft dimensions with one local judge call. TICKET-006 adds the rounded total, the class cutoff, and the face-majority ceiling. TICKET-007 packages one evidence bullet per dimension. TICKET-008 runs that pipeline from the upload page. TICKET-010 sends the soft dimensions to the schema's OpenAI judge. The labelled-recording ranking gate is not implemented.
