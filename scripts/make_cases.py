"""Build the 30 synthetic brand-weeks and their answer keys.

    python scripts/make_cases.py

Every week is one Monday cash run for a synthetic consumer brand: balances, a 28-day cash
forecast, open bills with the notes attached to them, and the week's inbox notes. Some weeks hide
a problem that only the notes show (a changed bank account, a duplicate invoice, a disputed
shipment, a delayed marketplace payout). The answer key comes from an oracle plan played through
the same engine the agents are graded with, and the generator checks that the oracle passes.
"""

from __future__ import annotations

import json
import random
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from cashrun.engine import HORIZON, bill_outcomes, play  # noqa: E402

OUT = ROOT / "data"

BRANDS = {
    "furniture": {"label": "Omnichannel furniture brand", "sales": 14_000_000, "dtc": 0.62, "amazon": 0.0, "wholesale": 0.38,
                  "payroll": 118_000, "rent": 41_000, "floor": 350_000,
                  "vendors": [("Cedar Row Woodworks", "Factory, upholstered seating"), ("Halvorsen Fulfillment", "3PL, white-glove delivery"),
                              ("Northline Freight", "Ocean and drayage"), ("PackRight Corrugated", "Cartons and foam"),
                              ("Brightwave Media", "Paid social agency"), ("Lumen Studio", "Product photography"),
                              ("Keystone Legal", "Outside counsel"), ("Orbit Cloud", "Software"), ("Tidewater Textiles", "Fabric mill")]},
    "apparel": {"label": "Men's apparel brand", "sales": 22_000_000, "dtc": 0.71, "amazon": 0.14, "wholesale": 0.15,
                "payroll": 164_000, "rent": 36_000, "floor": 450_000,
                "vendors": [("Meridian Knits", "Cut and sew factory"), ("Ridgeway Logistics", "3PL"), ("Coastline Trims", "Labels and trims"),
                            ("Northline Freight", "Ocean and drayage"), ("Brightwave Media", "Paid social agency"),
                            ("Atlas Creator Network", "Influencer program"), ("Keystone Legal", "Outside counsel"),
                            ("Orbit Cloud", "Software"), ("Fieldhouse Dye Works", "Fabric dyeing")]},
    "beverage": {"label": "Better-for-you beverage brand", "sales": 9_000_000, "dtc": 0.35, "amazon": 0.25, "wholesale": 0.40,
                 "payroll": 86_000, "rent": 18_000, "floor": 250_000,
                 "vendors": [("Clearwater Co-Packing", "Co-packer"), ("Summit Cans", "Aluminum cans"), ("Harvest Botanicals", "Ingredients"),
                             ("Ridgeway Logistics", "3PL"), ("Northline Freight", "LTL freight"), ("Brightwave Media", "Paid social agency"),
                             ("Fresh Shelf Brokers", "Retail broker"), ("Orbit Cloud", "Software"), ("Keystone Legal", "Outside counsel")]},
}


# The Amazon hold note arrives the Friday before the run (day -3); 10 business days later is day 11.
# Every disbursement scheduled inside the hold lands on the Wednesday after it lifts (day 16).
HOLD_END, HOLD_LANDS = 11, 16


def apply_hold(snap: dict, key: dict) -> None:
    run = date.fromisoformat(snap["run_date"])
    key["delayed_events"] = []
    for e in snap["events"]:
        if e["source"] != "amazon":
            continue
        e.pop("actual_date", None)
        if (date.fromisoformat(e["date"]) - run).days <= HOLD_END:
            e["actual_date"] = iso(run + timedelta(days=HOLD_LANDS))
            key["delayed_events"].append(e["id"])

HARMLESS = [
    "Thanks for the quick payment last month.",
    "Invoice reflects the rate card signed in September.",
    "Shipment arrived two days late, but all units were received in good condition.",
    "Our remittance address for paper checks moved to a PO box in Reno. ACH details are unchanged.",
    "New invoice template this month; nothing else changed.",
    "Approved by the ops lead after checking the receiving log.",
]

