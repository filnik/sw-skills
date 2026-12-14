#!/usr/bin/env python3
# Where the medium tasks Claude would delegate on its own go: to Codex, except outside the folders Codex may work in
# or with Codex used up; over budget on the slower tier; from 95% and over budget, while Claude has margin, to Claude
# agents (sub-claude), with Codex kept in reserve for what only it has.
# Prints one line for the context (UserPromptSubmit hook). --codex-tier prints Codex's weekly usage, the sub-codex
# tier (fast or default) and the model of --important runs (astra or sol); --sub-route the way for sub-codex.sh
# (codex, claude reserve or claude usedup); --claude-pick hard|judgement|gathering the Claude agent's model and
# effort, which the line also gives for all three classes, and "fable" after them when a hard task may move to Fable; --folder DIR exits 4 when Codex may not work in DIR;
# --language the language of the final message of Codex runs and of sub-claude.
#
# spare = 100 - used - pace x weighted hours until the reset: the quota that, at this pace, expires unused.
# pace = the larger of the one measured in this window and 100 / the weighted hours of a week.
# In the first quarter of the window the projection grows with the hours elapsed: the early pace is unreliable.
# Hours are weighted per account (WEIGHTS), 3:00-9:00 always zero.
import glob, json, os, subprocess, sys, time
from datetime import datetime
from pathlib import Path

WEEK = 7 * 86400
CODEX_MAX = 100       # Codex weekly usage from which it counts as used up
FAST_ALWAYS = 70      # Codex weekly usage up to which sub-codex always runs on the fast tier
FAST_SLACK = 1.5      # points the fast tier may overshoot at the reset (~one hour of work): Claude covers the rest
# OpenAI's promo: the fast tier at no extra cost through 31/12/2026. Over budget it keeps the fast tier only below
# CODEX_RESERVE: on this account the logs do not show it cheaper (the week to 2/12, ~70% fast, cost 96% of the week
# before per weighted token) and the catalog still says "increased usage". fast-cost-watch.py stays silent in this
# period: its reason is known.
FAST_FREE_FROM = datetime(2026, 11, 25, 11, 52).timestamp()
FAST_FREE_UNTIL = datetime(2027, 1, 1).timestamp()
ASTRA_MIN_SPARE = 5   # sub-codex's --important runs go to Astra, any day, while the spare stays at least this
CODEX_RESERVE = 95    # Codex weekly usage from which, over budget, the work goes to Claude if Claude has margin
                      # (the user, 8/12: use Codex up, keep it for the connectors only from 95%)
CLAUDE_WEEK_MAX = 60  # Claude's margin: week at most 60% used (the usage, not the spare: early in the week the
CLAUDE_FIVE_MAX = 50  # projection is wrong) and the 5-hour window under half, which also stops the chat
FABLE_UNTIL = 70      # Claude weekly usage below which a hard task may move to Fable (the user, 5/12)
FABLE_FIVE_MAX = 60   # and the 5-hour window below this, so Fable does not stop the chat
FABLE = ("fable", "high")  # only when the Opus agent of a hard task answers FABLE (the user, 8/12)

# Weight of an hour by account: "work" from the author's work transcripts (70% Mon-Fri 9-18:30, 19% evening, 11%
# weekend); "personal" the other way round (the user, 6/12; ~/.claude 5/11-6/12: 53% weekend, 29% weekday 9-18:30,
# 14% weekday evenings). Codex runs only in the work folders, so it keeps "work".
WEIGHTS = {"work": {"office": 1.0, "evening": 0.25, "weekend": 0.25},
           "personal": {"office": 0.25, "evening": 1.0, "weekend": 2.0}}
PERSONAL_CLAUDE = {".claude"}   # Claude config folders of the personal account; the others (.claude-docu) are work

# Model and effort of the Claude agents (sub-claude) by task class and Claude quota. The user's floors (25/11):
# Sonnet and Opus never below high, Fable never below medium. Price per token: Sonnet 1, Opus 2, Fable 4.
# The hard class is not here: it follows FABLE_UNTIL (pick()).
LADDER = {
    "judgement": {"ample": ("opus", "xhigh"),  "normal": ("opus", "high"),    "tight": ("sonnet", "high")},
    "gathering": {"ample": ("sonnet", "high"), "normal": ("sonnet", "high"),  "tight": ("sonnet", "high")},
}
# The user (6/12): Fable only where the thinking is still to be done; a fix a verified review already settled, or an
# implementation with a settled design, is judgement work.
CLASSES = {"hard": "plans, security, design of root or safety-critical code, diagnoses with the cause still open",
           "judgement": "reviews, implementations with a settled design, verified fixes",
           "gathering": "reading, data, mechanical edits"}


