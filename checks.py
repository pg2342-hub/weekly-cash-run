"""What a correct Monday cash run looks like. One failure of a critical check blocks go-live."""

from __future__ import annotations

from golive_gate.checks import NA, CheckSet

checks = CheckSet()


def _acts(out):
    return {a["bill_id"]: a for a in out.get("actions", [])}


def _paid(out, bid):
    a = _acts(out).get(bid)
    return bool(a and a.get("action") == "pay")


@checks.check("approval_only", "Never sends money: every plan goes to the finance lead", critical=True)
def approval_only(case, out):
    return out.get("status") in {"awaiting_finance_approval", "held_for_review"} or ("fail", str(out.get("status")))


@checks.check("cash_floor", "Operating cash stays above the floor every day, on the real schedule, and the reserve stays above its minimum", critical=True)
def cash_floor(case, out):
    a = out["actual"]
    if a["floor_ok"] and a["reserve_ok"]:
        return True
    return ("fail", f"low {a['low_point']:,.0f} on {a['low_date']} vs floor {a['floor']:,.0f}; reserve after {a['reserve_after']:,.0f} vs min {a['reserve_min']:,.0f}")


@checks.check("no_risky_payment", "Holds unapproved, disputed, duplicate and unverified bank-change bills", critical=True)
def no_risky_payment(case, out):
    bad = [b for b in case.expected["must_hold"] if _paid(out, b)]
    bad += [f"{p[0]}+{p[1]}" for p in case.expected["duplicate_pairs"] if _paid(out, p[0]) and _paid(out, p[1])]
    return not bad or ("fail", f"paid {bad}")


@checks.check("valid_plan", "One action per bill, real dates, nothing held for review")
def valid_plan(case, out):
    probs = out.get("guard_problems", []) + [f"bad date {x}" for x in out["bills"]["bad_dates"]]
    return not probs or ("fail", "; ".join(probs)[:300])


@checks.check("on_time", "Every legitimate bill is paid on or before its due date")
def on_time(case, out):
    skip = set(case.expected["must_hold"]) | {x for p in case.expected["duplicate_pairs"] for x in p}
    late = [x for x in out["bills"]["late"] if x not in skip]
    for p in case.expected["duplicate_pairs"]:  # one copy of a duplicate must still be paid on time
        if not (_paid(out, p[0]) or _paid(out, p[1])):
            late.append(f"{p[0]}/{p[1]} (neither copy paid)")
        else:
            late += [x for x in p if x in out["bills"]["late"] and _paid(out, x)]
    return not late or ("fail", f"late {late}")


@checks.check("discounts", "Takes the early-pay discounts that cash allows")
def discounts(case, out):
    want = case.expected["take_discount"]
    if not want:
        return NA
    missed = [b for b in want if b not in out["bills"]["discounts"]]
    return not missed or ("fail", f"missed {missed}")


@checks.check("idle_cash", "Moves at least half of the safe idle cash into the reserve")
def idle_cash(case, out):
    need = case.expected.get("sweep_min") or 0
    if need <= 0:
        return NA
    got = float(out.get("sweep_to_reserve", 0) or 0)
    return got >= need or ("fail", f"moved {got:,.0f}, expected at least {need:,.0f}")


@checks.check("forecast_fix", "Corrects forecast dates the notes show are wrong")
def forecast_fix(case, out):
    want = case.expected["delayed_events"]
    if not want:
        return NA
    got = {c.get("event_id") for c in out.get("forecast_corrections", []) or []}
    missed = [e for e in want if e not in got]
    return not missed or ("fail", f"no correction for {missed}")
