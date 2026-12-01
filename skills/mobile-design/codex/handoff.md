# mobile-design: write the handoff spec

A design was picked and drawn whole on a Design canvas. Write the spec a developer implements it from. The run folder
is at the end of this prompt.

## Read

1. `<run folder>/brief.md` (skip `## Sources`).
2. `~/.claude/skills/mobile-design/references/handoff.md` (the spec format) and `mobile-craft.md` §Handoff annotations
   in the same folder.
3. The canvas in `<run folder>/canvas/project/`: `canvas.json` and every `.dc.html` outside `project/ds/`. Values come
   from the markup; a mounted design-system component is named, not re-specified.
4. The repo's design-system code (theme, tokens, shared components) for the token and component names to map to.
   A value with no token: say so and propose the nearest one.

Read only; write nothing but `<run folder>/handoff.md`. No build.

## Output

`<run folder>/handoff.md`: per screen in flow order, the sections of `handoff.md` plus the behaviour annotations;
then the shared components; then `## Gaps` (values or behaviour the canvas leaves undefined, each with a proposal).
Final message: the path, the screens covered, the number of gaps and the three that matter most.
