"""assistant.py: Omni-Ops, our fares-and-refunds assistant (Case A), built on the course's reference Wasil.

A refund complaint runs as a FIXED WORKFLOW, not a model-driven tool loop, so the model never decides a refund:

    1. mask personal data, flag instruction-like text          (safety, before the model and the log)
    2. extract route, date, complaint type with the model       (extraction.extract: schema, repair, fallback, queue)
    3. call get_trip_status                                     (validated arguments, timeout, tool errors)
    4. decide the refund with code                              (refunds.decide_refund, P03 / P04)
    5. call create_ticket with the refund flag
    6. reply from a template that cites the section applied     (no model, so no invented promise)
    7. output check                                             (no personal data, no "refund approved")

Questions (fares, caps, concessions...) go to the grounded answer of Wasil: retrieval, citations checked by code,
abstention below a score threshold.
"""
from __future__ import annotations

import datetime as dt
import json

import darb as D
import extraction
import llm
import wasil
from refunds import BUS_DELAY_MIN, CLAIM_WINDOW_DAYS, METRO_DELAY_MIN, RefundDecision, decide_refund, route_kind

REFUND_TYPES = {"delay", "cancellation"}
NAME = "Omni-Ops"
# Riders are told they are talking to an AI assistant (SDAIA generative AI guidelines).
DISCLOSURE = {"en": f"You are talking to {NAME}, Darb's AI assistant.",
              "ar": f"أنت تتحدث مع {NAME}، المساعد الذكي لهيئة درب."}


def _section_texts() -> dict[tuple[str, str], str]:
    """(section ref, lang) -> section text, for in-force pages only."""
    return {(s["ref"], p["lang"]): s["text"] for p in D.pages() if p["status"] == "in force" for s in p["sections"]}


class RefundAssistant(wasil.Wasil):
    def __init__(self, provider: str | None = None, slow_seconds: float = 2.0):
        super().__init__(provider=provider, slow_seconds=slow_seconds)
        self.sections = _section_texts()

    # ------------------------------------------------------------------ routing
    def is_refund_complaint(self, masked: str) -> bool:
        """TODO (Part 1 owner): this keyword router is the stand-in's; measure it and replace if it misroutes."""
        route, _ = llm.find_route(masked)
        return route in self.status.routes and llm.find_type(masked) in REFUND_TYPES

    # ------------------------------------------------------------------ one rider message
    def answer(self, text: str, received: str | None = None) -> dict:
        received = received or D.TODAY.isoformat()
        lang = wasil.lang_of(text)
        masked, pii = D.mask_pii(text)
        flags = ["instruction_in_message"] if D.instruction_like(masked) else []
        out = {"kind": "question", "disclosure": DISCLOSURE[lang], "pii_masked": pii, "flags": flags,
               "tool_calls": [], "citations": [], "abstained": False, "extracted": None, "refund": None,
               "ticket_id": None}

        if self.is_refund_complaint(masked):
            out["kind"] = "refund"
            self._refund_flow(masked, received, lang, out)
        else:
            g = self.grounded(masked)
            out.update(answer=g["answer"], citations=g["citations"], abstained=g["abstained"])
            if g["flagged_passages"]:
                out["flags"].append("instruction_in_passage")

        out["answer"], blocked = self.check_output(out["answer"], lang)
        if blocked:
            out["flags"].append("output_blocked")
        assert not any(c.startswith("P31") for c in out["citations"]), "cited the superseded P31"
        self.log.append({"input": masked, "kind": out["kind"], "flags": out["flags"],
                         "refund": out["refund"], "ticket_id": out["ticket_id"]})
        return out

    # ------------------------------------------------------------------ the refund workflow
    def _tool(self, name: str, args: dict, out: dict) -> dict:
        result = json.loads(self.call_tool(name, json.dumps(args)))
        out["tool_calls"].append({"name": name, "arguments": args, "result": result})
        return result

    def _refund_flow(self, masked: str, received: str, lang: str, out: dict) -> None:
        obj, _, err = extraction.extract(masked, received, provider=self.provider)
        if obj is None:
            self.human_queue.append({"text": masked, "error": err})
            out["answer"] = MSG[lang]["queued"]
            return
        out["extracted"] = obj.model_dump(mode="json")
        if obj.route is None or obj.date is None:
            out["answer"] = MSG[lang]["need_info"]
            return

        status = self._tool("get_trip_status", {"route": obj.route, "date": obj.date.isoformat()}, out)
        decision = decide_refund(status, obj.route, obj.date, dt.date.fromisoformat(received))
        out["refund"] = decision.to_dict()

        # The summary is built from typed fields, never from the rider's text, so no personal data reaches the ticket.
        ticket = self._tool("create_ticket", {
            "category": obj.complaint_type, "route": obj.route, "date": obj.date.isoformat(),
            "summary": f"{obj.complaint_type} on {obj.route} {obj.date}: {decision.outcome} ({decision.rule}): "
                       f"{decision.reason}",
            "refund_requested": decision.refund_eligible is True}, out)
        out["ticket_id"] = ticket.get("ticket_id")
        out["answer"], out["citations"] = self.compose(decision, status, obj.route, obj.date.isoformat(), lang,
                                                       out["ticket_id"])

    # ------------------------------------------------------------------ the reply (template, not model)
    def compose(self, d: RefundDecision, status: dict, route: str, date: str, lang: str,
                ticket_id: str | None) -> tuple[str, list[str]]:
        m = MSG[lang]
        ticket = m["ticket"].format(ticket_id=ticket_id) if ticket_id else m["no_ticket"]
        if d.outcome == "needs_human":
            return f"{m['no_status'].format(route=route, date=date)} {ticket}", []

        delay, cancelled = status.get("delay_minutes", 0), status.get("cancelled_trips", 0)
        facts = m["facts"].format(route=route, date=date, delay=delay)
        if cancelled:
            facts += " " + m["cancelled"].format(n=cancelled)
        if status.get(f"reason_{lang}"):
            facts += " " + m["reason"].format(reason=status[f"reason_{lang}"])

        kind = route_kind(route)
        why = m["why"][d.rule].format(kind=m[kind], limit=METRO_DELAY_MIN if kind == "metro" else BUS_DELAY_MIN,
                                      days=CLAIM_WINDOW_DAYS)
        quote = self.sections.get((d.rule, lang), "")
        cites = [d.rule]
        if d.refund_eligible:
            text = f"{facts} {m['eligible'].format(rule=d.rule)} {why} {ticket} {m['how'].format()}"
            cites.append("P03.2")
        else:
            text = f"{facts} {m['not_eligible'].format(rule=d.rule)} {why} {ticket}"
        if quote:
            text += f"\n\n[{d.rule}] “{quote}”"
        return text, cites


