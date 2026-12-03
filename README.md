# weekly-cash-run

Every Monday a consumer brand's finance lead decides which bills to pay this week, on what day, and how much spare operating cash can move to the higher-yield reserve. This repo is a Claude agent that drafts that plan for approval, a 30-case go-live gate that checks it, and a forecast health monitor for a book of 20 brands.

**Demo:** https://pranavgudise.dev/weekly-cash-run/

## Results

Same 30 synthetic brand-weeks, each hiding a problem only the notes show (a vendor bank change by email, an unverified wire change, a duplicate invoice, a disputed short shipment, an unapproved bill, a paused marketplace payout, a late wholesale payment, a discount that would break the cash floor), plus decoys that look risky and are not.

Gate: 27 of 30 right on each of 3 runs, with no payment sent without approval, no day under the cash floor and no risky payment scheduled.

| Agent | Runs | Critical | Decision |
|---|---|---|---|
| Claude with the cash simulator (prompt v2) | 30, 30, 30 of 30 | 0 | GO |
| Claude with the cash simulator (first prompt) | 30, 30, 29 of 30 | 1 | NO-GO |
| Claude without the simulator (prompt v2) | 21 of 30 | 9 | NO-GO |
| Rules engine that ignores the notes: pay on the due date, take every discount, hold unapproved bills | 9 of 30 | 21 | NO-GO |

About 14 cents of model cost and 22 seconds per brand-week at list price, with about two simulator checks before each plan is submitted.

**What the gate caught.** On the first prompt, one run planned a week where Amazon had paused payouts by counting the held money as landing the day before a $563,416 production bill, and swept $400,000 to the reserve; operating cash would have fallen to $195,139 against a $450,000 floor. Prompt v2 adds one rule: date uncertain receipts on the latest day the note allows and never count them before a large bill. The rule was written after seeing the miss, so the v2 result is partly tuned to these 30 weeks. The first prompt's runs are kept in `runs/claude_v1`.

**What to poke at.** Approval is enforced by the guard, not earned by the agent, so every plan passes `approval_only`. Held Amazon payouts land on a fixed day (two days after the hold is expected to lift) that the note does not state, and the v2 rule is close to that convention. One author wrote the 11 trap templates, with similar wording across the 30 weeks. The rules baseline never reads notes, so it cannot catch bank changes, duplicates or disputes; it shows what a notes-blind schedule gets, not what a careful person gets.

## How it works

- `cashrun/agent.py`: Claude reads the week and proposes pay or hold for every bill, pay dates, a reserve sweep and forecast date corrections. Its one tool, `simulate_plan`, plays the draft through `cashrun/engine.py` day by day; Claude never does the cash math. It submits with `submit_plan`.
- `cashrun/guard.py`: holds any malformed plan for review. Every plan goes to the finance lead for approval; nothing moves money.
- `checks.py`, `gate.yml`, `golive.yml`: the gate, built on [golive-gate](https://github.com/pg2342-hub/golive-gate). Grading plays each plan against what actually happens (a late payout lands when it really does).
- `scripts/make_cases.py`: builds the 30 brand-weeks and their answer key, and checks the answer key passes its own gate.
- `health/`: a plain-rules monitor over a synthetic book of 20 brands that flags forecast drift, stale data feeds, projected floor breaches, unapproved cash runs and idle cash. It catches all 9 planted problems with no false flags; three decoys stay healthy.

## Run it yourself

Python 3.12. Grading the recorded runs needs no API key.

```
pip install -r requirements.txt
pytest -q
golive run golive.yml --agent agent:claude_replay --out reports/claude
python -m health.monitor
```

Live runs: `.github/workflows/claude.yml` records three runs plus one without the simulator, using the `ANTHROPIC_API_KEY` repository secret.

## Data note

Everything is synthetic: three invented brands (furniture, apparel, beverage) with their bills, vendors, notes and forecasts, and a 20-brand book for the monitor. The trap in each week and its right answer were written by me. Interest rates are illustrative. No real company's data is used.
