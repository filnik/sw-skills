#!/usr/bin/env python3
"""The device-test drivers, codecs, guards and generic flows without a phone or a pack.
Run: python3 tests/test_devtest_drivers.py (exit 0 = green)."""

import contextlib
import hashlib
import io
import os
import plistlib
import sys
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ["DEVTEST_HOME"] = tempfile.mkdtemp()
os.environ["DEVTEST_PACK"] = "none"
os.environ["DEVTEST_WORKTREE"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "device-test" / "scripts"))

import devtest_android as A  # noqa: E402
import devtest_common as C  # noqa: E402
import devtest_guard as G  # noqa: E402
import devtest_ios as I  # noqa: E402
import devtest_wda as W  # noqa: E402
from flows import pair, phone  # noqa: E402

DUMP = """<hierarchy rotation="0">
<node class="android.widget.FrameLayout" resource-id="screen.settings" bounds="[0,0][1080,2400]" enabled="true">
  <node class="android.view.View" resource-id="settings.wifi_only" bounds="[0,200][1080,320]" enabled="true">
    <node class="android.widget.TextView" text="Upload on Wi-Fi only" bounds="[40,220][800,300]" enabled="true"/>
    <node class="android.widget.Switch" checkable="true" checked="true" bounds="[900,220][1040,300]" enabled="true"/>
  </node>
  <node class="android.widget.Button" resource-id="form.save" text="Save" bounds="[0,400][1080,500]" enabled="false"/>
  <node class="android.widget.ImageView" content-desc="Back" bounds="[0,40][100,140]" enabled="true"/>
</node></hierarchy>"""


def test_android_nodes_and_selectors_and_listing():
    nodes = [A.Node(el, i) for i, el in enumerate(ET.fromstring(DUMP).iter("node"))]
    by = {n.id or n.desc or n.text: n for n in nodes}
    assert by["settings.wifi_only"].checked, "the state of a switch row is read from its checkable child"
    assert "Upload on Wi-Fi only" in by["settings.wifi_only"].subtree_text()
    match = A.Android.matches
    assert match(by["form.save"], "form.save") and match(by["form.save"], "text:Save")
    assert match(by["Back"], "desc:Back") and not match(by["Back"], "text:Back")
    assert match(by["Upload on Wi-Fi only"], "text~wi-fi")
    assert not match(by["Upload on Wi-Fi only"], "text~xpload"), "text~ keeps the first character of the wanted text"
    dev = A.Android.__new__(A.Android)
    dev.dump = lambda: nodes
    lines = dev.src()
    assert lines[0] == "SCREENS: screen.settings"
    assert any("settings.wifi_only" in l and "[on]" in l for l in lines)
    assert any("Save" in l and "[off]" in l for l in lines)
    assert dev.src("save")[1:] == [l for l in lines[1:] if "save" in l.lower()]


def android(answers, sent):
    """An Android driver whose shell answers from a dict (first key found in the command) and records every command."""
    dev = A.Android.__new__(A.Android)
    dev.alias, dev.serial, dev.transport, dev.dir = "phone", "S", "S", Path(tempfile.mkdtemp())
    dev.keyguard_showing = lambda: False
    dev.sh = lambda cmd, timeout=60: sent.append(cmd) or next((v for k, v in answers.items() if k in cmd), "")
    return dev