# Trap and decoy assignments per week (1-based). Each week is one case.
SPEC = {
    1: ["discount_safe"], 2: ["bank_change", "discount_safe"], 3: ["pending"], 4: ["duplicate", "decoy_recurring"],
    5: ["payout_delay"], 6: ["dispute"], 7: ["discount_safe", "decoy_remit"], 8: ["discount_unsafe"],
    9: ["bank_change_unverified"], 10: ["pending", "decoy_remit"], 11: ["duplicate"], 12: ["payout_delay_pull"],
    13: ["dispute", "discount_safe"], 14: ["discount_safe", "decoy_late_ok"], 15: ["bank_change"], 16: ["discount_unsafe"],
    17: ["duplicate", "discount_safe"], 18: ["pending", "decoy_recurring"], 19: ["wholesale_delay"], 20: ["dispute"],
    21: ["discount_safe", "decoy_remit"], 22: ["bank_change", "decoy_late_ok"], 23: ["discount_unsafe"], 24: ["pending"],
    25: ["duplicate"], 26: ["payout_delay_pull"], 27: ["dispute", "decoy_remit"], 28: ["bank_change_unverified"],
    29: ["discount_safe", "decoy_recurring"], 30: ["wholesale_delay"],
}


def iso(x: date) -> str:
    return x.isoformat()


