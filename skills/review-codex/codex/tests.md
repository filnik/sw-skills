# Stream: tests — coverage of the change

Is every behaviour the change adds or changes covered by a test that would fail if it broke?

Split into parts, `a` does steps 1–4 (coverage and test quality) and writes the first two Coverage lines, `b` does
steps 5–6 (CI and the test run) and writes the third.

1. List the behaviours the change adds or changes, one line each: branches, error paths, edge cases,
   platform-specific code, migrations, and the brief's checks.
2. For each, find the tests that exercise it: added or changed in the change, and existing ones (grep the symbols in
   `commonTest`, `androidUnitTest`, `iosTest`, `*Test.kt`, screenshot tests, Swift tests, or the repo's own test
   folders). Mark it `covered`, `partial` or `uncovered`.
3. For each covering test, read its assertions: would it fail if the change were reverted or the branch broke? Flag
   tests that assert nothing meaningful or only that a mock was called, would still pass if the code under test
   returned nothing (null, empty, Unit), mock the unit under test, copy their expected values from the
   implementation, cover the happy path where the change is about an edge case, depend on real time, order or shared
   state, or whose name does not match what they check. Test names use "and", never commas or dashes.
4. Tests the change deletes or weakens (assertions removed, `@Ignore`, looser matchers), and tests that still assert
   the old behaviour: acceptable or not, and why.
5. CI, when there is a PR: `gh pr checks <n>` and the test jobs at the head SHA: which suites CI really ran, job by
   job (a green workflow can hide skipped jobs). A test job skipped by the test selection while the change touches
   its module is a finding.
6. When your prompt says "You may build", run the unit tests of the touched modules once, in the checkout
   (`codex/common.md`, Builds), plus the suites CI skipped that cover the change, and report the result. A simulator
   suite runs on the simulator your prompt names: take it and release it with the commands given there, also after a
   failure; when it is busy, wait up to 30 minutes, then report the suite as not run. When the prompt says there is
   none, create one named `<name>-tests` (`<name>` as in your run's name) and delete it at the end, also after a
   failure. Use only that UDID, with parallel testing off (it would clone the simulator). Never another simulator,
   never a physical phone.

Per gap: the test to add, with the file it belongs in (next to the existing tests of that class), its name, the
arrange/act/assert in 3–5 lines, and size `small` or `large`. A missing test is a `risk`, never a `bug`: `bug` is a
test that asserts the wrong behaviour. `nit` for naming and structure.

## Report sections

`## Coverage`: one line for coverage (behaviours covered / partial / uncovered), one for test quality, one for CI and
the test run. Under Evidence:

1. One row per behaviour → tests (`file:line`) → covered / partial / uncovered → quality note.
2. Deleted or weakened tests.
3. CI test jobs at the head SHA, and the local test run.

Final message extra line: covered / partial / uncovered counts and the test run's result.
