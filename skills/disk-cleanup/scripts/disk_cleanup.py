#!/usr/bin/env python3
"""disk-cleanup: find what fills a developer's disk and free it without losing work.

    disk_cleanup.py scan [--roots DIR,DIR] [--days 14] [--derived-days 7] [--cache-hours 24] [--plan FILE] […]
    disk_cleanup.py clean --plan FILE (--all-safe | --cat CAT,CAT | --ids 1,4,7-12) [--dry-run]
    disk_cleanup.py nightly [--idle-hours 8] [--daily] [--dry-run]
    disk_cleanup.py build-output CHECKOUT [--dry-run]
    disk_cleanup.py --config FILE scan|clean|nightly …   (that config file, not the one found from here)

scan only reads: it measures, writes a numbered plan and prints the report. clean deletes only what was picked and
re-checks each item right before: anything that changed since the scan is skipped, with the reason. nightly is the
unattended run (launchd, cron), as often as once an hour while people work: with no plan and nobody to ask, it deletes
only regenerable output - the build folders of idle pool checkouts and DerivedData, neither used in the last
--idle-hours. Once a day, in its first run after 4:00 (or with --daily), it also deletes the configured device
leftovers, Kap's old temp recordings and, in a pool that opts in with "nightly_delete_days", whole linked worktrees
that are clean, pushed and idle that long, with `git worktree remove`: their repo stays and makes them again.
build-output deletes the build output of one checkout now, for whoever has just finished building somebody's change
there: not when it has uncommitted changes, when a session claimed it or when another process uses it.
Two of clean, nightly and build-output never run together: the second one says so and stops. The output of nightly appended (>>) to a file
with disk-cleanup in its name is kept under 1 MB: the oldest lines go.
Categories: recordings, checkouts, checkout-build, sources, temp, xcode, gradle, devices, packages, cache (in
--all-safe unless marked ⚠) and look (only by --ids).
A folder holding a .disk-cleanup-keep file is never proposed nor deleted, nor is anything under it; when the file
lists names (patterns, one per line, # for comments), only those are protected. Nothing behind a symlink is deleted.
Never reads ~/Library/Containers, ~/Library/Group Containers or ~/Pictures (macOS asks for permission there).

Config: the "disk_cleanup" block of .claude/config/project.json, the first one found from the current folder upward
that has it; with none (the unattended run starts in /), the one the last run found. All keys optional:
    {"disk_cleanup": {
      "pools": [{"root": "~/work", "checkouts": ["app-[0-9]*", "ws-*/*"], "claims": ".pick/claims.json",
                 "build_dirs": ["build", ".gradle"], "nightly_delete_days": 7}],
      "video_dirs": [{"path": "~/work/product", "skip": ["assets"]}],
      "signed_apps": "~/.cache/signed-apps", "phone_db_copies": "~/.cache/phones/*/db",
      "measure": ["~/work/.app.git"], "defaults": {"derived_days": 2}, "temp_roots": ["~/scratch"],
      "source_archives": {"marker": ".devtest-source-archive.json", "source_dirs": ["app"], "folders": ["~/work/runs"],
                          "depth": 8}}}
pools: folders of checkouts a script creates and reuses (glob patterns under root). An idle clean one is offered
whole; its build output goes sooner than other checkouts' (not touched today; 7 days with uncommitted changes).
claims: a JSON file {"<checkout path>": {"pid": N}}; a live pid reserves that checkout. Or a slots file, as an object
{"file": "~/.app/slots.json", "entries": "slots", "folder": "{repo}-{id}", "repos": "repos"}: each entry of the object
at `entries` reserves the folders `folder` names, with its key as {id} and each name of its `repos` list as {repo}.
"waiting_phases": ["review"] in that object names the values of an entry's `phase` in which its checkouts only wait:
they are never deleted whole, but once idle they lose their build output like unclaimed ones.
"sessions": {"field": "session", "folders": ["~/.claude/sessions"]} next to it keeps that build while the agent session
named in the entry's `field` is open: a *.json file in one of `folders` has its "sessionId" and a "pid" that runs. A tab
whose conversation was cleared shows another id: nightly and clean remember the process each named session ran in.
build_dirs: the only build folder names its checkouts lose, whatever they are (default: every name in BUILD_DIRS).
whole: false keeps the pool's checkouts from ever being offered or deleted whole (only their build output goes);
"ask" offers them by number only. nightly_delete_days: the unattended run deletes the pool's linked worktrees that scan
would offer whole once idle that many days; never a clone, a main checkout or a bare repo. Without it the unattended run
deletes no checkout of the pool.
source_archives: device-test's source copies (folders made with git archive, marked by a manifest of kind git-archive,
a 40-hex commit and prepared_at), found under the scan roots and `folders`, `depth` folders down (8), offered whole
once no file in them changed for --archive-days (3). marker: the manifest's file name; source_dirs: folders one of
which must exist in the copy.
video_dirs: videos there are offered by number only, `skip` names subfolders left out.
signed_apps: one folder per signed app copy, named like its checkout or holding a `checkout` file with its path.
phone_db_copies: folders of DB copies (one folder per copy): all but the newest go.
measure: more folders measured in INFO. defaults: option defaults, e.g. {"derived_days": 2, "days": 20}.
temp_roots: folders searched for builds and repo copies left behind, besides the user's temp dir and /tmp. Only scan
and clean look there, never the unattended run.
Stdlib only, Python 3.9+.
"""
import argparse
import calendar
import ctypes
import datetime
import fcntl
import fnmatch
import functools
import glob
import json
import os
import plistlib
import re
import shutil
import stat
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "shared"))
import project_config  # noqa: E402

HOME = Path.home()
LIB = HOME / "Library"
XCODE = LIB / "Developer/Xcode"
DERIVED = XCODE / "DerivedData"
ARCHIVES = XCODE / "Archives"
SIM_DEVICES = LIB / "Developer/CoreSimulator/Devices"
CACHES = LIB / "Caches"
GRADLE = HOME / ".gradle"
MOVIES = HOME / "Movies"  # OBS records here: every video in it counts as a recording
LOOSE = [HOME / "Downloads", HOME / "Desktop"]
DOCUMENTS = HOME / "Documents"  # only its top-level files are offered
# Reading these makes macOS ask "… would like to access data from other apps" every time: never read nor measured.
PRIVATE = [LIB / "Containers", LIB / "Group Containers", HOME / "Pictures"]
DEFAULT_ROOTS = ["Documents", "Developer", "Projects", "code", "src", "dev"]
STATE = HOME / ".cache/disk-cleanup/last-run.json"
NIGHTLY = HOME / ".cache/disk-cleanup/last-nightly.json"
REMEMBERED = HOME / ".cache/disk-cleanup/config-path"
TABS = HOME / ".cache/disk-cleanup/tabs.json"  # read_tabs
TABS_LOST = False  # it was broken when this run started
LOCK = HOME / ".cache/disk-cleanup/lock"
ASIDE = HOME / ".cache/disk-cleanup/aside"  # where a folder waits for its last check, out of everyone's way
LOG_MAX = 1 << 20
# A copy keeps the old modification times of its files, never their change time: both say when a file was written.
WRITTEN = "mc"
DAILY_HOUR = 4  # the once-a-day part of the unattended run waits for this hour
TMP_DIR = Path(os.path.realpath("/tmp"))
KEEP = ".disk-cleanup-keep"
SOURCE_MARKER = ".devtest-source-archive.json"  # the manifest device-test leaves in a source copy made with git archive
ARCHIVE_DEPTH = 8  # folders below a root that the search for source copies goes
COMMIT = re.compile(r"[0-9a-f]{40}")
INFO = [".android/avd", "Library/Android/sdk/system-images", "Android/Sdk/system-images", ".cache", ".gradle",
        ".konan", ".npm", ".colima", ".codex", "Library/Developer/CoreSimulator", "Library/Developer/Xcode/DerivedData",
        "Library/Developer/Xcode/Archives"]
# Ignored folders a build or an install brings back: the only thing deleted inside a checkout.
BUILD_DIRS = {"node_modules", "build", "dist", ".next", ".nuxt", ".turbo", "target", ".gradle", ".kotlin",
              ".dart_tool", ".venv", "venv", "__pycache__", ".parcel-cache", "Pods", "DerivedData"}
BUNDLES = (".app", ".photoslibrary", ".imovielibrary", ".fcpbundle", ".tvlibrary", ".musiclibrary", ".xcarchive")
WALK_SKIP = {"node_modules", ".git", "build", ".gradle", "Pods", "DerivedData", ".venv", "venv"}
# Kap records into the per-user temp dir under a random 32-hex name and exports ("copy to clipboard") into a 32-hex
# folder as "Kapture <date> at <time>.mp4", named after the second the recording ended.
KAP_RAW = re.compile(r"^[0-9a-f]{32}\.mp4$")
KAP_DIR = re.compile(r"^[0-9a-f]{32}$")
KAP_EXPORT = re.compile(r"^Kapture (\d{4})-(\d{2})-(\d{2}) at (\d{1,2})\.(\d{2})\.(\d{2})\.\w+$")
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".flv", ".gif", ".webm"}
RECORDING_EXT = VIDEO_EXT - {".gif"}  # a gif next to documents is usually embedded in one
# OBS's default "%CCYY-%MM-%DD %hh-%mm-%ss", the whole name: "2026-10-22 13-08-02 - edit.mp4" is someone's edit
OBS_NAME = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}-\d{2}-\d{2}\.\w+$")
# Ignored entries a fresh clone plus a build brings back. Anything else ignored keeps a whole checkout out of --all-safe.
REGEN = {
    "node_modules", "build", "dist", "out", "target", ".gradle", ".kotlin", ".idea", ".vscode", "Pods",
    "DerivedData", ".venv", "venv", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    ".hypothesis", ".coverage", ".jest-cache", ".next", "coverage", ".cxx", ".build", ".swiftpm",
    "xcuserdata", ".cc-writes", ".DS_Store", ".terraform", ".tox", ".cache",
}  # local.properties is judged by its content: a project may keep hand-written credentials there
REGEN_FILE = re.compile(r"\.(log|iml|pyc)$|\.log\.[\w.-]+$")
NETWORK_URL = re.compile(r"^((https?|ssh|git)://|[\w.-]+@[\w.-]+:)")
SPOTLIGHT = {"mdworker_shared", "mdworker", "mds_stores", "mds"}  # Spotlight reading a folder is not someone working
SIMCTL = ["xcrun", "simctl", "delete", "unavailable"]
# Package caches are emptied by their own tool, never with rm: (command, folders measured, what it is).
TOOLS = {
    "npm": (["npm", "cache", "clean", "--force"], [".npm/_cacache"], "npm cache"),
    "yarn": (["yarn", "cache", "clean"], ["Library/Caches/Yarn", ".cache/yarn"], "Yarn cache"),
    "pnpm": (["pnpm", "store", "prune"], ["Library/pnpm/store", ".local/share/pnpm/store"],
             "pnpm store · frees only packages no project uses, so less than shown"),
    "pip": (["python3", "-m", "pip", "cache", "purge"], ["Library/Caches/pip", ".cache/pip"], "pip cache"),
    "brew": (["brew", "cleanup", "-s"], ["Library/Caches/Homebrew"], "Homebrew downloads and old versions"),
    "pod": (["pod", "cache", "clean", "--all"], ["Library/Caches/CocoaPods"], "CocoaPods cache"),
}
DOCKER = {
    "docker-images": (["docker", "image", "prune", "-a", "-f"], "Images", "Docker images no container uses"),
    "docker-build": (["docker", "builder", "prune", "-f"], "Build Cache", "Docker build cache"),
}
COMMANDS = {**{k: v[0] for k, v in TOOLS.items()}, **{k: v[0] for k, v in DOCKER.items()}, "simctl": SIMCTL}
ALLOWED_COMMANDS = {"packages": set(TOOLS) | set(DOCKER), "xcode": {"simctl"}}
# ~/Library/Caches entries left alone: installs living there, IDE local history, caches packages empties by tool.
CACHE_SKIP = {"ms-playwright", "ms-playwright-mcp", "Cypress", "pypoetry", "Google", "JetBrains",
              "Yarn", "pip", "Homebrew", "CocoaPods", "pnpm"}
# Per-version IDE folders (<dataDirectoryName>) of IntelliJ-based IDEs under these parents; on Linux the logs sit in the cache.
IDE_PARENTS = [CACHES / "Google", CACHES / "JetBrains", LIB / "Logs/Google", LIB / "Logs/JetBrains",
               HOME / ".cache/Google", HOME / ".cache/JetBrains"]
IDE_VERSION = re.compile(r"^([A-Za-z]+)(\d{4}\.\d+(?:\.\d+)?)$")
IDE_APP_DIRS = [Path("/Applications"), HOME / "Applications"]
IDE_TOOLBOX = [LIB / "Application Support/JetBrains/Toolbox/apps", HOME / ".local/share/JetBrains/Toolbox/apps"]
IDE_OPT = Path("/opt")
WRAPPER = re.compile(r"distributionUrl=.*gradle-(\d[\w.]*?(?:-rc-\d+)?)-(?:bin|all)\.zip")
SECTIONS = [
    ("recordings", "RECORDINGS · Kapture videos, videos in ~/Movies (OBS) and in the video folders of the config, "
                   "older than {recording_days} days; Kap's temp recordings after {kap_days} days "
                   "({kap_exported_days} once exported)"),
    ("checkouts", "CHECKOUTS · pool checkouts clean and idle for {pool_days} days, deleted whole"),
    ("checkout-build", "BUILD IN IDLE CHECKOUTS · ignored build output of pool checkouts not touched {when} (with "
                       "uncommitted changes: {dirty_checkout_days} days) and of other git checkouts untouched for "
                       "{days} days (sources and .git never touched)"),
    ("sources", "SOURCE COPIES · device-test source archives (a manifest marks them) where no file changed for "
                "{archive_days} days, deleted whole"),
    ("temp", "TEMP FOLDERS · builds and dependency folders unused for {temp_hours} h, and whole repo copies (⚠)"),
    ("xcode", "XCODE · DerivedData orphaned or unused for {derived_days} days, old device symbols, "
              "unavailable simulators"),
    ("gradle", "GRADLE · versions no scanned project uses, build cache idle for {days} days"),
    ("devices", "DEVICES · signed app copies whose checkout is gone or idle for {days} days, phone DB copies "
                "but the newest"),
    ("packages", "PACKAGES · package-manager caches, emptied by the tool's own command"),
    ("cache", "CACHES · ~/Library/Caches entries unused for {cache_hours} h (Apple's and installs left out)"),
    ("ide", "IDE LEFTOVERS · caches and logs of IDE versions no longer installed, untouched for {days} days"),
    ("look", "TO LOOK AT · never in --all-safe, only by number"),
]
BIG, MIN_SIZE, DAY, PLAN_TTL = 1 << 30, 1 << 20, 86400, 86400
GIT_ENV = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}  # status must not rewrite the index
CFG = {}  # the disk_cleanup block in use
CONFIG_PATH = None
ROOTS_SPEC = None  # the --roots of the scan a plan came from, for the fence of the source copies


# ---------------------------------------------------------------- helpers

