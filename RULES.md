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

On every accepted change, a stronger class must score strictly above a weaker one: Excellent > Good > Average > Poor.

The cutoffs in the schema are how that is enforced. Do not add a second, hidden mapping in the UI.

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
- Do not send the raw video to a model. Local transcript and local frames first.
- Soft scoring and vision labels may use only a service the organiser has allowed.
- No API keys, tokens, or `.env` files in git.

There is already a public repo, `Jayeshadwani/ai-powered-class-quality-evaluator`. Do not push recordings or this challenge's media there.

## Engineering

- Python 3.11.
- UI is Gradio unless the PM agrees otherwise. Streamlit is the only alternative.
- Whisper and frame extraction run locally.
- One LLM call for all soft dimensions together, temperature 0, JSON only.
- Hard scoring functions take data in and return points plus an evidence string. No network inside them.
- Tests must cover homework yes and no, the word-boundary case so "show" is not "hw", visual bands 3/2/1/0, the inclusive 60% threshold, and the four class boundaries at 80, 65, 45, and just below each.
- A ticket is done only when its acceptance criteria in `tickets/` are true and the ranking rule still holds.
- No secrets in the README, the UI, or exception messages.

## Change control

Changing a weight, a cutoff, a keyword, or a dimension requires a PM update to `scoring_schema.json` first, then the developer follows that file. Calibration (TICKET-009) proposes the change. It does not apply it quietly.

## Not allowed

- Training a classifier on the sample classes.
- Hardcoding points that also exist in the schema.
- Generic praise or criticism with no timestamp or quote.
- Swallowing a model failure and returning Average.
- Publishing the dataset.
