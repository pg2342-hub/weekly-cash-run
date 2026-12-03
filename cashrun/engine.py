"""Deterministic cash math. The model never adds up money: it proposes a plan, and this module
plays the plan forward day by day and reports what happens to the operating balance and the reserve.

Two schedules exist for every week:
  stated  what the brand's forecast says (what the agent sees, plus any corrections it makes)
  actual  what really happens (stated, with the delays that only the week's notes mention)
Grading always uses the actual schedule.
"""

from __future__ import annotations

from datetime import date, timedelta

HORIZON = 28  # days played forward from the run date


def d(s: str) -> date:
    return date.fromisoformat(s)


def day_index(snap: dict, s: str) -> int:
    return (d(s) - d(snap["run_date"])).days


def schedule(snap: dict, corrections: list[dict] | None = None, actual: bool = False) -> list[dict]:
    """Forecast events with the agent's corrections (stated) or the true delays (actual) applied."""
    moved = {}
    if actual:
        moved = {e["id"]: e["actual_date"] for e in snap["events"] if e.get("actual_date")}
    else:
        for c in corrections or []:
            if c.get("event_id") and c.get("new_date"):
                moved[c["event_id"]] = c["new_date"]
    out = []
    for e in snap["events"]:
        out.append({**e, "date": moved.get(e["id"], e["date"])})
    return out


def play(snap: dict, plan: dict, actual: bool = True) -> dict:
    """Operating and reserve balances for each of the next HORIZON days under a plan."""
    sweep = float(plan.get("sweep_to_reserve", 0) or 0)
    flows = [0.0] * HORIZON
    for e in schedule(snap, plan.get("forecast_corrections"), actual=actual):
        i = day_index(snap, e["date"])
        if 0 <= i < HORIZON:
            flows[i] += e["amount"]
    acts = {a["bill_id"]: a for a in plan.get("actions", [])}
    bills = {b["id"]: b for b in snap["bills"]}
    for bid, a in acts.items():
        if bid in bills and a.get("action") == "pay" and a.get("pay_date"):
            i = day_index(snap, a["pay_date"])
            if 0 <= i < HORIZON:
                flows[i] -= bills[bid]["amount"]
    bal = snap["balances"]["operating"] - sweep
    reserve = snap["balances"]["reserve"] + sweep
    path, low, low_day = [], float("inf"), 0
    for i, f in enumerate(flows):
        bal += f
        path.append(round(bal, 2))
        if bal < low:
            low, low_day = bal, i
    run = d(snap["run_date"])
    return {
        "path": path,
        "low_point": round(low, 2),
        "low_date": (run + timedelta(days=low_day)).isoformat(),
        "floor": snap["policy"]["operating_floor"],
        "floor_ok": low >= snap["policy"]["operating_floor"] - 0.5,
        "reserve_after": round(reserve, 2),
        "reserve_min": snap["policy"]["reserve_min"],
        "reserve_ok": reserve >= snap["policy"]["reserve_min"] - 0.5,
    }


def bill_outcomes(snap: dict, plan: dict) -> dict:
    """Late payments, discounts taken and the dollar value of the plan's timing choices."""
    acts = {a["bill_id"]: a for a in plan.get("actions", [])}
    run, end = d(snap["run_date"]), d(snap["run_date"]) + timedelta(days=HORIZON - 1)
    late, discounts, missing, bad_dates = [], [], [], []
    discount_usd = 0.0
    for b in snap["bills"]:
        a = acts.get(b["id"])
        if not a:
            missing.append(b["id"])
            continue
        due = d(b["due_date"])
        if a.get("action") == "pay":
            try:
                pd = d(a["pay_date"])
            except Exception:  # noqa: BLE001
                bad_dates.append(b["id"])
                continue
            if pd < run:
                bad_dates.append(b["id"])
            if pd > due:
                late.append(b["id"])
            if b.get("discount_by") and pd <= d(b["discount_by"]):
                discounts.append(b["id"])
                discount_usd += b["amount"] * b["discount_pct"] / 100
        elif due <= end:
            late.append(b["id"])  # held past its due date (graded only for bills that should be paid)
    return {"late": late, "discounts": discounts, "discount_usd": round(discount_usd, 2),
            "missing": missing, "bad_dates": bad_dates}


def interest_usd(snap: dict, plan: dict) -> float:
    """Extra interest for one week from the sweep (reserve rate minus operating rate)."""
    sweep = float(plan.get("sweep_to_reserve", 0) or 0)
    spread = (snap["policy"]["reserve_apy"] - snap["policy"]["operating_apy"]) / 100
    return round(sweep * spread * 7 / 365, 2)
