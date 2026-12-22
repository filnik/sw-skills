---
name: disk-cleanup
description: Frees disk space on a developer's machine without losing work - finds old screen recordings (Kapture, OBS, Kap's temp files), the ignored build output (node_modules, build, target, .venv, .gradle…) of git checkouts nobody touched for a while, clean idle checkouts of a configured pool, device-test source copies nobody touched for days, builds and repo copies left in the temp folders with who left them, stale Xcode DerivedData and device symbols, unavailable simulators, Gradle versions no project uses, package-manager caches (npm, yarn, pnpm, pip, Homebrew, CocoaPods, Docker), idle ~/Library/Caches entries, caches and logs of IDE versions no longer installed and huge files in Downloads and Desktop. Prints a numbered report with sizes and deletes only what the user picks, re-checking each item right before; an optional unattended mode, up to every hour, removes only regenerable build output and, in a pool that opts in, idle clean worktrees. macOS first, works on Linux. Use for "/disk-cleanup", "disk full", "free up space", "what is taking up space", "clean the disk", "delete the Kapture recordings", "disco pieno", "libera spazio", "pulisci il disco", "cosa occupa spazio", "non ho più spazio". Not for cleaning a single project's build (run its own clean task) or deleting personal files the user has not looked at.
---

# disk-cleanup

```
scan (reads only) → report → the user picks → clean (re-checks, deletes) → freed space
```

`scan` only reads. `clean` deletes only the numbers the user picked, re-checks each one right before and skips,
with the reason, anything that changed since the scan. Approval is per run: never reuse a previous answer, never
widen the rules (more categories, other folders, `rm` by hand) to free more space.

The script does the measuring and the safety checks; you show the report and ask. Do not run your own `du`/`find`
sweeps around it: a home folder holds hundreds of GB, they take minutes, and the scan already covers the places that
matter. Never read inside `~/Library/Containers`, `~/Library/Group Containers` or `~/Pictures` (the Photos library):
macOS asks "… would like to access data from other apps" every time. If the user wants those measured, the fix is
theirs: Full Disk Access for the terminal (System Settings → Privacy & Security → Full Disk Access); otherwise quote
their size from System Settings → General → Storage.

## 0. Config

The script reads the `disk_cleanup` block of `.claude/config/project.json`, the first one found from the current
folder upward that has it, and remembers where it found it for runs that start elsewhere (the unattended one). All keys
are optional; without a config the pool and device sections are left out.

```json
{"disk_cleanup": {
  "pools": [{"root": "~/work", "checkouts": ["app-[0-9]*", "ws-*/*"], "claims": ".pick/claims.json",
             "build_dirs": ["build", ".gradle"]},
            {"root": "~/work", "checkouts": ["web-[0-9]*"], "claims": ".pick/claims.json",
             "build_dirs": ["node_modules", ".next"], "nightly_delete_days": 7}],
  "video_dirs": [{"path": "~/work/product", "skip": ["assets"]}],
  "signed_apps": "~/.cache/signed-apps",
  "phone_db_copies": "~/.cache/phones/*/db",
  "measure": ["~/work/.app.git"],
  "source_archives": {"source_dirs": ["app"], "folders": ["~/work/runs"]},
  "defaults": {"derived_days": 2}}}
```

