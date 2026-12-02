# Omni-Ops

A bilingual AI-powered transit assistant developed
as a capstone project for the AE-203 course at
[SDAIA Academy](https://github.com/SDAIAAcademy).

**Case A — Fares and Refunds**

Built on the course's Darb data and helpers
(`llm.py`, `darb.py`, `wasil.py`, `data/`),
from [SDAIAAcademy/ae-203](https://github.com/SDAIAAcademy/ae-203).

A rider writes, in Arabic, English or Arabizi, "my bus was late, I want my money back". The assistant extracts the
route, date and complaint, checks the trip status with a tool, **decides the refund with code** (P03 / P04, never the
model), opens a ticket with the refund flag and replies citing the policy section it applied. Fare questions are
answered from the policy pages with checked citations; when the pages do not hold the answer, it says so and offers a
person.

## Run it

```bash
uv sync
uv run pytest -q                       # tests, offline (scripted stand-in model, no key, no network)
cp .env.example .env                   # then paste a free OpenRouter key: https://openrouter.ai/keys
uv run python evaluate.py --note "..." # the evaluation, logged to runs.jsonl
uv run uvicorn service:app             # the service on http://127.0.0.1:8000  (GET /health, POST /ask)
```

```bash
curl -s localhost:8000/ask -H 'content-type: application/json' \
  -d '{"text": "Metro M4 was 15 minutes late on 8 November, I want my money back.", "received": "2026-11-15"}'
```

Settings (environment): `LLM_PROVIDER` (`openrouter` | `local` | `scripted`), `LLM_MODEL`, `LLM_FALLBACKS`,
`WASIL_STATUS_TIMEOUT`, `WASIL_ABSTAIN_BELOW`, `LLM_CACHE`. Keys go in `.env`, which is never committed.

## What it does

| Step | Where | How |
|---|---|---|
| Mask personal data, flag instructions | `assistant.py` → `darb.mask_pii`, `darb.instruction_like` | before the model and the log |
| Extract route, date, complaint, refund requested | `wasil.extract` | JSON Schema output, Pydantic validation, 2 repairs, then a human queue |
| Trip status | `get_trip_status` tool | typed arguments, validation errors returned, timeout (B33 is slow) |
| **Refund decision** | `refunds.py` | **code only**: P03.1 (metro ≥ 15 min, bus ≥ 25 min), P03.2 (≤ 14 days), P03.3 (announced), P04.1 (cancelled, next trip > 30 min) |
| Ticket | `create_ticket` tool | summary from typed fields only, refund flag from the decision |
| Reply | `assistant.compose` | bilingual template citing the section applied and quoting it; never cites superseded P31 |
| Fare questions | `wasil.Wasil.grounded` | hybrid BM25 + vectors, citations checked by code, abstention threshold |
| Output check | `wasil.Wasil.check_output` | no personal data, no "refund approved" promise |

## System Architecture

```mermaid
flowchart TD
    A[Rider Request] --> B["Safety Checks<br/>mask PII, flag instructions"]
    B --> D{Request Type}

    D -->|Refund| C[Structured Extraction]
    C -->|fails| Q[Human Queue]
    C --> E[Trip Status]
    E --> F["Refund Decision<br/>code: P03/P04"]
    F --> G[Ticket + Template Reply]

    D -->|Question| H[Hybrid Retrieval]
    H --> I{"Score ok +<br/>citations valid?"}
    I -->|no| ABS[Abstain]
    I -->|yes| OK[Grounded Answer]

    G --> J[Output Safety Check]
    OK --> J
    ABS --> J
    Q --> J
    J --> K[Final Response]
```

## Results from two measured runs

> TODO (evaluation owner): fill from `runs.jsonl`. Numbers from the `scripted` stand-in are not model results.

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

**What changed between the runs, and why:** TODO

**Failures still open:** TODO, each with case id and where the fault is (model, retrieval, rule or label).

## Cost per 1,000 requests

TODO: model calls per request, input and output tokens per request (from `runs.jsonl`), prices used with source and
date. On a `:free` model the price is SAR 0; report what the same tokens would cost on a priced model too.

## Checks

TODO (safety owner): what is masked, what is flagged, what the output check blocks, what the log keeps; the
before-and-after table on `data/safety/risky.jsonl` with false positives counted.

## Known limits

- `network.json` has no time for the next trip after a cancellation. We read `delay_minutes` on a cancelled day as the
  wait for the next trip. On the supplied data no cancelled day exceeds 30 minutes, so P04.1 never grants a refund and
  P03.1 decides instead (`refunds.CANCELLED_DAY_FALLS_BACK_TO_P03`). Awaiting the trainer's reading.
- Status is per route-day, not per trip: a rider on an on-time trip on a delayed day gets the day's delay.
- TODO: more, with numbers.

## Use of AI tools

TODO: which tools each of us used, for what, and what we checked ourselves. (The initial repository scaffold was
set up with an AI coding assistant; the team reviewed it.)

## Acknowledgments

This project was developed as part of the AE-203
capstone at [SDAIA Academy](https://github.com/SDAIAAcademy)
(@SDAIAAcademy).

Special thanks to SDAIA Academy and the instructor
for providing the course materials, datasets,
and technical guidance.

### References

- [AE-203 Course Website](https://sdaiaacademy.github.io/ae-203/)
- [Official Course Repository](https://github.com/SDAIAAcademy/ae-203)