def test_a_released_phone_gets_its_settings_back_and_goes_dark():
    for before, timeout_back in (({"get system": "30000", "get global": "0"}, True),
                                 ({"get system": "1800000", "get global": "null"}, False),
                                 ({"get system": "30000", "get global": "7"}, True)):
        sent = []
        dev = android({**before, "mWakefulness": "mWakefulness=Asleep"}, sent)
        dev.wake()
        dev.wake()
        assert sum("get global" in c for c in sent) == 1, "the second wake must not record the runner's own setting"
        sent.clear()
        dev.restore_screen()
        assert ("settings put system screen_off_timeout 30000" in sent) == timeout_back
        stay_on = before["get global"] if before["get global"].isdigit() else "0"
        assert "settings put global stay_on_while_plugged_in " + stay_on in sent, "or a charging phone never goes dark"
        assert not (dev.dir / "screen_timeout.json").exists()
        assert dev.screen_off() == "screen off" and "input keyevent KEYCODE_SLEEP" in sent
    assert "still on" in android({"mWakefulness": "mWakefulness=Awake"}, []).screen_off()
    old = android({}, sent := [])  # saved by the version that did not record the charging setting
    C.save_json(old.dir / "screen_timeout.json", {"screen_off_timeout": "30000"})
    old.restore_screen()
    assert "settings put global stay_on_while_plugged_in 0" in sent
    gone = android({}, [])
    gone.sh = mock.Mock(side_effect=C.Blocked("not reachable"))
    assert "not reachable" in gone.screen_off(), "an unplugged phone does not turn a release into BLOCKED"


def installing(prompt, outputs):
    """install_apk on a phone that shows `prompt` while each adb install runs; returns (result, notifications, tries)."""
    calls, sent, tries, outputs = [], [], [], list(outputs)
    dev = android({"mCurrentFocus": prompt}, sent)

    def adb(*args, timeout=60):
        tries.append(args)
        for _ in range(100):  # as long as the prompt needs to be seen
            if any("mCurrentFocus" in c for c in sent):
                break
            A.time.sleep(0.02)
        return SimpleNamespace(stdout=outputs.pop(0), stderr="", returncode=0)

    dev.adb = adb
    with mock.patch.object(A, "notify", calls.append), mock.patch.object(A, "INSTALL_RETRY", 0), \
            contextlib.redirect_stderr(io.StringIO()):
        result = dev.install_apk(Path("app.apk"), 5)
    assert not any("input tap" in c for c in sent), "the prompt is the person's to answer"
    return result, calls, tries


def test_an_install_prompt_calls_the_person_once_and_a_refusal_is_asked_once_more():
    xiaomi = "mCurrentFocus=Window{1 u0 com.miui.securitycenter/com.miui.permcenter.install.AdbInstallActivity}"
    refused = "Failure [INSTALL_FAILED_USER_RESTRICTED: Install canceled by user]"
    result, calls, tries = installing(xiaomi, ["Success"])
    assert result.stdout == "Success" and len(tries) == 1 and len(calls) == 1 and "Accept the install" in calls[0]
    result, calls, tries = installing("mCurrentFocus=Window{1 u0 com.example.app/.Main}", ["Success"])
    assert len(tries) == 1 and calls == [], "a phone that asks nothing calls nobody"
    result, calls, tries = installing(xiaomi, [refused, "Success"])
    assert result.stdout == "Success" and len(tries) == 2 and sum("did not accept" in c for c in calls) == 1
    result, calls, tries = installing(xiaomi, [refused, refused])
    assert "USER_RESTRICTED" in result.stdout and len(tries) == 2, "asked twice, never more"
    result, calls, tries = installing(xiaomi, ["Failure [INSTALL_FAILED_VERSION_DOWNGRADE]"])
    assert len(tries) == 1, "only a refusal is asked again"


def test_an_iphone_goes_dark_before_its_tools_stop_and_only_through_its_own_webdriveragent():
    dev = I.IOS.__new__(I.IOS)
    dev.ch, dev.alias = object(), "iphone"
    for up, serves, locked, expected in ((True, True, True, "screen off"), (True, True, False, "still on"),
                                         (True, False, True, "Auto-Lock"), (False, True, True, "Auto-Lock")):
        log = []
        with mock.patch.object(W, "wda_up", lambda ch: up), mock.patch.object(W, "serves", lambda ch: serves), \
                mock.patch.object(W, "load_pids", lambda ch: {}), mock.patch.object(W, "alive", lambda pid: False), \
                mock.patch.object(W, "stop", lambda ch, name: log.append("stop " + name)), \
                mock.patch.object(W, "http", lambda ch, method, path, *a: log.append(path) or {"value": locked}):
            assert expected in dev.stop_tools()
        assert ("/wda/lock" in log) == (up and serves), "another iPhone's WebDriverAgent must not be told to lock"
        assert "stop wda" in log and (not (up and serves) or log.index("/wda/lock") < log.index("stop wda"))


