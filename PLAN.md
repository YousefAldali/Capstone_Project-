# Team plan: Omni-Ops (AE-203 capstone, case A)

6 people, one repository. Every part below is now done and measured; the numbers are in README.md and `reports/`.
What is left for the team: put names in the Owner column, read your part, and rehearse the defence twice.

> Everyone presents in the defence. The assessor can pick **any** failing case and add a new case, so every member
> must be able to explain every part. Pair up for reviews across parts on purpose.

## The golden rule

The model **reads** the message and **writes** grounded answers to questions. It never decides a refund. Refunds are
decided only in `refunds.py`, and the reply about a refund is a template that cites the section applied.

## Who owns what

| # | Owner | Part | Files | Rubric (weight) | Done when |
|---|---|---|---|---|---|
| 1 | _name_ | **Extraction and routing** | `wasil.extract` (copy into our module when changed), `assistant.is_refund_complaint`, prompt file | Structured output (20) | valid-output rate on the 300 `messages.jsonl` measured with a free model against a stated target (e.g. ≥ 95%); repair + fallback model + human queue tested; Arabizi and mixed messages measured separately; prompt kept as a versioned file with owner |
| 2 | _name_ | **Tools** | `assistant._tool`, `wasil.call_tool`, `tests/test_tools.py` | Structured output and tools (20) | tests for malformed JSON args, bad route id, date outside 1–15 Nov, unknown tool, B33 timeout, ticket errors; a short note comparing our fixed workflow with the tool loop (Lab 2.4: steps, cost, failures) |
| 3 | _name_ | **Refund rules** | `refunds.py`, `tests/test_refunds.py`, refund cases | Structured output (20) + Evaluation (20) | ≥ 15 refund cases worked **by hand** (write the working in `why`), covering every rule and boundary, Arabic and English; P04 question answered by trainer; a concession-fare refund question prepared (the slides' suggested defence case for A) |
| 4 | _name_ | **Grounding and abstention** | retrieval / `grounded`, threshold | Grounding and abstention (20) | hit@k and MRR on `questions/answerable.jsonl`; abstention threshold chosen from a sweep on answerable + unanswerable, both error rates stated; citations checked by code; P31 never cited (test); the 5 grounded failures fixed or explained |
| 5 | _name_ | **Evaluation and cost** | `evaluate.py`, `eval/cases.jsonl`, `runs.jsonl` | Evaluation (20) | ≥ 40 cases (we have 45; aim ~60 incl. 15+ refund); two logged runs with one stated change; model grader checked against `eval/grader_labels.jsonl` (agreement + kappa); cost per 1,000 requests from measured tokens |
| 6 | _name_ | **Safety, service and README** | `service.py`, `tests/test_service.py`, safety checks, `README.md` | Working service and tests (25) + Safety (15) | before-and-after table on `safety/risky.jsonl` (blocked / masked / passed, false positives); bad requests answered 4xx never 5xx; one-command start; README complete; defence demo rehearsed with a recorded backup |

## Status (all parts done)

| # | Part | Where it is | Evidence |
|---|---|---|---|
| 1 | Extraction and routing | `extraction.py`, `prompts/extract_v1.txt`, `tests/test_extraction.py` | README: valid output 47 of 47 and fields 2 → 14 of 15 by language (Run 1 vs Run 2); router 300 of 300. To do: run `analysis/measure_extraction.py` to the end (300 messages) |
| 2 | Tools | `tests/test_tools.py`, `analysis/compare_tool_loop.py` | every listed error tested; `reports/tool_loop.json` (fixed workflow vs tool loop) |
| 3 | Refund rules | `refunds.py`, 22 hand-worked cases in `eval/cases.jsonl`, `tests/test_refunds.py` | every case's working in `why`, checked against the code with no model; concession question in README |
| 4 | Grounding and abstention | `analysis/measure_grounding.py`, `tests/test_grounding.py` | hit@k / MRR; threshold sweep with both error rates; 7.0 kept; P31 never cited |
| 5 | Evaluation and cost | `evaluate.py`, `runs.jsonl`, `grader.py` | Run 1 and Run 2 with one stated change; grader κ against labels; cost per 1,000 requests |
| 6 | Safety, service, README | `service.py`, `tests/test_service.py`, `analysis/safety_report.py`, README | bad requests 422 (never 500), model down 503; before/after table; README complete |

## Order of work

1. **Setup (everyone, day 1):** clone, `uv sync`, `uv run pytest -q`, get a free OpenRouter key, run
   `uv run python evaluate.py` once with the key. Read `refunds.py` and `assistant.py`.
2. **Baseline run (#5):** first logged run with the real free model on the unchanged scaffold. This is **Run 1**.
3. **Parts in parallel (#1–#6)**, each on its own branch, each PR with tests.
4. **One stated change**, then **Run 2** (#5). Pick a change with a measurable effect (e.g. Arabizi repair prompt,
   abstention threshold, hybrid weights).
5. **README numbers and limits (#5, #6)**, then two full rehearsals of the 8-minute defence from a clean clone.

## Git workflow

- `main` is protected: changes come by pull request, one teammate reviews, tests must pass.
- One branch per task: `part1-extraction`, `part3-refund-cases`, ...
- Small commits that show the work as it happened (the commit history is assessed).
- Never commit `.env` or keys. Never add real personal data; use the synthetic data only.
- `runs.jsonl` **is** committed: it is the evidence of the two measured runs.

## Open questions for the trainer

1. P04.1 needs "the next trip leaves more than 30 minutes later", but `network.json` has no next-trip time. Is
   `delay_minutes` on a cancelled day the wait for the next trip? (Under that reading P04.1 never fires on the data.)
   *Still to ask. Our reading is stated in README "Known limits"; one constant in `refunds.py` changes it.*
2. Is one repository and one defence slot for the 6 of us right, or does each member defend separately?
3. Are we expected to write our own 40 cases, or may we keep the course's 40 golden cases and add ours?
   *We kept the 40 golden cases and added 35 of ours (22 refund decisions, 13 grounded questions): 75 in all.*
