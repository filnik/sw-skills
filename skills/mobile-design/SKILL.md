---
name: mobile-design
description: Designs mobile app screens and flows (iOS, Android, shared-UI apps) as a claude.ai Design canvas of phone artboards, the same way every time. Codex reads the request, the app's code and knowledge base and writes the design brief (screens, real copy, states, platform differences); the artifact-maker agent draws the canvas on the project's design system following shared mobile rules (platform conventions, states, worst-case data, genuinely different variants); Codex reviews the artboards and the fixes go back to the same agent. Use for "/mobile-design", "design the screen for…", "mobile mockup of the new flow", "propose 3 variants of this screen", "what should the UI of … look like", "show the screen before and after", "revise this design canvas", "fai il design della schermata", "mockup mobile", "proponi delle varianti", "fammi il prima e dopo della schermata", "rivedi il canvas". Not for web pages (web-design), reports or dashboards (artifact-maker directly), implementing a design in code, or changing a design system's rules.
---

# mobile-design

Claude frames the request and judges; Codex reads and reviews; `artifact-maker` draws. Claude reads only the brief,
the agent's few lines and the review's findings, never the artboards.

`K=~/.claude/skills/mobile-design`. Run folder `<run>` = `<scratchpad>/md-<slug>/`, absolute, holding `request.md`,
`brief.md`, `canvas/` (the canvas root the agent writes) and `review.md`.

## 1. Frame (Claude)

First print this skill's section of the project's playbook with
`python3 "${CLAUDE_SKILL_DIR}/../../shared/project_config.py" section mobile-design`: where it and this skill both
speak, the section wins, and its design rules and where it keeps reference images go into `request.md` with the
decisions.

Settle these from the request and the conversation; ask in chat only what changes what gets drawn, with your
recommendation first:

- **Canvas:** new, or revise one (a Design canvas URL in the request or earlier in the conversation).
- **Mode:** `explore` = 3 genuinely different variants of the key screens (5 for a broad decision or on request),
  happy path only; `complete` = one
  direction drawn whole: flow, states, edge cases; `compare` = the screens as they are today, drawn as faithfully as
  possible, next to one "after" per option of each open decision. Explore when the request gives a goal but no
  layout; complete when it names the layout, after a variant is picked, or for a revision; compare when existing
  screens change and decisions are still open. In `compare` the request lists the decisions and their options,
  lettered A, B…, the recommended one marked.
- **Design system:** `default` when the work is for the product of the organization whose default design system the
  account has; `none` for anything else (written out, or the canvas takes the organization's default); the one the
  user names.
- **Platforms:** what the request or the code says. A shared-UI app (Compose Multiplatform, Flutter, React Native)
  gets one set of screens, plus platform artboards only where the system differs (back, permissions, share sheet,
  pickers, notifications).
- **Reference images:** absolute paths of real images of today's screens the request carries (attachments,
  screenshots). In `compare` the brief adds the repo's screenshot-test baselines.
- **Source:** the repo and the existing screens the design starts from, if any. For an existing canvas, save its
  index for the brief: Artifact `read` with `path: "project/canvas.json"`, then copy the saved file to
  `<run>/source-canvas.json`. The designer reads the artboards itself.

## 2. Brief

With existing screens or product rules to read, Codex writes it. Write `<run>/request.md`: the request in the
user's words, the six lines above, anything already decided in the conversation, the playbook section's design
rules. Then one Bash call alone,
`run_in_background: true`:

`bash ~/.claude/skills/sub-codex/scripts/sub-codex.sh --cd <repo> --effort high --name md-<slug>-brief --file ~/.claude/skills/mobile-design/codex/brief.md "Run folder: <run>"`

In `compare` no Codex: the brief has to match the reference images, so a Claude agent writes it. Agent call,
`subagent_type: sub-claude`, class judgement (model and effort from the quota line), prompt
`Follow ~/.claude/skills/mobile-design/codex/brief.md and look at every reference image you name. Repo: <repo>. Run folder: <run>`.

Without code or product rules to read (a new idea, a personal project), write `<run>/brief.md` yourself with the
sections of `$K/codex/brief.md` §Output.

Read `<run>/brief.md` whole (it is capped at 120 lines). Ask the user only the open questions that change the
drawing; the rest go ahead on the brief's recommended answers.

## 3. Draw (artifact-maker)

Agent call, `subagent_type: artifact-maker`, `model: opus`, prompt exactly:

```
Follow ~/.claude/skills/mobile-design/designer.md.
Brief: <run>/brief.md
Canvas root: <run>/canvas
Title: <screen or flow name, as the user says it>
Mode: explore, <n> variants | complete | compare
Design system: default | none | <name or URL>
Canvas URL: <url, when revising>
Artifact language: the product UI's (English unless the brief says otherwise). Reply language: <user's language>.
Notes language: <compare only: the request's, else the user's language>
```

Keep the agent's ID: every later change to this canvas goes to it.

## 4. Review (Codex, complete mode only)

After the first complete build, and after a revision that adds screens:

`bash ~/.claude/skills/sub-codex/scripts/sub-codex.sh --cd <repo or current dir> --effort high --name md-<slug>-review --file ~/.claude/skills/mobile-design/codex/review.md "Run folder: <run>"`

Read only `sed -n '/^## Findings/,/^## Evidence/p' <run>/review.md`. Drop findings that reopen a decision in the
brief or the conversation. Send the rest to the same agent with SendMessage, as written, under "Fix these, change
nothing else:". One round; what is left goes into the hand-over.

## 5. Hand over

In the user's language: the canvas link, what was drawn (pages, screens, states), the choices that matter for the
product or the code, the assumptions, the open questions, and the findings declined with why. No artboard dumps.
In `compare`: the link, then per decision its options by letter, one line each, the recommended one first.

## Afterwards

- The user's feedback goes to the same agent, word for word, with SendMessage. In a new session there is no agent
  to continue: start a new one as in step 3 with `Canvas URL` set.
- A variant picked: the same agent, `Mode: complete` on the picked variant, on the same canvas; then step 4.
- Handoff to code, on request, once a design is complete: Codex writes `<run>/handoff.md` (tokens, type styles,
  sizing, states, direction, behaviour, gaps). A canvas made in another session: first save its files into
  `<run>/canvas/` with Artifact `read`, `paths` and `out_dir`.

  `bash ~/.claude/skills/sub-codex/scripts/sub-codex.sh --cd <repo> --effort high --name md-<slug>-handoff --file ~/.claude/skills/mobile-design/codex/handoff.md "Run folder: <run>"`

The rules in `references/` are adapted from third-party skills: see `NOTICE.md`.

## Without Codex

`sub-codex.sh` exit 5 (Codex in reserve or used up): make the Agent call it prints and go on. Exit 4 (folder not
open to Codex): do the brief yourself, reading the code through a `sub-claude` agent (class gathering) when it is
more than a few files, and skip the review unless the user asks for it.
