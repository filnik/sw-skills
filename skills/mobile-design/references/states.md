# States and worst-case content

- Check every row against each screen's purpose and supported behavior. Draw the default set wherever the condition can occur. Draw request-only cases when the brief includes them. Check the rest while designing and record unresolved behavior in the handoff.

## State matrix [impeccable harden.md, clarify.md, onboard.md; break-ui CATALOG.md]

| Draw | State | Show |
| --- | --- | --- |
| Default | Ready | Draw the normal task with representative data, current selection, and a reachable next step. |
| Default | Empty | Distinguish an empty collection from zero matches. Offer create/import for the former and edit query or clear filters for the latter. |
| Default | Loading | Keep available content visible on refresh. For a cold load, reserve the arriving layout. Show meaningful progress when known and suppress repeat submissions while a write is pending. |
| Default | Error | Put recoverable field errors by the field and operation errors by the affected region. Give a retry or alternative, retain input, and keep unaffected work usable. |
| Request only | First use | Offer a first real task or a usable template. Teach at the action and make optional guidance skippable. |
| Request only | Partial | Show available sections or rows. Attach missing, failed, or stale status at its source and scope retry to the affected portion. |
| Request only | Offline | Distinguish cached freshness, locally saved work, and queued or failed sync. Show what remains possible and how pending work resumes. |
| Request only | Permission denied | Distinguish device permission from account access. Offer Settings when it can restore device access, an access request when supported, or a viable alternative. |
| Request only | Success | Confirm the object and completed outcome. Show any pending follow-up; give a next step when the task continues. |
| Request only | Destructive confirm | Name what will be removed and what else is affected. Provide a clear safe exit and action-specific commit. Use Undo for fully recoverable actions where supported. |
| Request only | Long content | Show the overflow policy in context. Keep trailing controls reachable and make a clipped value recoverable in the detail view. |

## Worst-case catalog [break-ui SKILL.md, CATALOG.md; impeccable harden.md, audit.native.md, typeset.md; Apple HIG; Android font scaling]

- Check relevant cases in the same component structure. When stress artboards are requested, spread extremes across the first visible rows and combine narrow width, long content, and large type in at least one relevant frame.

| Stress | Try | Preserve |
| --- | --- | --- |
| Names and labels | `Gabriela da Costa Albuquerque-Mendonça`, `Lê Thị Phương`, a one-letter name, and a compound with no spaces. Expand translated controls by roughly one third. | Let identity and decisions wrap. Reserve room for trailing controls and for marks above and below letters. |
| Identifiers and free text | A long unbroken capture filename with a meaningful suffix, a multiline note, and the longest plausible description. | Keep useful suffixes when shortening identifiers. Offer expansion or detail for long previews. |
| Counts and values | 0, 1, 999 → 1,000, 1,284,093, and a wide signed or decimal value where relevant. Include equal names and a dense list. | Preserve precise amounts, units, and dates. Compact secondary counts only when the exact value is available. Show a distinguishing field for duplicate names. |
| Missing and failed content | Omit name, avatar, and metadata on different rows. Include a failed thumbnail and an unusually wide or tall image. | Use a stable fallback or omit the optional row and its separator. Keep the media slot stable while loading or failing. |
| Non-Latin and bidirectional | Use `王秀英` and `ليلى الحداد` beside a Latin identifier and digits. | Preserve glyphs, punctuation, and full identity. Mirror directional navigation in RTL and keep nondirectional symbols oriented normally. |
| Large type | Use an iOS accessibility Dynamic Type size or Android's large font scale, including 200% where supported. | Grow rows, stack competing labels, and keep the main task reachable. |
| Small phone and keyboard | Use 375×667 with system insets, plus a keyboard-open form where relevant. | Keep the focused field and next required control reachable through scrolling or reflow. |
| Dark mode | Use a full dark appearance, including chrome, overlays, and a dark logo or transparent image. | Resolve surface, divider, and foreground roles for dark mode. Keep elevations, states, and media legible. |
