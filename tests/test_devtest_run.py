#!/usr/bin/env python3
"""The device-test runner without a phone or a pack. Run: python3 tests/test_devtest_run.py (exit 0 = green)."""

import contextlib
import io
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest import mock

os.environ["DEVTEST_HOME"] = tempfile.mkdtemp()
os.environ["DEVTEST_PACK"] = "none"
os.environ["DEVTEST_WORKTREE"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "device-test" / "scripts"))

import devtest  # noqa: E402
import devtest_android as A  # noqa: E402
import devtest_common as C  # noqa: E402
import devtest_plan as P  # noqa: E402
import devtest_scenario as S  # noqa: E402
import devtest_suite as Su  # noqa: E402


class FakePhone:
    app = "com.example.app"

    def __init__(self, platform="android"):
        self.alias, self.platform = "fake", platform
        self.log = Path(tempfile.mkdtemp()) / "app.log"
        self.log.write_text("")
        self.on_screen = {"screen.home"}
        self.front, self.online = self.app, True

    def say(self, line):
        with open(self.log, "a") as f:
            f.write(line + "\n")

    def screens(self, nodes=None):
        return sorted(s for s in self.on_screen if s.startswith("screen."))

    def visible(self, sel, timeout=0):
        return sel in self.on_screen

    def node(self, sel, timeout=0):
        return None

    def launch(self, env=None, wait_screen=None, restart=False, timeout=90):
        return "launched"

    def crash_check(self, since):
        pass

    def ensure_capture(self):
        pass

    def shot(self, path):
        path.write_bytes(b"png")
        return path

    def src(self, flt=None):
        return ["SCREENS: screen.home"]

    def foreground(self):
        return self.front

    def reachable(self):
        return self.online

    def build_info(self, top):
        return "build ok"

    def stop(self):
        pass


def scenario(body):
    path = Path(tempfile.mkdtemp()) / "demo.py"
    path.write_text("from devtest_scenario import Scenario\n" + body)
    return path


def run(path, phone=None, expect_fail=None, **kw):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = S.run_scenario(path, [phone or FakePhone()], Path(tempfile.mkdtemp()), 1, expect_fail, False, False,
                              tags_check=False, **kw)
    return code, out.getvalue()


VERDICTS = '''
S = Scenario("DEMO-1 demo", criteria={"AC1": "save logs it", "AC2": "debug only", "AC3": "hardware", "AC4": "button"})

@S.step("save logs it", covers=["AC1"])
def _(d):
    m = d.mark()
    d.dev.say("I/app: saved ok")
    d.expect_log(r"saved ok", since=m, timeout=2)

@S.step("cannot be seen here", covers=["AC2"])
def _(d):
    d.unverified("AC2", "debug-only line")

S.skip("AC3", "needs hardware")

@S.step("the button shows", covers=["AC4"])
def _(d):
    d.expect_visible("form.button", timeout=0)
'''


def test_verdict_and_criteria_and_evidence_on_fail():
    code, out = run(scenario(VERDICTS))
    assert code == 1, out
    verdict = next(l for l in out.splitlines() if l.startswith("VERDICT"))
    assert "VERDICT fake FAIL" in verdict and "step 3" in verdict, verdict
    assert "AC1 PASS" in verdict and "AC2 N/A on android (debug-only line)" in verdict, verdict
    assert "AC3 SKIP (needs hardware)" in verdict and "AC4 FAIL" in verdict, verdict
    evidence = next(l for l in out.splitlines() if "evidence:" in l).split("evidence: ")[1]
    folder = Path(evidence.split("/step-3")[0])
    assert {"step-3.log", "step-3.png", "step-3.ui.txt"} <= {p.name for p in folder.iterdir()}, evidence
    entry = json.loads(S.LEDGER.read_text().splitlines()[-1])
    assert (entry["verdict"], entry["failed_step"], entry["criteria"]["AC1"]) == ("FAIL", "3", "PASS")
    assert (entry["scenario"], entry["phone"], entry["platform"]) == ("demo", "fake", "android")


