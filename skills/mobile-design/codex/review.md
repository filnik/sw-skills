# mobile-design: review the canvas

A designer agent drew mobile app screens on a Design canvas from a brief. You review the drawn files; your findings
are forwarded to the designer as written. The run folder is at the end of this prompt.

## Read

1. `<run folder>/brief.md` (skip `## Sources`): what had to be drawn and the decisions not to reopen. A value or
   element that breaks a design rule in its `## Decisions` (allowed sizes, for one) is a finding.
2. `~/.claude/skills/mobile-design/references/critique.md`: the checks, their severities and how to detect them.
3. `~/.claude/skills/mobile-design/references/states.md`: the state set the canvas must cover.
4. The canvas in `<run folder>/canvas/project/`: `canvas.json` (pages, artboards, sizes, installed design systems)
   and every `.dc.html` outside `project/ds/`. Artboards are static HTML with inline styles: read sizes, colors and
   copy from the markup. A mounted design-system component (`<x-import component-from-global-scope=…>`) counts as
   compliant inside; check only how it is used.
5. When `canvas.json` lists a design system: its rules or linter on this machine, if any (look for a plugin named
   after it under `~/.claude/plugins`, for example a `commands/*check*.md` or `topics/*.md`). Its rules win over
   `critique.md`.
6. For a platform-fit judgement in doubt: the page in `references/platform-sources.md`, cited in the evidence.

Read only; write nothing but `<run folder>/review.md`. You cannot render the artboards: do not try.

## Output

`<run folder>/review.md`:

- `## Findings`: at most 15, one line each in the format at the end of `critique.md`. No findings: one line saying
  so, and the checks run.
- `## Evidence`: per finding, the markup or values that show it (`file:line`, the measured value, the contrast
  ratio computed).

Final message: the counts by severity and the three most important findings.
