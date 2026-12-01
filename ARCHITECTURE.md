# Architecture

Product: assess one 8x8 class recording as Excellent, Good, Average, or Poor, and explain why with specific evidence.

This document is the design. It is not an implementation. The developer writes the code. The scoring numbers live only in `scoring_schema.json`.

## Decision

Hybrid scoring.

- Hard signals are facts a program can check: homework was assigned or not; background, face, and lighting are each present on at least 60% of sampled frames.
- Soft signals are teaching quality and need a model: structure, individual interaction, rapport and energy, how many children were included, supporting materials.
- One weighted total, then fixed cutoffs. Excellent must come out above Good, Good above Average, Average above Poor.

No custom model training. No production platform. A small Gradio (or Streamlit) app is enough.

## Flow

```mermaid
flowchart LR
  video[Recording upload or link]
  audio[Local transcript with timestamps]
  frames[Local frame sample]
  vision[Visual labels per frame]
  hard[Hard score from schema]
  packet[Evidence packet]
  judge[One LLM call for soft scores]
  total[Weighted total and class]
  out[Class plus specific observations]

  video --> audio
  video --> frames --> vision
  audio --> hard
  vision --> hard
  audio --> packet
  vision --> packet
  packet --> judge
  hard --> total
  judge --> total --> out
```

Audio extraction, transcription, and frame grabs stay on the machine that runs the app. Only the evidence packet — transcript excerpts and visual facts, not the raw video — may go to a model, and only to a service the organiser allows.

## Modules the developer must create

Nothing under `src/` exists yet. Create this layout and do not invent a second scoring path beside it.

```text
app.py                         UI only. Calls the pipeline. No scoring rules here.
src/class_quality/
  models.py                    Transcript segment, frame signal, soft judgment.
  schema.py                    Load scoring_schema.json. Refuse to start if weights do not sum to 100.
  pipeline.py                  Orchestrates the stages below. Returns the output contract.
  audio/transcribe.py          Video to timestamped transcript. Local Whisper.
  visual/frames.py             Sample frames, then label background, face, lighting.
  scoring/hard.py              Homework and visual production only.
  scoring/soft.py              Build the judge prompt, call the model once, parse 0–5 scores.
  scoring/aggregate.py         Sum points and apply class cutoffs.
tickets/                       Already written. Do not renumber.
scoring_schema.json            Already written. Source of truth for every number.
```

| Module | Owns | Must not |
|--------|------|----------|
| `audio/transcribe.py` | Audio extract, timestamped text | Score anything, call a vision model |
| `visual/frames.py` | Frame times, three yes/no labels per frame, majority rates | Decide the class |
| `scoring/hard.py` | Homework points, visual points, the sentence of evidence for each | Call an LLM, read weights from anywhere but the schema |
| `scoring/soft.py` | One prompt, one response, five integer scores plus a quote each | Override a hard score, see the raw video |
| `scoring/aggregate.py` | Total and class id | Re-interpret the transcript |
| `pipeline.py` | Order of stages, final payload | Hide a failure by inventing a score |
| `app.py` | Upload, progress, showing the payload | Duplicate rules |

## Contracts

Transcript segment: start seconds, end seconds, text.

Frame signal: timestamp seconds, and three booleans — background clean, face visible, lighting adequate.

Soft judgment, one per soft dimension: dimension id, integer 0–5, one-sentence observation, evidence string taken from the packet (quote or timestamp).

Evidence packet sent to the model: short transcript excerpts (opening, questions, close), the visual majority line, and nothing else. Not the video file.

Model response: JSON only, one object per soft dimension, no extra dimensions. If a dimension is missing or a score is outside 0–5, the run fails. It does not guess.

Final payload:

- `class`: Excellent, Good, Average, or Poor
- `total_score`: 0–100
- `dimension_scores`: one number per dimension id in the schema
- `evidence`: at least one item per dimension, each with dimension, observation, and a concrete quote, timestamp, or visual fact

## Scoring policy

Locked in `scoring_schema.json`. Summary, so the design can be read without opening it:

| Id | Kind | Rule | Weight |
|----|------|------|--------|
| homework | hard | Yes if a schema keyword appears as a whole word or phrase. No otherwise. | 12 or 0 |
| visual_production | hard | Three signals. A signal counts only if it is true on at least 60% of sampled frames. 3 signals = 15, 2 = 10, 1 = 5, 0 = 0. No frames = 0. | up to 15 |
| structure | soft | Quality of opening and closing. 0–5, mapped by the schema. | up to 15 |
| individual_interaction | soft | Named, one-to-one questions. | up to 22 |
| rapport_energy | soft | Warmth and energy suitable for children. | up to 20 |
| engagement_breadth | soft | More than one or two children included. | up to 10 |
| supporting_materials | soft | Topic video or screen share used on purpose. | up to 6 |

Cutoffs, applied in this order: Excellent if total ≥ 80, else Good if ≥ 65, else Average if ≥ 45, else Poor.

Soft maps are the `scoring_map` on each dimension. A 5 takes the full weight. The developer does not rescale.

Sample interval for frames is 30 seconds, from the schema. The 60% majority is inclusive.

## What failure looks like

- No audio track, unreadable file, or model timeout: show the error. Do not return a class.
- Empty transcript: homework is 0, soft call still receives the visual facts, and the observation says the transcript was empty.
- Model adds a dimension or omits one: reject the response. Do not fill the gap with a 3.

## Out of scope

Training or fine-tuning. A database. Accounts. A leaderboard. Publishing recordings. A second rubric in code “for convenience”.

## Build order

Tickets 001 through 009, in that order. 002 and 003 may proceed in parallel after 001. 009 waits until a recording can be run end to end, and any threshold change comes back to the PM before it is edited in the schema.
