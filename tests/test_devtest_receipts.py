#!/usr/bin/env python3
"""Install receipts, ledger receipts, per-app state and pack selection of device-test, without a phone.
Run: python3 tests/test_devtest_receipts.py (exit 0 = green)."""

import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zlib
from pathlib import Path
from unittest import mock

os.environ["DEVTEST_HOME"] = tempfile.mkdtemp()
os.environ["DEVTEST_PACK"] = "none"
os.environ["DEVTEST_WORKTREE"] = tempfile.mkdtemp()
os.environ["DEVTEST_OWNER"] = "tester"
_gitconfig = Path(tempfile.mkdtemp()) / "gitconfig"
_gitconfig.write_text("")
os.environ.update(GIT_CONFIG_GLOBAL=str(_gitconfig), GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="t",
                  GIT_AUTHOR_EMAIL="t@example.com", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "device-test" / "scripts"))

import devtest_android as A  # noqa: E402
import devtest_common as C  # noqa: E402
import devtest_scenario as S  # noqa: E402
import devtest_suite as Su  # noqa: E402

ONE, TWO = "com.example.one", "com.example.two"


def git(top, *args):
    return subprocess.run(["git", "-C", str(top), *args], capture_output=True, text=True, check=True).stdout.strip()


def checkout(name="app", origin=None):
    top = Path(tempfile.mkdtemp()).resolve() / name
    top.mkdir()
    git(top, "init", "-q")
    (top / "main.txt").write_text("v1\n")
    (top / ".gitignore").write_text("*.apk\n")
    git(top, "add", ".")
    git(top, "commit", "-q", "-m", "first")
    if origin:
        git(top, "remote", "add", "origin", origin)
    return top


def use_app(package):
    C.CONFIG["android"] = {"package": package, "apk": "app.apk", "build": "true"}


def png(path):
    ihdr = b"IHDR" + (1).to_bytes(4, "big") + (1).to_bytes(4, "big") + bytes([8, 0, 0, 0, 0])
    body = zlib.compress(b"\x00\x00")
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + len(ihdr[4:]).to_bytes(4, "big") + ihdr
                     + zlib.crc32(ihdr).to_bytes(4, "big") + len(body).to_bytes(4, "big") + b"IDAT" + body
                     + zlib.crc32(b"IDAT" + body).to_bytes(4, "big") + b"\x00\x00\x00\x00IEND\xaeB`\x82")
    return path


class Phone:
    """What an Android phone answers over adb: one entry per installed package."""

    def __init__(self):
        self.installed, self.clock = {}, 0

    def install(self, package, apk_bytes):
        self.clock += 1
        self.installed[package] = {"time": "2026-01-01 10:00:%02d" % self.clock, "sha": hashlib.sha256(apk_bytes).hexdigest(),
                                   "code": str(100 + self.clock)}

    def sh(self, cmd):
        package = re.search(r"(?:package|path) ([\w.]+)", cmd) or re.search(r"/data/app/([\w.]+)/base\.apk", cmd)
        name = package.group(1) if package else ""
        rec = self.installed.get(name)
        if cmd.startswith("dumpsys package"):
            return ("    versionCode=%s minSdk=24\n    versionName=1.0\n    lastUpdateTime=%s" % (rec["code"], rec["time"])
                    if rec else "")
        if cmd.startswith("pm path"):
            return "package:/data/app/%s/base.apk" % name if rec else ""
        if cmd.startswith("sha256sum"):
            return "%s  /data/app/%s/base.apk" % (rec["sha"], name) if rec else ""
        return ""


@contextlib.contextmanager
def android(phone):
    def adb(dev, *args, **kw):
        if args[0] == "install":
            phone.install(dev.app, Path(args[-1]).read_bytes())
            return subprocess.CompletedProcess(args, 0, "Success", "")
        return subprocess.CompletedProcess(args, 0, "", "")

    with mock.patch.object(A, "adb_transport", lambda serial: serial), \
            mock.patch.object(A.Android, "sh", lambda dev, cmd, timeout=60: phone.sh(cmd)), \
            mock.patch.object(A.Android, "adb", adb), \
            mock.patch.object(A.Android, "wait_other_gradle", staticmethod(lambda top, limit=0: None)):
        yield


