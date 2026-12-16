# Stream: parity — nothing lost from the original

The change ports or rewrites behaviour that another implementation, the original, already has. Find what the original
does and the change does not, or does differently, and say for each whether someone already knows. The other streams
read the change only; you read both sides. The brief's **Original** block gives the repo, the revision, the commands
that read it, the first paths and tests, the ported part (only that part is compared), where accepted differences and
scope limits are written, and where the work still to do is tracked. No Original block: say so in your report and stop.

Read the original at the brief's revision, with the commands it gives, never from a working tree.

Split into parts, each covers the screens or flows the brief gives it, doing §1–§4 for them: they are the code and
tests parts. The last part is the docs and past pull requests: it lists the behaviours those sources reveal (what the
docs promise, what each fix guarded against) and compares them itself. Each part looks up its own gaps in the tracker
(§3). Each writes the `## Parity` rows and the Coverage lines of its own sources, and the last part also
`## Moved since the revision`.

## 1. Inventory, from the original first

Before you open the new code, so that it does not decide what you look for, list the behaviours of the original in the
ported part, one line each with its `path:line`. Four sources:

- **Code**: the whole feature, platform folders, callers and defaults included. Entry points; every visible state
  (loading, empty, error, offline, cached); actions and their outcomes; validation, limits, thresholds and timeouts;
  order and sorting; what is saved, sent and cleared, and when; retries; permissions; analytics events; flag branches,
  read with the flag values the brief gives.
- **Tests**: each case a test names is a behaviour, edge cases above all.
- **Docs** (`.md`): they say where to look and why. The code decides what the behaviour is.
- **Past pull requests**: the commits that touched the paths (`git log <revision> -- <paths>`), and their pull
  requests (the number is in the commit title, else `gh pr list --state merged --search <sha>`). Read the body,
  comments and review threads of those that fixed a bug or settled a behaviour, and of the open ones on the same
  feature. A fix made once in the original is what a port loses most easily: list what it guards against.

## 2. Compare

Find each behaviour in the new code by what it does, not by its name: it may sit in another layer, or already be there
from an earlier change. Search the whole new app, not only the diff, before you write `missing`. One status each:

- `same`: the same result for the user and for the data, however it is written;
- `declared`: different or left out, and the ticket, a `C`, the PR description, the change's own docs, the decided
  list or the accepted differences say so: quote the line;
- `out of scope`: the brief's scope excludes it: name the rule;
- `missing` or `different`: none of the above. §3 may then make it `tracked`.

Only substance counts: what the user sees or can do, the data saved or sent, analytics, errors, permissions, offline
and sync, limits and defaults. Language idioms, names and structure are not differences, unless a rule the brief lists
asks to keep them.

A test of the original with no counterpart is a row only when the new code's behaviour is wrong, or you cannot tell
that it is right. The others get one line under Coverage.

## 3. Is it already tracked?

Only for the `missing` and `different` rows, look where the brief says: the tracker (two or three searches in
different words: what the user sees, the original's class or screen name), the project's own list of work left, and the
open pull requests. Read each candidate before you cite it. The row becomes `tracked` only when that text names this
behaviour, or clearly contains it, and the work is still to do: quote the line, with key and status. A ticket on the
same area that does not mention it, or one already closed, is not tracking: name it, and the row stays as it was.
Tracker not readable: write "not searched" on the row, never "not tracked".

## 4. After the revision

When the brief names a newer head of the original, run `git log <revision>..<newer head> -- <paths>` and list the
commits that change a behaviour of your inventory, one line each with its pull request. They are questions (should the
port follow?), never findings.

## Findings

Every row left `missing` or `different` is a finding, area `parity`, with both sides as evidence: the original's
`path:line` at the revision, and the new code's `file:line` or the searches that found nothing. Severity and the three
fields as in common.md, from what the user of the original loses; `fix cost` is the cost of matching the original.
Whether the difference was intended is not your call.

A behaviour whose risk another run owns (the brief says) still gets its row and status here; its finding is the one
line common.md asks for.

A `tracked` row is a finding only when the change is broken until that work lands (a button that does nothing, data
lost meanwhile).

## Report sections

Before `## Coverage`:

1. `## Parity`: the count per status; then one row per behaviour that is not `same`: behaviour → status → original
   (`path:line`) → new (`file:line` or "none") → the line that declares, excludes or tracks it, or the finding id.
2. `## Moved since the revision`: the rows of §4, or "none".

`## Coverage`: one line each for code, tests, docs, past pull requests and tracker: what was read (paths, PR numbers,
queries) and what could not be. Under Evidence: the whole inventory, `same` rows included, each with both places.

Final message extra line: behaviours compared, the count per status, and whether the tracker was searched.
