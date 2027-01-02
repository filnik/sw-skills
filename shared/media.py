#!/usr/bin/env python3
"""Paid takes on the Higgsfield CLI: quote, run, collect, log. Used by create-image, create-video and create-sound. Stdlib
only; needs `higgsfield` (signed in), `ffmpeg` and `ffprobe`. Every command but `log` and `mark` needs the network.

    media.py prices [--refresh]             today's credits per model, sound included (kept 24 hours)
    media.py quote TAKES.json               credits of every take with its exact settings, warnings, balance; spends nothing
    media.py run TAKES.json --max CREDITS   starts the takes not done yet, together, and brings back files, checks,
                                            contact sheets and links; refuses when the quote is over --max
    media.py routes MODEL JOB_ID            what each way from a draft to its final version costs
    media.py mark NAME.json used|rejected WHY   the user's verdict on a take, for the log
    media.py log [--days N]                 credits, verdicts and waiting time per model

TAKES.json: {"takes": [{"name": "a", "model": "kling_4_5_preview", "prompt": "...",
                        "params": {"draft": true, "duration": 5, "start-image": "first.png"}}]}
Files land beside TAKES.json: <name>.json (the state), <name>.<ext>, <name>-sheet.jpg. A take that is done, failed or
already sent is never sent again: a rerun only waits for what is still working. A changed take needs a new name.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

HOME = Path(os.environ.get("MEDIA_HOME") or Path.home() / ".claude")
PRICES, LOG = HOME / "higgsfield-prices.md", HOME / "media-log.jsonl"
ENDED = ("failed", "nsfw", "canceled")
UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
PARALLEL, WAIT = 8, "25m"
SOUND = ("generate_audio", "sound")
VIDEO, AUDIO = {".mp4", ".mov", ".webm"}, {".wav", ".mp3", ".ogg", ".m4a", ".pcm"}


def hf(*args, timeout=45):
    """One CLI call: (its JSON or None, the error text)."""
    try:
        p = subprocess.run(["higgsfield", *map(str, args), "--json"], capture_output=True, text=True, timeout=timeout,
                           stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        sys.exit("higgsfield is not installed or not on the PATH")
    except subprocess.TimeoutExpired:
        return None, f"no answer in {timeout} s"
    try:
        return json.loads(p.stdout), "" if p.returncode == 0 else p.stderr.strip()
    except ValueError:
        return None, (p.stderr or p.stdout).strip()[:300] or f"exit {p.returncode}"


def rows(data):
    return data if isinstance(data, list) else (data or {}).get("items") or ([data] if data else [])


def model_params(model):
    data, err = hf("model", "get", model)
    if not data:
        sys.exit(f"{model}: {err}")
    return {p["name"]: p for p in data.get("params", [])}


# ---- takes

def load(path):
    path = Path(path).resolve()
    takes = json.loads(path.read_text())["takes"]
    names = [t["name"] for t in takes]
    if len(set(names)) != len(names) or not all(re.fullmatch(r"[\w-]+", n) for n in names):
        sys.exit("take names must be unique, letters, digits, - and _ only")
    return path.parent, takes


def key(take):
    return hashlib.sha256(json.dumps([take["model"], take.get("prompt"), take.get("params")], sort_keys=True)
                          .encode()).hexdigest()[:16]


def state(folder, take):
    f = folder / f"{take['name']}.json"
    s = json.loads(f.read_text()) if f.is_file() else {}
    if s and s["key"] != key(take):
        if s["status"] == "refused":
            return {}
        sys.exit(f"{take['name']}: already used with other settings; give the changed take a new name")
    return s


def save(folder, s):
    tmp = folder / f".{s['name']}.tmp"
    tmp.write_text(json.dumps(s, indent=1, ensure_ascii=False))
    tmp.replace(folder / f"{s['name']}.json")


def upload(folder, value):
    """A local file becomes an upload id, once: a quote given a path would upload it again each time, or hang."""
    f = (folder / os.path.expanduser(str(value))).resolve()
    if not isinstance(value, str) or UUID.fullmatch(value) or not f.is_file():
        return value
    cache = folder / ".uploads.json"
    known = json.loads(cache.read_text()) if cache.is_file() else {}
    digest = hashlib.sha256(f.read_bytes()).hexdigest()
    if digest not in known:
        data, err = hf("upload", "create", f, timeout=180)
        found = UUID.search(json.dumps(data) if data else "")
        if not found:
            sys.exit(f"upload of {f.name} failed: {err}")
        known[digest] = (rows(data)[0].get("id") if isinstance(rows(data)[0], dict) else None) or found.group()
        cache.write_text(json.dumps(known, indent=1))
    return known[digest]


def flags(folder, take):
    out = ["--prompt", take["prompt"]] if take.get("prompt") else []
    for k, v in (take.get("params") or {}).items():
        for x in v if isinstance(v, list) and not any(isinstance(i, dict) for i in v) else [v]:
            x = upload(folder, x)
            out += [f"--{k}", json.dumps(x) if isinstance(x, (bool, dict, list)) else str(x)]
    return out


def warnings(take, spec):
    """Only what past takes paid for."""
    text, params = take.get("prompt") or "", {k.replace("-", "_"): v for k, v in (take.get("params") or {}).items()}
    low, out = text.lower(), []
    video = "duration" in spec and ("start_image" in spec or "video_references" in spec or "aspect_ratio" in spec)
    for s in SOUND:
        if spec.get(s, {}).get("default") in (True, "on") and s not in params:
            out.append(f"sound is on by default: set {s}")
    if not video:
        return out
    still = re.search(r"locked.?off|static camera|fixed camera|camera (?:is |stays )?(?:still|fixed)", low)
    moves = [m for m in re.finditer(r"push.?in|zoom|dolly|\bpan\b|orbit|tracking shot|crane", low)
             if not re.search(r"(?:no|without|never)(?:\s\w+)?\s*$", low[:m.start()])]
    if still and moves:
        out.append(f"the camera is both still and moving ('{still.group()}', '{moves[0].group()}'): keep one")
    neg = re.search(r"\b(?:never|does ?n[o']t|do not|don't|without (?:looking|noticing|seeing))\b[^.,;]{0,40}", low)
    if neg:
        out.append(f"'{neg.group().strip()}': models tend to do what they are told to avoid; write what he does instead")
    if str(params.get("resolution")) in ("1080p", "4k", "2160p") and "draft" in spec and not params.get("draft_job_id") \
            and not params.get("draft"):
        out.append("full quality without a draft: draft first, unless the shot is already settled")
    return out


def quote(folder, take):
    data, err = hf("generate", "cost", take["model"], *flags(folder, take))
    return (data or {}).get("credits"), err


def balance():
    return (hf("account", "status")[0] or {}).get("credits")


def quotes(folder, takes):
    for t in takes:                       # uploads first and in series: they share one cache file
        flags(folder, t)
    with ThreadPoolExecutor(PARALLEL) as ex:
        specs = dict(zip({t["model"] for t in takes}, ex.map(model_params, {t["model"] for t in takes})))
        costs = list(ex.map(lambda t: quote(folder, t), takes))
    total, bad = 0, False
    for t, (credits, err) in zip(takes, costs):
        p = t.get("params") or {}
        what = " ".join(str(p[k]) + ("s" if k == "duration" else "") for k in ("duration", "resolution") if k in p)
        print(f"{t['name']:<18} {t['model']:<22} {what:<12} {credits if credits is not None else 'NO QUOTE: ' + err}"
              + (" draft" if p.get("draft") else ""))
        for w in warnings(t, specs[t["model"]]):
            print(f"  ! {w}")
        total, bad = total + (credits or 0), bad or credits is None
    return total, bad, [c for c, _ in costs]


# ---- run

def fetch(url, dest):
    subprocess.run(["curl", "-sSfL", "--retry", "2", "-o", str(dest), url], check=True, timeout=300)


def out(cmd, timeout=120):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return p.stdout + p.stderr


def check(f):
    """What a file really is, plus a contact sheet for a clip and the levels of a sound."""
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(f)],
                                     capture_output=True, text=True).stdout or "{}")
    streams, secs = info.get("streams", []), float(info.get("format", {}).get("duration") or 0)
    pic = next((s for s in streams if s["codec_type"] == "video"), None)
    has_sound = any(s["codec_type"] == "audio" for s in streams)
    notes = [f"{pic['width']}x{pic['height']}"] if pic else []
    if f.suffix in VIDEO | AUDIO:
        notes.append(f"{secs:.1f}s")
    if f.suffix in VIDEO:
        step = max(0.5, secs / 24)
        sheet = f.with_name(f"{f.stem}-sheet.jpg")
        out(["ffmpeg", "-v", "error", "-y", "-i", str(f), "-vf",
             f"fps=1/{step:.3f},scale=320:-2,tile=6x{max(1, -(-int(secs / step + 1) // 6))}:padding=4", "-frames:v", "1", str(sheet)])
        notes += [f"sheet: {sheet} (one frame every {step:.1f}s)" if sheet.is_file() else "no sheet"]
    if has_sound:
        log = out(["ffmpeg", "-hide_banner", "-i", str(f), "-af", "silencedetect=noise=-45dB:d=0.15,volumedetect", "-vn",
                   "-f", "null", "-"])
        peak = re.search(r"max_volume: (\S+) dB", log)
        lead = re.search(r"silence_start: -?0(?:\.0\d*)?\n(?:.*\n)*?.*silence_end: ([\d.]+)", log)
        notes.append("sound" + (f" peak {peak.group(1)} dB" if peak else "") + (f", starts at {lead.group(1)}s" if lead else ""))
    elif f.suffix in VIDEO:
        notes.append("silent")
    return ", ".join(notes)


def send(folder, take, credits):
    """Sends one take and saves its job ids before anything else. An unclear answer is never sent twice."""
    s = {"name": take["name"], "key": key(take), "model": take["model"], "prompt": take.get("prompt"),
         "params": take.get("params"), "credits": credits, "status": "unclear", "jobs": [],
         "sent": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    args = flags(folder, take)
    save(folder, s)
    data, err = hf("generate", "create", take["model"], *args, timeout=120)
    given = set(UUID.findall(json.dumps(args)))
    ids = [r["id"] if isinstance(r, dict) else r for r in rows(data) if isinstance(r, str) or (r or {}).get("id")] \
        or UUID.findall(json.dumps(data) if data else "")
    s["jobs"] = [i for i in dict.fromkeys(ids) if i not in given]
    s["status"] = "sent" if s["jobs"] else "refused" if err and "no answer" not in err and "no response" not in err else "unclear"
    s["error"] = err
    save(folder, s)
    return s


def collect(folder, s):
    urls = []
    for job in s["jobs"]:
        data, err = hf("generate", "wait", job, "--timeout", WAIT, "--quiet", timeout=1600)
        r = next((x for x in rows(data) if isinstance(x, dict)), {})
        if r.get("status") != "completed" or not r.get("result_url"):
            # `wait` prints no JSON for a job that ended badly: its status is only in the error text
            said = re.search(r'ended with status "(\w+)"', err)
            status = said.group(1) if said else r.get("status")
            s.update(status=status if status in ENDED else "sent", error=err or status or "not finished")
            save(folder, s)
            return s
        urls.append(r["result_url"])
        variants = int((s["params"] or {}).get("num_variants", 1))   # the CLI names only the first of them
        if variants > 1 and "/0/0." in r["result_url"]:
            urls += [r["result_url"].replace("/0/0.", f"/0/{i}.") for i in range(1, variants)]
    s.update(urls=urls, files=[], checks=[],
             secs=round((datetime.now(timezone.utc) - datetime.fromisoformat(s["sent"])).total_seconds()))
    for i, url in enumerate(urls):
        ext = Path(url.split("?")[0]).suffix.lower() or ".bin"
        f = folder / f"{s['name']}{f'-{i + 1}' if len(urls) > 1 else ''}{ext}"
        fetch(url, f)
        s["files"].append(str(f))
        s["checks"].append(check(f))
    s["status"] = "done"
    save(folder, s)
    note({"at": s["sent"], "job": s["jobs"][0], "name": s["name"], "folder": str(folder), "model": s["model"], "params": s["params"],
          "credits": s["credits"], "secs": s["secs"]})
    return s


def note(entry):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def run(path, limit):
    folder, takes = load(path)
    states = {t["name"]: state(folder, t) for t in takes}
    todo = [t for t in takes if states[t["name"]].get("status") in (None, "refused")]
    if todo:
        total, bad, costs = quotes(folder, todo)
        have = balance()
        print(f"to send: {total:g} credits, limit {limit:g}, balance {have}")
        if bad or total > limit or (have is not None and total > have):
            sys.exit("NOT SENT: " + ("a take has no quote" if bad else "over the limit" if total > limit else "over the balance"))
        with ThreadPoolExecutor(PARALLEL) as ex:
            for s in ex.map(lambda a: send(folder, *a), zip(todo, costs)):
                states[s["name"]] = s
    with ThreadPoolExecutor(PARALLEL) as ex:
        waiting = [s for s in states.values() if s["status"] == "sent"]
        states.update({s["name"]: s for s in ex.map(lambda s: collect(folder, s), waiting)})
    ok = True
    for s in states.values():
        print(f"\n{s['name']}: {s['status'].upper()}, {s['model']}, {s['credits']} credits"
              + (f", {s['secs']} s" if s.get("secs") else ""))
        for f, c, u in zip(s.get("files", []), s.get("checks", []), s.get("urls", [])):
            print(f"  {f}\n    {c}\n    {u}")
        if s["status"] != "done":
            ok = False
            print(f"  {s.get('error')}" + {
                "unclear": "\n  it may have been charged: look for it in `higgsfield generate list`, then rename the take to send it again",
                **dict.fromkeys(ENDED, "\n  it will not be sent again; whether the credits came back is in `higgsfield account transactions`."
                                       " To try again, give the take a new name"),
                "sent": f"\n  still working or unreachable (jobs {', '.join(s['jobs'])}): run the same command again, it only waits",
            }.get(s["status"], ""))
    sys.exit(0 if ok else 1)


def routes(model, job):
    """Draft -> final: the draft's own final, a fresh take at each size, the draft upscaled."""
    data, err = hf("generate", "get", job)
    r = next((x for x in rows(data) if isinstance(x, dict)), None)
    if not r:
        sys.exit(f"{job}: {err}")
    old, spec = r.get("params") or {}, model_params(model)
    secs, sizes = old.get("duration") or 5, spec.get("resolution", {}).get("enum") or []
    asks = []
    if "draft_job_id" in spec:
        asks.append(("the draft's own final (same movement)", model, ["--draft_job_id", job]))
        if spec.get("prompt", {}).get("required"):
            asks[-1][2].extend(["--prompt", "x"])
    base = ["--prompt", "x", "--duration", secs]
    asks += [(f"a fresh take at {z} (movement changes)", model, base + ["--resolution", z])
             for z in sizes if z in ("720p", "1080p") and z != old.get("resolution")]
    asks += [(f"the draft upscaled, {v}", "bytedance_video_upscale", ["--video", job, "--resolution", "1080p", "--preset",
              "aigc", "--model_version", v]) for v in ("standard", "pro")]
    with ThreadPoolExecutor(PARALLEL) as ex:
        for (label, m, _), (d, e) in zip(asks, ex.map(lambda a: hf("generate", "cost", a[1], *a[2]), asks)):
            print(f"{(d or {}).get('credits', 'no quote: ' + e)!s:>8}  {label} [{m}]")


