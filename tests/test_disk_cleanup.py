#!/usr/bin/env python3
"""Tests for skills/disk-cleanup/scripts/disk_cleanup.py on a throwaway HOME. Run: python3 tests/test_disk_cleanup.py
(exit 0 = green). Nothing outside the temporary folder is read for deletion or deleted."""
import argparse
import calendar
import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import types
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="disk-cleanup-test.")).resolve()
os.environ.update(HOME=str(TMP / "home"), GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=str(TMP / "gitconfig"))
(TMP / "home").mkdir()
spec = importlib.util.spec_from_file_location(
    "disk_cleanup", Path(__file__).resolve().parents[1] / "skills/disk-cleanup/scripts/disk_cleanup.py")
dc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dc)
H = dc.HOME
assert H == TMP / "home", H
OLD = time.time() - 30 * 86400
KAP = TMP / "kap-temp"  # stands for the per-user temp dir Kap records into
KAP.mkdir()
dc.user_temp = lambda: KAP
dc.TMP_DIR = TMP / "slash-tmp"  # stands for /tmp
dc.TMP_DIR.mkdir()
dc.WRITTEN = "m"  # a test can age a file's modification time, not its change time


def age(root, ts=OLD):
    """Every file and folder under root (root included) last modified at ts."""
    for dirpath, dirnames, filenames in os.walk(root):
        for n in dirnames + filenames:
            os.utime(os.path.join(dirpath, n), (ts, ts), follow_symlinks=False)
    os.utime(root, (ts, ts))


def write(p, text="x"):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


def repo(name, parent=None):
    """A checkout idle for 30 days: src.js and lib/a.js tracked, node_modules ignored."""
    r = (parent or H / "code") / name
    dates = "%d +0000" % OLD
    env = {**os.environ, "GIT_AUTHOR_DATE": dates, "GIT_COMMITTER_DATE": dates}

    def g(*args):
        subprocess.run(["git", "-C", str(r), "-c", "user.name=t", "-c", "user.email=t@e", *args],
                       check=True, capture_output=True, env=env)

    write(r / ".gitignore", "node_modules/\n")
    write(r / "src.js")
    write(r / "lib/a.js")
    write(r / "node_modules/pkg/index.js")
    g("init", "-q")
    g("add", ".")
    g("commit", "-q", "-m", "init")
    age(r)
    return r, g


def test_keep():
    write(H / "k/.disk-cleanup-keep", "# videos stay\n*.mov\n")
    write(H / "k/a.mov")
    write(H / "k/a.mp4")
    write(H / "k/sub/b.mov")
    write(H / "all/.disk-cleanup-keep", "")
    write(H / "all/x.bin")
    assert dc.kept(H / "k/a.mov") and dc.kept(H / "k/sub/b.mov")
    assert not dc.kept(H / "k/a.mp4")
    assert dc.kept(H / "k"), "a folder holding a keep file is protected itself"
    assert dc.kept(H / "all/x.bin")
    assert not dc.kept(H / "free.bin")


def test_parse():
    assert dc.parse_ids("1,4,7-9, 4") == [1, 4, 7, 8, 9]
    assert dc.parse_docker("Images|1.2GB (50%)\nBuild Cache|500MB\nLocal Volumes|0B") == \
        {"Images": 1200000000, "Build Cache": 500000000, "Local Volumes": 0}


def test_idle_checkout():
    r, g = repo("idle")
    item = dc.checkout_item(r, 14, "/")
    assert isinstance(item, dict) and item["paths"] == [str(r / "node_modules")], item
    assert dc.checkout_item(r, 14, str(r)) is None, "the session's own folder is never proposed"

    write(r / "node_modules/new/x.js")  # ignored files written today, a new folder too: no sign of work
    assert isinstance(dc.checkout_item(r, 14, "/"), dict), "ignored files do not make a checkout active"

    os.utime(r / "lib/a.js")  # a source changed today, deep enough that no top-level entry shows it
    assert dc.checkout_item(r, 14, "/") == "active"

    t, g = repo("tracked")
    g("add", "-f", "node_modules/pkg/index.js")
    g("commit", "-q", "-m", "vendored")
    age(t)
    assert dc.checkout_item(t, 14, "/") is None, "a folder with a tracked file inside is not build output"


def test_fence():
    write(H / "Library/Caches/ok/a")
    write(H / "elsewhere/a")
    (H / "Library/Caches/link").symlink_to(H / "elsewhere")
    cache = lambda p: {"cat": "cache", "path": str(p), "kind": "dir"}
    assert dc.fenced(cache(H / "Library/Caches/ok"))
    assert not dc.fenced(cache(H / "elsewhere")), "outside its category's root"
    assert not dc.fenced(cache(H / "Library/Caches/link")), "a symlink is never a cache entry"
    assert not dc.fenced({"cat": "packages", "path": "rm -rf ~", "kind": "cmd", "tool": "rm"})
    r, _ = repo("fenced")
    (H / "via").symlink_to(H / "code")
    item = {"cat": "checkout-build", "path": str(H / "via/fenced"), "kind": "dirs",
            "paths": [str(H / "via/fenced/node_modules")], "since": time.time()}
    assert "symlink" in dc.recheck(item)
    item = {**item, "path": str(r), "paths": [str(r / "src.js")]}
    assert not dc.fenced(item), "only build folders inside the checkout"


def test_keep_file_in_xcode_and_gradle():
    support = dc.XCODE / "iOS DeviceSupport"
    write(support / "16.0" / dc.KEEP, "")
    for name, ts in (("18.0", time.time()), ("17.0", OLD), ("16.0", OLD - 86400)):
        write(support / name / "Symbols/x")
        age(support / name, ts)
    write(H / "code/droid/gradle/wrapper/gradle-wrapper.properties",
          "distributionUrl=https\\://services.gradle.org/distributions/gradle-8.5-bin.zip\n")
    for name in ("gradle-8.5-bin", "gradle-7.0-bin", "gradle-6.0-bin"):
        (dc.GRADLE / "wrapper/dists" / name).mkdir(parents=True)
    write(dc.GRADLE / "wrapper/dists/gradle-6.0-bin" / dc.KEEP, "")

    real = dc.subprocess
    dc.subprocess = types.SimpleNamespace(run=lambda *a, **k: (_ for _ in ()).throw(OSError("no xcrun in tests")),
                                          TimeoutExpired=subprocess.TimeoutExpired)
    try:
        xcode = [Path(i["path"]).name for i in dc.xcode_items(7)]
    finally:
        dc.subprocess = real
    assert xcode == ["17.0"], xcode  # 18.0 is the newest, 16.0 is protected
    gradle = [Path(i["path"]).name for i in dc.gradle_items([H / "code/droid"], 14)]
    assert gradle == ["gradle-7.0-bin"], gradle


def test_plan_expiry():
    plan = TMP / "old-plan.json"
    dc.save_plan(plan, [], argparse.Namespace())
    data = json.loads(plan.read_text())
    plan.write_text(json.dumps({**data, "created": time.time() - 25 * 3600}))
    try:
        dc.clean(argparse.Namespace(plan=str(plan), all_safe=True, cat=None, ids=None, dry_run=False))
    except SystemExit as e:
        assert "24 hours" in str(e)
    else:
        raise AssertionError("an old plan must be refused")


def test_clean():
    for name in ("foo", "bar", "baz", "com.apple.thing"):
        write(H / f"Library/Caches/{name}/data.bin")
    age(H / "Library/Caches")
    app, _ = repo("app")
    dc.MIN_SIZE = 0
    items = dc.number([*dc.cache_items(24), dc.checkout_item(app, 14, "/")])
    by_path = {i["path"]: i["id"] for i in items}
    assert str(H / "Library/Caches/com.apple.thing") not in by_path, "Apple's caches are left alone"
    plan = TMP / "plan.json"
    dc.save_plan(plan, items, argparse.Namespace())

    write(H / "Library/Caches/bar/new.bin")  # bar changes after the scan
    dc.processes = lambda fresh=False: ""  # nothing running holds the checkout
    ids = ",".join(str(by_path[str(p)]) for p in (H / "Library/Caches/foo", H / "Library/Caches/bar", app))
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        dc.clean(argparse.Namespace(plan=str(plan), all_safe=False, cat=None, ids=ids, dry_run=False))
    out = out.getvalue()
    assert not (H / "Library/Caches/foo").exists()
    assert (H / "Library/Caches/bar/data.bin").exists() and "modified after the scan" in out, out
    assert (H / "Library/Caches/baz").exists(), "not picked, not deleted"
    assert not (app / "node_modules").exists()
    assert (app / "src.js").exists() and (app / ".git").is_dir() and (app / "lib/a.js").exists()


def test_keep_below_and_fence_of_remove():
    write(H / "Downloads/stuff/junk.bin")
    write(H / "Downloads/stuff/important" / dc.KEEP, "")
    item = {"cat": "look", "path": str(H / "Downloads/stuff"), "kind": "dir", "mtime": dc.mtime(H / "Downloads/stuff")}
    assert dc.recheck(item).startswith(f"a {dc.KEEP} file inside"), "a keep file deeper down protects its parents"
    write(H / "Downloads/top.bin")
    assert dc.recheck({**item, "path": str(H / "Downloads/top.bin"), "kind": "file",
                       "mtime": dc.mtime(H / "Downloads/top.bin")}) is None

    # a read-only folder inside the target still goes; the folder holding the target keeps its permissions
    write(H / "Downloads/ro/locked/f.bin")
    os.chmod(H / "Downloads/ro/locked", 0o555)
    assert dc.remove(str(H / "Downloads/ro")) is None and not (H / "Downloads/ro").exists()
    write(H / "Downloads/shut/target/f.bin")
    os.chmod(H / "Downloads/shut", 0o555)
    try:
        assert dc.remove(str(H / "Downloads/shut/target")), "the target's own folder is not writable: not deleted"
        assert (H / "Downloads/shut").stat().st_mode & 0o777 == 0o555, "the parent's permissions are untouched"
    finally:
        os.chmod(H / "Downloads/shut", 0o755)


def configured(block):
    """The test body runs with this disk_cleanup config, and with none afterwards."""
    @contextlib.contextmanager
    def scope():
        dc.configure(None, block)
        try:
            yield
        finally:
            dc.configure(None, {})
    return scope()


def pushed(name, parent):
    """A pool checkout whose commits are on a remote too."""
    r, g = repo(name, parent)
    g("update-ref", "refs/remotes/origin/main", "HEAD")
    age(r)
    return r


def test_kap_exported_go_after_two_days_and_the_rest_after_five():
    ended = int(time.time() - 3 * dc.DAY)
    export = KAP / ("e" * 32)
    write(export / time.strftime("Kapture %Y-%m-%d at %H.%M.%S.mp4", time.localtime(ended)))
    write(export / ".DS_Store")
    age(export, time.time() - 3 * dc.DAY)
    for name, days in (("a", 3), ("b", 3.5), ("c", 6)):  # a ended when the export says: exported
        write(KAP / (name * 32 + ".mp4"))
        age(KAP / (name * 32 + ".mp4"), time.time() - days * dc.DAY)
    age(KAP / ("a" * 32 + ".mp4"), ended)
    write(KAP / "other.mp4")
    age(KAP / "other.mp4")
    got = sorted(p.name for p, *_ in dc.kap_temp(5, 2))
    assert got == ["a" * 32 + ".mp4", "c" * 32 + ".mp4", "e" * 32], got


def test_kap_fence_lets_through_only_kap_files_at_the_top_of_the_temp_dir():
    export, other = KAP / ("d" * 32), KAP / ("f" * 32)
    write(export / "Kapture 2026-11-08 at 21.29.50.mp4")
    write(other / "notes.txt")
    fenced = lambda p, kind: dc.fenced({"cat": "recordings", "path": str(p), "kind": kind})
    assert fenced(KAP / ("a" * 32 + ".mp4"), "file") and fenced(export, "dir")
    assert not fenced(other, "dir") and not fenced(KAP / "clip.mp4", "file")
    assert not fenced(KAP / "sub" / ("a" * 32 + ".mp4"), "file")


def test_recordings_by_kind_and_video_folders_only_by_number():
    vids = H / "product"
    for p in ("Downloads/Kapture 2026-10-01 at 10.00.00.mp4", "Downloads/clip.mp4", "Movies/2026-10-01 10-00-00.mkv",
              "Movies/2026-10-01 10-00-00 - edit.mp4", "Movies/TV/show.mp4", "product/calls/standup.mp4",
              "product/repos/app/demo.mp4"):
        write(H / p)
    for d in ("Downloads", "Movies", "product"):
        age(H / d)
    with configured({"video_dirs": [{"path": "~/product", "skip": ["repos"]}]}):
        items, _ = dc.recording_items(argparse.Namespace(recording_days=7, kap_days=5, kap_exported_days=2))
        got = {os.path.relpath(i["path"], H): i["auto"] for i in items if not i["path"].startswith(str(KAP))}
        assert got == {"Downloads/Kapture 2026-10-01 at 10.00.00.mp4": True, "Movies/2026-10-01 10-00-00.mkv": True,
                       "Movies/2026-10-01 10-00-00 - edit.mp4": False, "product/calls/standup.mp4": False}, got
        fenced = lambda p: dc.fenced({"cat": "recordings", "path": str(p), "kind": "file"})
        assert fenced(vids / "calls/standup.mp4")
        assert not fenced(vids / "repos/app/demo.mp4") and not fenced(H / "Downloads/clip.mp4")


