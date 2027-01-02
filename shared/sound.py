#!/usr/bin/env python3
"""Short sounds out of generated takes: find them, cut them, listen and choose. Used by create-sound. Stdlib only; needs
`ffmpeg`. Free and offline.

    sound.py events FILE...     every separate sound: number, start, length, level, and what is wrong with it
    sound.py cut FILE N[,N...] OUT.wav [--like REF.wav | --level DB] [--low HZ]
                                those events into OUT.wav (OUT-1.wav, OUT-2.wav... when several): no silence before, the
                                natural decay after, low rumble down (high-pass at 90 Hz), at the level of REF or at DB,
                                never clipped. Mono, 48 kHz, 16 bit
    sound.py page OUT.html TITLE "Name=a.wav,b.wav" ["Name*=c.wav,d.wav"]
                                one local page with a numbered button per sound; a star adds "Fast taps", the group
                                played 20 times at 8 per second

Level = rms of the loudest 50 ms, in dBFS: LUFS means little on a sound this short. An event is what stays within 22 dB
of the loudest 10 ms of the file, at least 20 ms long, with at least 80 ms of quiet before the next. Both are taken
above 90 Hz, so a hum under the sounds does not join them; `events` looks for noise and rumble in the file as it is.
"""
import array
import base64
import html
import json
import math
import subprocess
import sys
import wave
from itertools import accumulate
from pathlib import Path

RATE, MS = 48000, 48
WIN = 10 * MS
BELOW, GAP, DECAY = 22, 8, 40       # dB under the top, quiet windows between two events, dB of decay kept
LOW, CEILING = 90, -1.5
SILENT = -70                        # a file whose loudest window is under this holds no sound


# ---- measures

def read(path, low=None):
    """The file as mono 48 kHz floats, through a high-pass when asked."""
    if not Path(path).is_file():
        sys.exit(f"{path}: no such file")
    # Without maxval ffmpeg makes the mono of a stereo file 3 dB louder in floats than in integers
    chain = f"aresample={RATE}:ochl=mono:rematrix_maxval=1" + (f",highpass=f={low:g}" if low else "")
    try:
        p = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-vn", "-af", chain, "-f", "f32le", "-"],
                           capture_output=True)
    except FileNotFoundError:
        sys.exit("ffmpeg is not installed or not on the PATH")
    if p.returncode or not p.stdout:
        sys.exit(f"{path}: no sound in it. {p.stderr.decode(errors='replace').strip()[:300]}")
    return array.array("f", p.stdout)


def db(power):
    return 10 * math.log10(max(1e-10, power))


def loudness(x):
    return db(sum(v * v for v in x) / len(x))


def levels(x, size, step=None):
    """The rms in dBFS of every whole stretch of `size` samples."""
    total = [0.0, *accumulate(v * v for v in x)]
    return [db((total[i + size] - total[i]) / size) for i in range(0, len(x) - size + 1, step or size)]


def windows(x):
    """The level of every 10 ms, the last 10 ms of the file included."""
    return levels(x, WIN) + ([loudness(x[-WIN:])] if len(x) % WIN else [])


def level(x):
    size = 50 * MS
    return max(levels(x, size, MS)) if len(x) >= size else db(sum(v * v for v in x) / size)


def find(e):
    """The events in a list of 10 ms levels, as (first, last) windows."""
    if not e or max(e) < SILENT:
        return []
    found, under = [], max(e) - BELOW
    for i, v in enumerate(e):
        if v > under:
            if found and i - found[-1][1] <= GAP:
                found[-1][1] = i
            else:
                found.append([i, i])
    return [(a, b) for a, b in found if b > a]


