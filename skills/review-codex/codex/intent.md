# Stream: intent — adherence to the ticket and fit with the app

Two questions: does the change do what the ticket and the decided changes ask, and nothing it should not; and does it
make sense in the app's flow. Claude wrote the checks and judges the gaps: you map each check to the code, and never
rewrite a check or decide whether a gap was intended.

Split into parts, `a` does §1 and writes `## Adherence`, `b` does §2 and writes `## Fit`; each writes only its own
Coverage line and extra line.

## 1. Adherence (always, whatever the focus questions)

For each check `AC1…` and each decided change `C1…` in the brief (where a `C` and an `AC` disagree, the `C` is the
target):

- status: `met` | `met, risk <id>` | `partial` | `missing` | `not verifiable from code`. `met` when normal use
  satisfies the check and only an `almost impossible` or `rare` race or failure breaks it: the risk stays a finding
  and the row says `met, risk <id>`. `partial` is a gap a user reaches in normal use, and also a rare case whose
  impact is `data loss` or `wrong data on the server`;
- where it is done: the code path from the user action or trigger (screen, button, background job, sync) to the
  effect (state, request, DB row, UI), with `file:line` at each hop;
- for `partial` or `missing`, the case left out: a platform, offline, an existing install, an error path, another
  entry point to the same feature.

Then:

- **Unrequested changes**: what the diff changes that no `AC` and no `C` asks for (behaviour changed silently), and
  the out-of-scope lines it crosses.
- **PR description mismatches**: statements of the PR description the code contradicts, and user-visible changes or
  `C`s it leaves out.
- Behaviour the ticket leaves open is looked up in the knowledge base the brief names, not guessed. When the ticket
  or the knowledge base puts the feature behind a flag, check that every new path is gated and the flag-off path is
  unchanged.

A `missing` or `partial` row that is a bug is also a finding.

## 2. Fit with the app

Judge the approach, not the lines:

- Altitude: the layer the change sits in (UI, ViewModel, use case, repository, sync, platform) and whether the cause
  or the responsibility lives there; a fix patched at one caller while the other callers keep the problem.
- Flows: grep the entry points that reach the changed code, up to the screens and background jobs, and say for each
  whether it still behaves right: navigation and back stack, restart and process death, offline and sync,
  background work, existing installs and migrations, both platforms.
- Consistency: does it do things the way the app already does them elsewhere (state handling, errors, logging,
  analytics, strings). Line-level duplication is the code stream's job; mention only a second mechanism for
  something the app already has a mechanism for.
- Proposed verdict, for Claude to decide: `fits` | `fits with changes` | `wrong approach`, with the reason in 2–4
  lines and the counterexamples behind it; for `wrong approach`, the approach that would fit and the existing code it
  would build on.

## Report sections

Before `## Coverage`:

1. `## Adherence`: one row per `AC` and `C` → status → `file:line` → gap; then "Unrequested changes" and "PR
   description mismatches", each a list or "none".
2. `## Fit`: the proposed verdict and its reason.

`## Coverage`: one line for adherence, one for fit. Under Evidence: the hops of each row, and the flow map, one line
per entry point (entry → changed code → effect → still right?).

Final message extra line: the adherence count (`met` / `met, risk` / `partial` / `missing` / `not verifiable from
code`, unrequested changes) and the fit verdict.