def human(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            break
        n /= 1024
    else:
        unit = "TB"
    return f"{n:.1f} {unit}" if unit in ("GB", "TB") else f"{n:.0f} {unit}"


def short(p):
    return str(p).replace(str(HOME), "~", 1)


def mtime(p):
    try:
        return os.lstat(p).st_mtime
    except OSError:
        return 0.0


def fsize(p):
    try:
        return os.lstat(p).st_size
    except OSError:
        return 0


def idle_days(ts):
    return (time.time() - ts) / DAY


def ago(ts):
    hours = (time.time() - ts) / 3600
    return "less than an hour ago" if hours < 1 else f"{hours:.0f} h ago" if hours < 48 else f"{hours / 24:.0f} days ago"


def midnight(days_back=0):
    return time.mktime((datetime.date.today() - datetime.timedelta(days=days_back)).timetuple())


def inside(path, roots):
    return any(str(path) == str(r) or str(path).startswith(str(r) + os.sep) for r in roots)


def strictly_inside(path, roots):
    return any(str(path).startswith(str(r) + os.sep) for r in roots)


def plain(p):
    """No symlink anywhere in the path, so the delete hits exactly what was inspected."""
    return os.path.realpath(p) == str(p)


def part_link(q):
    """A symlink with none above it, like SwiftPM's `debug` in its build folder: moving, measuring and deleting it touch
    the link itself, never its target."""
    return os.path.islink(q) and plain(os.path.dirname(q))


def kept(p):
    """Protected by a KEEP file in it (deleting it would take what the file protects) or in a folder above it,
    up to HOME; a KEEP file that lists patterns protects only the entries below it that match."""
    p = Path(p)
    for d in [p, *p.parents]:
        marker = d / KEEP
        if marker.is_file():
            if d == p:
                return True
            try:
                names = [ln.strip() for ln in marker.read_text(errors="replace").splitlines()
                         if ln.strip() and not ln.lstrip().startswith("#")]
            except OSError:
                return True
            if not names or any(fnmatch.fnmatch(p.name, n) or fnmatch.fnmatch(str(p.relative_to(d)), n)
                                for n in names):
                return True
        if d in (HOME, Path(p.anchor)):
            break
    return False


def keep_below(p):
    """A KEEP file anywhere inside folder p: deleting p would take what it protects. True when that cannot be checked."""
    if not os.path.isdir(p):
        return False
    try:
        r = subprocess.run(["find", str(p), "-name", KEEP, "-print", "-quit"], capture_output=True, text=True,
                           errors="replace", timeout=600)
    except (OSError, subprocess.TimeoutExpired):
        return True
    return bool(r.stdout.strip())


def parse_ids(spec):
    out = []
    for part in spec.replace(" ", "").split(","):
        if part:
            a, _, b = part.partition("-")
            out.extend(range(int(a), int(b or a) + 1))
    return list(dict.fromkeys(out))


def step(msg):
    print(f"· {msg}…", file=sys.stderr, flush=True)


def run(cmd, cwd=None, timeout=60, stdin=None):
    try:
        r = subprocess.run(cmd, cwd=cwd, input=stdin, capture_output=True, text=True, errors="replace", env=GIT_ENV,
                           timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def git(repo, *args):
    return run(["git", "-C", str(repo), *args])


def du(path):
    out = run(["du", "-sk", str(path)], timeout=600)
    try:
        return int(out.split()[0]) * 1024
    except (AttributeError, IndexError, ValueError):
        return 0


def measure(paths):
    paths = list(dict.fromkeys(map(str, paths)))
    with ThreadPoolExecutor(8) as pool:
        return dict(zip(paths, pool.map(du, paths)))


def touched_since(path, ts, skip=()):
    """The first file under path modified after ts (.git and `skip` left out), or None."""
    stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))
    prune = []
    for s in [os.path.join(str(path), ".git"), *map(str, skip)]:
        prune += ["-path", s, "-prune", "-o"]
    r = subprocess.run(["find", str(path), *prune, "-newermt", stamp, "-print", "-quit"],
                       capture_output=True, text=True, errors="replace")
    if r.returncode and not r.stdout:
        return f"(find failed: {r.stderr.strip()[-80:]})"  # cannot tell: treat as touched
    return r.stdout.strip() or None


def written_since(path, ts):
    """The first file a build wrote or copied under path after ts, or None. Folders do not count, a deletion changes
    them too, nor do test results: opening one writes in it."""
    stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))
    newer = [a for t in WRITTEN for a in ("-o", f"-newer{t}t", stamp)][1:]
    r = subprocess.run(["find", str(path), "-name", "*.xcresult", "-prune", "-o", "!", "-type", "d", "(", *newer, ")",
                        "-print", "-quit"], capture_output=True, text=True, errors="replace")
    return r.stdout.strip() or (f"(find failed: {r.stderr.strip()[-80:]})" if r.returncode else None)


