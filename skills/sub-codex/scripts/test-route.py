#!/usr/bin/env python3
# Checks quota-route.py's hour weights per account and its route: Codex up to 70%, then fast or slow; from 95% and over budget to Claude only if
# Claude has margin (week at most 60%, 5 hours under 50%); Codex used up always to Claude. Then the ladder, the
# parallel runs and the route line's wording from the sub_codex config, and the fast tier free until the promo ends.
import importlib.util, json, os, subprocess, sys, tempfile, time
from datetime import datetime

spec = importlib.util.spec_from_file_location("qr", os.path.join(os.path.dirname(__file__), "quota-route.py"))
qr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qr)

now, fail = 1_800_000_000, 0
for name, codex_used, codex_spare, claude, expected in [
    ("Codex 50%: Codex", 50, -20, {"used": 20.0, "five": 10}, "codex"),
    ("Codex 85% within budget: Codex", 85, 5, {"used": 20.0, "five": 10}, "codex"),
    ("Codex 75% over budget: slow Codex", 75, -10, {"used": 20.0, "five": 10}, "codex"),
    ("Codex 96% over budget and Claude 20%: Claude", 96, -10, {"used": 20.0, "five": 10}, "claude"),
    ("Codex 96% over budget and Claude 5 hours at 55%: slow Codex", 96, -10, {"used": 20.0, "five": 55}, "codex"),
    ("Codex 96% over budget and Claude week at 65%: slow Codex", 96, -10, {"used": 65.0, "five": 10}, "codex"),
    ("Codex 96% over budget and Claude limits unreadable: slow Codex", 96, -10, None, "codex"),
    ("Codex 100%: Claude", 100, -30, {"used": 90.0, "five": 90}, "claude"),
]:
    qr.spare = lambda w, now, s=codex_spare: s
    got, _ = qr.route({"used": float(codex_used), "reset": now + 86400}, claude, now)
    print(f"{'ok  ' if got == expected else 'FAIL'} {name}")
    fail |= got != expected

# OpenAI's promo: through 31/12/2026 the fast tier also over budget, but only below 95%; then the budget decides again.
qr.spare = lambda w, now: -20
for name, used, when, expected in [
    ("Codex 75% over budget on 31/12/2026: fast", 75.0, datetime(2026, 12, 31, 18).timestamp(), "fast"),
    ("Codex 96% over budget on 31/12/2026: default", 96.0, datetime(2026, 12, 31, 18).timestamp(), "default"),
    ("Codex 75% over budget on 1/1/2027: default", 75.0, datetime(2027, 1, 1, 9).timestamp(), "default"),
]:
    got = qr.tier({"used": used, "reset": when + 86400}, when)
    print(f"{'ok  ' if got == expected else 'FAIL'} {name}")
    fail |= got != expected

# The route line agrees with the tier: over budget during the promo it says fast, not the slower tier.
when = datetime(2026, 12, 20, 12).timestamp()
for name, used, expected in [("promo, 75% over budget: fast tier", 75.0, "fast tier over budget"),
                             ("promo, 96% over budget: slower tier", 96.0, "slower tier")]:
    got = qr.route({"used": used, "reset": when + 86400}, None, when)[1]
    print(f"{'ok  ' if got.startswith(expected) else 'FAIL'} route {name}" + ("" if got.startswith(expected) else f": {got}"))
    fail |= not got.startswith(expected)

# Hour weights per account: the personal one is the work one turned round, with the weekend at 2. The week of 6/12
# (51% used, mostly on the weekend) is tight with the work weights and not with the personal ones.
fresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fresh)
for name, kind, when, expected in [
    ("work weights: Tuesday 11:00 counts 1", "work", datetime(2026, 12, 8, 11), 1.0),
    ("personal weights: Tuesday 11:00 counts 0.25", "personal", datetime(2026, 12, 8, 11), 0.25),
    ("personal weights: Tuesday 21:00 counts 1", "personal", datetime(2026, 12, 8, 21), 1.0),
    ("personal weights: Saturday 15:00 counts 2", "personal", datetime(2026, 12, 5, 15), 2.0),
    ("personal weights: Saturday 5:00 counts 0", "personal", datetime(2026, 12, 5, 5), 0.0),
]:
    got = fresh.weight(when.timestamp(), kind)
    print(f"{'ok  ' if got == expected else 'FAIL'} {name}")
    fail |= got != expected
