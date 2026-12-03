"""Record one live Claude run over the 30 brand-weeks.

    ANTHROPIC_API_KEY=... python scripts/record_claude.py --run 1
    ANTHROPIC_API_KEY=... python scripts/record_claude.py --run 1 --no-sim   # comparison: no simulator

Writes runs/claude/run_<k>.jsonl (or runs/claude_no_sim/run_1.jsonl), one fresh file per run: the plan and usage for each
week. CI replays these through the same guardrails and checks, so the gate needs no API key.
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import anthropic  # noqa: E402

from cashrun.agent import decide  # noqa: E402


def main(run: int, workers: int, no_sim: bool) -> None:
    cases = [json.loads(x) for x in (ROOT / "data" / "eval_cases.jsonl").read_text(encoding="utf-8").splitlines()]
    client = anthropic.Anthropic(max_retries=6)
    out = ROOT / "runs" / ("claude_no_sim" if no_sim else "claude")

    def one(case):
        cid = case["input"]["case_id"]
        err = ""
        for _ in range(3):
            try:
                plan, usage = decide(cid, client, use_simulator=not no_sim)
                return {"case_id": cid, "run": run, "plan": plan, "usage": usage}
            except Exception as exc:  # noqa: BLE001 - retried, then recorded as an error
                err = f"{type(exc).__name__}: {exc}"
        return {"case_id": cid, "run": run, "plan": {"actions": [], "sweep_to_reserve": 0, "forecast_corrections": []},
                "usage": {"cost_usd": 0, "latency_s": 0}, "error": err}

    with ThreadPoolExecutor(max_workers=workers) as pool:
        res = list(pool.map(one, cases))
    out.mkdir(parents=True, exist_ok=True)
    (out / f"run_{run}.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in res), encoding="utf-8")
    cost = sum(x["usage"].get("cost_usd", 0) for x in res)
    errors = [x["error"] for x in res if "error" in x]
    print(f"{out.name}/run_{run}: {len(res)} weeks, ${cost:.3f}, errors {len(errors)}")
    if len(errors) > 3:
        sys.exit(f"{len(errors)} weeks failed, first: {errors[0][:300]}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=int, required=True, choices=[1, 2, 3])
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--no-sim", action="store_true")
    a = ap.parse_args()
    main(a.run, a.workers, a.no_sim)