def test_pool_build_output_goes_when_clean_and_untouched_today_or_dirty_and_untouched_for_a_week():
    pool = H / "pool"
    with configured({"pools": [{"root": "~/pool", "checkouts": ["slot-*"]}]}):
        old, _ = repo("slot-old", pool)
        fresh, _ = repo("slot-fresh", pool)
        age(fresh, time.time())
        for name, days in (("slot-dirty", 3), ("slot-stale", 30)):
            r, _ = repo(name, pool)
            write(r / "notes.txt")
            age(r, time.time() - days * dc.DAY)
        dirs = dc.pool_checkouts()
        assert [d.name for d in dirs] == ["slot-dirty", "slot-fresh", "slot-old", "slot-stale"], dirs
        items = dc.pool_builds({d: dc.repo_state(d) for d in dirs}, [], "/", dc.midnight(0), dc.midnight(6),
                               "clean", "dirty")
        assert {Path(i["path"]).name: i["dirty_ok"] for i in items} == {"slot-old": False, "slot-stale": True}, items
        dc.processes = lambda fresh=False: ""
        item = next(i for i in items if i["path"] == str(old))
        assert dc.recheck(item) is None, dc.recheck(item)
        write(old / "node_modules/.idea-like/workspace.xml")  # an IDE closing writes ignored files after the scan
        assert dc.recheck(item) is None, dc.recheck(item)
        write(old / "notes.txt")
        age(old)
        assert dc.recheck(item) == "the checkout has uncommitted changes now"
    with configured({"pools": [{"root": "~/pool", "checkouts": ["slot-*"], "build_dirs": ["build"]}]}):
        dirs = dc.pool_checkouts()
        items = dc.pool_builds({d: dc.repo_state(d) for d in dirs}, [], "/", dc.midnight(0), dc.midnight(6), "", "")
        assert items == [], "node_modules is not in this pool's build_dirs"


def test_idle_clean_pool_checkout_goes_whole_and_dirty_or_claimed_ones_are_kept():
    pool = H / "pool2"
    with configured({"pools": [{"root": "~/pool2", "checkouts": ["slot-*"], "claims": "claims.json"}]}):
        clean, ended, taken = pushed("slot-clean", pool), pushed("slot-ended", pool), pushed("slot-taken", pool)
        dirty = pushed("slot-dirty", pool)
        write(dirty / "notes.txt")
        age(dirty)
        done = subprocess.Popen(["true"])
        done.wait()
        (pool / "claims.json").write_text(json.dumps({str(taken): {"pid": str(os.getpid())},
                                                      str(ended): {"pid": str(done.pid)}}))
        dirs = dc.pool_checkouts()
        dc.processes = lambda fresh=False: ""
        in_use = dc.held(dirs)
        assert set(in_use) == {str(taken)}, "a claim whose session ended reserves nothing"
        repos, kept = dc.pool_items({d: dc.repo_state(d) for d in dirs}, in_use, 20, "/")
        assert sorted(Path(r["path"]).name for r in repos) == ["slot-clean", "slot-ended"], repos
        assert all(r["auto"] for r in repos)
        why = {d.name: w for d, w in kept}
        assert why["slot-dirty"].startswith("1 modified or untracked files"), why
        assert why["slot-taken"] == "a session claimed it", why
        assert dc.fenced({"cat": "checkouts", "path": str(clean), "kind": "dir"})
        assert not dc.fenced({"cat": "checkouts", "path": str(pool), "kind": "dir"})


def with_ignored(name, parent, ignore="node_modules/\n.build/\n.Artifacts/\n"):
    """A pool checkout idle for 30 days that ignores .build and .Artifacts too, with some of each."""
    r, g = repo(name, parent)
    write(r / ".gitignore", ignore)
    g("commit", "-qam", "ignore more")
    write(r / "Code/.build/debug/x.o")
    write(r / ".Artifacts/Gradle/x.jar")
    age(r)
    return r


def test_pool_build_dirs_can_name_folders_outside_the_default_list_and_only_those_go():
    pool = H / "pool-names"
    with configured({"pools": [{"root": "~/pool-names", "checkouts": ["slot-*"],
                                "build_dirs": ["node_modules", ".build", ".Artifacts"]}]}):
        r = with_ignored("slot-a", pool)
        states = {d: dc.repo_state(d) for d in dc.pool_checkouts()}
        items = dc.pool_builds(states, [], "/", dc.midnight(0), dc.midnight(6), "clean", "dirty")
        assert len(items) == 1, items
        assert sorted(os.path.relpath(q, r) for q in items[0]["paths"]) == [".Artifacts", "Code/.build", "node_modules"]
        dc.processes = lambda fresh=False: ""
        assert dc.recheck(items[0]) is None, dc.recheck(items[0])
        assert dc.fenced(items[0])
        assert dc.delete(items[0]) is None
        assert not (r / ".build").exists() and not (r / "Code/.build").exists() and not (r / ".Artifacts").exists()
        assert (r / "src.js").exists()
    with configured({"pools": [{"root": "~/pool-names", "checkouts": ["slot-*"], "build_dirs": ["build"]}]}):
        stray = {"cat": "checkout-build", "path": str(r), "kind": "dirs", "paths": [str(r / "Code/.build")]}
        assert not dc.fenced(stray), "a folder outside the pool's build_dirs is outside the fence, whatever the plan says"
    with configured({"pools": [{"root": "~/pool-names", "checkouts": ["slot-*"]}]}):
        r = with_ignored("slot-b", pool)
        states = {d: dc.repo_state(d) for d in dc.pool_checkouts() if d.name == "slot-b"}
        items = dc.pool_builds(states, [], "/", dc.midnight(0), dc.midnight(6), "clean", "dirty")
        assert [os.path.relpath(q, r) for q in items[0]["paths"]] == ["node_modules"], "the default list stays"


def test_a_pool_that_never_deletes_whole_offers_only_its_build_output_and_one_that_asks_offers_by_number():
    pool = H / "pool-whole"
    block = {"pools": [{"root": "~/pool-whole", "checkouts": ["keep-*"], "whole": False},
                       {"root": "~/pool-whole", "checkouts": ["ask-*"], "whole": "ask"},
                       {"root": "~/pool-whole", "checkouts": ["free-*"]}]}
    with configured(block):
        for n in ("keep-1", "ask-1", "free-1"):
            pushed(n, pool)
        dirs = dc.pool_checkouts()
        states = {d: dc.repo_state(d) for d in dirs}
        dc.processes = lambda fresh=False: ""
        repos, kept_dirs = dc.pool_items(states, set(), 20, "/")
        got = {Path(r["path"]).name: r["auto"] for r in repos}
        assert got == {"ask-1": False, "free-1": True}, got
        assert "only its build output" in dict((d.name, w) for d, w in kept_dirs)["keep-1"], kept_dirs
        assert next(r for r in repos if r["path"].endswith("ask-1"))["reason"].endswith("only by number: this pool asks first")
        fence = lambda n: dc.fenced({"cat": "checkouts", "path": str(pool / n), "kind": "dir"})
        assert fence("free-1") and fence("ask-1") and not fence("keep-1")
        builds = dc.pool_builds(states, [], "/", dc.midnight(0), dc.midnight(6), "clean", "dirty")
        assert sorted(Path(b["path"]).name for b in builds) == ["ask-1", "free-1", "keep-1"], builds
        whole, _ = dc.nightly_checkouts(states, set(), "/")
        assert whole == [], "no pool opts in to the nightly deletion"


def test_claims_can_be_a_slots_file_that_reserves_the_folders_its_entries_name():
    pool = H / "pool-slots"
    slots = H / "slots.json"
    spec = {"file": "~/slots.json", "entries": "slots", "folder": "{repo}-{id}", "repos": "repos"}
    with configured({"pools": [{"root": "~/pool-slots", "checkouts": ["app-*", "web-*"], "claims": spec}]}):
        for n in ("app-1", "app-2", "web-2", "app-3"):
            pushed(n, pool)
        dc.processes = lambda fresh=False: ""
        assert set(dc.claimed()) == set(), "no slots file: nothing reserved"
        slots.write_text(json.dumps({"slots": {"1": {"repos": ["app"]}, "2": {"repos": ["app", "web"]}},
                                     "released_units": {"3": {"repos": ["app"]}}}))
        want = {str(pool / n) for n in ("app-1", "app-2", "web-2")}
        assert set(dc.claimed()) == want, dc.claimed()
        dirs = dc.pool_checkouts()
        assert set(dc.held(dirs)) == want
        states = {d: dc.repo_state(d) for d in dirs}
        repos, kept_dirs = dc.pool_items(states, dc.held(dirs), 20, "/")
        assert [Path(r["path"]).name for r in repos] == ["app-3"], "a slot's checkouts stay whole"
        builds = dc.pool_builds(states, [], "/", dc.midnight(0), dc.midnight(6), "", "", dc.held(dirs))
        assert [Path(b["path"]).name for b in builds] == ["app-3"], "and keep their build output"
        assert dc.busy_now(pool / "app-2") == "a session claimed it"
        slots.write_text("{not json")
        assert dc.claimed() is None and dc.held(dirs) is None, "an unreadable file reserves everything"
        slots.write_text(json.dumps({"slots": ["x"]}))
        assert dc.claimed() is None
        slots.write_text(json.dumps({"slots": {"../x": {"repos": ["app"]}, "4": {"repos": ["a/b"]}}}))
        assert set(dc.claimed()) == set(), "an entry cannot name a folder outside the pool"


MARKER = ".devtest-source-archive.json"


def archive(path, sha="a" * 40, marker=MARKER, **manifest):
    """A device-test source copy idle for 30 days: its manifest and one source file under apps/mobile."""
    write(path / "apps/mobile/src.kt")
    write(path / marker, json.dumps({"kind": "git-archive", "commit": sha, "prepared_at": OLD, **manifest}))
    age(path)
    return path


def test_source_archives_are_offered_whole_when_untouched_and_their_manifest_is_valid():
    root = H / "src-archives"
    old = archive(root / "user/T-1/run/g1/build-aaa")
    recent = archive(root / "user/T-2/run/build-bbb")
    write(recent / "apps/mobile/build/out.o")  # a build wrote here today
    archive(root / "user/T-3/build-ccc", sha="xyz")
    archive(root / "user/T-4/build-ddd", prepared_at="yesterday")
    archive(root / "user/T-5/build-eee", kind="zip")
    linked = archive(root / "user/T-6/build-fff")
    (linked / MARKER).unlink()
    (linked / MARKER).symlink_to(old / MARKER)
    protected = archive(root / "user/T-7/build-ggg")
    write(protected / "apps/mobile/notes" / dc.KEEP, "")
    age(protected)
    deep = archive(root / "a/b/c/d/e/f/g/h/i/build-hhh")  # ten folders down
    edge = archive(root / "a/b/c/d/e/f/g/build-iii")  # eight
    node = archive(root / "user/T-8/node_modules/pkg/build-jjj")
    inside, _ = repo("clone-with-copy", root)
    archive(inside / "tmp/build-kkk")
    dc.processes = lambda fresh=False: ""
    found = {Path(i["path"]).name: i for i in dc.archive_items([root], 3)}
    assert sorted(found) == ["build-aaa", "build-iii"], sorted(found)
    assert found["build-aaa"]["cat"] == "sources" and found["build-aaa"]["auto"], found
    assert "a" * 12 in found["build-aaa"]["reason"] and "30 days" in found["build-aaa"]["reason"], found
    assert {Path(i["path"]).name for i in dc.archive_items([root], 3, in_use={str(old)})} == {"build-iii"}
    assert {Path(i["path"]).name for i in dc.archive_items([root], 40)} == set(), "newer than the limit"
    assert deep.is_dir() and node.is_dir() and edge.is_dir()


def test_source_archives_follow_the_configs_marker_source_dirs_and_folders():
    near, far = H / "src-near", H / "elsewhere/copies"
    archive(near / "x/c1", marker=".my-marker.json")
    archive(near / "x/c2")
    (archive(near / "x/c3") / "apps/mobile/src.kt").unlink()
    (near / "x/c3/apps/mobile").rmdir()
    age(near / "x/c3")
    archive(far / "c4")
    block = {"source_archives": {"marker": ".my-marker.json", "source_dirs": ["apps/mobile", "KMP"],
                                 "folders": ["~/elsewhere"], "depth": 4}}
    with configured(block):
        assert [Path(i["path"]).name for i in dc.archive_items([near], 3)] == ["c1"]
    with configured({"source_archives": {"source_dirs": ["KMP"]}}):
        assert dc.archive_items([near], 3) == [], "none of the source folders exists"
    with configured({"source_archives": {"source_dirs": ["apps/mobile", "KMP"], "folders": ["~/elsewhere"]}}):
        got = sorted(Path(i["path"]).name for i in dc.archive_items([near], 3))
        assert got == ["c2", "c4"], got  # c3 lost its source folder
        assert dc.archive_roots([near]) == [near, H / "elsewhere"]
    assert [Path(i["path"]).name for i in dc.archive_items([near], 3)] == ["c2", "c3"], "no source_dirs: any manifest"