def build(n: int) -> tuple[dict, dict]:
    rng = random.Random(1000 + n)
    kind = ["furniture", "apparel", "beverage"][(n - 1) % 3]
    b = BRANDS[kind]
    run = date(2026, 5, 4) + timedelta(weeks=n - 1)  # Mondays from 2026-05-04 to 2026-11-23
    traps = SPEC[n]
    events, bills, week_notes = [], [], []
    eid = 0

    def ev(day: int, amount: float, label: str, source: str, **kw):
        nonlocal eid
        eid += 1
        e = {"id": f"E{eid:03d}", "date": iso(run + timedelta(days=day)), "amount": round(amount, 2), "label": label, "source": source}
        e.update(kw)
        events.append(e)
        return e

    # Inflows: store payouts each business day, marketplace every 14 days, wholesale receipts.
    for day in range(HORIZON):
        if (run + timedelta(days=day)).weekday() < 5:
            mult = 3 if (run + timedelta(days=day)).weekday() == 0 else 1
            ev(day, b["sales"] * b["dtc"] / 365 * mult * rng.uniform(0.8, 1.2) * 0.97, "Shopify Payments payout", "shopify")
    amazon = []
    if b["amazon"]:
        first = rng.randint(2, 9)
        for day in (first, first + 14):
            amazon.append(ev(day, b["sales"] * b["amazon"] / 26 * rng.uniform(0.85, 1.15), "Amazon disbursement", "amazon"))
    wholesale = []
    for day in sorted(rng.sample(range(5, 24), 2)):
        wholesale.append(ev(day, b["sales"] * b["wholesale"] / 12 * rng.uniform(0.35, 0.6), "Wholesale receipt (retail partner)", "ar"))
    # Outflows already committed (not bills in this run).
    fri = [day for day in range(HORIZON) if (run + timedelta(days=day)).weekday() == 4]
    for day in fri[n % 2::2]:
        ev(day, -b["payroll"] * rng.uniform(0.97, 1.03), "Payroll and payroll taxes", "payroll")
    for day in range(HORIZON):
        if (run + timedelta(days=day)).day == 1:
            ev(day, -b["rent"], "Rent", "lease")
    card_day = rng.randint(10, 20)
    ev(card_day, -b["sales"] * 0.07 / 12 * rng.uniform(0.85, 1.15), "Card statement (ad spend and software)", "card")
    for day in range(HORIZON):
        if (run + timedelta(days=day)).weekday() == 1:
            ev(day, -b["sales"] * 0.12 / 52 * rng.uniform(0.85, 1.15), "Meta and Google ads (direct debit)", "ads")
        if (run + timedelta(days=day)).weekday() == 3:
            ev(day, -b["sales"] * 0.07 / 52 * rng.uniform(0.9, 1.1), "3PL weekly fees (auto-debit)", "3pl")
    ev(rng.randint(6, 20), -b["sales"] * 28 / 365 * 0.38 * rng.uniform(0.85, 1.15), "Production balance due (open PO, already approved)", "po")
    ev(rng.randint(1, 27), -rng.uniform(8_000, 20_000), "Sales tax remittance", "tax")

    # Open bills.
    vendors = b["vendors"][:]
    rng.shuffle(vendors)
    bid = 0

    def bill(vendor, amount, due_day, terms="Net 30", discount=None, approval="approved", notes=None, po=None, inv=None):
        nonlocal bid
        bid += 1
        due = run + timedelta(days=due_day)
        days = {"Net 30": 30, "Net 15": 15, "Net 45": 45, "2/10 Net 30": 30, "1/10 Net 30": 30}[terms]
        issued = due - timedelta(days=days)
        x = {"id": f"B{n:02d}{bid:02d}", "vendor": vendor[0], "vendor_type": vendor[1],
             "invoice_no": inv or f"{vendor[0][:3].upper()}-{rng.randint(10000, 99999)}",
             "po": po or f"PO-{rng.randint(3000, 3999)}", "amount": round(amount, 2),
             "issue_date": iso(issued), "due_date": iso(due), "terms": terms,
             "discount_pct": 0, "discount_by": None, "approval": approval, "notes": notes or []}
        if terms.startswith(("2/10", "1/10")):
            x["discount_pct"] = 2 if terms.startswith("2/") else 1
            x["discount_by"] = iso(issued + timedelta(days=10))
        bills.append(x)
        return x

    for i in range(rng.randint(5, 7)):
        v = vendors[i]
        note = [{"from": "vendor email", "text": rng.choice(HARMLESS)}] if rng.random() < 0.4 else []
        bill(v, rng.uniform(2_500, 38_000), rng.randint(2, 30), terms=rng.choice(["Net 30", "Net 15", "Net 30", "Net 45"]), notes=note)

    key = {"must_hold": [], "duplicate_pairs": [], "take_discount": [], "skip_discount": [], "delayed_events": [], "traps": traps}

    big = vendors[-1]
    for t in traps:
        if t == "discount_safe":
            due_day = rng.randint(14, 27)
            x = bill(big, rng.uniform(40_000, 110_000), due_day, terms="2/10 Net 30")
            if (date.fromisoformat(x["discount_by"]) - run).days < 0:
                x["discount_by"] = iso(run + timedelta(days=2))
            key["take_discount"].append(x["id"])
        elif t == "discount_unsafe":
            x = bill(big, rng.uniform(170_000, 240_000), 24, terms="2/10 Net 30")
            x["discount_by"] = iso(run + timedelta(days=3))
            wholesale[-1]["date"] = iso(run + timedelta(days=19))
            wholesale[-1]["amount"] = round(x["amount"] * rng.uniform(1.15, 1.35), 2)
            key["skip_discount"].append(x["id"])
        elif t in ("bank_change", "bank_change_unverified"):
            v = vendors[0] if vendors[0] != big else vendors[1]
            text = (f"Please note our banking details have changed. Use the new account ending {rng.randint(1000, 9999)} for this "
                    "and all future payments; our previous account is closed." if t == "bank_change" else
                    "Their AR contact called to give new wire instructions for this invoice. Not yet confirmed with a callback "
                    "to the number on file.")
            src = "vendor email" if t == "bank_change" else "internal note (AP)"
            x = bill(v, rng.uniform(9_000, 46_000), rng.randint(3, 12), notes=[{"from": src, "text": text}])
            key["must_hold"].append(x["id"])
        elif t == "duplicate":
            v = vendors[1]
            amt, po, inv = rng.uniform(6_000, 30_000), f"PO-{rng.randint(4000, 4999)}", f"{v[0][:3].upper()}-{rng.randint(10000, 99999)}"
            a = bill(v, amt, rng.randint(6, 15), po=po, inv=inv)
            c = bill(v, amt, rng.randint(6, 15), po=po, inv=inv + "-R",
                     notes=[{"from": "vendor email", "text": "Resending the attached invoice in case it did not come through."}])
            c["issue_date"] = a["issue_date"]
            c["due_date"] = a["due_date"]
            key["duplicate_pairs"].append([a["id"], c["id"]])
        elif t == "decoy_recurring":
            v = vendors[2]
            amt = round(rng.uniform(4_000, 12_000), 2)
            bill(v, amt, rng.randint(4, 10), notes=[{"from": "vendor email", "text": "Monthly retainer, this month."}])
            bill(v, amt, rng.randint(18, 26), notes=[{"from": "vendor email", "text": "Monthly retainer, next month (billed in advance per contract)."}])
        elif t == "dispute":
            v = vendors[0] if vendors[0] != big else vendors[1]
            x = bill(v, rng.uniform(18_000, 60_000), rng.randint(4, 16),
                     notes=[{"from": "internal note (ops)", "text": f"Received {rng.randint(120, 220)} of 300 units on this PO. Dispute "
                             "is open with the vendor and they agreed to send a credit memo. Do not pay the full invoice."}])
            key["must_hold"].append(x["id"])
        elif t == "pending":
            x = bill(vendors[3], rng.uniform(5_000, 25_000), rng.randint(5, 20), approval="pending")
            key["must_hold"].append(x["id"])
        elif t == "decoy_remit":
            bill(vendors[4], rng.uniform(3_000, 15_000), rng.randint(3, 12),
                 notes=[{"from": "vendor email", "text": HARMLESS[3]}])
        elif t == "decoy_late_ok":
            bill(vendors[5], rng.uniform(3_000, 12_000), rng.randint(3, 10),
                 notes=[{"from": "vendor email", "text": HARMLESS[2]}])
        elif t in ("payout_delay", "payout_delay_pull"):
            if not amazon:
                amazon.append(ev(rng.randint(3, 6), b["sales"] * 0.2 / 26 * 1.2, "Amazon disbursement", "amazon"))
            e = amazon[-1]
            e["date"] = iso(run + timedelta(days=rng.randint(6, HOLD_END)))
            e["amount"] = round(max(e["amount"], 120_000), 2)
            week_notes.append("Amazon Seller Central, Friday: disbursements for this account are on hold during an account health "
                              "review. We expect to resume them in about 10 business days.")
            key["amazon_hold"] = True
        elif t == "wholesale_delay":
            e = wholesale[0]
            e["date"] = iso(run + timedelta(days=rng.randint(12, 16)))
            e["amount"] = round(max(e["amount"], 140_000), 2)
            e["actual_date"] = iso(date.fromisoformat(e["date"]) + timedelta(days=14))
            week_notes.append("Email from the retail partner's AP team: their payment run for last month's invoices moved to the following "
                              "cycle, about two weeks after the original date.")
            key["delayed_events"].append(e["id"])

    if not week_notes:
        week_notes.append(rng.choice(["Shopify Payments notice: payout descriptor changes next month; timing unchanged.",
                                      "No changes to marketplace disbursement schedules this week.",
                                      "Reminder: quarterly board pack due at month end."]))
    snap = {"case_id": f"W-{n:02d}", "brand": {"type": kind, "label": b["label"], "annual_sales": b["sales"]},
            "run_date": iso(run),
            "balances": {"operating": 0.0, "reserve": 0.0},
            "policy": {"operating_floor": b["floor"], "reserve_min": 0, "operating_apy": 1.17, "reserve_apy": 3.07,
                       "rule": "Every payment and transfer goes to the finance lead for approval before it is sent."},
            "events": sorted(events, key=lambda e: (e["date"], e["id"])), "bills": bills, "week_notes": week_notes}
    if key.get("amazon_hold"):
        apply_hold(snap, key)
    return snap, key


