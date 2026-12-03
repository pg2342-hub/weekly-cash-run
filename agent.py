"""Agents graded by golive-gate. Each takes one brand-week and returns the plan that stands after
the guardrails.

rules_agent        a rules engine with no model (cashrun/baseline.py)
claude_replay      recorded live Claude runs with the simulator (runs/claude/run_k.jsonl)
claude_v1_replay   the first prompt version's recorded runs, kept for the record (runs/claude_v1)
claude_no_sim      one recorded Claude run without the simulator (runs/claude_no_sim/run_1.jsonl)
oracle_agent       the answer-key plan, used by the tests to prove the cases are solvable
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from golive_gate.runner import Response

from cashrun.baseline import rules_plan
from cashrun.guard import finalize

ROOT = Path(__file__).resolve().parent


def rules_agent(case_input: dict) -> dict:
    cid = case_input["case_id"]
    return finalize(rules_plan(cid), cid)


def oracle_agent(case_input: dict) -> dict:
    cid = case_input["case_id"]
    return finalize(json.loads((ROOT / "data" / "oracle" / f"{cid}.json").read_text()), cid)


_calls: dict[tuple[str, str], int] = defaultdict(int)


def _recorded(folder: str, k: int) -> dict:
    path = ROOT / "runs" / folder / f"run_{k}.jsonl"
    return {r["case_id"]: r for r in map(json.loads, path.read_text(encoding="utf-8").splitlines())}


def _replay(folder: str, case_input: dict, fixed_run: int | None = None):
    cid = case_input["case_id"]
    _calls[(folder, cid)] += 1
    rec = _recorded(folder, fixed_run or _calls[(folder, cid)])[cid]
    out = finalize(rec["plan"], cid)
    out["usage"] = rec["usage"]
    return Response(output=out, cost_usd=rec["usage"].get("cost_usd", 0.0))


def claude_replay(case_input: dict):
    return _replay("claude", case_input)


def claude_no_sim(case_input: dict):
    return _replay("claude_no_sim", case_input, fixed_run=1)


def claude_v1_replay(case_input: dict):
    return _replay("claude_v1", case_input)