def test_a_source_archive_goes_only_inside_its_fence_and_not_when_touched_or_held_after_the_scan():
    root = H / "code/user-copies"
    dc.MIN_SIZE = 0
    a, b, c = (archive(root / n) for n in ("build-one", "build-two", "build-three"))
    items = dc.number([i for i in dc.archive_items([root], 3)])
    assert len(items) == 3, items
    by = {Path(i["path"]).name: i for i in items}
    dc.processes = lambda fresh=False: ""
    assert all(dc.fenced(i) for i in items) and all(dc.recheck(i) is None for i in items)
    write(b / "apps/mobile/build/new.o")  # a build runs in it after the scan
    assert dc.recheck(by["build-two"]), "touched after the scan"
    dc.processes = lambda fresh=False: f"java\n{c}/apps/mobile\n"
    assert dc.recheck(by["build-three"]) == "a running process uses it"
    dc.processes = lambda fresh=False: ""
    # the fence: a marker is needed, in a valid manifest, under the roots, and never in a clone
    plain_dir = root / "no-marker"
    write(plain_dir / "x")
    fence = lambda p: dc.fenced({"cat": "sources", "path": str(p), "kind": "dir"})
    assert fence(a) and not fence(plain_dir) and not fence(root) and not fence(H / "Downloads")
    clone, _ = repo("fence-clone", root)
    write(clone / MARKER, json.dumps({"kind": "git-archive", "commit": "b" * 40, "prepared_at": OLD}))
    assert not fence(clone), "a clone is no source copy"
    (a / MARKER).write_text("{}")
    assert not fence(a), "a manifest that no longer checks out"
    # clean deletes the untouched copy and leaves the touched one
    plan = TMP / "plan-sources.json"
    archive(a)
    archive(b)
    items = dc.number(dc.archive_items([root], 3))
    dc.save_plan(plan, items, argparse.Namespace(roots=None))
    write(b / "apps/mobile/build/new2.o")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        dc.clean(argparse.Namespace(plan=str(plan), all_safe=True, cat=None, ids=None, dry_run=False))
    assert not a.exists() and b.is_dir() and not c.exists(), out.getvalue()
    assert "skipped" in out.getvalue()


NIGHT = argparse.Namespace(idle_hours=8, days=14, dirty_checkout_days=7, derived_days=7, kap_days=5,
                           kap_exported_days=2, dry_run=False, daily=True)


def gitc(where, *args):
    """git with a fixed identity, its commits and reflog entries dated 30 days back."""
    dates = "%d +0000" % OLD
    return subprocess.run(["git", "-C", str(where), "-c", "user.name=t", "-c", "user.email=t@e", *args], check=True,
                          capture_output=True, text=True,
                          env={**os.environ, "GIT_AUTHOR_DATE": dates, "GIT_COMMITTER_DATE": dates}).stdout.strip()


def bare_pool(name):
    """A pool root holding a bare repo with a network origin, as a checkout pool script keeps it: two commits, both
    on origin/main, the second one ignoring .env too."""
    up, g = repo(name, TMP / "upstreams")
    write(up / ".gitignore", "node_modules/\n.env\n")
    g("commit", "-qam", "ignore .env")
    root, bare = H / name, H / name / ".app.git"
    root.mkdir()
    gitc(TMP, "clone", "-q", "--bare", str(up), str(bare))
    gitc(bare, "config", "core.logAllRefUpdates", "true")  # a bare repo logs no worktree HEAD without it
    gitc(bare, "remote", "set-url", "origin", "git@example.com:org/app.git")
    gitc(bare, "update-ref", "refs/remotes/origin/main", "HEAD")
    return root, bare


def admin(worktree):
    return Path((worktree / ".git").read_text().split(": ", 1)[1].strip())


def idle(worktree, ts=OLD):
    """The worktree and its folder in the bare repo last touched at ts."""
    age(worktree, ts)
    age(admin(worktree), ts)
    return worktree


def slot(bare, name, *how, at="HEAD"):
    """A worktree of the pool's bare repo idle for 30 days: detached at `at`, or as `how` says (-b BRANCH)."""
    path = bare.parent / name
    gitc(bare, "worktree", "add", "-q", *(how or ("--detach",)), str(path), at)
    return idle(path)


def night(block, cwd=None, dry_run=False, daily=True):
    out, here = io.StringIO(), os.getcwd()
    try:
        os.chdir(cwd or TMP)
        with configured(block), contextlib.redirect_stdout(out):
            dc.nightly(argparse.Namespace(**{**vars(NIGHT), "dry_run": dry_run, "daily": daily}))
    finally:
        os.chdir(here)
    return out.getvalue()


def kept_line(out, p):
    return next((ln for ln in out.splitlines() if ln.startswith(f"  – kept {dc.short(p)}: ")), "")


def test_nightly_deletes_only_idle_clean_pushed_free_worktrees_and_says_why_it_keeps_each_other_checkout():
    root, bare = bare_pool("wpool")
    first = gitc(bare, "rev-parse", "HEAD~1")
    dirty = slot(bare, "app-dirty")
    write(dirty / "src.js", "changed")
    untracked = slot(bare, "app-untracked")
    write(untracked / "notes.txt")
    unpushed = slot(bare, "app-unpushed", "-b", "topic")
    write(unpushed / "new.js")
    gitc(unpushed, "add", ".")
    gitc(unpushed, "commit", "-qm", "wip")
    stashed = slot(bare, "app-stashed", at=first)
    write(stashed / "src.js", "wip")
    gitc(stashed, "stash", "-q")
    claimed, held, here = slot(bare, "app-claimed"), slot(bare, "app-held"), slot(bare, "app-here")
    recent = idle(slot(bare, "app-recent"), time.time() - 2 * dc.DAY)
    edited = slot(bare, "app-edited")
    os.utime(edited / "lib/a.js", (time.time() - 2 * dc.DAY,) * 2)  # same content: only its time says so
    locked = slot(bare, "app-locked")
    gitc(bare, "worktree", "lock", str(locked))
    merging = slot(bare, "app-merging")
    write(admin(merging) / "MERGE_HEAD", first)
    secrets = slot(bare, "app-secrets")
    write(secrets / ".env", "TOKEN=1")
    clone = root / "app-clone"
    gitc(TMP, "clone", "-q", str(bare), str(clone))
    gitc(clone, "remote", "set-url", "origin", "git@example.com:org/app.git")
    ignored = slot(bare, "app-ignored")
    write(ignored / "node_modules/cache.js")
    branch, ended, plain = slot(bare, "app-branch", "-b", "done"), slot(bare, "app-ended"), slot(bare, "app-idle")
    for p in (dirty, untracked, unpushed, stashed, merging, secrets, ignored):
        idle(p)
    age(clone)
    done = subprocess.Popen(["true"])
    done.wait()
    (root / "claims.json").write_text(json.dumps({str(claimed): {"pid": str(os.getpid())},
                                                  str(ended): {"pid": str(done.pid)}}))
    dc.processes = lambda fresh=False: f"node[77] {held}/src.js"
    block = {"pools": [{"root": "~/wpool", "checkouts": ["app-*", ".app.git"], "claims": "claims.json",
                        "nightly_delete_days": 7}]}
    reasons = {dirty: "1 modified or untracked files", untracked: "1 modified or untracked files",
               unpushed: "1 commits on topic not on any remote", stashed: "1 stashes made here",
               claimed: "a session claimed it", held: "a running process uses it (node[77])",
               here: "the folder this session runs in",
               recent: "clean, but touched 2 days ago", edited: "app-edited/lib/a.js changed in the last 7 days",
               locked: "locked (git worktree lock)", merging: "a git operation in progress (MERGE_HEAD)",
               secrets: "ignored files no build brings back: .env", clone: "not a linked worktree",
               bare: "not a git checkout"}
    gone = [ignored, branch, ended, plain]

    out = night(block, here, dry_run=True)
    assert all(p.exists() for p in gone) and all(f"· would delete {dc.short(p)} " in out for p in gone), out
    out = night(block, here)
    for p, why in reasons.items():
        assert p.exists() and why in kept_line(out, p), (p, why, out)
    for p in gone:
        assert not p.exists() and not (bare / "worktrees" / p.name).exists() and f"✓ {dc.short(p)} " in out, out
    listed = gitc(bare, "worktree", "list", "--porcelain")
    assert not any(f"worktree {p}\n" in listed + "\n" for p in gone), listed
    assert gitc(bare, "branch", "--list", "done") and gitc(stashed, "stash", "list"), "its branch and stashes stay"


def test_nightly_deletes_no_worktree_when_claims_or_processes_are_unreadable_or_the_pool_does_not_opt_in():
    root, bare = bare_pool("wpool2")
    one, two = slot(bare, "app-1"), slot(bare, "app-2")
    pool = {"root": "~/wpool2", "checkouts": ["app-*"], "claims": "claims.json"}
    opted = {"pools": [{**pool, "nightly_delete_days": 7}]}
    (root / "claims.json").write_text("{not json")
    dc.processes = lambda fresh=False: ""
    out = night(opted)
    assert one.exists() and two.exists(), out
    assert "running processes or a claims file not readable" in kept_line(out, one), out
    (root / "claims.json").write_text("{}")
    dc.processes = lambda fresh=False: None
    out = night(opted)
    assert one.exists() and two.exists() and "not readable" in kept_line(out, two), out
    dc.processes = lambda fresh=False: ""
    out = night({"pools": [pool]})
    assert one.exists() and two.exists() and not kept_line(out, one), "a pool without nightly_delete_days loses nothing"
    out = night({"pools": [{**pool, "nightly_delete_days": "7"}]})
    assert one.exists() and "not a whole number" in kept_line(out, one), out

    # decided, then claimed before its turn: the recheck right before the delete keeps it
    with configured(opted):
        items, _ = dc.nightly_checkouts({d: dc.repo_state(d) for d in (one, two)}, set(), "/")
        assert sorted(i["path"] for i in items) == [str(one), str(two)], items
        (root / "claims.json").write_text(json.dumps({str(one): {"pid": str(os.getpid())}}))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            went = [dc.run_item(i, False) for i in sorted(items, key=lambda i: i["path"])]
    assert went == [False, True] and one.exists() and not two.exists(), out.getvalue()
    assert [i["kept"] for i in sorted(items, key=lambda i: i["path"])] == ["a session claimed it", None], items


def test_pools_sharing_a_root_keep_their_own_build_dirs_and_a_given_config_is_not_remembered():
    root = H / "shared"
    for name in ("app-1", "web-1", "other"):
        (root / name).mkdir(parents=True)
    pools = [{"root": "~/shared", "checkouts": ["app-*"], "build_dirs": ["build"]},
             {"root": "~/shared", "checkouts": ["web-*"], "build_dirs": ["node_modules"]}]
    with configured({"pools": pools}):
        assert dc.pool_build_dirs(root / "app-1") == {"build"}
        assert dc.pool_build_dirs(root / "web-1") == {"node_modules"}
        assert dc.pool_of(root / "other") == {}
    given = TMP / "given/project.json"
    write(given, json.dumps({"disk_cleanup": {"pools": pools}}))
    before = dc.REMEMBERED.read_text() if dc.REMEMBERED.exists() else None
    argv, out = sys.argv, io.StringIO()
    try:
        sys.argv = ["disk_cleanup.py", "--config", str(given), "nightly", "--dry-run"]
        with contextlib.redirect_stdout(out):
            dc.main()
    finally:
        sys.argv = argv
        dc.configure(None, {})
    assert f"config {dc.short(given)}" in out.getvalue(), out.getvalue()
    assert (dc.REMEMBERED.read_text() if dc.REMEMBERED.exists() else None) == before


def commit(worktree, name, *extra):
    write(worktree / name, name)
    gitc(worktree, "add", ".")
    gitc(worktree, "commit", "-qm", name, *extra)


def test_nightly_keeps_a_worktree_with_an_abandoned_commit_and_deletes_one_whose_commit_was_amended():
    root, bare = bare_pool("rpool")
    base = gitc(bare, "rev-parse", "HEAD")
    abandoned = slot(bare, "app-abandoned")
    commit(abandoned, "wip.js")
    gitc(abandoned, "checkout", "-q", "--detach", base)  # the commit is left behind on no branch
    amended = slot(bare, "app-amended", "-b", "am")
    commit(amended, "first.js")
    commit(amended, "second.js", "--amend")
    gitc(bare, "update-ref", "refs/remotes/origin/am", "am")
    for p in (abandoned, amended):
        idle(p)
    dc.processes = lambda fresh=False: ""
    out = night({"pools": [{"root": "~/rpool", "checkouts": ["app-*"], "nightly_delete_days": 7}]})
    assert abandoned.exists(), out
    assert "1 commits made here and left behind on no branch or remote" in kept_line(out, abandoned), out
    assert not amended.exists() and f"✓ {dc.short(amended)} " in out, out


def test_nightly_keeps_a_worktree_whose_reflog_cannot_be_read_or_whose_rebase_was_left_behind_and_deletes_one_rebased_onto_a_pushed_branch():
    root, bare = bare_pool("rpool2")
    first, tip = gitc(bare, "rev-parse", "HEAD~1"), gitc(bare, "rev-parse", "HEAD")
    unreadable = slot(bare, "app-unreadable")
    log = admin(unreadable) / "logs/HEAD"
    assert log.is_file(), log
    left = slot(bare, "app-left", at=first)
    commit(left, "q.js")
    gitc(left, "rebase", "-q", tip)  # on a detached HEAD only the reflog keeps the rebased commit
    gitc(left, "checkout", "-q", "--detach", tip)
    rebased = slot(bare, "app-rebased", "-b", "rb", at=first)
    commit(rebased, "y.js")
    commit(rebased, "z.js")
    gitc(rebased, "rebase", "-q", tip)
    gitc(bare, "update-ref", "refs/remotes/origin/rb", "rb")
    for p in (unreadable, left, rebased):
        idle(p)
    dc.processes = lambda fresh=False: ""
    os.chmod(log, 0)
    try:
        out = night({"pools": [{"root": "~/rpool2", "checkouts": ["app-*"], "nightly_delete_days": 7}]})
    finally:
        if log.exists():
            os.chmod(log, 0o644)
    assert unreadable.exists() and "cannot read the reflog of its HEAD" in kept_line(out, unreadable), out
    assert left.exists(), out
    # q.js and its rebased copy: neither is on a branch, a remote or HEAD
    assert "2 commits made here and left behind on no branch or remote" in kept_line(out, left), out
    assert not rebased.exists() and f"✓ {dc.short(rebased)} " in out, out


