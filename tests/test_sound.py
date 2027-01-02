#!/usr/bin/env python3
"""Tests for shared/sound.py, on sounds made with ffmpeg: nothing is played. Run: python3 tests/test_sound.py
(exit 0 = green). Needs ffmpeg."""
import base64
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shared"))
import sound  # noqa: E402

if not shutil.which("ffmpeg"):
    print("skipped: no ffmpeg")
    sys.exit(0)

# Bursts of noise at 0.3, 1.2 and 2.1 s, 40 dB down after 150 ms
SLAPS = "(random(0)*2-1)*0.5*exp(-30*mod(t-0.3,0.9))*gte(t,0.3)"


class Sound(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="sound-test."))
        self.addCleanup(shutil.rmtree, self.dir)
        self.ref = self.make("ref.wav", "0.2*sin(2*PI*600*t)", 0.4)

    def make(self, name, expr, secs):
        f = self.dir / name
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"aevalsrc='{expr}':d={secs}:s=48000", str(f)], check=True)
        return f

    def sound(self, *args):
        p = subprocess.run([sys.executable, str(ROOT / "shared/sound.py"), *map(str, args)], capture_output=True, text=True)
        return p.returncode, p.stdout + p.stderr

    def lead(self, f):
        """Milliseconds before the sound comes within 25 dB of its loudest."""
        fine = sound.levels(sound.read(f), sound.MS)
        return next(i for i, v in enumerate(fine) if v > max(fine) - 25)

    def test_finds_every_sound_and_flags_only_the_one_cut_off(self):
        code, text = self.sound("events", self.make("s.wav", SLAPS, 3.05))
        self.assertEqual(code, 0, text)
        self.assertEqual(re.findall(r"at +([\d.]+) s", text), ["0.30", "1.20", "2.10", "3.00"], text)
        self.assertEqual(text.count("CUT OFF"), 1, text)
        self.assertIn("CUT OFF", text.splitlines()[4])
        self.assertNotIn("noise", text)
        self.assertNotIn("rumble", text)
        self.assertNotIn("CUT OFF", self.sound("events", self.make("whole.wav", SLAPS, 2.6))[1])

    def test_noise_and_rumble_are_reported(self):
        self.assertIn("noise under it", self.sound("events", self.make("n.wav", SLAPS + "+(random(1)*2-1)*0.003", 2.6))[1])
        self.assertIn("rumble", self.sound("events", self.make("r.wav", "sin(2*PI*60*t)*0.5*between(t,0.3,0.8)", 1.5))[1])

    def test_silence_has_no_events(self):
        self.assertIn("0 events", self.sound("events", self.make("z.wav", "0", 1))[1])

    def test_a_cut_starts_at_once_and_keeps_its_decay_and_matches_the_reference(self):
        want = sound.level(sound.read(self.ref))
        for name, extra in (("clean", ""), ("hum", "+0.03*sin(2*PI*50*t)")):
            src, out = self.make(f"{name}.wav", SLAPS + extra, 2.6), self.dir / f"{name}-cut.wav"
            code, text = self.sound("cut", src, "1,3", out, "--level", round(want - 6, 2))
            self.assertEqual(code, 0, text)
            for f in (self.dir / f"{name}-cut-1.wav", self.dir / f"{name}-cut-2.wav"):
                x = sound.read(f)
                self.assertLessEqual(self.lead(f), 5, text)
                self.assertAlmostEqual(sound.level(x), want - 6, delta=0.6, msg=text)
                self.assertGreater(len(x) / sound.MS, 90, text)
                self.assertLess(len(x) / sound.MS, 220, text)
        out = self.dir / "like.wav"
        quiet = self.make("quiet.wav", "0.05*sin(2*PI*600*t)", 0.4)
        self.sound("cut", self.dir / "hum.wav", 2, out, "--like", quiet)
        self.assertAlmostEqual(sound.level(sound.read(out)), sound.level(sound.read(quiet)), delta=0.6)
        info = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,sample_rate,channels", "-of",
                               "csv=p=0", str(out)], capture_output=True, text=True).stdout.strip()
        self.assertEqual(info, "pcm_s16le,48000,1")

    def test_a_stereo_file_has_the_level_of_the_same_sound_in_mono(self):
        stereo = self.dir / "stereo.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(self.ref), "-af", "pan=stereo|c0=c0|c1=c0", str(stereo)], check=True)
        self.assertAlmostEqual(sound.level(sound.read(stereo)), sound.level(sound.read(self.ref)), delta=0.1)

    def test_a_quiet_sound_close_after_a_loud_one_starts_clean(self):
        f = self.make("two.wav", "0.5*sin(2*PI*600*t)*(between(t,0.1,0.2)+0.15*between(t,0.3,0.4))", 0.8)
        self.sound("cut", f, "1,2", self.dir / "o.wav")
        for i in (1, 2):
            self.assertLessEqual(self.lead(self.dir / f"o-{i}.wav"), 5)
            self.assertLess(len(sound.read(self.dir / f"o-{i}.wav")) / sound.MS, 160)

    def test_never_clips_and_says_how_much_lower_it_stayed(self):
        out = self.dir / "loud.wav"
        code, text = self.sound("cut", self.make("s.wav", SLAPS, 2.6), 1, out, "--level", -3)
        self.assertEqual(code, 0, text)
        self.assertLessEqual(max(map(abs, sound.read(out))), 10 ** (-1.4 / 20))
        missing = float(re.search(r"([\d.]+) dB lower than asked", text).group(1))
        self.assertAlmostEqual(sound.level(sound.read(out)), -3 - missing, delta=0.2)

    def test_a_missing_event_stops_and_writes_nothing(self):
        src, out = self.make("s.wav", SLAPS, 2.6), self.dir / "o.wav"
        for n in ("4", "0", "1,9"):
            code, text = self.sound("cut", src, n, out)
            self.assertNotEqual(code, 0)
            self.assertIn("has 3 events, not", text)
        self.assertEqual([f.name for f in self.dir.glob("o*")], [])

    def test_the_source_is_never_replaced(self):
        src = self.make("s.wav", SLAPS, 2.6)
        before = src.read_bytes()
        self.assertNotEqual(self.sound("cut", src, 1, src)[0], 0)
        self.assertEqual(src.read_bytes(), before)

    def test_the_page_holds_every_sound_and_no_local_path(self):
        a, b = self.make("a.wav", SLAPS, 0.5), self.make("b.wav", SLAPS, 0.6)
        out = self.dir / "listen.html"
        code, text = self.sound("page", out, "Slaps & <co>", f"Today={self.ref}", f"Slap <b>*={a},{b}")
        self.assertEqual(code, 0, text)
        page = out.read_text()
        for f in (self.ref, a, b):
            self.assertEqual(page.count(base64.b64encode(f.read_bytes()).decode()), 1)
        self.assertEqual(page.count(">Fast taps</button>"), 1)
        self.assertEqual(len(re.findall(r"<button [^>]*data-i=", page)), 3)
        self.assertIn("<h2>Slap &lt;b&gt;</h2>", page)
        self.assertIn("<title>Slaps &amp; &lt;co&gt;</title>", page)
        for path in (str(self.dir), str(Path.home()), "file:", "/Users/"):
            self.assertNotIn(path, page)

    def test_wrong_calls_stop_with_a_reason(self):
        self.assertIn("no such file", self.sound("events", self.dir / "none.wav")[1])
        self.assertIn("no such file", self.sound("page", self.dir / "p.html", "t", "A=none.wav")[1])
        self.assertIn("not a number", self.sound("cut", self.ref, "x", self.dir / "o.wav")[1])
        code, text = self.sound("cut", self.ref, 1, self.dir / "o.wav", "--level")
        self.assertEqual((code, "needs a value" in text), (1, True))


if __name__ == "__main__":
    unittest.main()
