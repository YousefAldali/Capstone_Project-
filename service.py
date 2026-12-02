"""Omni-Ops, the fares-and-refunds assistant, as a web service (from the course's capstone starter).

Run:  uv run uvicorn service:app
Settings come from the environment (see Settings); nothing is hard-coded.
"""
import datetime as dt
import logging
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
for p in (HERE, HERE.parent.parent):  # the helpers next to this file, or in labs/
    if (p / "wasil.py").exists():
        sys.path.insert(0, str(p))
        break

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

import llm
from assistant import RefundAssistant


class Settings(BaseModel):
    provider: str
    model: str
    status_timeout: float = 1.0
    abstain_below: float = 7.0

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(provider=os.getenv("LLM_PROVIDER", llm.PROVIDER), model=os.getenv("LLM_MODEL", llm.MODEL),
                   status_timeout=float(os.getenv("WASIL_STATUS_TIMEOUT", "1.0")),
                   abstain_below=float(os.getenv("WASIL_ABSTAIN_BELOW", "7.0")))


class Ask(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    received: str | None = Field(default=None, pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")

    @field_validator("text")
    @classmethod
    def not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("text must not be blank")
        return v

    @field_validator("received")
    @classmethod
    def real_date(cls, v: str | None) -> str | None:
        if v is not None:
            dt.date.fromisoformat(v)  # "2026-02-30" matches the pattern but is not a day: 422, never 500
        return v


class Reply(BaseModel):
    answer: str
    kind: str
    citations: list[str]
    abstained: bool
    flags: list[str]
    disclosure: str
    refund_eligible: bool | None = None   # decided by code (refunds.py), None when not a refund or not decidable
    refund_rule: str | None = None        # the policy section applied, e.g. "P03.1"
    ticket_id: str | None = None


def build_assistant(settings: Settings) -> RefundAssistant:
    w = RefundAssistant()
    w.STATUS_TIMEOUT = settings.status_timeout
    w.ABSTAIN_BELOW = settings.abstain_below
    return w


def make_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    assistant = build_assistant(settings)
    app = FastAPI(title="Omni-Ops")
    log = logging.getLogger("omni-ops")

    @app.exception_handler(Exception)
    async def upstream_failure(request: Request, exc: Exception) -> JSONResponse:
        # A bad request never gets here (FastAPI answers 422). What does is the model server or a helper failing:
        # the rider gets a polite 503 and no internal detail; the log keeps the type of error, never the message text.
        log.error("request failed: %s", type(exc).__name__)
        return JSONResponse(status_code=503, content={
            "detail": "The assistant is not available right now. Please try again, or ask for a member of staff "
                      "in the app or through the contact centre."})

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "provider": settings.provider, "model": settings.model}

    @app.post("/ask", response_model=Reply)
    def ask(req: Ask) -> Reply:
        out = assistant.answer(req.text, req.received)
        return Reply(answer=out["answer"], kind=out["kind"], citations=out["citations"], abstained=out["abstained"],
                     flags=out["flags"], disclosure=out["disclosure"],
                     refund_eligible=(out["refund"] or {}).get("refund_eligible"),
                     refund_rule=(out["refund"] or {}).get("rule"), ticket_id=out["ticket_id"])

    return app


app = make_app()
