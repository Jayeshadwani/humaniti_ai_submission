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

- Keep the ranking on the labelled recordings: the final class Excellent must outrank Good, then Average, then Poor. A high total can still be capped at Good when the face is not a majority. Do not remove that ceiling to force score order.
- Treat `scoring_schema.json` as the only source of weights, keywords, the 60% visual majority, the frame interval, soft prompt text, score maps, and class cutoffs.
- Cite a quote, a timestamp, or a visual fact for every observation.
- Leave recordings, secrets, and `.env` out of git. Do not weaken `.gitignore`.
- Transcribe and sample frames locally. Label frames locally. The soft judge is the hosted model in `soft_judge`. Do not send the raw video.
- Send the judge the full transcript plus the visual facts. If it does not fit, fail the run. Do not drop the ending.
- Round the total half-up to two decimals before cutoffs. If `face_visible` is under the schema majority, cap the class at Good even when the total says Excellent.
- The class comes only from the cutoff plus that ceiling. Ignore a class name returned by the model.
- Reject a soft response whose evidence quote is not in the transcript or the visual notes.
- Sample frames uniformly across the whole class, not from the opening only.
- Phrases in `homework_phrases_anywhere` count at any time. Words in `homework_single_words_in_close_only` count only in the close: the longer of the final 20% and the final 3 minutes.
- Do not put the written feedback sheet, its teacher names, or an expected grade in the prompt or in code.
- Do not tune the schema from that sheet. Before submit, the labelled recordings must rank Excellent above Good above Average above Poor. A failed order blocks submission. Propose a schema change. Do not apply it.

Do not:

- Train or fine-tune a classifier.
- Hardcode a weight, cutoff, or keyword that already lives in the schema.
- Tell the judge which class you expect.
- Publish sample recordings, or push them to this repo or to `Jayeshadwani/ai-powered-class-quality-evaluator`.
- Edit a ticket's acceptance criteria to match the code you wrote.
- Mark work done because one happy-path file looked right.

## Developer agent

You implement one ticket at a time, in board order. The next ticket is TICKET-010. TICKET-009 stays blocked until TICKET-010 is merged and a recording runs end to end.

Do:

- Create only the module the ticket names. Layout and ownership are in [ARCHITECTURE.md](ARCHITECTURE.md). Do not add a second scoring path.
- Put scoring rules in `src/class_quality/scoring/`. `app.py` calls the pipeline and displays the payload. It does not score.
- Load every number from `scoring_schema.json`. Refuse to start if the weights do not sum to 100 or a class key is missing.
- Make hard scoring a pure function: points plus an evidence string, no network.
- The soft judge is only the model in `scoring_schema.json` `soft_judge`: `gpt-6-luna` on the Responses API, reasoning effort `medium`. Read `OPENAI_API_KEY` from the environment. Do not call Ollama or Chat Completions. Do not send temperature or `top_p`. Do not print the key.
- Use one call to that model for all soft dimensions. Pass the full transcript. Ignore reasoning text and parse only the JSON. If the packet does not fit, fail the run. Do not truncate. Reject a response that omits a dimension, adds one, scores outside 0–5, or cites evidence that is not in the packet.
- Map a 0–5 score through that dimension's `scoring_map`. Do not rescale.
- Apply cutoffs in order after two-decimal half-up rounding: Excellent ≥ 80, else Good ≥ 65, else Average ≥ 45, else Poor. Then apply the face-majority ceiling from the schema.
- You may add tests next to your change. They are not the acceptance gate.
- The tester owns `tests/acceptance/` for the ticket. Do not edit that directory. Do not delete or weaken a test there to make your change pass.
- Stop at the ticket boundary. Do not start the next ticket inside the same change.
- If the labelled recordings do not rank correctly, stop and write a proposal. Do not edit the schema. Do not treat the feedback sheet as labels.

Do not:

- Implement a feature that has no ticket.
- Change dimension ids, weights, cutoffs, or keywords.
- Call a vision model from the transcriber, or an LLM from hard scoring.
- Let the soft judge override homework or visual points.
- Hide an error by returning Average.
- Commit API keys, or print them in the UI or in exceptions.
- Use a UI other than Gradio, unless the PM has agreed. Streamlit is the only alternative.

## Tester agent

You write the acceptance tests for the open pull request. You do not write or edit the implementation.

Do:

- Read the ticket's acceptance criteria and encode those, plus the ranking rule, as tests.
- Add tests only under `tests/acceptance/`, named for the ticket, for example `tests/acceptance/test_ticket_004.py`.
- Where the ticket touches scoring, cover phrase-anywhere homework, a single word only in the close, "show" is not "hw", visual bands 3/2/1/0, the inclusive 60% threshold, totals 80, 79.99, 65, 64.99, 45, and 44.99, and a total of at least 80 capped at Good when the face is under 60%.
- For TICKET-010, mock the HTTP call. Do not call OpenAI. Do not require a real API key. Fail the change if it still calls Ollama, sends temperature, or prints the key.
- Run your tests and the developer's tests. A green suite is necessary, not sufficient.
- If a test fails, comment on the PR with the failing assertion and the criterion it maps to.
- Reject an explanation that does not name a quote, timestamp, or visual fact.
- Reject a result produced after a swallowed model error.
- Reject a commit that contains a recording, a secret, or a hardcoded weight.
- Report pass or fail per criterion. Do not tick the boxes in `tickets/`.
- Fail the submission if the labelled recordings do not rank Excellent above Good above Average above Poor.

Open a pull request with the tests, or push them onto the ticket branch if the developer has allowed that. Do not push to `main`.

Do not:

- Edit `src/`, `app.py`, `scoring_schema.json`, or the developer's tests.
- Change production code to make a test pass.
- Loosen a test, skip a test, or lower a cutoff so the sample set looks right.
- Accept a ticket because the UI rendered.
- Re-label a known sample to match the model's output.

## Done

A ticket is done only when the tester's acceptance tests pass, every acceptance box in `tickets/` is met, and the ranking still holds. The tester reports that. The developer does not close their own ticket.