# ---- log and prices

def mark(path, verdict, why):
    s = json.loads(Path(path).read_text())
    if verdict not in ("used", "rejected") or s.get("status") != "done":
        sys.exit("mark NAME.json used|rejected WHY, on a take that is done")
    note({"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "mark": s["jobs"][0], "verdict": verdict, "why": why})
    print(f"{s['name']}: {verdict}")


def show_log(days):
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    entries = [json.loads(x) for x in LOG.read_text().splitlines()] if LOG.is_file() else []
    takes = [e for e in entries if "model" in e and e["at"] >= since]
    marks = {}
    for e in entries:
        if "mark" in e:
            marks[e["mark"]] = e
    if not takes:
        return print(f"no takes in the last {days} days")
    by = {}
    for t in takes:
        by.setdefault(t["model"], []).append(t)
    print(f"{'model':<26}{'takes':>6}{'credits':>9}{'used':>8}{'thrown':>8}{'wait':>7}")
    for m, ts in sorted(by.items(), key=lambda x: -sum(t["credits"] or 0 for t in x[1])):
        s = lambda v: sum(t["credits"] or 0 for t in ts if marks.get(t["job"], {}).get("verdict") == v)
        print(f"{m:<26}{len(ts):>6}{sum(t['credits'] or 0 for t in ts):>9.2f}{s('used'):>8.1f}{s('rejected'):>8.1f}"
              f"{sorted(t['secs'] for t in ts)[len(ts) // 2]:>6}s")
    for t in takes:
        if marks.get(t["job"], {}).get("verdict") == "rejected":
            print(f"rejected {t['name']} ({t['model']}): {marks[t['job']]['why']}")


def prices(refresh):
    if not refresh and PRICES.is_file() and time.time() - PRICES.stat().st_mtime < 86400:
        return print(PRICES.read_text())
    listed = rows(hf("model", "list")[0])
    if not listed:
        sys.exit("no price list: the CLI is signed out or offline")
    kinds = {k: [m["job_type"] for m in listed if m.get("type") == k] for k in ("video", "image")}
    cost = lambda a: (hf("generate", "cost", *a)[0] or {}).get("credits")
    sizes = ("480p", "720p", "1080p")
    with ThreadPoolExecutor(12) as ex:
        vids = [(m, r) for m in kinds["video"] for r in sizes]
        v = dict(zip(vids, ex.map(lambda a: cost([a[0], "--prompt", "x", "--duration", 10, "--resolution", a[1]]), vids)))
        i = dict(zip(kinds["image"], ex.map(lambda m: cost([m, "--prompt", "x"]), kinds["image"])))
        line = "Sound effects only, dry, close. " + "Five short wet cartoon slaps, a pause after each. " * 2
        by_length = ["--prompt", line[:100]]           # paid by the characters of the prompt, not by the seconds
        sounds = [(what, m, ["--prompt", "x", "--duration", *more]) for what, m, *more in (
                      ("music, 30 s", "elevenlabs_music_v2_5", 30), ("music, 30 s", "elevenlabs_music_v2", 30),
                      ("music, 30 s", "sonilo_music", 30), ("effect, 2 s", "mirelo_text_to_sfx_2", 2),
                      ("effect, 1 s, 4 variants", "mirelo_text_to_sfx_2", 1, "--num_variants", 4))]
        sounds += [("prompt of 100 characters, any length of sound", m, by_length) for m in ("seed_audio_1_5", "seed_audio")]
        a = list(ex.map(lambda x: cost([x[1], *x[2]]), sounds))
    if not any(v.values()) or not any(i.values()):
        sys.exit("no quotes: the CLI is signed out or offline; the saved list is unchanged")
    num = lambda x: "-" if x is None else f"{x:g}"
    text = [f"# Higgsfield prices, {datetime.now():%Y-%m-%d %H:%M}", "",
            "Credits from the CLI, discounts of the day included. Models that need extra inputs for a quote are left out.", "",
            "| Video, 10 s | 480p | 720p | 1080p |", "|---|---|---|---|"]
    low = {m: min([v[m, r] for r in sizes if v[m, r]], default=None) for m in kinds["video"]}
    text += [f"| {m} | " + " | ".join(num(v[m, r]) for r in sizes) + " |" for m in sorted((m for m in low if low[m]), key=low.get)]
    text += ["", "| Image, default settings | credits |", "|---|---|"]
    text += [f"| {m} | {num(i[m])} |" for m in sorted((m for m in i if i[m] is not None), key=i.get)]
    text += ["", "| Sound | model | credits |", "|---|---|---|"]
    text += [f"| {k} | {m} | {num(c)} |" for (k, m, _), c in zip(sounds, a) if c is not None]
    PRICES.parent.mkdir(parents=True, exist_ok=True)
    PRICES.write_text("\n".join(text) + "\n")
    print(PRICES.read_text())


def main(argv):
    cmd, args = (argv[0], argv[1:]) if argv else ("", [])
    if cmd == "prices":
        prices("--refresh" in args)
    elif cmd == "quote" and len(args) == 1:
        folder, takes = load(args[0])
        total, bad, _ = quotes(folder, [t for t in takes if state(folder, t).get("status") in (None, "refused")])
        print(f"total {total:g} credits, balance {balance()}")
        sys.exit(1 if bad else 0)
    elif cmd == "run" and len(args) == 3 and args[1] == "--max":
        run(args[0], float(args[2]))
    elif cmd == "routes" and len(args) == 2:
        routes(*args)
    elif cmd == "mark" and len(args) >= 3:
        mark(args[0], args[1], " ".join(args[2:]))
    elif cmd == "log":
        show_log(int(args[1]) if args[:1] == ["--days"] else 30)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