def worked_since(repo, ts):
    """The first file of a checkout that git does not ignore (tracked or untracked) modified after ts, or None:
    build output, IDE settings and other ignored files are no sign that someone worked there."""
    out = git(repo, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    if out is None:
        return "(git ls-files failed)"  # cannot tell: treat as touched
    return next((str(Path(repo) / rel) for rel in out.split("\0") if rel and mtime(Path(repo) / rel) > ts), None)


def disk():
    u = shutil.disk_usage(str(HOME))
    return u.total, u.free


def entries(root):
    """The entries of a folder by name; none when it is missing or macOS refuses it."""
    try:
        return sorted(os.scandir(root), key=lambda e: e.name)
    except OSError:
        return []


def subdirs(root):
    return [Path(e.path) for e in entries(root) if e.is_dir(follow_symlinks=False)]


def dir_item(cat, p, reason, **extra):
    return {"cat": cat, "path": str(p), "kind": "dir", "mtime": mtime(p), "auto": True, "measure": [str(p)],
            "reason": reason, **extra}


# ---------------------------------------------------------------- config

def read_block(path):
    """The disk_cleanup block of a config file, or {}."""
    try:
        data = json.loads(Path(path).read_text())
    except (TypeError, OSError, ValueError):
        return {}
    block = data.get("disk_cleanup") if isinstance(data, dict) else None
    return block if isinstance(block, dict) else {}


def load_config():
    """(config file, disk_cleanup block): the first config from the current folder upward that has the block,
    else the one an earlier run found (the unattended run starts in /, where there is none)."""
    path, cfg = project_config.find()
    block = cfg.get("disk_cleanup")
    if path and isinstance(block, dict):
        try:
            REMEMBERED.parent.mkdir(parents=True, exist_ok=True)
            REMEMBERED.write_text(str(path))
        except OSError:
            pass
        return path, block
    try:
        path = Path(REMEMBERED.read_text().strip())
    except OSError:
        return None, {}
    block = read_block(path)
    return (path, block) if block else (None, {})


def configure(path, block):
    global CFG, CONFIG_PATH
    CFG, CONFIG_PATH = (block if isinstance(block, dict) else {}), path


def expand(p):
    return Path(os.path.expanduser(str(p)))


def pools():
    """(root, checkout patterns, claims file or None) of each configured pool."""
    out = []
    for pool in CFG.get("pools", []):
        root = expand(pool["root"])
        claims = pool.get("claims")
        out.append((root, pool.get("checkouts", []), root / claims if isinstance(claims, str) and claims else None))
    return out


def pool_of(d):
    """The configured pool whose checkout patterns match folder d (the first one), or {}: pools can share a root."""
    d = Path(d)
    for pool in CFG.get("pools", []):
        root = expand(pool["root"])
        if any(d in root.glob(pattern) for pattern in pool.get("checkouts", [])):
            return pool
    return {}


def pool_build_dirs(d):
    """The build folder names a pool checkout may lose: its pool's "build_dirs", or every BUILD_DIRS name."""
    return set(pool_of(d).get("build_dirs", BUILD_DIRS))


def pool_whole(d):
    """What a pool allows for a checkout of it as a whole: True (offered like any idle clean checkout), "ask" (offered
    by number only) or False (never: only its build output goes). Anything but True or "ask" reads as False."""
    v = pool_of(d).get("whole", True)
    return v if v is True or v == "ask" else False


def pool_checkouts(whole_only=False):
    """The configured pools' checkout folders, real folders with no symlink on the way; `whole_only` leaves out the
    pools that never delete a checkout whole."""
    found = []
    for root, patterns, _ in pools():
        for pattern in patterns:
            for d in sorted(root.glob(pattern)):
                if d.is_dir() and plain(d) and d not in found and (not whole_only or pool_whole(d)):
                    found.append(d)
    return found


def video_dirs():
    """(folder, names of subfolders left out) for each configured video folder."""
    out = []
    for v in CFG.get("video_dirs", []):
        path, skip = (v, []) if isinstance(v, str) else (v["path"], v.get("skip", []))
        out.append((expand(path), set(skip)))
    return out


def signed_apps_root():
    v = CFG.get("signed_apps")
    return expand(v) if v else None


def db_copy_dirs():
    v = CFG.get("phone_db_copies")
    return [Path(p) for p in sorted(glob.glob(os.path.expanduser(v)))] if v else []


def measured():
    return [Path(p) for g in CFG.get("measure", []) for p in sorted(glob.glob(os.path.expanduser(g)))]


# ---------------------------------------------------------------- recordings (Kapture, OBS, Kap's temp files)

def is_video(name):
    return Path(name).suffix.lower() in VIDEO_EXT


def is_recording(name):
    return Path(name).suffix.lower() in RECORDING_EXT


def is_kapture(name):
    return name.lower().startswith("kapture") and is_video(name)


def tracked(f):
    return git(f.parent, "ls-files", "--error-unmatch", f.name) is not None


def recording_roots():
    return [*LOOSE, MOVIES, *(v for v, _ in video_dirs())]


def recording_files():
    """Kapture videos in the recording roots, and every recording in ~/Movies and in the video folders."""
    skips = dict(video_dirs())
    seen = set()
    for root in recording_roots():
        if not root.is_dir() or inside(root, PRIVATE):
            continue
        base = len(root.parts)
        for dirpath, dirnames, filenames in os.walk(root):
            here = Path(dirpath)
            dirnames[:] = [d for d in dirnames if d not in WALK_SKIP and not d.endswith(BUNDLES)
                           and not (here == MOVIES and d == "TV") and d not in skips.get(here, ())]
            if len(here.parts) - base >= 4:
                dirnames[:] = []
            for f in filenames:
                p = here / f
                if p not in seen and (is_kapture(f) or (root == MOVIES or root in skips) and is_recording(f)):
                    seen.add(p)
                    yield p


@functools.lru_cache(maxsize=1)
def user_temp():
    """The per-user temp dir Kap works in ($TMPDIR can be another one, inside a sandbox)."""
    try:
        out = subprocess.run(["getconf", "DARWIN_USER_TEMP_DIR"], capture_output=True, text=True).stdout.strip()
    except OSError:
        return None
    return Path(os.path.realpath(out)) if out else None


def kap_export_files(d):
    """The Kapture files of a Kap export folder, or [] when it holds anything else."""
    try:
        files = [f for f in d.iterdir() if f.name != ".DS_Store"]  # Finder leaves one when the folder is opened
    except OSError:
        return []
    ok = files and all(KAP_EXPORT.match(f.name) and f.is_file() and not f.is_symlink() for f in files)
    return files if ok else []


def kap_temp(days, exported_days):
    """Kap's leftovers in the user temp dir as (path, kind, size, reason): export folders idle for exported_days,
    raw recordings idle for exported_days once exported, for days otherwise."""
    tmp = user_temp()
    found = sorted(tmp.iterdir()) if tmp and tmp.is_dir() else []
    out, ended = [], []
    for d in found:
        files = kap_export_files(d) if KAP_DIR.match(d.name) and d.is_dir() and not d.is_symlink() else []
        if not files:
            continue
        # local wall-clock fields, compared as such: mktime would guess wrong in the repeated DST hour
        ended += [tuple(map(int, KAP_EXPORT.match(f.name).groups())) for f in files]
        age = idle_days(max(mtime(p) for p in [d, *files]))
        if age >= exported_days:
            out.append((d, "dir", sum(fsize(f) for f in files), f"Kap export · {age:.0f} days"))
    for f in found:
        if KAP_RAW.match(f.name) and f.is_file() and not f.is_symlink():
            t = int(mtime(f))
            age, done = idle_days(t), any(tuple(time.localtime(t + k))[:6] in ended for k in range(-2, 3))
            if age >= (exported_days if done else days):
                out.append((f, "file", fsize(f), f"Kap raw recording · {age:.0f} days · "
                            + ("exported" if done else "never exported")))
    return out


def recording_items(args):
    """The recordings to offer, and the ones a keep file protects."""
    items, protected = [], []
    vids = [v for v, _ in video_dirs()]
    for f in recording_files():
        try:
            st = f.lstat()
        except OSError:
            continue
        age = idle_days(st.st_mtime)
        if age < args.recording_days or not plain(f) or tracked(f):
            continue
        if kept(f):
            protected.append(f)
            continue
        done = any(f.with_suffix(s).exists() for s in (".srt", ".txt"))
        if inside(f, vids):
            kind, auto = "video folder", False
        elif is_kapture(f.name):
            kind, auto = "Kapture", True
        else:
            kind, auto = ("OBS", True) if OBS_NAME.match(f.name) else ("video in Movies", False)
        reason = f"{kind} · {age:.0f} days" + (" · transcribed" if done else "")
        if kind == "video folder":
            reason += " · ⚠ only by number: it may still be needed"
        elif not auto:
            reason += " · ⚠ not named like OBS's own recordings: look at it"
        items.append({"cat": "recordings", "path": str(f), "kind": "file", "size": st.st_size, "mtime": st.st_mtime,
                      "measure": [], "auto": auto, "reason": reason})
    for p, kind, size, reason in kap_temp(args.kap_days, args.kap_exported_days):
        if plain(p) and not kept(p):
            items.append({"cat": "recordings", "path": str(p), "kind": kind, "size": size, "mtime": mtime(p),
                          "measure": [], "auto": True, "reason": reason})
    return items, protected


# ---------------------------------------------------------------- pool checkouts

IN_PROGRESS = ["rebase-merge", "rebase-apply", "MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "BISECT_LOG",
               "sequencer"]


def main_of(common):
    """The main checkout of a git common dir, or the bare repo that is the common dir itself."""
    return str(Path(common).parent) if Path(common).name == ".git" else str(common)


def own_stashes(path, branch):
    """The stash entries of a worktree's repo (one list for all its worktrees) made in this one, as far as git
    tells: on a commit its HEAD has been on, or naming its branch. None when git cannot tell."""
    listing = git(path, "stash", "list", "--format=%P%x09%gs")
    if listing is None:
        return None
    if not listing:
        return []
    visited, head = git(path, "log", "-g", "--format=%H", "HEAD"), git(path, "rev-parse", "HEAD")
    if visited is None or head is None:
        return None
    seen = {head, *visited.split()}
    own = []
    for ln in listing.splitlines():
        parents, _, subject = ln.partition("\t")
        on = re.match(r"(?:WIP on|On) (.+?): ", subject)
        if parents.split(" ")[0] in seen or branch and on and on.group(1) == branch:
            own.append(subject)
    return own


# a rebase's own reflog entries: "rebase (pick): …", "rebase -i (finish): …", "pull --rebase (start): …"
REBASE = re.compile(r"rebase|pull\b[^:]*\(\w+\):")
# entries that only move HEAD to a commit that exists already; every other one (commit, merge, cherry-pick, revert,
# am, a rebase's pick…) may have made the commit it points at
MOVE = re.compile(r"(checkout|reset|[Bb]ranch|clone): |(merge|pull)\b[^:]*: Fast-forward$"
                  r"|(rebase|pull)\b[^:]*\((start|finish|abort|reset)\):")


def patch_ids(path, *commits):
    """{commit: patch id}; a merge or an empty commit has none. None when git cannot tell."""
    out = git(path, "log", "--no-walk", "-p", "--no-color", "--no-ext-diff", "--no-textconv", "--format=commit %H",
              *commits)
    # --verbatim: without it two commits that differ only in their indentation would be the same patch
    ids = None if out is None else run(["git", "-C", str(path), "patch-id", "--verbatim"], stdin=out + "\n")
    return None if ids is None else {c: p for p, c in (ln.split(" ") for ln in ids.splitlines())}


def lost_commits(path, gitdir):
    """The commits a worktree's HEAD reflog made that HEAD, branches and remotes no longer hold: removing the
    worktree takes their last trace. One that an amend replaced, or that a later rebase copied with the same patch
    to a commit they hold, is left out. None when the reflog cannot be read or git cannot tell."""
    try:
        lines = (gitdir / "logs" / "HEAD").read_text(errors="replace").splitlines()
    except OSError:
        return None
    log = []
    for ln in filter(None, lines):
        shas, _, subject = ln.partition("\t")
        shas = shas.split(" ")
        if len(shas) < 2:
            return None
        log.append((shas[0], shas[1], subject))
    made, last_rebase = {}, -1
    for i, (old, new, subject) in enumerate(log):
        if REBASE.match(subject):
            last_rebase = i
        after = log[i + 1][2] if i + 1 < len(log) else ""
        # "git worktree add" logs the commit it starts on with no message and no commit before it
        created = not subject and not old.strip("0")
        # an amended commit is left out: the one that amended it is checked in its turn, and holds what it had
        if not (MOVE.match(subject) or created or not new.strip("0") or after.startswith("commit (amend)")):
            made.setdefault(new, i)
    if not made:
        return set()
    out = git(path, "rev-list", *sorted(made), "--not", "--branches", "--remotes", "HEAD")
    if out is None:
        return None
    lost = set(made) & set(out.split())
    copied = sorted(c for c in lost if made[c] < last_rebase)
    dates = copied and git(path, "log", "--no-walk", "--format=%at", *copied)
    if dates:
        # a rebase keeps the author date: only a held commit with the same one can be a copy
        dates = set(dates.split())
        held = git(path, "log", "--no-merges", f"--since={min(map(int, dates)) - DAY}", "--format=%H %at",
                   "--branches", "--remotes", "HEAD")
        twins = held and [c for c, at in (ln.split(" ") for ln in held.splitlines()) if at in dates]
        mine = twins and patch_ids(path, *copied)
        theirs = mine and patch_ids(path, *twins)
        if theirs:
            lost -= {c for c in copied if mine.get(c) in set(theirs.values())}
    return lost


def repo_state(path):
    """What deleting this checkout would lose. None when it is not a git checkout."""
    path = Path(path)
    if not (path / ".git").exists():
        return None
    gitdir = git(path, "rev-parse", "--absolute-git-dir")
    if gitdir is None:
        return {"blockers": ["git does not answer"], "last": time.time(), "worktree": False,
                "main": str(path), "linked": [], "dirty": True, "status_ok": False}
    gitdir = Path(gitdir)
    worktree = (path / ".git").is_file()
    # .git itself is left out: an IDE's background fetches touch it without anyone working here
    top = [mtime(e.path) for e in entries(path) if e.name not in (".DS_Store", ".git")]
    # when the reflog entry was written (%gd with unix dates), not the date of the commit HEAD sits on
    reflog = re.search(r"\{(\d+)\}", git(path, "reflog", "-1", "--date=unix", "--format=%gd") or "")
    last = max(mtime(gitdir / "index"), mtime(gitdir / "HEAD"), float(reflog.group(1) if reflog else 0), *top)

    # Any git failure below is a blocker: "cannot tell" must never read as "nothing to lose".
    blockers = []
    status = git(path, "status", "--porcelain")
    if status is None:
        blockers.append("git status failed")
    elif status:
        blockers.append(f"{len(status.splitlines())} modified or untracked files")
    branch = git(path, "symbolic-ref", "-q", "--short", "HEAD")
    if branch is None:
        # a detached HEAD's commits sit on no branch, in a worktree and in a main checkout alike
        n = git(path, "rev-list", "--count", "HEAD", "--not", "--branches", "--remotes")
        if n is None:
            blockers.append("cannot count the commits on the detached HEAD")
        elif int(n):
            blockers.append(f"{n} commits on a detached HEAD, saved nowhere else")
    elif worktree:
        # its branch outlives it in the main repo, but a branch not pushed yet is work going on here
        n = git(path, "rev-list", "--count", "HEAD", "--not", "--remotes")
        if n is None:
            blockers.append("cannot count the commits not pushed")
        elif int(n):
            blockers.append(f"{n} commits on {branch} not on any remote")
    ops = [m for m in IN_PROGRESS if (gitdir / m).exists()]
    if ops:
        blockers.append("a git operation in progress (" + ", ".join(ops) + ")")
    linked = []
    if worktree:
        if (gitdir / "locked").exists():
            blockers.append("locked (git worktree lock)")
        # Branches and stashes live in the main repo and survive, but a stash made here is work left here.
        own = own_stashes(path, branch)
        if own is None:
            blockers.append("cannot read the stashes")
        elif own:
            blockers.append(f"{len(own)} stashes made here")
        lost = lost_commits(path, gitdir)
        if lost is None:
            blockers.append("cannot read the reflog of its HEAD")
        elif lost:
            blockers.append(f"{len(lost)} commits made here and left behind on no branch or remote")
        common = git(path, "rev-parse", "--path-format=absolute", "--git-common-dir")
        main = main_of(common) if common else str(path)
    else:
        urls = [ln.split(" ", 1)[-1] for ln in (git(path, "config", "--get-regexp", r"^remote\..*\.url$") or "").splitlines()]
        local = [u for u in urls if not NETWORK_URL.match(u)]
        if local:
            # "already on a remote" means nothing when the remote is another folder on this disk
            blockers.append(f"remote on this disk ({local[0]})")
        n = git(path, "rev-list", "--count", "--branches", "--not", "--remotes")
        if n is None:
            blockers.append("cannot count the local commits")
        elif int(n):
            blockers.append(f"{n} commits only here")
        stash = git(path, "stash", "list")
        if stash is None:
            blockers.append("cannot read the stashes")
        elif stash:
            blockers.append(f"{len(stash.splitlines())} stashes")
        listing = git(path, "worktree", "list", "--porcelain")
        if listing is None:
            blockers.append("cannot list the worktrees")
        linked = [ln[9:] for ln in (listing or "").splitlines() if ln.startswith("worktree ")][1:]
        linked = [w for w in linked if Path(w).exists()]
        main = str(path)
    return {"blockers": blockers, "last": last, "worktree": worktree, "main": main, "linked": linked,
            "dirty": status is None or bool(status), "status_ok": status is not None}


def regenerable(entry):
    parts = [p for p in entry.rstrip("/").split("/") if p not in ("", ".")]
    return (any(p in REGEN for p in parts) or bool(parts and REGEN_FILE.search(parts[-1]))
            or entry.startswith(".dvc/tmp"))


def only_regenerable(d, limit=2000):
    seen = 0
    for dirpath, dirnames, filenames in os.walk(d):
        dirnames[:] = [x for x in dirnames if x not in REGEN]
        rel = os.path.relpath(dirpath, d)
        for f in filenames:
            seen += 1
            if seen > limit or not regenerable(os.path.join(rel, f)):
                return False
    return True


def sdk_only(f):
    """A local.properties the IDE writes by itself (sdk/ndk/cmake paths, comments); a hand-written one (debug
    credentials, say) is something no build brings back."""
    try:
        lines = [ln.strip() for ln in Path(f).read_text(errors="replace").splitlines()]
    except OSError:
        return False
    return all(not ln or ln.startswith(("#", "!", "sdk.dir", "ndk.dir", "cmake.dir")) for ln in lines)


def ignored_extras(path):
    """Ignored entries a delete would take with it and that no clone or build brings back
    (.env, keystores, a DVC cache, generated config…)."""
    out = git(path, "ls-files", "--others", "--ignored", "--exclude-standard", "--directory")
    if out is None:
        return ["(git ls-files failed)"]
    return [e for e in out.splitlines()
            if not (sdk_only(Path(path) / e) if Path(e).name == "local.properties" else regenerable(e))
            and not (e.endswith("/") and only_regenerable(Path(path) / e))]


def pool_items(states, in_use, days, cwd):
    """Pool checkouts that are clean and idle for `days`, offered whole, and the ones kept with the reason."""
    kept_dirs, ok = [], {}
    for d, s in states.items():
        if s is None:
            continue
        if inside(cwd, [d]):
            kept_dirs.append((d, "the folder this session runs in"))
        elif kept(d):
            kept_dirs.append((d, f"protected by {KEEP}"))
        elif str(d) in in_use:
            kept_dirs.append((d, in_use[str(d)]))
        elif s["blockers"]:
            kept_dirs.append((d, ", ".join(s["blockers"]) + f" · idle for {idle_days(s['last']):.0f} days"))
        elif idle_days(s["last"]) < days:
            kept_dirs.append((d, f"clean, but touched {idle_days(s['last']):.0f} days ago"))
        elif not pool_whole(d):
            kept_dirs.append((d, f"clean and idle for {idle_days(s['last']):.0f} days, but this pool deletes only its "
                                 "build output"))
        else:
            ok[str(d)] = (d, s)
    repos = []
    for key, (d, s) in ok.items():
        # a main checkout goes only together with every worktree that hangs off it
        alive = [w for w in s["linked"] if os.path.realpath(w) not in ok]
        if alive:
            kept_dirs.append((d, "has worktrees in use: " + ", ".join(Path(w).name for w in alive)))
            continue
        touched = worked_since(d, time.time() - days * DAY)
        if touched:
            kept_dirs.append((d, f"clean, but {short(touched)} changed in the last {days} days"))
            continue
        extras = ignored_extras(d)
        reason = f"{'worktree' if s['worktree'] else 'repo'} clean · idle for {idle_days(s['last']):.0f} days"
        if s["linked"]:
            reason += " · together with its worktrees"
        if extras:
            more = f" (+{len(extras) - 4})" if len(extras) > 4 else ""
            reason += " · ⚠ ignored files no build brings back: " + ", ".join(extras[:4]) + more
        ask = pool_whole(d) == "ask"
        if ask:
            reason += " · ⚠ only by number: this pool asks first"
        repos.append({"cat": "checkouts", "path": key, "kind": "dir", "auto": not extras and not ask, "reason": reason,
                      "measure": [key], "days": days,
                      "repo": {"worktree": s["worktree"], "main": s["main"], "extras": extras}})
    return repos, kept_dirs


def build_item(d, outs, since, dirty, label):
    phase = slot_phase(d)
    waits = f" · its slot only waits (phase {phase})" if phase else ""
    return {"cat": "checkout-build", "path": str(d), "kind": "dirs", "paths": outs, "measure": outs, "since": since,
            "pool": True, "dirty_ok": dirty, "auto": True, "reason": f"{len(outs)} build folders · {label}{waits}"}


def pool_builds(states, doomed, cwd, since, since_dirty, clean_label, dirty_label, busy=()):
    """Build output of pool checkouts nobody worked in after `since` (`since_dirty` for those with uncommitted
    changes; ignored files such as builds and IDE settings do not count) and not in `busy`. Only regenerable output
    goes, never a source file, so a checkout with uncommitted changes qualifies too: it just has to be idle for
    longer."""
    quiet = [(d, s["dirty"], limit) for d, s in states.items()
             if s and s["status_ok"] and str(d) not in doomed and not inside(cwd, [d]) and str(d) not in busy
             and not kept(d) for limit in [since_dirty if s["dirty"] else since] if s["last"] < limit]
    with ThreadPoolExecutor(8) as pool:
        checks = list(pool.map(lambda q: (worked_since(q[0], q[2]), build_outputs(q[0], pool_build_dirs(q[0]))),
                               quiet))
    return [build_item(d, outs, limit, dirty, dirty_label if dirty else clean_label)
            for (d, dirty, limit), (touched, outs) in zip(quiet, checks) if outs and not touched]


# ---------------------------------------------------------------- build output in other checkouts

def find_checkouts(roots, depth=4):
    """Git checkouts under roots, at most `depth` folders down; a checkout's own subfolders are not walked."""
    found = []

    def walk(d, level):
        listing = entries(d)
        if any(e.name == ".git" for e in listing):
            found.append(Path(d))
            return
        for e in listing if level < depth else []:
            if (e.is_dir(follow_symlinks=False) and not e.name.startswith(".") and e.name not in BUILD_DIRS
                    and not e.name.endswith(BUNDLES) and not inside(e.path, PRIVATE)):
                walk(e.path, level + 1)

    for r in roots:
        walk(str(r), 0)
    return found


def repo_last(repo):
    """When someone last worked here: index, HEAD, the reflog's own time, the top-level files git does not ignore.
    Folders are left out: their time changes when an ignored entry (a build, an IDE folder) appears inside."""
    gitdir = git(repo, "rev-parse", "--absolute-git-dir")
    if gitdir is None:
        return time.time()  # cannot tell: treat as in use
    reflog = re.search(r"\{(\d+)\}", git(repo, "reflog", "-1", "--date=unix", "--format=%gd") or "")
    ignored = set((git(repo, "ls-files", "--others", "--ignored", "--exclude-standard", "--directory") or "").splitlines())
    top = [mtime(e.path) for e in entries(repo) if e.is_file(follow_symlinks=False) and e.name not in ignored]
    return max(mtime(Path(gitdir) / "index"), mtime(Path(gitdir) / "HEAD"),
               float(reflog.group(1) if reflog else 0), *top)


def build_outputs(repo, names=BUILD_DIRS):
    """Ignored folders of a checkout named like build output (`names`), at any depth, with no tracked file inside."""
    out = git(repo, "ls-files", "--others", "--ignored", "--exclude-standard", "--directory")
    found = []
    for e in (out or "").splitlines():
        q = Path(repo) / e.rstrip("/")
        if (e.endswith("/") and q.name in names and plain(q) and not kept(q)
                and git(repo, "ls-files", "--", e.rstrip("/")) == ""):
            found.append(str(q))
    return found


def deletable_outputs(item):
    """The plan's folders that are still ignored build output, with nothing tracked inside."""
    current = set(build_outputs(item["path"], pool_build_dirs(item["path"])))
    return [q for q in item["paths"] if q in current]


def checkout_item(repo, days, cwd):
    if kept(repo) or not plain(repo) or inside(cwd, [repo]):
        return None
    outs = build_outputs(repo)
    if not outs:
        return None
    cutoff = time.time() - days * DAY
    last = repo_last(repo)
    if last >= cutoff or worked_since(repo, cutoff):
        return "active"
    return {"cat": "checkout-build", "path": str(repo), "kind": "dirs", "paths": outs, "since": cutoff, "auto": True,
            "measure": outs, "reason": f"{', '.join(os.path.relpath(q, repo) for q in outs)} · untouched for "
                                       f"{idle_days(last):.0f} days · the next build or install brings them back"}


# ---------------------------------------------------------------- device-test source copies

def archive_cfg():
    c = CFG.get("source_archives")
    return c if isinstance(c, dict) else {}


def scan_roots(spec=None):
    """The folders under home searched for checkouts and source copies: `spec` (comma-separated) or the default ones."""
    roots = [Path(os.path.expanduser(r)).resolve() for r in spec.split(",")] if spec else \
        [HOME / r for r in DEFAULT_ROOTS if (HOME / r).is_dir()]
    return [r for r in roots if r.is_dir() and strictly_inside(r, [HOME]) and not inside(r, PRIVATE)]


def archive_roots(roots):
    """The scan roots and the config's "source_archives" folders, existing ones under home, none inside another."""
    extra = archive_cfg().get("folders")
    out = []
    for r in [*roots, *(expand(f).resolve() for f in extra if isinstance(f, str))] if isinstance(extra, list) else roots:
        if r.is_dir() and strictly_inside(r, [HOME]) and not inside(r, PRIVATE) and not inside(r, out):
            out.append(r)
    return out


def source_archive(d):
    """The manifest of the device-test source copy in folder d, or None: the config's marker file (default
    SOURCE_MARKER), a real file, naming kind "git-archive", a 40-hex commit and a number prepared_at, as device-test
    reads it; with "source_dirs" in the config, one of those folders must exist inside it too."""
    cfg = archive_cfg()
    name = cfg.get("marker", SOURCE_MARKER)
    dirs = cfg.get("source_dirs") or ["."]
    if not isinstance(name, str) or Path(name).name != name or not name:
        return None
    marker = Path(d) / name
    try:
        rec = json.loads(marker.read_text()) if marker.is_file() and not marker.is_symlink() else None
    except (OSError, ValueError):
        return None
    ok = (isinstance(rec, dict) and rec.get("kind") == "git-archive" and isinstance(rec.get("commit"), str)
          and bool(COMMIT.fullmatch(rec["commit"])) and not isinstance(rec.get("prepared_at"), bool)
          and isinstance(rec.get("prepared_at"), (int, float)))
    inside_ok = isinstance(dirs, list) and any(isinstance(s, str) and not os.path.isabs(s) and ".." not in Path(s).parts
                                               and (Path(d) / s).is_dir() for s in dirs)
    return rec if ok and inside_ok else None


def find_archives(roots, depth=ARCHIVE_DEPTH):
    """Folders holding a source copy's manifest under roots, at most `depth` folders down. Clones, hidden folders,
    build folders and bundles are not walked, nor are symlinks followed, nor the inside of a copy."""
    found = []

    def walk(d, level):
        listing = entries(d)
        names = {e.name for e in listing}
        if ".git" in names:
            return
        if archive_cfg().get("marker", SOURCE_MARKER) in names and source_archive(d):
            found.append(Path(d))
            return
        for e in listing if level < depth else []:
            if (e.is_dir(follow_symlinks=False) and not e.name.startswith(".") and e.name not in BUILD_DIRS
                    and not e.name.endswith(BUNDLES) and not inside(e.path, PRIVATE)):
                walk(e.path, level + 1)

    for r in roots:
        walk(str(r), 0)
    return found


def archive_items(roots, days, in_use=None, cwd="/"):
    """Device-test source copies under roots (and the config's folders) where no file changed for `days`, offered
    whole: git archive makes them again from their commit. Not one a process holds (`in_use`: None asks the processes),
    the folder this session runs in, a protected one."""
    depth = archive_cfg().get("depth", ARCHIVE_DEPTH)
    depth = depth if isinstance(depth, int) and not isinstance(depth, bool) and depth >= 1 else ARCHIVE_DEPTH
    dirs = [d for d in find_archives(archive_roots(roots), depth) if plain(d) and not kept(d) and not inside(cwd, [d])]
    busy = held(dirs) or set() if in_use is None else in_use
    dirs = [d for d in dirs if str(d) not in busy]
    cutoff = time.time() - days * DAY
    with ThreadPoolExecutor(8) as pool:
        checks = list(pool.map(lambda d: (touched_since(d, cutoff), keep_below(d)), dirs))
    return [dir_item("sources", d, f"device-test source copy of {source_archive(d)['commit'][:12]} · made "
                     f"{idle_days(source_archive(d)['prepared_at']):.0f} days ago, no file changed for {days} days · "
                     "git archive makes it again", days=days)
            for d, (touched, protected) in zip(dirs, checks) if not touched and not protected]


# ---------------------------------------------------------------- Xcode, Gradle, devices, packages, caches

def derived_info(d):
    """The project a DerivedData folder belongs to, and when Xcode last used it."""
    try:
        info = plistlib.loads((Path(d) / "info.plist").read_bytes())
    except (OSError, ValueError):
        info = {}
    last = info.get("LastAccessedDate")
    return info.get("WorkspacePath"), (calendar.timegm(last.utctimetuple()) if hasattr(last, "utctimetuple")
                                       else mtime(d))


def derived_items(derived_days, doomed=(), keep=(), doomed_why="its checkout is in the checkouts list"):
    """DerivedData whose project is gone, belongs to a doomed checkout or is unused; none of a checkout in `keep`."""
    for d in subdirs(DERIVED):
        if kept(d) or not plain(d):
            continue
        ws, last = derived_info(d)
        if ws and inside(os.path.realpath(ws), keep):
            continue
        if ws and not Path(ws).exists():
            why = "its project is gone"
        elif ws and inside(os.path.realpath(ws), doomed):
            why = doomed_why
        elif idle_days(last) >= derived_days:
            why = f"unused for {idle_days(last):.0f} days"
        else:
            continue
        yield dir_item("xcode", d, f"DerivedData · {why} · the next build makes it again", last_access=last,
                       orphan=why == "its project is gone")


def xcode_items(derived_days, doomed=(), keep=()):
    yield from derived_items(derived_days, doomed, keep)
    for kind in sorted(XCODE.glob("*DeviceSupport")) if XCODE.is_dir() else []:
        for d in sorted(subdirs(kind), key=mtime, reverse=True)[1:]:  # the newest is the device in use
            if not kept(d):
                yield dir_item("xcode", d,
                               f"{kind.name} · older OS · Xcode copies it again when such a device connects")
    try:
        r = subprocess.run(["xcrun", "simctl", "list", "devices", "-j"], capture_output=True, text=True, timeout=30)
        devices = json.loads(r.stdout).get("devices", {})
    except (OSError, subprocess.TimeoutExpired, ValueError):
        devices = {}
    sims = [SIM_DEVICES / d["udid"] for devs in devices.values() for d in devs if not d.get("isAvailable", True)]
    if sims:
        yield cmd_item("xcode", "simctl", sims, f"{len(sims)} simulators whose runtime is no longer installed")


def wrapper_files(repo, depth=3):
    """Gradle wrapper files in the checkout's root or up to `depth` folders down: monorepos nest the Android project."""
    base = str(repo).rstrip(os.sep).count(os.sep)
    for root, dirs, _ in os.walk(repo):
        dirs[:] = [d for d in dirs if not (d.startswith(".") or d in BUILD_DIRS or d in WALK_SKIP
                                           or d.endswith(BUNDLES))]
        if root.count(os.sep) - base >= depth:
            dirs[:] = []
        p = Path(root) / "gradle/wrapper/gradle-wrapper.properties"
        if p.is_file():
            yield p


def gradle_items(checkouts, days):
    used = set()
    for repo in checkouts:
        for p in wrapper_files(repo):
            m = WRAPPER.search(p.read_text(errors="ignore"))
            if m:
                used.add(m.group(1))
    if not used:  # nothing to compare with: touch nothing
        return
    for d in subdirs(GRADLE / "wrapper/dists"):
        v = re.sub(r"^gradle-|-(bin|all)$", "", d.name)
        if d.name.startswith("gradle-") and v not in used and not kept(d):
            yield dir_item("gradle", d, f"Gradle {v} · no scanned project uses it · downloaded again if needed")
    for parent in ("caches", "daemon"):
        for d in subdirs(GRADLE / parent):
            if d.name[:1].isdigit() and d.name not in used and not kept(d):
                yield dir_item("gradle", d, f"{parent} of Gradle {d.name} · no scanned project uses it")
    cache = GRADLE / "caches/build-cache-1"
    if cache.is_dir() and idle_days(mtime(cache)) >= days and not kept(cache):
        yield dir_item("gradle", cache, "Gradle build cache · made again by the next builds")


def app_checkout(d):
    """The checkout a signed app copy was made for, when the copy records it in a `checkout` file."""
    try:
        return Path((Path(d) / "checkout").read_text().strip())
    except OSError:
        return None


def signed_app_items(doomed, days, pool_dirs):
    """Signed app copies whose checkout is gone, in the checkouts list, or signed `days` ago."""
    root = signed_apps_root()
    for d in subdirs(root) if root else []:
        if kept(d) or not plain(d):
            continue
        top = app_checkout(d)
        guesses = [top] if top else [*(r / d.name for r, _, _ in pools()), *(c for c in pool_dirs if c.name == d.name)]
        homes = [os.path.realpath(p) for p in guesses if p.is_dir()]
        if not homes:
            why = "its checkout is gone"
        elif all(inside(h, doomed) for h in homes):
            why = "its checkout is in the checkouts list"
        elif idle_days(mtime(d)) >= days:
            why = f"signed {idle_days(mtime(d)):.0f} days ago"
        else:
            continue
        yield dir_item("devices", d, "signed app copy · " + why)


def orphan_apps(idle_hours, days):
    """Signed copies whose recorded checkout is gone, none signed in the last idle_hours, and any copy signed `days`
    ago: the next build signs a new one. A copy named like a checkout but younger is left to scan."""
    root = signed_apps_root()
    for d in subdirs(root) if root else []:
        if not plain(d) or kept(d):
            continue
        top, idle = app_checkout(d), idle_days(mtime(d))
        if idle >= days:
            yield dir_item("devices", d, f"signed app copy · signed {idle:.0f} days ago")
        elif top and not top.is_dir() and idle * 24 >= idle_hours:
            yield dir_item("devices", d, "signed app copy · its checkout is gone")


def db_copies():
    """Copies of the phones' DB but the newest in each folder, and none from the last hour (a test may read it)."""
    for db in db_copy_dirs():
        for p in sorted(subdirs(db))[:-1]:
            if time.time() - mtime(p) >= 3600 and plain(p) and not kept(p):
                yield dir_item("devices", p, "copy of a phone's DB · only the newest stays")


def cmd_item(cat, tool, measured_paths, reason, auto=True, size=None):
    item = {"cat": cat, "path": " ".join(COMMANDS[tool]), "kind": "cmd", "tool": tool, "auto": auto,
            "measure": [str(p) for p in measured_paths], "reason": reason}
    if size is not None:
        item["size"] = size
    return item


def parse_docker(out):
    """{type: reclaimable bytes} from `docker system df --format '{{.Type}}|{{.Reclaimable}}'`."""
    units = {"": 1, "k": 10 ** 3, "m": 10 ** 6, "g": 10 ** 9, "t": 10 ** 12}  # Docker counts in powers of 1000
    sizes = {}
    for ln in (out or "").splitlines():
        kind, _, rest = ln.partition("|")
        m = re.match(r"([\d.]+)\s*([kKMGT]?)B", rest.strip())
        if m:
            sizes[kind] = int(float(m.group(1)) * units[m.group(2).lower()])
    return sizes


def docker_reclaimable():
    return parse_docker(run(["docker", "system", "df", "--format", "{{.Type}}|{{.Reclaimable}}"], timeout=20))


def package_items():
    for tool, (cmd, rels, what) in TOOLS.items():
        dirs = [HOME / r for r in rels if (HOME / r).is_dir() and plain(HOME / r)]
        if dirs and shutil.which(cmd[0]):
            yield cmd_item("packages", tool, dirs, f"{what} · downloaded again when needed")
    if shutil.which("docker"):
        sizes = docker_reclaimable()
        for tool, (_, kind, what) in DOCKER.items():
            if sizes.get(kind):
                yield cmd_item("packages", tool, [], f"{what} · pulled or built again when needed · ⚠ only by number",
                               auto=False, size=sizes[kind])


def cache_entries():
    """Top-level entries of ~/Library/Caches the cleanup may touch: Apple's own are left out (system managed)
    except Xcode's com.apple.dt.*, and so are CACHE_SKIP."""
    return [Path(e.path) for e in entries(CACHES)
            if not e.is_symlink() and e.name not in CACHE_SKIP
            and (not e.name.startswith("com.apple.") or e.name.startswith("com.apple.dt."))]


def cache_items(hours):
    found = [p for p in cache_entries() if not kept(p)]
    with ThreadPoolExecutor(8) as pool:
        touched = list(pool.map(lambda p: touched_since(p, time.time() - hours * 3600), found))
    for p, t in zip(found, touched):
        if not t:  # a cache in use stays whole: half of a live cache is worse than all of it
            yield {**dir_item("cache", p, f"unused for {hours} h · the app makes it again"), "hours": hours,
                   "kind": "dir" if p.is_dir() else "file"}


def toolbox_infos(root, depth=6):
    """The product-info.json files in a Toolbox apps folder, a few levels down; an .app is not entered."""
    found, level = [], [root]
    for _ in range(depth):
        below = []
        for d in level:
            for e in entries(d):
                if e.name.endswith(".app"):
                    found.append(Path(e.path) / "Contents/Resources/product-info.json")
                elif e.name == "product-info.json":
                    found.append(Path(e.path))
                elif e.is_dir(follow_symlinks=False):
                    below.append(e.path)
        level = below
    return found


def installed_ides():
    """The dataDirectoryName of every installed IntelliJ-based IDE found in the app folders, Toolbox and /opt."""
    infos = [Path(e.path) / "Contents/Resources/product-info.json" for d in IDE_APP_DIRS for e in entries(d)
             if e.name.endswith(".app")]
    infos += [Path(e.path) / "product-info.json" for e in entries(IDE_OPT)]
    infos += [i for root in IDE_TOOLBOX for i in toolbox_infos(root)]
    names = set()
    for info in infos:
        try:
            name = json.loads(info.read_text()).get("dataDirectoryName")
        except (OSError, ValueError, AttributeError):
            continue
        if isinstance(name, str):
            names.add(name)
    return names


def ide_stale(name, installed):
    """The installed dataDirectoryNames of the same product when `name` is a version folder none of them uses, else
    None. No install of the product found: unknown, because the scan may have missed an unusual install path."""
    m = IDE_VERSION.match(name)
    if not m or name in installed:
        return None
    return sorted(n for n in installed if IDE_VERSION.match(n) and IDE_VERSION.match(n).group(1) == m.group(1)) or None


def ide_items(days):
    """Cache and log folders of IDE versions that are gone while another version of the product is installed: the
    IDE makes them again. The settings and plugins under Application Support are never looked at."""
    installed = installed_ides()
    found = [(d, same) for root in IDE_PARENTS for d in subdirs(root)
             if (same := ide_stale(d.name, installed)) and plain(d) and not kept(d)]
    if not found:
        return
    with ThreadPoolExecutor(8) as pool:
        touched = list(pool.map(lambda f: touched_since(f[0], time.time() - days * DAY), found))
    busy = held([d for d, _ in found])
    if busy is None:
        print("· running processes or a claims file not readable here: clean checks them before each delete",
              file=sys.stderr)
        busy = set()
    for (d, same), t in zip(found, touched):
        if not t and str(d) not in busy:
            what = "logs" if inside(d, [LIB / "Logs"]) else "cache"
            yield dir_item("ide", d, f"{d.name} {what} · installed: {', '.join(same)} · the IDE makes it again",
                           days=days)


def look_items(listed=()):
    """Big files and folders at the top of Downloads and Desktop, big files at the top of Documents, Xcode archives."""
    found = [e for root in LOOSE for e in entries(root)]
    found += [e for e in entries(DOCUMENTS) if e.is_file(follow_symlinks=False)]
    for e in found:
        if e.path not in listed and not e.name.startswith(".") and not e.is_symlink() and not kept(e.path):
            kind = "dir" if e.is_dir() else "file"
            yield {"cat": "look", "path": e.path, "kind": kind, "mtime": mtime(e.path), "auto": False,
                   "measure": [e.path], "min": BIG,
                   "reason": f"{kind} · modified {idle_days(mtime(e.path)):.0f} days ago"}
    for a in sorted(ARCHIVES.glob("*/*.xcarchive")) if ARCHIVES.is_dir() else []:
        if plain(a) and not kept(a):
            yield {**dir_item("look", a, "Xcode archive · needed to symbolicate that build's crashes: keep the ones "
                                         "users still run"), "auto": False, "min": 100 << 20}


# ---------------------------------------------------------------- builds and repo copies left in the temp folders

# What each tool writes at the top of its own output folder. A tool pointed at a folder that already held something
# else (-derivedDataPath ., --scratch-path .) mixes the two: only these entries go then. None: the whole folder goes.
SWIFTPM_OUT = re.compile(r"checkouts|repositories|artifacts|registry|plugins|prebuilts|index-build|out|\.lock"
                         r"|workspace-state\.json|(debug|release|plugin-tools)(\.yaml)?|(build|manifest)\.(db|pif).*"
                         r"|[\w.]+-(apple|unknown)-[\w.-]+")
XCODE_OUT = re.compile(r"Build|Index|SourcePackages|TextIndex|info\.plist|XCBuildData|Products|Intermediates\.noindex"
                       r"|(ModuleCache|SDKStatCaches|SymbolCache|CompilationCache|Index)\.noindex|build\.db.*|manifest\.pif"
                       r"|\w*PrecompiledModules|(Debug|Release)(-\w+)?|\w+\.build|out")
GRADLE_KIDS = {"classes", "generated", "intermediates", "kotlin", "libs", "tmp", "outputs", "bin", "resources",
               "processedResources", "cinterop", "compose", "test-results", "distributions"}
VENV_KIDS = {"pyvenv.cfg", "bin", "lib", "lib64", "include", "share", "etc", "man", "Scripts", ".gitignore", ".lock",
             "CACHEDIR.TAG"}
CACHE_TAG = "Signature: 8a477f597d28d172789f06886806bc55"  # bford.info/cachedir: a cache its tool makes again
EVIDENCE = (".log", ".patch", ".diff", ".xcresult", ".ips", ".crash", ".trace")  # stays, even in a build folder
SOURCE_ROOT = {"settings.gradle", "settings.gradle.kts", "gradlew", "Package.swift", "package.json", "pyproject.toml",
               "Cargo.toml", "go.mod", "pom.xml", "Gemfile", "Podfile", "Makefile"}
CLAUDE_TMP = re.compile(r"claude(-\d+)?")
PULL_REQUEST_OR_TICKET = re.compile(r"(?i)(?<![a-z0-9])(pr[-_]?\d+|[a-z]{2,10}-\d{2,}|[a-z]{2,10}\d{3,})(?![a-z0-9])")


def temp_roots():
    """The folders searched: the user's temp dir, /tmp and the config's "temp_roots"."""
    more = CFG.get("temp_roots")
    found = []
    for r in [user_temp(), TMP_DIR, *(expand(m) for m in (more if isinstance(more, list) else []) if isinstance(m, str))]:
        r = Path(os.path.realpath(r)) if r else None
        if r and r.is_dir() and not (r == Path(r.anchor) or inside(HOME, [r]) or inside(r, PRIVATE) or r in found):
            found.append(r)
    return found


def temp_owner(p):
    """(folder, words) that say who left p in a temp folder, as far as the path tells: the Claude session its folder is
    of, or the first folder below the temp dir, with the pull request or ticket it names."""
    root = max((r for r in temp_roots() if inside(p, [r])), key=lambda r: len(r.parts))
    parts = Path(p).relative_to(root).parts
    top = 1
    if CLAUDE_TMP.fullmatch(parts[0]) and len(parts) > 1:
        top = 3 if len(parts) > 2 and (parts[1] == "s" or parts[1].startswith("-")) else 2
    who = f"Claude session {parts[2]}" if top == 3 else parts[top - 1] + (" (a Claude session's command)" if top == 2 else "")
    named = PULL_REQUEST_OR_TICKET.search("/".join(parts[top:]))
    return root.joinpath(*parts[:top]), who + (f", {named.group(1)}" if named else "")


def build_kind(d, kids, beside):
    """What regenerable folder d is, or None: judged by what a tool wrote in it (`kids`) and the project it sits in
    (`beside`), never by its name alone."""
    name = os.path.basename(d)
    if name == "node_modules":
        return name if "package.json" in beside or kids & {".package-lock.json", ".yarn-integrity", ".modules.yaml"} else None
    if "workspace-state.json" in kids and kids & {"checkouts", "repositories", "artifacts"}:
        return "SwiftPM"
    if ("Build" in kids and kids & {"info.plist", "ModuleCache.noindex", "SourcePackages", "Index.noindex"}
            or kids & {"XCBuildData", "manifest.pif", "build.db"} and kids & {"Products", "Intermediates.noindex", "out"}):
        return "Xcode build"
    if name == "build" and beside & {"build.gradle", "build.gradle.kts"} and kids & GRADLE_KIDS:
        return "Gradle build"
    if name == "Pods" and "Manifest.lock" in kids and "Podfile" in beside:
        return "Pods"
    if "pyvenv.cfg" in kids and kids <= VENV_KIDS:
        return "Python venv"
    if "CACHEDIR.TAG" in kids:
        try:
            with open(os.path.join(d, "CACHEDIR.TAG"), errors="replace") as f:
                return "tool cache" if f.read(len(CACHE_TAG)) == CACHE_TAG else None
        except OSError:
            return None
    return None


def own(p):
    """Whether p is this user's: /tmp is everyone's. False when it is gone, as temp folders are at any moment."""
    try:
        return os.lstat(p).st_uid == os.getuid()
    except OSError:
        return False


def names_in(d):
    return {e.name for e in entries(d)}


def build_parts(d, kind, kids):
    """The paths that go of a regenerable folder: itself, or its own entries when it also holds something else. Xcode's
    Logs, the test results in them included, always stay."""
    known = {"SwiftPM": SWIFTPM_OUT, "Xcode build": XCODE_OUT}.get(kind)
    go = sorted(k for k in kids if not (known and not known.fullmatch(k) or k.endswith(EVIDENCE) and kind != "node_modules"))
    return [str(d)] if len(go) == len(kids) else [os.path.join(str(d), k) for k in go]


def temp_part(q):
    """Whether q still is, or is an entry of, a regenerable folder: what the fence asks of each path."""
    q = Path(q)
    for d in [q.parent] if q.is_symlink() else [q, q.parent]:
        kids = names_in(d)
        kind = build_kind(str(d), kids, names_in(d.parent))
        if kind and str(q) in build_parts(d, kind, kids):
            return True
    return False


def is_copy(kids):
    """A folder that is a repo: with its .git, or the sources alone as rsync or git archive leave them."""
    return ".git" in kids or bool(kids & {".gitignore", ".gitattributes", SOURCE_MARKER} and kids & SOURCE_ROOT)


def walk_temp(top):
    """(builds as (folder, kind, entries, repo copy it is in), repo copies) under folder top; nothing behind a symlink
    and nothing inside a build, a bundle or a test result."""
    builds, copies, stack = [], [], [(top, set(), None)]  # not listed: a temp dir holds tens of thousands of names
    while stack:
        d, beside, copy = stack.pop()
        try:
            listing = list(os.scandir(d))
        except OSError:
            continue
        kids = {e.name for e in listing}
        kind = build_kind(d, kids, beside)
        if kind:
            builds.append((d, kind, kids, copy))
            continue
        if copy is None and is_copy(kids):
            copy = d
            copies.append(d)
        stack += [(e.path, kids, copy) for e in listing
                  if e.name != ".git" and not e.name.endswith((*BUNDLES, ".xcresult"))
                  and e.is_dir(follow_symlinks=False) and not inside(e.path, PRIVATE)]
    return builds, copies


def temp_tops():
    """The folders to walk, only this user's: those right below each root, and one by one the sessions' in Claude's."""
    found, roots = [], temp_roots()
    for root in roots:
        level = [Path(e.path) for e in entries(root) if e.is_dir(follow_symlinks=False)]
        for d in level:
            subs = subdirs(d) if CLAUDE_TMP.fullmatch(d.name) else [d]
            found += [x for s in subs for x in (subdirs(s) if s != d and (s.name == "s" or s.name.startswith("-")) else [s])]
    # Apple's own, and the compiler's macro sources: no build there
    return [str(d) for d in found if d not in roots and not d.name.startswith(("com.apple.", "swift-generated-sources"))
            and own(d) and not kept(d)]


def folder_facts(p, skip=()):
    """(bytes, when a file in it was last written, a result or a KEEP file in it) of folder p, `skip` left out, in one
    pass. The folders' own times are left out: deleting a build in a copy changes them. Time now when it cannot be read:
    treat as in use."""
    print_times = ["stat", "-f", "%m %c %b"] if sys.platform == "darwin" else ["stat", "-c", "%Y %Z %b"]
    prune = [a for q in skip for a in ("-path", str(q), "-prune", "-o")]
    try:
        r = subprocess.run(["find", str(p), *prune, "(", "-name", "*.xcresult", "-o", "-name", KEEP, ")", "-prune", "-print",
                            "-o", "!", "-type", "d", "-exec", *print_times, "{}", "+"], capture_output=True, text=True, errors="replace", timeout=900)
    except (OSError, subprocess.TimeoutExpired):
        return 0, time.time(), None
    size, last, found = 0, 0, None
    for ln in r.stdout.splitlines():
        if ln.startswith("/"):
            found = found or ln
            continue
        try:
            m, c, blocks = map(int, ln.split())
        except ValueError:
            continue
        size, last = size + blocks * 512, max(last, m, c if "c" in WRITTEN else 0)
    return size, last or time.time(), found


def edited(d, skip=()):
    """What deleting a copy with no .git would lose, as far as dates tell: the files written after the copy was made.
    Copies keep the dates of the original, so with many of them the dates tell nothing."""
    prune = [a for q in skip for a in ("-path", q, "-prune", "-o")]
    prune += [a for n in sorted(BUILD_DIRS | {".build"}) for a in ("-name", n, "-prune", "-o")]
    try:
        r = subprocess.run(["find", str(d), *prune, "-type", "f", "-newermB", str(d), "-print"], capture_output=True,
                           text=True, errors="replace", timeout=300)
    except (OSError, subprocess.TimeoutExpired):
        r = None
    files = sorted(os.path.relpath(f, d) for f in r.stdout.splitlines()) if r and not r.returncode else None
    if files is None or len(files) > 50:
        return "it has no .git, and nothing tells which files were changed after the copy"
    if not files:
        return "it has no .git, but no file in it was written after the copy"
    return (f"it has no .git, and it would lose {len(files)} files written after the copy: " + ", ".join(files[:3])
            + (" …" if len(files) > 3 else ""))


def copy_loss(d, skip=()):
    """What deleting the repo copy d would lose, in words; `skip`: the builds in it that have a row of their own."""
    if not (d / ".git").exists():
        return edited(d, skip)
    gitdir = git(d, "rev-parse", "--absolute-git-dir")
    s = repo_state(d) if gitdir else None
    if s is None:
        return "git does not answer there: nothing tells what is saved elsewhere"
    lost = [b for b in s["blockers"] if not b.startswith("remote on this disk")]
    lost += [f"the worktree {short(w)} depends on it" for w in s["linked"][:3]]
    extras = ignored_extras(d)
    if extras:
        lost.append("ignored files no build brings back: " + ", ".join(extras[:4]) + (" …" if len(extras) > 4 else ""))
    if s["worktree"] and not own_worktree(d, gitdir):
        lost.append("its .git is another checkout's")
    return "it would lose: " + ", ".join(lost) if lost else "git has everything elsewhere"


def own_worktree(d, gitdir):
    """Whether linked worktree d is the one its gitdir belongs to: a plain copy of a worktree points at the original."""
    try:
        return os.path.realpath((Path(gitdir) / "gitdir").read_text().strip()) == os.path.realpath(d / ".git")
    except OSError:
        return False


def tracked_in(copy, paths):
    """The ones of `paths` in a repo copy that hold a file git tracks; all of them when git cannot tell."""
    if not copy or not os.path.lexists(os.path.join(copy, ".git")):
        return set()
    out = git(copy, "ls-files", "-z", "--", *(os.path.relpath(p, copy) for p in paths))
    if out is None:
        return set(paths)
    return {p for p in paths if any(inside(os.path.join(copy, f), [p]) for f in out.split("\0") if f)}


def temp_items(hours, cwd="/"):
    """(rows, note on what is not offered) for the temp folders: per folder below them, the builds and dependency folders
    where no file was written for `hours` and that no process uses, and by number only each repo copy, with what would
    be lost. Sources, logs, patches and test results are never in a row of builds."""
    cutoff = time.time() - hours * 3600
    with ThreadPoolExecutor(8) as pool:
        walks = list(pool.map(walk_temp, temp_tops()))
        copies = [Path(c) for _, found in walks for c in found]
        builds = [(d, kind, copy, build_parts(d, kind, kids)) for found, _ in walks for d, kind, kids, copy in found
                  if plain(d) and not kept(d) and not inside(cwd, [d])]
        blob = processes()
        if blob is None:
            blob = ""
            print("· running processes not readable here: clean checks them before each delete", file=sys.stderr)

        def idle(paths, skip=lambda q: ()):
            """{path: its folder_facts} for the ones nothing uses and no file was written in; how many are not."""
            paths = [str(p) for p in paths]
            busy = {q for q in paths if used_by(q, blob)}
            fresh = {q for q, t in zip(paths, pool.map(lambda q: q not in busy and written_since(q, cutoff), paths)) if t}
            rest = [q for q in paths if q not in busy | fresh]
            facts = dict(zip(rest, pool.map(lambda q: folder_facts(q, skip(q)), rest)))
            return {q: f for q, f in facts.items() if f[1] <= cutoff}, len(busy), len(fresh)

        facts, busy, fresh = idle(q for *_, parts in builds for q in parts)
        groups = {}
        for d, kind, copy, parts in builds:
            tracked_here = tracked_in(copy, parts)
            for q in parts:
                if q in facts and q not in tracked_here and not facts[q][2] and not kept(q):
                    group = groups.setdefault(str(temp_owner(q)[0]), ([], {}))
                    group[0].append(q)
                    group[1][kind] = None
        items = []
        for owner, (go, kinds) in groups.items():
            worker = hold(owner, blob, ())
            folder = os.path.commonpath([q if plain(q) and os.path.isdir(q) else os.path.dirname(q) for q in go])
            items.append({"cat": "temp", "path": folder, "kind": "dirs", "paths": go, "hours": hours,
                          "measure": [], "size": sum(facts[q][0] for q in go), "auto": not worker,
                          "reason": f"{', '.join(kinds)} · {len(go)} folders · left by {temp_owner(go[0])[1]} · last used "
                                    + ago(max(facts[q][1] for q in go))
                                    + (f" · ⚠ only by number: {worker}, somewhere in {short(owner)}" if worker else "")})
        apart = [q for i in items for q in i["paths"]]
        found, _, _ = idle((c for c in copies if plain(c) and not kept(c) and not inside(cwd, [c])),
                           lambda c: [q for q in apart if inside(q, [c])])
        found = {c: f for c, f in found.items() if f[0] >= MIN_SIZE}
        for c, loss in zip(found, pool.map(lambda c: copy_loss(Path(c), [q for q in apart if inside(q, [c])]), found)):
            items.append({"cat": "temp", "path": c, "kind": "dir", "copy": True, "size": found[c][0], "hours": hours,
                          "measure": [], "auto": False, "loss": loss, "apart": [q for q in apart if inside(q, [c])],
                          "reason": f"⚠ only by number: a whole copy of a repo, {loss} · left by {temp_owner(c)[1]} · "
                                    f"last used {ago(found[c][1])}"})
    skipped = [f"{n} {what}" for n, what in ((fresh, f"written in the last {hours} h"), (busy, "in use")) if n]
    return items, f"build folders not offered: {', '.join(skipped)}" if skipped else ""


# ---------------------------------------------------------------- running processes and claims

_PROCESSES = None
CALLERS = set()  # pids whose hold on or claim of a checkout does not count: build-output's own callers
CWD_ONLY = "(server's cwd)"  # marks the line of a server that is in a folder only because it was started there


def process_lines(files, ps):
    """The open paths and the command lines of the running processes, one per line with the command that has them, from
    the output of `lsof -Fpcfn` and `ps -o pid=,ppid=,uid=,command=`. None when lsof saw too little to tell: fewer than
    half of this user's processes (a sandbox hides the others without an error)."""
    table = {}
    for ln in ps.splitlines():
        row = ln.split(None, 3)
        if len(row) == 4 and row[0].isdigit():
            table[row[0]] = row[1:]
    lines, seen, pid, command, fd = [], set(), "", "", ""
    for ln in files.splitlines():
        kind, value = ln[:1], ln[1:]
        if kind == "p":
            pid = value
            seen.add(pid)
        elif kind == "c":
            command = value
        elif kind == "f":
            fd = value
        elif kind == "n" and value.startswith("/") and command not in SPOTLIGHT and pid not in CALLERS:
            parent, _, args = table.get(pid, ("", "", ""))
            # adb's server outlives the script that started it and keeps its cwd: nobody works there through it. Its
            # client commands (logcat, install) are someone's test and count.
            idle = (fd == "cwd" and parent == "1" and os.path.basename(args.split(" ")[0]) == "adb"
                    and " fork-server server" in args)
            lines.append(f"{CWD_ONLY if idle else ''}{command}[{pid}] {value}")
    mine = {p for p, row in table.items() if row[1] == str(os.getuid())}
    if not mine or 2 * len(mine & seen) < len(mine):
        return None
    return "\n".join(lines + [f"{os.path.basename(args.split(' ')[0])}[{p}] {args}" for p, (_, _, args) in table.items()
                              if p not in CALLERS])


def processes(fresh=False):
    """Every path a running process has open (cwd included) and every command line; None when lsof or ps cannot
    run (the Claude Code sandbox refuses ps). Kept for 20 s unless `fresh`: lsof takes half a second or more."""
    global _PROCESSES
    if _PROCESSES and time.time() - _PROCESSES[0] < 20 and not fresh:
        return _PROCESSES[1]
    try:
        # -nP: without it lsof looks up the name of every network address, ten seconds of it
        # and in launchd's C locale it escapes accented letters, so their paths would match nothing
        files = subprocess.run(["lsof", "-nP", "-w", "-Fpcfn"], capture_output=True, text=True, encoding="utf-8",
                               errors="replace", env={**os.environ, "LC_ALL": "en_US.UTF-8"}, timeout=120).stdout
        ps = subprocess.run(["ps", "-axww", "-o", "pid=,ppid=,uid=,command="], capture_output=True, text=True,
                            errors="replace", timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    blob = process_lines(files, ps.stdout) if not ps.returncode else None
    if blob is None:
        return None
    _PROCESSES = (time.time(), blob)
    return blob


def used_by(d, blob, builds=False):
    """The first line of `blob` that shows folder d in use, or None. With `builds`, when only d's build folders are to
    go, a server's cwd in d counts only inside one of them."""
    # /private/tmp and /private/var are also written /tmp and /var; the end of the name ends the match, whatever
    # follows (a quote, a colon), but app-1 is not app-10
    path = re.sub(r"^/private(?=/(?:tmp|var)/)", "", str(d))
    names = pool_build_dirs(d) if builds else ()
    for m in re.finditer(re.escape(path) + r"(?![\w.@+-])", blob):
        start = blob.rfind("\n", 0, m.start()) + 1
        end = blob.find("\n", m.end())
        line = blob[start:end if end >= 0 else len(blob)]
        if builds and line.startswith(CWD_ONLY) and not any(p in names for p in blob[m.end():start + len(line)].split(os.sep)):
            continue
        return line
    return None


def alive(pid):
    try:
        os.kill(int(pid), 0)
    except PermissionError:
        return True
    except (TypeError, ValueError, OSError):
        return False
    return True


def slots_in(spec):
    """[(key, entry)] of the slots file of a pool whose "claims" is {"file", "entries", "folder", "repos"}: the object at
    the dotted path `entries`, where an entry that is listed is a live one. None when the file is there but its shape or
    content is not what the spec says."""
    try:
        node = json.loads(expand(spec["file"]).read_text())
    except FileNotFoundError:
        return []
    except (OSError, ValueError, KeyError, TypeError):
        return None
    for part in [p for p in str(spec.get("entries", "")).split(".") if p]:
        node = node.get(part) if isinstance(node, dict) else None
    if not isinstance(node, dict) or not all(isinstance(e, dict) for e in node.values()):
        return None
    return list(node.items())


def slot_entries(root, spec, slots):
    """(folder under root, its entry) for each folder that the entries of a slots file name: each one reserves `folder`
    filled in with its key as {id} and, for each name in its list `repos`, as {repo}. None when which folders they
    reserve is unknown."""
    if slots is None or (slots and "folder" not in spec):
        return None
    repos_key, found = spec.get("repos"), []
    for key, entry in slots:
        names = entry.get(repos_key) if repos_key else [""]
        if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
            return None
        for name in names:
            try:
                folder = str(spec["folder"]).format(id=key, repo=name)
            except (KeyError, IndexError, ValueError):
                return None
            if folder not in ("", ".", "..") and os.sep not in folder:
                found.append((str(root / folder), entry))
    return found


def session_conf(spec):
    """(field, folders) of the spec's "sessions", or None when it is not what it should be."""
    conf = spec["sessions"] if isinstance(spec["sessions"], dict) else {}
    field, folders = conf.get("field"), conf.get("folders")
    good = isinstance(field, str) and isinstance(folders, list) and folders and all(isinstance(f, str) for f in folders)
    return (field, folders) if good else None


def open_sessions(folders):
    """[(session id, pid, its start)] of the agent sessions that are open: each one keeps a *.json file with its "pid",
    "procStart" and "sessionId" in one of `folders`, and its process runs. A folder that does not exist counts for
    nothing; None when a folder or a file cannot be read or looks different: which sessions are open is then unknown."""
    found = []
    for folder in map(expand, folders):
        try:
            files = [folder / n for n in os.listdir(folder) if n.endswith(".json")]
        except FileNotFoundError:
            continue
        except OSError:
            return None
        for f in files:
            try:
                s = json.loads(f.read_text())
            except FileNotFoundError:  # that session just ended
                continue
            except (OSError, ValueError):
                return None
            pid, sid, start = map(s.get, ("pid", "sessionId", "procStart")) if isinstance(s, dict) else (None,) * 3
            if type(pid) is not int or pid < 1 or not isinstance(sid, str) or not isinstance(start, (str, type(None))):
                return None
            if alive(pid):
                found.append((sid, pid, start and " ".join(start.split())))
    return found


def process_start(pid):
    """When process pid started, written like a session file's "procStart", or None when ps does not say."""
    try:
        said = subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True, timeout=20,
                              env={**os.environ, "TZ": "UTC", "LC_ALL": "C"}).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    return " ".join(said.split()) or None


def read_tabs():
    """{slots file: {session id: [pid, its start]}}: the process each session a slot names was last seen in. A tab whose
    conversation is cleared stays the same process and shows a new session id: only this tells it is still open. None
    when the file is there but broken."""
    try:
        tabs = json.loads(TABS.read_text())
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        return None

    def good(seen):
        return isinstance(seen, dict) and all(
            isinstance(r, list) and len(r) == 2 and type(r[0]) is int and r[0] > 0 and isinstance(r[1], (str, type(None)))
            for r in seen.values())
    return tabs if isinstance(tabs, dict) and all(map(good, tabs.values())) else None


def open_tabs(seen, named, live):
    """`seen` brought up to date: {session id: [pid, its start]} for each session in `named`, the ones the slots name,
    that is `live` or was seen in a process that still runs. One that now shows the session of another slot has moved on
    to that slot, and holds this one no more."""
    def still(sid, pid, start):
        shows = {s for s, *at in live if at == [pid, start]}
        if shows:
            return sid in shows or not shows & named
        return alive(pid) and (start is None or process_start(pid) in (None, start))
    return {**{sid: at for sid, at in seen.items() if sid in named and still(sid, *at)},
            **{sid: at for sid, *at in live if sid in named}}


def session_ids(slots, field):
    return {e[field] for _, e in slots if isinstance(e.get(field), str)}


def remember_tabs(write=True):
    """Bring the memory of the tabs up to date before anything is decided. A broken one is written again, and in this run
    every slot that waits keeps its build: the line that says so, or None."""
    global TABS_LOST
    known = read_tabs()
    TABS_LOST, tabs = known is None, dict(known or {})
    for spec in [p["claims"] for p in CFG.get("pools", []) if isinstance(p.get("claims"), dict)]:
        conf, slots = session_conf(spec) if "sessions" in spec else None, slots_in(spec)
        live = open_sessions(conf[1]) if conf and slots else None
        if live is not None:
            file = str(expand(spec["file"]))
            tabs[file] = open_tabs(tabs.get(file, {}), session_ids(slots, conf[0]), live)
    if write and tabs != known:
        fresh = TABS.with_suffix(".new")
        try:
            TABS.parent.mkdir(parents=True, exist_ok=True)
            fresh.write_text(json.dumps(tabs))
            os.replace(fresh, TABS)
        except OSError as e:
            return f"cannot write {short(TABS)} ({e.strerror}): a tab cleared from now on is not known as open"
    return (f"{short(TABS)}, which tells the tabs still open, was broken: this run keeps the build of every slot that "
            "waits and names a session") if TABS_LOST else None


def session_check(spec, slots):
    """entry -> why its session still reserves a slot that only waits, or None, as the spec's "sessions" says."""
    unsure = "cannot tell whether its session is open"
    if "sessions" not in spec:
        return lambda entry: None
    conf = session_conf(spec)
    if not conf:
        return lambda entry: unsure
    live, known = open_sessions(conf[1]), read_tabs()
    lost = TABS_LOST or known is None
    seen = (known or {}).get(str(expand(spec["file"])), {})
    tabs = {} if live is None else open_tabs(seen, session_ids(slots, conf[0]), live)

    def why(entry):
        sid = entry.get(conf[0])
        if sid is None:
            return None
        if live is None or not isinstance(sid, str):
            return unsure
        return ("its session is open" if any(sid == s for s, *_ in live) else "its tab is still open" if sid in tabs else
                "cannot tell whether its tab is still open" if lost else None)
    return why


def slot_claims(root, spec, builds=False):
    """{folder: why} for the ones a slots file reserves, or None when it cannot tell. With `builds` the ones of an entry
    in one of the spec's "waiting_phases" are left out, unless its session or its tab is open: that slot only waits, and
    its build output may go."""
    slots = slots_in(spec)
    found = slot_entries(root, spec, slots)
    if found is None:
        return None
    waiting = spec.get("waiting_phases") if builds else None
    if not isinstance(waiting, list) or not all(isinstance(w, str) for w in waiting):
        waiting = []
    session, reserved = session_check(spec, slots) if waiting else None, {}
    for folder, entry in found:
        phase = entry.get("phase")
        why = session(entry) if phase in waiting else "a session claimed it"
        if why:
            reserved[folder] = why + (f" (phase {phase})" if phase else "")
    return reserved


def slot_phase(d):
    """The phase of the slot that reserves folder d, or None."""
    for pool in CFG.get("pools", []):
        if isinstance(pool.get("claims"), dict):
            for folder, entry in slot_entries(expand(pool["root"]), pool["claims"], slots_in(pool["claims"])) or []:
                if folder == str(d):
                    return entry.get("phase")
    return None


def claimed(builds=False):
    """{checkout: why} for the ones a live claim in a pool's claims reserves: a session works there. None when a claims
    file is there but cannot be read: which checkouts it reserves is then unknown. `builds`: see slot_claims."""
    live = {}
    for pool in CFG.get("pools", []):
        spec, root = pool.get("claims"), expand(pool["root"])
        if isinstance(spec, dict):
            reserved = slot_claims(root, spec, builds)
            if reserved is None:
                return None
            live |= reserved
            continue
        claims = root / spec if spec else None
        if not claims:
            continue
        try:
            data = json.loads(claims.read_text())
        except FileNotFoundError:
            continue
        except (OSError, ValueError):
            return None
        if not isinstance(data, dict):
            return None
        live |= {p: "a session claimed it" for p, c in data.items()
                 if isinstance(c, dict) and alive(c.get("pid")) and str(c.get("pid")) not in CALLERS}
    return live


def hold(d, blob, live, builds=False):
    """Why folder d is taken, given the processes and the claimed folders, or None."""
    if str(d) in live:
        return live[str(d)]
    line = used_by(d, blob, builds)
    who = re.match(r"(?:\(.*?\))?(.*?\[\d+\]) ", line + " ") if line else None
    return "a running process uses it" + (f" ({who.group(1)})" if who else "") if line else None


def held(dirs, fresh=False, builds=False):
    """{folder: why} for the ones a running process holds (an open file, its cwd, or its command line: a build, a
    daemon, an agent started inside) or a live claim reserves; None when the processes or a claims file cannot be read.
    `builds`: only their build output is to go, so a slot that waits and a server's cwd do not count."""
    blob, live = processes(fresh), claimed(builds)
    if blob is None or live is None:
        return None
    return {str(d): why for d in dirs for why in [hold(d, blob, live, builds)] if why}


def busy_now(p, fresh=False, builds=False):
    h = held([p], fresh, builds)
    if h is None:
        return ("cannot read the running processes (run it outside the sandbox)" if processes() is None
                else "cannot read a pool's claims file")
    return h.get(str(p))


# ---------------------------------------------------------------- scan

def local_snapshots():
    out = run(["tmutil", "listlocalsnapshots", "/"], timeout=20)
    # only Time Machine snapshots pin deleted user files; com.apple.os.update-* live on the system volume
    return sum(1 for ln in (out or "").splitlines() if "com.apple.TimeMachine" in ln)


def read_run(state):
    try:
        s = json.loads(state.read_text())
    except (OSError, ValueError):
        return {}
    return s if isinstance(s, dict) else {}


def last_run():
    s = read_run(STATE)
    return f"{ago(s['at'])} (freed {human(s['freed'])})" if s else "never"


def last_unattended():
    s = read_run(NIGHTLY)
    today = sum(freed for at, freed in s.get("runs", [[s["at"], s["freed"]]]) if idle_days(at) < 1) if s else 0
    return f"{ago(s['at'])} (freed {human(today)} in the last 24 h)" if s else "never"


def record_run(state, freed, **more):
    try:
        state.parent.mkdir(parents=True, exist_ok=True)
        state.write_text(json.dumps({"at": time.time(), "freed": freed, **more}))
    except OSError:
        pass


def number(items):
    """Sizes filled in, small ones dropped, ids assigned section by section, biggest first."""
    sizes = measure(p for i in items if "size" not in i for p in i["measure"])
    for i in items:
        i.setdefault("size", sum(sizes.get(p, 0) for p in i["measure"]))
    items = [i for i in items if i["size"] >= i.get("min", MIN_SIZE)]
    ordered = [i for cat, _ in SECTIONS for i in sorted((x for x in items if x["cat"] == cat), key=lambda x: -x["size"])]
    return [{"id": n, **i} for n, i in enumerate(ordered, 1)]


def save_plan(path, items, args):
    Path(path).write_text(json.dumps({"created": time.time(), "config": str(CONFIG_PATH) if CONFIG_PATH else None,
                                      "args": vars(args), "items": items}, indent=1))


def scan(args):
    roots = scan_roots(args.roots)
    cwd = os.path.realpath(os.getcwd())
    side = ThreadPoolExecutor(1)  # the walk of the temp folders is long: it goes on next to everything else
    left_in_temp = side.submit(temp_items, args.temp_hours, cwd)
    step("recordings")
    recordings, protected = recording_items(args)

    pool_dirs = pool_checkouts()
    states, in_use, waiting, repos, kept_dirs = {}, {}, {}, [], []
    if pool_dirs:
        step("pool checkouts")
        with ThreadPoolExecutor(8) as pool:
            states = dict(zip(pool_dirs, pool.map(repo_state, pool_dirs)))
        in_use, waiting = held(pool_dirs), held(pool_dirs, builds=True)
        if in_use is None or waiting is None:
            print("· running processes or a claims file not readable here: clean checks them before each delete",
                  file=sys.stderr)
            in_use, waiting = {}, {}
        repos, kept_dirs = pool_items(states, in_use, args.pool_days, cwd)
    # only what --all-safe really deletes: a ⚠ checkout stays, so its build output is still offered
    doomed = [r["path"] for r in repos if r["auto"]]
    when = "today" if args.checkout_days == 1 else f"for {args.checkout_days} days"
    builds = pool_builds(states, doomed, cwd, midnight(args.checkout_days - 1), midnight(args.dirty_checkout_days - 1),
                         f"clean, not touched {when}",
                         f"uncommitted changes (they stay), not touched for {args.dirty_checkout_days} days", waiting)

    step("git checkouts under " + ", ".join(short(r) for r in roots))
    in_pool = {str(d) for d in pool_dirs}
    checkouts = [c for c in find_checkouts(roots) if str(c) not in in_pool]
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda r: checkout_item(r, args.days, cwd), checkouts))
    items = [*recordings, *repos, *builds, *(r for r in results if isinstance(r, dict))]
    active = sum(1 for r in results if r == "active")

    step("device-test source copies")
    began = time.time()
    sources = archive_items(roots, args.archive_days, cwd=cwd)
    print(f"· {len(sources)} source copies found in {time.time() - began:.1f} s", file=sys.stderr)
    items += sources
    step("Xcode, Gradle, devices, package managers, caches")
    gradle_from = [c for c in [*checkouts, *pool_dirs] if str(c) not in doomed]
    items += [*xcode_items(args.derived_days, doomed, in_use), *gradle_items(gradle_from, args.days),
              *signed_app_items(doomed, args.days, pool_dirs), *db_copies(), *package_items(),
              *cache_items(args.cache_hours), *ide_items(args.days), *look_items({r["path"] for r in recordings})]
    step("temp folders")
    in_temp, temp_note = left_in_temp.result()
    side.shutdown()
    items += in_temp
    step("measuring (a minute or two)")
    items = number(items)
    nongit = [d for d, s in states.items() if s is None]
    info_dirs = [p for p in [*(HOME / p for p in INFO), *measured()] if p.is_dir() and not inside(p, PRIVATE)]
    sizes = measure([*info_dirs, *nongit, *(d for d, _ in kept_dirs)])
    save_plan(args.plan, items, args)

    total, free = disk()
    nightly_note = f" · last unattended run: {last_unattended()}" if NIGHTLY.is_file() else ""
    print(f"disk-cleanup · {time.strftime('%Y-%m-%d')} · {human(free)} free of {human(total)}"
          f" · last cleanup: {last_run()}{nightly_note}")
    if CONFIG_PATH:
        print(f"config: {short(CONFIG_PATH)}")
    snaps = local_snapshots()
    if snaps:
        print(f"⚠ {snaps} Time Machine local snapshots: deleted files free their space only when those expire")
    print(f"{len(checkouts)} checkouts scanned, {active} in use (touched in the last {args.days} days) left alone")
    configured = {"checkouts": bool(pool_dirs), "sources": False, "temp": bool(temp_note), "ide": False,
                  "devices": bool(signed_apps_root() or db_copy_dirs())}
    for cat, title in SECTIONS:
        rows = [i for i in items if i["cat"] == cat]
        if not configured.get(cat, True) and not rows:
            continue
        print(f"\n{title.format(**vars(args), when=when)} — {len(rows)} items, {human(sum(i['size'] for i in rows))}")
        for i in rows:
            print(f"  [{i['id']:>3}] {human(i['size']):>9}  {short(i['path'])} — {i['reason']}")
        if cat == "temp" and rows:
            print("  builds and repo copies do not belong in a temp folder: each row says who left it there")
        if cat == "temp" and temp_note:
            print(f"  {temp_note}")
        if cat == "recordings" and protected:
            print(f"  protected by {KEEP} ({len(protected)}): " + ", ".join(short(f) for f in protected[:3])
                  + (f" (+{len(protected) - 3})" if len(protected) > 3 else ""))
        if cat == "checkouts" and kept_dirs:
            print(f"  kept ({len(kept_dirs)}, {human(sum(sizes.get(str(d), 0) for d, _ in kept_dirs))}):")
            for d, why in sorted(kept_dirs, key=lambda k: -sizes.get(str(k[0]), 0)):
                print(f"        {human(sizes.get(str(d), 0)):>9}  {short(d)} — {why}")
    heavy = sorted(((str(p), sizes.get(str(p), 0), "") for p in info_dirs), key=lambda x: -x[1])
    heavy += [(str(p), sizes.get(str(p), 0), " · not git, in a pool") for p in nongit]
    heavy = [h for h in heavy if h[1] >= BIG]
    if heavy:
        print("\nINFO · other heavy folders, measured only")
        for p, n, note in heavy:
            print(f"        {human(n):>9}  {short(p)}{note}")
    safe = [i for i in items if i["auto"]]
    print(f"\n--all-safe frees ~{human(sum(i['size'] for i in safe))} ({len(safe)} items)")
    print(f"plan: {args.plan}")


