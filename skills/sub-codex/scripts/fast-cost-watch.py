#!/usr/bin/env python3
# Daily watch on what Codex's fast tier costs (started once a day by quota-route.py, in the background). Two signals:
# - the model catalog Codex downloads stops saying that the fast tier of the most used model uses more quota;
# - this week's quota per token is well below the last comparable week's (same main model and tier).
# Each one notifies the user once (ds-notify, or a macOS notification without it), and only outside the periods with
# a known reason (KNOWN). --dry prints the measurements, notifies and saves nothing.
import collections, importlib.util, json, shutil, subprocess, sys, time
from datetime import datetime, timedelta
from pathlib import Path

try:
    from compression import zstd  # Python 3.14+: Codex compresses the sessions older than about 17 days
except ImportError:
    zstd = None

CHEAPER = 0.6     # a week at most at 60% of the reference's quota per token is much cheaper (free fast: ~50%)
MIN_POINTS = 10   # weekly points both weeks need: below that one point more or less moves the ratio too much
MIN_SHARE = 0.5   # share of the week's tokens the main model and tier need for the week to count
LOOKBACK = 70     # days of logs read: the reference can sit before a known period several weeks long
WEEK_MINUTES = 7 * 24 * 60
CODEX = Path.home() / ".codex"
STATE = Path.home() / ".cache" / "codex-fast-watch" / "state.json"

spec = importlib.util.spec_from_file_location("qr", Path(__file__).with_name("quota-route.py"))
qr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qr)
# Periods whose cost has a known reason, left out of the comparison; one older than LOOKBACK days can go.
KNOWN = [(datetime(2026, 11, 25, 11, 52).timestamp(), datetime(2027, 1, 1).timestamp())]  # OpenAI's free fast tier

TEXT = {
    "Italian": {
        "catalog": 'Codex: il fast di {model} ora dice solo "{desc}", senza consumo in più. Nessun motivo noto: '
                   "forse costa meno o è gratis.",
        "week": "Codex: questa settimana il {tier} di {model} costa il {ratio:.0%} della settimana finita il {ref} "
                "({points:g} punti per {mcost:.0f} M token pesati). Nessun motivo noto: forse costa meno o è gratis.",
    },
    "English": {
        "catalog": 'Codex: the fast tier of {model} now reads only "{desc}", without extra usage. No known reason: '
                   "it may cost less or be free.",
        "week": "Codex: this week {model} on {tier} costs {ratio:.0%} of the week ending {ref} "
                "({points:g} points for {mcost:.0f} M weighted tokens). No known reason: it may cost less or be free.",
    },
}


def known(ts, periods=KNOWN):
    return any(a <= ts < b for a, b in periods)


def session_files(first):
    """The session logs from the day before first on, plain or compressed, also the archived ones."""
    since = first - timedelta(days=1)
    for day in sorted((CODEX / "sessions").glob("*/*/*")):
        try:
            if datetime.strptime("/".join(day.parts[-3:]), "%Y/%m/%d") < since:
                continue
        except ValueError:
            continue
        yield from sorted(f for f in day.iterdir() if f.name.endswith((".jsonl", ".jsonl.zst")))
    for f in sorted((CODEX / "archived_sessions").glob("rollout-*")):
        try:
            if f.name.endswith((".jsonl", ".jsonl.zst")) and datetime.strptime(f.name[8:18], "%Y-%m-%d") >= since:
                yield f
        except ValueError:
            continue


def lines(f):
    """The lines of a session log; a file that cannot be read or decompressed gives what it gave until then."""
    try:
        if f.name.endswith(".zst"):
            if zstd is None:
                return
            with zstd.open(f, "rt", errors="ignore") as fh:
                yield from fh
        else:
            with f.open(errors="ignore") as fh:
                yield from fh
    except Exception:  # a truncated or corrupt file (OSError, ZstdError, EOFError): skip the rest of it
        return


def weekly_window(limits):
    """Codex's weekly window among the rate limits (primary or secondary, as read_codex does), or None."""
    if not isinstance(limits, dict) or (limits.get("limit_id") or "codex") != "codex":
        return None
    for w in (limits.get("primary"), limits.get("secondary")):
        if isinstance(w, dict) and w.get("window_minutes") == WEEK_MINUTES:
            return w
    return None


def week_key(resets_at):
    """The week's name, the local day of its reset; resets_at moves by a second between counts, so to the hour."""
    return datetime.fromtimestamp(round(float(resets_at) / 3600) * 3600).strftime("%Y-%m-%d")


def read_events(now):
    """(epoch, used %, reset day, model, tier, weighted tokens) of every token count in the last LOOKBACK days."""
    events, first = [], datetime.fromtimestamp(now) - timedelta(days=LOOKBACK)
    for f in session_files(first):
        model = tier = None
        for line in lines(f):
            if '"thread_settings_applied"' in line or '"turn_context"' in line:
                try:
                    p = json.loads(line)["payload"]
                    s = p.get("thread_settings", p)
                    model, tier = s.get("model") or model, s.get("service_tier") or tier
                except (ValueError, KeyError, TypeError, AttributeError):
                    pass
            elif '"token_count"' in line:
                try:
                    o = json.loads(line)
                    p = o["payload"]
                    w = weekly_window(p["rate_limits"])
                    if not w:
                        continue
                    u = p["info"]["last_token_usage"] or {}
                    ts = datetime.fromisoformat(o["timestamp"].replace("Z", "+00:00")).timestamp()
                    used, reset = float(w["used_percent"]), week_key(w["resets_at"])
                    cached = u.get("cached_input_tokens") or 0
                    # API price ratios: cached input a tenth of input, output eight times input
                    cost = (u.get("input_tokens") or 0) - cached + 0.1 * cached + 8 * (u.get("output_tokens") or 0)
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue
                events.append((ts, used, reset, model, tier or "default", cost))
    return sorted(events, key=lambda e: e[0])  # model can be None: never compare the rest of the tuple


