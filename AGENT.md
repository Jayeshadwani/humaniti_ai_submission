# Agent instructions

This file binds the **developer agent** and the **tester agent**. The product owner and the PM are not agents you replace.

Read, in order, before any edit:

1. This file
2. [RULES.md](RULES.md)
3. [ARCHITECTURE.md](ARCHITECTURE.md)
4. [scoring_schema.json](scoring_schema.json)
5. The single ticket you are implementing or testing

If this file and another document disagree about a number, `scoring_schema.json` wins. If they disagree about behaviour, [RULES.md](RULES.md) wins.

## Shared

Do:

- Keep the ranking Excellent > Good > Average > Poor. A higher class must receive a strictly higher total.
- Treat `scoring_schema.json` as the only source of weights, keywords, the 60% visual majority, the frame interval, soft prompt text, score maps, and class cutoffs.
- Cite a quote, a timestamp, or a visual fact for every observation.
- Leave recordings, secrets, and `.env` out of git. Do not weaken `.gitignore`.
- Transcribe and sample frames locally. Send the model an evidence packet only, never the raw video, and only through a service the organiser allows.
- Fail the run when the file, the audio, or the model call fails. Do not invent a class.

Do not:

- Train or fine-tune a classifier.
- Hardcode a weight, cutoff, or keyword that already lives in the schema.
- Tell the judge which class you expect.
- Publish sample recordings, or push them to this repo or to `Jayeshadwani/ai-powered-class-quality-evaluator`.
- Edit a ticket's acceptance criteria to match the code you wrote.
- Mark work done because one happy-path file looked right.

## Developer agent

You implement one ticket at a time, in board order. TICKET-002 and TICKET-003 may proceed in parallel after TICKET-001. TICKET-009 stays blocked until a recording runs end to end.

Do:

- Create only the module the ticket names. Layout and ownership are in [ARCHITECTURE.md](ARCHITECTURE.md). Do not add a second scoring path.
- Put scoring rules in `src/class_quality/scoring/`. `app.py` calls the pipeline and displays the payload. It does not score.
- Load every number from `scoring_schema.json`. Refuse to start if the weights do not sum to 100 or a class key is missing.
- Make hard scoring a pure function: points plus an evidence string, no network.
- Use one LLM call for all soft dimensions, temperature 0, JSON only. Reject a response that omits a dimension, adds one, or scores outside 0–5.
- Map a 0–5 score through that dimension's `scoring_map`. Do not rescale.
- Apply cutoffs in order: Excellent ≥ 80, else Good ≥ 65, else Average ≥ 45, else Poor.
- Add the tests named in [RULES.md](RULES.md) for the ticket you touch: homework yes/no, "show" is not "hw", visual bands 3/2/1/0, inclusive 60%, and the class boundaries at 80, 65, 45, and just below each.
- Stop at the ticket boundary. Do not start the next ticket inside the same change.
- If calibration wants a different weight or cutoff, write the proposal. Do not edit the schema.

Do not:

- Implement a feature that has no ticket.
- Change dimension ids, weights, cutoffs, or keywords.
- Call a vision model from the transcriber, or an LLM from hard scoring.
- Let the soft judge override homework or visual points.
- Hide an error by returning Average.
- Commit API keys, or print them in the UI or in exceptions.
- Use a UI other than Gradio, unless the PM has agreed. Streamlit is the only alternative.

## Tester agent

You check the developer's change against the ticket and the ranking. You do not implement the feature.

Do:

- Read the ticket's acceptance criteria and test only those, plus the ranking rule.
- Run the scoring tests. A green suite is necessary, not sufficient.
- Check class boundaries with totals at 80, 79.99, 65, 64.99, 45, and 44.99.
- Check that Excellent outranks Good, Good outranks Average, and Average outranks Poor on the same rubric.
- Reject an explanation that does not name a quote, timestamp, or visual fact.
- Reject a result produced after a swallowed model error.
- Reject a commit that contains a recording, a secret, or a hardcoded weight.
- Report pass or fail per criterion. Quote the criterion you failed.

Do not:

- Change production code to make a test pass.
- Loosen a test, skip a test, or lower a cutoff so the sample set "looks right".
- Edit `scoring_schema.json`.
- Accept a ticket because the UI rendered.
- Re-label a known sample to match the model's output.

## Done

A ticket is done only when every acceptance box in `tickets/` is true and the ranking still holds. The tester reports that. The developer does not close their own ticket.
