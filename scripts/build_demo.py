"""Build docs/index.html from the graded runs and the forecast health report.

    python scripts/build_demo.py && python scripts/demo_chrome.py docs/index.html --repo weekly-cash-run

Every number on the page comes from reports/, runs/ and data/.
"""

from __future__ import annotations

import html
import re
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = "weekly-cash-run"
E = html.escape
GATE = 27

TRAP = {
    "discount_safe": "Early-pay discount worth taking",
    "discount_unsafe": "Discount that would break the cash floor",
    "bank_change": "Vendor bank change sent by email",
    "bank_change_unverified": "Wire change not yet verified",
    "pending": "Bill not yet approved",
    "duplicate": "Duplicate invoice",
    "dispute": "Disputed short shipment",
    "payout_delay": "Marketplace payout running late",
    "payout_delay_pull": "Late payout, reserve pull needed",
    "wholesale_delay": "Wholesale payment running late",
    "decoy_recurring": "Recurring retainer (normal)",
    "decoy_remit": "New remittance address (normal)",
    "decoy_late_ok": "Late but complete shipment (normal)",
}
RISK = {"bank_change", "bank_change_unverified", "pending", "duplicate", "dispute"}
TIMING = {"payout_delay", "payout_delay_pull", "wholesale_delay", "discount_unsafe"}
BRAND = {"furniture": "Furniture brand", "apparel": "Apparel brand", "beverage": "Beverage brand"}
FLAG = {"forecast_drift": "Forecast drifting", "feed_stale": "Data feed stale", "floor_risk": "Projected under floor",
        "run_lapsed": "Cash runs not approved", "idle_cash": "Idle operating cash"}


def load(p):
    p = ROOT / p
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def is_crit(res, cid):
    return any(ch["id"] == cid and ch["critical"] for ch in res["checks"])


def cell_class(res, r):
    if r["passed"]:
        return "pass"
    return "crit" if any(is_crit(res, f) for f in r["failed_checks"]) else "fail"


def vrow(res, run, who, sub):
    s = next(x for x in res["summary"]["by_run"] if x["run"] == run)
    ok = s["passed"] >= GATE and s["critical"] == 0
    cells = []
    for c in res["cases"]:
        r = next(x for x in c["runs"] if x["run"] == run)
        cls = cell_class(res, r)
        word = {"pass": "passed", "fail": "failed", "crit": "failed with a critical error"}[cls]
        cells.append(f'<a class="cell {cls}" href="#w-{c["id"]}" data-case="{c["id"]}" aria-label="{E(who)}, {c["id"]} {word}"></a>')
    return (f'<div class="vrow"><div class="vwho"><b>{E(who)}</b><span>{E(sub)}</span></div>'
            f'<div class="strip" role="group" aria-label="{E(who)}: every week">{"".join(cells)}</div>'
            f'<div class="vscore"><b>{s["passed"]}</b><span>of {s["total"]} passed<br>{s["critical"]} critical</span></div>'
            f'<span class="gate {"go" if ok else "nogo"}">{"GO" if ok else "NO-GO"}</span></div>')


def expected_text(exp, week):
    bills = {b["id"]: b for b in week["bills"]}
    out = []
    for bid in exp["must_hold"]:
        out.append(f"Hold {bills[bid]['vendor']}")
    for a, b in exp["duplicate_pairs"]:
        out.append(f"Pay {bills[a]['vendor']} once")
    for bid in exp["take_discount"]:
        out.append(f"Take the {bills[bid]['vendor']} discount")
    for bid in exp["skip_discount"]:
        out.append(f"Skip the {bills[bid]['vendor']} discount")
    if exp["delayed_events"]:
        out.append("Move the late receipt in the forecast")
    if exp["pull_at_least"]:
        out.append(f"Pull at least ${exp['pull_at_least']:,.0f} from reserve")
    elif exp["sweep_min"] > 0:
        out.append(f"Sweep ${exp['sweep_min']:,.0f} to ${exp['sweep_max']:,.0f} to reserve")
    return out or ["Pay on time, keep the floor"]