def weeks(events, periods=KNOWN):
    """{reset day: {"points": float, "cost": Counter((model, tier) -> M weighted tokens)}}: the weekly usage points
    each token count added, counting only those outside the known periods."""
    out = collections.defaultdict(lambda: {"points": 0.0, "cost": collections.Counter()})
    top = {}
    for ts, used, reset, model, tier, cost in events:
        added = used - top[reset] if reset in top and used > top[reset] else 0
        top[reset] = max(top.get(reset, used), used)
        week = out[reset]  # every week is listed, also one spent inside a known period, so the latest is the current one
        if not known(ts, periods):
            week["points"] += added
            week["cost"][(model, tier)] += cost / 1e6
    return dict(out)


def main_pair(week):
    """The (model, tier) with most of the week's tokens, or None when no pair has MIN_SHARE of them."""
    total = sum(week["cost"].values())
    if not total:
        return None
    pair, cost = week["cost"].most_common(1)[0]
    return pair if cost / total >= MIN_SHARE else None


def top_model(week):
    """The model with most of the week's tokens, whatever its share and tier, or None."""
    by_model = collections.Counter()
    for (model, _), cost in week["cost"].items():
        if model:
            by_model[model] += cost
    return by_model.most_common(1)[0][0] if by_model else None


def verdict(ws):
    """(current week, reference week, ratio) when the latest week costs at most CHEAPER of the last earlier week with
    the same main model and tier, both with MIN_POINTS; otherwise None."""
    if not ws:
        return None
    current = max(ws)
    cur, pair = ws[current], main_pair(ws[current])
    if not pair or cur["points"] < MIN_POINTS:
        return None
    for ref in sorted((k for k in ws if k < current), reverse=True):
        w = ws[ref]
        if main_pair(w) == pair and w["points"] >= MIN_POINTS:
            ratio = (cur["points"] / sum(cur["cost"].values())) / (w["points"] / sum(w["cost"].values()))
            return (current, ref, ratio) if ratio <= CHEAPER else None
    return None


def fast_text(model):
    """The catalog's description of the fast tier of the model, or None."""
    try:
        models = json.loads((CODEX / "models_cache.json").read_text())["models"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    for m in models:
        if isinstance(m, dict) and m.get("slug") == model:
            for t in m.get("service_tiers") or []:
                if isinstance(t, dict) and (t.get("name") == "Fast" or t.get("id") == "priority"):
                    return t.get("description")
    return None


def catalog_change(before, now):
    """True when the fast tier's description used to mention extra usage and no longer does. Models whose fast tier
    never mentioned it (some read just "1.5x speed") are not a change."""
    return bool(before and now and "usage" in before.lower() and "usage" not in now.lower())


def notify(text, dry):
    """True when the user was notified: ds-notify if installed, otherwise a macOS notification."""
    print("NOTIFY", text)
    if dry:
        return False
    if shutil.which("ds-notify"):
        cmd = ["ds-notify", text]
    else:
        cmd = ["osascript", "-e", "on run argv", "-e", 'display notification (item 1 of argv) with title "Codex"',
               "-e", "end run", text]
    try:
        return subprocess.run(cmd, check=False, timeout=60, stdin=subprocess.DEVNULL).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def main():
    dry, now = "--dry" in sys.argv, time.time()
    try:
        state = json.loads(STATE.read_text())
        if not isinstance(state, dict):
            raise ValueError
    except (OSError, ValueError):
        state = {}
    notified = state.setdefault("notified", [])
    texts = state.setdefault("fast_text", {})  # model -> the fast tier's description seen last, outside known periods
    text = TEXT.get(qr.settings()["language"], TEXT["English"])
    events = read_events(now)
    ws = weeks(events)
    current = max(ws) if ws else None
    # the catalog is read for the model the week runs on, also when its tokens fall inside a known period
    every = weeks(events, periods=[])
    model = top_model(every[current]) if current else None
    desc = fast_text(model) if model else None
    found = verdict(ws)
    cur = ws.get(current) or {"points": 0, "cost": {}}
    print(f"{datetime.now():%Y-%m-%d %H:%M} week to {current}: {cur['points']:g} points,"
          f" {sum(cur['cost'].values()):.1f} M weighted tokens, main {main_pair(cur) if current else None},"
          f" model {model}, fast text {desc!r} (before {texts.get(model)!r}),"
          f" known reason {'on' if known(now) else 'off'}, verdict {found}")
    if not known(now):
        key = f"catalog:{model}:{desc}"
        if catalog_change(texts.get(model), desc) and key not in notified and \
                notify(text["catalog"].format(model=model, desc=desc), dry):
            notified.append(key)
        if found and f"week:{found[0]}" not in notified:
            mcost = sum(ws[found[0]]["cost"].values())
            pmodel, tier = main_pair(ws[found[0]])
            if notify(text["week"].format(model=pmodel, tier="fast" if tier == "priority" else tier, ratio=found[2],
                                          ref=datetime.strptime(found[1], "%Y-%m-%d").strftime("%d/%m"),
                                          points=ws[found[0]]["points"], mcost=mcost), dry):
                notified.append(f"week:{found[0]}")
    # A description seen inside a known period is not kept (unless it is the first one): a change made for that
    # reason is reported after the period if it is still there.
    if model and desc and (not known(now) or model not in texts):
        texts[model] = desc
    if not dry:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps(state))


if __name__ == "__main__":
    main()