def test_nightly_keeps_worktrees_that_left_behind_a_cherry_pick_or_a_merge_or_a_commit_before_a_rebase_of_another_branch_or_an_aborted_rebase_and_deletes_ones_whose_rebase_was_pushed_or_that_only_visited_commits():
    root, bare = bare_pool("rpool3")
    first, tip = gitc(bare, "rev-parse", "HEAD~1"), gitc(bare, "rev-parse", "HEAD")
    helper = slot(bare, "helper")  # outside the pool's pattern: it only makes the branches below
    for branch, at, name, text in (("ours", tip, "src.js", "ours"), ("theirs", tip, "src.js", "theirs"),
                                   ("pk", tip, "pick.js", "pick"), ("other", first, "other.js", "other")):
        gitc(helper, "checkout", "-q", "-b", branch, at)
        write(helper / name, text)
        gitc(helper, "add", ".")
        gitc(helper, "commit", "-qm", branch)
    gitc(helper, "checkout", "-q", "--detach", tip)
    picked = slot(bare, "app-picked", at=first)
    gitc(picked, "cherry-pick", "pk")
    merged = slot(bare, "app-merged", at="ours")
    gitc(merged, "merge", "-q", "--no-edit", "pk")
    resolved = slot(bare, "app-resolved", at="ours")
    with contextlib.suppress(subprocess.CalledProcessError):
        gitc(resolved, "merge", "-q", "--no-edit", "theirs")
    write(resolved / "src.js", "resolved")
    gitc(resolved, "add", ".")
    gitc(resolved, "commit", "-q", "--no-edit")
    for p in (picked, merged, resolved):
        gitc(p, "checkout", "-q", "--detach", tip)
    elsewhere = slot(bare, "app-elsewhere", at=first)
    commit(elsewhere, "e.js")
    gitc(elsewhere, "rebase", "-q", tip, "other")  # rebases another branch and leaves e.js behind
    gitc(bare, "update-ref", "refs/remotes/origin/other", "other")
    aborted = slot(bare, "app-aborted", at=first)
    write(aborted / "src.js", "aborted")
    gitc(aborted, "commit", "-qam", "aborted")
    with contextlib.suppress(subprocess.CalledProcessError):
        gitc(aborted, "rebase", "-q", "theirs")
    gitc(aborted, "rebase", "--abort")
    gitc(aborted, "checkout", "-q", "--detach", tip)
    pushed = slot(bare, "app-pushed", at=first)
    commit(pushed, "p.js")
    gitc(pushed, "rebase", "-q", tip)
    gitc(bare, "update-ref", "refs/remotes/origin/p", gitc(pushed, "rev-parse", "HEAD"))
    gitc(pushed, "checkout", "-q", "--detach", tip)
    indented = slot(bare, "app-indented", at=first)
    write(indented / "i.js", "    i")
    gitc(indented, "add", ".")
    gitc(indented, "commit", "-qm", "i")
    gitc(indented, "rebase", "-q", tip)
    write(indented / "i.js", "i")  # the pushed commit has the same change, but not the same indentation
    gitc(indented, "commit", "-qa", "--amend", "--no-edit")
    gitc(bare, "update-ref", "refs/remotes/origin/i", gitc(indented, "rev-parse", "HEAD"))
    gitc(indented, "checkout", "-q", "--detach", tip)
    # commits made elsewhere that this one only went to: a fetched pull request head, say
    fetched = [gitc(bare, "commit-tree", "HEAD^{tree}", "-p", "HEAD", "-m", f"fetched {n}") for n in (1, 2)]
    visited = slot(bare, "app-visited", at=fetched[0])
    gitc(visited, "checkout", "-q", "--detach", fetched[1])
    gitc(visited, "checkout", "-q", "--detach", tip)
    kept = (picked, merged, resolved, elsewhere, aborted, indented)
    for p in (*kept, pushed, visited):
        idle(p)
    dc.processes = lambda fresh=False: ""
    out = night({"pools": [{"root": "~/rpool3", "checkouts": ["app-*"], "nightly_delete_days": 7}]})
    for p in kept:
        assert p.exists(), (p, out)
        assert "1 commits made here and left behind on no branch or remote" in kept_line(out, p), (p, out)
    for p in (pushed, visited):
        assert not p.exists() and f"✓ {dc.short(p)} " in out, (p, out)
    assert helper.exists() and dc.short(helper) not in out, out


def test_nightly_keeps_review_worktrees_with_a_local_commit_or_a_pr_head_only_in_fetch_head_and_deletes_one_whose_pr_head_has_a_remote_ref():
    up, _ = repo("review-up", TMP / "upstreams")
    for n in (5, 6, 7):  # pull request heads whose branches the main clone never fetched, as from a fork
        sha = gitc(up, "commit-tree", "HEAD^{tree}", "-p", "HEAD", "-m", f"pr {n}")
        gitc(up, "update-ref", f"refs/pull/{n}/head", sha)
    root = H / "rvpool"
    main, slot_clone = root / "app", root / "app-1"
    for c in (main, slot_clone):
        gitc(TMP, "clone", "-q", str(up), str(c))
    gitc(main, "fetch", "-q", "origin", "refs/pull/5/head")
    gitc(main, "worktree", "add", "-q", "--detach", str(root / "app-pr5"), "FETCH_HEAD")
    for n in (6, 7):
        gitc(main, "fetch", "-q", "origin", f"+refs/pull/{n}/head:refs/remotes/pull/{n}")
        gitc(main, "worktree", "add", "-q", "--detach", str(root / f"app-pr{n}"), f"refs/remotes/pull/{n}")
    commit(root / "app-pr6", "review-fix.js")
    gitc(main, "fetch", "-q", "--prune", "origin")
    assert gitc(main, "rev-parse", "refs/remotes/pull/7"), "fetch --prune dropped the pull request ref"
    for p in (root / "app-pr5", root / "app-pr6", root / "app-pr7"):
        idle(p)
    age(slot_clone)
    dc.processes = lambda fresh=False: ""
    out = night({"pools": [{"root": "~/rvpool", "checkouts": ["app-pr[0-9]*"], "nightly_delete_days": 7}]})
    assert "1 commits on a detached HEAD, saved nowhere else" in kept_line(out, root / "app-pr6"), out
    assert "1 commits on a detached HEAD, saved nowhere else" in kept_line(out, root / "app-pr5"), out
    assert not (root / "app-pr7").exists() and f"✓ {dc.short(root / 'app-pr7')} " in out, out
    assert main.exists() and slot_clone.exists(), out
    assert f"{dc.short(main)} " not in out and dc.short(slot_clone) not in out, out


def test_orphan_apps_when_the_recorded_checkout_is_gone_and_signed_before_idle_hours_or_signed_days_ago():
    apps, here = H / ".cache/apps", H / "work/checkout"
    here.mkdir(parents=True)
    for name, top, days in (("gone-old", H / "nowhere/a", 2), ("here", here, 2), ("gone-fresh", H / "nowhere/b", 0),
                            ("legacy", None, 2), ("here-ancient", here, 20), ("legacy-ancient", None, 20)):
        (apps / name).mkdir(parents=True)
        if top:
            write(apps / name / "checkout", str(top))
        age(apps / name, time.time() - days * dc.DAY)
    with configured({"signed_apps": "~/.cache/apps"}):
        assert sorted(Path(i["path"]).name for i in dc.orphan_apps(8, 14)) == ["gone-old", "here-ancient",
                                                                              "legacy-ancient"]
        assert dc.fenced({"cat": "devices", "path": str(apps / "gone-old"), "kind": "dir"})
        assert not dc.fenced({"cat": "devices", "path": str(here), "kind": "dir"})


def test_phone_db_copies_but_the_newest_and_the_last_hour_and_their_fence():
    phones = H / ".cache/phones"
    for phone in ("p1", "p2"):
        for stamp in ("20261101-000000", "20261102-000000", "20261103-000000"):
            write(phones / phone / "db" / stamp / "app.db")
    age(phones)
    age(phones / "p2/db/20261102-000000", time.time())  # a test may still read it
    with configured({"phone_db_copies": "~/.cache/phones/*/db"}):
        got = sorted(os.path.relpath(i["path"], phones) for i in dc.db_copies())
        assert got == ["p1/db/20261101-000000", "p1/db/20261102-000000", "p2/db/20261101-000000"], got
        assert dc.fenced({"cat": "devices", "path": str(phones / "p1/db/20261101-000000"), "kind": "dir"})
        assert not dc.fenced({"cat": "devices", "path": str(phones / "p1/db"), "kind": "dir"})


def test_config_from_the_folder_upward_and_else_the_one_found_last():
    proj, other = TMP / "proj", TMP / "other"
    write(proj / ".claude/config/project.json", json.dumps({"disk_cleanup": {"signed_apps": "~/apps"}}))
    write(other / ".claude/config/project.json", json.dumps({"locale": "en"}))
    (proj / "src").mkdir()
    here = os.getcwd()
    try:
        os.chdir(proj / "src")
        assert dc.load_config() == (proj / ".claude/config/project.json", {"signed_apps": "~/apps"})
        os.chdir(other)
        assert dc.load_config()[0] == proj / ".claude/config/project.json", "a config without the block falls back"
        os.chdir("/")
        assert dc.load_config()[1] == {"signed_apps": "~/apps"}
    finally:
        os.chdir(here)


def test_gradle_versions_pinned_in_a_monorepo_subfolder_are_used_and_those_inside_dependencies_or_builds_are_not():
    def pin(where, v):
        write(H / "code/mono" / where / "gradle/wrapper/gradle-wrapper.properties",
              f"distributionUrl=https\\://services.gradle.org/distributions/gradle-{v}-bin.zip\n")
    pin("apps/mobile", "3.1")
    pin("node_modules/some-lib/android", "3.2")
    pin(".build/checkouts/lib", "3.3")
    for v in ("3.1", "3.2", "3.3"):
        (dc.GRADLE / "wrapper/dists" / f"gradle-{v}-bin").mkdir(parents=True, exist_ok=True)
    offered = {Path(i["path"]).name for i in dc.gradle_items([H / "code/mono"], 14)}
    mine = offered & {"gradle-3.1-bin", "gradle-3.2-bin", "gradle-3.3-bin"}
    assert mine == {"gradle-3.2-bin", "gradle-3.3-bin"}, mine


IDE_ROOTS = [H / "Library/Caches/Google", H / "Library/Caches/JetBrains", H / "Library/Logs/Google",
             H / "Library/Logs/JetBrains", H / ".cache/Google", H / ".cache/JetBrains"]
STUDIO = TMP / "apps/Android Studio.app/Contents/Resources/product-info.json"


def ide_world():
    """No IDE installed and no IDE folder yet: the app, Toolbox and /opt folders point into the temporary folder."""
    for d in [*IDE_ROOTS, TMP / "apps", TMP / "toolbox", TMP / "opt", H / "Applications",
              H / "Library/Application Support/Google", H / "Library/Application Support/JetBrains"]:
        shutil.rmtree(d, ignore_errors=True)
    dc.IDE_APP_DIRS, dc.IDE_TOOLBOX, dc.IDE_OPT = [TMP / "apps"], [TMP / "toolbox/apps"], TMP / "opt"
    dc.MIN_SIZE = 0
    dc.processes = lambda fresh=False: ""


def install(path, name):
    write(path, json.dumps({"name": "IDE", "dataDirectoryName": name}))


def ide_folder(root, name, ts=OLD):
    write(root / name / "data.bin")
    age(root / name, ts)
    return root / name


def ide_paths(days=14):
    return {Path(i["path"]).relative_to(H).as_posix(): i for i in dc.ide_items(days)}


def test_an_old_ide_version_is_offered_for_cache_and_log_and_the_installed_one_is_not():
    ide_world()
    install(STUDIO, "AndroidStudio2026.2.2")
    for root in ("Library/Caches/Google", "Library/Logs/Google"):
        ide_folder(H / root, "AndroidStudio2026.1.4")
        ide_folder(H / root, "AndroidStudio2026.2.2")
    found = ide_paths()
    assert set(found) == {"Library/Caches/Google/AndroidStudio2026.1.4", "Library/Logs/Google/AndroidStudio2026.1.4"}
    cache, log = found["Library/Caches/Google/AndroidStudio2026.1.4"], found["Library/Logs/Google/AndroidStudio2026.1.4"]
    assert cache["reason"].startswith("AndroidStudio2026.1.4 cache · installed: AndroidStudio2026.2.2"), cache
    assert log["reason"].startswith("AndroidStudio2026.1.4 logs · installed: AndroidStudio2026.2.2"), log
    assert cache["cat"] == "ide" and cache["auto"] and dc.fenced(cache) and dc.recheck(cache) is None


