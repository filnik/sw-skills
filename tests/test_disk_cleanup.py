#!/usr/bin/env python3
"""Tests for skills/disk-cleanup/scripts/disk_cleanup.py on a throwaway HOME. Run: python3 tests/test_disk_cleanup.py
(exit 0 = green). Nothing outside the temporary folder is read for deletion or deleted."""
import argparse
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
        assert in_use == {str(taken)}, "a claim whose session ended reserves nothing"
        repos, kept = dc.pool_items({d: dc.repo_state(d) for d in dirs}, in_use, 20, "/")
        assert sorted(Path(r["path"]).name for r in repos) == ["slot-clean", "slot-ended"], repos
        assert all(r["auto"] for r in repos)
        why = {d.name: w for d, w in kept}
        assert why["slot-dirty"].startswith("1 modified or untracked files"), why
        assert why["slot-taken"].startswith("a running process uses it"), why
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
        assert dc.claimed() == set(), "no slots file: nothing reserved"
        slots.write_text(json.dumps({"slots": {"1": {"repos": ["app"]}, "2": {"repos": ["app", "web"]}},
                                     "released_units": {"3": {"repos": ["app"]}}}))
        want = {str(pool / n) for n in ("app-1", "app-2", "web-2")}
        assert dc.claimed() == want, dc.claimed()
        dirs = dc.pool_checkouts()
        assert dc.held(dirs) == want
        states = {d: dc.repo_state(d) for d in dirs}
        repos, kept_dirs = dc.pool_items(states, dc.held(dirs), 20, "/")
        assert [Path(r["path"]).name for r in repos] == ["app-3"], "a slot's checkouts stay whole"
        builds = dc.pool_builds(states, [], "/", dc.midnight(0), dc.midnight(6), "", "", dc.held(dirs))
        assert [Path(b["path"]).name for b in builds] == ["app-3"], "and keep their build output"
        assert dc.busy_now(pool / "app-2") == "a running process uses it, or a session claimed it"
        slots.write_text("{not json")
        assert dc.claimed() is None and dc.held(dirs) is None, "an unreadable file reserves everything"
        slots.write_text(json.dumps({"slots": ["x"]}))
        assert dc.claimed() is None
        slots.write_text(json.dumps({"slots": {"../x": {"repos": ["app"]}, "4": {"repos": ["a/b"]}}}))
        assert dc.claimed() == set(), "an entry cannot name a folder outside the pool"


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
    assert dc.recheck(by["build-three"]) == "a running process uses it, or a session claimed it"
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
                           kap_exported_days=2, dry_run=False)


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


def night(block, cwd=None, dry_run=False):
    out, here = io.StringIO(), os.getcwd()
    try:
        os.chdir(cwd or TMP)
        with configured(block), contextlib.redirect_stdout(out):
            dc.nightly(argparse.Namespace(**{**vars(NIGHT), "dry_run": dry_run}))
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
    dc.processes = lambda fresh=False: f"{held}/src.js"
    block = {"pools": [{"root": "~/wpool", "checkouts": ["app-*", ".app.git"], "claims": "claims.json",
                        "nightly_delete_days": 7}]}
    reasons = {dirty: "1 modified or untracked files", untracked: "1 modified or untracked files",
               unpushed: "1 commits on topic not on any remote", stashed: "1 stashes made here",
               claimed: "a running process uses it, or a session claimed it",
               held: "a running process uses it, or a session claimed it", here: "the folder this session runs in",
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
    assert one.exists() and two.exists() and "kept" not in out, "a pool without nightly_delete_days loses nothing"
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
    assert "a running process uses it, or a session claimed it" in out.getvalue()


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


if __name__ == "__main__":
    try:
        for name, fn in list(globals().items()):
            if name.startswith("test_"):
                fn()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print("ok")
