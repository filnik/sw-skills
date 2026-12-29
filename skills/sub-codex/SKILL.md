---
name: sub-codex
description: Hands a well-scoped sub-task to Codex (codex exec, gpt-6.2-sol at xhigh by default) and brings back only its final summary, so the work is paid from the Codex quota and its logs stay out of Claude's context. Use for "/sub-codex", "have Codex do it", "delegate to Codex", "run it on Codex", "fallo fare a codex", "delega a codex", "lancia su codex", to send a message to a run or agent already working ("digli che…", "tell the run…"), and on your own for medium tasks with a clear goal and a way to check the result (well-specified app code, mechanical refactors, tests, data queries and evidence gathering). Only in the folders the user lets Codex work in (config `sub_codex.folders`; every folder without it). Not for design decisions, unclear requirements, implementing CI workflows, shell/build scripts or tooling, subtle diagnoses or critical fixes (unless the quota line sends them to Codex), or work that needs the user's input midway.
---

# sub-codex

Claude's weekly quota is usually the scarce one. Codex has its own, so a medium task done there costs Claude one
call to start it and one short summary to read.

## Config

The scripts read the `sub_codex` block of the user-global `~/.claude/config/project.json`, and only that file: where
Codex may work and what only it has belong to the user's Codex account, not to a project. All keys are optional.

```json
{"sub_codex": {"folders": ["~/work"], "label": "work", "codex_only": ["PostHog", "Crashlytics"],
               "skills": "the *-codex skills", "language": "English"}}
```

- `folders`: Codex works only inside these folders (default: none, so everywhere). Elsewhere every task goes to
  Claude: the script exits 4 and the quota hook routes those prompts to Claude.
- `label`: what the quota line calls those folders ("not a work folder"; default `Codex`).
- `codex_only`: the connectors only Codex has, which keep Codex in reserve and which `--needs-codex` is for (default:
  none named, the line says "runs that need Codex").
- `skills`: how the quota line names the skills that delegate through sub-codex (default "the skills built on it").
- `language`: the language of the final message of every Codex run and of `sub-claude` (default `English`).
  `python3 ~/.claude/skills/sub-codex/scripts/quota-route.py --language` prints it.

## Only in the allowed folders

Codex's working directory (`--cd`, or the current directory) must be inside one of `folders`. In any other folder do
every task with Claude, also an explicit "have Codex do it": say that Codex is kept to those folders, and that the
user can force it.

Only when the user explicitly asks to force Codex in that folder ("forzalo", "force Codex here", "fallo fare a Codex
lo stesso" after the refusal), pass `--force-folder`: the run then works in that folder as in an allowed one. It is
the user's call for that task only. Never pass it on your own, and never work around the check another way (an
allowed `--cd` with paths pointing elsewhere). The skills built on sub-codex pass the flag through to their
`sub-codex.sh` call.

## Which quota

Every prompt carries a `quota route:` line (UserPromptSubmit hook, `scripts/quota-route.py`). In the allowed folders
it routes to Codex: fast below 70% of Codex's weekly usage, and from 70% fast while within budget, the slower tier
when over it (negative Codex spare); sub-codex picks the tier by itself. From 95% and over budget, while Claude has
margin (week at most 60% used, 5h window under 50%), it routes to `claude`: Codex is kept for what only it has
(`codex_only`). The user (25/11): "better to run out of Codex before Claude… if Codex gets too strained, let's send
as much as we can to Claude".

