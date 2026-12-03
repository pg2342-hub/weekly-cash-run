import json

from health.book import DECOYS, build
from health.monitor import check, run, score


def test_monitor_catches_every_planted_problem_and_nothing_else(tmp_path):
    book, key = build()
    p = tmp_path / "book.json"
    p.write_text(json.dumps({"as_of": "2026-11-30", "brands": book}))
    s = score(run(p), key)
    assert s["missed"] == [] and s["extra"] == []


def test_decoys_stay_healthy():
    book, _ = build()
    for i in DECOYS:
        assert check(book[i])["flags"] == [], book[i]["name"]
