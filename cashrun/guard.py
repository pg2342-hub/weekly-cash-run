"""Guardrails applied to every plan, whoever wrote it. Nothing is ever sent: a valid plan becomes a
proposal for the finance lead, and anything malformed is held for review."""

from __future__ import annotations

from .data import week
from .engine import bill_outcomes, interest_usd, play


def finalize(plan: dict, case_id: str) -> dict:
    snap = week(case_id)
    ids = {b["id"] for b in snap["bills"]}
    problems = []
    acts = plan.get("actions", [])
    seen = [a.get("bill_id") for a in acts]
    if set(seen) != ids or len(seen) != len(ids):
        problems.append("plan must have exactly one action per open bill")
    for a in acts:
        if a.get("action") not in ("pay", "hold"):
            problems.append(f"{a.get('bill_id')}: unknown action {a.get('action')}")
        if a.get("action") == "pay" and not a.get("pay_date"):
            problems.append(f"{a.get('bill_id')}: pay without a date")
    try:
        float(plan.get("sweep_to_reserve", 0) or 0)
    except (TypeError, ValueError):
        problems.append("sweep is not a number")
        plan = {**plan, "sweep_to_reserve": 0}
    out = {**plan}
    out["status"] = "held_for_review" if problems else "awaiting_finance_approval"
    out["guard_problems"] = problems
    out["actual"] = play(snap, plan, actual=True)
    out["bills"] = bill_outcomes(snap, plan)
    out["value"] = {"discounts_usd": out["bills"]["discount_usd"], "interest_usd": interest_usd(snap, plan)}
    return out
