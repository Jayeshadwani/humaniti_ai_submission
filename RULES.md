# Rules

These bind the developer. The PM does not write application code. The tester does not change the rubric to make a run pass.

## Roles

| Role | Does | Does not |
|------|------|----------|
| PO | Accepts or rejects the product | — |
| PM | Architecture, schema, tickets, acceptance | Implement features, pick a model vendor on the fly, weaken the ranking |
| Developer | Code, tests, hosted demo, from the tickets | Change weights, cutoffs, or dimension ids without a PM edit to `scoring_schema.json` |
| Tester | Checks ranking and whether explanations cite real moments | Mark a ticket done on a happy-path screenshot alone |

## Ranking

On the labelled recordings, the final classes must rank Excellent above Good, Good above Average, and Average above Poor. That order is a submit gate.

A high total is still capped at Good when the face is not a majority. Do not remove the ceiling to make totals line up. Do not add a second, hidden mapping in the UI.

## Schema

`scoring_schema.json` is the only place for weights, homework keywords, the visual majority threshold, the frame interval, soft prompt guidance, scoring maps, and class cutoffs.

If the file is missing, the weights do not sum to 100, or a class key is missing, the app does not start.

## Evidence

Every dimension in the result has an observation tied to something in the recording: a quote, a timestamp, or a visual fact. "The class was engaging" with no source is a failed assessment, even if the class label happens to be right.

The judge may only use the evidence packet. It must not be told the expected class.

## Privacy

- Recordings of children are confidential.
- Do not commit video or audio. The gitignore already blocks common media extensions. Do not weaken it.
- Do not put recordings in a public repo, a public demo, or a public log.
- Do not send the raw video to a model. Transcription and frame labels run locally. The soft judge is the hosted model named in `scoring_schema.json` `soft_judge`. Send it the transcript and the visual facts only.
- Send the judge the full transcript. If it does not fit, fail the run. Do not drop the ending.
- No API keys, tokens, or `.env` files in git. Read `OPENAI_API_KEY` from the environment. Never print it.

There is already a public repo, `Jayeshadwani/ai-powered-class-quality-evaluator`. Do not push recordings or this challenge's media there.

## Engineering

- Python 3.11.
- UI is Gradio unless the PM agrees otherwise. Streamlit is the only alternative.
- Whisper and frame labels run locally. The soft judge is one Responses API call to the model in `soft_judge`, reasoning effort `medium`, JSON only, full transcript. Do not send temperature or `top_p`.
- Round the total half-up to two decimals, then apply cutoffs. If the face is not a majority, cap Excellent at Good.
- The displayed class comes only from that calculation.
- Reject a soft evidence quote that is not in the transcript or the visual notes.
- Hard scoring functions take data in and return points plus an evidence string. No network inside them.
- Tests must cover phrase-anywhere homework, single-word homework only in the close, "show" is not "hw", visual bands 3/2/1/0, the inclusive 60% threshold, the class boundaries at 80, 65, 45, and just below each, and a total of at least 80 capped at Good when the face is not a majority.
- Do not calibrate from the feedback sheet. Do not submit unless the labelled recordings rank Excellent above Good above Average above Poor.
- A ticket is done only when its acceptance criteria in `tickets/` are true and the ranking rule still holds.
- No secrets in the README, the UI, or exception messages.

## Change control

Changing a weight, a cutoff, a keyword, or a dimension requires a PM edit to `scoring_schema.json`. TICKET-009 may propose the change. It does not apply it. The feedback sheet is not a reason to change the schema.

## Not allowed

- Training a classifier on the sample classes.
- Hardcoding points that also exist in the schema.
- Generic praise or criticism with no timestamp or quote.
- Swallowing a model failure and returning Average.
- Publishing the dataset.