- `pools`: folders of checkouts a script creates and reuses, as glob patterns under `root`. `claims` is a JSON file
  `{"<checkout path>": {"pid": N}}`: a live pid reserves that checkout. `build_dirs`, when set, are the only build
  folder names its checkouts lose, any name (default: every build folder name the scan knows). Pools can share a
  root: a checkout belongs to the first pool whose patterns match it. `claims` can also be a slots file, an object
  `{"file": "~/.app/slots.json", "entries": "slots", "folder": "{repo}-{id}", "repos": "repos"}`: each entry of the
  object at `entries` reserves the folders `folder` names, with its key as `{id}` and each name of its `repos` list
  as `{repo}`, as long as it is listed. `"waiting_phases": ["review"]` in that object names the values of an entry's
  `phase` in which its slot only waits for someone: its checkouts then lose their build output once idle, like
  unclaimed ones, but are still never offered whole. Every other phase, an entry with no phase and an unreadable file
  reserve everything. `"sessions": {"field": "session", "folders": ["~/.claude/sessions"]}` next to it keeps a waiting
  slot's build as long as its agent session is open, also one that holds no file there: `field` is where the entry has
  the session's id, `folders` where every running session keeps a `*.json` with its `sessionId` and `pid` (Claude Code
  does, in `sessions` of each config folder; name them all). A folder that does not exist counts for nothing; one that
  cannot be read, or a file with another shape, keeps the slot; an entry with no id goes by the other rules. A tab
  cleared with `/clear` shows a new id but still holds its slot, until it closes or shows the session of another slot:
  the unattended run and clean remember which process each session was in (`~/.cache/disk-cleanup/tabs.json`), so only
  a tab cleared before any of them saw it is missed.
  `whole: false` keeps the pool's checkouts from ever being offered or deleted
  whole, only their build output goes (checkouts that another tool makes and numbers); `whole: "ask"` offers them by
  number only (⚠). `nightly_delete_days` (opt-in, a whole number of days):
  the unattended run deletes this pool's linked worktrees that scan would offer whole once idle that many days; never a
  clone, a main checkout or a bare repo. A claims file that is there but unreadable keeps every checkout.
- `source_archives`: source copies made with `git archive` that device-test marks with a manifest (`{"kind":
  "git-archive","commit":"<40 hex>","prepared_at":<epoch>}` in `marker`, default `.devtest-source-archive.json`);
  `source_dirs` names folders one of which must exist inside a copy (as device-test checks), `folders` adds places to
  look beyond the scan roots, `depth` (8) says how many folders down.
- `video_dirs`: folders whose videos are offered too, only by number; `skip` names subfolders left out.
- `signed_apps`: one folder per signed app copy, named like its checkout or holding a `checkout` file with its path.
- `phone_db_copies`: folders of copies of a phone's database, one folder per copy: all but the newest go.
- `temp_roots`: folders searched for left builds and repo copies besides the temp folders; only `scan` and `clean`
  look there.
- `measure`: more folders measured in INFO. `defaults`: option defaults, such as `{"derived_days": 2}`.

`disk_cleanup.py --config FILE scan|clean|nightly …` uses that config file instead, and does not remember it.

`python3 "${CLAUDE_SKILL_DIR}/../../shared/project_config.py" section disk-cleanup` prints this skill's section of
the playbook the config names, and nothing else of it: follow it. Where the section and this skill both speak, the
section wins.

