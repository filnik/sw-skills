# review-codex: the report (§6)

Read when every run has ended, follow-ups, device recheck and cleanup included; read it again after a compaction.

In the user's language, for the head SHA reviewed, with the playbook's words for the English labels below. When
`<base>` came from `origin/<baseRefName>` (§1), say that ref may be stale.

1. **Verdict**, one line: `ready` | `needs work: N blocker, M bug` | `rethink` (the approach does not fit) |
   `incomplete: <stream> not checked`. N and M count only the findings whose advice is `fix in the PR`; with none, it
   is `ready`, but only when every planned stream ran. A planned stream that failed and was not redone: never
   `ready`, the verdict is `incomplete: <stream> not checked`, or `needs work: …; <stream> not checked`. A failed part
   makes its stream incomplete: name it (`<stream> part <x>`).
2. **Ticket adherence**: the adherence verdict (references/verify.md) with its reason in one line; then one row per
   `AC` and `C`: ID → `met` / `met, risk <id>` / `partial` / `missing` / `not verifiable from code` → code
   (`file:line`) → phone (`PASS` / `FAIL` / `N/A` / `not run`); then the unrequested changes, each with its question.
   **Deferred work**: item → where → what the user sees now → ticket and status, `partly` with its ticket and gap,
   `untracked` or `not searched` → in the PR description with its ticket, named without ticket, or absent. Keep
   any note on a ticket in another project or with no link to the change's project.
   **Compared with the original**, right after it, when the parity stream ran: how many behaviours were compared, at
   which revision, and how many are the same; then one row per other behaviour: status → original → new → finding id,
   or where it is declared or tracked, with the ticket's key and status; then what changed in the original since that
   revision, as questions.
3. `ReportFindings` with the verified findings, most severe first; category `requirements`, `design`,
   `correctness`, `leaks`, `security`, `performance`, `reuse`, `parity`, `test-coverage` or `analytics`;
   `verdict: CONFIRMED` when a command, a test or a phone showed it, `PLAUSIBLE` when it rests on reading. Right
   after it, a table with one row per bug: ID → likelihood, with its reason → impact, with what the user sees → fix
   cost, with the minimal fix → advice.
4. **Would do**: the findings advised `fix in the PR`, `optional fix` or `separate ticket`, one line each with what
   and why, then anything cheap and real from the streams' answers (a test that would still pass on a regression);
   the ones §7 applied marked done. **Would not do**: the `leave it` ones and the dropped findings, one line each
   with why (does not hold, reopens a decision, rare with a costly fix, a style the repo does not state).
5. **Ticket and PR updates** when a text lags behind or deferred work needs tracking. List the tickets to open or
   extend and the PR description lines to add (the owner's reference says how).
6. **Coverage**: one line per area (correctness, leaks, security, performance, reuse, fit, parity, tests,
   analytics): what was checked and the outcome; one line for the check run, with the findings it got, kept and
   dropped, how many you opened and which you overturned, or why there was none; one line for the cleanup when it
   ran; one for the clean-up (§5 step 7): what was deleted, what stayed and why, and which run had left a build or a
   copy in `$S`; one for what was not checked. No table of the focus questions: their answers feed the lists above.
7. **Phones**, one line each, with the evidence path of each FAIL, or why there was no device stream.
8. On a colleague's PR, the comment drafts (references/colleague.md).
9. **Recap**, last in the message. It opens with two links, the ticket's URL in its tracker (or "no ticket") and the
   PR's `url` (or "no PR yet"), plus the page's command on a colleague's PR (references/colleague.md), then these
   headings, a few bullets each, summing up the above with no new evidence. Explain it simply, as to someone who has
   not read the code: what happens on screen and why, not the code's own terms (not "save point on the overview" but
   "Done brings you back to the project page").
   - **What had to be done**: the problem the ticket solves and its checks, as the app's user would see them.
   - **How it was solved**: the approach, check by check, and what it changes beyond the ticket.
   - **Compared with the original** (when parity ran): what someone used to the original would miss or find
     different, what is already in a ticket and which, and what nobody has written down yet.
   - **Architecture**: whether it holds: fit with the app's flow, the layer the fix lives in, duplicates or missed
     reuse, test coverage; when it does not hold, the one thing that would change.
   - **Analytics**: what the change sends, what is missing or in excess, what was left alone and why; or why there
     was nothing to check.
   - **Findings and what I would open**: one line per finding with its severity, likelihood, impact and advice, and
     what to open for each: PR comment, ticket, question to the author, fix by us.
   - **Doubts and questions**: what is still open, and what only the author or the user can settle; "none" if so.
