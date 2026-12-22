# review-codex: the device stream

The ticket's checks on the user's phones, through `device-test` and the runner it names (its rule 2: the
`device-tester` agent unless the playbook's `## device-test` or `## review-codex` section names another, such as
Codex).

## When

- On by default for a PR of the app repo the playbook names; off in checkout mode unless the user asks for phones,
  or an event count is needed (below): then propose it to the user in one line.
- No device stream when there is no device-test pack or the repo is not the app it tests, the change cannot show on
  a phone (CI, build scripts, tests or docs only), no phone is connected, or the user said so. Say which.

## Plan

`$S/<name>-device.md`, in device-test's "Test plan" template:

- checks: the `AC`s a phone can observe, same IDs, each with its evidence; then 1–3 regression checks `R1…` on the
  flows the diff reaches; then the event counts `E1…`, when there is a doubt (below);
- phones: the ones the user named; otherwise one Bash call, alone,
  `python3 ~/.claude/skills/device-test/scripts/devtest.py --owner review-codex devices`: the pack's default Android
  phone, plus its default iPhone when connected (`default_for` in the `pack.json` of the folder `devices` prints),
  unless the diff touches one platform only. A phone leased by another owner: ask;
- worktree = the checkout, owner `<runner>-<name>`, red proof: none unless the user asks (its base build is made in
  the second tree, SKILL.md §4);
- the build line: "Build in the worktree, in the project's own ignored output folders, once no other build is running
  there. No build, DerivedData or copy of the repo in a temp folder or among this run's files.";
- the data line of the brief (§3 item 3).

It starts when its turn to build comes (§4, Builds), on its runner: the `device-tester` agent in the background with
the plan as its prompt, or the runner and command the playbook gives; on Codex it counts toward the Codex parallel
limit, and so does a recheck. It is the only run that touches the phones, mounts or a local server.

## Event count, only when there is a doubt

A phone counts events only when reading cannot be trusted to:

- from Claude's own reading of the diff or the prep run's `## Triggers` (an event inside a loop, a collector, a
  recomposition, a retry, a call path hard to follow): an `E` check in the plan from the start;
- from an analytics finding that reading cannot settle (the analytics stream's "Phone count"): a device recheck in
  the follow-up round.

The check runs the scenario and counts each event in the app's debug log (the tag or prefix the playbook names) from
a mark set before the first action, with its properties, against the expected count per action: `E1 PASS
event_name 1/1 per tap, properties ok`, or the count seen and the lines as evidence. A platform whose console does
not show those lines: the check is unverified there, with why.

## Verify (§5)

- Read the runner's verdict table. On a FAIL read the evidence only as far as needed to say app bug or
  scenario/setup. A BLOCKED is not a verdict on the change.
- An `AC` the intent stream calls met while the phone fails it, or the reverse, is a point to settle, not two
  answers.
- A recheck in the follow-up round is a rerun plan for the same runner (on Codex, `--effort high` when it runs an
  existing scenario as is). It waits for its turn to build like every follow-up, with the same build line in its plan.
- A device stream on another runner that fails (quota, login, crash, sub-codex exit 5) falls back to the
  `device-tester` agent with the same plan.

Report: one line per phone (`pixel PASS 6/6 · iphone FAIL AC3`), with the evidence path of each FAIL; the phone
column of the requirements table.