def build_and_install(top, serial, package, phone, apk=b"apk one"):
    use_app(package)

    def gradle(command, **kw):
        (top / "app.apk").write_bytes(apk)
        return 0

    with android(phone), mock.patch.object(A.subprocess, "call", gradle), contextlib.redirect_stdout(io.StringIO()):
        dev = A.Android(serial, "p1")
        dev.build(top)
        dev.install(top)
    return dev


class FakePhone:
    """The run's phone: scenario steps are no-ops, the install checks go to a real Android driver."""

    def __init__(self, driver=None, platform="android"):
        self.alias, self.platform, self.driver = "p1", platform, driver
        self.serial = driver.serial if driver else "SERIAL9"
        self.app = driver.app if driver else ONE
        self.log = Path(tempfile.mkdtemp()) / "app.log"
        self.log.write_text("")

    def crash_check(self, since):
        pass

    def shot(self, path):
        return png(path)

    def src(self, flt=None):
        return []

    def foreground(self):
        return self.app

    def reachable(self):
        return True

    def build_info(self, top):
        return self.driver.build_info(top)

    def read_back(self):
        if not self.driver:
            raise C.Blocked("no phone behind this fake")
        return self.driver.read_back()


SCENARIO = '''
S = Scenario("DEMO-7 save offline", criteria={"AC1": "saved"})

@S.pre
def _(d):
    pass

@S.step("Tap Save", covers=["AC1"])
def _(d):
    pass

@S.step("Check the list", covers=["AC1"])
def _(d):
    pass
'''


def scenario(body=SCENARIO, name="save"):
    path = Path(tempfile.mkdtemp()) / ("%s.py" % name)
    path.write_text("from devtest_scenario import Scenario\n" + body)
    return path


def run(path, dev, top, build_check=True, repeat=1):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = S.run_scenario(path, [dev], top, repeat, None, build_check, False, tags_check=False)
    return code, out.getvalue()


def last_row():
    return json.loads(S.LEDGER.read_text().splitlines()[-1])


# ------------------------------------------------------------------------------------------------ receipts

def test_an_ios_install_is_verified_by_the_folder_devicectl_reports_and_not_after_another_install():
    import devtest_ios as I
    C.CONFIG["ios"] = {"bundle_id": ONE}
    dev = object.__new__(I.IOS)
    dev.udid, dev.alias = "UDID1", "p1"
    url = ["file:///private/var/containers/Bundle/Application/AAAA/One.app/"]

    def devicectl(cmd, **kw):
        apps = [{"bundleIdentifier": ONE, "version": "1.2", "bundleVersion": "7", "url": url[0]}]
        Path(cmd[cmd.index("--json-output") + 1]).write_text(json.dumps({"result": {"apps": apps}}))
        return subprocess.CompletedProcess(cmd, 0, "", "")

    with mock.patch.object(I, "run", devicectl):
        assert dev.read_back() == {"app_id": ONE, "version": "1.2", "build": "7", "install_url": url[0],
                                   "artifact_sha256": None}
        C.save_receipt("UDID1", ONE, {"app_id": ONE, "device_id": "UDID1", "version": "1.2", "build": "7",
                                      "install_url": url[0], "installed_at": 5.0, "artifact_sha256": "a" * 64,
                                      "source_sha": "b" * 40, "clean": True, "provenance": "devtest"})
        rec = C.install_record(dev)
        assert rec["installed_verified"] is True and rec["verified_by"] == ["install_url", "version", "build"]
        assert rec["artifact_sha256"] == "a" * 64 and rec["provenance"] == "devtest" and rec["installed_at"] == 5.0
        url[0] = "file:///private/var/containers/Bundle/Application/BBBB/One.app/"
        rec = C.install_record(dev)
    assert rec["installed_verified"] is False and rec["provenance"] == "unknown" and rec["artifact_sha256"] is None