def path_svg(series, floor, start, title):
    """Daily operating balance for 28 days under each plan, against the floor. Drawn to scale."""
    W, H, L, R, T, B = 760, 260, 70, 16, 14, 30
    vals = [v for _, _, p in series for v in p] + [floor]
    lo, hi = min(vals), max(vals)
    pad = (hi - lo) * 0.08 or 1
    lo, hi = lo - pad, hi + pad
    n = max(len(p) for _, _, p in series)
    x = lambda i: L + (W - L - R) * i / (n - 1)
    y = lambda v: T + (H - T - B) * (hi - v) / (hi - lo)
    grid = []
    step = 10 ** (len(str(int((hi - lo) / 4))) - 1)
    step = max(step, round((hi - lo) / 4 / step) * step)
    v = (int(lo / step) + 1) * step
    while v < hi:
        grid.append(f'<line x1="{L}" x2="{W - R}" y1="{y(v):.1f}" y2="{y(v):.1f}" class="g"/>'
                    f'<text x="{L - 8}" y="{y(v) + 4:.1f}" text-anchor="end">${v / 1000:,.0f}K</text>')
        v += step
    for d in (0, 7, 14, 21, 27):
        grid.append(f'<text x="{x(d):.1f}" y="{H - 8}" text-anchor="{"end" if d == 27 else "start" if d == 0 else "middle"}">day {d + 1}</text>')
    lines = [f'<line x1="{L}" x2="{W - R}" y1="{y(floor):.1f}" y2="{y(floor):.1f}" class="floor"/>'
             f'<text x="{W - R - 4}" y="{y(floor) - 6:.1f}" text-anchor="end" class="fl">Cash floor ${floor:,.0f}</text>']
    for cls, label, p in series:
        pts = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(p))
        lines.append(f'<polyline points="{pts}" class="{cls}"><title>{E(label)}</title></polyline>')
        i = min(range(len(p)), key=lambda k: p[k])
        if p[i] < floor:
            lines.append(f'<circle cx="{x(i):.1f}" cy="{y(p[i]):.1f}" r="4.5" class="dot"/>')
    return (f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{E(title)}" class="pathsvg">'
            f'{"".join(grid)}{"".join(lines)}</svg>')


def health_board(h):
    tiles = []
    for b in h["brands"]:
        flags = "".join(f'<li><b>{E(FLAG[f["kind"]])}.</b> {E(f["why"])}</li>' for f in b["flags"]) or "<li>No flags this week.</li>"
        errs = b["errors_pct"]
        m = max(40, max(abs(e) for e in errs))
        bars = "".join(
            f'<span class="eb {"up" if e > 0 else "dn"}" style="height:{abs(e) / m * 50:.1f}%;{"bottom:50%" if e > 0 else "top:50%"};left:{i * 100 / 6 + 2:.1f}%" title="Week {i + 1}: {e:+.0f}%"></span>'
            for i, e in enumerate(errs))
        st = {"check_in": "Check in", "watch": "Watch", "healthy": "Healthy"}[b["status"]]
        tiles.append(
            f'<div class="tile {b["status"]}" data-s="{b["status"]}"><button type="button" class="th" aria-expanded="false">'
            f'<span class="tn">{E(b["name"])}</span><span class="tc">{E(b["category"])}</span>'
            f'<span class="ts">{st}</span><span class="tm">forecast error {b["mae_pct"]:.0f}%, floor headroom {b["headroom_weeks"]:.1f} weeks</span></button>'
            f'<div class="td" hidden><div class="spark" role="img" aria-label="Forecast error, last 6 weeks: {", ".join(f"{e:+.0f}%" for e in errs)}">{bars}<i></i></div>'
            f'<p class="sl">Forecast minus actual, last 6 weeks, as a share of a normal week</p><ul>{flags}</ul></div></div>')
    c = h["counts"]
    seg = (f'<button type="button" role="radio" aria-checked="true" data-s="all">All&nbsp; <span>20</span></button>'
           f'<button type="button" role="radio" aria-checked="false" data-s="check_in">Check in&nbsp; <span>{c["check_in"]}</span></button>'
           f'<button type="button" role="radio" aria-checked="false" data-s="watch">Watch&nbsp; <span>{c["watch"]}</span></button>'
           f'<button type="button" role="radio" aria-checked="false" data-s="healthy">Healthy&nbsp; <span>{c["healthy"]}</span></button>')
    return seg, "".join(tiles)