week_end, sunday = datetime(2026, 12, 9, 22).timestamp(), datetime(2026, 12, 6, 17).timestamp()
for name, kind, expected in [("heavy weekend, work weights: tight", "work", "tight"),
                             ("heavy weekend, personal weights: normal", "personal", "normal")]:
    got = fresh.claude_band({"used": 51.0, "five": 28, "reset": week_end, "weights": kind}, sunday)
    print(f"{'ok  ' if got == expected else 'FAIL'} {name}" + ("" if got == expected else f": {got}"))
    fail |= got != expected

# Claude agents' ladder: never Sonnet or Opus below high, never Fable below medium.
floors = {"sonnet": "high", "opus": "high", "fable": "medium"}
order = ["low", "medium", "high", "xhigh", "max"]
for kind, bands in qr.LADDER.items():
    for band, (m, e) in bands.items():
        ok = order.index(e) >= order.index(floors[m])
        print(f"{'ok  ' if ok else 'FAIL'} floor kept: {kind} {band} {m} {e}")
        fail |= not ok
ok = qr.FABLE == ("fable", "high")
print(f"{'ok  ' if ok else 'FAIL'} Fable runs at high")
fail |= not ok
# The hard class: always Opus xhigh first; it may move to Fable while Claude's week is under 70% and the 5 hours
# under 60%, or the limits are unreadable.
for name, claude, expected in [
    ("hard at Claude 47%: Opus first and Fable on", {"used": 47.0, "five": 14}, ("opus", "xhigh", True)),
    ("hard at Claude 69%: Opus first and Fable on", {"used": 69.0, "five": 10}, ("opus", "xhigh", True)),
    ("hard at Claude 70%: Opus and Fable off", {"used": 70.0, "five": 10}, ("opus", "xhigh", False)),
    ("hard with 5 hours at 60%: Opus and Fable off", {"used": 30.0, "five": 60}, ("opus", "xhigh", False)),
    ("hard with Claude limits unreadable: Opus first and Fable on", None, ("opus", "xhigh", True)),
]:
    claude = claude and {**claude, "reset": now + 86400}
    got = (*qr.pick("hard", claude, now), qr.fable_on(claude))
    print(f"{'ok  ' if got == expected else 'FAIL'} {name}")
    fail |= got != expected
for name, claude_spare, claude, expected in [
    ("Claude 11% and 5 hours 16% and spare 40: ample", 40, {"used": 11.0, "five": 16}, "ample"),
    ("Claude 30% and 5 hours 35%: normal", 40, {"used": 30.0, "five": 35}, "normal"),
    ("Claude 60% and spare 15: normal", 15, {"used": 60.0, "five": 10}, "normal"),
    ("Claude 40% and negative spare: tight", -5, {"used": 40.0, "five": 10}, "tight"),
    ("Claude 80%: tight", 15, {"used": 80.0, "five": 10}, "tight"),
    ("Claude 5 hours at 65%: tight", 40, {"used": 20.0, "five": 65}, "tight"),
    ("Claude limits unreadable: normal", 40, None, "normal"),
]:
    qr.spare = lambda w, now, s=claude_spare: s
    got = qr.claude_band(claude and {**claude, "reset": now + 86400}, now)
    print(f"{'ok  ' if got == expected else 'FAIL'} {name}")
    fail |= got != expected
# How many agents in parallel: Claude 3/2/1 per band; Codex 10 under 70%, 2 above it within budget, 1 over budget.
for name, got, expected in [
    ("Claude ample: 10 in parallel", qr.CLAUDE_PARALLEL["ample"], 10),
    ("Claude normal: 2 in parallel", qr.CLAUDE_PARALLEL["normal"], 2),
    ("Claude tight: 1 at a time", qr.CLAUDE_PARALLEL["tight"], 1),
]:
    print(f"{'ok  ' if got == expected else 'FAIL'} {name}")
    fail |= got != expected
