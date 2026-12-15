#!/usr/bin/env python3
"""Plan review: one Codex run reads an OpenSpec change against its ticket, the code and the repo's rules.

Run (prepares the prompt, runs sub-codex once, checks what it wrote):
    plan_review.py --change DIR --out DIR [--checkout DIR] [--ticket FILE|KEY] [--context FILE]...
                   [--decided FILE] [--previous DIR|JSON --answers FILE [--before DIR]] [--name NAME]
                   [--effort LEVEL] [--prepare]
Check only (after a run launched apart, a Claude agent's run, or an edit of plan-review.raw.json):
    plan_review.py --check --out DIR

--prepare writes the prompt and prints the sub-codex command instead of running it. --check on a raw result already
composed prints the same lines and writes nothing; it rewrites the json and the report once the raw result changes.
Exit: 0 review written, last line `plan-review: <blocking|findings|clean> <json>` · 1 the Codex run failed ·
2 bad arguments or input, nothing started · 3 Codex cannot start inside a sandbox · 4 the checkout is outside the
folders Codex may use · 5 handed to a Claude agent: make the Agent call printed above, then --check ·
7 the run's output is missing or invalid (the problems are printed).
The output format is documented in ../references/plan.md, section Format.
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

FORMAT = "plan-review/1"
# Not resolved: Codex reads the skill by the path it was called with, as the other streams do.
HERE = Path(os.path.abspath(__file__))
SKILL = HERE.parent.parent
SUB_CODEX = SKILL.parent / "sub-codex" / "scripts" / "sub-codex.sh"
SEVERITIES = ("BLOCKING", "MAJOR", "MINOR")
AREAS = ("ticket", "code", "reuse", "design", "rules", "tests", "analytics", "platform", "migration")
STATES = ("open", "resolved", "answered", "dropped")
REQ_STATUS = ("covered", "partial", "missing", "unclear")
ID = re.compile(r"^P([1-9][0-9]*)$")
KEY = re.compile(r"^(#?[0-9]+|[A-Za-z][A-Za-z0-9_]*-[0-9]+)$")
RAW, FINAL, REPORT = "plan-review.raw.json", "plan-review.json", "plan-review.md"
REQUEST, PROMPT, SNAPSHOT, DIFF = "request.json", "prompt.md", "change-at-review", "change.diff"
SCENARIO = re.compile(r"^\s*#{2,6}\s*Scenario:\s*(.+?)\s*#*\s*$", re.I)
HEADING = re.compile(r"^\s*#{1,6}\s+(.+?)\s*$")
TASK = re.compile(r"^\s*[-*]\s+\[[ xX]\]\s+(.+?)\s*$")
TASK_NO = re.compile(r"^(\d+(?:\.\d+)*)\b")
DEVICE_GROUP = re.compile(r"check on a device", re.I)
TEST_TASK = re.compile(r"\btests?\b", re.I)


class Refused(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def git(cwd: Path, *args: str) -> str | None:
    try:
        out = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    return out.stdout.strip()


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise Refused(2, f"cannot read {path}: {e}")


def write_atomic(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def change_files(root: Path) -> list[str]:
    if not root.is_dir():
        return []
    return sorted(str(p.relative_to(root)) for p in root.rglob("*")
                  if p.is_file() and not any(part.startswith(".") for part in p.relative_to(root).parts))


def norm(text: str) -> str:
    text = re.sub(r"[\"'`*_“”‘’]", "", text.lower())
    return re.sub(r"\s+", " ", text).strip()


def scenarios(change: Path) -> list[tuple[str, int, str]]:
    found = []
    for rel in change_files(change / "specs"):
        if not rel.endswith(".md"):
            continue
        for n, line in enumerate(read_text(change / "specs" / rel).splitlines(), 1):
            m = SCENARIO.match(line)
            if m:
                found.append((f"specs/{rel}", n, m.group(1)))
    return found


def tasks(change: Path) -> list[tuple[int, str, str, bool]]:
    """(line, number or '', text, in a "Check on a device" group) for each checkbox task of tasks.md."""
    path = change / "tasks.md"
    if not path.is_file():
        return []
    out, device = [], False
    for n, line in enumerate(read_text(path).splitlines(), 1):
        h = HEADING.match(line)
        if h:
            device = bool(DEVICE_GROUP.search(h.group(1)))
            continue
        t = TASK.match(line)
        if t:
            num = TASK_NO.match(t.group(1))
            out.append((n, num.group(1) if num else "", t.group(1), device))
    return out


def scenario_coverage(change: Path) -> list[str]:
    """One line per scenario: which tasks.md lines name it, and whether each is a test or a device check."""
    task_list = tasks(change)
    lines = []
    for rel, n, title in scenarios(change):
        key = norm(title)
        named = []
        for tn, num, text, device in task_list:
            if key and key in norm(text):
                label = f"task {num}" if num else f"tasks.md:{tn}"
                kind = "device check" if device else ("test task" if TEST_TASK.search(text) else "neither a test nor a device check")
                named.append(f"{label} ({kind})")
        lines.append(f'{rel}:{n} "{title}": ' + ("; ".join(named) if named else "no task names it"))
    return lines


def unified_diff(before: Path, after: Path) -> str:
    chunks = []
    for rel in sorted(set(change_files(before)) | set(change_files(after))):
        a = (before / rel).read_text(encoding="utf-8", errors="replace").splitlines(True) if (before / rel).is_file() else []
        b = (after / rel).read_text(encoding="utf-8", errors="replace").splitlines(True) if (after / rel).is_file() else []
        chunks.extend(difflib.unified_diff(a, b, fromfile=f"before/{rel}", tofile=f"now/{rel}"))
    return "".join(chunks)


def load_review(path: Path) -> dict:
    try:
        data = json.loads(read_text(path))
    except json.JSONDecodeError as e:
        raise Refused(2, f"{path} is not JSON: {e}")
    if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("findings"), list) \
            or not isinstance(data.get("next_id"), int):
        raise Refused(2, f"{path} is not a finished plan review ({FORMAT}): run --check on its folder first")
    return data


def prepare(a: argparse.Namespace) -> dict:
    change = Path(a.change).expanduser().resolve()
    if not change.is_dir() or not any((change / f).exists() for f in ("proposal.md", "design.md", "tasks.md", "specs")):
        raise Refused(2, f"{change} is not an OpenSpec change folder (no proposal.md, design.md, tasks.md or specs/)")
    if a.checkout:
        checkout = Path(a.checkout).expanduser().resolve()
    else:
        top = git(change, "rev-parse", "--show-toplevel")
        if not top:
            raise Refused(2, f"{change} is not inside a git checkout: name the repo it applies to with --checkout")
        checkout = Path(top)
    head = git(checkout, "rev-parse", "HEAD")
    if not head:
        raise Refused(2, f"{checkout} is not a git checkout with a commit")
    ticket = None
    if a.ticket:
        tpath = Path(a.ticket).expanduser()
        if tpath.is_file():
            ticket = {"file": str(tpath.resolve())}
        elif KEY.match(a.ticket):
            ticket = {"key": a.ticket}
        else:
            raise Refused(2, f"--ticket {a.ticket}: neither a file nor a tracker key")
    context = []
    for c in a.context or []:
        p = Path(c).expanduser()
        if not p.is_file():
            raise Refused(2, f"--context {c}: no such file")
        context.append(str(p.resolve()))
    decided = None
    if a.decided:
        p = Path(a.decided).expanduser()
        if not p.is_file():
            raise Refused(2, f"--decided {a.decided}: no such file")
        decided = str(p.resolve())
    if bool(a.previous) != bool(a.answers):
        raise Refused(2, "a delta review needs both --previous (the earlier plan-review.json) and --answers")
    if a.before and not a.previous:
        raise Refused(2, "--before belongs to a delta review: give --previous and --answers too")
    out = Path(a.out).expanduser().resolve()
    previous = answers = before = None
    next_id, previous_ids = 1, []
    if a.previous:
        prev_path = Path(a.previous).expanduser().resolve()
        if prev_path.is_dir():
            prev_path = prev_path / FINAL
        if not prev_path.is_file():
            raise Refused(2, f"--previous {a.previous}: no {FINAL} there")
        prev = load_review(prev_path)
        previous, next_id = str(prev_path), prev["next_id"]
        previous_ids = [f.get("id") for f in prev["findings"]]
        ticket = ticket or prev.get("ticket")
        if out == prev_path.parent:
            raise Refused(2, f"{out} holds the previous review: give the delta review a folder of its own")
        ans = Path(a.answers).expanduser()
        if not ans.is_file():
            raise Refused(2, f"--answers {a.answers}: no such file")
        answers = str(ans.resolve())
        b = Path(a.before).expanduser() if a.before else prev_path.parent / SNAPSHOT
        if a.before and not b.is_dir():
            raise Refused(2, f"--before {a.before}: no such folder")
        before = str(b.resolve()) if b.is_dir() else None
    if (out / FINAL).exists():
        raise Refused(2, f"{out} already holds a finished review: give this review a folder of its own")
    out.mkdir(parents=True, exist_ok=True)
    (out / "work").mkdir(exist_ok=True)
    snap = out / SNAPSHOT
    if snap.exists():
        shutil.rmtree(snap)
    shutil.copytree(change, snap, ignore=shutil.ignore_patterns(".*"))
    if before:
        write_atomic(out / DIFF, unified_diff(Path(before), change) or "(no difference: the change is as it was)\n")
    req = {
        "format": FORMAT, "kind": "delta" if previous else "design", "change": str(change),
        "checkout": str(checkout), "head": head, "ticket": ticket, "context": context, "decided": decided,
        "previous": previous, "previous_ids": previous_ids, "answers": answers, "before": before,
        "next_id": next_id, "name": a.name, "effort": a.effort, "created": now(),
        "scenarios": scenario_coverage(change),
    }
    write_atomic(out / REQUEST, json.dumps(req, indent=2) + "\n")
    write_atomic(out / PROMPT, prompt_text(req, out))
    return req


def prompt_text(req: dict, out: Path) -> str:
    t = req["ticket"]
    if t and "file" in t:
        ticket = f"the file {t['file']}: read it in full, comments included"
    elif t:
        ticket = (f"the key {t['key']}: read it, its comments and its links through your tracker connector, read-only; "
                  "without one, say so in the coverage line of the ticket area")
    else:
        ticket = "none given: the proposal is the only statement of intent, and the ticket area's coverage says so"
    lines = [
        f"You are the reviewer of a plan, before any code is written. Read {SKILL}/codex/plan.md and follow it.",
        "",
        f"Kind: {req['kind']} review",
        f"Change: {req['change']} (an OpenSpec change: read every file in it)",
        f"Checkout: {req['checkout']}, head {req['head']}. First run `git -C {req['checkout']} rev-parse HEAD`:",
        f"if it is not {req['head']}, write nothing and say so in your final message.",
        f"Ticket: {ticket}",
        "Caller's notes, read in full: " + (", ".join(req["context"]) or "none"),
        "Decided, never raised again: " + (req["decided"] or "none"),
    ]
    if req["kind"] == "delta":
        lines += [
            "",
            f"Previous review: {req['previous']} (its findings, by id: {', '.join(req['previous_ids']) or 'none'})",
            f"Answers to it: {req['answers']}",
            (f"The change at that review: {req['before']}; the diff from it to now: {out / DIFF}" if req["before"]
             else "No copy of the change at that review: tell what changed from the answers and the files they name."),
        ]
    lines += [
        f"New findings take ids from P{req['next_id']} on.",
        "",
        "Scenarios in specs/ and the tasks.md lines that name them, as the script matched them by title (confirm "
        "each in tasks.md):",
        *(f"  {s}" for s in req["scenarios"] or ["no scenario found under specs/"]),
        "",
        f"Write {out / RAW}, and scratch files only in {out / 'work'}/. Check it with",
        f"python3 {HERE} --check --out {out}",
        'and fix what it prints until its last line starts with "plan-review:".',
    ]
    return "\n".join(lines) + "\n"


def command(req: dict, out: Path) -> list[str]:
    effort = ["--effort", req["effort"]] if req.get("effort") else ["--important"]
    return ["bash", str(SUB_CODEX), "--full", *effort, "--cd", req["checkout"], "--name", req["name"],
            "--file", str(out / PROMPT)]


def compose(raw: object, req: dict) -> tuple[list[str], dict | None]:
    errors: list[str] = []
    if not isinstance(raw, dict):
        return ["the file is not a JSON object"], None
    read = raw.get("read")
    if not isinstance(read, list) or not read or not all(isinstance(r, str) and r.strip() for r in read):
        errors.append('"read" must list what was read: the ticket, each change file, the rule files, the code')
    coverage = raw.get("coverage")
    cov_areas = []
    if not isinstance(coverage, list):
        errors.append('"coverage" must be a list with one entry per area')
        coverage = []
    for c in coverage:
        if not isinstance(c, dict) or not all(isinstance(c.get(k), str) and c[k].strip() for k in ("area", "checked", "outcome")):
            errors.append(f"coverage entry {c!r} needs area, checked and outcome")
            continue
        if c["area"] not in AREAS:
            errors.append(f'coverage area "{c["area"]}" is not one of {", ".join(AREAS)}')
        cov_areas.append(c["area"])
    for area in AREAS:
        if cov_areas.count(area) != 1:
            errors.append(f'coverage needs exactly one entry for "{area}" (has {cov_areas.count(area)}); '
                          'an area the plan does not touch says "nothing to check here, because …"')
    requirements = raw.get("requirements", [])
    if not isinstance(requirements, list):
        errors.append('"requirements" must be a list, one entry per acceptance criterion')
        requirements = []
    for r in requirements:
        if not isinstance(r, dict) or not all(isinstance(r.get(k), str) and r[k].strip() for k in ("ref", "status", "where")) \
                or r["status"] not in REQ_STATUS:
            errors.append(f"requirement {r!r} needs ref, status ({', '.join(REQ_STATUS)}) and where")
    findings = raw.get("findings")
    if not isinstance(findings, list):
        return errors + ['"findings" must be a list (empty when there are none)'], None
    change, before = Path(req["change"]), Path(req["before"]) if req.get("before") else None
    prev_ids = list(req.get("previous_ids") or [])
    prev_since: dict[str, str] = {}
    if req.get("previous"):
        try:
            prev_since = {f["id"]: f.get("since", "design") for f in load_review(Path(req["previous"]))["findings"]}
        except Refused as e:
            errors.append(str(e))
    seen: dict[str, int] = {}
    out = []
    for i, f in enumerate(findings, 1):
        if not isinstance(f, dict):
            errors.append(f"finding {i} is not an object")
            continue
        fid = f.get("id")
        where = fid if isinstance(fid, str) else f"finding {i}"
        m = ID.match(fid) if isinstance(fid, str) else None
        if not m:
            errors.append(f'{where}: id must be P<n>, as P1')
        elif fid in seen:
            errors.append(f"{where}: the id is used twice")
        else:
            seen[fid] = int(m.group(1))
        sev = f.get("severity")
        if sev not in SEVERITIES:
            errors.append(f"{where}: severity must be one of {', '.join(SEVERITIES)}")
        if f.get("area") not in AREAS:
            errors.append(f"{where}: area must be one of {', '.join(AREAS)}")
        state = f.get("state", "open")
        if state not in STATES:
            errors.append(f"{where}: state must be one of {', '.join(STATES)}")
        for flag in ("suspicion", "wording"):
            if flag in f and not isinstance(f[flag], bool):
                errors.append(f"{where}: {flag} must be true or false")
        if f.get("wording") is True and sev != "MINOR":
            errors.append(f"{where}: a wording finding is MINOR; one that misleads a reader is not wording")
        rel, line = f.get("file"), f.get("line")
        target = None
        if not isinstance(rel, str) or not rel.strip() or rel.startswith("/") or ".." in Path(rel).parts:
            errors.append(f"{where}: file must be a path inside the change folder, as design.md or specs/x/spec.md")
        else:
            for root in (change, before):
                if root and (root / rel).is_file():
                    target = root / rel
                    break
            if target is None:
                errors.append(f"{where}: {rel} is not a file of the change; code locations go in evidence")
        if line != "-" and not (isinstance(line, int) and not isinstance(line, bool) and line >= 1):
            errors.append(f'{where}: line must be a line number or "-"')
        elif isinstance(line, int) and target is not None:
            count = len(target.read_text(encoding="utf-8", errors="replace").splitlines())
            if line > count:
                errors.append(f"{where}: {rel} has {count} lines, not {line}")
        text = f.get("text")
        if not isinstance(text, str) or not 40 <= len(text.strip()) <= 1000:
            size = len(text.strip()) if isinstance(text, str) else 0
            errors.append(f"{where}: text has {size} characters; write 200–500: what the plan says, the input or "
                          "state where it goes wrong, the consequence")
        ev = f.get("evidence")
        if not isinstance(ev, list) or not 1 <= len(ev) <= 8 or not all(isinstance(e, str) and e.strip() for e in ev):
            errors.append(f'{where}: evidence must list 1 to 8 "path:line: quoted text" strings')
        if state == "open" and not (isinstance(f.get("remedy"), str) and f["remedy"].strip()):
            errors.append(f"{where}: an open finding needs a remedy, the smallest change to the plan")
        carried = isinstance(fid, str) and fid in prev_ids
        if (state != "open" or carried) and not (isinstance(f.get("note"), str) and f["note"].strip()):
            errors.append(f"{where}: needs a note: " + ("why the answer holds, where it was fixed, or what is still wrong"
                                                        if carried else f"why it is {state}"))
        if isinstance(fid, str) and not carried and state in ("resolved", "answered"):
            errors.append(f"{where}: only a finding of the previous review can be {state}")
        for k in ("remedy", "note", "answer"):
            if k in f and not isinstance(f[k], str):
                errors.append(f"{where}: {k} must be text")
        out.append({
            "id": fid, "severity": sev, "suspicion": f.get("suspicion", False), "wording": f.get("wording", False),
            "area": f.get("area"), "file": rel, "line": line, "text": text.strip() if isinstance(text, str) else text,
            "evidence": ev, "remedy": f.get("remedy", ""), "state": state, "note": f.get("note", ""),
            "answer": f.get("answer", ""), "since": prev_since.get(fid, req["kind"]) if carried else req["kind"],
        })
    for pid in prev_ids:
        if pid not in seen:
            errors.append(f"{pid} of the previous review is missing: carry every previous finding with its id and state")
    new = sorted(n for fid, n in seen.items() if fid not in prev_ids)
    first = req.get("next_id", 1)
    if new != list(range(first, first + len(new))):
        errors.append(f"new findings must be numbered P{first}, P{first + 1}, … in order; found "
                      + ", ".join(f"P{n}" for n in new))
    if errors:
        return errors, None
    order = {s: i for i, s in enumerate(SEVERITIES)}
    out.sort(key=lambda f: (f["state"] != "open", order[f["severity"]], seen[f["id"]]))
    open_ = [f for f in out if f["state"] == "open"]
    counts = {"open": {s: sum(f["severity"] == s for f in open_) for s in SEVERITIES},
              **{s: sum(f["state"] == s for f in out) for s in STATES if s != "open"}}
    if any(f["severity"] == "BLOCKING" and not f["suspicion"] for f in open_):
        status = "blocking"
    elif open_:
        status = "findings"
    else:
        status = "clean"
    final = {
        "format": FORMAT, "kind": req["kind"], "change": req["change"], "checkout": req["checkout"],
        "head": req["head"], "ticket": req["ticket"], "previous": req.get("previous"),
        "created": req["created"], "finished": now(), "status": status, "counts": counts,
        "next_id": max([req.get("next_id", 1) - 1, *seen.values()]) + 1,
        "read": read, "requirements": requirements, "coverage": coverage, "findings": out,
    }
    return [], final


def render(final: dict) -> str:
    c = final["counts"]
    t = final["ticket"]
    ticket = t.get("key") or t.get("file") if t else "none given"
    opened = ", ".join(f"{c['open'][s]} {s}" for s in SEVERITIES)
    rest = "; ".join(f"{c[s]} {s}" for s in ("resolved", "answered", "dropped") if c[s])
    lines = [
        f"# Plan review: {Path(final['change']).name}",
        "",
        f"{final['kind'].capitalize()} review of `{final['change']}` against `{final['checkout']}` at "
        f"{final['head'][:10]}; ticket: {ticket}. Finished {final['finished']}.",
        f"Status: **{final['status']}**: {opened} open" + (f"; {rest}" if rest else "") + ".",
        "",
        "## Findings",
        "",
    ]
    open_ = [f for f in final["findings"] if f["state"] == "open"]
    for f in open_:
        tags = " ".join(x for x in ("suspicion" if f["suspicion"] else "", "wording" if f["wording"] else "") if x)
        lines.append(f"### {f['id']} {f['severity']}{' ' + tags if tags else ''} · {f['area']} · {f['file']}:{f['line']}")
        lines.append(f["text"])
        lines += [f"> {e}" for e in f["evidence"][:3]]
        lines.append(f"Remedy: {f['remedy']}")
        if f["answer"]:
            lines.append(f"Answer: {f['answer']}")
        if f["note"]:
            lines.append(f"Review: {f['note']}")
        lines.append("")
    if not open_:
        lines += ["No open finding.", ""]
    settled = [f for f in final["findings"] if f["state"] != "open"]
    if settled:
        lines += ["## Settled", ""]
        lines += [f"- {f['id']} {f['severity']} · {f['state']}: {f['note']}" for f in settled]
        lines.append("")
    if final["requirements"]:
        lines += ["## Ticket", ""]
        lines += [f"- {r['ref']} **{r['status']}**: {r.get('text', '').strip() + ' → ' if r.get('text') else ''}{r['where']}"
                  for r in final["requirements"]]
        lines.append("")
    lines += ["## Coverage", ""]
    lines += [f"- **{x['area']}**: {x['checked']} → {x['outcome']}" for x in final["coverage"]]
    lines += ["", "Read: " + "; ".join(final["read"]), "", "## Evidence", ""]
    for f in final["findings"]:
        lines.append(f"### {f['id']}")
        lines += [f"- {e}" for e in f["evidence"]]
        lines.append("")
    return "\n".join(lines)


def dump(final: dict) -> str:
    return json.dumps(final, indent=2, ensure_ascii=False) + "\n"


def same_bytes(path: Path, text: str) -> bool:
    try:
        return path.read_bytes() == text.encode("utf-8")
    except OSError:
        return False


def composed_before(path: Path, final: dict) -> dict | None:
    """The review already at path when it is byte for byte what final composes, but for its finish time; else None."""
    try:
        finished = json.loads(path.read_bytes().decode("utf-8")).get("finished")
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, AttributeError):
        return None
    if not isinstance(finished, str):
        return None
    kept = {**final, "finished": finished}
    return kept if same_bytes(path, dump(kept)) else None


def check(out: Path) -> int:
    req_path = out / REQUEST
    if not req_path.is_file():
        raise Refused(2, f"{out} is not a plan-review folder (no {REQUEST})")
    req = json.loads(read_text(req_path))
    raw_path = out / RAW
    if not raw_path.is_file():
        print(f"{raw_path} was not written: the run ended without a review")
        print("invalid: no output")
        return 7
    try:
        raw = json.loads(raw_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        print(f"{raw_path} is not JSON: {e}")
        print("invalid: not JSON")
        return 7
    errors, final = compose(raw, req)
    if errors:
        print(f"{raw_path}:")
        print("\n".join(f"  - {e}" for e in errors))
        print(f"invalid: {len(errors)} problem(s)")
        return 7
    kept = composed_before(out / FINAL, final)
    if kept:
        final = kept
    else:
        write_atomic(out / FINAL, dump(final))
    report = render(final)
    if not kept or not same_bytes(out / REPORT, report):
        write_atomic(out / REPORT, report)
    c = final["counts"]
    print(f"report: {out / REPORT}")
    print("open: " + ", ".join(f"{c['open'][s]} {s}" for s in SEVERITIES)
          + "".join(f"; {c[s]} {s}" for s in ("resolved", "answered", "dropped") if c[s]))
    print(f"plan-review: {final['status']} {out / FINAL}")
    return 0


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description="Review an OpenSpec change with one Codex run.")
    p.add_argument("--change")
    p.add_argument("--out", required=True)
    p.add_argument("--checkout")
    p.add_argument("--ticket")
    p.add_argument("--context", action="append")
    p.add_argument("--decided")
    p.add_argument("--previous")
    p.add_argument("--answers")
    p.add_argument("--before")
    p.add_argument("--name", default="plan-review")
    p.add_argument("--effort", choices=("low", "medium", "high", "xhigh"))
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--prepare", action="store_true")
    mode.add_argument("--check", action="store_true")
    a = p.parse_args(argv)
    out = Path(a.out).expanduser().resolve()
    try:
        if a.check:
            return check(out)
        if not a.change:
            raise Refused(2, "--change is required, the OpenSpec change folder")
        if not SUB_CODEX.is_file():
            raise Refused(2, f"{SUB_CODEX} is missing: the sub-codex skill must sit beside review-codex")
        req = prepare(a)
        cmd = command(req, out)
        if a.prepare:
            print(f"prompt: {out / PROMPT}")
            print(f"command: {shlex.join(cmd)}")
            print(f"then: python3 {shlex.quote(str(HERE))} --check --out {shlex.quote(str(out))}")
            return 0
        sys.stdout.flush()
        rc = subprocess.call(cmd)
    except Refused as e:
        print(f"plan-review: {e}", file=sys.stderr)
        return e.code
    if rc == 0:
        return check(out)
    if rc == 5:
        print(f"then, once the agent has ended: python3 {shlex.quote(str(HERE))} --check --out {shlex.quote(str(out))}")
        return 5
    if rc in (3, 4):
        return rc
    print(f"plan-review: the Codex run failed (exit {rc}); its log is named on the first line above", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