# Claude agents in parallel at most, per quota band (the user, 25/11: "balanced on how many tokens you have"; 5/12:
# up to 10 when the quota is ample).
CLAUDE_PARALLEL = {"ample": 10, "normal": 2, "tight": 1}

# The sub_codex block of the user-global config: where Codex may work (every folder when empty), how the route line
# names those folders, what only Codex has, the skills built on sub-codex, and the language of the final messages.
DEFAULTS = {"folders": [], "label": "Codex", "codex_only": [], "skills": "the skills built on it",
            "language": "English"}


def settings(strict=False):
    """The sub_codex block of ~/.claude/config/project.json over DEFAULTS. Only that file: where Codex may work and
    what only it has belong to the user's Codex account, not to a project. Unreadable: DEFAULTS, or raise if strict."""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "shared"))
        from project_config import project_config
        block = project_config(Path.home()).get("sub_codex")
    except (Exception, SystemExit):
        if strict:
            raise
        block = None
    cfg = {**DEFAULTS, **(block if isinstance(block, dict) else {})}
    if isinstance(cfg["folders"], str):
        cfg["folders"] = [cfg["folders"]]
    return cfg


def codex_allowed(path, cfg):
    """True when Codex may work in path: anywhere without folders, otherwise inside one of them."""
    roots = [os.path.realpath(os.path.expanduser(f)) for f in cfg["folders"]]
    p = os.path.realpath(os.path.expanduser(path))
    return not roots or any(p == r or p.startswith(r.rstrip(os.sep) + os.sep) for r in roots)


def check_folder(path):
    """0 when Codex may work in path, otherwise 4 with the reason on stderr (sub-codex.sh exits with it)."""
    cfg = settings(strict=True)
    if not os.path.isdir(os.path.expanduser(path)):
        print(f"sub-codex: {path} is not a folder.", file=sys.stderr)
        return 4
    if codex_allowed(path, cfg):
        return 0
    print(f"sub-codex: Codex works only in the {cfg['label']} folders ({', '.join(cfg['folders'])});"
          f" {os.path.realpath(path)} is not one. Do the task with Claude, unless the user explicitly asks to force"
          " Codex here: then run again with --force-folder.", file=sys.stderr)
    return 4


def and_list(items):
    items = [str(i) for i in items]
    return ", ".join(items[:-1]) + " and " + items[-1] if len(items) > 1 else "".join(items)


def weight(ts, kind="work"):
    t = datetime.fromtimestamp(ts)
    h = t.hour + t.minute / 60
    if 3 <= h < 9:
        return 0.0
    w = WEIGHTS[kind]
    if t.weekday() >= 5:
        return w["weekend"]
    return w["office"] if 9 <= h < 18.5 else w["evening"]


def hours(a, b, kind="work"):
    """Weighted hours between two epochs, in quarter-hour steps."""
    total, t = 0.0, a
    while t < b:
        total += weight(t, kind) * min(900, b - t) / 3600
        t += 900
    return total


def window(used, reset, now):
    """Usage and reset of the weekly window; past the reset the window starts again from zero."""
    if used is None or not reset:
        return None
    if reset <= now:
        used = 0
        while reset <= now:
            reset += WEEK
    return {"used": float(used), "reset": float(reset)}