## 1. Scan

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/disk_cleanup.py" scan
```

Foreground, with a long timeout (`timeout: 600000`): one to three minutes, progress on stderr. It works inside the
sandbox, where it cannot read the running processes and says so; clean, run outside it, checks them before every
deletion. Options, every threshold at least 1:

- `--roots ~/work,~/oss`: folders under home holding the checkouts (default the existing ones of ~/Documents,
  ~/Developer, ~/Projects, ~/code, ~/src, ~/dev);
- `--days 14`: how long a checkout outside the pools must be untouched; also the Gradle build cache, signed apps and IDE leftovers;
- `--temp-hours 24`: how long nothing may have been written in a build left in a temp folder before it is offered;
- `--archive-days 3`: how long no file of a device-test source copy may have changed before it is offered;
- `--pool-days 20`: how long a pool checkout must be clean and idle to go whole;
- `--checkout-days 1` (not touched today) and `--dirty-checkout-days 7`: when a pool checkout's build output goes;
- `--derived-days 7`, `--cache-hours 24`, `--recording-days 7`, `--kap-days 5`, `--kap-exported-days 2`.

The last line names the plan file: keep it for step 3. Each scan writes a new plan, named with its time. A plan
older than 24 hours is refused.

What it proposes, section by section:

| Section | What | Safe? |
|---|---|---|
| recordings | older than `--recording-days` and not tracked by git: `Kapture*` videos in Downloads, Desktop, Movies and the video folders; every video in `~/Movies`, where OBS records (TV, iMovie and Photos libraries skipped). Kap's leftovers in the user temp dir (`getconf DARWIN_USER_TEMP_DIR`, not the sandbox `$TMPDIR`): raw recordings (`<32 hex>.mp4`) after `--kap-days`, after `--kap-exported-days` once exported, and export folders (`<32 hex>/Kapture … at H.MM.SS.mp4`, made by "copy to clipboard") after `--kap-exported-days`. "transcribed": a `.srt` or `.txt` sits next to it and stays | Kapture, Kap and OBS-named videos yes; other videos in Movies and every video of a video folder ⚠ by number only |
| checkouts | pool checkouts with empty `git status`, no stash, no commit missing from every remote, no local remote, idle for `--pool-days` (reflog, index, HEAD, top-level files git does not ignore), not claimed, not held by a process, not the folder the session runs in, no git operation in progress (merge, rebase, cherry-pick, revert, bisect), no file git tracks or would track changed within `--pool-days`. A worktree's branches and stashes live in its main repo and survive it, so for a worktree it is its HEAD that must be on a remote, or on a branch when detached, plus no stash made in it (on a commit its HEAD has been on, or naming its branch), no `git worktree lock`, and a readable HEAD reflog whose commits made in it (by commit, merge, cherry-pick, revert, am or a rebase) all sit on a branch or a remote, unless an amend replaced them or a later rebase copied them to one there with the same patch (a bare pool repo needs `core.logAllRefUpdates true` for that reflog); a main checkout goes only with all its worktrees. Ignored files no build brings back (`.env`, keystores, a DVC cache, hand-written `local.properties`) make it ⚠ | yes, ⚠ ones by number |
| checkout-build | pool checkouts: ignored build folders (`build`, `.gradle`, `.kotlin`, `node_modules`…, any depth) of a checkout where no file git tracks or would track changed today (`--checkout-days` widens it; builds, IDE settings and other ignored files are no sign of work, a running build is caught by the process check), or for `--dirty-checkout-days` when it has uncommitted changes: they stay where they are. Other git checkouts: the same folders after `--days` untouched. Only folders git ignores and that hold no tracked file; sources, `.git` and the checkout the session runs in are never touched | yes |
| sources | device-test source copies: a folder with a valid manifest, not inside a clone, found under the scan roots and the config's `folders` (8 folders down; hidden, build and clone folders are not walked, which takes under a second), where no file changed for `--archive-days` (a build running in it counts), that no process holds and that hold no keep file. Offered whole: `git archive` makes it again from the manifest's commit, but not edits made in it by hand | yes |
| temp | the user's temp dir and `/tmp`, Claude Code's session folders included, plus the config's `temp_roots`: builds and dependency folders where no file was written or copied for `--temp-hours` and that no process uses, one row per folder that holds them. Each is recognised by what its tool writes in it, never by its name alone (Gradle, SwiftPM, Xcode, `node_modules`, Pods, Python venvs, anything with a valid `CACHEDIR.TAG`); in a folder that holds other files too, only the tool's own entries go. Sources, logs, patches, Xcode's `Logs` and test results stay, and so does a build with a file git tracks. A whole copy of a repo is a row of its own, with what would be lost: changes, commits only there, or without a `.git` the files written after the copy was made. Not in the unattended run | builds yes, unless a process works elsewhere in the same folder; repo copies ⚠ by number only |
| xcode | DerivedData whose project is gone, belongs to a checkout above, or is unused for `--derived-days` (Xcode's `LastAccessedDate`); DeviceSupport except the newest per platform; simulators whose runtime is gone (`xcrun simctl delete unavailable`) | yes |
| gradle | wrapper distributions and per-version caches no scanned project uses; the build cache | yes |
| devices | signed app copies whose checkout is gone or listed above, or signed `--days` ago; copies of a phone's DB but the newest of each phone and any from the last hour | yes |
| packages | npm, yarn, pnpm, pip, Homebrew, CocoaPods caches, emptied by the tool's own command. Docker images and build cache (`docker system df`), never volumes | yes; Docker ⚠ by number only |
| cache | `~/Library/Caches` entries with nothing touched for `--cache-hours`. Apple's own (except Xcode's `com.apple.dt.*`), browser installs (Playwright, Cypress), Google, JetBrains and pypoetry are left out (the IDE ones go through ide); a cache in use stays whole | yes |
| ide | per-version cache and log folders of IntelliJ-based IDEs (Android Studio, IntelliJ IDEA, PyCharm, WebStorm, GoLand, CLion, Rider) under `~/Library/Caches` and `~/Library/Logs` (`Google`, `JetBrains`; `~/.cache` on Linux) whose version is no longer installed while another version of the same product is. Installs are read from `product-info.json` (`dataDirectoryName`) in `/Applications`, `~/Applications`, JetBrains Toolbox and `/opt`; a product with no install found is not offered. Nothing changed for `--days`, no process holds it, settings and plugins in Application Support are never touched. Not in the unattended run | yes |
| look | files and folders of 1 GB or more at the top of Downloads and Desktop, files of 1 GB or more at the top of Documents; Xcode archives | ⚠ by number only |

Pool checkouts it keeps are listed under "kept" with their size and reason ("3 modified or untracked files",
"2 commits only here", "remote on this disk", "clean, but touched 4 days ago"): that list is often where most of the
space sits, and freeing it is the user's call, checkout by checkout.

It also prints heavy folders it only measures (Android emulators and system images, `~/.cache`, `~/.gradle`,
`~/.konan`, CoreSimulator, DerivedData, the config's `measure`, non-git folders in a pool) and warns when Time
Machine local snapshots will hold the freed space for a while.

## 2. Show and ask

Show the report as it is: the sections with their totals, the numbered rows, the `--all-safe` total, then two or
three lines on the biggest items and anything in TO LOOK AT or INFO worth a decision. When TEMP FOLDERS has rows, one
line says who left them (each row names the session, the folder, the pull request or the ticket): builds do not belong
there, and the fix is where they come from. Then ask what to delete,
offering:

- **all safe** (`--all-safe`): every row not marked ⚠;
- **some sections** (`--cat recordings,checkout-build`);
- **some numbers** (`--ids 1,4,7-12`): the only way to delete a ⚠ row.

For a ⚠ row, say what is lost: an Xcode archive is needed to symbolicate that build's crashes; a file in Downloads
may be the only copy; a video in a video folder may still be needed. Never pick for the user, and never turn
"clean it up" into ⚠ rows. A checkout kept for untracked files stays kept even when they look like junk: say what is
in it and let the user decide; if they want it gone anyway, show what would be lost (`git status`,
`git log --branches --not --remotes`) and delete that one path only on their explicit yes.

The numbers belong to the report just shown, with its plan file. After any new scan, show the new report and ask
again: never apply numbers the user picked from an earlier one. A range (`7-12`) that covers ⚠ rows: name each of
them and get a yes for each before cleaning.

To protect something for good, the user puts a `.disk-cleanup-keep` file in the folder: empty, it protects the
folder and everything under it; with patterns (one per line, `#` for comments, e.g. `*.mov`), only the matching
entries below it. Scan, clean and the unattended run never touch them, nor any folder that holds a keep file deeper
down. A keep file cannot protect the package caches or Docker: their own commands empty them.

