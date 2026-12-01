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

Open the local URL that Gradio prints. Upload a video or paste a URL, then press Process. The app shows `Assessment will appear here`. It does not score, transcribe, or sample frames.

Do not commit recordings, transcripts, or `.env` files. The app does not publish a public Gradio link.

## Read in this order

1. [AGENT.md](AGENT.md) — what the developer agent and the tester agent may and may not do
2. [RULES.md](RULES.md) — product rules
3. [ARCHITECTURE.md](ARCHITECTURE.md) — flow, modules, contracts
4. [scoring_schema.json](scoring_schema.json) — every weight, keyword, and cutoff
5. [PROJECT_BOARD.md](PROJECT_BOARD.md) — pickup order
6. `tickets/` — acceptance criteria for each slice

## Status

TICKET-001 is the Gradio skeleton only. Transcription, visual labels, scoring, and the labelled-recording ranking gate are not implemented.
