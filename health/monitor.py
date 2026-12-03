"""Forecast health across a book of brands.

    python -m health.monitor            # writes reports/forecast_health.json

Plain rules, no model. An implementation lead reads this every Monday to see which brands need a
check-in before their cash run, and why.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Thresholds, in one place so a team can tune them.
DRIFT_MAE = 0.15        # mean abs error of the last 6 weeks, as a share of weekly outflow
DRIFT_BIAS = 0.12       # mean signed error of the last 6 weeks (forecast minus actual)
DRIFT_MIN_WEEKS = 3     # at least this many of the last 6 weeks must miss in the same direction
STALE_HOURS = 48
LAPSED_RUNS = 2         # consecutive unapproved Monday runs
FEED_NAME = {"bank": "the bank", "shopify": "Shopify", "amazon": "Amazon", "accounting": "QuickBooks", "bill_pay": "bill pay"}
IDLE_WEEKS = 4.5        # operating cash above floor, in weeks of outflow


def check(b: dict) -> dict:
    w = b["weekly_outflow"]
    last6 = b["history"][-6:]
    errs = [(h["forecast_net"] - h["actual_net"]) / w for h in last6]
    mae = sum(abs(e) for e in errs) / len(errs)
    bias = sum(errs) / len(errs)
    same_dir = max(sum(e > 0.1 for e in errs), sum(e < -0.1 for e in errs))
    flags = []

    if abs(bias) >= DRIFT_BIAS and mae >= DRIFT_MAE and same_dir >= DRIFT_MIN_WEEKS:
        way = "above" if bias > 0 else "below"
        flags.append({"kind": "forecast_drift", "severity": "high",
                      "why": f"Forecast ran {way} actual in {same_dir} of the last 6 weeks, off by {abs(bias) * 100:.0f}% of a normal week on average."})

    stale = {f: h for f, h in b["feed_hours_since_sync"].items() if h is not None and h > STALE_HOURS}
    if stale:
        names = ", ".join(f"{FEED_NAME[f]} ({h / 24:.0f} days)" for f, h in stale.items())
        flags.append({"kind": "feed_stale", "severity": "high", "why": f"No sync from {names}. Forecast is running on old data."})

    under = [p for p in b["projected_lows"] if p["low_point"] < b["floor"]]
    if under:
        p = under[0]
        flags.append({"kind": "floor_risk", "severity": "high",
                      "why": f"Projected low of ${p['low_point']:,.0f} in the week of {p['week']} is ${b['floor'] - p['low_point']:,.0f} under the ${b['floor']:,.0f} floor."})

    streak = 0
    for r in reversed(b["cash_runs"]):
        if r["status"] == "awaiting_approval":
            streak += 1
        else:
            break
    if streak >= LAPSED_RUNS:
        flags.append({"kind": "run_lapsed", "severity": "medium",
                      "why": f"The last {streak} Monday cash runs are still waiting for approval."})

    spare = (b["operating_balance"] - b["floor"]) / w
    if spare > IDLE_WEEKS and not under:
        flags.append({"kind": "idle_cash", "severity": "low",
                      "why": f"Operating cash is {spare:.1f} weeks of outflow above the floor. Worth a reserve sweep conversation."})

    worst = min(p["low_point"] - b["floor"] for p in b["projected_lows"]) / w
    status = "check_in" if any(f["severity"] == "high" for f in flags) else ("watch" if flags else "healthy")
    return {"id": b["id"], "name": b["name"], "category": b["category"], "status": status,
            "mae_pct": round(mae * 100, 1), "bias_pct": round(bias * 100, 1),
            "headroom_weeks": round(worst, 2), "flags": flags,
            "errors_pct": [round(e * 100, 1) for e in errs]}


def run(book_path: Path = ROOT / "data" / "book.json") -> dict:
    book = json.loads(book_path.read_text())
    rows = [check(b) for b in book["brands"]]
    order = {"check_in": 0, "watch": 1, "healthy": 2}
    rows.sort(key=lambda r: (order[r["status"]], r["headroom_weeks"]))
    counts = {s: sum(r["status"] == s for r in rows) for s in order}
    return {"as_of": book["as_of"], "counts": counts, "brands": rows}


def score(report: dict, key: dict) -> dict:
    """Compare flags to the planted answer key: every planted problem caught, nothing extra."""
    missed, extra = [], []
    for r in report["brands"]:
        got = {f["kind"] for f in r["flags"]}
        want = set(key[r["id"]])
        missed += [f"{r['id']}:{k}" for k in want - got]
        extra += [f"{r['id']}:{k}" for k in got - want]
    return {"planted": sum(len(v) for v in key.values()), "missed": missed, "extra": extra}


def main() -> None:
    report = run()
    key = json.loads((ROOT / "data" / "book_key.json").read_text())
    report["score"] = score(report, key)
    out = ROOT / "reports" / "forecast_health.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, indent=1))
    print(report["counts"], report["score"])


if __name__ == "__main__":
    main()
