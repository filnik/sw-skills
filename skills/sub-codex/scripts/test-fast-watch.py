#!/usr/bin/env python3
# Checks fast-cost-watch.py's verdict: a week at half the quota per token of the last week with the same main model
# and tier is flagged; a different model, too few points, a small drop or a known period are not.
import importlib.util, os

spec = importlib.util.spec_from_file_location("w", os.path.join(os.path.dirname(__file__), "fast-cost-watch.py"))
w = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w)

SOL, LUNA = ("sol", "priority"), ("luna", "priority")


def week(reset, start, points, mcost, pair=SOL):
    """Ten token counts adding points and mcost evenly, from start (epoch, one hour apart)."""
    return [(start + i * 3600, points * (i + 1) / 10, reset, *pair, mcost * 1e6 / 10) for i in range(10)]


def events(*weeks):
    # each week opens with a count at 0% so that its points are all counted
    return sorted(e for wk in weeks for e in [(wk[0][0] - 1, 0, wk[0][2], *wk[0][3:5], 0)] + wk)


fail = 0
for name, evs, periods, expected in [
    ("half the cost on the same model: flagged",
     events(week("a", 0, 40, 100), week("b", 1e6, 20, 100)), [], ("b", "a")),
    ("half the cost but another model: not flagged",
     events(week("a", 0, 40, 100), week("b", 1e6, 20, 100, LUNA)), [], None),
    ("half the cost with 8 points: not flagged",
     events(week("a", 0, 40, 100), week("b", 1e6, 8, 40)), [], None),
    ("80% of the cost: not flagged",
     events(week("a", 0, 40, 100), week("b", 1e6, 32, 100)), [], None),
    ("cheap weeks inside a known period are skipped, the reference is the week before",
     events(week("a", 0, 40, 100), week("b", 1e6, 20, 100), week("c", 2e6, 20, 100)), [(1e6 - 10, 2e6 - 10)],
     ("c", "a")),
    ("current week all inside a known period: not flagged",
     events(week("a", 0, 40, 100), week("b", 1e6, 20, 100)), [(1e6 - 10, 2e6)], None),
]:
    v = w.verdict(w.weeks(evs, periods))
    got = v[:2] if v else None
    print(f"{'ok  ' if got == expected else 'FAIL'} {name}" + ("" if got == expected else f": {v}"))
    fail |= got != expected


def check(name, got, expected):
    global fail
    print(f"{'ok  ' if got == expected else 'FAIL'} {name}" + ("" if got == expected else f": {got!r}"))
    fail |= got != expected


# The logs as Codex writes them: plain and zstd-compressed sessions, archived ones, the weekly window in primary or
# secondary, broken counts, and two counts in the same millisecond, one before any turn_context (model None).
import json, tempfile
from datetime import datetime
from pathlib import Path

NOW = datetime(2026, 12, 2, 12).timestamp()
RESET = datetime(2026, 12, 9, 9, 9).timestamp()


def count(ts, used, window="primary", usage=None, limit="codex"):
    weekly = {"used_percent": used, "window_minutes": 10080, "resets_at": RESET + (ts % 2)}  # resets_at wobbles by 1 s
    five = {"used_percent": 3, "window_minutes": 300, "resets_at": ts + 3600}
    limits = {"limit_id": limit, "primary": weekly if window == "primary" else five,
              "secondary": five if window == "primary" else weekly}
    usage = {"input_tokens": 1000, "cached_input_tokens": 0, "output_tokens": 100} if usage is None else usage
    return json.dumps({"timestamp": datetime.fromtimestamp(ts).astimezone().isoformat(),
                       "payload": {"type": "token_count", "info": {"last_token_usage": usage}, "rate_limits": limits}})


context = json.dumps({"payload": {"type": "turn_context", "model": "gpt-6.2-sol", "service_tier": "priority"}})
t = NOW - 3 * 86400
with tempfile.TemporaryDirectory() as tmp:
    w.CODEX = Path(tmp)
    day = w.CODEX / "sessions" / "2026" / "11" / "29"
    day.mkdir(parents=True)
    (day / "rollout-a.jsonl").write_text("\n".join([
        context, count(t, 10), count(t + 60, 11, window="secondary"),
        count(t + 120, 12, usage=None) .replace('"last_token_usage": {"input_tokens": 1000, "cached_input_tokens": 0, '
                                                '"output_tokens": 100}', '"last_token_usage": null'),
        count(t + 180, 12, usage={"input_tokens": 500}),  # no cached or output field
        count(t + 240, 50, limit="other"),                 # another limit: ignored
        '{"payload": {"type": "token_count"', "not json"]) + "\n")
    (day / "rollout-b.jsonl").write_text(count(t + 60, 11) + "\n")  # same time as a count in rollout-a, model None
    if w.zstd:
        old = w.CODEX / "sessions" / "2026" / "11" / "10"
        old.mkdir(parents=True)
        with w.zstd.open(old / "rollout-c.jsonl.zst", "wt") as f:
            f.write(context + "\n" + count(NOW - 22 * 86400, 5) + "\n")
        (w.CODEX / "archived_sessions").mkdir()
        with w.zstd.open(w.CODEX / "archived_sessions" / "rollout-2026-11-12T10-00-00-x.jsonl.zst", "wt") as f:
            f.write(context + "\n" + count(NOW - 20 * 86400, 6) + "\n")
        (old / "rollout-d.jsonl.zst").write_bytes(b"\x28\xb5\x2f\xfd broken")  # corrupt: skipped
    evs = w.read_events(NOW)
    check("every readable count, compressed and archived ones included",
          len(evs), 7 if w.zstd else 5)
    check("one week key whatever the second of the reset", {e[2] for e in evs}, {"2026-12-09"})
    check("a count before any turn_context has no model, and sorting survives it",
          sorted((e[3] for e in evs if e[0] == t + 60), key=str), [None, "gpt-6.2-sol"])
    check("missing token fields count as zero", [e[5] for e in evs if e[0] == t + 180], [500])
    check("the weekly window read from secondary too", [e[1] for e in evs if e[0] == t + 60 and e[3]], [11.0])

check("week key rounds the reset to the hour", w.week_key(datetime(2026, 12, 8, 23, 59, 59).timestamp()),
      w.week_key(datetime(2026, 12, 9, 0, 0, 1).timestamp()))
check("catalog: 'increased usage' dropped is a change",
      w.catalog_change("2x speed, increased usage", "2x speed"), True)
check("catalog: a fast tier that never mentioned usage is not", w.catalog_change("1.5x speed", "1.5x speed"), False)
check("catalog: nothing seen before is not", w.catalog_change(None, "2x speed"), False)
check("top model whatever its share",
      w.top_model({"cost": {("sol", "priority"): 4, ("sol", "default"): 3, ("astra", "priority"): 5}}), "sol")

# The once-a-day start: only the first call of a day starts the watcher, also from two hooks at once.
import os
started = []
w.qr.subprocess.Popen = lambda *a, **k: started.append(a)
with tempfile.TemporaryDirectory() as home:
    os.environ["HOME"] = home
    w.qr.watch_fast_cost()
    w.qr.watch_fast_cost()
    check("the watcher starts once a day", len(started), 1)
exit(fail)
