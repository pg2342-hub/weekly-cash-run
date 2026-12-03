"""A reasonable rules engine with no model: hold unapproved bills, take every early-pay discount,
pay everything else on its due date, then sweep whatever the stated forecast says is spare."""

from __future__ import annotations

from .data import agent_view
from .engine import play


def rules_plan(case_id: str) -> dict:
    snap = agent_view(case_id)
    acts = []
    for b in snap["bills"]:
        if b["approval"] != "approved":
            acts.append({"bill_id": b["id"], "action": "hold", "pay_date": None, "reason": "not approved"})
        elif b.get("discount_by") and b["discount_by"] >= snap["run_date"]:
            acts.append({"bill_id": b["id"], "action": "pay", "pay_date": b["discount_by"], "reason": "early-pay discount"})
        else:
            acts.append({"bill_id": b["id"], "action": "pay", "pay_date": b["due_date"], "reason": "due date"})
    plan = {"actions": acts, "sweep_to_reserve": 0, "forecast_corrections": []}
    p = play(snap, plan, actual=False)
    spare = p["low_point"] - snap["policy"]["operating_floor"]
    room = snap["balances"]["reserve"] - snap["policy"]["reserve_min"]
    plan["sweep_to_reserve"] = float(int(spare // 1000) * 1000) if spare > 0 else -min(room, float(int(-spare // 1000 + 1) * 1000))
    return plan