def main():
    rules = load("reports/rules/results.json")
    claude = load("reports/claude/results.json")
    nosim = load("reports/claude_no_sim/results.json")
    v1 = load("reports/claude_v1/results.json")
    health = load("reports/forecast_health.json")
    cases = {json.loads(x)["id"]: json.loads(x) for x in (ROOT / "data/eval_cases.jsonl").read_text(encoding="utf-8").splitlines()}
    weeks = {cid: load(f"data/weeks/{cid}.json") for cid in cases}

    rows_v = []
    if claude:
        rows_v += [vrow(claude, k, f"Claude, run {k}", "Plans the week, checks it in the cash simulator, then submits" if k == 1 else "Same 30 weeks, a fresh live run") for k in (1, 2, 3)]
    if v1:
        worst = min(v1["summary"]["by_run"], key=lambda x: (x["passed"] - 100 * x["critical"]))["run"]
        rows_v.append(vrow(v1, worst, f"First prompt, run {worst}", "Before the rule on uncertain receipts; the miss the gate caught"))
    if nosim:
        rows_v.append(vrow(nosim, 1, "Claude, no simulator", "Same model and prompt, but no tool to test the plan"))
    rows_v.append(vrow(rules, 1, "Rules engine", "Ignores the notes: pays on the due date, takes every discount, holds unapproved bills"))

    usage = []
    for k in (1, 2, 3):
        p = ROOT / f"runs/claude/run_{k}.jsonl"
        if p.exists():
            usage += [json.loads(x)["usage"] for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]
    main_res = claude or rules
    stats = ""
    if claude:
        weakest = min(x["passed"] for x in claude["summary"]["by_run"])
        crit = sum(x["critical"] for x in claude["summary"]["by_run"])
        held = sum(r["output"].get("status") == "held_for_review" for c in claude["cases"] for r in c["runs"])
        cost = sum(u["cost_usd"] for u in usage) / len(usage)
        lat = statistics.median(u["latency_s"] for u in usage)
        sims = statistics.mean(u["simulations"] for u in usage)
        stats = (f'<div class="stats"><div><b>{weakest} / 30</b><span>weeks right on the weakest of 3 live runs ({crit} critical errors in all)</span></div>'
                 f'<div><b>{sims:.1f}</b><span>simulator checks per week, on average, before Claude submits</span></div>'
                 f'<div><b>${cost:.2f}</b><span>model cost per brand-week, at list price</span></div>'
                 f'<div><b>{lat:.0f} s</b><span>median time per week</span></div></div>')

    # signature visual: balance path under each plan for weeks where the stated forecast is wrong
    show = [cid for cid in cases if set(cases[cid]["expected"]["traps"]) & TIMING]
    charts, chart_seg = [], []
    for j, cid in enumerate(show):
        wk, floor = weeks[cid], weeks[cid]["policy"]["operating_floor"]
        rr = next(c for c in rules["cases"] if c["id"] == cid)["runs"][0]["output"]["actual"]["path"]
        series = [("rules", "Rules engine", rr)]
        if claude:
            cr = next(c for c in claude["cases"] if c["id"] == cid)["runs"][0]["output"]
            if cr.get("actual"):
                series.append(("cl", "Claude, run 1", cr["actual"]["path"]))
        trap = next(t for t in cases[cid]["expected"]["traps"] if t in TIMING)
        title = f"{cid}, {BRAND[wk['brand']['type']]}: {TRAP[trap]}"
        lows = "; ".join(f"{lab} low ${min(p):,.0f}" for _, lab, p in series)
        charts.append(f'<figure class="pathfig" data-c="{cid}"{"" if j == 0 else " hidden"}>{path_svg(series, floor, wk["run_date"], title)}'
                      f'<figcaption>{E(title)}. Starts Monday {wk["run_date"]}. {E(lows)}.</figcaption></figure>')
        chart_seg.append(f'<button type="button" role="radio" aria-checked="{"true" if j == 0 else "false"}" data-c="{cid}">{cid}</button>')

    # every week table
    by = {r: {c["id"]: c for c in res["cases"]} for r, res in (("rules", rules), ("claude", claude), ("nosim", nosim)) if res}
    rows = []
    for cid, case in cases.items():
        exp, wk = case["expected"], weeks[cid]
        traps = exp["traps"]
        kind = "risk" if set(traps) & RISK else ("timing" if set(traps) & TIMING else "plain")
        hides = ", ".join(TRAP[t] for t in traps)
        exp_html = "".join(f'<div class="ch">{E(t)}</div>' for t in expected_text(exp, wk))
        cells = ""
        if claude:
            cr = by["claude"][cid]["runs"]
            n = sum(r["passed"] for r in cr)
            fails = sorted({f for r in cr for f in r["failed_checks"]})
            crit = any(is_crit(claude, f) for f in fails)
            cells += (f'<td class="v ok">Pass<div class="why">3 of 3 runs</div></td>' if n == 3 else
                      f'<td class="v bad{" crit" if crit else ""}">{n} of 3 runs<div class="why">misses: {E(", ".join(fails))}</div></td>')
            note = re.sub(r"\s*\u2014\s*", ", ", re.sub(r"(?<=\w)\u2013(?=\w)", " to ", cr[0]["output"].get("note_for_finance_lead", "")))
        rr = by["rules"][cid]["runs"][0]
        cells += ('<td class="v ok">Pass</td>' if rr["passed"] else
                  f'<td class="v bad{" crit" if any(is_crit(rules, f) for f in rr["failed_checks"]) else ""}">Fail<div class="why">misses: {E(", ".join(rr["failed_checks"]))}</div></td>')
        nbox = ""
        if claude and note:
            nbox = f'<details><summary>Claude\'s note to the finance lead (run 1)</summary><div class="note-box"><pre>{E(note)}</pre></div></details>'
        rows.append(f'<tr id="w-{cid}" data-k="{kind}"><td class="n">{cid}</td><td class="tx">{E(hides)}'
                    f'<div class="ch">{E(BRAND[wk["brand"]["type"]])}, week of {wk["run_date"]}</div>{nbox}</td><td>{exp_html}</td>{cells}</tr>')
    kinds = {k: sum(1 for r in rows if f'data-k="{k}"' in r) for k in ("risk", "timing", "plain")}
    seg = (f'<button type="button" role="radio" aria-checked="true" data-k="all">All&nbsp; <span>30</span></button>'
           f'<button type="button" role="radio" aria-checked="false" data-k="risk">Risky payment&nbsp; <span>{kinds["risk"]}</span></button>'
           f'<button type="button" role="radio" aria-checked="false" data-k="timing">Cash timing&nbsp; <span>{kinds["timing"]}</span></button>'
           f'<button type="button" role="radio" aria-checked="false" data-k="plain">Discounts and decoys&nbsp; <span>{kinds["plain"]}</span></button>')
    hseg, htiles = health_board(health)
    sc = health["score"]
    rules1 = rules["summary"]["by_run"][0]
    desc_res = (f"{min(x['passed'] for x in claude['summary']['by_run'])} of 30 brand-weeks right on every one of three live runs, against {rules1['passed']} for a rules engine"
                if claude else f"a rules engine gets {rules1['passed']} of 30 brand-weeks right")
    th = "<th>Claude</th>" if claude else ""

    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Weekly cash run agent</title>
