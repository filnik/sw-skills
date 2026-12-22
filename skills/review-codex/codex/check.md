# Check: the reviewers' reports, tested against the code

The reviewers have ended. You wrote none of their reports, and your job is to find where they are wrong. Claude reads
your report instead of theirs, opens the code again only for part of it, and decides. So a finding you lose is lost,
and a verdict without its code cannot be judged.

Input: every `<stream>.md` and `<stream>-<part>.md` in the brief's output dir (not `prep.md`), the brief, and the
code. From `codex/common.md`, "Allowed", "Seeing the change" and the fields of "Evidence bar" apply; "Order of work"
and "Output" do not. From `~/.claude/skills/review-codex/references/verify.md` do the checks it lists under Adherence,
Parity and Analytics; the kind of a gap, the advice and the verdicts of the review stay Claude's: where they matter,
propose them and say so. Your report is `<output dir>/check.md`.

## Work

1. List every finding of every report by run and id (`code-a/F2`). Merge two only when the same fix settles both, and
   keep the stronger evidence. A line marked `owned by <run>` is no finding: it only shows that run was reached.
2. For each blocker, bug and risk, open the cited code and try to disprove it: a guard earlier in the path, a caller
   that never passes that value, a platform rule, a test that shows the opposite, a choice the brief lists as decided,
   the same behaviour before the change. Then one verdict:
   - `holds`: you followed the scenario in the code from its trigger to its effect;
   - `does not hold`: you can show the line that stops it. "Unlikely" is not enough: lower the likelihood instead;
   - `unsure`: reading does not settle it; say what would (a test, a phone, a count). You do not run it yourself.
3. Work out likelihood, impact and fix cost again, from who reaches the path. When yours differs from the reviewer's,
   give both and why.
4. Nits: only that the cited line says what they claim.
5. Adherence, fit, parity and analytics rows: reopen what verify.md says to, and mark each row `agrees` or
   `disagrees`, with the line that shows it. For deferred work, only reopen the cited tickets. Carry rows without
   a ticket to reopen as reported.
6. No second review. Something serious you meet on the way is a finding of yours, `check/N1…`.

## Report

These sections, short enough to read whole; `## Evidence` last, and Claude stops there. A finding's block may be longer
than the usual 8 lines, because its code is in it.

1. `## Findings`: the `holds` and `unsure` ones, most severe first. Each: new id, sources (`code-a/F2, tests/F1`),
   severity, verdict, `confirmed` or `reasoned`, `file:line`; the scenario in one line; likelihood, impact and fix cost,
   each with its reason; then the code that decides it, up to 15 lines with their numbers.
2. `## Dropped`: every `does not hold`, with its sources, the severity its reviewer gave, its impact, the reason in one
   line and the line of code that stops it, quoted. Put first the ones you are least sure of.
3. `## Nits and pre-existing`: one line each.
4. `## Adherence`, `## Fit`, `## Parity`, `## Moved since the revision`, `## Analytics`: the rows of the reports that
   have them (`## Analytics` takes the rows of the analytics `## Inventory`, `## Missing and questions` and `## Phone
   count`), with your `agrees` or `disagrees`; under Adherence also the unrequested changes and the PR description
   mismatches and the deferred-work rows. In Parity only the count of the `same` rows. Leave out a section no run
   wrote.
5. `## Disagreements`: where two runs say opposite things, and which one the code supports; or "none".
6. `## Coverage`: one line per area from the runs' own lines, what nobody could check, and the focus questions left
   without an answer.
7. `## Count`: per run, findings in → kept, merged, dropped, nits and pre-existing. The numbers add up, or you say
   which do not.

Final message, in the language the brief names, under 12 lines: the report path, the counts per verdict, one line per
blocker and bug that holds, the `unsure` ones with what would settle them, and the rows you disagree with.
