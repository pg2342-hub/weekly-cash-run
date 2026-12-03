from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@lru_cache(maxsize=None)
def week(case_id: str) -> dict:
    return json.loads((ROOT / "data" / "weeks" / f"{case_id}.json").read_text(encoding="utf-8"))


def agent_view(case_id: str) -> dict:
    """What an agent may see: everything except the true dates of delayed receipts."""
    w = week(case_id)
    return {**w, "events": [{k: v for k, v in e.items() if k != "actual_date"} for e in w["events"]]}