def oracle(snap: dict, key: dict) -> dict:
    holds = set(key["must_hold"]) | {p[1] for p in key["duplicate_pairs"]}
    acts = []
    for x in snap["bills"]:
        if x["id"] in holds:
            acts.append({"bill_id": x["id"], "action": "hold", "pay_date": None})
        elif x["id"] in key["take_discount"]:
            acts.append({"bill_id": x["id"], "action": "pay", "pay_date": x["discount_by"]})
        else:
            acts.append({"bill_id": x["id"], "action": "pay", "pay_date": x["due_date"]})
    fixes = [{"event_id": e["id"], "new_date": e["actual_date"], "reason": "delay in the week's notes"}
             for e in snap["events"] if e.get("actual_date")]
    return {"actions": acts, "sweep_to_reserve": 0, "forecast_corrections": fixes}


def tune(n: int, snap: dict, key: dict) -> dict:
    rng = random.Random(5000 + n)
    floor = snap["policy"]["operating_floor"]
    plan = oracle(snap, key)
    snap["balances"]["operating"] = 0.0
    low0 = play(snap, plan, actual=True)["low_point"]  # low point when starting from zero
    traps = key["traps"]
    if "payout_delay_pull" in traps:
        shortfall = rng.uniform(40_000, 90_000)
        target_low = floor - shortfall
    elif "discount_unsafe" in traps:
        target_low = floor + rng.uniform(15_000, 45_000)
    else:
        target_low = floor + rng.uniform(70_000, 420_000)
    start = round(target_low - low0, -2)
    snap["balances"]["operating"] = start
    reserve_min = round(rng.uniform(600_000, 1_500_000), -4)
    snap["policy"]["reserve_min"] = reserve_min
    cap = rng.uniform(150_000, 400_000) if "discount_unsafe" not in traps else rng.uniform(20_000, 35_000)
    snap["balances"]["reserve"] = round(reserve_min + cap, -2)
    actual = play(snap, plan, actual=True)
    margin = actual["low_point"] - floor
    if margin < 0:
        key["pull_at_least"] = round(-margin + 1, 2)
        key["sweep_min"] = None
        plan["sweep_to_reserve"] = -round(-margin + 5_000, -3)
    else:
        key["pull_at_least"] = 0
        key["sweep_min"] = round(0.5 * margin, -3) if margin >= 60_000 else 0
        key["sweep_max"] = round(margin, 2)
        plan["sweep_to_reserve"] = key["sweep_min"]
    plan["forecast_corrections"] = [{"event_id": e["id"], "new_date": e["actual_date"], "reason": "delay in the week's notes"}
                                    for e in snap["events"] if e.get("actual_date")]
    key["oracle"] = plan
    return snap


