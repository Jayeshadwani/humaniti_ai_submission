# Project board

Hierarchy: PO → PM → Developer → Tester  
Design: [ARCHITECTURE.md](ARCHITECTURE.md)  
Rules: [RULES.md](RULES.md)  
Numbers: [scoring_schema.json](scoring_schema.json)

| Ticket | Title | Priority | Status | Depends on |
|--------|-------|----------|--------|------------|
| TICKET-001 | Project setup and Gradio skeleton | P0 | Done | — |
| TICKET-002 | Audio extraction and transcription | P0 | Done | 001 |
| TICKET-003 | Frame sampling and visual labels | P0 | Done | 001 |
| TICKET-004 | Hard signal scoring | P0 | Done | 002, 003 |
| TICKET-005 | Soft signal LLM scoring | P0 | Done | 002, 003 |
| TICKET-006 | Score aggregation and class mapping | P0 | Done | 004, 005 |
| TICKET-007 | Evidence packaging and final output | P1 | Done | 006 |
| TICKET-008 | End-to-end app and hosted demo | P1 | Done | 007 |
| TICKET-010 | OpenAI soft judge | P0 | Ready | 005 |
| TICKET-009 | Labelled-set ranking gate | P0 for submission | Blocked on the sample set | 008, 010 |

Do not submit unless TICKET-009 passes. Do not calibrate from the feedback sheet. TICKET-010 replaces the local soft judge. Whisper and frame labels stay local.