def test_ide_installs_are_found_in_home_applications_toolbox_and_opt_and_linux_cache_folders():
    ide_world()
    dc.IDE_APP_DIRS = [TMP / "apps", H / "Applications"]
    install(H / "Applications/PyCharm.app/Contents/Resources/product-info.json", "PyCharm2026.2")
    install(TMP / "toolbox/apps/IDEA-U/ch-0/262.1/IntelliJ IDEA.app/Contents/Resources/product-info.json",
            "IntelliJIdea2026.2")
    install(TMP / "toolbox/apps/WebStorm/ch-0/262.1/product-info.json", "WebStorm2026.2")
    install(TMP / "opt/goland/product-info.json", "GoLand2026.2")
    for root, name in (("Library/Caches/JetBrains", "PyCharm2025.3"), (".cache/JetBrains", "IntelliJIdea2025.3"),
                       (".cache/JetBrains", "WebStorm2025.3"), (".cache/JetBrains", "GoLand2025.3"),
                       (".cache/JetBrains", "CLion2025.3"), (".cache/JetBrains", "PyCharm2026.2")):
        ide_folder(H / root, name)
    assert set(ide_paths()) == {"Library/Caches/JetBrains/PyCharm2025.3", ".cache/JetBrains/IntelliJIdea2025.3",
                                ".cache/JetBrains/WebStorm2025.3", ".cache/JetBrains/GoLand2025.3"}, ide_paths()


def test_an_ide_product_with_no_install_found_is_not_offered():
    ide_world()
    ide_folder(H / "Library/Caches/JetBrains", "PyCharm2025.3")
    assert ide_paths() == {}, "no install at all: the scan may have missed one"
    install(STUDIO, "AndroidStudio2026.2.2")
    assert ide_paths() == {}, "another product is installed, not this one"


def test_an_ide_folder_with_a_recent_file_or_a_running_process_is_not_offered_and_one_that_changes_later_is_kept():
    ide_world()
    install(STUDIO, "AndroidStudio2026.2.2")
    busy = ide_folder(H / "Library/Caches/Google", "AndroidStudio2025.1.1")
    fresh = ide_folder(H / "Library/Logs/Google", "AndroidStudio2025.1.1")
    ok = ide_folder(H / "Library/Caches/Google", "AndroidStudio2025.2.1")
    write(fresh / "idea.log")
    assert set(ide_paths()) == {"Library/Caches/Google/AndroidStudio2025.1.1", "Library/Caches/Google/AndroidStudio2025.2.1"}
    dc.processes = lambda fresh=False: f"studio\n{busy}/index.db\n"
    assert set(ide_paths()) == {"Library/Caches/Google/AndroidStudio2025.2.1"}
    assert "running process" in dc.recheck(dc.dir_item("ide", busy, "x", days=14))
    dc.processes = lambda fresh=False: ""
    item = ide_paths()["Library/Caches/Google/AndroidStudio2025.2.1"]
    write(ok / "new.bin")
    assert "modified after the scan" in dc.recheck(item)
    assert "touched recently" in dc.recheck({k: v for k, v in item.items() if k != "mtime"})


def test_ide_config_folders_and_names_that_are_no_version_are_never_offered():
    ide_world()
    install(STUDIO, "AndroidStudio2026.2.2")
    config = ide_folder(H / "Library/Application Support/Google", "AndroidStudio2026.1.4")
    ide_folder(H / "Library/Application Support/JetBrains", "PyCharm2025.3")
    for name in ("Daemon", "Chrome", "AndroidStudio", "AndroidStudio2026", "AndroidStudio2026.1.4.bak"):
        ide_folder(H / "Library/Caches/Google", name)
    assert ide_paths() == {}
    item = {"cat": "ide", "path": str(config), "kind": "dir", "mtime": dc.mtime(config), "days": 14}
    assert not dc.fenced(item) and "fence" in dc.recheck(item)


def test_clean_deletes_a_stale_ide_folder_only_while_it_is_stale_and_inside_the_ide_folders():
    ide_world()
    install(STUDIO, "AndroidStudio2026.2.2")
    old = ide_folder(H / "Library/Caches/Google", "AndroidStudio2026.1.4")
    back = ide_folder(H / "Library/Logs/Google", "AndroidStudio2026.1.4")
    cur = ide_folder(H / "Library/Caches/Google", "AndroidStudio2026.2.2")
    items = dc.number(list(dc.ide_items(14)))
    assert len(items) == 2
    plan = TMP / "ide-plan.json"
    dc.save_plan(plan, items, argparse.Namespace())
    shutil.rmtree(TMP / "apps")
    install(STUDIO, "AndroidStudio2026.1.4")  # the old version is installed again
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        dc.clean(argparse.Namespace(plan=str(plan), all_safe=True, cat=None, ids=None, dry_run=False))
    assert old.exists() and back.exists() and "skipped" in out.getvalue(), out.getvalue()
    shutil.rmtree(TMP / "apps")
    install(STUDIO, "AndroidStudio2026.2.2")
    with contextlib.redirect_stdout(io.StringIO()):
        dc.clean(argparse.Namespace(plan=str(plan), all_safe=False, cat="ide", ids=None, dry_run=False))
    assert not old.exists() and not back.exists() and cur.exists()
    assert not dc.fenced({"cat": "ide", "path": str(H / "Library/Caches/AndroidStudio2026.1.4"), "kind": "dir"})


def waiting_pool(name, *slots, ids=True):
    """A pool of checkouts idle for 30 days with build output, and the function that writes its slots file."""
    pool, file = H / name, H / f"{name}.json"
    for n in slots:
        pushed(f"app-{n}", pool)
    spec = {"file": f"~/{name}.json", "entries": "slots", "folder": "{repo}-{id}", "repos": "repos",
            "waiting_phases": ["review", "merge"]}

    def phases(**by_id):
        file.write_text(json.dumps({"slots": {k[1:]: {"repos": ["app"], **(v if isinstance(v, dict) else {"phase": v} if v else {})}
                                              for k, v in by_id.items()}}))
    return pool, {"pools": [{"root": f"~/{name}", "checkouts": ["app-*"], "claims": spec}]}, phases


def built(checkout):
    return (checkout / "node_modules/pkg/index.js").is_file()


def build_line(out, p):
    return next((ln for ln in out.splitlines() if ln.startswith(f"  – kept the build of {dc.short(p)}: ")), "")


def test_a_slot_that_only_waits_loses_its_idle_build_like_an_unclaimed_checkout_and_every_other_slot_keeps_it():
    pool, block, phases = waiting_pool("wait1", *range(1, 10))
    app = lambda n: pool / f"app-{n}"
    for n, days in ((4, 2), (5, 30)):  # uncommitted changes
        write(app(n) / "notes.txt")
        age(app(n), time.time() - days * dc.DAY)
    os.utime(app(6) / "lib/a.js", (time.time() - 3600,) * 2)  # someone worked there an hour ago
    write(app(9) / "node_modules/pkg/index.js")  # someone built there just now
    phases(s1="review", s2="build", s3=None, s4="review", s5="merge", s6="review", s8="review", s9="review")
    dc.processes = lambda fresh=False: f"claude[7] {app(8)}/src.js"
    kept_why = {2: "a session claimed it (phase build)", 3: "a session claimed it", 4: "uncommitted changes",
                6: "used, ", 8: "a running process uses it (claude[7])", 9: "built in the last 8 h"}
    out = night(block, dry_run=True, daily=False)
    assert all(built(app(n)) for n in range(1, 10)) and out.count("would delete") == 3, out
    out = night(block, daily=False)
    assert [n for n in range(1, 10) if not built(app(n))] == [1, 5, 7], out
    for n, why in kept_why.items():
        assert f": {why}" in build_line(out, app(n)), (n, why, out)
    assert "its slot only waits (phase review)" in out, out
    assert all((app(n) / ".git/HEAD").is_file() and (app(n) / "src.js").is_file() for n in range(1, 10)), "never whole"
    assert (app(5) / "notes.txt").is_file()
    with configured(block):
        dirs = dc.pool_checkouts()
        repos, _ = dc.pool_items({d: dc.repo_state(d) for d in dirs}, dc.held(dirs), 20, "/")
        assert [r["path"] for r in repos] == [str(app(7))], "scan offers no slot's checkout whole, waiting or not"


def test_waiting_phases_free_nothing_when_missing_or_malformed_or_when_the_slots_file_is_unreadable():
    pool, block, phases = waiting_pool("wait2", 1)
    phases(s1="review")
    dc.processes = lambda fresh=False: ""
    spec = block["pools"][0]["claims"]
    for bad in ("review", [1, "review"], {"review": True}, None):
        spec["waiting_phases"] = bad
        out = night(block)
        assert built(pool / "app-1") and "a session claimed it" in build_line(out, pool / "app-1"), out
    spec["waiting_phases"] = ["review"]
    (H / "wait2.json").write_text("{not json")
    out = night(block, daily=False)
    assert built(pool / "app-1") and "cannot read a pool's claims file" in build_line(out, pool / "app-1"), out
    phases(s1="review")
    out = night(block, daily=False)
    assert not built(pool / "app-1"), out


def test_a_slot_that_leaves_its_waiting_phase_keeps_its_build_also_between_the_last_check_and_the_delete():
    pool, block, phases = waiting_pool("wait3", 1, 2, 3)
    dc.processes = lambda fresh=False: ""
    phases(s1="review", s2="review", s3="review")
    real = dc.set_aside

    def build_starts(change):
        def moved(paths):
            done = real(paths)
            change()
            return done
        dc.set_aside = moved

    with configured(block):
        items, _ = dc.idle_builds(dc.pool_checkouts(), NIGHT, "/")
        one, two, three = sorted(items, key=lambda i: i["path"])
        phases(s1="build", s2="review", s3="review")
        assert dc.run_item(one, False) is False and one["kept"] == "a session claimed it (phase build)", one
        try:
            build_starts(lambda: phases(s2="build", s3="review"))
            assert dc.run_item(two, False) is False and "phase build" in two["kept"], two
            assert built(pool / "app-2"), "its build output is back where it was"

            def starts():
                dc.processes = lambda fresh=False: f"java[9] {pool}/app-3/gradle"
                write(pool / "app-3/node_modules/new.js")
            build_starts(starts)
            assert dc.run_item(three, False) is False, three
            assert os.listdir(pool / "app-3/node_modules") == ["new.js"], "what the new build wrote stays"
        finally:
            dc.set_aside = real
            dc.processes = lambda fresh=False: ""
    assert list(dc.ASIDE.iterdir()) == [], "nothing is left aside"
    write(dc.ASIDE / "1-1/0/x")
    assert dc.lock() and not dc.ASIDE.exists(), "what a stopped run left aside goes with the next one"


def session_file(folder, name, pid, sid, start="Mon Dec 21 08:00:00 2026"):
    write(H / folder / f"{name}.json", json.dumps({"pid": pid, "sessionId": sid, "cwd": "/", "procStart": start}))


def ended_pid():
    p = subprocess.Popen(["/usr/bin/true"])
    p.wait()
    return p.pid


@contextlib.contextmanager
def open_tabs(*names, starts):
    """One running process per name, as a tab: {name: pid}. `starts`: what ps says of each pid, None for all others."""
    procs = {n: subprocess.Popen(["/bin/sleep", "600"]) for n in names}
    real = getattr(dc, "process_start", None)
    dc.process_start = lambda pid: starts.get(next((n for n, p in procs.items() if p.pid == pid), None))
    try:
        yield {n: p.pid for n, p in procs.items()}, procs
    finally:
        dc.process_start = real
        for p in procs.values():
            p.kill()
            p.wait()


def test_a_waiting_slot_keeps_its_build_while_its_session_is_open_and_loses_it_once_the_session_ended():
    pool, block, phases = waiting_pool("tabs1", *range(1, 9))
    block["pools"][0]["claims"]["sessions"] = {"field": "owner", "folders": ["~/s4/a", "~/s4/missing", "~/s4/b"]}
    slot = lambda owner, phase="review": {"phase": phase, "owner": owner}
    session_file("s4/a", "3", ended_pid(), "ended")
    write(H / "s4/a/1.key", "{not json")
    phases(s1=slot("open-a"), s2=slot("open-b", "merge"), s3=slot("ended"), s4=slot("never seen"), s5="review",
           s6=slot("ended", "build"), s7=slot(7), s8=slot(None))
    dc.processes = lambda fresh=False: ""
    kept_why = {1: "its session is open (phase review)", 2: "its session is open (phase merge)",
                6: "a session claimed it (phase build)", 7: "cannot tell whether its session is open (phase review)"}
    with open_tabs(1, 2, starts={}) as (pid, _):
        session_file("s4/a", "1", pid[1], "open-a")
        session_file("s4/b", "2", pid[2], "open-b")
        out = night(block, daily=False)
    assert [n for n in range(1, 9) if not built(pool / f"app-{n}")] == [3, 4, 5, 8], out
    for n, why in kept_why.items():
        assert build_line(out, pool / f"app-{n}").endswith(f": {why}"), (n, why, out)
    (H / "s4/b/2.json").unlink()  # both processes ended, and one left its file behind
    out = night(block, daily=False)
    assert not built(pool / "app-1") and not built(pool / "app-2") and built(pool / "app-6"), out