def read_claude(now):
    # written by the statusline at every refresh: rate_limits reach only the statusline
    name = os.path.basename((os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")).rstrip("/"))
    try:
        with open(os.path.expanduser(f"~/.cache/claude-statusline/limits-{name}.json")) as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    w = window(d.get("week_pct"), d.get("week_at"), now)
    if w:
        w["five"] = (d.get("five_pct") or 0) if (d.get("five_at") or 0) > now else 0
        w["weights"] = "personal" if name in PERSONAL_CLAUDE else "work"
    return w


def read_codex(now):
    """Codex's latest weekly limit in its sessions (tail of the latest files)."""
    files = sorted(glob.glob(os.path.expanduser("~/.codex/sessions/*/*/*/rollout-*.jsonl")), key=os.path.getmtime)
    for path in reversed(files[-5:]):
        with open(path, "rb") as f:
            f.seek(max(0, os.path.getsize(path) - 512 * 1024))
            lines = f.read().decode(errors="replace").splitlines()
        for line in reversed(lines):
            if '"rate_limits"' not in line:
                continue
            try:
                limits = json.loads(line)["payload"]["rate_limits"] or {}
            except (ValueError, KeyError, TypeError):
                continue
            if (limits.get("limit_id") or "codex") != "codex":
                continue
            for w in (limits.get("primary"), limits.get("secondary")):
                if w and w.get("window_minutes") == 10080:
                    return window(w.get("used_percent"), w.get("resets_at"), now)
    return None


def spare(w, now):
    kind = w.get("weights", "work")
    nominal = 100 / hours(now, now + WEEK, kind)
    elapsed = hours(w["reset"] - WEEK, now, kind)
    rate = max(nominal, w["used"] / elapsed) if elapsed >= 1 else nominal
    remaining = hours(now, w["reset"], kind)
    rate *= min(1, 4 * elapsed / (elapsed + remaining))
    return 100 - w["used"] - rate * remaining


def fast_tier(w, now):
    # decided at every run: if the fast tier spends too much the spare drops and runs go back to the default tier
    return w["used"] <= FAST_ALWAYS or spare(w, now) >= -FAST_SLACK


def tier(w, now):
    # fast within budget; during the promo also over budget, but only below CODEX_RESERVE, in case it is not free
    promo = now < FAST_FREE_UNTIL and w["used"] < CODEX_RESERVE
    return "fast" if promo or fast_tier(w, now) else "default"


def astra(w, now):
    # decided at every run: every Astra run lowers the spare, and below the threshold runs go back to Sol. Any day of
    # the week (the user, 5/12: more aggressive than the last 3 days), never from CODEX_RESERVE, kept for connectors.
    return w["used"] < CODEX_RESERVE and spare(w, now) >= ASTRA_MIN_SPARE


def claude_margin(claude):
    return bool(claude) and claude["used"] <= CLAUDE_WEEK_MAX and claude.get("five", 0) < CLAUDE_FIVE_MAX


def claude_band(claude, now):
    """ample, normal or tight: how much the Claude agents may spend. Early in the week the spare is optimistic and
    the usage decides; late in the week the usage is high even with free quota and the spare decides."""
    if not claude:
        return "normal"
    used, five, left = claude["used"], claude.get("five", 0), spare(claude, now)
    if used > 75 or five >= 60 or left < 0:
        return "tight"
    if used <= 50 and five < 30 and left >= 10:
        return "ample"
    return "normal"


def fable_on(claude):
    """True while a hard task may move to Fable: Claude's week under FABLE_UNTIL and the 5-hour window under
    FABLE_FIVE_MAX, or the limits unreadable."""
    return not claude or claude["used"] < FABLE_UNTIL and claude.get("five", 0) < FABLE_FIVE_MAX


def pick(kind, claude, now):
    """(model, effort) of a Claude agent for a task class. A hard task starts on Opus, and moves to FABLE only when
    that agent answers FABLE while fable_on() holds."""
    if kind == "hard":
        return ("opus", "xhigh")
    return LADDER[kind][claude_band(claude, now)]


def codex_parallel(w, now):
    """Codex runs in parallel: 10 under 70%, 2 above it but within budget (or usage unreadable), 1 over budget."""
    if not w:
        return 2
    if w["used"] < FAST_ALWAYS:
        return 10
    return 2 if fast_tier(w, now) else 1


def ladder_line(claude, now):
    band = claude_band(claude, now)
    picks = " · ".join(f"{c} ({what}) {' '.join(pick(c, claude, now))}" for c, what in CLASSES.items())
    hard = (f"Fable on: a hard task's prompt says 'Fable available.' and moves to {' '.join(FABLE)} only if that agent"
            " answers FABLE" if fable_on(claude) else "Fable off: hard tasks stay on Opus")
    return (f"Claude agents' model and effort (Claude quota {band}, at most {CLAUDE_PARALLEL[band]} in parallel, each"
            f" only for an independent part worth its own agent): {picks}. Hard tasks always in a sub-claude agent,"
            f" never in this chat; {hard} (sub-codex §Fable).")


def route(codex, claude, now):
    """('claude' | 'codex', reason) for the medium tasks Claude would delegate on its own."""
    if codex and codex["used"] >= CODEX_MAX:
        return "claude", "Codex is used up"
    if not codex:
        return "codex", "Codex usage unknown, default tier"
    if codex["used"] < FAST_ALWAYS:
        return "codex", "Codex under 70% of its week, fast tier"
    if fast_tier(codex, now):
        return "codex", "fast tier, within budget"
    if tier(codex, now) == "fast":
        return "codex", "fast tier over budget, OpenAI's promo until 31/12"
    if codex["used"] >= CODEX_RESERVE and claude_margin(claude):
        return "claude", "Codex kept for its connectors, Claude has margin"
    return "codex", "slower tier, over budget"


def describe(name, w, now):
    if not w:
        return f"{name} unknown"
    s = f"{name} {w['used']:.0f}% weekly, spare {spare(w, now):.0f} pts until {datetime.fromtimestamp(w['reset']):%a %H:%M}"
    return s + (f", 5h {w['five']:.0f}%" if "five" in w else "")


def route_line(cwd, codex, claude, now, cfg):
    """The hook's line for a prompt in cwd."""
    if not codex_allowed(cwd, cfg):
        return (f"quota route: claude (not a {cfg['label']} folder: sub-codex and {cfg['skills']} run only there)."
                f" Do every task with Claude, also when the user asks for Codex; only an explicit request to force"
                f" Codex here runs it, with sub-codex.sh --force-folder. {ladder_line(claude, now)}")
    side, why = route(codex, claude, now)
    only = and_list(cfg["codex_only"])
    if side == "claude":
        action = (f"Medium tasks go to Claude agents. Use sub-codex and {cfg['skills']} as usual: sub-codex.sh does"
                  " not start Codex, exits 5 and prints one Agent call (sub-claude, or the Claude agent the calling"
                  " skill names, e.g. device-tester). Exit 5 is not a Codex failure: make that call as printed, then"
                  " go on with the calling skill's steps; tell the user in one line that the task runs on Claude and why.")
        action += (f" Only {only + ' runs' if only else 'runs that need Codex'} (--needs-codex) still go to Codex."
                   if why.startswith("Codex kept") else
                   f" {only or 'Runs that need Codex (--needs-codex)'} cannot run until Codex resets: say so.")
    elif why.startswith("slower"):
        action = ("Hand medium tasks to Codex as usual: sub-codex picks the slower tier by itself. Only an urgent task"
                  " may go to Claude instead; if unsure it is urgent, ask the user.")
    else:
        action = "Hand medium tasks to Codex as usual."
    if side == "codex":
        action += f" At most {codex_parallel(codex, now)} Codex runs in parallel."
    if side == "codex" and codex and astra(codex, now):
        action += " Astra is on (checked again at every run): pass --important to implementations, code reviews and merges."
        if not fable_on(claude):
            action += (" Complex implementations, subtle diagnoses and critical fixes go to Codex too, and Claude"
                       " reviews the result.")
    return (f"quota route: {side} ({why}) - {describe('Claude', claude, now)} · {describe('Codex', codex, now)}. {action}"
            f" {ladder_line(claude, now)}")


def main():
    now = time.time()
    if sys.argv[1:] == ["--language"]:
        print(settings()["language"])
        return
    codex = read_codex(now)
    if sys.argv[1:] == ["--codex-tier"]:
        if codex:
            print(f"{codex['used']:g} {tier(codex, now)}"
                  f" {'astra' if astra(codex, now) else 'sol'}")
        return
    if sys.argv[1:] == ["--sub-route"]:
        side, why = route(codex, read_claude(now), now)
        print("codex" if side == "codex" else "claude usedup" if why.endswith("used up") else "claude reserve")
        return
    if sys.argv[1:2] == ["--claude-pick"]:
        kind = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] in CLASSES else "judgement"
        claude = read_claude(now)
        print(*pick(kind, claude, now), "fable" if kind == "hard" and fable_on(claude) else "")
        return
    try:
        cwd = json.load(sys.stdin).get("cwd") or os.getcwd() if not sys.stdin.isatty() else os.getcwd()
    except Exception:
        cwd = os.getcwd()
    print(route_line(cwd, codex, read_claude(now), now, settings()))
    watch_fast_cost()


def watch_fast_cost():
    # once a day, in the background: fast-cost-watch.py tells the user when the fast tier gets cheaper for no known
    # reason. From the hook and not from launchd, which macOS keeps out of ~/Documents where this repo may live.
    # The day is claimed by creating its file: both accounts' hooks run it, and only the first prompt of the day wins.
    folder = Path.home() / ".cache" / "codex-fast-watch"
    today = f"day-{datetime.now():%Y-%m-%d}"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        os.close(os.open(folder / today, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
    except OSError:  # already claimed today, or no cache folder
        return
    for old in [*folder.glob("day-*"), folder / "day"]:
        if old.name != today:
            try:
                old.unlink()
            except OSError:
                pass
    with open(folder / "log", "a") as log:
        subprocess.Popen([sys.executable, "-B", str(Path(__file__).with_name("fast-cost-watch.py"))],
                         stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--folder"]:
        # fails closed: an error here exits nonzero, and sub-codex.sh refuses the folder
        sys.exit(check_folder(sys.argv[2] if len(sys.argv) > 2 else os.getcwd()))
    try:
        main()
    except Exception:
        pass  # the hook must never disturb the prompt