def test_a_clean_build_run_records_a_receipt_with_full_sha_and_verified_install_and_steps_and_lease_and_frame():
    top, phone = checkout(), Phone()
    driver = build_and_install(top, "SERIAL1", ONE, phone)
    with contextlib.redirect_stdout(io.StringIO()):
        C.lease_acquire("SERIAL1", "p1", "tester", "1h", "ticket")
    receipt = C.load_receipt("SERIAL1", ONE)
    head = git(top, "rev-parse", "HEAD")
    assert receipt["source_sha"] == head and receipt["clean"] is True and "diff_sha256" not in receipt
    assert receipt["app_id"] == ONE and receipt["device_id"] == "SERIAL1" and receipt["version_code"] == "101"
    assert receipt["artifact_sha256"] == hashlib.sha256(b"apk one").hexdigest()
    with android(phone):
        code, out = run(scenario(), FakePhone(driver), top, repeat=2)
    assert code == 0, out
    row = last_row()
    assert row["verdict"] == "PASS" and row["build"] == head[:10] and row["source_sha"] == head and row["clean"] is True
    assert row["installed_verified"] is True and row["provenance"] == "devtest"
    assert row["installed_at"] == receipt["installed_at"] and row["artifact_sha256"] == receipt["artifact_sha256"]
    assert row["app_id"] == ONE and row["device_id"] == "SERIAL1" and row["installed"]["version_code"] == "101"
    assert row["started"] <= row["ended"] and receipt["installed_at"] <= row["started"]
    lease = json.loads((C.LEASES / "SERIAL1.json").read_text())
    assert {k: row["lease"][k] for k in ("alias", "owner", "note", "since", "expires")} == \
        {k: lease[k] for k in ("alias", "owner", "note", "since", "expires")}
    plan = [(s["id"], s["action"], s["covers"], s["scenario"]) for s in row["plan"]]
    assert plan == [("pre", "preconditions", [], "DEMO-7 save offline"), ("1", "Tap Save", ["AC1"], "DEMO-7 save offline"),
                    ("2", "Check the list", ["AC1"], "DEMO-7 save offline")]
    assert row["runs"] == row["passed"] == len(row["iterations"]) == 2
    for attempt in row["iterations"]:
        assert attempt["planned"] == 3 and attempt["criteria"] == row["criteria"] == {"AC1": "PASS"}
        assert [(s["id"], s["action"], s["covers"], s["scenario"]) for s in attempt["steps"]] == plan
        assert all(s["verdict"] == "PASS" for s in attempt["steps"])
    frame = Path(row["evidence"]) / "run2" / "p1" / row["frame"]
    assert hashlib.sha256(frame.read_bytes()).hexdigest() == row["frame_sha256"]
    assert row["started"] <= frame.stat().st_mtime <= row["ended"]
    assert re.fullmatch(r"\d{8}-\d{6}-save", Path(row["evidence"]).name)
    assert sum(1 for l in S.LEDGER.read_text().splitlines()
               if json.loads(l)["evidence"] == row["evidence"] and json.loads(l)["phone"] == "p1") == 1


def test_a_dirty_tree_build_records_it_with_a_diff_digest_and_the_row_says_so():
    top, phone = checkout(), Phone()
    (top / "main.txt").write_text("v2\n")
    driver = build_and_install(top, "SERIAL2", ONE, phone)
    receipt = C.load_receipt("SERIAL2", ONE)
    assert receipt["clean"] is False and re.fullmatch("[0-9a-f]{64}", receipt["diff_sha256"])
    assert receipt["source_sha"] == git(top, "rev-parse", "HEAD")
    with android(phone):
        run(scenario(), FakePhone(driver), top)
    row = last_row()
    assert row["build"].endswith("+dirty") and row["clean"] is False and row["diff_sha256"] == receipt["diff_sha256"]
    (top / "main.txt").write_text("v3\n")
    assert C.provenance(top)["diff_sha256"] != receipt["diff_sha256"]


def test_an_old_receipt_with_an_abbreviated_commit_still_passes_the_build_check_but_gives_no_full_sha():
    top, phone = checkout(), Phone()
    use_app(ONE)
    phone.install(ONE, b"old apk")
    (top / "app.apk").write_bytes(b"old apk")
    C.save_json(C.device_dir("SERIAL3") / "installed.json", {
        "worktree": str(top), "commit": git(top, "rev-parse", "--short", "HEAD"), "apk_mtime": time.time(),
        "build_started_at": 0, "installed_at": time.time() - 5, "update_time": phone.installed[ONE]["time"]})
    with android(phone):
        driver = A.Android("SERIAL3", "p1")
        code, out = run(scenario(), FakePhone(driver), top)
    assert code == 0, out
    row = last_row()
    assert row["source_sha"] is None and row["clean"] is None and row["provenance"] == "unknown"
    assert row["installed_verified"] is True and row["verdict"] == "PASS"


