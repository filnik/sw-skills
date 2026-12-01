# Static artboard critique

## Evidence [impeccable critique.md, audit.native.md, polish.md; break-ui SKILL.md]

- Read the brief and installed system guidance. Map each requirement to a file and state, including platform, recovery, and requested variants.
- Use Static checks for facts in the files or brief. Use Judgment checks for task fit, using concrete evidence from the source. Cite the file and line for either.
- Inspect markup order and inline style together. Use declared bounds, fixed sizes, padding, offsets, clipping, and layer order to verify geometry where values resolve. Treat font metrics, gesture behavior, and animation feel as unverified. Flag missing specifications when they leave a required behavior undefined.
- Raise a blocker for broken task completion, unsafe irreversible effects, or an inaccessible required action. Use major for likely errors or meaningful friction and minor for local inconsistencies. Use the listed severity unless the demonstrated impact warrants a change.

## Task and platform

| Check | Severity | How to detect |
| --- | --- | --- |
| Required path | blocker | Static. Trace the required journey against files, control labels, and handoff destinations. Flag a missing essential step or visible action with no defined destination or outcome. |
| Exit and Back | blocker | Static. Trace each overlay, edit, and deep-linked detail back to its destination. Check dismissal or system Back and what happens to edits. Flag a dead end or unexplained loss of work. |
| Platform fit | major | Judgment. Compare the chosen title bar, destinations, sheet, picker, and native Back model with the target platform and installed system. Name the specific component or convention to use. |
| Insets and overlays | blocker | Static. Compare required controls and last scrollable item with status/cutout, home and gesture regions, pinned chrome, sheets, and keyboard bounds. Flag occlusion supported by the declared geometry. |
| Critical gesture alternative | blocker | Static. Search for gesture instructions and inspect available controls and handoff. Flag a swipe-, drag-, or long-press-only required operation with no discoverable tap path. |
| Thumb access | major | Judgment. Locate repeated actions and adjacent destructive controls from markup and positions. Flag a reach or mis-tap risk tied to the brief's usage posture. |
| Reading and focus order | major | Static. Compare markup sequence with visual order when styles use `order`, reversed flex directions, or absolute placement. Check handoff focus when a sheet opens, an error appears, or a modal closes. |

## Structure and language

| Check | Severity | How to detect |
| --- | --- | --- |
| Dominant action | major | Judgment. Count controls with the highest visual weight and match them to the screen task. Identify the action to promote or the competitors to quiet. |
| Decision context and density | major | Judgment. Identify what the user must compare or recall. Compare grouping, position, and spacing with that decision, and identify any prerequisite hidden away from it. |
| System consistency | major | Static. Compare repeated component roles, type styles, and state treatments across files and against the installed system. Point to the conflicting declaration and matching component or token. |
| Spacing and alignment | minor | Static. Compare `gap`, padding, alignment, and typographic values across equivalent rows or sections. Flag the outlier and give the value or role from its peers. |
| Labels and outcomes | major | Judgment. Read actions, field instructions, and status text in flow order. Compare terminology and find labels that hide the destination or omit the fact needed to act. |

## States, resilience, and variants

| Check | Severity | How to detect |
| --- | --- | --- |
| State coverage | major | Static. Match files to applicable default rows in `states.md` and states scoped by the brief. Point to the entry artboard and the missing condition. |
| Recovery and progress | major | Static. Compare error, loading, offline, and ready copy and controls. Flag missing recovery, missing retained input in a shown retry path, or a status that conflates saved, queued, and completed. |
| Destructive decision | blocker | Static. Trace commit and undo paths. Inspect the confirmation for object, scope, consequence, and exit when the brief includes irreversible loss. |
| Long content and scaling | major | Static. Inspect actual strings beside `white-space: nowrap`, clamps, `overflow: hidden`, rigid heights, and fixed-width text columns. Check the worst-case artboard or handoff for a wrap, stack, scroll, or expansion route. |
| Data integrity in the mockup | major | Static. Compare visible totals, progress, and named objects across states. Check for cut-off distinguishing text, missing data rendered as zero, or contradictory status and actions. |
| Stress appearance | major | Static. Where scoped, inspect large type, narrow frames, RTL, and dark appearance for preserved hierarchy, visible controls, and coherent roles. Cite a conflicting value or an absent required stress frame. |
| Variant divergence | major | Judgment. Compare the same task and state at equal scale. Flag options that share structure, decisions, and interaction despite promising different approaches. |
| Motion handoff | minor | Static. Check custom transitions in the handoff for trigger, endpoints, direction, timing, interruption, and reduced-motion behavior. Match them to the start and end artboards. |

## Findings format

- Output one line per finding, ordered blocker, major, minor. Use the check name from the tables and put the evidence in the problem field. For a missing artboard, cite the affected source artboard and the brief requirement.
- Use this exact field order and separators, replacing the uppercase fields.

`SEVERITY | ARTBOARD.dc.html:LINE | CHECK | PROBLEM | CONCRETE FIX`
