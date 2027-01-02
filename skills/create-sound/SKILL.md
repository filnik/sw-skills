---
name: create-sound
description: Makes sound effects, animal and character noises, ambiences, voice lines and music beds for games, apps, pages and videos without wasting credits. Lists the moments that need a sound, reuses what is there, takes free recordings for everyday noises, and generates the rest on Higgsfield with several sounds in one cheap take. Cuts them, brings them to the same level and gives the user a page to listen and choose. Every paid step is quoted first, with a spending limit. Use for "/create-sound", "make the sounds for…", "a sound effect for this button", "an animal noise", "a jingle", "background music for the game", "sounds for this animation", "crea i suoni", "fammi i suoni di…", "un effetto sonoro per il gioco", "il verso della rana", "una musichetta", "i suoni di questa animazione". Not for the sound of a video being made (create-video), transcribing a recording, or wiring the files into the app's code.
---

# create-sound

You cannot hear. Measures say when a sound starts, how long and how loud it is, never whether it is funny or right:
**the user's ear decides, and your work is to make listening quick**. In past sessions the money was never the problem
(a whole game's effects cost about 40 credits). The user asked to see each sound with a short video, because alone it is
hard to imagine.

The paid part goes through `shared/media.py`, the cutting through `shared/sound.py` (free, offline); their headers list
the commands. If commands run in a sandbox, run `media.py` outside from the first call: inside, `higgsfield` fails with
misleading errors ("No workspace selected").

## 1. The moments

Print this skill's section of the project's playbook, if there is one, and follow it:
`python3 "${CLAUDE_SKILL_DIR}/../../shared/project_config.py" section create-sound`

Read the project's own sound rules and the sounds it already has. Then write the table, from the animation's real
times and not from memory:

| Moment | What is seen, at which ms | Longest | How often | Loudness | From |
|---|---|---|---|---|---|

- **How often** decides most: a sound heard at every tap must be short, soft, and have 3 to 5 versions.
- **Loudness** is a rank against the sounds already there (quiet, normal, special), with one of them as reference.
- Two things at the same instant: one leads, the other goes about 40% lower or away.
- Music under it: tuned sounds only on the notes that fit it, or no notes at all.

Folder: the one the playbook names, else `media/<slug>/` in the project, out of git unless the user wants it in.

## 2. Where each sound comes from

In this order, and say it in the last column:

1. **One already in the project**, also at another pitch or cut shorter. Free, and it keeps the family together.
2. **A real recording, CC0**, for everyday things (wood, dice, doors, coins, steps, paper, water). For dice and wooden
   pieces the user chose real recordings. Never slow one down: "suono strano". Write the page it comes from and its
   licence beside the file.
3. **Generated**, for what nobody records: cartoon fights, creatures, magic, whooshes with a character.
4. **Drawn with code** (a synthesiser), for ticks, beeps and jingles that must be on a note or on an exact instant.

## 3. The model

Read `${CLAUDE_SKILL_DIR}/../../shared/media-models.md` §Picks and §Sound, and choose for each sound, not for the
project. Never take an effect from a music model or music from an effects model. When a pick there is marked as not yet
judged by ear, or two models are close, put the same sound from both in the first round: about 1 to 2 credits, and it
settles it.

## 4. One round, the riskiest sounds first

Start with the two or three sounds that decide the character (a voice, the most repeated hit), not with the whole
list. `<folder>/takes.json`:

```json
{"takes": [
 {"name": "slap-s1", "model": "seed_audio_1_5", "params": {"sample_rate": 48000},
  "prompt": "Sound effects only, dry, close. Five short wet cartoon slaps, a pause after each."},
 {"name": "splash-m1", "model": "mirelo_text_to_sfx_2", "params": {"duration": 2, "num_variants": 2},
  "prompt": "One heavy splash of a wooden piece into a deep stone well. Close microphone, completely dry, starts immediately."}]}
```

```
python3 "${CLAUDE_SKILL_DIR}/../../shared/media.py" quote <folder>/takes.json
python3 "${CLAUDE_SKILL_DIR}/../../shared/media.py" run <folder>/takes.json --max <the quoted total>
```

**Money.** Before `run`, tell the user the model, the credits and what they buy. Up to 10 credits a round, say it and
go. Above, ask, and ask only that. `run` never sends a take twice, not even one that FAILED: a changed take, or a new
try, gets a new name. Whether a failed one was paid back is in `higgsfield account transactions`.

## 5. Cut, level, look

```
python3 "${CLAUDE_SKILL_DIR}/../../shared/sound.py" events <folder>/*.wav
python3 "${CLAUDE_SKILL_DIR}/../../shared/sound.py" cut <folder>/slap-s1.wav 1,3,4,6 <folder>/cut/slap.wav --like <a sound of the project>
```

- `events` numbers the sounds in each file. Drop what it marks CUT OFF, or longer than the moment allows. A model rarely
  returns the number asked. "Noise under it" and "mostly low rumble" are warnings: `cut` lowers what is under 90 Hz
  (`--low` changes it), not a hiss.
- One number gives `slap.wav`; several give `slap-1.wav`, `slap-2.wav`… in the order asked, not with the event's number.
- `cut` prints where the loudest point falls ("loudest at 102 ms"): a slap can have a swish before it. Line up that
  point with the hit on screen, not the start of the file.
- Same level as the reference first, then the rank of the table, with `--level` in place of `--like`: the reference's
  level as `events` prints it, about 6 dB less for quiet, 3 more for special. These are starting points, the ear
  corrects them. A sharp hit may stay lower than asked, because it never clips; `cut` says by how much.
- A sound that feels thin is layered from two or three takes (the hit, the material, the tail), not generated again.
- Keep the raw takes: a new cut is free.

## 6. The user listens

Never a folder of files. In one go:

`python3 "${CLAUDE_SKILL_DIR}/../../shared/sound.py" page <folder>/listen.html "<title>" "Today=<today's file>" "Slap*=<folder>/cut/slap-1.wav,<folder>/cut/slap-2.wav"`

- One row per name, one numbered button per file; it prints which number is which file. The sound of today, if there is
  one, goes first. The star adds "Fast taps", 20 in a row at 8 per second, for the sounds that repeat.
- Give its path: it is one file, with the sounds inside.
- For a sound tied to an animation, also a short video or the prototype itself with the sound at its real ms: alone,
  a sound is hard to imagine in its place.
- Say your pick and why, what you could only measure, and ask for the numbers: "Slap 2, honk: today's".

Rejected: ask which it is, too real, too long, too loud, wrong character. Change that word. Rejected twice on the same
point: change the source (§2), not the adjective. "Today's one stays" is a good result, not a failure.

## 7. Deliver

- The files in the format the project uses, with the same names, and a list: name, length, level, where it comes from,
  the model and prompt or the recording's page and licence. A sound played on every tap: versions in turn, never the
  same twice in a row, pitch 0.95 to 1.05, and a limit on how many start in a second.
- Rights, in one line: Higgsfield's terms do not limit commercial use and do not promise a sound is unique; a generated
  sound is not CC0.
- The credits spent, and the verdict of every take that came back, in the user's words:
  `python3 "${CLAUDE_SKILL_DIR}/../../shared/media.py" mark <folder>/<name>.json used|rejected "<why>"`.
  When `media.py log` shows a pick of the models file rejected again and again, propose to change the file.
