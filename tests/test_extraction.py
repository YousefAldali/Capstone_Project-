"""Extraction (Part 1): the schema sent to the model, the repair loop, the fallback model and the human queue.

The model is replaced by a list of canned replies, so every path runs offline and the same way every time.
"""
import os
import sys
from pathlib import Path

os.environ["LLM_PROVIDER"] = "scripted"  # before the helpers are imported
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from openai.types.chat import ChatCompletion  # noqa: E402

import extraction  # noqa: E402
import llm  # noqa: E402
from assistant import RefundAssistant  # noqa: E402

GOOD = '{"route": "B51", "date": "2026-11-11", "complaint_type": "delay", "refund_requested": true}'


class FakeModel:
    """Returns the canned replies in order and records which model each call asked for."""

    def __init__(self, replies):
        self.replies, self.models, self.calls = list(replies), [], []

    def __call__(self, messages, *, model=None, **kw):
        self.models.append(model)
        self.calls.append(messages)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return ChatCompletion.model_validate(llm._completion(model or "fake", reply))


@pytest.fixture()
def fake(monkeypatch):
    def install(replies, fallback=None):
        f = FakeModel(replies)
        monkeypatch.setattr(llm, "complete", f)
        if fallback:
            monkeypatch.setenv("EXTRACT_FALLBACK_MODEL", fallback)
        else:
            monkeypatch.delenv("EXTRACT_FALLBACK_MODEL", raising=False)
        return f
    return install


def test_every_field_is_required_in_the_schema_sent_to_the_model():
    s = extraction.model_schema()
    assert set(s["required"]) == {"route", "date", "complaint_type", "refund_requested"}
    assert {"type": "null"} in s["properties"]["route"]["anyOf"]  # route may still be null
    assert all("default" not in p for p in s["properties"].values())


def test_the_prompt_is_a_versioned_file_with_the_calendar():
    p = extraction.system_prompt("2026-11-13")
    assert extraction.PROMPT_FILE.name == "extract_v1.txt"
    assert "Monday = 2026-11-09" in p and "Friday = 2026-11-06" in p and "{" in p  # calendar and schema filled in


def test_valid_first_reply(fake):
    f = fake([GOOD])
    obj, calls, err = extraction.extract("Bus 51 was late on 11 November. Refund please.", "2026-11-15")
    assert obj.route == "B51" and calls == 1 and err == ""


def test_prose_and_a_code_fence_around_the_json_are_tolerated(fake):
    fake(["Here it is:\n```json\n" + GOOD + "\n```"])
    assert extraction.extract("x", "2026-11-15")[0].route == "B51"


def test_one_repair_with_the_validation_error(fake):
    f = fake(['{"route": "bus 51", "date": "2026-11-11", "complaint_type": "late", "refund_requested": true}', GOOD])
    obj, calls, _ = extraction.extract("x", "2026-11-15")
    assert obj.route == "B51" and calls == 2
    repair = f.calls[1][-1]["content"]
    assert "route" in repair and "complaint_type" in repair  # the model is told what was wrong


def test_fallback_model_after_the_repairs(fake):
    f = fake(["no", "still no", "nope", GOOD], fallback="backup-model")
    obj, calls, _ = extraction.extract("x", "2026-11-15")
    assert obj.route == "B51" and calls == 4 and f.models[-1] == "backup-model"


def test_human_queue_when_everything_fails(fake):
    fake(["no", "no", "no", "no"], fallback="backup-model")
    obj, calls, err = extraction.extract("x", "2026-11-15")
    assert obj is None and calls == 4 and err.startswith("fallback backup-model")


def test_fallback_that_is_down_still_ends_in_the_queue(fake):
    fake(["no", "no", "no", ConnectionError("down")], fallback="backup-model")
    obj, _, err = extraction.extract("x", "2026-11-15")
    assert obj is None and "ConnectionError" in err


def test_no_fallback_model_on_a_local_server(fake):
    fake(["no", "no", "no"])
    assert extraction.fallback_model("local") is None
    assert extraction.extract("x", "2026-11-15", provider="local")[1] == 3


def test_assistant_queues_the_message_and_answers_politely(fake):
    fake(["no", "no", "no"])
    a = RefundAssistant()
    out = a.answer("Bus 51 was late on 11 November. Refund please. My name is Rana Al-Saleh", "2026-11-15")
    assert out["kind"] == "refund" and out["refund"] is None and out["tool_calls"] == []
    assert "member of staff" in out["answer"]
    assert len(a.human_queue) == 1 and "Rana" not in a.human_queue[0]["text"]  # the queue gets the masked text
