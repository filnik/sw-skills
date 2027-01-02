#!/usr/bin/env python3
"""Tests for shared/media.py, with a fake higgsfield: nothing is sent or charged. Run: python3 tests/test_media.py
(exit 0 = green). Needs ffmpeg and curl."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shared"))
import media  # noqa: E402

if not shutil.which("ffmpeg"):
    print("skipped: no ffmpeg")
    sys.exit(0)

FAKE = r'''#!/usr/bin/env python3
import json, os, sys, uuid
a, d = sys.argv[1:], os.environ["FAKE"]
open(d + "/calls", "a").write(json.dumps(a) + "\n")
mode = open(d + "/mode").read().strip() if os.path.exists(d + "/mode") else ""
cmd = " ".join(a[:2])
if cmd == "model get":
    print(json.dumps({"params": [{"name": "duration"}, {"name": "aspect_ratio"}, {"name": "generate_audio", "default": True},
                                 {"name": "draft"}, {"name": "resolution", "enum": ["480p", "1080p"]}]}))
elif cmd == "model list": print(json.dumps([{"job_type": "vid", "type": "video"}, {"job_type": "img", "type": "image"}]))
elif cmd == "generate cost":
    if mode == "offline": print("network error", file=sys.stderr); sys.exit(1)
    if "bad" in a: print("Error: Unknown params: bad", file=sys.stderr); sys.exit(1)
    print(json.dumps({"credits": 10}))
elif cmd == "account status": print(json.dumps({"credits": 100}))
elif cmd == "upload create": print(json.dumps({"id": str(uuid.uuid4())}))
elif cmd == "generate create":
    if mode == "silent": print("request failed (no response received)", file=sys.stderr); sys.exit(1)
    print(json.dumps([{"id": str(uuid.uuid4())}]))
elif cmd == "generate wait":
    if mode == "slow": print("timed out", file=sys.stderr); sys.exit(1)
    if mode in ("failed", "nsfw", "canceled"):
        print(f'Error: job {a[2]} ended with status "{mode}"', file=sys.stderr); sys.exit(1)
    print(json.dumps({"id": a[2], "status": "completed", "result_url": "file://" + d + "/0/0.mp4"}))
'''


class Media(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="media-test."))
        self.addCleanup(shutil.rmtree, self.dir)
        (self.dir / "bin").mkdir()
        (self.dir / "0").mkdir()
        cli = self.dir / "bin/higgsfield"
        cli.write_text(FAKE)
        cli.chmod(0o755)
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=d=2:s=320x180:r=10", "-f", "lavfi", "-i",
                        "sine=d=2", "-shortest", str(self.dir / "0/0.mp4")], check=True)
        shutil.copy(self.dir / "0/0.mp4", self.dir / "0/1.mp4")
        self.env = {**os.environ, "PATH": f"{self.dir}/bin:{os.environ['PATH']}", "FAKE": str(self.dir),
                    "MEDIA_HOME": str(self.dir / "home")}
        self.takes = self.dir / "takes.json"

    def write(self, *takes):
        self.takes.write_text(json.dumps({"takes": [{"model": "m", "prompt": "p", "params": {"generate_audio": False}, **t}
                                                    for t in takes]}))

    def media(self, *args):
        p = subprocess.run([sys.executable, str(ROOT / "shared/media.py"), *args], env=self.env, capture_output=True, text=True)
        return p.returncode, p.stdout + p.stderr

    def sent(self):
        return sum(c[:2] == ["generate", "create"] for c in map(json.loads, (self.dir / "calls").read_text().splitlines()))

    def test_over_the_limit_sends_nothing(self):
        self.write({"name": "a"}, {"name": "b"})
        code, text = self.media("run", str(self.takes), "--max", "19")
        self.assertEqual((code, self.sent()), (1, 0), text)
        self.assertIn("NOT SENT: over the limit", text)

    def test_a_take_without_a_quote_stops_the_batch(self):
        self.write({"name": "a"}, {"name": "b", "model": "bad"})
        code, text = self.media("run", str(self.takes), "--max", "50")
        self.assertEqual((code, self.sent()), (1, 0), text)

    def test_runs_checks_and_never_pays_twice(self):
        self.write({"name": "a"})
        code, text = self.media("run", str(self.takes), "--max", "10")
        self.assertEqual((code, self.sent()), (0, 1), text)
        self.assertTrue((self.dir / "a.mp4").is_file() and (self.dir / "a-sheet.jpg").is_file())
        self.assertIn("320x180, 2.0s", text)
        self.assertIn("sound peak", text)
        code, _ = self.media("run", str(self.takes), "--max", "10")
        self.assertEqual((code, self.sent()), (0, 1))
        self.write({"name": "a", "prompt": "changed"})
        code, text = self.media("run", str(self.takes), "--max", "10")
        self.assertEqual((code, self.sent()), (1, 1))
        self.assertIn("new name", text)

    def test_an_unclear_answer_is_not_sent_again(self):
        self.write({"name": "a"})
        (self.dir / "mode").write_text("silent")
        code, text = self.media("run", str(self.takes), "--max", "10")
        self.assertIn("UNCLEAR", text)
        (self.dir / "mode").write_text("")
        code, text = self.media("run", str(self.takes), "--max", "10")
        self.assertEqual((code, self.sent()), (1, 1), text)

    def test_a_slow_job_is_waited_for_not_repeated(self):
        self.write({"name": "a"})
        (self.dir / "mode").write_text("slow")
        self.assertEqual(self.media("run", str(self.takes), "--max", "10")[0], 1)
        (self.dir / "mode").write_text("")
        code, text = self.media("run", str(self.takes), "--max", "0")
        self.assertEqual((code, self.sent()), (0, 1), text)

    def test_a_job_that_ended_badly_is_told_so_and_never_sent_again(self):
        for status in ("failed", "nsfw", "canceled"):
            self.write({"name": status})
            before = self.sent() if (self.dir / "calls").exists() else 0
            (self.dir / "mode").write_text(status)
            code, text = self.media("run", str(self.takes), "--max", "10")
            self.assertEqual((code, self.sent() - before), (1, 1), text)
            self.assertIn(f"{status}: {status.upper()}", text)
            self.assertIn("account transactions", text)
            self.assertNotIn("still working", text)
            self.assertEqual(json.loads((self.dir / f"{status}.json").read_text())["status"], status)
            (self.dir / "mode").write_text("")
            code, text = self.media("run", str(self.takes), "--max", "10")
            self.assertEqual((code, self.sent() - before), (1, 1), text)
            self.assertIn(f"{status}: {status.upper()}", text)
            self.assertIn("give the take a new name", text)
        self.write({"name": "failed", "prompt": "changed"})
        sent = self.sent()
        code, text = self.media("run", str(self.takes), "--max", "10")
        self.assertEqual((code, self.sent()), (1, sent), text)
        self.assertIn("new name", text)

    def test_every_variant_paid_for_is_fetched(self):
        self.write({"name": "s", "params": {"num_variants": 2, "generate_audio": False}})
        code, text = self.media("run", str(self.takes), "--max", "10")
        self.assertTrue((self.dir / "s-1.mp4").is_file() and (self.dir / "s-2.mp4").is_file(), text)

    def test_a_local_file_is_uploaded_once(self):
        (self.dir / "first.png").write_bytes(b"x")
        self.write({"name": "a", "params": {"start-image": "first.png", "generate_audio": False}})
        self.media("quote", str(self.takes))
        self.media("run", str(self.takes), "--max", "10")
        self.assertEqual((self.dir / "calls").read_text().count('"upload"'), 1)

    def test_log_counts_verdicts(self):
        self.write({"name": "a"}, {"name": "b"})
        self.media("run", str(self.takes), "--max", "20")
        self.media("mark", str(self.dir / "a.json"), "used", "ok")
        self.media("mark", str(self.dir / "b.json"), "rejected", "he looks down")
        _, text = self.media("log")
        self.assertRegex(text, r"m +2 +20\.00 +10\.0 +10\.0")
        self.assertIn("he looks down", text)

    def test_prices_offline_keep_the_saved_list(self):
        (self.dir / "home").mkdir()
        self.assertIn("| vid | 10 | 10 | 10 |", self.media("prices")[1])
        saved = (self.dir / "home/higgsfield-prices.md").read_text()
        self.assertIn("| effect, 1 s, 4 variants | mirelo_text_to_sfx_2 | 10 |", saved)
        asked = [c for c in map(json.loads, (self.dir / "calls").read_text().splitlines()) if c[2:3] == ["seed_audio_1_5"]]
        self.assertEqual([len(c[c.index("--prompt") + 1]) for c in asked], [100])
        (self.dir / "mode").write_text("offline")
        self.assertEqual(self.media("prices", "--refresh")[0], 1)
        self.assertEqual((self.dir / "home/higgsfield-prices.md").read_text(), saved)

    def test_warnings(self):
        spec = {"duration": {}, "aspect_ratio": {}, "draft": {}, "generate_audio": {"default": True}}
        w = lambda prompt, **p: " | ".join(media.warnings({"prompt": prompt, "params": p}, spec))
        self.assertIn("sound is on", w("a man walks"))
        self.assertIn("still and moving", w("Fixed camera with a very slight push-in", generate_audio=False))
        self.assertEqual(w("Locked-off static camera, no zoom, no push-in, no pan.", generate_audio=False), "")
        self.assertIn("never looks down", w("he never looks down at his feet", generate_audio=False))
        self.assertIn("draft first", w("a man walks", generate_audio=False, resolution="1080p"))
        self.assertEqual(w("a man walks", generate_audio=False, draft=True), "")


if __name__ == "__main__":
    unittest.main()