def test_an_app_installed_outside_devtest_is_blocked_or_marked_with_unknown_provenance():
    top, phone = checkout(), Phone()
    driver = build_and_install(top, "SERIAL4", ONE, phone)
    phone.install(ONE, b"someone else's apk")
    with android(phone):
        code, out = run(scenario(), FakePhone(driver), top)
        assert code == 2 and "not installed by devtest" in out, out
        code, out = run(scenario(), FakePhone(driver), top, build_check=False)
    assert code == 0, out
    row = last_row()
    assert row["installed_verified"] is False and row["provenance"] == "unknown"
    assert row["source_sha"] is None and row["installed_at"] is None
    assert row["installed"]["artifact_sha256"] == hashlib.sha256(b"someone else's apk").hexdigest()
    assert row["artifact_sha256"] == row["installed"]["artifact_sha256"]


def test_a_run_from_a_fake_phone_without_install_checks_still_writes_the_old_fields():
    top = checkout()
    code, out = run(scenario(), FakePhone(), top, build_check=False)
    row = last_row()
    for key in ("at", "scenario", "phone", "scenario_sha", "platform", "build", "worktree", "verdict", "criteria",
                "runs", "passed", "duration", "failed_step", "reason", "evidence", "only", "skip"):
        assert key in row, key
    assert row["installed_verified"] is False and row["provenance"] == "unknown" and row["lease"] is None


def test_two_runs_of_one_scenario_started_in_the_same_second_get_their_own_folders():
    with mock.patch.object(S.time, "time", lambda: 1797290000.0):
        first, second = S.claim_run_dir("save"), S.claim_run_dir("save")
    assert first != second and first.is_dir() and second.is_dir()
    assert re.fullmatch(r"\d{8}-\d{6}-save", second.name)


def test_a_file_edited_during_the_build_leaves_the_receipt_not_clean_and_a_commit_during_it_leaves_no_source():
    top, phone = checkout(), Phone()
    use_app(ONE)
    head = git(top, "rev-parse", "HEAD")

    def editing(command, **kw):
        (top / "app.apk").write_bytes(b"apk")
        (top / "main.txt").write_text("edited during the build\n")
        return 0

    def committing(command, **kw):
        (top / "app.apk").write_bytes(b"apk two")
        (top / "main.txt").write_text("v3\n")
        git(top, "commit", "-qam", "during the build")
        return 0

    with android(phone), contextlib.redirect_stdout(io.StringIO()):
        dev = A.Android("SERIAL10", "p1")
        with mock.patch.object(A.subprocess, "call", editing):
            dev.build(top)
            dev.install(top)
        receipt = C.load_receipt("SERIAL10", ONE)
        assert receipt["clean"] is False and receipt["source_sha"] == head and "diff_sha256" not in receipt, receipt
        (top / "main.txt").write_text("v1\n")
        with mock.patch.object(A.subprocess, "call", committing):
            dev.build(top)
            dev.install(top)
    receipt = C.load_receipt("SERIAL10", ONE)
    assert receipt["source_sha"] is None and receipt["clean"] is None and receipt["provenance"] == "unknown", receipt


def test_an_ios_file_edited_during_the_build_leaves_the_build_receipt_not_clean():
    import devtest_ios as I
    C.CONFIG["ios"] = {"bundle_id": ONE}
    top = checkout()
    app = Path(tempfile.mkdtemp()) / "One.app"
    app.mkdir()
    dev = object.__new__(I.IOS)
    dev.udid, dev.alias = "UDID2", "p1"

    def editing(ns):
        (app / "One").write_bytes(b"binary")
        (top / "main.txt").write_text("edited during the build\n")

    with mock.patch.object(I.idev, "cmd_build", editing), mock.patch.object(I.idev, "cmd_sign", lambda ns: None), \
            mock.patch.object(I.idev, "signed_app", lambda top: app):
        dev.build(top)
    receipt = C.load_json(C.build_receipt_file(dev.data, top), {})
    assert receipt["clean"] is False and receipt["source_sha"] == git(top, "rev-parse", "HEAD"), receipt