# ---------------------------------------------------------------- clean

def fenced(item):
    """Each category deletes only inside its own fence, whatever the plan file says."""
    p, cat, kind = item["path"], item["cat"], item["kind"]
    if kind == "cmd":
        return item.get("tool") in ALLOWED_COMMANDS.get(cat, ())
    path = Path(p)
    parent = path.parent
    if cat == "recordings" and user_temp() and parent == user_temp():
        return (kind == "file" and bool(KAP_RAW.match(path.name))
                or kind == "dir" and bool(KAP_DIR.match(path.name)) and bool(kap_export_files(path)))
    if cat == "temp":
        ok = strictly_inside(p, temp_roots()) and not inside(p, PRIVATE) and own(p)
        return ok and (kind == "dir" and is_copy(names_in(p)) if item.get("copy") else
                       kind == "dirs" and bool(item["paths"]) and all(inside(q, [p]) and temp_part(q) for q in item["paths"]))
    if not strictly_inside(p, [HOME]) or inside(p, PRIVATE):
        return False
    if cat == "recordings":
        vids = video_dirs()
        skipped = [v / s for v, skip in vids for s in skip]
        return kind == "file" and not strictly_inside(p, skipped) and (
            is_kapture(path.name) and strictly_inside(p, recording_roots())
            or is_recording(path.name) and strictly_inside(p, [MOVIES, *(v for v, _ in vids)]))
    if cat == "checkouts":
        return kind == "dir" and path in pool_checkouts(whole_only=True)
    if cat == "checkout-build":
        names = pool_build_dirs(path)
        return (kind == "dirs" and (path / ".git").exists() and bool(item["paths"])
                and all(strictly_inside(q, [p]) and Path(q).name in names for q in item["paths"]))
    if cat == "sources":
        home = next((r for r in archive_roots(scan_roots(ROOTS_SPEC)) if inside(path, [r])), None)
        return (kind == "dir" and home is not None and source_archive(path) is not None
                and not any((q / ".git").exists() for q in [path, *path.parents] if inside(q, [home])))
    if cat == "xcode":
        return kind == "dir" and (parent == DERIVED or parent.parent == XCODE and parent.name.endswith("DeviceSupport"))
    if cat == "gradle":
        return kind == "dir" and (parent == GRADLE / "wrapper/dists" and path.name.startswith("gradle-")
                                  or parent in (GRADLE / "caches", GRADLE / "daemon") and path.name[:1].isdigit()
                                  or path == GRADLE / "caches/build-cache-1")
    if cat == "devices":
        return kind == "dir" and (parent == signed_apps_root() or parent in db_copy_dirs())
    if cat == "cache":
        return parent == CACHES and path in set(cache_entries())
    if cat == "ide":
        return kind == "dir" and parent in IDE_PARENTS and bool(IDE_VERSION.match(path.name))
    if cat == "look":
        return (parent in LOOSE or parent == DOCUMENTS and kind == "file"
                or path.suffix == ".xcarchive" and parent.parent == ARCHIVES)
    return False


