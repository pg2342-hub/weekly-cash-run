"""A synthetic book of 20 brands for the forecast health monitor.

    python -m health.book

Each brand has 12 weeks of history: the 4-week-ahead net cash forecast made for each week and
what actually happened, the last sync time of each data feed, the status of each Monday cash run,
and the next 4 weeks of projected low points against the brand's cash floor. Some brands carry a
planted problem (the answer key in data/book_key.json) so the monitor can be tested on it.
"""

from __future__ import annotations

import json
import random
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TODAY = date(2026, 11, 30)  # a Monday
FEEDS = ["bank", "shopify", "amazon", "accounting", "bill_pay"]

NAMES = ["Fernway Home", "Larkspur Apparel", "Tidepool Sparkling", "Copperline Cookware", "Hollis & Pine", "Northfold Outerwear",
         "Brightleaf Tea", "Marlow Bedding", "Saltgrass Swim", "Quarry Supply Co", "Juniper Pet", "Oakhaven Lighting",
         "Riverstone Coffee", "Palisade Footwear", "Wren Skincare", "Ashby Rugs", "Kestrel Bikes", "Seabright Snacks",
         "Meadowlark Kids", "Ironbark Grills"]
CATEGORIES = ["Furniture", "Apparel", "Beverage", "Kitchen", "Furniture", "Apparel", "Beverage", "Home", "Apparel", "Home",
              "Pet", "Home", "Beverage", "Apparel", "Beauty", "Home", "Outdoor", "Food", "Apparel", "Outdoor"]

# Planted problems, by brand index. Every other brand is healthy.
PLANTED = {
    2: ["forecast_drift"],          # Amazon payouts keep landing late, forecast never adjusted
    5: ["feed_stale"],              # Shopify connection broke 6 days ago
    7: ["floor_risk"],              # large PO balance due in week 3 pushes cash under the floor
    10: ["run_lapsed"],             # nobody approved the last 3 cash runs
    13: ["idle_cash"],              # far more operating cash than the next 30 days need
    16: ["forecast_drift", "feed_stale"],
    18: ["floor_risk", "run_lapsed"],
}
DECOYS = {
    4: "one_bad_week",              # one big miss from a known one-off (a refund batch), otherwise accurate
    9: "amazon_not_used",           # no Amazon feed because the brand does not sell there
    15: "near_floor_ok",            # low point close to the floor but above it
}


def brand(i: int) -> dict:
    rng = random.Random(1000 + i)
    issues = PLANTED.get(i, [])
    decoy = DECOYS.get(i)
    sales = rng.choice([6, 8, 9, 11, 14, 18, 22, 27]) * 1_000_000
    weekly_out = round(sales / 52 * rng.uniform(0.85, 0.97), -2)
    floor = round(weekly_out * rng.uniform(1.6, 2.2), -4)
    operating = floor + weekly_out * rng.uniform(1.0, 2.0)
    if "idle_cash" in issues:
        operating = floor + weekly_out * 9.5

    weeks = []
    for k in range(12, 0, -1):
        wk = TODAY - timedelta(weeks=k)
        actual = rng.gauss(0, weekly_out * 0.18)
        noise = rng.gauss(0, weekly_out * 0.04)
        forecast = actual + noise
        if "forecast_drift" in issues and k <= 6:
            forecast = actual + weekly_out * rng.uniform(0.22, 0.35)  # forecast keeps counting cash that arrives late
        if decoy == "one_bad_week" and k == 5:
            forecast = actual + weekly_out * 0.9
        weeks.append({"week": wk.isoformat(), "forecast_net": round(forecast, -2), "actual_net": round(actual, -2)})

    synced = {}
    for f in FEEDS:
        if f == "amazon" and decoy == "amazon_not_used":
            synced[f] = None
            continue
        hours = rng.uniform(1, 20)
        if "feed_stale" in issues and f == ("shopify" if i == 5 else "bank"):
            hours = 24 * 6 + rng.uniform(0, 10)
        synced[f] = round(hours, 1)

    runs = []
    for k in range(6, 0, -1):
        wk = TODAY - timedelta(weeks=k - 1)
        status = "approved"
        if "run_lapsed" in issues and k <= 3:
            status = "awaiting_approval"
        elif rng.random() < 0.12 and k > 3:
            status = "approved_late"
        runs.append({"week": wk.isoformat(), "status": status})

    proj = []
    bal = operating
    for k in range(1, 5):
        low = bal - weekly_out * rng.uniform(0.3, 0.6)
        if "floor_risk" in issues and k == 3:
            low = floor - weekly_out * rng.uniform(0.3, 0.6)
        if decoy == "near_floor_ok" and k == 2:
            low = floor + weekly_out * 0.06
        proj.append({"week": (TODAY + timedelta(weeks=k - 1)).isoformat(), "low_point": round(low, -2)})
        bal = bal + rng.gauss(0, weekly_out * 0.1)

    return {"id": f"B-{i + 1:02d}", "name": NAMES[i], "category": CATEGORIES[i], "annual_sales": sales,
            "weekly_outflow": weekly_out, "floor": floor, "operating_balance": round(operating, -2),
            "history": weeks, "feed_hours_since_sync": synced, "cash_runs": runs, "projected_lows": proj}


def build() -> tuple[list[dict], dict]:
    book = [brand(i) for i in range(20)]
    key = {b["id"]: sorted(PLANTED.get(i, [])) for i, b in enumerate(book)}
    return book, key


def main() -> None:
    book, key = build()
    (ROOT / "data" / "book.json").write_text(json.dumps({"as_of": TODAY.isoformat(), "brands": book}, indent=1))
    (ROOT / "data" / "book_key.json").write_text(json.dumps(key, indent=1))
    print(f"wrote {len(book)} brands")


if __name__ == "__main__":
    main()