def test_a_reinstall_during_the_run_leaves_the_row_unverified_and_records_what_the_phone_had_after():
    top, phone = checkout(), Phone()
    driver = build_and_install(top, "SERIAL11", ONE, phone)
    new = hashlib.sha256(b"new apk").hexdigest()

    class Reinstalled(FakePhone):
        def crash_check(self, since):
            if phone.installed[ONE]["sha"] != new:
                phone.install(ONE, b"new apk")

    with android(phone):
        code, out = run(scenario(), Reinstalled(driver), top)
    assert code == 0, out
    row = last_row()
    assert row["installed_verified"] is False and row["verified_by"] == [] and row["provenance"] == "unknown"
    assert row["source_sha"] is None and row["clean"] is None and row["installed_at"] is None
    assert row["installed"]["version_code"] == "101" and row["installed_after"]["artifact_sha256"] == new


def test_a_failed_step_is_recorded_with_the_steps_after_it_not_run_and_no_frame():
    top = checkout()
    body = SCENARIO.replace('@S.step("Check the list", covers=["AC1"])\ndef _(d):\n    pass',
                            '@S.step("Check the list", covers=["AC1"])\ndef _(d):\n    raise AssertionError("missing row")')
    code, out = run(scenario(body), FakePhone(), top, build_check=False)
    row = last_row()
    assert row["verdict"] == "FAIL" and [s["verdict"] for s in row["iterations"][0]["steps"]] == ["PASS", "PASS", "FAIL"]
    assert "frame" not in row


# ------------------------------------------------------------------------------------------------ per-app state

def test_installing_a_second_app_on_the_phone_keeps_the_first_app_receipt():
    top, phone = checkout(), Phone()
    build_and_install(top, "SERIAL5", ONE, phone, b"one")
    build_and_install(top, "SERIAL5", TWO, phone, b"two")
    use_app(ONE)
    with android(phone):
        info = A.Android("SERIAL5", "p1").build_info(top)
    assert "build ok" in info


def test_two_checkouts_with_the_same_folder_name_keep_their_own_build_receipt():
    phone = Phone()
    first, second = checkout("app"), checkout("app")
    use_app(ONE)
    gradle = lambda command, **kw: (Path(kw["cwd"]) / "app.apk").write_bytes(Path(kw["cwd"]).parent.name.encode()) and 0
    with android(phone), mock.patch.object(A.subprocess, "call", gradle), contextlib.redirect_stdout(io.StringIO()):
        dev = A.Android("SERIAL6", "p1")
        dev.build(first)
        dev.build(second)
        dev.install(first)
    assert json.loads((C.device_dir("SERIAL6") / "installed.json").read_text())["build_started_at"] > 0


def test_the_log_capture_of_one_app_is_not_reused_for_another_app():
    sleeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", "logcat", "SERIAL7"])
    started = []

    def popen(args, **kw):
        started.append(args)
        return sleeper

    try:
        with android(Phone()), mock.patch.object(A.Android, "uid", lambda dev: "10%d" % len(dev.app)), \
                mock.patch.object(A.subprocess, "Popen", popen), mock.patch.object(A.time, "sleep", lambda s: None):
            use_app(ONE)
            one = A.Android("SERIAL7", "p1")
            one.ensure_capture()
            first_log = one.log
            use_app(TWO + ".longer")
            two = A.Android("SERIAL7", "p1")
            assert first_log != two.log
            two.ensure_capture()
            assert len(started) == 2 and "--uid=10%d" % len(TWO + ".longer") in started[1]
    finally:
        sleeper.kill()


def test_a_log_mark_of_one_app_is_not_seen_by_another_app_on_the_same_log():
    log = Path(tempfile.mkdtemp()) / "console.log"
    log.write_text("one\n")
    C.set_mark("SERIAL8", log, "launch", app=ONE)
    try:
        C.mark_offset("SERIAL8", log, "launch", app=TWO)
        raise AssertionError("a mark set by another app was used")
    except C.Blocked as e:
        assert "unknown mark" in str(e)
    assert C.mark_offset("SERIAL8", log, "launch", app=ONE) == 4


def test_the_suite_report_reads_only_rows_of_the_app_under_test_and_old_rows_without_an_app():
    use_app(ONE)
    base = {"scenario": "save", "phone": "p1", "build": "abcdef1234", "platform": "android", "verdict": "PASS",
            "criteria": {"AC1": "PASS"}, "at": "2026-01-01T10:00:00"}
    S.LEDGER.parent.mkdir(parents=True, exist_ok=True)
    before = S.LEDGER.read_text() if S.LEDGER.exists() else ""
    S.LEDGER.write_text(before + "".join(json.dumps(r) + "\n" for r in (
        dict(base, app_id=ONE), dict(base, app_id=TWO, verdict="FAIL"), dict(base, reason="old row"))))
    rows = Su.entries("abcdef1234")
    assert [r.get("app_id") for r in rows] == [ONE, None]


