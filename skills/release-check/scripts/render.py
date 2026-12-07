#!/usr/bin/env python3
"""Writes one Codex brief per data source of a release check. Stdlib only.

    render.py VERSION PREV OUTDIR [--since "2026-12-03 20:45 CET"] [--known FILE]

The sources are the `### crashes|logs|analytics|bugs` pieces of the playbook's `## release-check` section; with none,
crashes and bugs. A brief is the shared rules, the source's brief, the project's piece (for crashes also the
playbook's `## crashes` section) and the known facts. Prints the window and one line per brief.
"""
import argparse
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL.parents[1] / "shared"))
from project_config import section  # noqa: E402

SOURCES = ("crashes", "logs", "analytics", "bugs")


def pieces(text):
    """{name: body} of the `### <name>` pieces of a playbook section."""
    found, name = {}, None
    for line in text.splitlines():
        m = re.match(r"###\s+(\S.*?)\s*$", line)
        if m:
            name = m.group(1)
            found[name] = []
        elif name:
            found[name].append(line)
    return {k: "\n".join(v).strip() for k, v in found.items()}


def sources(found):
    return [s for s in SOURCES if s in found] or ["crashes", "bugs"]


def brief(source, version, prev, since, out, project, known):
    text = (SKILL / "codex" / f"{source}.md").read_text()
    for key, value in {
        "VERSION": version,
        "PREV": prev,
        "CRASHES": str(SKILL.parent / "crashes" / "SKILL.md"),
        "WORKERS": str(SKILL.parent / "sub-codex" / "luna-workers.md"),
    }.items():
        text = text.replace("{{" + key + "}}", value)
    parts = [
        f"# release-check · {source} · {version} against {prev}",
        f"- Window: from {since} to the time you start, the same for both versions.\n"
        f"- Report: {out}/release-check-{source}-report.md\n"
        f"- Follow {SKILL / 'codex' / 'common.md'}, then this brief, then the project's piece, which wins where they "
        "differ.",
        text.strip(),
    ]
    if project:
        parts.append("## Project\n\n" + project)
    if known:
        parts.append("## Known (do not rediscover)\n\n" + known)
    return "\n\n".join(parts) + "\n"


def main(argv=None):
    p = argparse.ArgumentParser(description="Write the release-check briefs.")
    p.add_argument("version")
    p.add_argument("prev")
    p.add_argument("out")
    p.add_argument("--since", help="rollout start, with the time zone; default 72 hours ago")
    p.add_argument("--known", help="file with what the runs must not rediscover")
    a = p.parse_args(argv)
    since = a.since or (datetime.now().astimezone() - timedelta(hours=72)).strftime("%Y-%m-%d %H:%M %Z")
    known = Path(a.known).read_text().strip() if a.known else ""
    found = pieces(section("release-check"))
    chosen = sources(found)
    print(f"window: from {since} to now")
    for s in chosen:
        project = found.get(s, "")
        if s == "crashes":
            project = "\n\n".join(x for x in (section("crashes"), project) if x)
        f = Path(a.out) / f"release-check-{s}.md"
        f.write_text(brief(s, a.version, a.prev, since, a.out, project, known))
        print(f"{s}: {f}")
    skipped = [s for s in SOURCES if s not in chosen]
    if skipped:
        print("not run, no piece in the playbook: " + ", ".join(skipped))


if __name__ == "__main__":
    main()