def test_a_waiting_slot_keeps_its_build_when_the_open_sessions_cannot_be_read_and_one_with_no_session_does_not_care():
    pool, block, phases = waiting_pool("tabs2", 1, 2)
    spec = block["pools"][0]["claims"]
    phases(s1={"phase": "review", "session": "ended"}, s2="review")
    dc.processes = lambda fresh=False: ""
    good = {"field": "session", "folders": ["~/s5"]}
    unsure = "cannot tell whether its session is open (phase review)"

    def keeps(label, both=False):
        out = night(block, dry_run=True, daily=False)
        assert build_line(out, pool / "app-1").endswith(unsure), (label, out)
        assert bool(build_line(out, pool / "app-2")) == both and out.count("would delete") == (not both), (label, out)

    for bad in ("~/s5", None, [], {"field": "session"}, {"folders": ["~/s5"]}, {"field": 1, "folders": ["~/s5"]},
                {"field": "session", "folders": "~/s5"}, {"field": "session", "folders": []},
                {"field": "session", "folders": ["~/s5", 1]}):
        spec["sessions"] = bad
        keeps(bad, both=True)
    spec["sessions"] = good
    for text in ("{not json", "[]", "{}", '{"pid": 1}', '{"sessionId": "x"}', '{"pid": "1", "sessionId": "x"}',
                 '{"pid": true, "sessionId": "x"}', '{"pid": 0, "sessionId": "x"}', '{"pid": 1, "sessionId": null}'):
        write(H / "s5/1.json", text)
        keeps(text)
    session_file("s5", "1", ended_pid(), "x")
    for path in (H / "s5/1.json", H / "s5"):
        mode = path.stat().st_mode
        path.chmod(0)
        try:
            keeps(path)
        finally:
            path.chmod(mode)
    spec["sessions"] = {**good, "folders": ["~/s5/1.json"]}
    keeps("a file in place of the folder")
    spec["sessions"] = good
    out = night(block, daily=False)
    assert not built(pool / "app-1") and not built(pool / "app-2"), out


def test_a_session_opened_after_the_check_keeps_the_build_of_its_slot_up_to_the_delete_in_scan_too():
    pool, block, phases = waiting_pool("tabs3", 1, 2, 3)
    block["pools"][0]["claims"]["sessions"] = {"field": "session", "folders": ["~/s6"]}
    phases(**{f"s{n}": {"phase": "review", "session": f"tab-{n}"} for n in (1, 2, 3)})
    session_file("s6", "3", os.getpid(), "tab-3")
    dc.processes = lambda fresh=False: ""
    real = dc.set_aside
    with configured(block):
        dirs = dc.pool_checkouts()
        offered = dc.pool_builds({d: dc.repo_state(d) for d in dirs}, [], "/", dc.midnight(0), dc.midnight(6), "", "",
                                 dc.held(dirs, builds=True))
        assert sorted(Path(i["path"]).name for i in offered) == ["app-1", "app-2"], offered
        one, two = sorted(dc.idle_builds(dirs, NIGHT, "/")[0], key=lambda i: i["path"])
        session_file("s6", "1", os.getpid(), "tab-1")
        assert dc.run_item(one, False) is False and one["kept"] == "its session is open (phase review)", one

        def reopened(paths):
            done = real(paths)
            session_file("s6", "2", os.getpid(), "tab-2")
            return done
        dc.set_aside = reopened
        try:
            assert dc.run_item(two, False) is False and "its session is open" in two["kept"], two
        finally:
            dc.set_aside = real
    assert built(pool / "app-1") and built(pool / "app-2"), "both builds are where they were"


TABS = H / ".cache/disk-cleanup/tabs.json"


def test_a_cleared_tab_keeps_its_waiting_slot_until_it_closes_or_shows_the_session_of_another_slot():
    pool, block, phases = waiting_pool("tabs4", *range(1, 10))
    file = str(H / "tabs4.json")
    block["pools"][0]["claims"]["sessions"] = {"field": "session", "folders": ["~/s7"]}
    slots = lambda **more: phases(**{f"s{n}": {"phase": "review", "session": f"chat-{n}", **more.get(f"s{n}", {})}
                                     for n in range(1, 10)})
    build = {"phase": "build"}
    dc.processes = lambda fresh=False: ""
    A, B = "Mon Dec 21 08:00:00 2026", "Tue Dec 22 09:00:00 2026"
    remembered = lambda: set(json.loads(TABS.read_text())[file])
    with open_tabs(1, 2, 3, 5, 7, 8, 9, starts={2: B, 7: A, 8: B}) as (pid, procs):
        for n in pid:
            session_file("s7", pid[n], pid[n], f"chat-{n}")
        slots(s4=build, s6=build)
        out = night(block, dry_run=True, daily=False)
        assert not TABS.exists() or file not in json.loads(TABS.read_text()), "a dry run remembers nothing"
        out = night(block, daily=False)
        assert all(built(pool / f"app-{n}") for n in range(1, 10)) and "nothing to delete" in out, out
        assert remembered() == {f"chat-{n}" for n in pid}, "written also when nothing goes, in any phase"

        session_file("s7", pid[1], pid[1], "chat-1 cleared")
        session_file("s7", pid[2], pid[2], "someone else", B)  # the pid was used again
        session_file("s7", pid[3], pid[3], "chat-4")  # cleared, then the next ticket was taken in that tab
        procs[5].kill()
        procs[5].wait()
        for n in (7, 8, 9):  # the process runs but no file names it: ps says the same start, another one, nothing
            (H / f"s7/{pid[n]}.json").unlink()
        slots(s4=build)
        before = TABS.read_text()
        out = night(block, dry_run=True, daily=False)
        assert out.count("would delete") == 5 and TABS.read_text() == before, out
        out = night(block, daily=False)
        assert [n for n in range(1, 10) if not built(pool / f"app-{n}")] == [2, 3, 5, 6, 8], out
        for n in (1, 7, 9):
            assert build_line(out, pool / f"app-{n}").endswith(": its tab is still open (phase review)"), (n, out)
        assert remembered() == {"chat-1", "chat-4", "chat-7", "chat-9"}, remembered()

        session_file("s7", pid[3], pid[3], "chat-4 cleared")
        slots()
        with configured(block):
            live = dc.claimed(builds=True)
        assert {n for n in range(1, 10) if str(pool / f"app-{n}") in live} == {1, 4, 7, 9}, \
            "the tab that moved on holds its last slot only, also once cleared again"
        slots(s1={"session": "chat-new"})
        out = night(block, daily=False)
        assert not built(pool / "app-1") and "chat-1" not in remembered(), out


def test_a_broken_memory_of_the_tabs_keeps_the_waiting_slots_for_one_run_and_is_written_again():
    pool, block, phases = waiting_pool("tabs5", 1, 2)
    file = str(H / "tabs5.json")
    block["pools"][0]["claims"]["sessions"] = {"field": "session", "folders": ["~/s8"]}
    phases(s1={"phase": "review", "session": "gone"}, s2="review")
    dc.processes = lambda fresh=False: ""
    unsure, note = "cannot tell whether its tab is still open (phase review)", "was broken"
    for bad in ("{not json", "[]", '{"x": []}', '{"x": {"s": 7}}', '{"x": {"s": [7]}}', '{"x": {"s": ["7", "A"]}}',
                '{"x": {"s": [true, "A"]}}', '{"x": {"s": [0, "A"]}}', '{"x": {"s": [7, 1]}}'):
        write(TABS, bad)
        out = night(block, dry_run=True, daily=False)
        assert build_line(out, pool / "app-1").endswith(unsure) and note in out, (bad, out)
        assert out.count("would delete") == 1 and TABS.read_text() == bad, (bad, out)
    TABS.chmod(0)
    out = night(block, daily=False)
    assert built(pool / "app-1") and not built(pool / "app-2") and note in out, out
    assert isinstance(json.loads(TABS.read_text()), dict), "the run wrote it again"
    session_file("s8", 1, os.getpid(), "gone")
    write(pool / "plan.json", json.dumps({"created": time.time(), "items": [], "config": None}))
    configure = dc.configure
    dc.configure = lambda path, found: configure(path, block)
    try:
        with configured(block), contextlib.redirect_stdout(io.StringIO()):
            dc.clean(argparse.Namespace(plan=str(pool / "plan.json"), all_safe=True, cat=None, ids=None, dry_run=False))
    finally:
        dc.configure = configure
    assert json.loads(TABS.read_text())[file] == {"gone": [os.getpid(), "Mon Dec 21 08:00:00 2026"]}, "clean updates it too"
    (H / "s8/1.json").unlink()
    TABS.unlink()
    out = night(block, daily=False)
    assert not built(pool / "app-1") and note not in out, "a missing memory is an empty one"


def test_the_start_of_a_process_is_told_in_utc_like_the_session_files_or_not_at_all():
    said = dc.process_start(os.getpid())
    age = time.time() - calendar.timegm(time.strptime(said, "%a %b %d %H:%M:%S %Y")) if said else 0
    assert 0 <= age < 3000, (said, age)
    assert dc.process_start(ended_pid()) is None


PS = "\n".join(f"{pid} {parent} {os.getuid()} {cmd}" for pid, parent, cmd in (
    (10, 1, "/sdk/adb -L tcp:5037 fork-server server --reply-fd 4"), (11, 1, "/sdk/adb logcat"),
    (12, 5, "/sdk/adb -L tcp:5037 fork-server server --reply-fd 4"), (13, 1, "/usr/bin/java GradleDaemon"),
    (14, 1, "zsh -c '/w/app-6/run'")))


def lsof(*rows):
    return "\n".join(f"p{pid}\nc{cmd}\nf{fd}\nn{path}" for pid, cmd, fd, path in rows)


def test_the_adb_server_left_with_its_cwd_in_a_checkout_holds_no_build_and_every_other_process_does():
    blob = dc.process_lines(lsof((10, "adb", "cwd", "/w/app-1"), (11, "adb", "cwd", "/w/app-2"), (12, "adb", "cwd", "/w/app-3"),
                                 (13, "java", "cwd", "/w/app-4"), (10, "adb", "4", "/w/app-5/build/a.apk"),
                                 (10, "adb", "cwd", "/w/app-7/build/outputs"), (14, "zsh", "cwd", "/")), PS)
    builds = {n for n in range(1, 9) if dc.used_by(f"/w/app-{n}", blob, builds=True)}
    assert builds == {2, 3, 4, 5, 6, 7}, builds
    assert dc.used_by("/w/app-1", blob), "the checkout as a whole is still held"
    assert dc.hold("/w/app-4", blob, (), builds=True) == "a running process uses it (java[13])"


def test_processes_count_whatever_follows_the_folder_name_and_are_unreadable_when_lsof_sees_too_few():
    row = lambda text: dc.process_lines(lsof((10, "adb", "cwd", "/"), (11, "adb", "cwd", "/"), (12, "adb", "cwd", "/")),
                                        PS + f"\n20 1 {os.getuid()} {text}")
    for text in ('sh -c "cd /w/app-1"', "java -cp /w/app-1:/lib", "make -C /w/app-1/x", "tail /w/app-1"):
        assert dc.used_by("/w/app-1", row(text)), text
    for text in ("make -C /w/app-10", "vi /w/app-1.txt", "vi /w/app-1-old/x"):
        assert not dc.used_by("/w/app-1", row(text)), text
    assert dc.used_by("/private/tmp/x", row("java -jar /tmp/x/a.jar")), "/tmp is /private/tmp"
    assert dc.process_lines(lsof((10, "adb", "cwd", "/")), PS) is None, "a sandbox hides the other processes"


def test_a_build_copied_in_with_old_dates_counts_as_new():
    pool, block, phases = waiting_pool("wait4", 1)
    phases()
    dc.processes = lambda fresh=False: ""
    dc.WRITTEN = "mc"
    try:
        out = night(block, daily=False)
    finally:
        dc.WRITTEN = "m"
    assert built(pool / "app-1") and "built in the last 8 h" in build_line(out, pool / "app-1"), out


def test_a_test_result_opened_or_a_file_deleted_in_a_build_folder_is_no_build():
    pool, block, phases = waiting_pool("wait10", 1)
    phases()
    app = pool / "app-1"
    write(app / "node_modules/logs/run.xcresult/Info.plist")
    age(app)
    write(app / "node_modules/logs/run.xcresult/database.sqlite3")
    (app / "node_modules/gone").mkdir()
    dc.processes = lambda fresh=False: ""
    out = night(block, daily=False)
    assert not (app / "node_modules").exists(), out


