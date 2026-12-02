# Architecture

Product: assess one 8x8 class recording as Excellent, Good, Average, or Poor, and explain why with specific evidence.

This document is the design. It is not an implementation. The developer writes the code. The scoring numbers live only in `scoring_schema.json`.

## Decision

Hybrid scoring.

- Hard signals are facts a program can check. Homework is yes or no, under the phrase and close-window rules in the schema. Background, face, and lighting each count only when present on at least 60% of frames sampled uniformly across the whole class.
- Soft signals are teaching quality and need one hosted model, `gpt-6-luna` at reasoning effort `medium`: structure, individual interaction, rapport and energy, how many children were included, supporting materials.
- One weighted total, rounded half-up to two decimals, then fixed cutoffs. If the face is not a majority, the result cannot be Excellent and is capped at Good.
- On the labelled recordings, the final classes must rank Excellent above Good, above Average, above Poor. That order is a submit gate. The written feedback sheet is not ground truth.

No custom model training. No production platform. A small Gradio (or Streamlit) app is enough. Whisper and frame labels stay local. The soft judge is the hosted model named in `soft_judge`.

## Flow

```mermaid
flowchart LR
  video[Recording upload or link]
  audio[Local transcript with timestamps]
  frames[Uniform local frame sample]
  vision[Local visual labels per frame]
  hard[Hard score from schema]
  judge[gpt-6-luna on the full transcript]
  total[Rounded total, cutoff, face ceiling]
  out[Class plus specific observations]

  video --> audio
  video --> frames --> vision
  audio --> hard
  vision --> hard
  audio --> judge
  vision --> judge
  hard --> total
  judge --> total --> out
```

Audio extraction, transcription, frame grabs, and visual labels stay on the machine that runs the app. The soft judge is `gpt-6-luna` at `https://api.openai.com/v1/responses`, with reasoning effort `medium`. Do not send temperature or `top_p`. The key is `OPENAI_API_KEY` from the environment. Do not call Ollama or Chat Completions. The judge receives the full transcript plus the visual facts, not the raw video. If that does not fit, fail the run. Do not drop the ending.

## Modules the developer must create

Nothing under `src/` exists yet. Create this layout and do not invent a second scoring path beside it.

```text
app.py                         UI only. Calls the pipeline. No scoring rules here.
src/class_quality/
  models.py                    Transcript segment, frame signal, soft judgment.
  schema.py                    Load scoring_schema.json. Refuse to start if weights do not sum to 100.
  pipeline.py                  Orchestrates the stages below. Returns the output contract.
  audio/transcribe.py          Video to timestamped transcript. Local Whisper.
  visual/frames.py             Sample frames uniformly, then label background, face, lighting locally.
  scoring/hard.py              Homework and visual production only.
  scoring/soft.py              Build the judge prompt, call gpt-6-luna once, parse 0–5 scores.
  scoring/aggregate.py         Round, apply cutoffs, then the face ceiling.
tickets/                       Already written. Do not renumber.
scoring_schema.json            Already written. Source of truth for every number.
```

| Module | Owns | Must not |
|--------|------|----------|
| `audio/transcribe.py` | Audio extract, timestamped text | Score anything, call a vision model |
| `visual/frames.py` | Frame times across the whole class, three yes/no labels per frame, majority rates | Decide the class, call a hosted API |
| `scoring/hard.py` | Homework points, visual points, the sentence of evidence for each | Call a model, read weights from anywhere but the schema |
| `scoring/soft.py` | One Responses API prompt to gpt-6-luna, one response, five integer scores plus a quote each | Override a hard score, see the raw video, drop the end of the transcript, call Ollama or another model, send temperature |
| `scoring/aggregate.py` | Rounded total, class id, face ceiling | Re-interpret the transcript, trust a class name from the model |
| `pipeline.py` | Order of stages, final payload | Hide a failure by inventing a score |
| `app.py` | Upload, progress, showing the payload | Duplicate rules |

## Contracts

Transcript segment: start seconds, end seconds, text.

Frame signal: timestamp seconds, and three booleans — background clean, face visible, lighting adequate. Frames are taken on the schema interval across the whole timeline, not from the opening only.

Soft judgment, one per soft dimension: dimension id, integer 0–5, one-sentence observation, evidence string. The evidence must be a quote from the transcript or a visual fact from the frame step. If it is not, reject the response.

The judge sees the full transcript and the visual summary. It does not see an expected class, the feedback sheet, or teacher names from that sheet.

Final payload:

- `class`: Excellent, Good, Average, or Poor, after cutoff and ceiling
- `total_score`: 0–100, half-up to two decimals, before the ceiling changes the label
- `dimension_scores`: one number per dimension id in the schema
- `ceiling_applied`: true when Excellent was capped at Good because the face was not a majority
- `evidence`: at least one item per dimension, each with dimension, observation, and a concrete quote, timestamp, or visual fact

## Scoring policy

Locked in `scoring_schema.json`.

| Id | Kind | Rule | Weight |
|----|------|------|--------|
| homework | hard | A phrase in `homework_phrases_anywhere` counts at any time. A word in `homework_single_words_in_close_only` counts only in the close: the longer of the final 20% and the final 3 minutes. | 12 or 0 |
| visual_production | hard | Three signals. A signal counts only if it is true on at least 60% of frames sampled uniformly across the whole class. 3 = 15, 2 = 10, 1 = 5, 0 = 0. No frames = 0. | up to 15 |
| structure | soft | Quality of opening and closing. 0–5, mapped by the schema. | up to 15 |
| individual_interaction | soft | Named, one-to-one questions. | up to 22 |
| rapport_energy | soft | Warmth and energy suitable for children. | up to 20 |
| engagement_breadth | soft | More than one or two children included. | up to 10 |
| supporting_materials | soft | Topic video or screen share used on purpose. | up to 6 |

Cutoffs, applied to the total after rounding half-up to two decimals: Excellent if total ≥ 80, else Good if ≥ 65, else Average if ≥ 45, else Poor.

Then the ceiling: if `face_visible` is below the majority threshold, the result cannot be Excellent. Cap it at Good, and say so in the evidence. No frames is not a majority.

The class shown to the user is this result. It is never a label the model returned.

Soft maps are the `scoring_map` on each dimension. A 5 takes the full weight. The developer does not rescale.

## What failure looks like

- No audio track, unreadable file, missing API key, or model failure: show the error. Do not return a class. Do not include the key in the error.
- Transcript longer than the model accepts: show that error. Do not score on a truncated transcript.
- Empty transcript: homework is 0, and the observation says the transcript was empty.
- Model adds a dimension, omits one, or cites text that was not in the transcript: reject the response. Do not fill the gap with a 3.

## Out of scope

Training or fine-tuning. A hosted vision API. A local soft judge. A database. Accounts. Using the feedback sheet as labels. Publishing recordings. A second rubric in code.

## Build order

Tickets 001 through 008 are done. TICKET-010 replaces the local soft judge before TICKET-009. TICKET-009 is required before submission and waits on the labelled recordings. Any schema change is proposed there and applied only by the PM.
