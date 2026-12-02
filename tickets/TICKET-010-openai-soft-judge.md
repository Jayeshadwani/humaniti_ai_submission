# TICKET-010: OpenAI soft judge

**Priority**: P0  
**Status**: Ready  
**Assignee**: Developer  
**Depends on**: TICKET-005

## Description
Replace the local Qwen soft judge with OpenAI `gpt-6-luna` at reasoning effort `medium`. Whisper and frame labels stay local. Do not rescore homework or visuals.

## Acceptance Criteria
- [ ] `scoring/soft.py` calls only the model in `scoring_schema.json` `soft_judge`: `gpt-6-luna`, one HTTPS request to `https://api.openai.com/v1/responses`
- [ ] The request sets `reasoning.effort` to `medium`. It does not send `temperature` or `top_p`
- [ ] The API key is read from the environment variable `OPENAI_API_KEY`. It is not committed, logged, or shown in the UI or in an exception
- [ ] A missing key fails the run. The error does not contain a key
- [ ] No call to Ollama, `127.0.0.1:11434`, Chat Completions, or a local GGUF. Qwen is not loaded
- [ ] The response used for scoring is JSON only. Reasoning text is ignored. The call gets the full transcript plus visual facts. If the packet does not fit, fail. Do not truncate
- [ ] The raw video is not sent
- [ ] TICKET-005 evidence rules still hold: the quote is in the packet, no expected class, no second call, scores mapped through `scoring_map`
- [ ] Tests mock the HTTP call. The suite does not call OpenAI and does not require `OPENAI_API_KEY`

## Notes
- Model id is `gpt-6-luna`. Effort is a request field, not part of the model name.
- The transcript and visual facts are sent to OpenAI. The recording file is not.
- Do not edit weights, cutoffs, or keywords.
