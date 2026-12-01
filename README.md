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

Open the local URL that Gradio prints. Upload a video or paste a URL, then press Process. The page shows `Assessment will appear here`. It does not score.

Local transcription is `extract_audio` and `transcribe` in `src/class_quality/audio/transcribe.py`. It needs `ffmpeg` on `PATH`. Whisper runs on this machine (`faster-whisper`, model `base`, or `WHISPER_MODEL` to choose another size). Weights may download once. Audio is not sent to a hosted API. The page does not call these functions yet.

Local visual labels are `sample_frames` in `src/class_quality/visual/frames.py`. Frames are taken on `frame_sampling_interval_seconds` from `scoring_schema.json`, across the whole file. A signal is a majority when its rate is at least `visual_majority_threshold` from that file. Face labels use OpenCV YuNet (`face_detection_yunet_2023mar.onnx`) on CPU. Lighting is the face-box luminance. Background is border uniformity. No hosted vision API. The page does not call this yet.

Hard scores are `score_hard` in `src/class_quality/scoring/hard.py`. Homework phrases count anywhere. Homework single words count only in the close, the longer of the two windows described in the schema. Visual points come from the schema bands for how many signals are a majority. The function does not score soft dimensions, call a model, or assign a class.

Soft scores are `score_soft` in `src/class_quality/scoring/soft.py`. One local call scores every soft dimension. The prompt is the schema instruction, each `prompt_guidance`, the full transcript, and the visual facts. It is not shortened. The judge is `soft_judge` in `scoring_schema.json`: Ollama tag `qwen3.6:35b` at `http://127.0.0.1:11434`, temperature 0, thinking off. If the packet does not fit the model's context, the run fails. No hosted API. The page does not call this yet.

The class is `aggregate` in `src/class_quality/scoring/aggregate.py`. It adds the dimension points, rounds half-up to the schema's decimal places, then applies `class_thresholds` in order. If the cutoff is Excellent and `face_visible` is below `visual_majority_threshold`, the class is capped at the schema's face ceiling and the evidence says so. No frames is not a face majority. A class name from the model is not an input. The page does not call this yet.

The user-facing packet is `package_output` in `src/class_quality/output.py`. It copies the class, the total, and the dimension scores from aggregation. Each dimension gets one evidence bullet taken from the hard-rule sentence or the soft judgment. A generic observation such as "good interaction" is not kept. The page does not call this yet.

```bash
PYTHONPATH=src python -m unittest tests.test_transcribe tests.test_frames tests.test_hard tests.test_soft tests.test_aggregate tests.test_output
```

Do not commit recordings, transcripts, or `.env` files. The app does not publish a public Gradio link.

## Read in this order

1. [AGENT.md](AGENT.md) — what the developer agent and the tester agent may and may not do
2. [RULES.md](RULES.md) — product rules
3. [ARCHITECTURE.md](ARCHITECTURE.md) — flow, modules, contracts
4. [scoring_schema.json](scoring_schema.json) — every weight, keyword, and cutoff
5. [PROJECT_BOARD.md](PROJECT_BOARD.md) — pickup order
6. `tickets/` — acceptance criteria for each slice

## Status

TICKET-001 is the Gradio skeleton. TICKET-002 adds local audio extraction and a timestamped transcript. TICKET-003 adds local frame sampling and visual labels. TICKET-004 scores homework and visual production from the schema. TICKET-005 scores the soft dimensions with one local judge call. TICKET-006 adds the rounded total, the class cutoff, and the face-majority ceiling. TICKET-007 packages one evidence bullet per dimension. The Gradio page still does not run the pipeline, and the labelled-recording ranking gate is not implemented.