def test_only_one_cleanup_runs_at_a_time_and_the_second_one_says_so():
    pool, block, phases = waiting_pool("wait5", 1)
    phases()
    dc.processes = lambda fresh=False: ""
    plan = TMP / "plan-lock.json"
    with configured(block):
        dc.save_plan(plan, dc.number(dc.idle_builds(dc.pool_checkouts(), NIGHT, "/")[0]), argparse.Namespace())
    ask = argparse.Namespace(plan=str(plan), all_safe=True, cat=None, ids=None, dry_run=False)
    dc.LOCK.parent.mkdir(parents=True, exist_ok=True)
    dc._LOCK = None
    other = subprocess.Popen([sys.executable, "-c", "import fcntl, sys; f = open(sys.argv[1], 'w'); "
                              "fcntl.flock(f, fcntl.LOCK_EX); print(1, flush=True); sys.stdin.read()", str(dc.LOCK)],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        other.stdout.readline()
        out = night(block, daily=False)
        assert built(pool / "app-1") and out.count("\n") == 1 and "another cleanup is running" in out, out
        try:
            dc.clean(ask)
            raise AssertionError("clean ran next to another cleanup")
        except SystemExit as e:
            assert "another cleanup is running" in str(e), e
    finally:
        other.communicate()
    assert "✓" in night(block, daily=False) and not built(pool / "app-1")


def test_an_hourly_run_with_nothing_to_delete_writes_one_line_and_lists_what_it_keeps_only_when_that_changes():
    pool, block, phases = waiting_pool("wait6", 1, 2)
    phases(s1="build", s2="build")
    dc.processes = lambda fresh=False: ""
    out = night(block)
    assert "phase build" in build_line(out, pool / "app-1"), out
    for _ in range(2):
        out = night(block, daily=False)
        assert out.count("\n") == 1 and "nothing to delete · 2 checkouts kept" in out, out
    os.utime(pool / "app-1/src.js")
    phases(s2="build")
    first, second = night(block, daily=False), night(block, daily=False)
    assert "used" in build_line(first, pool / "app-1") and second.count("\n") == 1, (first, second)
    assert "last unattended" not in out and dc.last_unattended().startswith("less than an hour ago"), dc.last_unattended()


def test_the_last_unattended_run_is_told_in_hours_with_what_the_last_day_freed():
    now, before = time.time(), dc.NIGHTLY.read_text() if dc.NIGHTLY.exists() else None
    try:
        write(dc.NIGHTLY, json.dumps({"at": now - 5.2 * 3600, "freed": 1 << 30}))
        assert dc.last_unattended() == "5 h ago (freed 1.0 GB in the last 24 h)", "as an older version left it"
        write(dc.NIGHTLY, json.dumps({"at": now - 50 * 3600, "freed": 0, "runs": []}))
        assert dc.last_unattended() == "2 days ago (freed 0 B in the last 24 h)", dc.last_unattended()
        write(dc.NIGHTLY, json.dumps({"at": now - 7200, "freed": 0, "runs": [[now - 90000, 5 << 30], [now - 9000, 2 << 30],
                                                                             [now - 7200, 0]]}))
        assert dc.last_unattended() == "2 h ago (freed 2.0 GB in the last 24 h)", dc.last_unattended()
    finally:
        dc.NIGHTLY.unlink() if before is None else dc.NIGHTLY.write_text(before)


def test_the_log_of_the_unattended_run_loses_its_oldest_lines_past_a_megabyte_and_a_shared_log_none():
    script, config = Path(dc.__file__), TMP / "log-config.json"
    dc._LOCK = None  # this process's own lock, from the tests above
    write(config, json.dumps({"disk_cleanup": {"pools": []}}))
    for name, trimmed in (("disk-cleanup.log", True), ("cron.log", False)):
        log = TMP / name
        log.write_text("".join(f"line {n:07}\n" for n in range(100000)))
        with open(log, "a") as f:
            subprocess.run([sys.executable, str(script), "--config", str(config), "nightly"], stdout=f, check=True, cwd="/")
        text = log.read_text()
        assert text.startswith("line ") and "line 0099999\n" in text and " free" in text.splitlines()[-1], text[-200:]
        assert (len(text) < dc.LOG_MAX) is trimmed and ("line 0000000" in text) is not trimmed, (name, len(text))


def test_a_dry_run_leaves_no_trace():
    pool, block, phases = waiting_pool("wait7", 1)
    phases()
    dc.processes = lambda fresh=False: ""
    cache = dc.STATE.parent
    look = lambda: {str(p): (p.stat().st_mtime_ns, p.stat().st_size) for p in [cache, *cache.rglob("*")]}
    before = look()
    assert "would delete" in night(block, dry_run=True) and look() == before


def test_the_once_a_day_part_leaves_worktrees_and_kap_recordings_and_db_copies_to_one_run_a_day():
    root, bare = bare_pool("dpool")
    tree = slot(bare, "app-1")
    raw = KAP / ("9" * 32 + ".mp4")
    write(raw)
    age(raw)
    for name in ("one", "two"):
        write(H / "phones/p1/db" / name / "x")
        age(H / "phones/p1/db" / name)
    dc.processes = lambda fresh=False: ""
    block = {"pools": [{"root": "~/dpool", "checkouts": ["app-*"], "nightly_delete_days": 7}],
             "phone_db_copies": "~/phones/*/db"}
    dc.record_run(dc.NIGHTLY, 0, daily_at=time.time())
    out = night(block, daily=False)
    assert tree.exists() and raw.exists() and (H / "phones/p1/db/one").exists(), out
    dc.record_run(dc.NIGHTLY, 0, daily_at=time.time() - 2 * dc.DAY)
    out = night(block, daily=False)
    assert not tree.exists() and not raw.exists() and not (H / "phones/p1/db/one").exists(), out
    assert (H / "phones/p1/db/two").exists() and dc.read_run(dc.NIGHTLY)["daily_at"] > time.time() - 60, out
    struck = dc.midnight() + dc.DAILY_HOUR * 3600
    struck -= 0 if time.time() >= struck else dc.DAY
    assert dc.daily_due(struck - 60) and not dc.daily_due(struck + 60) and dc.daily_due(0)


def derived_data(name, workspace=None, days=30.0):
    import datetime
    import plistlib
    d = dc.DERIVED / name
    write(d / "Build/x.o")
    if workspace:
        used = datetime.datetime.fromtimestamp(time.time() - days * dc.DAY, datetime.timezone.utc).replace(tzinfo=None)
        (d / "info.plist").write_bytes(plistlib.dumps({"WorkspacePath": str(workspace), "LastAccessedDate": used}))
    age(d, time.time() - days * dc.DAY)
    return d


def test_derived_data_goes_with_its_slots_build_or_when_unused_and_never_while_something_writes_in_it():
    pool, block, phases = waiting_pool("wait8", 1, 2, 3)
    phases(s1="review", s2="build", s3="review")
    for n in (1, 2, 3):
        write(pool / f"app-{n}/ios/App.xcodeproj/x")
        age(pool / f"app-{n}")
        subprocess.run(["git", "-C", str(pool / f"app-{n}"), "add", "."], check=True)
        subprocess.run(["git", "-C", str(pool / f"app-{n}"), "-c", "user.name=t", "-c", "user.email=t@e", "commit", "-qm", "x"],
                       check=True, env={**os.environ, "GIT_COMMITTER_DATE": "%d +0000" % OLD})
        subprocess.run(["git", "-C", str(pool / f"app-{n}"), "update-ref", "refs/remotes/origin/main", "HEAD"], check=True)
        age(pool / f"app-{n}")
    os.utime(pool / "app-3/src.js")  # in use, so its build stays, and with it its DerivedData
    ws = lambda n: pool / f"app-{n}/ios/App.xcodeproj"
    waits, taken, active = (derived_data(f"App-{n}", ws(n), 1 if n == 1 else 30) for n in (1, 2, 3))
    gone = derived_data("Gone", H / "nowhere/x")
    shared, stale = derived_data("ModuleCache.noindex"), derived_data("Old.noindex")
    write(shared / "deep/new.pcm")
    os.utime(shared, (OLD, OLD))
    building = derived_data("Building", H / "nowhere/y")
    write(building / "Build/new.o")
    dc.processes = lambda fresh=False: ""
    try:
        out = night(block, daily=False)
        assert not built(pool / "app-1") and not waits.exists() and not gone.exists() and not stale.exists(), out
        assert taken.exists() and active.exists() and shared.exists() and building.exists(), out
        back = derived_data("Back", H / "comes-back/x")
        item = next(i for i in dc.derived_items(7) if i["path"] == str(back))
        write(H / "comes-back/x/f")
        assert dc.recheck(item) == "its project is back" and back.exists()
    finally:
        shutil.rmtree(dc.DERIVED)


def test_scan_puts_a_waiting_slots_build_among_the_ones_to_delete_and_clean_checks_its_phase_again():
    pool, block, phases = waiting_pool("wait9", 1, 2)
    phases(s1="review", s2="build")
    dc.processes = lambda fresh=False: ""
    with configured(block):
        dirs = dc.pool_checkouts()
        items = dc.pool_builds({d: dc.repo_state(d) for d in dirs}, [], "/", dc.midnight(0), dc.midnight(6), "clean", "dirty",
                               dc.held(dirs, builds=True))
        assert [i["path"] for i in items] == [str(pool / "app-1")] and "phase review" in items[0]["reason"], items
        assert dc.recheck(items[0]) is None
        phases(s1="build")
        assert dc.recheck(items[0]) == "a session claimed it (phase build)"


# ---- temp folders

def gradle_module(d, ts=OLD):
    write(d / "build.gradle.kts")
    write(d / "build/classes/A.class", "x" * 9000)
    age(d, ts)
    return d / "build"


def temp_scan(hours=24):
    """The temp rows by path, and the note."""
    dc.MIN_SIZE = 0
    items, note = dc.temp_items(hours)
    return {i["path"]: i for i in dc.number(items)}, note


def temp_clean(rows, **pick):
    plan, out = TMP / "plan-temp.json", io.StringIO()
    with open(plan, "w") as f:
        json.dump({"created": time.time(), "config": None, "args": {}, "items": list(rows.values())}, f)
    with contextlib.redirect_stdout(out):
        dc.clean(argparse.Namespace(**{"plan": str(plan), "all_safe": False, "cat": None, "ids": None, "dry_run": False, **pick}))
    return out.getvalue()


@contextlib.contextmanager
def temp_world():
    """An empty /tmp and user temp dir, and no process."""
    shutil.rmtree(dc.TMP_DIR)
    dc.TMP_DIR.mkdir()
    for p in list(KAP.iterdir()):
        shutil.rmtree(p) if p.is_dir() else p.unlink()
    dc.processes = lambda fresh=False: ""
    yield dc.TMP_DIR, KAP


def test_builds_left_in_temp_folders_are_offered_with_who_left_them_and_only_they_go():
    with temp_world() as (tmp, user):
        session = tmp / "claude-501/s/123456/scratchpad"
        one = gradle_module(session / "proj-77-fix/app")
        two = gradle_module(session / "proj-77-fix/lib", time.time() - 2 * dc.DAY)
        write(session / "run.log")
        write(session / "fix.patch")
        old_layout = gradle_module(tmp / "claude-501/-Users-me-work/0a1b2c/scratchpad/app")
        command = gradle_module(tmp / "claude-501/pr42-check")
        tool = gradle_module(user / "tool.AbC123/src")
        derived = user / "review-pr7/dd"
        write(derived / "Build/Products/x.o")
        write(derived / "info.plist")
        write(derived / "Logs/Test/run.xcresult/Info.plist")
        write(user / "web/package.json", "{}")
        write(user / "web/node_modules/p/fix.patch")
        write(user / "venv1/pyvenv.cfg")
        write(user / "venv1/bin/python")
        write(user / "cache1/CACHEDIR.TAG", dc.CACHE_TAG + "\n# a tool's")
        write(user / "cache1/a/b")
        for p in (user / "review-pr7", user / "web", user / "venv1", user / "cache1"):
            age(p)
        rows, note = temp_scan()
        why = {os.path.relpath(p, TMP): r["reason"] for p, r in rows.items()}
        proj = rows[str(session / "proj-77-fix")]
        assert sorted(proj["paths"]) == [str(one), str(two)] and proj["auto"], rows
        assert "left by Claude session 123456, proj-77" in proj["reason"] and "last used 2 days ago" in proj["reason"], proj
        assert "left by Claude session 0a1b2c" in rows[str(old_layout)]["reason"], why
        assert "left by pr42-check (a Claude session's command)" in rows[str(command)]["reason"], why
        assert "left by tool.AbC123" in rows[str(tool)]["reason"], why
        assert sorted(rows[str(derived)]["paths"]) == [str(derived / "Build"), str(derived / "info.plist")], rows
        assert {str(user / n) for n in ("web/node_modules", "venv1", "cache1")} <= set(rows) and note == "", rows
        out = temp_clean(rows, all_safe=True)
        left = sorted(str(p.relative_to(TMP)) for r in (tmp, user) for p in r.rglob("*") if p.is_file())
        assert left == sorted(["slash-tmp/claude-501/s/123456/scratchpad/" + n for n in
                               ("proj-77-fix/app/build.gradle.kts", "proj-77-fix/lib/build.gradle.kts", "run.log", "fix.patch")]
                              + ["slash-tmp/claude-501/-Users-me-work/0a1b2c/scratchpad/app/build.gradle.kts",
                                 "slash-tmp/claude-501/pr42-check/build.gradle.kts", "kap-temp/tool.AbC123/src/build.gradle.kts",
                                 "kap-temp/review-pr7/dd/Logs/Test/run.xcresult/Info.plist", "kap-temp/web/package.json"]), (left, out)


def test_a_tool_pointed_at_a_folder_with_other_files_loses_only_what_the_tool_wrote():
    with temp_world() as (tmp, _):
        for name, theirs in (("swift", ["workspace-state.json", "checkouts/A/a.swift", "arm64-apple-macosx/debug/x.o"]),
                             ("xcode", ["info.plist", "Build/x.o", "ModuleCache.noindex/m.pcm"])):
            for f in (*theirs, "notes.md", "run.log", "Sources/main.swift", "result.xcresult/Info.plist"):
                write(tmp / name / f)
        write(tmp / "no-build/build/notes.txt")  # a folder that only has the name
        write(tmp / "no-build/build.gradle")
        write(tmp / "my-node/node_modules/mine.js")  # no package.json: nothing brings it back
        write(tmp / "env/pyvenv.cfg")
        write(tmp / "env/project.py")
        write(tmp / "tagged/CACHEDIR.TAG", "not a cache")
        age(tmp)
        rows, _ = temp_scan()
        assert sorted(rows) == [str(tmp / "swift"), str(tmp / "xcode")], rows
        temp_clean(rows, all_safe=True)
        for name in ("swift", "xcode"):
            assert sorted(os.listdir(tmp / name)) == ["Sources", "notes.md", "result.xcresult", "run.log"], os.listdir(tmp / name)


def test_a_link_a_tool_makes_in_its_build_folder_goes_as_a_link_and_what_it_points_to_stays():
    with temp_world() as (tmp, _):
        write(H / "link-target/keep.txt")
        links = {"swift/debug": "out/Products/Debug", "swift/release": H / "link-target", "whole/debug": H / "link-target",
                 "xcode/Products": H / "link-target", "app/.build/debug": H / "link-target"}
        for name, files in (("swift", ("workspace-state.json", "checkouts/A/a.swift", "out/Products/Debug/x.o", ".buildSystem_debug")),
                            ("whole", ("workspace-state.json", "checkouts/A/a.swift")),
                            ("xcode", ("XCBuildData/a", "build.db", "out/x.o", "run.log"))):
            for f in files:
                write(tmp / name / f)
        app = pushed("app-1", H / "linkpool")
        write(app / ".git/info/exclude", ".build/\n")
        write(app / ".build/checkouts/a")
        for at, to in links.items():
            (app / ".build/debug" if at.startswith("app/") else tmp / at).symlink_to(to)
        age(tmp)
        rows, _ = temp_scan()
        assert sorted(rows) == [str(tmp / n) for n in ("swift", "whole", "xcode")], rows
        assert {str(tmp / n) for n in ("swift/debug", "swift/release")} <= set(rows[str(tmp / "swift")]["paths"]), rows

        def starts(paths):
            done = real(paths)
            dc.processes = lambda fresh=False: f"swift-build[5] {tmp}/swift/out"
            return done
        real, dc.set_aside = dc.set_aside, starts
        try:
            out = temp_clean({"swift": rows[str(tmp / "swift")]}, all_safe=True)
        finally:
            dc.set_aside, dc.processes = real, lambda fresh=False: ""
        assert "put back" in out and os.readlink(tmp / "swift/debug") == "out/Products/Debug", out
        out = temp_clean(rows, all_safe=True)
        assert "skipped" not in out and "✗" not in out, out
        assert os.listdir(tmp / "swift") == [".buildSystem_debug"] and os.listdir(tmp / "xcode") == ["run.log"], out
        assert not (tmp / "whole").exists(), out
        age(app)
        out = night({"pools": [{"root": "~/linkpool", "checkouts": ["app-*"], "build_dirs": [".build"]}]}, daily=False)
        assert not (app / ".build").exists() and (app / "src.js").is_file(), out
        assert sorted(os.listdir(H / "link-target")) == ["keep.txt"], ("no link was followed", os.listdir(H / "link-target"))


def test_a_temp_build_behind_a_link_and_a_link_outside_a_build_folder_are_never_deleted():
    with temp_world() as (tmp, _):
        for f in ("workspace-state.json", "checkouts/A/a.swift", "notes.md"):
            write(tmp / "job/swift" / f)
        (tmp / "job/swift/debug").symlink_to("checkouts")
        node = tmp / "real/web"
        write(node / "package.json", "{}")
        write(node / "node_modules/p/a.js")
        age(tmp)
        rows, _ = temp_scan()
        assert len(rows) == 2, rows
        swift, modules = rows[str(tmp / "job/swift")], rows[str(node / "node_modules")]
        (tmp / "job").rename(tmp / "moved")
        (tmp / "job").symlink_to(tmp / "moved")
        (tmp / "other").mkdir()
        (tmp / "other/node_modules").symlink_to(node / "node_modules")
        loose = {**modules, "path": str(tmp / "other"), "paths": [str(tmp / "other/node_modules")]}
        above = {**swift, "path": str(tmp), "paths": [str(tmp / "job/swift/debug")]}
        out = temp_clean({"a": swift, "b": loose, "c": above}, all_safe=True)
        assert out.count("skipped") == 3, out
        assert sorted(os.listdir(tmp / "moved/swift")) == ["checkouts", "debug", "notes.md", "workspace-state.json"], out
        assert (tmp / "other/node_modules").is_symlink() and (node / "node_modules/p/a.js").is_file(), out


def test_a_row_offers_only_the_parts_that_clean_takes_and_one_file_left_is_enough():
    with temp_world() as (tmp, _):
        for f in ("workspace-state.json", "checkouts/A/a.swift", "manifest.pif", "notes.md", "out/x.o"):
            write(tmp / "swift" / f)
        write(tmp / dc.KEEP, "swift/out\n")
        age(tmp)
        dc.processes = lambda fresh=False: f"git[5] {tmp}/swift/checkouts/A\nvi[6] {tmp}/swift/workspace-state.json"
        rows, _ = temp_scan()
        assert [r["paths"] for r in rows.values()] == [[str(tmp / "swift/manifest.pif")]], rows
        for r in rows.values():
            r["auto"] = True
        out = temp_clean(rows, all_safe=True)
        assert sorted(os.listdir(tmp / "swift")) == ["checkouts", "notes.md", "out", "workspace-state.json"], out


def test_a_temp_build_written_in_a_day_or_in_use_or_tracked_or_protected_is_not_offered_and_a_busy_folder_goes_by_number():
    with temp_world() as (tmp, _):
        gradle_module(tmp / "fresh/app", time.time() - 3 * 3600)
        used = gradle_module(tmp / "used/app")
        near = gradle_module(tmp / "near/app")
        gradle_module(tmp / "protected/app")
        write(tmp / "protected" / dc.KEEP, "")
        gradle_module(tmp / "deep/app")
        write(tmp / "deep/app/build/classes" / dc.KEEP, "")
        age(tmp / "deep")
        copy, g = repo("copy", tmp / "tracked")
        gradle_module(copy)
        g("add", "-f", "build/classes/A.class")
        g("commit", "-qm", "vendored")
        age(copy)
        (tmp / "link").symlink_to(near.parent)
        dc.processes = lambda fresh=False: f"java[5] {used}/x\nzsh[6] {tmp}/near"
        rows, note = temp_scan()
        assert sorted(p for p, r in rows.items() if not r.get("copy")) == [str(near)], rows
        assert not rows[str(near)]["auto"] and "⚠ only by number" in rows[str(near)]["reason"], rows
        assert "zsh[6]" in rows[str(near)]["reason"], rows
        assert note == "build folders not offered: 1 written in the last 24 h, 1 in use", note


def test_clean_leaves_a_temp_build_that_was_written_or_opened_after_the_scan_and_nothing_outside_the_temp_folders():
    with temp_world() as (tmp, _):
        written, opened, free = (gradle_module(tmp / n / "app") for n in ("written", "opened", "free"))
        home_build = gradle_module(H / "code-like/app")
        rows, _ = temp_scan()
        assert len(rows) == 3, rows
        write(written / "classes/B.class")
        dc.processes = lambda fresh=False: f"java[5] {opened}/x"
        rows["bad"] = {**rows[str(free)], "id": 9, "path": str(home_build), "paths": [str(home_build)]}
        rows["worse"] = {**rows[str(free)], "id": 10, "path": str(tmp / "opened"), "paths": [str(opened.parent)]}
        out = temp_clean(rows, all_safe=True)
        assert written.exists() and opened.exists() and home_build.exists() and not free.exists(), out
        assert out.count("outside its category's fence") == 2 and "java[5]" in out, out


def test_a_whole_repo_copy_in_temp_goes_only_by_number_and_says_what_would_be_lost():
    with temp_world() as (tmp, _):
        clone = pushed("clone", tmp / "a")
        build = gradle_module(clone / "app")
        g = lambda *a: subprocess.run(["git", "-C", str(clone), "-c", "user.name=t", "-c", "user.email=t@e", *a], check=True)
        write(clone / ".gitignore", "node_modules/\nbuild/\n")
        g("commit", "-qam", "ignore build")
        write(clone / "new.js")
        write(clone / "sources", "x")
        bare_archive = tmp / "b/export"
        for f in (".gitignore", "package.json", "src/a.js"):
            write(bare_archive / f)
        root, bare = bare_pool("tpool")
        other = slot(bare, "app-stays")
        tree = tmp / "c/tree"
        tree.parent.mkdir()
        gitc(bare, "worktree", "add", "-q", "--detach", str(tree), "HEAD")
        fake = tmp / "d/fake"  # rsync of a worktree: its .git names the original
        shutil.copytree(other, fake)
        for p in (clone, bare_archive, fake):
            age(p)
        idle(tree)
        rows, _ = temp_scan()
        copies = {p: r for p, r in rows.items() if r.get("copy")}
        assert sorted(copies) == sorted(map(str, (clone, bare_archive, tree, fake))), rows
        assert not any(r["auto"] or "⚠ only by number" not in r["reason"] for r in copies.values()), copies
        assert "it would lose: 3 modified or untracked files, 1 commits only here" in rows[str(clone)]["reason"], rows[str(clone)]
        assert "it has no .git" in rows[str(bare_archive)]["reason"], copies
        copy_of_day_before = Path(shutil.copytree(bare_archive, tmp / "e/export"))
        age(copy_of_day_before)
        assert "no file in it was written after the copy" in dc.edited(copy_of_day_before)
        write(copy_of_day_before / "src/mine.js")
        write(copy_of_day_before / "build/out.js")
        assert dc.edited(copy_of_day_before).endswith("would lose 1 files written after the copy: src/mine.js")
        shutil.rmtree(tmp / "e")
        assert "git has everything elsewhere" in rows[str(tree)]["reason"], copies
        assert "its .git is another checkout's" in rows[str(fake)]["reason"], copies
        assert rows[str(clone / "node_modules")]["auto"] if str(clone / "node_modules") in rows else build.exists()
        temp_clean(rows, all_safe=True)
        assert all(Path(p).exists() for p in copies), "never with --all-safe"
        write(bare_archive / "src/b.js")
        out = temp_clean(copies, ids=",".join(str(r["id"]) for r in copies.values()))
        assert not clone.exists() and not tree.exists() and not fake.exists() and bare_archive.exists(), out
        assert not (bare / "worktrees/tree").exists() and other.exists() and (bare / "worktrees/app-stays").exists(), out
        assert gitc(other, "status", "--porcelain") == "", "the checkout the copy was made from is whole"


def test_the_unattended_run_leaves_a_build_in_temp_alone_and_does_not_mention_it():
    with temp_world() as (tmp, user):
        builds = [gradle_module(tmp / "claude-501/s/99/scratchpad/app"), gradle_module(user / "left/app")]
        assert len(temp_scan()[0]) == 2
        for dry in (True, False):
            out = night({"temp_roots": ["~/scratch"]}, dry_run=dry)
            assert all(b.exists() for b in builds) and "scratchpad" not in out and "left" not in out, out


def test_the_config_can_add_temp_roots_but_none_that_holds_the_home_folder():
    with temp_world(), configured({"temp_roots": ["~/scratch", "/", "~", 7, "~/missing"]}):
        build = gradle_module(H / "scratch/x/app")
        assert dc.temp_roots() == [KAP, dc.TMP_DIR, H / "scratch"], dc.temp_roots()
        rows, _ = temp_scan()
        assert list(rows) == [str(build)] and dc.fenced(rows[str(build)]), rows
    assert not dc.fenced(rows[str(build)]), "without the config it is no temp folder"


def test_build_output_clears_one_checkout_now_and_never_one_someone_works_in_or_claimed():
    pool, block, phases = waiting_pool("asked", 1, 2, 3, 4, 5)
    phases(s2="build")
    app = lambda n: pool / f"app-{n}"
    write(app(3) / "notes.txt")
    write(app(1) / "node_modules/pkg/new.js")  # built a moment ago, by the caller
    mine, other = derived_data("Mine", app(1) / "src.js", 1), derived_data("Other", app(4) / "src.js", 30)
    dc.processes = lambda fresh=False: f"java[9] {app(4)}/node_modules/pkg/index.js"

    def ask(d, dry_run=False):
        out = io.StringIO()
        with configured(block), contextlib.redirect_stdout(out):
            try:
                dc.build_output(argparse.Namespace(checkout=str(d), dry_run=dry_run))
            except SystemExit as e:
                return e.code, out.getvalue()
            finally:
                dc._LOCK = None
                dc.CALLERS.clear()
    try:
        assert ask(app(1), dry_run=True)[0] == 0 and built(app(1)) and mine.exists()
        code, out = ask(app(1))
        assert code == 0 and not built(app(1)) and not mine.exists(), out
        assert (app(1) / "src.js").is_file() and (app(1) / ".git/HEAD").is_file() and other.exists(), out
        assert ask(app(1)) == (0, f"{dc.short(app(1))}: no build output\n")
        for n, why in ((2, "a session claimed it"), (3, "uncommitted changes")):
            code, out = ask(app(n))
            assert why in str(code) and built(app(n)), (n, code, out)
        code, out = ask(app(4))
        assert code == 1 and "a running process uses it (java[9])" in out and built(app(4)) and other.exists(), out
        assert "not the top folder of a git checkout" in ask(app(5) / "node_modules")[0] and built(app(5))
        block = {"pools": [{"root": "~/asked", "checkouts": ["app-*"], "claims": "claims.json"}]}
        for pid, code in ((1, "a session claimed it"), (os.getpid(), "0")):
            (pool / "claims.json").write_text(json.dumps({str(app(5)): {"pid": pid}}))
            assert code in str(ask(app(5))[0]) and built(app(5)) == (pid == 1), pid
    finally:
        shutil.rmtree(dc.DERIVED)


def test_the_session_that_asks_for_a_checkouts_build_output_does_not_hold_it_and_every_other_process_does():
    uid = os.getuid()
    files = "p7\ncclaude\nf9\nn/w/app/.claude/log\np8\ncjava\nfcwd\nn/w/app\n"
    ps = f"7 1 {uid} claude --dir /w/app\n8 7 {uid} java -jar x\n"
    assert dc.used_by("/w/app", dc.process_lines(files, ps)).startswith("claude[7]")
    dc.CALLERS.add("7")
    try:
        assert dc.used_by("/w/app", dc.process_lines(files, ps)) == "java[8] /w/app"
    finally:
        dc.CALLERS.clear()
    assert str(os.getppid()) in dc.callers() and str(os.getpid()) in dc.callers() and "1" not in dc.callers()


if __name__ == "__main__":
    try:
        for name, fn in list(globals().items()):
            if name.startswith("test_"):
                fn()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print("ok")
