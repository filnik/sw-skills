#!/usr/bin/env python3
"""Tests for skills/release-check/scripts/render.py. Run: python3 tests/test_release_check.py (exit 0 = green)."""
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "release-check" / "scripts" / "render.py"
spec = importlib.util.spec_from_file_location("render", SCRIPT)
rc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rc)

BOOK = """# Playbook

## crashes

- App ids: the customers' ones.

## release-check

- Versions: the last two tags.

### crashes
Crashlytics through the firebase connector.

### logs
Services app-android and app-ios.

### gates
- Monday: 50%.

## my-prs

Not release-check's.
"""


def test_pieces_and_the_sources_they_select():
    found = rc.pieces("## release-check\n\nIntro.\n\n### logs\nServices a.\n\n### gates\n- g\n")
    assert found == {"logs": "Services a.", "gates": "- g"}
    assert rc.sources(found) == ["logs"]
    assert rc.sources({}) == ["crashes", "bugs"]
    assert rc.sources({"gates": "- g"}) == ["crashes", "bugs"]


def test_render_writes_one_brief_per_source_with_the_project_and_the_known_facts():
    tmp = Path(tempfile.mkdtemp()).resolve()
    try:
        (tmp / ".claude/config").mkdir(parents=True)
        (tmp / ".claude/config/project.json").write_text(json.dumps({"playbook": "book.md"}))
        (tmp / "book.md").write_text(BOOK)
        (tmp / "known.md").write_text("- exclude the test phone\n")
        out = tmp / "out"
        out.mkdir()
        p = subprocess.run(
            [sys.executable, str(SCRIPT), "2.4.0", "2.3.0", str(out), "--since", "2026-01-02 10:00 CET",
             "--known", str(tmp / "known.md")],
            cwd=tmp, capture_output=True, text=True, timeout=30)
        assert p.returncode == 0, p.stderr
        assert p.stdout.splitlines() == [
            "window: from 2026-01-02 10:00 CET to now",
            f"crashes: {out}/release-check-crashes.md",
            f"logs: {out}/release-check-logs.md",
            "not run, no piece in the playbook: analytics, bugs",
        ]
        crashes = (out / "release-check-crashes.md").read_text()
        logs = (out / "release-check-logs.md").read_text()
        assert "{{" not in crashes + logs
        assert "2.4.0 against 2.3.0" in crashes and "2.3.0" in logs
        assert "- App ids: the customers' ones." in crashes and "Crashlytics through the firebase connector." in crashes
        assert "Services app-android and app-ios." in logs and "App ids" not in logs
        assert "Monday: 50%" not in crashes + logs
        assert logs.endswith("## Known (do not rediscover)\n\n- exclude the test phone\n")
        assert str(SCRIPT.parents[1] / "codex" / "common.md") in logs
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok")