def recheck(item):
    """Why this item must not be deleted now, or None."""
    p = Path(item["path"])
    if item["cat"] == "temp" and not os.path.lexists(p):
        return "gone already"
    if not fenced(item):
        return "outside its category's fence"
    if item["kind"] == "cmd":
        return None if shutil.which(COMMANDS[item["tool"]][0]) else "command not found"
    if not os.path.lexists(p):
        return "gone already"
    if not plain(p):
        return "the path contains a symlink"
    if kept(p):
        return f"protected by {KEEP}"
    inner = [q for q in (item["paths"] if item["kind"] == "dirs" else [str(p)]) if keep_below(q)]
    if inner:
        return f"a {KEEP} file inside {short(inner[0])}"
    if item["kind"] == "file" and not p.is_file() or item["kind"] in ("dir", "dirs") and not p.is_dir():
        return "changed type after the scan"
    if "mtime" in item and abs(mtime(p) - item["mtime"]) > 1:
        return "modified after the scan"
    if item["cat"] == "recordings":
        return busy_now(p) if p.parent == user_temp() else None  # Kap's editor may still have it open
    if item["cat"] == "cache":
        t = touched_since(p, time.time() - item["hours"] * 3600)
        return f"used recently ({short(t)})" if t else None
    if item["cat"] == "sources":
        if inside(os.path.realpath(os.getcwd()), [p]):
            return "the folder this session runs in"
        t = touched_since(p, time.time() - item["days"] * DAY)
        return f"touched recently ({short(t)})" if t else busy_now(p, fresh=True)
    if item["cat"] == "temp":
        return recheck_temp(item, p)
    if item["cat"] == "ide":
        if not ide_stale(p.name, installed_ides()):
            return "its version is installed, or no install of that product is found"
        t = touched_since(p, time.time() - item["days"] * DAY)
        return f"touched recently ({short(t)})" if t else busy_now(p, fresh=True)
    if "last_access" in item:
        ws, last = derived_info(p)
        if last > item["last_access"] + 1:
            return "used by Xcode after the scan"
        if item.get("orphan") and Path(ws).exists():
            return "its project is back"
        t = written_since(p, item["since"]) if "since" in item else None
        if t:
            return f"written {ago(max(mtime(t), item['since']))} ({short(t)})"
    if item["cat"] in ("xcode", "gradle", "devices"):  # a build, a Gradle daemon or a test running from it
        return busy_now(p) or (busy_now(item["checkout"], builds=True) if item.get("checkout") else None)
    if item["cat"] == "checkout-build":
        pool = item.get("pool")
        if pool and not item.get("dirty_ok"):
            s = repo_state(p)
            if s is None or not s["status_ok"]:
                return "git does not answer"
            if s["dirty"]:
                return "the checkout has uncommitted changes now"
        used = used_checkout(p, item["since"])
        if used:
            return used
        item["paths"] = deletable_outputs(item)
        if not item["paths"]:
            return "nothing left to delete"
        t = next((t for q in item["paths"] for t in [written_since(q, item["built_since"])] if t),
                 None) if "built_since" in item else None
        if t:
            return f"built in the last {(time.time() - item['built_since']) / 3600:.0f} h ({short(t)})"
        return busy_now(p, fresh=True, builds=bool(pool))
    if item["cat"] == "checkouts":
        if inside(os.path.realpath(os.getcwd()), [p]):
            return "the folder this session runs in"
        s = repo_state(p)
        if s is None:
            return "no longer a git checkout"
        if s["blockers"]:
            return ", ".join(s["blockers"])
        if s["worktree"] != item["repo"]["worktree"]:
            return "no longer a worktree" if item["repo"]["worktree"] else "now a worktree"
        if idle_days(s["last"]) < item["days"]:
            return "touched after the scan"
        if s["linked"]:
            return "still has worktrees: " + ", ".join(Path(w).name for w in s["linked"])
        t = worked_since(p, time.time() - item["days"] * DAY)
        if t:
            return f"touched recently ({short(t)})"
        new = set(ignored_extras(p)) - set(item["repo"]["extras"])
        if new:
            return "new ignored files no build brings back: " + ", ".join(sorted(new)[:4])
        return busy_now(p, fresh=True)  # a pool checkout a session just claimed is clean and idle, and must stay
    return None