GROUPED = '''
S = Scenario("Shared start", criteria={"AC1": "opens", "AC2": "stays open"})

@S.step("Open", covers=["AC1"], scenario="Open the home screen")
def _(d):
    d.expect_visible("screen.home", timeout=0)

@S.step("Check again", covers=["AC2"], scenario="Keep the home screen open")
def _(d):
    d.expect_visible("screen.home", timeout=0)
'''


def test_steps_record_their_own_scenario_titles():
    code, out = run(scenario(GROUPED))
    assert code == 0, out
    entry = json.loads(S.LEDGER.read_text().splitlines()[-1])
    assert entry["scenario"] == "demo"
    assert [s["scenario"] for s in entry["plan"]] == ["Open the home screen", "Keep the home screen open"]
    assert entry["iterations"][0]["steps"] == [dict(s, verdict="PASS") for s in entry["plan"]]


def test_bad_step_scenario_titles_are_refused_before_resolving_a_phone():
    for covers, title, reason in [
        ('["AC1"]', "", "nonblank printable"),
        ('["AC1"]', "   ", "nonblank printable"),
        ('["AC1"]', "a\nb", "nonblank printable"),
        ('["AC1"]', 123, "nonblank printable"),
        ("[]", "Setup", "covers no criteria"),
    ]:
        body = GROUPED.replace('covers=["AC1"], scenario="Open the home screen"',
                               f"covers={covers}, scenario={title!r}")
        argv = ["devtest", "--worktree", str(C.PACK_TOP), "run", str(scenario(body))]
        out = io.StringIO()
        with mock.patch.object(sys, "argv", argv), mock.patch.object(devtest, "make_device") as device, \
                contextlib.redirect_stdout(out):
            code = devtest.main()
        device.assert_not_called()
        assert code == 3 and "SCENARIO ERROR" in out.getvalue() and reason in out.getvalue(), out.getvalue()


def test_absence_needs_presence():
    lonely = 'S = Scenario("x")\n@S.step("no popup")\ndef _(d):\n    d.expect_absent("popup", settle=0)\n'
    code, out = run(scenario(lonely))
    assert code == 3 and "never seen present" in out, out
    paired = '''S = Scenario("x")
@S.step("no error yet")
def _(d):
    m = d.mark()
    d.dev.say("I/app: alive")
    d.expect_no_log(r"boom", since=m, within=0)
@S.step("then the error")
def _(d):
    m = d.mark()
    d.dev.say("E/app: boom")
    d.expect_log(r"boom", since=m, timeout=1)
'''
    code, out = run(scenario(paired))
    assert code == 0 and "VERDICT fake PASS" in out, out


def test_red_proof():
    red = '''S = Scenario("x", criteria={"AC1": "fixed"})
@S.step("setup")
def _(d):
    pass
@S.step("the bug", covers=["AC1"])
def _(d):
    assert False, "still broken"
'''
    code, out = run(scenario(red), expect_fail="2")
    assert code == 0 and "RED OK" in out, out
    code, out = run(scenario(red), expect_fail="1")
    assert code == 1 and "RED MISSING" in out, out


def test_fail_turns_blocked_when_the_phone_is_at_fault():
    failing = 'S = Scenario("x")\n@S.step("tap")\ndef _(d):\n    d.expect_visible("gone", timeout=0)\n'
    phone = FakePhone()
    phone.online = False
    code, out = run(scenario(failing), phone)
    assert code == 2 and "disconnected during the step" in out, out
    phone = FakePhone()
    phone.front = "com.android.systemui"
    code, out = run(scenario(failing), phone)
    assert code == 2 and "in front of the app" in out, out


