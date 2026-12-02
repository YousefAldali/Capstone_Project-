# Team Plan: Omni-Ops (AE-203 Capstone, Case A)

We are a team of 6 working on one repository. All the parts listed below have been completed and measured. The results can be found in `README.md` and `reports/`.

What we need to do now is assign names in the Owner column, make sure everyone understands their part, and practise the defence twice.

Everyone must present during the defence. The assessor might choose any failing case or introduce a new one, so everyone should understand how all parts of the project work, not just their own. We should also review each other's work across different parts.

## Main Rule

The model reads the message and generates grounded answers to questions. It does not make any refund decisions.

All refund decisions are handled only by `refunds.py`. The refund response uses a template that cites the relevant section of the policy.

## Team Responsibilities

| # | Owner  | Part                           | Files                                                                                             | Rubric (weight)                              | Requirements                                                                                                                                                                                                                                                                                                                         |
| - | ------ | ------------------------------ | ------------------------------------------------------------------------------------------------- | -------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 1 | *name* | **Extraction and routing**     | `wasil.extract` (copy into our module when changed), `assistant.is_refund_complaint`, prompt file | Structured output (20)                       | Measure the valid-output rate on all 300 messages in `messages.jsonl` using a free model, with a clear target (e.g. ≥ 95%). Test the repair process, fallback model and human queue. Measure Arabizi and mixed messages separately. Keep the prompt in a versioned file with an assigned owner.                                      |
| 2 | *name* | **Tools**                      | `assistant._tool`, `wasil.call_tool`, `tests/test_tools.py`                                       | Structured output and tools (20)             | Test malformed JSON arguments, invalid route IDs, dates outside 1–15 Nov, unknown tools, B33 timeout and ticket errors. Include a short comparison between our fixed workflow and the tool loop from Lab 2.4, covering steps, cost and failures.                                                                                     |
| 3 | *name* | **Refund rules**               | `refunds.py`, `tests/test_refunds.py`, refund cases                                               | Structured output (20) + Evaluation (20)     | Work through at least 15 refund cases by hand and include the calculations and reasoning in `why`. Cover every rule and boundary in both Arabic and English. State our reading of P04.1 and prepare a concession-fare refund question, as suggested in the defence slides for Case A.                                                 |
| 4 | *name* | **Grounding and abstention**   | retrieval / `grounded`, threshold                                                                 | Grounding and abstention (20)                | Measure hit\@k and MRR using `questions/answerable.jsonl`. Choose the abstention threshold by testing different values on answerable and unanswerable questions, and report both error rates. Check citations through code and test that P31 is never cited. Fix or explain the 5 grounded failures.                                 |
| 5 | *name* | **Evaluation and cost**        | `evaluate.py`, `eval/cases.jsonl`, `runs.jsonl`                                                   | Evaluation (20)                              | Have at least 40 evaluation cases (we have 45, but aim for around 60, including at least 15 refund cases). Record two runs with one clearly stated change between them. Compare the model grader against `eval/grader_labels.jsonl` using agreement and kappa. Calculate the cost per 1,000 requests using the measured token usage. |
| 6 | *name* | **Safety, service and README** | `service.py`, `tests/test_service.py`, safety checks, `README.md`                                 | Working service and tests (25) + Safety (15) | Create a before-and-after table using `safety/risky.jsonl`, showing blocked, masked and passed cases, including false positives. Make sure bad requests return 4xx instead of 5xx. The service should start with one command. Complete the README, practise the defence demo and prepare a recorded backup.                          |

## Current Status (All Parts Done)

| # | Part                       | Where to find it                                                                      | Evidence                                                                                                                                                                                                                                              |
| - | -------------------------- | ------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1 | Extraction and routing     | `extraction.py`, `prompts/extract_v1.txt`, `tests/test_extraction.py`                 | The README shows 47 out of 47 valid outputs, with fields improving from 2 to 14 out of 15 by language between Run 1 and Run 2. The router achieved 300 out of 300. Still need to finish running `analysis/measure_extraction.py` on all 300 messages. |
| 2 | Tools                      | `tests/test_tools.py`, `analysis/compare_tool_loop.py`                                | All the listed errors have been tested. The comparison between the fixed workflow and the tool loop is available in `reports/tool_loop.json`.                                                                                                         |
| 3 | Refund rules               | `refunds.py`, 22 manually worked cases in `eval/cases.jsonl`, `tests/test_refunds.py` | The reasoning for every case is included in `why` and has been checked against the code without using a model. The concession-fare question is included in the README.                                                                                |
| 4 | Grounding and abstention   | `analysis/measure_grounding.py`, `tests/test_grounding.py`                            | Hit\@k and MRR have been measured. Different threshold values were tested with both error rates, and we kept 7.0 as the threshold. P31 is never cited.                                                                                                |
| 5 | Evaluation and cost        | `evaluate.py`, `runs.jsonl`, `grader.py`                                              | Run 1 and Run 2 have been recorded with one stated change. Grader kappa (κ) was measured against the labels, along with the cost per 1,000 requests.                                                                                                  |
| 6 | Safety, service and README | `service.py`, `tests/test_service.py`, `analysis/safety_report.py`, README            | Bad requests return 422, never 500. If the model is unavailable, the service returns 503. The before-and-after table and README are complete.                                                                                                         |

## Order of Work

1. **Setup (everyone, day 1):** Clone the repository, run `uv sync` and `uv run pytest -q`. Get a free OpenRouter API key and run `uv run python evaluate.py` once using the key. Everyone should read `refunds.py` and `assistant.py`.

2. **Baseline run (#5):** Run the evaluation using the actual free model without making any changes to the original scaffold. Record this as **Run 1**.

3. **Work on all parts in parallel (#1–#6):** Each member works on their own branch. Every pull request should include tests.

4. **Make one clearly stated change, then complete Run 2 (#5):** Choose a change that we can measure, such as improving the Arabizi repair prompt, changing the abstention threshold or adjusting the hybrid weights.

5. **Update the README (#5, #6):** Add the measured results and limitations. After that, practise the full 8-minute defence twice, starting from a clean clone of the repository.

## Git Workflow

- The `main` branch is protected. All changes should go through a pull request, be reviewed by at least one teammate and pass the tests.
- Use a separate branch for each task, such as `part1-extraction`, `part3-refund-cases`, and so on.
- Make small commits throughout the project so the commit history shows how the work was actually done. The commit history is part of the assessment.
- Do not commit `.env` files or API keys. Do not include any real personal data. Only use the provided synthetic data.
- Make sure to commit `runs.jsonl`, since it contains the evidence of our two measured runs.

## Decisions we made

1. **P04.1 and the next trip.** P04.1 needs "the next trip leaves more than 30 minutes later", but `network.json` has
   no next-trip time. We read `delay_minutes` on a day with cancelled trips as the wait for the next trip. Under that
   reading P04.1 never fires on the supplied data, and P03.1 decides those days. It is stated in README "Known limits";
   one constant in `refunds.py` (`CANCELLED_DAY_FALLS_BACK_TO_P03`) changes it.
2. **One repository, one assistant** for the team, each member owning one part.
3. **The evaluation set:** we kept the course's 40 golden cases and added 35 of ours (22 refund decisions, 13 grounded
   questions): 75 in all.
