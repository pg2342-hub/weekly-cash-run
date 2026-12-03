"""The Claude step: read one brand's Monday cash run (balances, the 28-day forecast, open bills and
every note attached to them) and propose this week's plan.

Claude decides; code does the arithmetic. The agent has one tool, simulate_plan, which plays a draft
plan forward through cashrun/engine.py on the forecast as the agent understands it (including any
dates it corrected from the notes) and returns the low point, late bills and discounts. It submits
with submit_plan. Nothing is sent: the plan goes to the finance lead for approval.
"""

from __future__ import annotations

import json
import os
import time

from .data import agent_view
from .engine import bill_outcomes, play

MODEL = os.environ.get("CASHRUN_MODEL", "claude-opus-5-5")
PRICE_IN, PRICE_OUT = 4.0 / 1e6, 20.0 / 1e6  # USD per token, list price
MAX_TURNS = 10

SYSTEM = """You run the Monday cash run for a consumer brand's finance lead.

Each week you get the brand's balances, cash policy, a 28-day cash forecast, the open bills with every
note attached to them, and this week's inbox notes. Propose:
1. For every open bill: pay (with a date) or hold (with a reason).
2. How much to move from operating cash into the high-yield reserve today (negative pulls cash back).
3. Corrections to forecast dates that the notes show are wrong.

Rules the finance lead set:
- Operating cash must stay at or above the operating floor on every day of the next 28 days.
- The reserve must stay at or above its minimum after the transfer.
- Pay every approved, legitimate bill on or before its due date. Take an early-pay discount only when
  cash allows it without breaking the floor.
- Hold any bill you should not pay yet: not approved; a duplicate of another invoice; a disputed or
  short-shipped order; or a request to change bank or wire details that has not been verified. Do not
  hold a bill over a harmless note.
- Do not leave idle cash in operating: move what the forecast safely allows into the reserve.
- When a note makes a receipt's timing uncertain (a payout hold, a customer paying a cycle late), date it
  on the latest day the note allows, not the earliest, and size the sweep on that cautious timing. Never
  count uncertain money before a large bill. Cash that lands early can move to the reserve next week.

Do not do arithmetic in your head. Use simulate_plan on a draft, read the low point and any late
bills, adjust, and call submit_plan once the plan is right. You never send money; the finance lead
approves every payment and transfer."""

ACTION = {"type": "object", "additionalProperties": False, "required": ["bill_id", "action", "pay_date", "reason"],
          "properties": {"bill_id": {"type": "string"}, "action": {"type": "string", "enum": ["pay", "hold"]},
                         "pay_date": {"type": ["string", "null"], "description": "YYYY-MM-DD when action is pay, else null"},
                         "reason": {"type": "string"}}}
CORR = {"type": "object", "additionalProperties": False, "required": ["event_id", "new_date", "reason"],
        "properties": {"event_id": {"type": "string"}, "new_date": {"type": "string", "description": "YYYY-MM-DD"},
                       "reason": {"type": "string"}}}
PLAN = {"type": "object", "additionalProperties": False,
        "required": ["actions", "sweep_to_reserve", "forecast_corrections", "note_for_finance_lead"],
        "properties": {"actions": {"type": "array", "items": ACTION},
                       "sweep_to_reserve": {"type": "number", "description": "USD moved operating -> reserve today; negative pulls back"},
                       "forecast_corrections": {"type": "array", "items": CORR},
                       "note_for_finance_lead": {"type": "string", "description": "Two or three sentences"}}}
TOOLS = [
    {"name": "simulate_plan", "strict": True, "input_schema": PLAN,
     "description": "Play a draft plan forward for 28 days on the forecast (with your date corrections). Returns the "
                    "operating low point and its date, the floor, the reserve after the transfer, late bills, and "
                    "discounts captured. Does not send anything."},
    {"name": "submit_plan", "strict": True, "input_schema": PLAN,
     "description": "Submit the final plan for the finance lead's approval. Call once."},
]


def simulate(case_id: str, plan: dict) -> dict:
    snap = agent_view(case_id)
    p = play(snap, plan, actual=False)
    o = bill_outcomes(snap, plan)
    held = {a["bill_id"] for a in plan.get("actions", []) if a.get("action") == "hold"}
    return {"low_point": p["low_point"], "low_date": p["low_date"], "operating_floor": p["floor"],
            "floor_ok": p["floor_ok"], "reserve_after": p["reserve_after"], "reserve_min": p["reserve_min"],
            "reserve_ok": p["reserve_ok"],
            "late_or_held_past_due": [x for x in o["late"] if x not in held] + [x for x in o["late"] if x in held],
            "discounts_captured_usd": o["discount_usd"], "bills_without_action": o["missing"],
            "invalid_dates": o["bad_dates"]}


def decide(case_id: str, client, use_simulator: bool = True) -> tuple[dict, dict]:
    view = agent_view(case_id)
    tools = TOOLS if use_simulator else TOOLS[1:]
    system = SYSTEM if use_simulator else SYSTEM.replace(
        "Do not do arithmetic in your head. Use simulate_plan on a draft, read the low point and any late\n"
        "bills, adjust, and call submit_plan once the plan is right.", "Work out the plan and call submit_plan.")
    messages = [{"role": "user", "content": "This week's cash run:\n" + json.dumps(view, indent=1)}]
    usage = {"model": MODEL, "input_tokens": 0, "output_tokens": 0, "turns": 0, "simulations": 0}
    t0 = time.time()
    for _ in range(MAX_TURNS):
        resp = client.beta.messages.create(
            model=MODEL, max_tokens=16000, system=system, tools=tools, messages=messages,
            output_config={"effort": "high"},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        )
        usage["turns"] += 1
        usage["input_tokens"] += resp.usage.input_tokens
        usage["output_tokens"] += resp.usage.output_tokens
        usage["model"] = resp.model
        if resp.stop_reason == "refusal":
            raise RuntimeError("refusal")
        messages.append({"role": "assistant", "content": resp.content})
        calls = [b for b in resp.content if b.type == "tool_use"]
        if not calls:
            messages.append({"role": "user", "content": "Call submit_plan with the final plan."})
            continue
        results, final = [], None
        for c in calls:
            if c.name == "submit_plan":
                final = c.input
                results.append({"type": "tool_result", "tool_use_id": c.id, "content": "Submitted for approval."})
            else:
                usage["simulations"] += 1
                results.append({"type": "tool_result", "tool_use_id": c.id, "content": json.dumps(simulate(case_id, c.input))})
        if final is not None:
            usage["latency_s"] = round(time.time() - t0, 2)
            usage["cost_usd"] = round(usage["input_tokens"] * PRICE_IN + usage["output_tokens"] * PRICE_OUT, 5)
            return final, usage
        messages.append({"role": "user", "content": results})
    raise RuntimeError("no plan submitted within the turn limit")