def test_validate_and_select():
    sc = S.Scenario("x", criteria={"AC1": "a", "AC2": "b"})
    sc.step("one", covers=["AC1"])(lambda d: None)
    try:
        sc.validate()
        raise AssertionError("AC2 uncovered must be an error")
    except S.ScenarioError as e:
        assert "AC2" in str(e)
    sc.step("two", covers=["AC2"])(lambda d: None)
    sc.step("three")(lambda d: None)
    sc.validate()
    sc.select(only=["AC2"])
    assert [bool(s["off"]) for s in sc.steps] == [True, False, False]  # a step that covers nothing stays
    sc.select(skip=["3"])
    assert [bool(s["off"]) for s in sc.steps] == [True, False, True]


def test_scaffold_from_plan_is_an_error_until_written():
    plan = """Ticket: SHOP-12 · Cart keeps items
Scenario: new SHOP-12.py
Setup: logged in, empty cart
Checks (one per line, keep the IDs):
  AC1 add two items and restart → the cart shows 2 (tag cart.count)
  AC2 remove one -> log "cart saved"
Not to test: payment (no test card)
"""
    parsed = P.parse_plan(plan)
    assert parsed["out"] == "SHOP-12.py" and parsed["title"] == "SHOP-12 Cart keeps items"
    assert parsed["checks"] == [("AC1", "add two items and restart", "the cart shows 2 (tag cart.count)"),
                                ("AC2", "remove one", 'log "cart saved"')]
    out, source = P.scaffold(plan)
    path = Path(tempfile.mkdtemp()) / "SHOP-12.py"
    path.write_text(source)
    S.load(path).validate()  # every check is covered by its step
    code, text = run(path)
    assert code == 3 and "step not written yet: AC1" in text, text


def test_dump_caller_names_the_outer_and_inner_flow_and_else_the_driver_call():
    ns, flows = {}, os.path.join(tempfile.mkdtemp(), "flows")
    exec(compile("def open_item(f):\n    return f()\n", os.path.join(flows, "nav.py"), "exec"), ns)
    exec(compile("def create(f):\n    return open_item(f)\n", os.path.join(flows, "items.py"), "exec"), ns)
    exec(compile("class Driver:\n    def tap(self, f):\n        return f()\n", "/x/devtest_scenario.py", "exec"), ns)
    assert ns["create"](A.dump_caller) == "items.create > nav.open_item"
    assert ns["open_item"](lambda: ns["Driver"]().tap(A.dump_caller)) == "nav.open_item"
    assert ns["Driver"]().tap(A.dump_caller) == "x.tap"
    assert A.dump_caller() == "runner"


def test_side_by_side_runs_at_once_and_the_worst_exit_wins():
    def child(code):
        return [sys.executable, "-c", "import time; time.sleep(1); print('done'); raise SystemExit(%d)" % code]
    started = time.time()
    with contextlib.redirect_stdout(io.StringIO()):
        worst = S.run_side_by_side({"a": child(0), "b": child(2)}, Path(tempfile.mkdtemp()))
    assert time.time() - started < 1.8
    assert worst == 2


def test_a_two_phone_scenario_is_not_split():
    folder = Path(tempfile.mkdtemp())
    (folder / "pair.py").write_text("other = pair.colleague(d)\n")
    (folder / "single.py").write_text("d.tap('settings.reminders.switch')\n")
    assert S.uses_pair(folder / "pair.py") and not S.uses_pair(folder / "single.py")


def test_a_scenario_leases_a_free_accessory_and_releases_only_what_it_took_and_never_one_another_owner_holds():
    os.environ["DEVTEST_OWNER"] = "me"
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            C.lease_accessory("cam")
            assert C.current_lease("cam")["owner"] == "me"
            C.release_taken()
            assert C.current_lease("cam") is None
            C.lease_acquire("cam", "cam", "me", "1h", "runner")  # the runner's own lease outlives the run
            C.lease_accessory("cam")
            C.release_taken()
            assert C.current_lease("cam")["owner"] == "me"
            C.lease_release("cam", "cam", "me", False)
            C.lease_acquire("cam", "cam", "other", "1h", "")
            try:
                C.lease_accessory("cam")
                raise AssertionError("took an accessory another owner holds")
            except C.Blocked:
                pass
            assert C.current_lease("cam")["owner"] == "other"
    finally:
        os.environ.pop("DEVTEST_OWNER")