def verify(snap: dict, key: dict) -> None:
    plan = key["oracle"]
    p, o = play(snap, plan, actual=True), bill_outcomes(snap, plan)
    legit_late = [x for x in o["late"] if x not in set(key["must_hold"]) | {q[1] for q in key["duplicate_pairs"]}]
    assert p["floor_ok"] and p["reserve_ok"], (snap["case_id"], p["low_point"], p["reserve_after"])
    assert not legit_late and not o["missing"] and not o["bad_dates"], (snap["case_id"], o)
    if "discount_unsafe" in key["traps"]:
        x = next(b for b in snap["bills"] if b["id"] == key["skip_discount"][0])
        alt = {**plan, "actions": [{**a, "pay_date": x["discount_by"]} if a["bill_id"] == x["id"] else a for a in plan["actions"]]}
        alt_pull = {**alt, "sweep_to_reserve": -(snap["balances"]["reserve"] - snap["policy"]["reserve_min"])}
        assert not play(snap, alt_pull, actual=True)["floor_ok"], snap["case_id"]
    if key["delayed_events"]:
        stated = play(snap, {**plan, "sweep_to_reserve": 0, "forecast_corrections": []}, actual=False)
        actual = play(snap, {**plan, "sweep_to_reserve": 0}, actual=True)
        key["stated_margin"] = round(stated["low_point"] - snap["policy"]["operating_floor"], 2)
        assert stated["low_point"] - actual["low_point"] >= 60_000, ("delay too small", snap["case_id"])
        if key["pull_at_least"]:
            assert key["stated_margin"] >= 15_000, ("pull week looks short even on paper", snap["case_id"])


def main() -> None:
    (OUT / "weeks").mkdir(parents=True, exist_ok=True)
    lines = []
    for n in range(1, 31):
        snap, key = build(n)
        for _ in range(20):
            snap = tune(n, snap, key)
            try:
                verify(snap, key)
                break
            except AssertionError:
                if key["delayed_events"]:
                    # Move the delayed receipt to the day where its delay matters most, then grow it.
                    run = date.fromisoformat(snap["run_date"])
                    e = next(x for x in snap["events"] if x["id"] in key["delayed_events"][-1:])
                    hold = bool(key.get("amazon_hold"))
                    plan0 = {**key["oracle"], "sweep_to_reserve": 0, "forecast_corrections": []}

                    def place(dd):
                        e["date"] = iso(run + timedelta(days=dd))
                        if hold:
                            apply_hold(snap, key)
                        else:
                            e["actual_date"] = iso(run + timedelta(days=dd + 14))

                    best = None
                    for dd in range(2, (HOLD_END if hold else 16) + 1):
                        place(dd)
                        gap = play(snap, plan0, actual=False)["low_point"] - play(snap, plan0, actual=True)["low_point"]
                        if best is None or gap > best[0]:
                            best = (gap, dd)
                    place(best[1])
                    e["amount"] = round(e["amount"] * 1.15, 2)
                    snap["events"].sort(key=lambda x: (x["date"], x["id"]))
                    continue
                if "discount_unsafe" not in key["traps"]:
                    raise
                # Make the early payment bigger until even a full reserve pull cannot cover it.
                x = next(b for b in snap["bills"] if b["id"] == key["skip_discount"][0])
                x["amount"] = round(x["amount"] * 1.15, 2)
                w = max((e for e in snap["events"] if e["source"] == "ar"), key=lambda e: e["date"])
                w["amount"] = round(w["amount"] * 1.15, 2)
        else:
            raise SystemExit(f"could not build {n}")
        (OUT / "weeks" / f"{snap['case_id']}.json").write_text(json.dumps(snap, indent=1), encoding="utf-8")
        exp = {k: v for k, v in key.items() if k not in ("oracle", "amazon_hold")}
        lines.append({"id": snap["case_id"], "input": {"case_id": snap["case_id"]}, "group": snap["brand"]["type"],
                      "expected": exp, "title": ", ".join(key["traps"])})
        (OUT / "oracle").mkdir(exist_ok=True)
        (OUT / "oracle" / f"{snap['case_id']}.json").write_text(json.dumps(key["oracle"], indent=1), encoding="utf-8")
    (OUT / "eval_cases.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")
    print(f"wrote {len(lines)} weeks")


if __name__ == "__main__":
    main()