## 3. Clean

Clean must run **outside the Claude Code sandbox** (Bash with `dangerouslyDisableSandbox: true`): it deletes outside
the working directory, and it reads the running processes so it can skip what a build, a Gradle daemon or a session
is using. Inside the sandbox those rows are skipped with "cannot read the running processes", so `--dry-run` runs
outside it too. That call asks the user: declined, stop and say nothing was deleted. Never fall back to `rm` or
another route.

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/disk_cleanup.py" clean --plan <plan file> --ids 1,4,7-12
python3 "${CLAUDE_SKILL_DIR}/scripts/disk_cleanup.py" clean --plan <plan file> --all-safe --dry-run
```

Use `--dry-run` first when the user wants to see what would go. Each row prints `✓` (deleted), `–` (skipped, with
why: modified after the scan, the checkout was used again or has uncommitted changes now, a process uses it or a
session claimed it, protected, gone, outside its category's folders, path through a symlink) or `✗` (failed, with
the error). Each category deletes only inside its own folders, whatever the plan says. Worktrees go before their
main checkout, through `git worktree remove` and then `git worktree prune` in their repo, so the repo forgets them
too; when git refuses, the worktree stays. Build output, DerivedData, signed apps and the like first leave their place in
one step (into `~/.cache/disk-cleanup/aside`), then the processes and claims are read once more: if a build started in
between, they go back, so it never finds half a folder. Only one cleanup runs at a time: next to an unattended one,
clean stops and says so; try again a few minutes later.

`build-output <checkout> [--dry-run]` is for another skill, or a user, that has just finished building somebody's
change in a checkout: it deletes that checkout's ignored build folders and its DerivedData now, with the same checks, and
leaves everything, with the reason, when the checkout has uncommitted changes, is claimed, or another process than the
caller uses it.

## 4. Report back

Say how much was freed and how much is free now (the script's last line), list the skipped rows with their reason
in a few words, and the next steps when they apply: a new scan if the plan expired, the Time Machine note if the
free space did not grow.

## Unattended run (optional)

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/disk_cleanup.py" nightly [--idle-hours 8] [--daily] [--dry-run]
```

