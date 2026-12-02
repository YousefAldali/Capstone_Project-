# Omni-Ops

Omni-Ops is our capstone project for AE-203 at SDAIA Academy: a transit assistant that handles rider questions and complaints in Arabic and English.

## Case A: Fares and Refunds

We built on the Darb data and helper files from the course repo ([SDAIAAcademy/ae-203](https://github.com/SDAIAAcademy/ae-203)): `llm.py`, `darb.py`, `wasil.py` and `data/`.

Here's the basic flow. A rider sends something like "my bus was late, I want my money back", in Arabic, English or Arabizi. The assistant pulls out the route, the date and the complaint, then calls a tool to check the trip status. The refund decision is made in code using P03 and P04. The model never makes that call. It then opens a ticket with the refund flag set and replies with the policy section it used.

For fare questions, answers come from the policy pages, and the citations are checked. If the pages don't cover the question, the assistant says so and offers to pass the rider to a person.

## Running it

```bash
uv sync
uv run pytest -q                       # tests run offline (scripted stand-in model, no key, no network)
cp .env.example .env                   # add a free OpenRouter key: https://openrouter.ai/keys
uv run python evaluate.py --note "..." # runs the evaluation and logs to runs.jsonl
uv run uvicorn service:app             # starts the service on http://127.0.0.1:8000 (GET /health, POST /ask)
curl -s localhost:8000/ask -H 'content-type: application/json' \
  -d '{"text": "Metro M4 was 15 minutes late on 8 November, I want my money back.", "received": "2026-11-15"}'
```

Environment settings: `LLM_PROVIDER` (openrouter | local | scripted), `LLM_MODEL`, `LLM_FALLBACKS`, `WASIL_STATUS_TIMEOUT`, `WASIL_ABSTAIN_BELOW`, `LLM_CACHE`. Keys live in `.env`, which is gitignored.

## How it works

| Step | Where | How |
|---|---|---|
| Mask personal data, flag instructions | `assistant.py` → `darb.mask_pii`, `darb.instruction_like` | Runs before anything reaches the model or the log |
| Extract route, date, complaint, refund requested | `wasil.extract` | JSON Schema output validated with Pydantic. Up to 2 repair attempts, then it goes to a human queue |
| Trip status | `get_trip_status` tool | Typed arguments, validation errors sent back, timeout (B33 is slow) |
| Refund decision | `refunds.py` | Code only: P03.1 (metro ≥ 15 min, bus ≥ 25 min), P03.2 (≤ 14 days), P03.3 (announced), P04.1 (cancelled, next trip > 30 min) |
| Ticket | `create_ticket` tool | Summary built from typed fields only, refund flag taken from the decision |
| Reply | `assistant.compose` | Bilingual template that cites and quotes the section applied. Never cites P31, which is superseded |
| Fare questions | `wasil.Wasil.grounded` | Hybrid BM25 + vector search, citations checked in code, abstention threshold |
| Output check | `wasil.Wasil.check_output` | Blocks personal data and any "refund approved" promise |

## System architecture

<!-- keep the existing architecture flowchart image here -->

## Results from two measured runs

TODO (evaluation owner): fill in from `runs.jsonl`. Results from the scripted stand-in don't count as model results.

| | Run 1 | Run 2 |
|---|---|---|
| Commit | | |
| Provider and model | | |
| Cases | | |
| Pass rate: extraction | | |
| Pass rate: tool use | | |
| Pass rate: refund decisions | | |
| Pass rate: grounded | | |
| Abstention on unanswerable / false abstention | | |
| Grader agreement and kappa with labels | | |

What we changed between the runs, and why: TODO

Open failures: TODO. List each with its case id and where the problem is (model, retrieval, rule or label).

## Cost per 1,000 requests

TODO: model calls per request, input and output tokens per request (from `runs.jsonl`), and the prices used, with source and date. On a `:free` model the price is SAR 0, so also show what the same tokens would cost on a paid model.

## Checks

TODO (safety owner): what gets masked, what gets flagged, what the output check blocks, and what the log keeps. Include the before/after table on `data/safety/risky.jsonl` with false positives counted.

## Known limits

- `network.json` doesn't give a time for the next trip after a cancellation. For now we treat `delay_minutes` on a cancelled day as the wait until the next trip. In the supplied data, no cancelled day goes over 30 minutes, so P04.1 never grants a refund and P03.1 decides instead (see `refunds.CANCELLED_DAY_FALLS_BACK_TO_P03`). We're waiting on the trainer's reading of this.
- Status is tracked per route per day, not per trip. A rider who was on an on-time trip on a delayed day still gets that day's delay.
- TODO: add more, with numbers.

## Use of AI tools

TODO: which tools each of us used, what we used them for, and what we checked ourselves. (We used an AI coding assistant to set up the initial repo scaffold, and the team reviewed it.)

## Acknowledgments

Built for the AE-203 capstone at SDAIA Academy ([@SDAIAAcademy](https://github.com/SDAIAAcademy)). Thanks to SDAIA Academy and our instructor for the course materials, datasets and guidance.

## References

- AE-203 Course Website
- [Official Course Repository](https://github.com/SDAIAAcademy/ae-203)

## Team

- Yousef Aldali ([@YousefAldali](https://github.com/YousefAldali))
- Abdullah Faisal Alsehli ([@abdullahf-77](https://github.com/abdullahf-77))
- Osamah Alhussain ([@osamahalhussain](https://github.com/osamahalhussain))
- Fahad Sultan Alosaimi ([@fahadalosaimi](https://github.com/fahadalosaimi))
