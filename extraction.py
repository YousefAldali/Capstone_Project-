"""extraction.py: read a rider's message into a RiderMessage. Our version of wasil.extract (Part 1).

    from extraction import extract
    obj, attempts, err = extract("Bus 51 was late on 11 November. Refund please.", "2026-11-15")

What changed from wasil.extract, and why (measured in README "Results from two measured runs"):
1. Every field is REQUIRED in the schema sent to the model (route and date may still be null). With constrained
   decoding, a server such as Ollama lets the model leave out a field that is not required, and Gemma left out route
   and date on 13 of the 15 extraction cases of Run 1. Pydantic validation is unchanged.
2. The prompt is a versioned file, prompts/extract_v1.txt, that names the route ids (colours, Arabic, Arabizi) and how
   to resolve relative dates. The prompt version is returned in the log.
3. The path when the output is invalid: up to 2 repairs with the validation error, then ONE call to a fallback model
   (EXTRACT_FALLBACK_MODEL, or the first of LLM_FALLBACKS on OpenRouter), then None: the caller sends the message to
   the human queue. Personal data is masked by the caller before this function sees the text.
"""
from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path

from pydantic import ValidationError

import llm
from wasil import RiderMessage

PROMPT_VERSION = os.getenv("EXTRACT_PROMPT", "extract_v1")
PROMPT_FILE = Path(__file__).resolve().parent / "prompts" / f"{PROMPT_VERSION}.txt"
REPAIRS = 2


def model_schema() -> dict:
    """The JSON Schema sent to the model: RiderMessage with every field required (nullable ones stay nullable)."""
    schema = RiderMessage.model_json_schema()
    schema["required"] = list(schema["properties"])
    for prop in schema["properties"].values():
        prop.pop("default", None)
    return schema


def fallback_model(provider: str | None = None) -> str | None:
    if os.getenv("EXTRACT_FALLBACK_MODEL"):
        return os.getenv("EXTRACT_FALLBACK_MODEL")
    if (provider or llm.PROVIDER) == "openrouter" and llm.FALLBACKS:
        return llm.FALLBACKS[0]
    return None


def system_prompt(received: str) -> str:
    day = dt.date.fromisoformat(received)
    calendar = "\n".join(f"  {(day - dt.timedelta(days=i)).strftime('%A')} = {day - dt.timedelta(days=i)}"
                         for i in range(1, 8))
    return PROMPT_FILE.read_text(encoding="utf-8").format(received=received, weekday=day.strftime("%A"),
                                                           year=day.year, calendar=calendar,
                                                           schema=json.dumps(model_schema()))


def _parse(reply: str) -> RiderMessage:
    s, e = reply.find("{"), reply.rfind("}")
    return RiderMessage.model_validate_json(reply[s:e + 1] if s >= 0 else reply)


def _error(ex: ValidationError) -> str:
    return "; ".join(f"{'.'.join(map(str, x['loc'])) or 'object'}: {x['msg']}" for x in ex.errors())


def extract(text: str, received: str, repairs: int = REPAIRS, provider: str | None = None
            ) -> tuple[RiderMessage | None, int, str]:
    """(object or None, model calls made, last error). None means: send it to the human queue."""
    schema = model_schema()
    fmt = {"type": "json_schema", "json_schema": {"name": "RiderMessage", "schema": schema}}
    msgs = [{"role": "system", "content": system_prompt(received)}, {"role": "user", "content": text}]
    err, calls = "", 0
    for _ in range(repairs + 1):
        calls += 1
        reply = llm.text(llm.complete(msgs, response_format=fmt, provider=provider))
        try:
            return _parse(reply), calls, ""
        except ValidationError as ex:
            err = _error(ex)
            msgs += [{"role": "assistant", "content": reply},
                     {"role": "user", "content": f"That JSON is invalid: {err}. Reply with the corrected JSON only."}]
    fb = fallback_model(provider)
    if fb:
        calls += 1
        try:
            reply = llm.text(llm.complete(msgs[:2], model=fb, response_format=fmt, provider=provider))
            return _parse(reply), calls, ""
        except ValidationError as ex:
            err = f"fallback {fb}: {_error(ex)}"
        except Exception as ex:  # noqa: BLE001 - the fallback is down too: the human queue takes it
            err = f"fallback {fb}: {type(ex).__name__}"
    return None, calls, err
