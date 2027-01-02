---
name: web-design
description: Designs websites that do not look generated - landing pages, marketing and studio sites, redesigns, a single hero - as real pages to open in the browser. Studies strong references online, gives every direction one idea of its own, makes the key pictures before the code (create-image, Higgsfield), then one agent per direction builds the opening and two scenes; the user picks one and only that one is completed. Use for "/web-design", "design a site for…", "redo this website", "a landing page for…", "make the hero better", "propose 3 versions of the site", "the UI looks basic", "fai il sito di…", "rifai questo sito", "una landing per…", "proponi delle varianti del sito", "fammi una hero di qualità", "la UI è troppo basic". Not for app screens (mobile-design), reports, dashboards and documents (artifact-maker), a picture or a video alone (create-image, create-video), or small fixes to a page whose look is settled.
---

# web-design

Claude frames, directs the pictures and judges; one agent per direction builds; the user chooses. Three rules,
learned from a first round refused as too basic and a second one that was liked:

- **Pictures before code.** A page designed around empty boxes stays a page of boxes.
- **One idea per direction.** Same copy and same order in three palettes is one design, not three.
- **First scenes, then the choice.** An opening and two scenes show whether a direction works. Of three whole sites,
  two are thrown away.

`K` is `${CLAUDE_SKILL_DIR}`. Work folder `<out>`: the one the playbook or the user names, else `proposals/<slug>/` in
the project. It holds `facts.md`, `references.md`, `directions.md`, `pictures/` and one folder per direction,
`<n>-<name>/`. Throwaway shots go to the scratchpad. In prompts to agents write every path out, absolute.

## 1. Frame

Print this skill's section of the project's playbook, if there is one, and follow it (brand, rules, folder):
`python3 "${CLAUDE_SKILL_DIR}/../../shared/project_config.py" section web-design`

**Mode**, from the request:

- `explore`: 3 directions (2 when the brief is narrow), opening and two scenes each. The default for a new site or a
  redesign.
- `hero`: only the opening of an existing page, in that page's own world; 2 or 3 ideas.
- `complete`: the look is given or already chosen. One direction in §3, its pictures in §4, then §7.

Write `<out>/facts.md`, at most 120 lines, every fact with its source. More than about five pages or files to read:
one `sub-claude` agent (class gathering) per independent source.

- Who visits, on what device, in what state of mind, and the one thing the page must get them to do.
- **What the page leads with**, confirmed by the user. A number, a duration or a prize found in the research is not the
  lead only because it is striking.
- Who or what has to be seen in the first screen, and how prominent the user wants it.
- The real copy, contacts, names as they must be written; missing facts as `[PLACEHOLDER: what]`, never invented.
- What may not be said: the trade's advertising rules in that country (health, law, finance and food have them: look
  them up), claims without proof, prices or people the user wants left out.
- The real pictures there are, their size and quality, and whether new ones can be taken.
- For a redesign: shots of today's site, wide and phone, and what the user likes in it.

Ask in chat only what changes the design, with your recommendation first.

## 2. References

Read `$K/references/sources.md` and collect 5 to 8 references: at most 3 from the client's trade (to know what
everybody does there, and avoid it), the rest from fields that share a material, a gesture or a mood with the subject.
Look at each as a picture, not only as text. In `<out>/references.md`, one line each: link, the single idea, the
technique, what we take, what we leave. Take the principle, never the layout, the copy or the pictures.

## 3. Directions

Read `$K/references/heroes.md`. Write `<out>/directions.md`: the rules common to all (from `facts.md`), then per
direction a section `## <n> · <name>`, at most 25 lines:

- **Thesis**: one object, gesture or place from the subject's own world that does a job in every scene. If the page
  stands without it, it is decoration.
- **Material**: what the page is made of (paper, paint, metal, cloth, light), 4 to 6 colors with a job each.
- **Opening**: the hero pattern, where the headline sits, where the person or the product is, what moves, once.
- **Two more scenes**, each composed differently from the opening and from each other (not in `hero`).
- **Pictures** it needs, wide and phone.

Directions differ in copy and order too, within the facts. Three checks before going on:

- **Swap test**: exchange the pictures of two directions. If both still work, they are the same design; redo one.
- **Neighbour test**: would a competitor get the same page from the same request? Redo it.
- **For a redesign**, direction 1 stays close to today's site: whoever knows it must recognize it and find it better.
  Clients often keep more of the old look than they say.

## 4. Pictures, before any code

Read `$K/references/technique.md` §Pictures and §Rights, then use `create-image` with `<out>/pictures/` as its folder;
its quotes and spending rules hold.

1. **One key picture per direction**, wide, at the final ratio, judged with its headline laid over it in a throwaway
   page. Show them to the user, each with its thesis in one line, and wait: changing direction here costs one picture.
   If they already said to go ahead, go.
2. **The rest of the set**: each key picture recomposed for the phone, the scenes, the cut-out of the real portrait or
   product. Count about four pictures a direction.

- A generated picture is atmosphere. It never stands for the client's real place, people, product or results.
- A real person appears only in a real photo: cut-out, crop, light and color. No new face, body, pose or animation.
- A poor real photo is no reason to generate a fake one: show it small or in depth, and ask for a shoot.
- No picture tool at all: choose patterns that type or the client's own photos can carry, and leave the prompts in
  `directions.md`.

## 5. Build the first scenes

One agent per direction, in parallel up to what the quota allows; `subagent_type: sub-claude`, class judgement (model
and effort from the quota line; without one, leave them out). Prompt:

```
Follow <K>/builder.md.
Facts: <out>/facts.md
Direction: <out>/directions.md, section "<n> · <name>", and its common rules
References: <out>/references.md
Pictures: <out>/pictures/
Existing page: <path or URL, for a redesign or `hero`; else none>
Write only in: <out>/<n>-<name>/ and <scratchpad>/<name>/
Scope: opening only | opening and two scenes | whole site
Reply language: <user's language>
```

Keep the agent's ID: every later change to that direction goes to it.

## 6. Judge, then show

For each direction, before the user sees it:

- Look at the opening at 1440×900 and 390×844 and at one shot per scene, with the "Look" and "Code" rows of
  `$K/references/critique.md`: first the lead, the person or product, the one thing the page is for.
- **A new `sub-claude` agent tries it** (class judgement): in the first real use two directions of three had a blocker
  that builder and main session had missed. Nothing in the prompt says what a drawn shape should be:

  ```
  Try the site in <out>/<n>-<name>/. Change nothing; do not open directions.md or PLAN.md.
  From <K>/references/critique.md only the row "Drawn shape", first, and then the "Run" rows.
  Facts, after the first row: <out>/facts.md. Shots only in: <scratchpad>/try-<n>/
  ```

Compare what it saw in the drawn shapes with the direction. The faults you confirm go to the builder in one message.

Send each direction as it is ready: how to open it, 4 to 6 shots, what they see in three lines, your opinion, what is
still wrong and what was not checked. Then compare them in one short table, recommend one (or one with a scene of
another) and wait. Say so when you changed your mind.

A page about a real business stays a local file with `noindex` until the user says to publish it.

## 7. Complete the chosen one

Same agent, `Scope: whole site`: the remaining sections and pages, the forms and links that did nothing, the known
faults. Every new scene has its own composition and a reason to exist. In `hero`, completing means putting the chosen
opening into the real page: name its files in `Write only in`. Then:

- **Review** by a new `sub-claude` agent (class judgement) that did not build it. The findings you confirm go to the
  builder, one round. Prompt:

  ```
  Review the site in <out>/<n>-<name>/ following <K>/references/critique.md. Change nothing.
  Facts: <out>/facts.md. Direction: <out>/directions.md, section "<n> · <name>". Shots only in: <scratchpad>/review/
  ```

- **Hand over** what only people can do: real phones, Safari and Firefox, legal data, real photos, the owner's approval
  of every claim.

**Video** only now, and only if it says more than the page's own movement: `$K/references/technique.md` §Which motion,
then `create-video`, with the model and the credits told first.

## Afterwards

- Feedback goes to the same agent, word for word. In a new session start another with the prompt of §5, the direction's
  folder as `Existing page`.
- "It looks basic" is about the idea or the pictures, not the spacing: go back to §3 or §4, do not polish.

The rules in `references/` are adapted from third-party skills: see `NOTICE.md`.
