---
name: create-video
description: Makes short videos and their sound without wasting credits - clips with people, gags, product scenes, talking presenters, screen inserts, voice, effects, music. Agrees the story on a free storyboard or GIF, tries the hardest shot as a cheap draft on the same model as the final, and pays for full quality only on the draft the user chose, whose movement it keeps. Every paid step is quoted first, with a spending limit, and never sent twice. Use for "/create-video", "make a video of…", "animate this image", "a short clip for the slide", "add a voice over", "a sound effect for the video", "make it with Kling/Seedance/Higgsfield", "crea un video", "fammi un video", "anima questa immagine", "una clip per la presentazione", "aggiungi la voce", "un effetto sonoro per il video", "la musica per il video". Not for still pictures or small GIFs alone (create-image), sounds without a video, for a game or an app (create-sound), recording a real screen or phone, or cutting a long recording.
---

# create-video

Cheap while deciding, quality once decided, **on the same model**: a draft on another model proves nothing. In past
sessions about half of the credits went to takes thrown away, nearly always for something a free sketch or one draft
would have shown.

The paid part goes through `shared/media.py`, whose header lists its commands. If commands run in a sandbox, run it
outside from the first call: inside, `higgsfield` fails with misleading errors ("No workspace selected").

## 1. Brief

Print this skill's section of the project's playbook, if there is one, and follow it (brand, style, folder):
`python3 "${CLAUDE_SKILL_DIR}/../../shared/project_config.py" section create-video`

Settle from the request and the conversation, asking only what changes the video: where it plays and how big, how many
seconds, by when, whether anybody hears it, the one thing it must make the viewer feel or understand, how big the
reactions are. Then say, if true: a still picture or a GIF is enough (small, silent, decorative, a loop). It costs
nothing and does not distract from a speaker.

Folder: the one the playbook names, else `media/<slug>/` in the project, out of git unless the user wants it in.
Everything stays there: prompts, frames, takes, the edit.

## 2. Story, free

A table: shot, seconds, what happens in timed beats, camera, sound. 3 or 4 beats in 25-30 seconds, one text on screen
at a time. For movement or a gag, add a sketch the user can judge: a GIF of up to 16 frames made as in
`create-image` §2, or its key frames as pictures. It shows the story, not the timing: Codex plays it too fast, so
stretch it with ffmpeg before showing it.

The user answers on this, before any credit is spent. Skip it only when they gave the shot whole, or time is short
and the clip is one simple action.

## 3. First frame

Made or edited with `create-image`; a real photo of the place or the product is better. It fixes the person, the
clothes, the room, and leaves space for the movement and the crop. Everything the action needs is already visible in
it. For a before and after, edit one from the other. People are invented: never make a real person do or say something.

## 4. One draft of the hardest shot

Read `${CLAUDE_SKILL_DIR}/../../shared/media-models.md` whole and pick the model for this shot, not for the project.
Write `<folder>/takes.json` with **one take**, the action most likely to fail, at draft settings:

```json
{"takes": [{"name": "fall-1", "model": "kling_4_5_preview", "prompt": "Locked-off camera… 0 to 3 seconds: …",
            "params": {"draft": true, "duration": 10, "aspect_ratio": "16:9", "start-image": "first.png"}}]}
```

```
python3 "${CLAUDE_SKILL_DIR}/../../shared/media.py" quote <folder>/takes.json
python3 "${CLAUDE_SKILL_DIR}/../../shared/media.py" run <folder>/takes.json --max <the quoted total>
```

- Fix every warning `quote` prints, or know why not.
- **Money.** Before `run`, tell the user the model, the credits and what it makes. Up to 20 credits a round, say it and
  go. Above that, or for a final, ask, and ask only that: a yes to something else is not a yes to spend.
- Run it in the background and use the wait: the edit, the captions, the sound. Two takes with a real difference
  between them may go together when time is short; ten variations of one idea never.
- `run` never sends a take twice. After a timeout or a stop, run the same command again; a changed take gets a new name.

Look at the contact sheet for what the brief asked (order of the actions, face, hands, objects that change or vanish,
crop). Then give the user the link, numbered, with one line on what each take shows, and wait. The choice is theirs.

Wrong: change the one sentence that caused it and draft again. Wrong twice on the same point: change the approach
(another first frame, two shots instead of one, another model), not the adjectives. Right: draft the other shots
together, same continuity paragraph.

## 5. Final, only for the chosen draft

Look at the draft at the size it will be shown: it may be enough. If not:

`python3 "${CLAUDE_SKILL_DIR}/../../shared/media.py" routes <model> <job id of the draft>`

It prints what each way costs: the draft's own final, a new take, an upscale. Take the cheapest that keeps the
movement; for Kling that is a take with only `{"draft_job_id": "<id>"}`. The job id is in the draft's `<name>.json`. Cut
first, finish after: a shot the edit drops needs no final.

## 6. Edit and sound

ffmpeg, from the files in the folder: cut, crop, slow down, real screens and text on top, `-an` when nobody hears it.
Pace: calm, one or two seconds more on every change of screen. Fix a small flaw here (an earlier cut, a tighter crop)
instead of paying for a new take. Sound as in §Sound of the models file, each part a separate take and a separate file.

Export H.264, `yuv420p`, `+faststart`, no bigger than it is shown. In a slide or a page it starts when it is seen, not
when the page loads, and has a still picture as poster.

## 7. Deliver

The path or the link, what was not checked (you cannot hear the sound), the credits spent on drafts and on finals.
Record each verdict, in the user's words:
`python3 "${CLAUDE_SKILL_DIR}/../../shared/media.py" mark <folder>/<name>.json used|rejected "<why>"`

`python3 "${CLAUDE_SKILL_DIR}/../../shared/media.py" log` shows, per model, how much was used and how much thrown away, and why. Read it before a video of
more than one shot: when a pick of the models file keeps being rejected, propose to change the file.