for name, codex_used, codex_spare, expected in [
    ("Codex 40%: 10 runs in parallel", 40, -30, 10),
    ("Codex 75% within budget: 2 runs", 75, 5, 2),
    ("Codex 75% over budget: 1 run", 75, -20, 1),
]:
    qr.spare = lambda w, now, s=codex_spare: s
    got = qr.codex_parallel({"used": float(codex_used), "reset": now + 86400}, now)
    print(f"{'ok  ' if got == expected else 'FAIL'} {name}")
    fail |= got != expected
print(f"{'ok  ' if qr.codex_parallel(None, now) == 2 else 'FAIL'} Codex usage unreadable: 2 runs")
fail |= qr.codex_parallel(None, now) != 2

# The route line names what only Codex has from the config, and says it generically without one.
named = {**qr.DEFAULTS, "codex_only": ["Tracker", "Logs", "Traces"]}
outside = {**qr.DEFAULTS, "folders": ["/no-such-codex-root"], "label": "Work", "skills": "the *-x skills"}
claude = {"used": 20.0, "five": 10, "reset": now + 86400}
qr.spare = lambda w, now: -10
for name, codex_used, cfg, cwd, expected in [
    ("reserve and connectors named", 96, named, "/", " Only Tracker, Logs and Traces runs (--needs-codex) still go to Codex."),
    ("reserve and no connectors named", 96, qr.DEFAULTS, "/", " Only runs that need Codex (--needs-codex) still go to Codex."),
    ("used up and connectors named", 100, named, "/", " Tracker, Logs and Traces cannot run until Codex resets: say so."),
    ("used up and no connectors named", 100, qr.DEFAULTS, "/",
     " Runs that need Codex (--needs-codex) cannot run until Codex resets: say so."),
    ("outside the folders", 20, outside, "/",
     "quota route: claude (not a Work folder: sub-codex and the *-x skills run only there). Do every task with Claude"),
]:
    line = qr.route_line(cwd, {"used": float(codex_used), "reset": now + 86400}, claude, now, cfg)
    print(f"{'ok  ' if expected in line else 'FAIL'} route line: {name}")
    fail |= expected not in line

# With Astra on, the hard work goes to Codex too only when Fable is off (Claude at 70% or more).
qr.spare = lambda w, now: 20
hard_to_codex = "Complex implementations, subtle diagnoses and critical fixes go to Codex too"
for name, claude_used, expected in [("Astra on and Fable on: hard work stays on Fable", 47.0, False),
                                    ("Astra on and Fable off: hard work to Codex", 72.0, True)]:
    line = qr.route_line("/", {"used": 30.0, "reset": now + 86400}, {"used": claude_used, "five": 10, "reset": now + 86400},
                         now, qr.DEFAULTS)
    ok = "Astra is on" in line and (hard_to_codex in line) == expected
    print(f"{'ok  ' if ok else 'FAIL'} route line: {name}")
    fail |= not ok

# The statusline example writes the limits file read_claude reads.
with tempfile.TemporaryDirectory() as home:
    env = {**os.environ, "HOME": home}
    reset = int(time.time()) + 86400
    status = {"model": {"display_name": "Opus"}, "rate_limits": {"five_hour": {"used_percentage": 12.4, "resets_at": reset},
                                                                "seven_day": {"used_percentage": 40, "resets_at": reset}}}
    example = os.path.join(os.path.dirname(__file__), "..", "examples", "statusline-limits.py")
    shown = subprocess.run([sys.executable, example], input=json.dumps(status), env=env, capture_output=True,
                           text=True).stdout.strip()
    saved_home, os.environ["HOME"] = os.environ.get("HOME"), home
    try:
        got = qr.read_claude(time.time())
    finally:
        os.environ["HOME"] = saved_home
    ok = got is not None and got["used"] == 40 and got["five"] == 12.4 and shown == "Opus · 5h 12% · 7d 40%"
    print(f"{'ok  ' if ok else 'FAIL'} statusline example: read_claude reads its file ({got}, {shown!r})")
    fail |= not ok
sys.exit(fail)