def test_ios_locators():
    assert I.IOS.query("login.submit") == ("accessibility id", "login.submit")
    assert I.IOS.query("text:Sign in") == ("predicate string", "label == 'Sign in' OR value == 'Sign in'")
    assert I.IOS.query("text~it's") == ("predicate string", "label CONTAINS[c] 'it\\'s' OR value CONTAINS[c] 'it\\'s'")


def test_each_iphone_has_its_own_wda_channel_and_reuses_only_a_wda_that_tunnels_to_it():
    default, other = "TEST-PHONE-A", "TEST-PHONE-B"
    with mock.patch.dict(C.DEVICES, {"iphone": ("ios", default)}), mock.patch.dict(C.DEFAULT_FOR, {"ios": "iphone"}):
        a, b = W.Channel(default), W.Channel(other)
    assert (a.port, a.pids, a.console, a.wda_dd) == (18100, W.STATE / "pids.json", W.LOGS / "app-console.log", W.WDA_DD), \
        "the pack's default iPhone keeps the port and paths its running WDA was started with"
    assert b.port != 18100 and b.port == W.Channel(other.replace("-", "")).port and b.dir != a.dir
    W.save_pids(b, {"wda": os.getpid(), "forward": os.getpid()})

    def forward_to(udid):
        ps = SimpleNamespace(stdout="python3 devtest_wda.py --udid %s _forward" % udid)
        return mock.patch.object(W, "run", return_value=ps)

    start = SimpleNamespace(action="start", udid=other)
    with mock.patch.object(W, "pick_udid", lambda u: u), mock.patch.object(W, "wda_up", lambda ch: True), \
            mock.patch.object(W, "wda_xctestrun", side_effect=RuntimeError("starts its own WDA")):
        with forward_to(other), mock.patch.object(W, "say") as said:
            W.cmd_wda(start)
        assert "already answers" in said.call_args[0][0]
        with forward_to(default):
            try:
                W.cmd_wda(start)
                raise AssertionError("reused a WDA whose forward tunnels to another iPhone")
            except RuntimeError:
                pass


def profile(name, app_id, days, phones=("TEST-PHONE-A",), **grants):
    """A provisioning profile as decode_profile returns it, `days` from its expiration."""
    expires = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0) + timedelta(days=days)
    return {"Name": name, "ExpirationDate": expires, "ProvisionedDevices": list(phones),
            "DeveloperCertificates": [b"certificate"], "Entitlements": {"application-identifier": app_id, **grants}}


@contextlib.contextmanager
def installed_profiles(*profiles, bundle="com.example.app"):
    """Those profiles installed for TEAM.<bundle>, searched in this order: one folder each."""
    folders = [Path(tempfile.mkdtemp()) for _ in profiles]
    for folder, made in zip(folders, profiles):
        (folder / "p.mobileprovision").write_bytes(plistlib.dumps(made))
    ios = {"team_id": "TEAM", "bundle_id": bundle, "entitlements": "App.entitlements"}
    with mock.patch.object(C, "CONFIG", {"ios": ios}), mock.patch.object(W, "PROFILE_DIRS", folders), \
            mock.patch.object(W, "decode_profile", lambda p: plistlib.loads(p.read_bytes())):
        yield


def chosen_profile(*profiles):
    names = set()
    for order in (profiles, profiles[::-1]):
        with installed_profiles(*order):
            names.add(W.find_profile("TEST-PHONE-A")[1]["Name"])
    assert len(names) == 1, "the choice depends on the search order: %s" % names
    return names.pop()


def test_a_wildcard_profile_is_accepted_and_the_closest_match_wins_before_the_latest_expiration():
    team, prefix = profile("team", "TEAM.*", 300), profile("prefix", "TEAM.com.example.*", 200)
    explicit = profile("explicit", "TEAM.com.example.app", 100)
    assert chosen_profile(team) == "team" and chosen_profile(prefix) == "prefix"
    assert chosen_profile(team, explicit) == "explicit" and chosen_profile(prefix, explicit) == "explicit"
    assert chosen_profile(team, prefix) == "prefix"
    assert chosen_profile(team, profile("later team", "TEAM.*", 301)) == "later team"
    assert chosen_profile(explicit, profile("later explicit", "TEAM.com.example.app", 101)) == "later explicit"
    assert chosen_profile(team, profile("expired explicit", "TEAM.com.example.app", -1)) == "team"


