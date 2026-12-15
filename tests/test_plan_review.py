#!/usr/bin/env python3
"""Tests for skills/review-codex/scripts/plan_review.py. Run: python3 tests/test_plan_review.py (exit 0 = green)."""
import contextlib
import importlib.util
import io
import json
import tempfile
from pathlib import Path

path = Path(__file__).resolve().parents[1] / "skills" / "review-codex" / "scripts" / "plan_review.py"
spec = importlib.util.spec_from_file_location("plan_review", path)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

TEXT = ("design.md says the upload retries forever on a lost connection, but tasks.md has no task that bounds it, "
        "so a phone offline for a day keeps the queue busy and the battery drains while nothing reaches the server.")


def folder() -> Path:
    tmp = Path(tempfile.mkdtemp()).resolve()
    change = tmp / "change"
    change.mkdir()
    (change / "design.md").write_text("# Design\n\nRetry the upload until it succeeds.\n", encoding="utf-8")
    (change / "tasks.md").write_text("## 1. Upload\n- [ ] 1.1 Retry the upload\n", encoding="utf-8")
    out = tmp / "out"
    out.mkdir()
    req = {"format": m.FORMAT, "kind": "design", "change": str(change), "checkout": str(tmp), "head": "a" * 40,
           "ticket": None, "context": [], "decided": None, "previous": None, "previous_ids": [], "answers": None,
           "before": None, "next_id": 1, "name": "t", "effort": None, "created": "2026-01-01T00:00:00Z",
           "scenarios": []}
    (out / m.REQUEST).write_text(json.dumps(req), encoding="utf-8")
    write_raw(out, "open")
    return out


def write_raw(out: Path, state: str) -> None:
    finding = {"id": "P1", "severity": "MAJOR", "area": "design", "file": "design.md", "line": 3, "text": TEXT,
               "evidence": ["design.md:3: Retry the upload until it succeeds."], "remedy": "Bound the retries.",
               "state": state}
    if state != "open":
        finding["note"] = "The plan already caps the retries in a section the review missed."
    raw = {"read": ["design.md", "tasks.md"], "requirements": [], "findings": [finding],
           "coverage": [{"area": a, "checked": "the plan", "outcome": "nothing to check here, because test"}
                        for a in m.AREAS]}
    (out / m.RAW).write_text(json.dumps(raw), encoding="utf-8")


def check(out: Path, at: str) -> tuple[int, list[str]]:
    m.now = lambda: at
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = m.main(["--check", "--out", str(out)])
    return rc, buf.getvalue().splitlines()


def snapshot(out: Path) -> dict:
    return {p.name: (p.read_bytes(), p.stat().st_mtime_ns, p.stat().st_ino) for p in out.iterdir() if p.is_file()}


def test_a_second_check_on_the_same_raw_writes_nothing_and_prints_the_same_status():
    out = folder()
    first = check(out, "2026-01-01T00:00:01Z")
    before = snapshot(out)
    second = check(out, "2026-01-01T00:00:09Z")
    assert second == first, (first, second)
    assert snapshot(out) == before
    assert json.loads((out / m.FINAL).read_text())["finished"] == "2026-01-01T00:00:01Z"


def test_the_first_check_composes_the_json_and_the_report():
    out = folder()
    rc, lines = check(out, "2026-01-01T00:00:01Z")
    assert rc == 0
    assert lines[-1] == f"plan-review: findings {out / m.FINAL}"
    final = json.loads((out / m.FINAL).read_text())
    assert final["finished"] == "2026-01-01T00:00:01Z" and final["status"] == "findings"
    assert "### P1 MAJOR" in (out / m.REPORT).read_text()


def test_a_changed_raw_recomposes_the_json_and_the_report():
    out = folder()
    check(out, "2026-01-01T00:00:01Z")
    write_raw(out, "dropped")
    rc, lines = check(out, "2026-01-01T00:00:09Z")
    assert rc == 0
    assert lines[-1] == f"plan-review: clean {out / m.FINAL}"
    final = json.loads((out / m.FINAL).read_text())
    assert final["finished"] == "2026-01-01T00:00:09Z" and final["findings"][0]["state"] == "dropped"
    assert "No open finding." in (out / m.REPORT).read_text()


def test_a_report_missing_beside_an_unchanged_json_is_written_again_and_the_json_is_kept():
    out = folder()
    check(out, "2026-01-01T00:00:01Z")
    json_before = (out / m.FINAL).read_bytes()
    report = (out / m.REPORT).read_bytes()
    (out / m.REPORT).unlink()
    rc, _ = check(out, "2026-01-01T00:00:09Z")
    assert rc == 0
    assert (out / m.FINAL).read_bytes() == json_before
    assert (out / m.REPORT).read_bytes() == report


def test_an_invalid_raw_after_a_composition_still_exits_7_and_leaves_the_json():
    out = folder()
    check(out, "2026-01-01T00:00:01Z")
    json_before = (out / m.FINAL).read_bytes()
    (out / m.RAW).write_text("{", encoding="utf-8")
    rc, lines = check(out, "2026-01-01T00:00:09Z")
    assert rc == 7 and lines[-1] == "invalid: not JSON"
    assert (out / m.FINAL).read_bytes() == json_before


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok")
