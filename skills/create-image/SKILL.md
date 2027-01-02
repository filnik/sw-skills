---
name: create-image
description: Makes or edits pictures without wasting credits - photos, illustrations, icons, slide and web visuals, small animated GIFs. Starts free with Codex's image tool, one picture per direction in its real place, and pays Higgsfield (quoted first, with a spending limit) only for what Codex cannot give - exact ratio, 2K, the same person again, a set. Use for "/create-image", "make an image of…", "add a picture to this slide", "edit this photo", "an icon set", "an animated icon", "generate it with Higgsfield", "crea un'immagine", "fammi un'immagine", "modifica questa foto", "aggiungi un'immagine alla slide", "fai un'icona animata", "una gif". Not for video (create-video) or sound (create-sound), charts (draw them with code), app mockups (mobile-design), or real screenshots of an app.
---

# create-image

Cheap while the idea is open, quality once it is chosen. Two rules come from sessions where half of the credits were
thrown away: **one picture per direction before a set**, and **judge it where it will live**, not alone.

The paid part goes through `shared/media.py`, whose header lists its commands. If commands run in a sandbox, run it
outside from the first call: inside, `higgsfield` fails with misleading errors ("No workspace selected").

## 1. Brief

Print this skill's section of the project's playbook, if there is one, and follow it (brand, style, folder):
`python3 "${CLAUDE_SKILL_DIR}/../../shared/project_config.py" section create-image`

Then settle, from the request and the conversation: where the picture goes and at what size, what it must make the
reader understand, what it sits next to (look at that page or slide first), photo or drawing. Ask only what changes the
picture. Two things are said without being asked:

- the place needs no picture, when it would only decorate;
- it should be real: a screenshot, the actual product, a chart. Never generate those, nor text or logos.

People are invented. A real person's photo gets only light, background, colour and small touch-ups.

Folder: the one the playbook names, else `media/<slug>/` in the project, out of git unless the user wants it in.
Everything stays there: prompts, sources, takes.

## 2. First picture, free

Read `${CLAUDE_SKILL_DIR}/../../shared/media-models.md` §Prompts. Write `<folder>/ask.md`, with absolute paths:

```
Use your built-in image_gen tool once per picture below. No scripts, no other tool, no retry.
1. <prompt: subject, setting, light, style, orientation> → copy the result to <folder>/<name>.png
Final message: per picture its path and pixel size, and the exact error if any.
```

For an edit, start the line with `Load <absolute path> with view_image, then edit that exact image:`. For an animation
say "as an animated GIF, <2-16> frames, <ms> each" and the movement frame by frame. One Bash call alone,
`run_in_background: true`; without `--gif` for still pictures:

`bash ~/.claude/skills/sub-codex/scripts/sub-codex.sh --needs-codex --gif --model gpt-6-luna --effort high --name img-<slug> --file <folder>/ask.md`

About a minute a picture; split independent pictures over several runs with different names. What comes out: 1200-1700
px on the long side, a ratio close to the one asked (crop it), GIFs of 312-352 px.

Exit 4 (Codex may not work in this folder) or no Codex: go to §3 with `nano_banana_3`, and say so.

Several directions = one picture each, the most telling one of its set, never the whole set. Look at each once, put
it in its place (or beside what it will sit next to) and give the user the paths or the link, numbered, with your pick
first. Then stop: the set starts after the answer.

## 3. When Codex is not enough

Only for: exact ratio or 2K, a detail Codex keeps getting wrong after one corrected try, the same person or room
across pictures, a large set in one style. Model from §Picks. Write `<folder>/takes.json` (format in the header of
`media.py`; `python3 "${CLAUDE_SKILL_DIR}/../../shared/media.py" quote` names a wrong parameter), then:

```
python3 "${CLAUDE_SKILL_DIR}/../../shared/media.py" quote <folder>/takes.json
python3 "${CLAUDE_SKILL_DIR}/../../shared/media.py" run <folder>/takes.json --max <the quoted total>
```

Tell the user the model and the credits before `run`. Up to 5 credits, say it and go. Above, or when it is a set, ask,
and ask only that.

## 4. Deliver

- Check at the size it will be seen: hands, faces, text that slipped in, the thing it must show, the crop.
- For an edit, compare with the original side by side: what had to stay the same did.
- Export for the place (web: at most twice the shown size, JPEG or WebP; transparent only when needed).
- Give the path or the link, one line on the choice, the credits spent. For paid takes record the verdict:
  `python3 "${CLAUDE_SKILL_DIR}/../../shared/media.py" mark <folder>/<name>.json used|rejected "<why, in the user's words>"`.
- Rejected twice on the same point: change the approach (another model, a real photo, no picture), not the adjective.
