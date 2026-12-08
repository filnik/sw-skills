# mobile-design: write the design brief

A designer agent will draw mobile app screens on a canvas from the brief you write. It cannot read the code or the
product docs: everything it needs about the product comes from you. The run folder is at the end of this prompt.

## Read

1. `<run folder>/request.md`: the request in the user's words and the decisions already taken (canvas, mode, design
   system, platforms, source). Do not reopen them.
2. `~/.claude/skills/mobile-design/references/states.md`: the state set and the worst-case data to fill in.
3. The repo's rules (`AGENTS.md`, `CLAUDE.md`, nested ones for the touched areas) and the product knowledge base they
   name, for the intended behaviour. Read only.
4. The screens the request touches: the UI code (composables, views), navigation in and out, the screen state model
   (every state the UI can show today and what triggers it), the user-facing strings in the localization resources,
   the data shown (models, real limits: max lengths, counts, units), feature flags that gate it.
5. When the request names an existing canvas: `<run folder>/source-canvas.json`, its index, whose notes describe
   what each artboard shows and why.
6. When a platform convention is in doubt: the page in `~/.claude/skills/mobile-design/references/platform-sources.md`,
   cited in `## Sources`.

Do not change any file outside the run folder. No build, no phone.

## Output

Write `<run folder>/brief.md`, at most 120 lines, in English, these sections in this order:

- `# <title>`
- `## Goal`: who uses it, where (context of use), what job the screen does for them, in at most 4 lines; in
  `compare`, opening with what the change must do and why.
- `## Decisions`: the request's decisions and design rules, copied; a rule that names values to read from the code
  (a token scale) gets them listed here with their names.
- `## Screens`: in flow order. Per screen: purpose; content blocks in priority order, with the real copy from the
  strings (quoted) or proposed copy marked `NEW`; the primary action; the secondary actions; how the user arrives
  and leaves.
- `## States`: per screen, the states from `states.md` that apply, each with its real trigger and its copy.
- `## Edge data`: the worst-case values that apply, with the real limits from the code.
- `## Platform differences`: only where iOS and Android really differ for these screens.
- `## Today`: how the current screens look and behave, and what the request changes. Omit for new screens.
  In `compare` mode it is the base of every artboard, so per screen: the reference image (an absolute path from the
  request, else the repo's screenshot-test baseline of that screen in the closest state, found through the test
  that renders it; none found: say so), its size in dp/pt, and what in it differs from the case to draw (test data,
  state); then the layout top to bottom with real values (copy, sizes and colors with their token names, icons,
  order), enough to redraw the screen without guessing.
- `## Options` (`compare` only): per decision of the request, in its order and with its letters, what each option
  changes on which screen, element by element against `## Today`; the recommended one marked. No options beyond
  the request's.
- `## Assumptions`: what you decided without evidence.
- `## Open questions`: only those that change what gets drawn, each with your recommended answer.
- `## Sources`: `file:line` for every fact above (the designer skips this section).

No invented numbers or product facts: a missing one becomes `[PLACEHOLDER: what]` and an open question. Final
message: the brief's path, then the open questions, one line each.
