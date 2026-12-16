# Stream: analytics — what the change sends to product analytics

Product analytics cannot be cleaned after a release: an event that fires at the wrong moment, too often, with the
wrong properties, or not at all, leaves the product's data about that flow wrong for good. Answer what the change
sends, whether it is right, what is in excess and what is missing. The brief names where the project defines and
sends its events, its conventions, its backend and the debug log that prints each event; without them, find the
analytics calls by grepping the codebase.

Split into parts, `a` does §1–§4 and §6 (events), `b` does §5 (consumers) for the events and properties the diff
renames or removes, and writes only the `consumers` Coverage line and the consumers' evidence.

## 1. Inventory

From the diff and the call sites it reaches:

- events added, renamed, removed or changed: name, properties (with types and units), trigger (the user action or
  state that fires it, with `file:line`), platforms;
- person or user properties set or unset (identify, set, unset);
- global or super properties registered or changed, and enrichments applied to every event.

## 2. Correct

For each event and property in the inventory:

- it fires at the moment its name says: a `_completed` or `_succeeded` only on success, never on screen open or on
  tap before the outcome is known; a `_failed` on every error path, not only one;
- once per user action, not once per screen, per retry or per collector;
- the same name and properties on every platform (shared code, the other platform's implementation, a legacy app
  that sends the same event);
- property types and units right and stable (ms or s, cm or m, a count, not a string of a number);
- ids only, no personal data (email, name, phone, free text, file paths with user names);
- naming per the project's conventions; the event contract documented where the project's rules say, and an
  enumeration of values or emitters in that documentation still matching the code (names, value sets and call
  sites);
- a renamed or dropped person property also unset where the project's rules say so.

## 3. Excess

- Events nobody asked for, or that duplicate an existing one (same moment, same meaning, another name).
- Fired too often: inside a keystroke handler, a recomposition or re-render, a flow or observer emission, a retry, a
  loop, a polling timer, instead of once per action. Give an estimate per session (events per minute of normal use,
  or per action) and how you got it.
- Heavy or high-cardinality properties: lists, payloads, free text, ids used as event names or as property keys.

## 4. Missing

A new or changed flow (screen, action, outcome success, error or cancel) with no event where sibling flows of the
same feature track the equivalent: name the sibling's event (`file:line`) and the flow left without one. Then the
intent decides, from the brief:

- the ticket, a `C` or the decided list says not to track it → not reported (one line under Evidence);
- the ticket asks for the event and it is missing → a finding (a requirement gap), impact `analytics wrong or
  missing`;
- nobody said → a question for the author or the user, listed under `## Missing and questions`, not a finding.

## 5. Consumers

Through your analytics connector, read-only, when you have one: for each renamed or removed event or property, the
insights, dashboards, cohorts and feature flags that use it, and the current volume (last 30 days) of every event or
property the change touches. Without the connector: "consumers not checked" in Coverage. Never create, change or
delete anything in the backend.

## 6. What to count on a phone

When a firing or frequency doubt remains that reading cannot settle: the event, the scenario (actions in order), the
expected count per action and the properties to check, and why reading could not settle it. Claude decides whether a
phone run counts it.

## Findings

When the brief has an Original block (a port), behaviour equal to the original at its revision is not a finding, even
if it looks wrong; a later change in the original is a question under `## Missing and questions`.

Impact `analytics wrong or missing` for wrong, excess or missing data. Severity: `bug` for an event that is wrong in
a real flow or a requested event missing; `risk` for a frequency or firing doubt you could not confirm; `nit` for a
cosmetic property or naming. Likelihood is how often the wrong data is sent, as in common.md. In doubt, report it.

## Report sections

Before `## Coverage`:

1. `## Inventory`: one row per event or property → change (added, renamed, removed, changed) → trigger
   (`file:line`) → platforms → verdict (`ok` or finding ids).
2. `## Missing and questions`: one line per flow left without an event, with its intent outcome (finding id,
   question, or excluded by which `AC`, `C` or decided line).
3. `## Phone count`: the counts from §6, or "none".

`## Coverage`: one line each for correct, excess, missing, consumers (or "consumers not checked: no connector").
Under Evidence: the call paths, the frequency estimates, the backend queries and their results.

Final message extra line: events added / changed / removed, questions, and whether consumers were checked.