def used_checkout(p, since):
    if repo_last(p) >= since:
        return "the checkout was used after the scan"
    t = worked_since(p, since)
    return f"touched recently ({short(t)})" if t else None


def temp_busy(item):
    """Who uses what a temp row deletes, or None: its paths, not the rest of the folder they are in."""
    busy = held([item["path"]] if item.get("copy") else item["paths"], fresh=True)
    return busy_now(item["path"]) if busy is None else next(iter(busy.values()), None)


def recheck_temp(item, p):
    """The same questions as temp_items, asked again."""
    if inside(os.path.realpath(os.getcwd()), [p]):
        return "the folder this session runs in"
    paths = [item["path"]] if item.get("copy") else item["paths"]
    bad = next((q for q in paths if not (plain(q) or part_link(q) and not item.get("copy")) or kept(q)), None)
    if bad:
        return f"protected or behind a symlink ({short(bad)})"
    cutoff = time.time() - item["hours"] * 3600
    for q in paths:
        _, last, evidence = folder_facts(q)
        if last > cutoff:
            return f"written {ago(last)} ({short(q)})"
        if evidence and not item.get("copy"):
            return f"it holds {short(evidence)}"
    if item.get("copy") and copy_loss(p, item["apart"]) != item["loss"]:
        return "what it would lose changed after the scan"
    return temp_busy(item)


