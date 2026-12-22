# review-codex: the user's own work

Read when the target is the current checkout, or a PR whose author is the user. The working tree counts.

## Decisions taken in the chat (§2)

Three sources say what the change must do, and they drift apart while working: the ticket (with its comments), the
decisions taken in the chat or in the approved plan, and the PR description. Only Claude holds the chat, so Claude
writes the changes `C1…` before the runs and judges the gaps after them; Codex only maps each check to the code.

Sources of `C`, besides the ticket's comments and the PR body: this conversation, the approved plan, and the files
where the playbook says the plan's answers are kept. After a compaction the summary may have lost some: the files
win, and a decision found only in the summary is marked `(summary only)`. Only what the user decided or approved
counts; a proposal of Claude's that the user never answered is not a decision. Each `C`: what the ticket says → what
was decided, and where (a short quote of the user's message, the answers file, the plan).

## Restore (§5)

A snapshot difference after the runs: say what the runs touched, restore only what is certainly their own (a lock file
or a generated source that had no changes before and that a build rewrote), and ask if unsure. The build output in the
checkout is the user's: nothing deletes it, not even what the runs built.

## Cleanup run (§5)

When the playbook names a cleanup brief (a template with the placeholders `CHECKOUT`, `BASE` and `REPORT`) and its
condition holds, start that cleanup on Codex, in the background, once every run, follow-ups and device recheck
included, has ended and the after-snapshot check (§5) is clean: it edits the tree. It counts toward the Codex
parallel limit, and what it builds or tests runs in the checkout. Go on verifying meanwhile. `<base>` is the one of §1;
the brief's data line (§3 item 3) and the build line of references/device.md are appended:

```
sed -e 's#CHECKOUT#<checkout>#g' -e 's#BASE#<base>#g' -e 's#REPORT#$S/<name>-cleanup-report.md#g' <cleanup brief> > $S/<name>-cleanup.md
printf '%s\n' '<the data line>' '<the build line>' >> $S/<name>-cleanup.md
bash ~/.claude/skills/sub-codex/scripts/sub-codex.sh --full --effort high --cd <checkout> --name <name>-cleanup --file $S/<name>-cleanup.md
```

When it ends, `git -C <checkout> diff HEAD` and `status --porcelain`, next to the before-snapshot, must show only
what the cleanup brief allows; anything else goes back. Its "reported only" items are verified like findings. The
report gets one Coverage line for it (what it fixed, tests).

## Fixes (§7)

After the cleanup run has ended (both edit the same files): apply the findings with advice `fix in the PR` whose fix
is `1–2 lines` or `small`, done properly with its test, and rerun the affected tests in the checkout, one build at a
time (through `sub-codex` when Gradle or iOS, with the same build line). Mark them done in Would do. A bigger fix, or
one for a rare case, goes to the user first: its likelihood, what the user of the app actually sees, its fix cost, and
the minimal option next to declining. An implementation gap is a finding like the others: same rule. Commit and push
stay the user's.

## Ticket and PR updates (§6)

When a text lags behind what was built or deferred work needs tracking, draft text in the project's `locale`
(English by default), ready to paste:

- ticket: which `AC` or scope line becomes what, and a short comment with the reason (the decision and when it was
  taken), since the team reads the ticket and not this chat;
- PR description: the lines to replace or add;
- deferred work: the tickets to open or extend, and the lines that list each item with its ticket in the PR
  description.

Open or change nothing without the user's yes, for each. On a yes, the PR description goes through `pr-create` (it
updates an open PR) and the ticket through its tracker, unless the playbook names another way. An unrequested change
the user keeps must then be in both texts.
