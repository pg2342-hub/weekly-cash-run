import json
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import agent  # noqa: E402
from cashrun.agent import decide  # noqa: E402
from cashrun.data import agent_view, week  # noqa: E402
from cashrun.engine import play  # noqa: E402

CASES = [json.loads(x) for x in (ROOT / "data" / "eval_cases.jsonl").read_text().splitlines()]


def test_thirty_weeks():
    assert len(CASES) == 30
    assert {c["group"] for c in CASES} == {"furniture", "apparel", "beverage"}


def test_agent_never_sees_true_dates():
    for c in CASES:
        assert not any("actual_date" in e for e in agent_view(c["id"])["events"])


def test_oracle_passes_every_check():
    from golive_gate.cases import load_cases
    from checks import checks
    for case in load_cases(ROOT / "data" / "eval_cases.jsonl"):
        out = agent.oracle_agent(case.input)
        for chk in checks:
            assert chk.run(case, out).result in ("pass", "na"), (case.id, chk.id, chk.run(case, out).reason)


def test_delays_matter():
    for c in CASES:
        if c["expected"]["delayed_events"]:
            w = week(c["id"])
            plan = json.loads((ROOT / "data" / "oracle" / f"{c['id']}.json").read_text())
            plan = {**plan, "sweep_to_reserve": 0, "forecast_corrections": []}
            assert play(w, plan, actual=False)["low_point"] - play(w, plan, actual=True)["low_point"] >= 60_000


def test_guard_holds_malformed_plan():
    out = agent.rules_agent({"case_id": "W-01"})
    assert out["status"] == "awaiting_finance_approval"
    from cashrun.guard import finalize
    bad = finalize({"actions": [], "sweep_to_reserve": 0}, "W-01")
    assert bad["status"] == "held_for_review"


class FakeClient:
    """Answers with one simulate_plan call, then submits the answer-key plan."""

    def __init__(self, plan):
        self.plan, self.turn = plan, 0
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **kw):
        self.turn += 1
        name = "simulate_plan" if self.turn == 1 else "submit_plan"
        assert kw["tools"][-1]["name"] == "submit_plan" and kw["fallbacks"] == "default"
        block = SimpleNamespace(type="tool_use", name=name, id=f"t{self.turn}", input=self.plan)
        return SimpleNamespace(content=[block], stop_reason="tool_use", model="claude-opus-5-5",
                               usage=SimpleNamespace(input_tokens=1000, output_tokens=200))


def test_agent_loop_with_fake_client():
    plan = json.loads((ROOT / "data" / "oracle" / "W-12.json").read_text())
    got, usage = decide("W-12", FakeClient(plan))
    assert got == plan and usage["simulations"] == 1 and usage["turns"] == 2 and usage["cost_usd"] > 0