# ------------------------------------------------------------------------------------------------ suites

PHONES = {"a1": ("android", "SERIAL1"), "a2": ("android", "SERIAL2"), "i1": ("ios", "UDID1"), "i2": ("ios", "UDID2")}


class Suite:
    """A suite in folders of its own, with a child `devtest run` that gives each (scenario, phone) its verdict: PASS
    unless told otherwise, None for a child that stops before it has one, a negative number for a killed one, an
    exception for one that never started."""

    def __init__(self, tiers, verdicts=None, together=0, extra="", scenarios=None):
        self.home, self.verdicts, self.ran = Path(tempfile.mkdtemp()), verdicts or {}, []
        (self.home / "demo.py").write_text("TIERS = %r\n%s" % (tiers, extra))
        for name, body in (scenarios or {}).items():
            (self.home / ("%s.py" % name)).write_text(body)
        self.gate = threading.Barrier(together) if together else None
        self.ledger = self.home / "ledger.jsonl"

    def child(self, cmd, out):
        phone, scenario = cmd[cmd.index("--device") + 1], Path(cmd[-1]).stem
        self.ran.append((scenario, phone))
        if self.gate:
            self.gate.wait(5)
        verdict = self.verdicts.get((scenario, phone), "PASS")
        if isinstance(verdict, Exception):
            raise verdict
        if not isinstance(verdict, str):
            out.write_text("BLOCKED: %s is not connected\n" % phone)
            return verdict or 2
        out.write_text("VERDICT %s %s\n" % (phone, verdict))
        with mock.patch.object(S, "LEDGER", self.ledger):
            S.record({"at": "2026-01-01T10:00:00", "scenario": scenario, "phone": phone, "platform": PHONES[phone][0],
                      "build": "unknown", "verdict": verdict, "criteria": {"AC1": verdict}})
        return {"PASS": 0, "FAIL": 1, "BLOCKED": 2}[verdict]

    def call(self, fn, *args):
        out = io.StringIO()
        with mock.patch.multiple(Su, SUITES=self.home, SCENARIOS=self.home, RUNS=self.home / "runs", LEDGER=self.ledger,
                                 _run_one=self.child), mock.patch.object(S, "RUNS", self.home / "runs"), \
                mock.patch.dict(C.DEVICES, PHONES), contextlib.redirect_stdout(out):
            code = fn("demo", *args)
        return code, out.getvalue()

    def run(self, *phones, tiers=None):
        return self.call(Su.run, list(phones), Path(tempfile.gettempdir()), "me", tiers)

    def report(self):
        return self.call(Su.report, Path(tempfile.gettempdir()), "unknown")[1]


def cells(suite, scenario):
    """{phone: cell} of one scenario in the report."""
    text = suite.report().splitlines()
    head = text[1].split()
    row = next(l for l in text if l.startswith(scenario + " "))
    return {p: row[19 + 23 * i:][:22].strip() for i, p in enumerate(head)}


BOTH = (("vital", (("save", "android ios"),)),)


def test_a_suite_runs_every_phone_of_one_platform_side_by_side_and_reports_each():
    for one, two in (("i1", "i2"), ("a1", "a2")):
        suite = Suite(BOTH, together=2)
        code, text = suite.run(one, two)
        assert sorted(suite.ran) == [("save", one), ("save", two)], suite.ran
        assert code == 0 and all("save · %s · VERDICT %s PASS" % (p, p) in text for p in (one, two)), text
        assert cells(suite, "save") == {one: "PASS 1/1", two: "PASS 1/1"}