For a scheduler (launchd, cron), with no plan and nobody to ask; once an hour is fine, also while people work. The
command keeps its first name, `nightly`. Every run deletes only:

- the build output of pool checkouts nobody worked in for `--idle-hours` (8: "not touched today" would hit last
  night's work at dawn), or for `--dirty-checkout-days` with uncommitted changes, where nothing was built in the last
  `--idle-hours` either, that no running process holds and no live claim reserves. A slot in one of the config's
  `waiting_phases` counts as unclaimed, unless its session is open (`sessions`). An `adb` server left over with its
  working directory in a checkout is no hold; any open file, build, shell or agent session is;
- DerivedData whose checkout just lost its build, or that is orphaned or unused for `--derived-days`, with no file
  written in the last `--idle-hours`.

Once a day, in the first run after 4:00 (or with `--daily`), also what has a limit in days anyway, and what a test may
be using without a trace:

- copies of a phone's DB but the newest; signed app copies signed `--days` ago (14), or whose recorded checkout is
  gone and that were not signed in the last `--idle-hours` (a younger copy that records no checkout is left to scan);
- Kap's temp recordings, as in recordings;
- in the pools with `nightly_delete_days`, the linked worktrees scan would offer whole and safe (not ⚠) once idle
  that many days, through `git worktree remove`.

It never looks at the other temp folders, the caches or the rest of what scan offers. Each item gets the same re-check
as clean, and goes back to its place when a build started in the meantime. When the processes or a claims file cannot
be read it touches no checkout.

A run with nothing to delete writes one line. The checkouts it keeps, each with the reason, are listed once a day and
when a reason changes. Output appended (`>>`) to a file with `disk-cleanup` in its name stays under 1 MB: the oldest
lines go. Scan says when the last run was and what the last 24 hours freed. It runs at low CPU and disk priority, and
a second cleanup that starts next to it stops at once and says so.

It finds the config the last interactive run found: run scan once from the project folder before scheduling it. On
macOS, a job launchd starts directly is refused `~/Documents`; a small app that holds that permission and runs the
script works, and the log line "macOS denies access" means the permission is gone.