# ------------------------------------------------------------------------------------------------ pack selection

def packs(**named):
    root = Path(tempfile.mkdtemp())
    for name, conf in named.items():
        (root / name).mkdir()
        (root / name / "pack.json").write_text(json.dumps(conf))
    return root


def raises(exc, fn, *args, **kw):
    try:
        fn(*args, **kw)
    except exc as e:
        return str(e)
    raise AssertionError("%s not raised" % exc.__name__)


def test_two_packs_select_the_one_declaring_the_worktree_origin_and_block_on_another_worktree():
    root = packs(shop={"repos": ["acme/shop-app"], "default_env": "a"}, bank={"repos": ["Acme/Bank"], "default_env": "b"})
    shop = checkout(origin="git@github.com:acme/shop-app.git")
    bank = checkout(origin="https://github.com/acme/bank.git")
    other = checkout(origin="git@github.com:acme/other.git")
    assert C.load_pack({}, root, top=shop) == (root / "shop", {"repos": ["acme/shop-app"], "default_env": "a"})
    assert C.load_pack({}, root, top=bank)[0] == root / "bank"
    why = raises(C.Blocked, C.load_pack, {}, root, top=other)
    assert "acme/other" in why and "bank" in why and "shop" in why
    assert "bank" in raises(C.Blocked, C.load_pack, {}, root, top=Path(tempfile.mkdtemp()))
    assert C.load_pack({"pack": "bank"}, root, top=shop)[0] == root / "bank"
    assert C.load_pack({}, root, named="bank", top=shop)[0] == root / "bank"


def test_two_packs_declaring_the_same_repo_block_and_name_both():
    root = packs(shop={"repos": ["acme/shop"]}, copy={"repos": ["acme/shop"]})
    why = raises(C.Blocked, C.load_pack, {}, root, top=checkout(origin="git@github.com:acme/shop.git"))
    assert "copy" in why and "shop" in why


def test_a_pack_that_does_not_fit_the_worktree_lends_only_the_phone_keys_every_candidate_agrees_on():
    phones = {"p1": "SERIALA", "p2": "SERIALB"}
    root = packs(shop={"repos": ["acme/shop"], "state_dir": "/s", "phones": phones, "android": {"package": ONE},
                       "ios": {"state_dir": "/i", "bundle_id": ONE}},
                 bank={"repos": ["acme/bank"], "state_dir": "/s", "phones": dict(phones, p2="OTHER"), "notifier": "n",
                       "android": {"package": TWO}, "ios": {"state_dir": "/i"}})
    folder, conf, why = C.choose_pack({"default_env": "x"}, root, top=Path(tempfile.mkdtemp()))
    assert folder is None and "bank" in why and "shop" in why
    assert conf == {"state_dir": "/s", "phones": {"p1": "SERIALA"}, "ios": {"state_dir": "/i"}, "default_env": "x"}, conf
    folder, conf, why = C.choose_pack({}, root, top=checkout(origin="git@github.com:acme/shop.git"))
    assert folder == root / "shop" and why == "" and conf["android"]["package"] == ONE
    single = packs(shop={"repos": ["acme/shop"], "phones": phones, "android": {"package": ONE}})
    folder, conf, why = C.choose_pack({}, single, top=Path(tempfile.mkdtemp()))
    assert folder is None and "shop" in why and conf == {"phones": phones}, conf


REPO = Path(__file__).resolve().parents[1]


def skills_copy(**named):
    """This repo's device-test and tested scripts in a folder of their own, with fixture packs beside them."""
    root = Path(tempfile.mkdtemp()).resolve()
    ignore = shutil.ignore_patterns("__pycache__")
    for part in ("skills/device-test/scripts", "skills/tested/scripts", "shared"):
        shutil.copytree(REPO / part, root / part, ignore=ignore)
    for name, conf in named.items():
        (root / "skills/device-test/packs" / name).mkdir(parents=True)
        (root / "skills/device-test/packs" / name / "pack.json").write_text(json.dumps(conf))
    return root