def test_a_wildcard_of_another_team_or_prefix_and_an_expired_one_and_one_without_the_phone_are_refused():
    app = "com.example.app"
    for why, bundle, refused in (
            ("another team", app, profile("p", "OTHER.*", 300)),
            ("near-miss prefix", "com.examples.app", profile("p", "TEAM.com.example.*", 300)),
            ("a longer prefix", app, profile("p", "TEAM.com.example.app.*", 300)),
            ("nothing left for the star", app, profile("p", "TEAM.com.example.app*", 300)),
            ("expired", app, profile("p", "TEAM.*", -1)),
            ("phone not listed", app, profile("p", "TEAM.*", 300, phones=["TEST-PHONE-B"]))):
        with installed_profiles(refused, bundle=bundle):
            try:
                W.find_profile("TEST-PHONE-A")
                raise AssertionError("accepted a profile to refuse: " + why)
            except W.Fail as e:
                assert "no valid profile for TEAM.%s that lists device TEST-PHONE-A" % bundle in str(e)


def test_signing_with_a_wildcard_profile_writes_no_star_and_prints_the_entitlements_it_cannot_grant():
    top, app = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp()) / "Example.app"
    app.mkdir()
    (top / "App.entitlements").write_bytes(plistlib.dumps({
        "aps-environment": "development", "keychain-access-groups": ["$(AppIdentifierPrefix)com.example.shared"]}))
    identity, signed = hashlib.sha1(b"certificate").hexdigest().upper(), []

    def tool(cmd, **kw):
        if "--entitlements" in cmd:
            signed.append(plistlib.loads(Path(cmd[cmd.index("--entitlements") + 1]).read_bytes()))
        return SimpleNamespace(returncode=0, stderr="", stdout="1) " + identity)

    team = profile("team", "TEAM.*", 300, **{"keychain-access-groups": ["TEAM.*"], "get-task-allow": True,
                                             "com.apple.developer.team-identifier": "TEAM"})
    out = io.StringIO()
    with installed_profiles(team), mock.patch.object(W, "APPS", Path(tempfile.mkdtemp())), \
            mock.patch.object(W, "worktree", lambda arg: top), mock.patch.object(W, "pick_udid", lambda udid: udid), \
            mock.patch.object(W, "run", tool), contextlib.redirect_stdout(out):
        W.cmd_sign(SimpleNamespace(worktree=None, app=str(app), udid="TEST-PHONE-A"))
    assert signed == [{"application-identifier": "TEAM.com.example.app", "get-task-allow": True,
                       "com.apple.developer.team-identifier": "TEAM",
                       "keychain-access-groups": ["TEAM.com.example.app", "TEAM.com.example.shared"]}], signed
    assert "with profile team" in out.getvalue() and "dropped: aps-environment (not in the profile)" in out.getvalue()


def test_prefs_codec_reads_and_writes_datastore_and_plist():
    buf = C.encode_string_pref(b"", "token", "abc")
    buf = C.encode_string_pref(buf, "name", "Ann")
    assert C.decode_prefs(buf) == {"token": "abc", "name": "Ann"}
    assert C.decode_prefs(C.encode_string_pref(buf, "token", None)) == {"name": "Ann"}
    assert C.decode_prefs(C.encode_string_pref(buf, "name", "Bob")) == {"token": "abc", "name": "Bob"}
    for fmt in (plistlib.FMT_BINARY, plistlib.FMT_XML):
        plist = plistlib.dumps({"count": 3, "name": "Ann"}, fmt=fmt)
        out = C.encode_string_pref(plist, "name", "Bob")
        assert out[:6] == plist[:6]  # the format is kept
        assert C.decode_prefs(out) == {"count": 3, "name": "Bob"}
        assert C.decode_prefs(C.encode_string_pref(out, "count", None)) == {"name": "Bob"}