- `codex`: delegate as below, and so do the skills built on Codex (`/review-codex`, `/device-test`, and those the
  config's `skills` names). On the slower tier only an urgent task may go to Claude instead; if unsure it is urgent,
  ask the user.
- `claude` in the allowed folders (Codex in reserve or used up): use this skill and the skills built on it as usual.
  The script does not start Codex: it writes the task to a file, prints one Agent call (`sub-claude` with the model
  and effort to use, or the Claude agent the calling skill names, e.g. `device-tester`) and exits 5. Exit 5 is not a
  Codex failure: make that call as printed, tell the user in one line that the task runs on Claude and why, then go
  on with the calling skill's steps. Runs that need Codex pass `--needs-codex` and Luna runs stay on Codex while it
  is in reserve; once it is used up, everything goes to Claude. The user's "have Codex do it" while Codex is in
  reserve means "delegate": it goes to sub-claude unless they insist on Codex.
- `claude` outside the allowed folders: there is only Claude. Do every task with Claude, also what the user asks to
  hand to Codex, and say why. An explicit request to force Codex there is the exception (`--force-folder`, §Only in
  the allowed folders).
- Decide once per task: a task started on one side finishes there.
- Claude agents' model and effort: the quota line ends with the pick for each class, from Claude's quota (ample,
  normal, tight). Pass both `model` and `effort` in the Agent call. `hard`: plans, security work, the design of root
  or safety-critical code, bugs and diagnoses whose cause is still open (`--important` runs); always in a
  `sub-claude` agent, never in the main conversation, on Opus xhigh first (§Fable). `judgement`: reviews, implementations with a settled design, fixes whose cause, fix and test are already settled
  (a verified review's list, critical code included), other analyses (default `xhigh` runs). `gathering`: reading, data, re-runs, mechanical edits
  (`--effort high`). The user (25/11): "I would not go below high for Sonnet and Opus, nor below medium for Fable";
  the table is `LADDER` in `quota-route.py`.

## Fable

Fable runs only objectively complex hard tasks, at effort `high`, and only while Fable is on: Claude's week under
70% and its 5 hours under 60% (`FABLE_UNTIL`, `FABLE_FIVE_MAX`; the quota line says whether it is on). A hard task
starts on a `sub-claude` agent on Opus xhigh. While Fable is on, its prompt says `Fable available.` and the agent
first judges whether it can do the task well (its file has the criteria): it does it, or it answers `FABLE: <why>`
with what it found. Only then run the same brief again on `model: fable, effort: high`, with its notes appended.
Never start a task on Fable without that answer. The user (8/12): "Fable high, not xhigh"; "before sending anything
to Fable, ask Opus whether it can do it or thinks Fable would be better. Give it only objectively complex tasks";
"for these tasks we use sub-claude, not the chat itself". Before: Fable xhigh for every hard task under 70% (5/12),
narrowed on 6/12 after 8 of 11 Fable agents ran work a verified review or an approved spec had settled: Opus work at
twice the price, and 76-90% of the use in the two 5-hour windows that ran out.

## One agent or several

Before every delegation, to Codex or to Claude agents, decide whether the work is one task or several in parallel.
The user (25/11): "always ask yourself whether to do it all with one agent or several in parallel, balanced on how
many tokens you have, without waste, and balancing model and effort to the task".

- **Split only when** the parts are independent (different files, no decision that waits on another part), each
  is large enough to be worth an agent, and each can be checked on its own. Otherwise use one agent. Every agent
  pays its own start-up (rules, files: 20-40k tokens), and the merge falls on the caller.
- **How many at most:** from the quota line. The ceiling is not a target: the user (6/12) keeps 10 "as long as
  it makes sense", so the count comes from the rule above.
  - Claude agents: 10 when the quota is ample, 2 when normal, 1 when tight (`CLAUDE_PARALLEL`).
  - Codex runs: 10 below 70% of its week, 2 above it but within budget, 1 when over budget (`codex_parallel`).
    The user (14/12) removed the old limit of 3.
- **Model and effort per part, not per task.** The gathering parts go on `gathering` (Sonnet high, or Luna on
  Codex), the reasoning on `judgement`, the hard part on `hard`. Splitting by class keeps the mechanical parts off
  the expensive model.
- **Never:**
  - two agents writing the same files;
  - a verifier agent, unless the conclusion is important and an independent reading is worth it;
  - an agent for a check that takes two commands.

Not for implementing CI workflows, shell/build scripts or tooling, subtle diagnoses (concurrency, lifecycle,
state machines, Compose/CMP internals, caches and races), or critical fixes (release-blocking or user data).
These stay with Claude, or go to the `sub-claude` agent (model and effort from the quota line) with a narrow
question when they need a lot of reading: class `hard` while the cause is open, `judgement` once a verified review
has settled the fix. Codex keeps well-specified app code, mechanical refactors, tests, data queries and evidence,
and, when the quota line says so (Astra on and Claude at 70% or more), also complex implementations, subtle
diagnoses and critical fixes (below).

## Astra

Any day of the week, while Codex is under 95% and the quota it would leave unused at this pace (the spare) is at
least 5 points, the quota line says "Astra is on". The script checks it again at every run, so it switches itself off
as the Astra runs use up that spare. The user (5/12): Astra used more aggressively than in the last 3 days only.
An Astra run costs about 5-6 times a Sol run (logs to 5/12, on 6.2). While it is on:

- Pass `--important` to implementations, code reviews and merge-conflict runs: they run on `gpt-6.3-astra` once
  Codex's model catalog lists it for the account (same price per token as 6.2; rolling out from 11/12), on
  `gpt-6.2-astra` until then. About as good as Opus but much hungrier. Other runs stay on Sol or Luna.
- Only while Fable is off (Claude's week at 70% or more; the line then says so), complex implementations, subtle
  diagnoses and critical fixes go to Codex too, with `--important`; Claude reviews the result before calling it
  done. While Fable is on they go to `sub-claude` by their class (§Fable). The user (24/11): "if we have Astra enabled you
  can give it more complex things and review them afterwards". Decisions (hotfix or not), design, unclear
  requirements, CI workflows and tooling, and the dialogue with the user stay with Claude.
- A task already started on Astra finishes on Codex even if Astra switches off meanwhile.

## Run

1. Write the prompt to a file in the scratchpad with Write. Codex starts from zero: give the goal, the repo or
   worktree, the files and the ticket, the constraints, how to verify the result and what to report. No "as
   discussed above".
2. One Bash call, written exactly like this and alone (no `cd … &&`, no pipes). Use the foreground with
   `timeout: 600000` only for normally short runs with measured p90 < 5 minutes and nothing for Claude to do in
   parallel; the 10-minute timeout kills the run. Use `run_in_background: true` for long runs, parallel work or
   an unmeasured duration; follow the caller skill's measured run step.

   `bash ~/.claude/skills/sub-codex/scripts/sub-codex.sh [--full] [--cd DIR] [--name NAME] --file PROMPT.md`

   `--name` is also the run's address for messages (§Messages): give each run of the session its own.

   `settings.json` runs exactly that prefix outside Claude's sandbox: inside it, Codex fails with "Operation not
   permitted". The exclusion does not match a command holding backticks or `$(…)`, even inside quotes (five
   failures on 27/10, all with an inline prompt quoting a command in backticks): text written on the command line,
   after `--file` or alone, is plain words only, and anything else goes in the file. If the call still lands in
   the sandbox, the script stops before starting Codex, says so and exits 3.
3. The completion notice carries Codex's final message; its first line is the path of the full log, the second the
   service tier, the model and effort, and Codex's weekly usage before and after the run. Read the log only if the
   summary is not enough.

Options:

- `--cd DIR`: the repo or worktree the task works in (default: the current directory). Must be inside one of the
  config's `folders`, or the script exits 4.
- `--confined DIR`: `--cd` still decides whether Codex may run, but the run works in DIR and writes only there (not in
  the temp dirs either), with no network and none of the user's Codex settings (connectors, plugins, command rules). For
  a prompt that holds text written by others, such as a PR's diff. Not with `--full`, `--search` or `--gif`.
- `--force-folder`: skip the `folders` check (the folder must still exist). Only on the user's explicit request to
  force Codex outside the allowed folders.
- `--full`: no Codex sandbox. Needed for Gradle and xcodebuild (they write `~/.gradle`, `~/.konan` and
  DerivedData), for the phones (adb, usbmuxd) and for files outside `--cd`. Without it Codex runs workspace-write:
  it writes only in `--cd` and the temp dirs, with network.
- `--search`: live web search (`web_search=live`); without it Codex has only the cached index.
- `--gif`: Codex's image tool can also make animated GIFs in this run (a feature OpenAI still marks as under
  development; at most 16 frames of about 312-352 px). Still images need no option. Used by `create-image` and `create-video`.
- Service tier, chosen by the script: it reads Codex's weekly usage from the last session in `~/.codex/sessions`
  and runs on the fast tier (`service_tier=fast`: quicker, but it uses up Codex's quota faster) up to
  `FAST_ALWAYS` (70%, in `quota-route.py`). Above that it stays fast while, at this week's pace, Codex reaches its
  reset going over by at most `FAST_SLACK` (about an hour of work), and uses the default tier otherwise or when the
  usage cannot be read. It is decided again at every run, so a fast tier that spends too much switches itself off.
  Until 31/12/2026 (`FAST_FREE_UNTIL`, OpenAI's promo of a fast tier at no extra cost) it stays fast also over
  budget, but only below `CODEX_RESERVE` (95%): on this account the logs do not show the fast tier cheaper.
  Callers pass nothing for it. `--fast` forces the fast tier: only when the user asks for speed.
- Fast tier cost watch: once a day the quota hook starts `scripts/fast-cost-watch.py` in the background. It notifies
  the user (`ds-notify`, or a macOS notification without it; once per finding, kept only when the notification went
  out) when the model catalog stops saying that the most used model's fast tier uses more quota, or when a week costs
  at most 60% of the last week on the same model and tier (10 points each at least, that pair half of the tokens).
  It reads the compressed (`.jsonl.zst`, Python 3.14+) and archived sessions too, and Codex's weekly window wherever
  it sits. It stays silent between `FAST_FREE_FROM` and `FAST_FREE_UNTIL`, the known reason: a new known reason goes
  there. Log and state in `~/.cache/codex-fast-watch/`; `--dry` prints the measurements without notifying.
- `--needs-codex`: the run uses a connector only Codex has (`codex_only`) or the user insists on Codex: it stays on
  Codex while Codex is in reserve.
- `--important`: an implementation, code review or merge-conflict run. While Astra is on (§Astra) on `gpt-6.3-astra`
  once Codex's catalog lists it (`models_cache.json`), on `gpt-6.2-astra` until then; on Sol otherwise; an explicit
  `--model` wins. Run it in the background: Astra's duration is not measured yet.
- `--model`, `--effort`: default `gpt-6.2-sol`, `xhigh`.
  Effort floor: `high`; `medium` only for truly trivial steps, never `low`.
  Keep `xhigh` where reasoning really matters; callers set `--effort high` for ordinary bounded work.
  `--model gpt-6-luna` (a twentieth of Sol's credits) only for mechanical runs with nothing to judge: the callers
  that only open a page, draft a message, list PR states or put a build on a phone pass it.
- Luna workers: a prompt that is mostly gathering (queries, logs, searches, inventories) stays on Sol and adds
  "Follow ~/.claude/skills/sub-codex/luna-workers.md", then which steps go to Luna and which stay
  with Sol (planning, judgements, checks, the report). The gathering skills built on Codex say it in their
  instructions. Not for implementation, reviews, merges or device tests.
- `--name`: label for the log and output files, and the run's address for `--send`; unique in the session.
- `--file PROMPT.md "text"`: the text is appended to the file, for a fixed prompt plus its parameters (plain
  words: no backticks, no `$`).
- `--send NAME [--file MSG.md] ["text"]`: a message to the run named NAME, or to the run whose log path is given
  (§Messages).
- `--inbox BASE`: the run's side, given to Codex in the fixed rules; Claude never calls it.

The script adds fixed rules to every prompt: no commit, push, rebase, merge, reset or branch switch; `rg` on the
working tree, git grep only for a commit not checked out and with `LC_ALL=C` unless it is plain `-F` without `-i`,
at most two repo-wide searches at once, both rules copied
into every spawned agent; final message in the config's `language`, under 25 lines; the inbox command, to read the
caller's messages between commands and before the final message. On "Selected model is at capacity" (OpenAI out of capacity, not our quota) it resumes the
same session at once, then after 15, 30, 60 and 120 s; the log marks each resume.

## Messages

A message to a task already delegated goes to the same run or agent, never to a new one, so its context is kept:
the user's "tell it…" / "digli che…", a hand action the user reports done, an answer to a question the run asked, a
change of plan, a follow-up on the same task (a part of the report that is missing, a rerun after a fix, a question
about one of its findings). A new task gets a new run. The user (11/12), after a device test where the runner on
Codex could not be told that the camera had been tilted: "modifica /device-test / /sub-codex per poter mandare
messaggi agli agenti".

- **Codex run**: one Bash call alone, always with `run_in_background: true`, plain words as for a run (else
  `--file MSG.md`):

  `bash ~/.claude/skills/sub-codex/scripts/sub-codex.sh --send NAME "text"`

  While the run works, the message is queued and the call returns at once ("message N queued"); Codex reads it
  between commands, so during a long wait up to ~5 minutes late, and a message that arrives after its last read
  resumes it before the run ends. A finished run is resumed with the message in its own session: the notice prints
  what a run prints (log, tier, the final message of this turn) and is read by §After. Two running runs with the
  same name: send to one by its log path.
- **Claude agent** (the exit-5 handoff, `sub-claude`, `device-tester`, any Agent call): keep the id the Agent call
  returns and send with SendMessage to it. A running agent gets it at its next step, a finished one resumes with its
  context. The agent that did a diagnosis or a plan does its follow-up too.
- Exit 6: the message was not sent: no run with that name, no Codex session to resume, two running runs with that
  name, or the name went to a Claude agent (use SendMessage). Codes 2-5 mean what they mean for a run.

## After

For a report file, read only `sed -n '/^## Findings/,/^## Evidence/p' <report>`. Open one `### <id>` evidence
section only when its quoted lines are not enough. Never chain the `.output` read with `cat <report>` or `git diff`.
To check an implementation, `git diff --stat` first, then only the hunks needed to verify it; when Codex says the
tests pass, rerun them in one call. If Codex fails, or the log says the quota is over or the login is gone, do the
task with Claude and tell the user why.