def outside(args, cwd, **extra):
    env = {k: v for k, v in os.environ.items() if k not in ("DEVTEST_PACK", "DEVTEST_WORKTREE", "DEVTEST_HOME")}
    return subprocess.run([sys.executable, *map(str, args)], cwd=str(cwd), env=dict(env, **extra), capture_output=True,
                          text=True, timeout=120)


def two_packs(state):
    phones = {"p1": "SERIALA"}
    return skills_copy(shop={"repos": ["acme/shop"], "state_dir": str(state), "phones": phones,
                             "android": {"package": ONE}, "accessories": {"cam": "CAM1"}},
                       bank={"repos": ["acme/bank"], "state_dir": str(state), "phones": phones,
                             "android": {"package": TWO}})


def test_two_packs_and_a_folder_outside_their_repos_keep_lease_status_working_and_block_app_commands_naming_both():
    state = Path(tempfile.mkdtemp()) / "state"
    (state / "leases").mkdir(parents=True)
    (state / "leases" / "SERIALA.json").write_text(json.dumps(
        {"owner": "someone", "alias": "p1", "note": "n", "since": time.time(), "expires": time.time() + 3600}))
    root, here = two_packs(state), Path(tempfile.mkdtemp())
    scripts = root / "skills/device-test/scripts"
    r = outside([scripts / "devtest.py", "lease", "status"], here)
    assert r.returncode == 0 and re.search(r"p1\s+SERIALA\s+someone", r.stdout) and "cam" not in r.stdout, \
        r.stdout + r.stderr
    r = outside([scripts / "devtest.py", "lint"], here)
    assert r.returncode == 2 and "bank" in r.stdout + r.stderr and "shop" in r.stdout + r.stderr, r.stdout + r.stderr
    probe = ("import sys\nsys.path.insert(0, %r)\nimport devtest_common as C\nprint(C.need('state_dir'))\n"
             "try:\n    C.app_id('android')\nexcept C.Blocked as e:\n    print('BLOCKED', e)\n" % str(scripts))
    r = outside(["-c", probe], here)
    assert r.returncode == 0 and r.stdout.startswith("%s\nBLOCKED" % state) and "bank" in r.stdout and "shop" in r.stdout, \
        r.stdout + r.stderr


def test_tested_reads_the_pack_of_the_repo_it_is_given_and_not_of_the_folder_it_runs_in():
    state = Path(tempfile.mkdtemp()) / "state"
    root = two_packs(state)
    shop, bank = checkout(origin="git@github.com:acme/shop.git"), checkout(origin="git@github.com:acme/bank.git")
    base = git(bank, "rev-parse", "HEAD")
    (bank / "main.txt").write_text("v2\n")
    git(bank, "commit", "-qam", "second")
    row = {"phone": "SERIALA", "build": git(bank, "rev-parse", "HEAD")[:10], "platform": "android", "verdict": "PASS",
           "criteria": {"AC1": "PASS"}, "at": "2026-01-01T10:00:00"}
    state.mkdir(parents=True)
    (state / "ledger.jsonl").write_text(json.dumps(dict(row, scenario="DEMO-7 shop", app_id=ONE)) + "\n"
                                        + json.dumps(dict(row, scenario="DEMO-8 bank", app_id=TWO)) + "\n")
    for cwd in (shop, Path(tempfile.mkdtemp())):
        for repo in (["--repo", bank], ["--repo=%s" % bank], ["--rep", bank], ["--repo", shop, "--repo=%s" % bank]):
            r = outside([root / "skills/tested/scripts/tested.py", *repo, "--base", base], cwd)
            assert r.returncode == 0 and "DEMO-8 bank" in r.stdout and "DEMO-7" not in r.stdout \
                and "p1 ·" in r.stdout, "%s: %s" % (repo, r.stdout + r.stderr)


def two_packs_with_a_scenario_each():
    """(devtest.py, the shop clone, the bank clone): lint names the scenario of the pack that loaded."""
    root = two_packs(Path(tempfile.mkdtemp()) / "state")
    for name in ("shop", "bank"):
        folder = root / "skills/device-test/packs" / name / "scenarios"
        folder.mkdir()
        (folder / ("only_%s.py" % name)).write_text("CRITERIA = {}\n")
    return (root / "skills/device-test/scripts/devtest.py", checkout("shop", "git@github.com:acme/shop.git"),
            checkout("bank", "git@github.com:acme/bank.git"))