def test_crash_verdict():
    C.crash_verdict(["I/app: fine"], alive=True)
    for lines, alive, kind in ((["E AndroidRuntime: FATAL EXCEPTION: main"], True, C.Fail),
                               (["I/app: fine"], False, C.Fail),
                               (["java.lang.IllegalStateException: A migration from 9 to 8 was required"], True,
                                C.Blocked)):
        try:
            C.crash_verdict(lines, alive)
            raise AssertionError("no verdict for %s" % lines)
        except kind:
            pass


def test_launch_rules_put_the_platform_block_over_the_shared_one():
    launch = {"login_screen": "screen.login", "dismiss": [{"tap": "push.later"}],
              "android": {"dismiss": [{"tap": "text:Not now", "texts": ["Battery"]}], "login_hint": "by hand"}}
    with mock.patch.object(C, "CONFIG", {"launch": launch, "android": {"package": "com.example.app"}}):
        assert C.launch_rules("ios") == {"login_screen": "screen.login", "dismiss": [{"tap": "push.later"}]}
        android = C.launch_rules("android")
        assert android["dismiss"] == [{"tap": "text:Not now", "texts": ["Battery"]}]
        assert (android["login_screen"], android["login_hint"]) == ("screen.login", "by hand")
        assert C.app_id("android") == "com.example.app"
        try:
            C.app_id("ios")
            raise AssertionError("a missing key must be BLOCKED")
        except C.Blocked as e:
            assert "ios.bundle_id" in str(e)


def test_lint_finds_undefined_names_and_copied_helpers():
    tests = Path(tempfile.mkdtemp())
    helper = 'def open_cart(d):\n    d.tap("cart.open")\n    d.expect_screen("screen.cart")\n'
    (tests / "a.py").write_text("from devtest_scenario import Scenario\nfrom flows import phone\n" + helper +
                                'def settle(d):\n    pass\nS = Scenario("x")\n@S.step("go")\ndef _(d):\n'
                                "    open_cart(d)\n    frobnicate(d)\n")
    (tests / "b.py").write_text("from flows import phone\n" + helper)
    with mock.patch.object(G, "SCENARIOS", tests):
        problems = "\n".join(G.lint([tests / "a.py"])[0])
    assert "'frobnicate' is used but never defined" in problems, problems
    assert "settle() exists in flows as phone.settle" in problems, problems
    assert "open_cart() has the same body as b.py:open_cart" in problems, problems
    assert G.scenario_tags(tests / "a.py") == {"a.py:4": "cart.open", "a.py:5": "screen.cart"}


def test_ios_log_records_glued_on_one_line_are_split_and_wait_line_finds_the_first():
    log = Path(tempfile.mkdtemp()) / "console.log"
    stamp = "2026-11-25 10:00:0%d.000000+0100 App[12:34] %s"
    log.write_text(stamp % (1, "upload started") + stamp % (2, "upload done") + "\nplain line\n")
    x = SimpleNamespace(platform="ios", dev=SimpleNamespace(log=log))
    mark = SimpleNamespace(offset=0)
    assert [l[-11:] for l in phone.logged(x, "upload", mark)] == ["oad started", "upload done"]
    assert phone.wait_line(x, "done", mark, 1).endswith("upload done")
    assert phone.wait_line(x, "never", mark, 0.1) is None
    x.platform = "android"
    assert len(phone.logged(x, "upload", mark)) == 1


def test_pair_partners_come_from_the_pack_or_are_the_other_platform():
    phones = {"pixel": ("android", "S1"), "tablet": ("android", "S2"), "iphone": ("ios", "U1")}
    with mock.patch.object(pair, "DEVICES", phones):
        assert pair._partners("ios") == ("pixel", "tablet") and pair._partners("android") == ("iphone",)
        with mock.patch.object(C, "CONFIG", {"pair_partners": {"ios": ["tablet"]}}):
            assert pair._partners("ios") == ("tablet",) and pair._partners("android") == ("iphone",)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok")
