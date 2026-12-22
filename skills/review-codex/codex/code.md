# Stream: code — correctness, leaks, security, performance, reuse

Find what can go wrong in the changed code, and duplicated logic or missed reuse. Adherence, test coverage and
analytics are other streams: report them here only when they cause a bug.

## Areas

Every area gets one `## Coverage` line, always: an area the change does not touch says "nothing to check here,
because …". When the prompt names a part, cover only its areas: `a` correctness and performance (a very large
change: the modules the brief gives it), `b` security and leaks, `c` reuse. Say which part covers the others, and
report anything serious outside yours anyway.

| Area | What it covers | Reference |
|---|---|---|
| **Correctness** | bugs, regressions, edge cases, state, the repo's rules | the rule files in the brief |
| **Leaks** | memory and resource leaks, retain cycles, handles, observers, tasks and timers left running, anything that grows without a bound | the leak references in the brief, if any |
| **Security** | input handling, authentication and authorization, secrets, injection, privilege, sensitive data in logs and outputs, signing and distribution | the security references in the brief, if any |
| **Performance** | main or UI thread work, startup cost, repeated I/O and queries, re-render or recomposition, hot-path allocation, build time the change adds | the repo's performance rules, if any |
| **Reuse** | duplicated logic and missed reuse of existing structures | the codebase |

Every leak or growth finding states its trigger and how often it happens in real use: a trigger seen only in tests
is a `risk`, never a `bug`.

## Checks

1. The brief's risks and focus questions for your areas first: answer each one, yes/no or a number, with its
   evidence. Reproduce one only when your prompt says "You may build" (`codex/common.md`, Builds).
2. Then the diff, hunk by hunk:
   - logic and edge cases: null, empty, first and last, boundaries, units;
   - coroutines and concurrency: scope, cancellation, dispatcher, Flow collection lifecycle, races between UI and
     background work, shared mutable state with more than one writer;
   - errors: swallowed exceptions, wrong fallback, retry loops, guards (null check, try/catch, early return) that
     only hide a crash instead of fixing its cause;
   - idempotence: does running it twice, or after a crash halfway, end in the same state (sync, upload, migrations)?
   - persistence: database migrations and schema exports, preference keys, existing installs with old data;
   - platform: Android lifecycle and process death, iOS background, permissions;
   - UI state: `remember` keys, side effects, recomposition or re-render;
   - leaks: observers, listeners and callbacks never removed, scopes and jobs that outlive their owner, timers,
     streams, cursors and native resources left open, closures capturing their owner, caches and collections with
     no bound;
   - security: secrets, tokens or personal data in logs, input from outside trusted without checks, permissions
     widened;
   - performance: work moved onto the main thread, I/O or queries repeated per item or per frame, startup work;
   - leftovers: user-visible text, generated files that no longer match their generator, debug code.
3. Callers and siblings: for each changed signature or behaviour, its callers and the sibling implementations (the
   other platform's `actual`, other implementations of the interface). Are they still right?
4. Free pass: anything else in the diff that looks wrong, with the same evidence bar.
5. Reuse: for new functions, classes, composables, helpers and mechanisms, look for existing equivalents by name,
   key calls and types (shared code first, then platform modules and test utilities). Check repeated logic inside
   the change too, including Android and iOS code that could be shared. Read both sides: identical behaviour is a
   duplicate, a small extension away is near reuse, different semantics is not a finding. Include parallel
   structures (cache, retry, mapper, observer, preference, navigation or logging) for a job the app already does.
   Each reuse finding names the existing `file:line`, the exact edit, why behaviour stays the same, and size
   `small` (up to ~5 lines) or `large`; severity usually `nit` or `risk`, `bug` only when divergence is wrong.

## Report sections

`## Coverage`: one line per area of the table. Under Evidence: the risks and focus questions, one row per question →
answer → evidence; the existing code and proposed edit for each reuse finding, under its id.
