# review-codex: weighing findings and gaps (§5)

Read before verifying (SKILL.md §5 step 3), and again after a compaction. The check run follows the Adherence, Parity
and Analytics sections too: with a check run, the rows below were already opened once, and you open again the ones
step 3 names.

## Fields and advice

Each blocker, bug and risk carries `likelihood` (`almost impossible` · `rare` · `possible` · `likely` ·
`certain`), `impact` (`data loss` · `wrong data on the server` · `analytics wrong or missing` · `crash` · `blocked
flow` · `wrong UI or message` · `app recovers` · `no visible effect`) and `fix cost` (`1–2 lines` · `small` ·
`medium` · `large`). Recompute the likelihood from who reaches the path, since Codex tends to overstate it, and
look at the minimal fix yourself. Then weigh them into an **advice**: `fix in the PR` · `optional fix` ·
`separate ticket` · `leave it`. The harm has to be worth the change:

- `data loss` or `wrong data on the server` gets fixed unless it is `almost impossible`;
- `analytics wrong or missing` counts in full when the product could one day ask about that flow (a feature step,
  an outcome, a funnel, a flag rollout): then it follows the rule above, since it cannot be cleaned after
  release. A minor one (a cosmetic property, an event nobody reads) may get `leave it`, but is always listed in
  the recap. In doubt, report it;
- a `rare` bug where the `app recovers` or with `no visible effect` does not earn a `medium` or `large` fix
  (`leave it`, or `separate ticket` if it can grow);
- a real bug with a `1–2 lines` fix is `fix in the PR`.

## Adherence (intent stream)

Open the cited lines of every `partial`, `missing` and unrequested change, and of the `met` rows of the checks a
user would try first. Put each gap in one of four kinds:

- **implementation gap**: the code departs from an `AC` and no `C` covers it → a finding (`requirements`);
- **ticket out of date**: the code follows a `C` the ticket does not say → the ticket text to change;
- **unrequested change**: no `AC` and no `C` asks for it → a question: does it stay (then the ticket and the PR
  description must say it) or go (then a finding);
- **PR description out of date**: it promises what the code does not do, or leaves out a `C` or a change a user
  of the app would notice → the PR text to change.

For deferred work, open each cited `tracked` and `partly` ticket. Check its title, status and the line that names
the item or only its area. Confirm it belongs to or is linked to the change's project. Correct the row if the
ticket does not support it, and say if it could not be reopened. Give advice for "Ticket and PR updates":

- `untracked` → a ticket to open;
- `partly` → the missing part to add to that ticket;
- `tracked` with a PR description status other than `yes` → the line to add.

A check is `met` when normal use satisfies it and only an `almost impossible` or `rare` race or failure breaks it: the
risk stays a finding and the row reads `met, risk <id>`; it does not stop `adheres`. A gap a user reaches in normal
use is `partial`, and so is a rare case whose impact is `data loss` or `wrong data on the server`.

Verdict: `adheres` (every check met, no gap) · `adheres, with decided changes` (the code is right, only the ticket
or the PR text lags behind) · `does not adhere` (an implementation gap, or an unrequested change not kept).
Fit: decide the proposed `fits` · `fits with changes` · `wrong approach`.

## Parity (when it ran)

- Every `missing` and `different` row: open the original at the brief's revision and look for the behaviour in the new
  code yourself, by what it does. Found elsewhere, or no effect on the user or the data: drop it.
- Every `tracked` row: read the cited ticket, document or PR. It must name that behaviour and still be open;
  otherwise the row goes back to `missing` or `different` and is a finding.
- Every `declared` and `out of scope` row: open the quoted line or rule. It must say this difference or exclude this
  behaviour; otherwise the row is `missing` or `different`. A difference written in the change's own docs but not in
  the PR description, when a user would notice it: the PR description is out of date.
- What is left is a finding (`parity`), weighed as above. Its fix is either to match the original or to declare the
  difference with its reason: which one is the author's or the user's choice, so say both. `separate ticket` when the
  behaviour belongs to a later piece of work: give the ticket's title and text in one or two lines.
- The same gap also reported by the intent or analytics stream, or by two parity parts, is one finding: keep the
  original's evidence.
- A row of "Moved since the revision" is a question, never a finding.

## Analytics

A missing event that the ticket, a `C` or the decided list excludes is dropped; one the ticket asks for is a
finding; one nobody decided is a question for the author or the user, not a bug. A firing or frequency doubt
reading cannot settle goes to the follow-up round as a device recheck.