def remove(p):
    def force(func, path, _):
        parent = os.path.dirname(path)
        if parent != str(p) and not parent.startswith(str(p) + os.sep):
            return  # never change the permissions of a folder outside the one being deleted
        try:
            os.chmod(os.path.dirname(path), 0o700)
            func(path)
        except OSError:
            pass

    error = ""
    try:
        if os.path.isdir(p) and not os.path.islink(p):
            shutil.rmtree(p, onerror=force)
        else:
            os.remove(p)
    except OSError as e:
        error = str(e)
    return f"not deleted {error}".strip() if os.path.lexists(p) else None


# Something may start using these at any moment: they leave their place in one step, before the last look.
MOVED = ("checkout-build", "xcode", "gradle", "devices", "sources", "temp")


def set_aside(paths):
    """{path: its new place} after moving each folder to ASIDE, all at once for whoever looks for it: a build that starts
    now finds no output at all, never half of it. One that cannot be moved (another volume) stays where it is."""
    box, moved = ASIDE / f"{os.getpid()}-{time.time_ns()}", {}
    try:
        box.mkdir(parents=True)
    except OSError:
        return moved
    for n, p in enumerate(paths):
        try:
            os.rename(p, box / str(n))
            moved[str(p)] = box / str(n)
        except OSError:
            pass
    return moved


def started(item, moved):
    """Why an item just set aside must go back, or None: someone who came between the recheck and the move."""
    p, build = item["path"], item["cat"] == "checkout-build"
    why = temp_busy(item) if item["cat"] == "temp" else busy_now(p, fresh=True, builds=build and bool(item.get("pool")))
    if not why and item.get("checkout"):
        why = busy_now(item["checkout"], builds=True)
    if not why and build:
        why = used_checkout(p, item["since"])
    return why or next((w for q in moved.values() for w in [hold(q, processes() or "", ())] if w), None)


def delete(item):
    if item["kind"] == "cmd":
        try:
            r = subprocess.run(COMMANDS[item["tool"]], capture_output=True, text=True, timeout=900)
        except (OSError, subprocess.TimeoutExpired) as e:
            return str(e)
        return (r.stderr.strip() or "failed")[-300:] if r.returncode else None
    p = Path(item["path"])
    if item["cat"] == "checkouts" and (p / ".git").is_file():
        return remove_worktree(p)
    if item.get("copy") and (p / ".git").is_file() and own_worktree(p, git(p, "rev-parse", "--absolute-git-dir") or ""):
        return remove_worktree(p, "--force")  # its changes are what the user was told would go
    paths = item["paths"] if item["kind"] == "dirs" else [str(p)]
    moved = set_aside(paths) if item["cat"] in MOVED else {}
    why = started(item, moved) if item["cat"] in MOVED else None
    if why:
        for q, new in moved.items():
            if not os.path.lexists(q):  # else a build made it again already: that one stays
                os.rename(new, q)
    elif "size" not in item:
        item["size"] = sum(measure(moved.get(q, q) for q in paths).values())
    left = [f"{short(q)}: {err}" for q in ([] if why else paths) for err in [remove(moved.get(q, q))] if err]
    for box in {new.parent for new in moved.values()}:
        remove(box)
    return f"put back, {why}" if why else "; ".join(left[:3]) or None


