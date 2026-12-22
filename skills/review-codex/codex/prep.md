# Prep: the map of the change, before the brief

You run alone, before the reviewers. Claude knows the ticket and what was decided: from your report it writes the
brief every reviewer follows, and it opens the diff only where you send it. What you leave out, nobody looks for on
purpose. You prepare, you do not review: no verdict, no severity, and nothing about whether the ticket is met.

From `codex/common.md` read "Allowed" and "Seeing the change": they apply to you. The rest does not. Your report is
`<output dir>/prep.md`.

## Work

1. Read the whole diff, every untracked file, and the whole changed file where the hunk does not explain it.
2. For each changed signature or behaviour, find its callers and the entry points that reach it (screens, background
   jobs, sync, other platform).
3. Read the PR body, when there is a PR, and the rule files that match the touched areas.

## Report

No `## Findings` here: these sections, under 150 lines together, then `## Evidence` for anything longer. Claude stops
reading at `## Evidence`. Every statement about the code carries its `file:line`.

1. `## Size`: changed lines and files, code and tests only; docs, specs, lock and generated files apart.
2. `## Map`: one row per module or area: files → what behaves differently now → the entry points that reach it.
3. `## Triggers`: yes or no, with the place that says so, for each: analytics code touched, or a user-visible flow
   added or changed; an event whose count reading cannot settle (a loop, a collector, a recomposition, a retry);
   behaviour ported from an original app the prompt names; persistence or migrations; concurrency or sync; native
   resources; privileged code, secrets or parsers of untrusted input; release pipeline; a feature flag that must gate
   it; tests that only a run can judge.
4. `## Risks`: up to 10, `R1…`, ranked: where this change can break, the scenario in one line, and up to 8 lines of code
   when the judgement hangs on them.
5. `## Rules`: the rule files and sections that apply, each with the one line that matters here.
6. `## Questions`: up to 20 focus questions for the reviewers, `Q1…`, ranked by risk and grouped by area
   (correctness, leaks, security, performance, reuse, fit, parity, tests, analytics). Each has a yes/no or a number as
   its answer, says where to look and what counts as evidence, and asks what this change can break, not generic checks.
7. `## Not in the PR text`: behaviour the diff changes and the PR body does not mention, or "none"; "no PR" without
   one.

When your prompt also names a `prompt.md` with side notes to write, do it last, once `prep.md` is written: the one file
it names is yours to write too, nothing of it goes in the report, and your final message stays the one below.

Final message, under 8 lines: the report path, the size, the triggers that are yes, the three top risks, and what you
could not read.