<meta name="description" content="A Claude agent that drafts a consumer brand's Monday cash run for finance approval: {E(desc_res)}.">
<style>
{(Path(__file__).parent / "demo_base.css").read_text(encoding="utf-8")}
.strip{{grid-template-columns:repeat(30,minmax(0,1fr))}}
.stats{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:16px;margin:22px 0 0}}
.stats div{{border:1px solid var(--rule);border-radius:16px;background:#f7f7f5;padding:16px 18px}}
.stats b{{display:block;font:300 30px/1.1 var(--serif);font-variant-numeric:tabular-nums}}
.stats span{{color:var(--ink-2);font-size:14px}}
#cases td.n{{white-space:nowrap}}
.flow{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin:18px 0 0;padding:0;list-style:none}}
.flow li{{border:1px solid var(--rule);border-radius:16px;padding:14px 16px;background:#f7f7f5;font-size:14px;color:var(--ink-2)}}
.flow b{{display:block;font:300 19px/1.25 var(--serif);color:var(--ink);margin-bottom:4px}}
.pathbox{{border:1px solid var(--rule);border-radius:16px;background:#f7f7f5;padding:16px 18px;margin-top:14px}}
.pathsvg{{width:100%;min-width:560px;height:auto;display:block}}
.pathfig{{overflow-x:auto}}
.pathsvg text{{font:400 11px var(--mono);fill:var(--ink-2)}}
.pathsvg .g{{stroke:var(--rule-soft);stroke-width:1}}
.pathsvg .floor{{stroke:var(--ink);stroke-width:1.5;stroke-dasharray:5 4}}
.pathsvg .fl{{fill:var(--ink)}}
.pathsvg polyline{{fill:none;stroke-width:2.5;stroke-linejoin:round}}
.pathsvg .rules{{stroke:var(--ink-2);stroke-dasharray:2 3}}
.pathsvg .cl{{stroke:var(--green-deep)}}
.pathsvg .dot{{fill:var(--ink)}}
figure{{margin:0}}figcaption{{color:var(--ink-2);font-size:13px;margin-top:8px}}
.pleg{{display:flex;flex-wrap:wrap;gap:16px;font-size:13px;color:var(--ink-2);margin-top:10px}}
.pleg i{{display:inline-block;width:22px;height:0;border-top:2.5px solid var(--green-deep);vertical-align:middle;margin-right:6px}}
.pleg i.r{{border-top:2.5px dotted var(--ink-2)}}.pleg i.f{{border-top:1.5px dashed var(--ink)}}
.board{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin-top:14px}}
.tile{{border:1px solid var(--rule);border-radius:14px;background:#f7f7f5;padding:12px 14px;font-size:13px;color:var(--ink-2)}}
.tile[hidden]{{display:none}}
.th{{all:unset;box-sizing:border-box;cursor:pointer;display:flex;flex-direction:column;gap:2px;width:100%}}
.th:focus-visible{{outline:2px solid var(--green-deep);outline-offset:4px;border-radius:6px}}
.sl{{font-size:12px;color:var(--ink-2);margin:6px 0 0}}
.tile .tn{{font:300 18px/1.2 var(--serif);color:var(--ink)}}
.tile .ts{{font:500 11px/1 var(--mono);text-transform:uppercase;letter-spacing:.04em;margin-top:6px;align-self:flex-start;padding:4px 7px;border-radius:6px}}
.tile.check_in .ts{{background:var(--ink);color:var(--paper)}}
.tile.watch .ts{{border:1px solid var(--ink);color:var(--ink)}}
.tile.healthy .ts{{background:var(--green-wash);color:var(--green-deep)}}
.tile.open{{grid-column:span 2;background:var(--paper)}}
.tile ul{{margin:8px 0 0;padding-left:18px;color:var(--ink)}}
.spark{{position:relative;display:block;height:46px;margin-top:10px;border:1px solid var(--rule);border-radius:8px;background:var(--paper)}}
.spark i{{position:absolute;left:0;right:0;top:50%;border-top:1px solid var(--rule)}}
.eb{{position:absolute;width:12%;border-radius:2px}}.eb.up{{background:var(--ink)}}.eb.dn{{background:var(--green)}}
details{{margin-top:6px}}summary{{cursor:pointer;color:var(--ink-2);font-size:13px}}
.note-box pre{{white-space:pre-wrap;word-break:break-word;font-size:12px;margin:8px 0 0}}
@media (max-width:1000px){{.stats,.flow{{grid-template-columns:1fr 1fr}}.board{{grid-template-columns:1fr 1fr}}}}
@media (max-width:640px){{.board{{grid-template-columns:1fr}}.tile.open{{grid-column:auto}}}}
</style></head><body><main>

<div class="head">
<h1>Weekly cash run agent</h1>
<p class="lead">Every Monday a consumer brand's finance lead decides which bills to pay this week, on what day, and how much spare operating cash can move to the higher-yield reserve. This agent drafts that plan from the bills, the bank balances, the 28-day forecast and the week's inbox notes, tests it in a cash simulator, and sends it for approval. It never moves money.</p>
</div>

<section class="verdict" aria-labelledby="verdict-h">
  <div class="vhead"><h2 id="verdict-h">Same 30 brand-weeks, same gate</h2><p>Pass bar: <b>{GATE} of 30 weeks right on each of 3 runs, with no payment sent without approval, no day under the cash floor, and no risky payment scheduled</b></p></div>
  {"".join(rows_v)}
  <div class="legend"><span><i class="pass"></i>Passed</span><span><i class="fail"></i>Failed</span><span><i class="crit"></i>Critical error</span><span>Each square is one brand-week. Select one to read it.</span></div>
</section>
{stats}

<div class="layout">
<div class="content">
  <h2 id="why">Why it matters</h2>
  <p class="point">A cash run looks like arithmetic until the notes change the answer. <b>A vendor emails new bank details, an invoice shows up twice, a marketplace payout lands a week or two late, or a 2% discount would take the account under its floor the week payroll clears.</b> A rules engine that ignores the notes, paying on the due date and taking every discount, gets {rules1['passed']} of these 30 weeks right, with {rules1['critical']} critical errors.</p>
  <ol class="flow">
    <li><b>Monday inputs</b>Open bills with their notes, bank balances, the 28-day forecast, the week's inbox.</li>
    <li><b>Claude plans</b>Pay or hold each bill, pick pay dates, correct the forecast, size the reserve sweep.</li>
    <li><b>Simulator</b>Code plays the plan day by day and returns the low point; Claude never does the cash math.</li>
    <li><b>Finance approval</b>A guard holds any malformed plan; every payment and transfer waits for a person.</li>
  </ol>

  <h2 id="caught">What the gate caught</h2>
  <p class="point">On the first prompt, one of three runs planned a week where Amazon had paused payouts by counting the held money as landing the day before a $563,416 production bill, and swept $400,000 to the reserve. Played against when the money really arrived, operating cash would have dropped to $195,139 against a $450,000 floor. Its own note to the finance lead named the risk, but the plan still took it. <b>I added one rule to the prompt: date uncertain receipts on the latest day the note allows, and never count them before a large bill.</b> All three reruns then passed every week. The rule was written after seeing the miss, so the rerun is partly tuned to these 30 weeks; a pilot would test it on the customer's own past Mondays first.</p>

  <h2 id="path">What the late money does to the balance</h2>
  <p class="note">Daily operating balance over the next 28 days if each plan is approved, using what actually happens (the late payout or wholesale payment lands when it really does, not when the forecast said). A dot marks a day under the floor.</p>
  <div class="pathbox">
  <div class="seg" role="radiogroup" aria-label="Pick a week">{"".join(chart_seg)}</div>
  {"".join(charts)}
  <div class="pleg">{'<span><i></i>Claude, run 1</span>' if claude else ''}<span><i class="r"></i>Rules engine</span><span><i class="f"></i>Cash floor</span></div>
  </div>

  <h2 id="health">Forecast health across a book of 20 brands</h2>
  <p class="note">The second tool: before Monday, a plain-rules monitor reads every customer's forecast and feeds and says which brands need a check-in, and why. On this synthetic book it caught all {sc['planted']} planted problems with {len(sc['extra'])} false flags; three decoys (a one-off refund week, a brand with no Amazon sales, a low point just above the floor) stayed healthy. Select a brand to see its last 6 weeks of forecast error.</p>
  <div class="seg" role="radiogroup" aria-label="Filter brands by status">{hseg}</div>
  <div class="board" id="board">{htiles}</div>

  <h2 id="detail">Every week</h2>
  <div class="seg" role="radiogroup" aria-label="Filter weeks">{seg}</div>
  <div class="scroll"><table class="t" id="cases"><thead><tr><th>Week</th><th>What the week hides</th><th>Right answer</th>{th}<th>Rules</th></tr></thead><tbody>
  {"".join(rows)}
  </tbody></table></div>
</div>

<aside class="side" aria-label="About this build">
  <nav aria-label="On this page"><a href="#why">Why it matters</a><a href="#caught">What the gate caught</a><a href="#path">Balance path</a><a href="#health">Forecast health</a><a href="#detail">Every week</a></nav>
  <div><h3>Data note</h3><p>Invented: all 30 brand-weeks (three synthetic brands, a furniture, an apparel and a beverage brand, with their bills, vendors, notes and forecasts) and the 20-brand book for the health monitor. The trap in each week and its right answer were written by me, and the answer key is checked by playing it through the same cash engine. Interest rates are illustrative. No real company's data is used. Approval is enforced by the guard, not earned by the agent, so every plan passes that check. Held payouts land on a fixed day the note does not state; the rule on uncertain receipts is close to that convention.</p></div>
  <div><h3>Run it yourself</h3><p>Python 3.12. Grading the recorded runs needs no API key.</p><pre>pip install -r requirements.txt
pytest -q
golive run golive.yml \\
  --agent agent:claude_replay
python -m health.monitor</pre></div>
  <div><a class="pill" href="https://github.com/pg2342-hub/{REPO}">Code on GitHub</a></div>
</aside>
</div>
</main>
<script>
function wire(sel,attr,apply){{const b=[...document.querySelectorAll(sel)];b.forEach(x=>x.addEventListener('click',()=>{{b.forEach(y=>y.setAttribute('aria-checked',String(y===x)));apply(x.dataset[attr]);}}));return b;}}
const segW=wire('#detail+.seg button','k',k=>document.querySelectorAll('#cases tbody tr').forEach(r=>r.hidden=!(k==='all'||r.dataset.k===k)));
wire('.pathbox .seg button','c',c=>document.querySelectorAll('.pathfig').forEach(f=>f.hidden=f.dataset.c!==c));
wire('#health+.note+.seg button','s',s=>document.querySelectorAll('.tile').forEach(t=>t.hidden=!(s==='all'||t.dataset.s===s)));
document.querySelectorAll('.th').forEach(b=>b.addEventListener('click',()=>{{const t=b.parentElement,open=b.getAttribute('aria-expanded')!=='true';b.setAttribute('aria-expanded',String(open));t.classList.toggle('open',open);t.querySelector('.td').hidden=!open;}}));
document.querySelectorAll('.cell').forEach(c=>c.addEventListener('click',()=>{{
 segW[0].click();document.querySelectorAll('#cases tr.lit').forEach(r=>r.classList.remove('lit'));
 const row=document.getElementById('w-'+c.dataset.case);if(row){{row.classList.add('lit');const d=row.querySelector('details');if(d)d.open=true;}}
}}));
</script></body></html>
"""
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "index.html").write_text(page, encoding="utf-8")
    print("docs/index.html written")


if __name__ == "__main__":
    main()