def remove_worktree(p, *how):
    """A linked worktree goes with `git worktree remove`, then prune, so its repo forgets it too. Git refuses one
    with changes or untracked files, and nothing then deletes it another way."""
    common = git(p, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if common is None:
        return "git does not answer"
    main = main_of(common)
    try:
        r = subprocess.run(["git", "-C", main, "worktree", "remove", *how, str(p)], capture_output=True, text=True,
                           errors="replace", env=GIT_ENV, timeout=900)
    except (OSError, subprocess.TimeoutExpired) as e:
        return str(e)
    git(main, "worktree", "prune")
    if r.returncode:
        return (r.stderr.strip() or "git worktree remove failed")[-300:]
    return "not deleted" if os.path.lexists(p) else None


def order(item):
    repo = item.get("repo")
    if repo:
        return 2 if repo["worktree"] else 3  # worktrees before the main checkout that owns them
    return 4 if item["kind"] == "cmd" else 2 if item.get("copy") else 1  # the builds in a copy before the copy


_LOCK = None


def lock():
    """Whether this is the only cleanup running. The lock ends with the process, however it ends."""
    global _LOCK
    try:
        LOCK.parent.mkdir(parents=True, exist_ok=True)
        _LOCK = open(LOCK, "w")
    except OSError as e:
        sys.exit(f"cannot write {short(LOCK)} ({e.strerror}): run it outside the sandbox")
    try:
        fcntl.flock(_LOCK, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    if ASIDE.exists():
        remove(ASIDE)  # an earlier run was stopped between setting these aside and deleting them
    return True


def clean(args):
    try:
        plan = json.loads(Path(args.plan).read_text())
    except (OSError, ValueError) as e:
        sys.exit(f"cannot read the plan ({e}): scan again")
    if time.time() - plan["created"] > PLAN_TTL:
        sys.exit("the plan is older than 24 hours: scan again")
    configure(plan.get("config"), read_block(plan.get("config")))  # the fences of the config the scan used
    global ROOTS_SPEC
    ROOTS_SPEC = (plan.get("args") or {}).get("roots")
    items = plan["items"]
    if args.all_safe:
        chosen = [i for i in items if i["auto"]]
    elif args.cat:
        cats = set(args.cat.split(","))
        chosen = [i for i in items if i["cat"] in cats and i["auto"]]
    else:
        by_id = {i["id"]: i for i in items}
        wanted = parse_ids(args.ids)
        missing = [n for n in wanted if n not in by_id]
        if missing:
            sys.exit(f"not in the plan: {missing}")
        chosen = [by_id[n] for n in wanted]
    if not args.dry_run and not lock():
        sys.exit("another cleanup is running: try again in a few minutes")
    note = remember_tabs(write=not args.dry_run)
    if note:
        print(note)
    free_before, denied = disk()[1], False
    for item in sorted(chosen, key=order):
        label = f"[{item['id']}] {short(item['path'])}"
        why = recheck(item)
        if why:
            print(f"  – skipped {label}: {why}")
        elif args.dry_run:
            print(f"  · would delete {label} ({human(item['size'])})")
        else:
            err = delete(item)
            denied |= bool(err and "not permitted" in err)
            print(f"  ✗ {label}: {err}" if err else f"  ✓ {label} ({human(item['size'])})")
    if args.dry_run:
        return
    total, free = disk()
    freed = max(0, free - free_before)
    print(f"\nfreed {human(freed)} · now {human(free)} free of {human(total)}")
    if denied:
        print("'Operation not permitted': run clean outside the sandbox.")
    record_run(STATE, freed)


# ---------------------------------------------------------------- nightly

def run_item(item, dry_run, say=print):
    """Recheck, then delete (or say what would go). True when it went, or would have; else item["kept"] says why."""
    if item["cat"] == "checkouts":
        item["size"] = sum(measure([item["path"]]).values())  # git deletes it: nothing is left to measure on the way
    item["kept"] = recheck(item)
    if item["kept"]:
        return False
    if dry_run:
        item["size"] = sum(measure(item.get("paths", [item["path"]])).values())
        say(f"  · would delete {short(item['path'])} ({human(item['size'])}) — {item['reason']}")
        return True
    err = delete(item)
    if err and err.startswith("put back"):
        item["kept"] = err
    else:
        say(f"  ✗ {short(item['path'])}: {err}" if err else
            f"  ✓ {short(item['path'])} ({human(item.get('size', 0))}) — {item['reason']}")
    return not err


def reflog_time(gitdir):
    """When HEAD last moved, from the last line of its reflog; 0 without one."""
    try:
        with open(Path(gitdir) / "logs/HEAD", "rb") as f:
            f.seek(max(0, os.fstat(f.fileno()).st_size - 8192))
            return float(re.search(rb"> (\d+) [+-]\d{4}(\t|$)", f.read().splitlines()[-1]).group(1))
    except (OSError, IndexError, AttributeError):
        return 0.0


def idle_builds(dirs, args, cwd):
    """(items: the build output of pool checkouts to delete now, {folder: why} for every other checkout). The cheap
    questions come first: this runs every hour, and most hours nothing goes."""
    since, since_dirty = time.time() - args.idle_hours * 3600, midnight(args.dirty_checkout_days - 1)
    live = claimed(builds=True)
    if live is None:
        return [], {str(d): "cannot read a pool's claims file" for d in dirs}

    def look(d):
        if inside(cwd, [d]):
            return "the folder this run works in"
        if kept(d):
            return f"protected by {KEEP}"
        if str(d) in live:
            return hold(d, "", live)
        if not (d / ".git").exists():
            return "not a git checkout"
        gitdir = git(d, "rev-parse", "--absolute-git-dir")
        if gitdir is None:
            return "git does not answer"
        names = pool_build_dirs(d)
        last = max(mtime(Path(gitdir) / "index"), mtime(Path(gitdir) / "HEAD"), reflog_time(gitdir),
                   *(mtime(e.path) for e in entries(d) if e.name not in {".DS_Store", ".git", *names}))
        if last >= since:
            return f"used {ago(last)}"
        outs = build_outputs(d, names)
        if not outs:
            return "no build output"
        status = git(d, "status", "--porcelain")
        if status is None:
            return "git does not answer"
        limit = since_dirty if status else since
        touched = str(d) if last >= limit else worked_since(d, limit)
        if touched:
            return ("uncommitted changes" if status else "used") + f", {short(touched)} touched {ago(mtime(touched))}"
        label = (f"uncommitted changes (they stay), idle for {args.dirty_checkout_days} days" if status else
                 f"clean, idle for {args.idle_hours} h")
        return {**build_item(d, outs, limit, bool(status), label), "built_since": since}

    with ThreadPoolExecutor(4) as pool:
        found = dict(zip(map(str, dirs), pool.map(look, dirs)))
    items = [i for i in found.values() if isinstance(i, dict)]
    blob = processes(fresh=True) if items else ""
    for i in items:
        why = "cannot read the running processes" if blob is None else hold(i["path"], blob, (), builds=True)
        built = None if why else next((t for q in i["paths"] for t in [written_since(q, since)] if t), None)
        if why or built:
            found[i["path"]] = why or f"built in the last {args.idle_hours} h ({short(built)})"
    return ([i for i in found.values() if isinstance(i, dict)],
            {d: why for d, why in found.items() if isinstance(why, str)})


def nightly_checkouts(states, busy, cwd):
    """Whole checkouts of the pools that opt in with "nightly_delete_days", and the kept ones with the reason. Only
    linked worktrees go: their repo stays and makes them again, while a clone takes its history with it. `busy` None:
    the processes or a claims file cannot be read, so none goes."""
    items, kept_dirs = [], []
    for pool in CFG.get("pools", []):
        days = pool.get("nightly_delete_days")
        if days is None:
            continue
        mine = {d: s for d, s in states.items() if pool_of(d) is pool}
        if isinstance(days, bool) or not isinstance(days, int) or days < 1:
            kept_dirs += [(d, "nightly_delete_days is not a whole number of days, at least 1") for d in mine]
            continue
        candidates = {}
        for d, s in mine.items():
            if s is None:
                kept_dirs.append((d, "not a git checkout"))
            elif not s["worktree"]:
                kept_dirs.append((d, "not a linked worktree: a clone or a main checkout goes only through scan"))
            elif busy is None:
                kept_dirs.append((d, "running processes or a claims file not readable"))
            else:
                candidates[d] = s
        found, why = pool_items(candidates, busy or {}, days, cwd)
        kept_dirs += why
        for i in found:
            (items.append(i) if i["auto"] else kept_dirs.append((Path(i["path"]), i["reason"])))
    return items, kept_dirs


def lower_priority():
    """An hourly run must not slow down the work next to it. launchd's own Nice and LowPriorityIO reach only the app that
    starts this script, not the script."""
    try:
        os.nice(10)
        if sys.platform == "darwin":
            ctypes.CDLL(None).setiopolicy_np(0, 0, 3)  # disk, the whole process and its children, throttled
    except (OSError, AttributeError):
        pass


def trim_log():
    """Keep the newest half of the log this run's output is appended to, once it is over LOG_MAX."""
    try:
        st = os.fstat(1)
        if st.st_size <= LOG_MAX or not stat.S_ISREG(st.st_mode) or not fcntl.fcntl(1, fcntl.F_GETFL) & os.O_APPEND:
            return
        path = os.fsdecode(fcntl.fcntl(1, fcntl.F_GETPATH, bytes(1024)).split(b"\0")[0]) if sys.platform == "darwin" \
            else os.readlink("/proc/self/fd/1")
        if "disk-cleanup" not in os.path.basename(path):
            return  # a log shared with something else
        with open(path, "r+b") as f:
            f.seek(-LOG_MAX // 2, os.SEEK_END)
            f.readline()
            newest = f.read()
            f.seek(0)
            f.write(newest)
            f.truncate()
    except OSError:
        pass


def daily_due(last):
    """Whether the once-a-day part has not run since DAILY_HOUR last struck."""
    struck = midnight() + DAILY_HOUR * 3600
    return last < (struck if time.time() >= struck else struck - DAY)


def nightly(args):
    """The unattended run: no plan and nobody to ask, while people work. Only what scan marks safe and no build fails to
    bring back: the build output of pool checkouts nobody used or built in for --idle-hours and nothing holds, and
    DerivedData that is orphaned, unused or whose checkout just lost its build. Once a day also what a running program
    may be reading without a trace and whose limits are days anyway: the configured device leftovers, Kap's old temp
    recordings, and in the pools that opt in their idle linked worktrees whole. Each item goes through the same recheck
    as clean, right before its delete. The temp folders are left to scan."""
    now, dry, free = time.strftime("%Y-%m-%d %H:%M"), args.dry_run, disk()[1]
    if not dry:
        if not lock():
            print(f"{now} · another cleanup is running: nothing done")
            return
        trim_log()
    for root, _, _ in pools():
        try:
            os.listdir(root)  # glob swallows a privacy denial and would report "nothing to clean"
        except PermissionError:
            sys.exit(f"{now} · {root}: macOS denies access (Privacy & Security → Files and Folders: allow the app that "
                     "runs this script)")
        except OSError:
            pass
    said = []

    def say(line=None):
        if not said:
            said.append(f"— unattended run {now}" + (f" · config {short(CONFIG_PATH)}" if CONFIG_PATH else ""))
            print(said[0], flush=True)
        if line:
            print(line, flush=True)

    def go(found, kept_dirs):
        """The paths of `found` that went; why each other one stays is added to `kept_dirs`."""
        gone = []
        for i in found:
            if run_item(i, dry, say):
                gone.append(i)
            elif i["kept"]:
                kept_dirs[i["path"]] = i["kept"]
        freed.append(sum(i.get("size", 0) for i in gone))
        return [i["path"] for i in gone]

    if dry:
        say()
    note = remember_tabs(write=not dry)
    if note:
        say(f"  {note}")
    state, freed, cwd = read_run(NIGHTLY), [], os.path.realpath(os.getcwd())
    daily = args.daily or daily_due(state.get("daily_at", 0))
    dirs, whole, worktrees, other = pool_checkouts(), {}, [], {}
    if daily:
        opted = [d for d in dirs if "nightly_delete_days" in pool_of(d)]
        with ThreadPoolExecutor(8) as pool:
            states = dict(zip(opted, pool.map(repo_state, opted)))
        found, why = nightly_checkouts(states, held(opted) if opted else {}, cwd)
        whole.update((str(d), w) for d, w in why)
        worktrees = go(found, whole)
    # Builds first: only a checkout whose build really went loses its DerivedData too.
    builds, stay = idle_builds([d for d in dirs if str(d) not in worktrees], args, cwd)
    cleared = go(builds, stay)
    slots = claimed()
    taken = [str(d) for d in dirs if str(d) not in cleared and (slots is None or str(d) in slots or kept(d) or inside(cwd, [d]))]
    derived = list(derived_items(args.derived_days, cleared, taken, f"its checkout was idle for {args.idle_hours} h"))
    for i in derived:
        ws = derived_info(i["path"])[0]
        i["checkout"] = next((str(d) for d in dirs if ws and inside(os.path.realpath(ws), [d])), None)
        # Xcode dates its use of a project's folder; the caches all projects share only show it in their files
        i["since"] = time.time() - (args.idle_hours * 3600 if ws else args.derived_days * DAY)
    go(derived, other)
    if daily:
        go(db_copies(), other)
        go(orphan_apps(args.idle_hours, args.days), other)
        go([{"cat": "recordings", "path": str(p), "kind": kind, "mtime": mtime(p), "reason": why}
            for p, kind, _, why in kap_temp(args.kap_days, args.kap_exported_days) if plain(p) and not kept(p)], other)

    total = sum(freed)
    if said:
        print(f"{'would free' if dry else 'freed'} {human(total)} · {human(disk()[1])} free")
    else:
        print(f"{now} · nothing to delete · {len(stay)} checkouts kept · {human(free)} free")
    # the reasons without their numbers and names: "used 3 h ago" becoming 4 is no news
    news = [[d, re.split(r"[\d(,]| less", w)[0].strip()] for d, w in sorted(stay.items())]
    if dry or daily or news != state.get("kept"):
        for d, w in sorted(whole.items()):
            print(f"  – kept {short(d)}: {w}")
        for d, w in sorted(stay.items()):
            print(f"  – kept the build of {short(d)}: {w}")
        for d, w in sorted(other.items()):
            print(f"  – kept {short(d)}: {w}")
    if not dry:
        runs = [r for r in state.get("runs", []) if idle_days(r[0]) < 1]
        record_run(NIGHTLY, total, runs=[*runs, [time.time(), total]], kept=news,
                   daily_at=time.time() if daily else state.get("daily_at", 0))


# ---------------------------------------------------------------- one checkout, when its work is done

def callers():
    """This process and the ones it descends from: the shell, the agent session that asks."""
    try:
        rows = subprocess.run(["ps", "-ax", "-o", "pid=,ppid="], capture_output=True, text=True, timeout=60).stdout
    except (OSError, subprocess.TimeoutExpired):
        rows = f"{os.getpid()} {os.getppid()}\n{os.getppid()} 1"
    parent, found, pid = dict(ln.split() for ln in rows.splitlines()), set(), str(os.getpid())
    while pid in parent and pid not in found and pid != "1":
        found.add(pid)
        pid = parent[pid]
    return found


def build_output(args):
    """Delete the build output of one checkout, DerivedData included, or say why it stays (exit 1)."""
    d = Path(args.checkout).expanduser().resolve()
    CALLERS.update(callers())
    s, live = repo_state(d) if (d / ".git").exists() else None, claimed()
    for bad, why in ((s is None, "not the top folder of a git checkout"),
                     (live is None, "cannot read a pool's claims file"), (str(d) in (live or ()), "a session claimed it"),
                     (s and (s["dirty"] or not s["status_ok"]), "it has uncommitted changes, so somebody works in it")):
        if bad:
            sys.exit(f"{short(d)}: {why}: nothing deleted")
    tries = 0 if args.dry_run else 24
    while tries and not lock():
        tries -= 1
        if not tries:
            sys.exit("another cleanup is running: nothing deleted")
        time.sleep(5)
    now = time.time()
    outs = build_outputs(d, pool_build_dirs(d))
    items = [build_item(d, outs, now, False, "asked for")] if outs else []
    for i in derived_items(10 ** 6, [str(d)], (), "asked for"):
        ws = derived_info(i["path"])[0]
        if ws and inside(os.path.realpath(ws), [d]):
            items.append({**i, "checkout": str(d)})
    kept_ones = [i for i in items if not run_item(i, args.dry_run)]
    for i in kept_ones:
        print(f"  – kept the build of {short(i['path'])}: {i['kept'] or 'see above'}")
    if not items:
        print(f"{short(d)}: no build output")
    sys.exit(1 if kept_ones else 0)


# ---------------------------------------------------------------- main

def at_least_one(v):
    """0 would move a cut-off to now, and work in progress would qualify."""
    n = int(v)
    if n < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return n


def kap_args(p):
    p.add_argument("--kap-days", type=at_least_one, default=5, help="days before Kap's temp recordings go")
    p.add_argument("--kap-exported-days", type=at_least_one, default=2, help="the same, once exported")


def main():
    pre = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    pre.add_argument("--config")
    given = pre.parse_known_args()[0].config
    if given:
        path = Path(given).expanduser().resolve()
        block = read_block(path)
        if not block:
            sys.exit(f"{given}: no disk_cleanup block")
    else:
        path, block = load_config()
    configure(path, block)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", help="the config file to use, instead of the one found from here (not remembered)")
    sub = ap.add_subparsers(dest="command", required=True)
    s = sub.add_parser("scan", help="measure and write the plan; deletes nothing")
    s.add_argument("--roots", help="comma-separated folders under your home holding your checkouts (default: " +
                                   ", ".join("~/" + r for r in DEFAULT_ROOTS) + ", the ones that exist)")
    s.add_argument("--days", type=at_least_one, default=14,
                   help="days a checkout outside the pools must be untouched; also the Gradle build cache, signed apps and IDE leftovers")
    s.add_argument("--pool-days", type=at_least_one, default=20, help="days a pool checkout must be idle to go whole")
    s.add_argument("--checkout-days", type=at_least_one, default=1,
                   help="pool checkouts' build output: calendar days untouched (1 = not touched today)")
    s.add_argument("--dirty-checkout-days", type=at_least_one, default=7,
                   help="the same, for pool checkouts with uncommitted changes")
    s.add_argument("--archive-days", type=at_least_one, default=3,
                   help="days no file of a device-test source copy may have changed before it is offered")
    s.add_argument("--derived-days", type=at_least_one, default=7, help="days a DerivedData folder must be unused")
    s.add_argument("--temp-hours", type=at_least_one, default=24,
                   help="hours no file of a build left in a temp folder may have been written before it is offered")
    s.add_argument("--cache-hours", type=at_least_one, default=24, help="hours a ~/Library/Caches entry must be unused")
    s.add_argument("--recording-days", type=at_least_one, default=7, help="days before a recording is offered")
    kap_args(s)
    s.add_argument("--plan", default=str(Path(os.environ.get("TMPDIR", "/tmp")) /
                                         time.strftime("disk-cleanup-plan-%Y%m%d-%H%M%S.json")))
    c = sub.add_parser("clean", help="delete items of the plan, re-checking each one")
    c.add_argument("--plan", required=True)
    pick = c.add_mutually_exclusive_group(required=True)
    pick.add_argument("--ids", help="e.g. 1,4,7-12: the only way to delete TO LOOK AT and ⚠ items")
    pick.add_argument("--all-safe", action="store_true", help="every safe item")
    pick.add_argument("--cat", help="recordings,checkouts,checkout-build,sources,temp,xcode,gradle,devices,packages,cache,ide "
                                    "(their safe items)")
    c.add_argument("--dry-run", action="store_true")
    n = sub.add_parser("nightly", help="unattended, up to every hour: regenerable build output; once a day Kap's old temp "
                                       "recordings and the idle worktrees of the pools that opt in")
    n.add_argument("--idle-hours", type=at_least_one, default=8,
                   help="hours nobody must have used a clean pool checkout, or built in it, before its build output goes")
    n.add_argument("--daily", action="store_true", help="do the once-a-day part now, also if today's run did it")
    n.add_argument("--days", type=at_least_one, default=14, help="days after which a signed app copy goes, as in scan")
    n.add_argument("--dirty-checkout-days", type=at_least_one, default=7, help="as in scan")
    n.add_argument("--derived-days", type=at_least_one, default=7, help="as in scan")
    kap_args(n)
    n.add_argument("--dry-run", action="store_true")
    b = sub.add_parser("build-output", help="delete the build output of one checkout now, when its work is done")
    b.add_argument("checkout")
    b.add_argument("--dry-run", action="store_true")
    defaults = CFG.get("defaults", {})
    if isinstance(defaults, dict):
        for p in (s, n):
            p.set_defaults(**{k: v for k, v in defaults.items() if any(a.dest == k for a in p._actions)})
    args = ap.parse_args()
    if args.command == "nightly":
        lower_priority()
    {"scan": scan, "clean": clean, "nightly": nightly, "build-output": build_output}[args.command](args)


if __name__ == "__main__":
    main()