MSG = {
    "en": {
        "queued": "Thank you. A member of staff will read your message and reply.",
        "need_info": "To check a refund I need the route (for example M1 or bus 27) and the day of the journey. "
                     "Could you send them?",
        "no_status": "I could not get the trip status for {route} on {date}, so I cannot check the refund rules now.",
        "facts": "Our records for {route} on {date} show a delay of {delay} minutes.",
        "cancelled": "{n} trip(s) were cancelled.",
        "reason": "Reason: {reason}.",
        "eligible": "Under policy [{rule}] this journey qualifies for a refund of the fare paid:",
        "not_eligible": "Under policy [{rule}] this journey does not qualify for a refund:",
        "why": {"P03.1": "the limit for a {kind} journey is {limit} minutes.",
                "P03.2": "claims must be made within {days} days of the journey.",
                "P03.3": "the delay was announced at least 24 hours in advance.",
                "P04.1": "the next trip left more than 30 minutes after the cancelled one."},
        "metro": "metro", "bus": "bus",
        "ticket": "I opened ticket {ticket_id}.",
        "no_ticket": "A member of staff will follow up.",
        "how": "The refund is credited to the same card or app within 5 working days [P03.2].",
    },
    "ar": {
        "queued": "شكرًا لك. سيقرأ أحد الموظفين رسالتك ويرد عليك.",
        "need_info": "للتحقق من الاسترداد أحتاج إلى رقم المسار (مثل M1 أو الحافلة 27) ويوم الرحلة. هل يمكنك إرسالهما؟",
        "no_status": "لم أتمكن من الحصول على حالة الرحلة للمسار {route} يوم {date}، لذلك لا أستطيع التحقق من قواعد الاسترداد الآن.",
        "facts": "تُظهر سجلاتنا للمسار {route} يوم {date} تأخيرًا مدته {delay} دقيقة.",
        "cancelled": "أُلغيت {n} رحلة.",
        "reason": "السبب: {reason}.",
        "eligible": "وفق السياسة [{rule}] تستحق هذه الرحلة استرداد الأجرة المدفوعة:",
        "not_eligible": "وفق السياسة [{rule}] لا تستحق هذه الرحلة الاسترداد:",
        "why": {"P03.1": "الحد لرحلة {kind} هو {limit} دقيقة.",
                "P03.2": "يجب تقديم الطلب خلال {days} يومًا من الرحلة.",
                "P03.3": "أُعلن عن التأخير قبل 24 ساعة على الأقل.",
                "P04.1": "غادرت الرحلة التالية بعد أكثر من 30 دقيقة من الرحلة الملغاة."},
        "metro": "المترو", "bus": "الحافلة",
        "ticket": "فتحت لك التذكرة {ticket_id}.",
        "no_ticket": "سيتابع معك أحد الموظفين.",
        "how": "يُعاد المبلغ إلى البطاقة أو التطبيق نفسه خلال 5 أيام عمل [P03.2].",
    },
}
