## Recent bugs: regressions of {{VERSION}} and blockers of the rollout

For each recent bug, gather the evidence for two questions: **is it a regression of {{VERSION}}?** and **how bad is
it?** The verdict (blocks, hotfix, next release) is Claude's: you bring the facts and the lines that prove them.

### Which items

1. The tracker the project's piece names (GitHub issues by default): bugs created in the last 7 days, and items of
   the two highest priorities created in the last 7 days.
2. The repo: PRs merged in the last 7 days whose issue is a bug or whose title says fix; open PRs whose base is the
   release branch of {{VERSION}} or a hotfix branch (the piece names the pattern).

Merge them by issue. An item that concerns only another component (backend, web) is marked "not the app" and not
analysed further.

### For each item

- Key, title, type, priority, status, assignee, created, platforms hit, a customer report link when there is one.
- **Severity:** crash, data loss or corruption, a main flow broken (the piece lists them), degraded with a
  workaround, cosmetic. Quote the ticket line that says it, and the workaround when there is one.
- **Fix:** PR, state, base branch, merge date; whether the fix is only on the main branch or also on the release or
  hotfix branch.
- **Regression**, in the checkout (read-only `git -C`, no fetch). First check that the local tags {{PREV}} and
  {{VERSION}} point where the remote's do (`gh api repos/<owner>/<repo>/git/ref/tags/<tag>`); when one is missing or
  differs, use `gh api repos/<owner>/<repo>/compare/{{PREV}}...{{VERSION}}` and say so.
  - With a fix PR: take the lines it removes or changes in non-test files (`gh pr diff <n>`), find them in
    {{VERSION}} (`git blame {{VERSION}} -- <file>`, by content), and for each commit found run
    `git merge-base --is-ancestor <commit> {{PREV}}`: in {{PREV}} = pre-existing; only in {{VERSION}} = regression,
    with the commit and the PR.
  - Without a PR, or with a fix that only adds: `git log --oneline {{PREV}}..{{VERSION}} -- <file>` on the files and
    symbols the ticket names (find them with `rg` when it names only a screen).
  - Either way, look for a change in {{VERSION}} that makes an old defect reachable or more frequent (a new trigger,
    a flow that now passes there): commit, PR and at most 10 lines of the hunk.
  - The first release with the culprit code: `git tag --contains <commit> --sort=version:refname`, the first release
    tag.
  - When the path sits behind a feature flag, name its key (file and line).

### Report

`## Findings`: one line per item: key | short title | platforms | severity | workaround yes/no | regression of
{{VERSION}}: yes, no or unclear, with the PR responsible | fix: PR, base, state | anomalies (a fix only on main for a
bug of {{VERSION}}, say). `## Evidence`: one `### <key>` per item, with the commands, the SHAs and the lines quoted.

**Workers:** when {{WORKERS}} exists, follow it. Workers: the item lists from the tracker and the repo, each item's
fields, its fix PR (state, base, merge) and the lines its diff removes or changes. You: the severity, the regression
(blame, merge-base, the change that makes an old defect reachable, the first release), the anomalies, the report and
the final message.