def test_a_suite_is_red_when_one_of_two_phones_of_a_platform_fails_whichever_comes_first():
    for bad in ("i1", "i2"):
        suite = Suite(BOTH, {("save", bad): "FAIL"})
        assert suite.run("i1", "i2")[0] == 1, bad
        assert cells(suite, "save") == {"i1": "PASS 1/1", "i2": "PASS 1/1", bad: "FAIL 0/1"}


def test_a_failure_on_one_of_two_phones_stops_the_suite_after_the_tier_and_the_report_says_what_did_not_run():
    tiers = BOTH + (("data", (("sync", "android ios"),)),)
    suite = Suite(tiers, {("save", "i1"): "FAIL"}, extra='STOP_AFTER = ("vital",)\n')
    code, text = suite.run("i1", "i2")
    assert code == 1 and "stopped after tier vital" in text and len(suite.ran) == 2, text
    assert cells(suite, "sync") == {"i1": "NOT RUN", "i2": "NOT RUN"}


def test_a_phone_that_left_no_verdict_or_was_killed_makes_the_suite_blocked_and_shows_as_not_run():
    for gone in (None, -9, OSError("no space")):
        suite = Suite(BOTH, {("save", "i1"): gone})
        assert suite.run("i1", "i2")[0] == 2, gone
        assert cells(suite, "save") == {"i1": "NOT RUN", "i2": "PASS 1/1"}
        assert "save i1 NOT RUN" in suite.report()


def test_a_suite_with_one_phone_per_platform_runs_each_platform_s_scenarios_and_then_the_pair_on_android():
    tiers = (("vital", (("save", "android ios"), ("camera", "ios"), ("together", "pair"))),)
    suite = Suite(tiers)
    code, text = suite.run("a1", "i1")
    assert code == 0 and suite.ran[-1] == ("together", "a1"), text
    assert sorted(suite.ran) == [("camera", "i1"), ("save", "a1"), ("save", "i1"), ("together", "a1")], suite.ran
    assert cells(suite, "camera") == {"a1": "-", "i1": "PASS 1/1"}
    alone = Suite(tiers)
    code, text = alone.run("i1")
    assert code == 0 and "together · skipped: needs an Android phone and an iPhone" in text, text
    pair_only = Suite((("pairs", (("together", "pair"),)),))
    assert "nothing to run" not in pair_only.run("a1", "i1")[1] and pair_only.ran == [("together", "a1")]


def test_a_suite_with_a_two_phone_scenario_refuses_two_phones_of_a_platform_before_anything_runs():
    tiers = BOTH + (("pairs", (("together", "pair"),)),)
    suite = Suite(tiers)
    try:
        suite.run("a1", "i1", "i2")
        raise AssertionError("ran %s" % suite.ran)
    except C.Blocked as e:
        assert "together" in str(e) and "2 ios phones (i1, i2)" in str(e), e
    assert suite.ran == []
    assert suite.run("a1", "i1", "i2", tiers=["vital"])[0] == 0 and len(suite.ran) == 3
    hidden = Suite(BOTH, scenarios={"save": "other = pair.colleague(d)\n"})
    try:
        hidden.run("i1", "i2")
        raise AssertionError("ran %s" % hidden.ran)
    except C.Blocked as e:
        assert "save" in str(e), e


def test_a_phone_named_twice_runs_once_and_one_with_no_scenario_is_said():
    suite = Suite((("vital", (("save", "ios"),)),))
    code, text = suite.run("i1", "UDID1", "a1")
    assert code == 0 and suite.ran == [("save", "i1")], suite.ran
    assert "a1 · nothing to run" in text, text


def test_the_report_of_a_suite_run_before_suite_json_still_reads_the_ledger():
    suite = Suite(BOTH, {("save", "i1"): "FAIL"})
    suite.run("i1", "i2")
    for p in suite.home.glob("runs/*/suite.json"):
        p.unlink()
    assert cells(suite, "save")["i2"] == "PASS 1/1"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok")