def floor(e, found):
    """The noise between the sounds, away from their decay; None when the file has no such place."""
    quiet = [v for i, v in enumerate(e) if not any(a - 2 <= i <= b + 15 for a, b in found)]
    return sorted(quiet)[len(quiet) // 5] if len(quiet) >= 5 else None


def quiet_enough(e, event, noise):
    return max(max(e[event[0]:event[1] + 1]) - DECAY, -99 if noise is None else noise + 6)


def decay(e, event, noise):
    """The last window of the sound with its decay."""
    a, b = event
    under = quiet_enough(e, event, noise)
    while b + 1 < len(e) and max(e[b + 1:b + 3]) > under:
        b += 1
    return b


def cut_off(e, found):
    """Whether the file ends while its last sound is still ringing."""
    noise = floor(e, found)
    return decay(e, found[-1], noise) + 1 >= len(e) and e[-1] > quiet_enough(e, found[-1], noise)


# ---- commands

def events(path):
    raw, x = read(path), read(path, LOW)
    e, whole = windows(x), windows(raw)
    found = find(e)
    under = floor(whole, found)
    wrong = []
    if found and under is not None and under > -75 and max(whole) - under < 60:
        wrong.append(f"noise under it, only {max(whole) - under:.0f} dB down")
    if found:
        loss = loudness(raw) - loudness(read(path, 200))
        if loss > 3:
            wrong.append(f"mostly low rumble, {loss:.0f} dB of it under 200 Hz")
    print(f"{Path(path).name}: {len(found)} event{'' if len(found) == 1 else 's'} in {len(x) / RATE:.2f} s"
          + "".join(f"; {w}" for w in wrong))
    for n, (a, b) in enumerate(found, 1):
        end = found[n][0] if n < len(found) else len(e)
        print(f"  {n:>2}  at {a / 100:5.2f} s  {(b - a + 1) * 10:>4} ms  {level(x[a * WIN:end * WIN]):6.1f} dB"
              + ("  CUT OFF by the end of the file" if n == len(found) and cut_off(whole, found) else ""))


def start(x, e, found, n, noise):
    """The sample where event n begins: its own 22 dB, in steps of 1 ms, back to the quietest point before it."""
    a, b = found[n]
    before = range(found[n - 1][1] + 1 if n else 0, a)
    quietest = min(before, key=lambda i: e[i], default=None)
    first = 0 if quietest is None else quietest * WIN
    fine = levels(x[first:(b + 1) * WIN], MS)
    under = max(max(e[a:b + 1]) - BELOW, -99 if noise is None else noise + 6, -99 if quietest is None else e[quietest] + 6)
    i = next((i for i in range(a * 10 - first // MS, len(fine)) if fine[i] > under), a * 10 - first // MS)
    while any(v > under for v in fine[max(0, i - 5):i]):
        i -= 1
    return max(0, first + (i - 2) * MS)


def cut(path, numbers, out, like=None, want=None, low=LOW):
    out = Path(out)
    found, whole = find(windows(read(path, LOW))), windows(read(path))
    for n in numbers:
        if not 1 <= n <= len(found):
            sys.exit(f"{Path(path).name} has {len(found)} events, not {n}")
    files = [out] if len(numbers) == 1 else [out.with_name(f"{out.stem}-{i}{out.suffix}") for i in range(1, len(numbers) + 1)]
    if {f.resolve() for f in files} & {Path(p).resolve() for p in (path, like) if p}:
        sys.exit(f"{out} would replace a sound it is made from: give another name")
    if like:
        want = level(read(like))
    x = read(path, low)
    e = windows(x)
    noise = floor(e, found)
    out.parent.mkdir(parents=True, exist_ok=True)
    for n, f in zip(numbers, files):
        a = start(x, e, found, n - 1, noise)
        last = decay(e, found[n - 1], noise)
        b = min(len(x), (last + 2) * WIN)
        if n < len(found):
            b = min(b, start(x, e, found, n, noise))
        y = x[a:b]
        tail = b - (found[n - 1][1] + 1) * WIN
        fade = min(40 * MS, max(5 * MS, tail), len(y) // 2)
        for i in range(min(MS, len(y))):
            y[i] *= i / MS
        for i in range(fade):
            y[-1 - i] *= i / fade
        loudest = max(range(0, len(y), MS), key=lambda i: sum(v * v for v in y[i:i + 5 * MS])) // MS
        gain = 0 if want is None else want - level(y)
        room = CEILING - 20 * math.log10(max(1e-5, max(map(abs, y))))
        short = gain - room
        k = 10 ** (min(gain, room) / 20)
        with wave.open(str(f), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            pcm = array.array("h", (round(v * k * 32767) for v in y))
            if sys.byteorder == "big":
                pcm.byteswap()
            w.writeframes(pcm.tobytes())
        print(f"{f}: event {n}, {len(y) / MS:.0f} ms, loudest at {loudest} ms, {level(y) + min(gain, room):.1f} dB"
              + (f", {short:.1f} dB lower than asked: its peak is at the {CEILING} dB ceiling" if short > 0.05 else "")
              + (", CUT OFF by the end of the source" if n == len(found) and cut_off(whole, found) else ""))


PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>%(title)s</title>
<style>
:root { color-scheme: light dark }
body { font: 17px/1.5 system-ui, sans-serif; max-width: 760px; margin: 0 auto; padding: 32px 20px }
h1 { font-size: 28px; line-height: 1.2; margin: 0 0 24px }
h2 { font-size: 19px; margin: 28px 0 10px; overflow-wrap: anywhere }
div { display: flex; flex-wrap: wrap; gap: 10px }
button { font: 600 20px system-ui, sans-serif; min-width: 72px; min-height: 56px; padding: 0 18px; cursor: pointer;
  border: 1px solid GrayText; border-radius: 10px; background: Canvas; color: CanvasText }
button:focus-visible { outline: 3px solid Highlight; outline-offset: 2px }
button.on { background: CanvasText; color: Canvas }
</style></head><body>
<h1>%(title)s</h1>
%(sections)s
<script>
const sounds = %(sounds)s
let ctx, playing = [], timers = []
const decoded = sounds.map(g => g.map(() => null))
function sound(g, i) {
  return decoded[g][i] ??= ctx.decodeAudioData(Uint8Array.from(atob(sounds[g][i]), c => c.charCodeAt(0)).buffer)
}
async function play(g, list) {
  ctx ??= new AudioContext()
  ctx.resume()
  const all = await Promise.all(sounds[g].map((_, i) => sound(g, i)))
  playing.forEach(s => s.stop())
  timers.forEach(clearTimeout)
  document.querySelectorAll(".on").forEach(b => b.classList.remove("on"))
  timers = []
  const now = ctx.currentTime + 0.05
  playing = list.map(({ i, at, rate }) => {
    const s = ctx.createBufferSource(), b = document.querySelector(`[data-g="${g}"][data-i="${i}"]`)
    s.buffer = all[i]
    s.playbackRate.value = rate
    s.connect(ctx.destination)
    s.start(now + at)
    timers.push(setTimeout(() => b.classList.add("on"), at * 1000 + 50),
                setTimeout(() => b.classList.remove("on"), at * 1000 + (list.length > 1 ? 150 : 250)))
    return s
  })
}
function fastTaps(n) {
  const list = []
  for (let t = 0, last = -1; t < 20; t++) {
    let i = Math.floor(Math.random() * (last < 0 || n < 2 ? n : n - 1))
    if (n > 1 && last >= 0 && i >= last) i++
    list.push({ i, at: t / 8, rate: 0.95 + Math.random() * 0.1 })
    last = i
  }
  return list
}
document.addEventListener("click", e => {
  const b = e.target.closest("button")
  if (!b) return
  const g = +b.dataset.g
  play(g, b.dataset.i ? [{ i: +b.dataset.i, at: 0, rate: 1 }] : fastTaps(sounds[g].length))
})
</script></body></html>
"""


def page(out, title, groups):
    sections, sounds = [], []
    for g, group in enumerate(groups):
        name, _, files = group.rpartition("=")
        files = [Path(f.strip()) for f in files.split(",") if f.strip()]
        fast, name = name.rstrip().endswith("*"), name.strip().rstrip("*").rstrip()
        if not name or not files:
            sys.exit(f'"{group}": write it as "Name=a.wav,b.wav"')
        for f in files:
            if not f.is_file():
                sys.exit(f"{f}: no such file")
        sounds.append([base64.b64encode(f.read_bytes()).decode() for f in files])
        name = html.escape(name)
        buttons = [f'<button data-g="{g}" data-i="{i}" aria-label="{name} {i + 1}">{i + 1}</button>' for i in range(len(files))]
        if fast:
            buttons.append(f'<button data-g="{g}">Fast taps</button>')
        sections.append(f"<section><h2>{name}</h2><div>{''.join(buttons)}</div></section>")
        print(f"{html.unescape(name)}: " + ", ".join(f"{i} = {f.name}" for i, f in enumerate(files, 1)))
    Path(out).write_text(PAGE % {"title": html.escape(title), "sections": "\n".join(sections), "sounds": json.dumps(sounds)},
                         encoding="utf-8")
    print(Path(out).resolve())


def main(argv):
    cmd, args, options = argv[0] if argv else "", [], {}
    rest = iter(argv[1:])
    for a in rest:
        if cmd == "cut" and a in ("--like", "--level", "--low"):
            options[a[2:]] = next(rest, None) or sys.exit(f"{a} needs a value")
        else:
            args.append(a)
    if cmd == "events" and args:
        for f in args:
            events(f)
    elif cmd == "cut" and len(args) == 3 and not {"like", "level"} <= set(options):
        try:
            numbers = [int(n) for n in args[1].split(",")]
            want, low = (float(options[k]) if k in options else d for k, d in (("level", None), ("low", LOW)))
        except ValueError as err:
            sys.exit(f"not a number: {err}")
        cut(args[0], numbers, args[2], options.get("like"), want, low)
    elif cmd == "page" and len(args) >= 3:
        page(args[0], args[1], args[2:])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