def test_devtest_loads_the_pack_of_the_worktree_option_however_argparse_lets_it_be_written():
    devtest, shop, bank = two_packs_with_a_scenario_each()
    wrong = []
    for form in (["--worktree", shop], ["--worktree=%s" % shop], ["--work", shop], ["--w=%s" % shop],
                 ["--worktree", bank, "--worktree", shop], ["--worktree", bank, "--work=%s" % shop],
                 ["--device", "p1", "--worktree=%s" % shop, "--owner", "me"], ["--worktree=~/shop"]):
        r = outside([devtest, *form, "lint"], bank, HOME=str(shop.parent))
        if r.returncode or "only_shop" not in r.stdout or "only_bank" in r.stdout:
            wrong.append("%s: %s" % (" ".join(map(str, form)), (r.stdout + r.stderr).strip()[-200:]))
    assert not wrong, wrong
    r = outside([devtest, "lint"], bank)
    assert r.returncode == 0 and "only_bank" in r.stdout, r.stdout + r.stderr


def test_a_worktree_written_after_the_command_belongs_to_the_command_and_does_not_choose_the_pack():
    devtest, shop, bank = two_packs_with_a_scenario_each()
    probe = ("import sys\nsys.path.insert(0, %r)\nsys.argv = ['devtest.py', 'baa', 'open', '--worktree', %r, 'x']\n"
             "import devtest\nimport devtest_common\nprint(devtest_common.PACK.name)\n" % (str(devtest.parent), str(shop)))
    r = outside(["-c", probe], bank)
    assert r.stdout == "bank\n", r.stdout + r.stderr


def test_a_pack_chosen_from_another_folder_than_the_worktree_is_blocked_and_names_both():
    devtest, shop, bank = two_packs_with_a_scenario_each()
    probe = ("import sys\nsys.path.insert(0, %r)\nsys.argv = ['devtest.py', '--worktree', %r, 'lint']\n"
             "import devtest\nsys.argv[2] = %r\nsys.exit(devtest.main())\n" % (str(devtest.parent), str(bank), str(shop)))
    for r in (outside(["-c", probe], bank), outside([devtest, "lint"], bank, DEVTEST_WORKTREE=str(shop))):
        assert r.returncode == 2 and "BLOCKED" in r.stdout and str(shop) in r.stdout and str(bank) in r.stdout, \
            r.stdout + r.stderr
    r = outside([devtest, "lint"], shop, DEVTEST_WORKTREE=str(shop))
    assert r.returncode == 0 and "only_shop" in r.stdout, r.stdout + r.stderr
    r = outside([devtest, "lease", "status"], bank, DEVTEST_WORKTREE=str(shop))
    assert r.returncode == 0 and "SERIALA" in r.stdout, r.stdout + r.stderr


def test_the_usage_errors_of_the_command_line_still_come_from_the_real_parser_and_once():
    devtest, shop, bank = two_packs_with_a_scenario_each()
    for args, says in ((["--worktree"], "expected one argument"), ([], "required: cmd"),
                       (["--worktree=%s" % shop, "nope"], "invalid choice"), (["--bogus", "lint"], "--bogus")):
        r = outside([devtest, *args], bank)
        assert r.returncode == 2 and says in r.stderr and r.stderr.count("error:") == 1, "%s: %s" % (args, r.stderr)
    r = outside([devtest, "--help"], bank)
    assert r.returncode == 0 and "--worktree WORKTREE" in r.stdout and "p1" in r.stdout, r.stdout[-600:] + r.stderr


def test_one_undeclared_pack_still_loads_for_any_worktree():
    root = packs(shop={"default_env": "a"})
    assert C.load_pack({}, root, top=checkout(origin="git@github.com:acme/whatever.git"))[0] == root / "shop"
    assert C.load_pack({}, root, top=Path(tempfile.mkdtemp()))[0] == root / "shop"


if __name__ == "__main__":
    failed = []
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try:
                fn()
            except Exception as e:  # report every test, so a red run shows each failure
                failed.append("%s: %s: %s" % (name, type(e).__name__, str(e)[:300]))
    print("\n".join(failed) if failed else "ok")
    sys.exit(1 if failed else 0)
