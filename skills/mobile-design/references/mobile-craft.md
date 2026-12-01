# Mobile craft

## Platform conventions [impeccable ios.md, android.md, adapt.native.md; Apple HIG; Material 3]

- Use the installed design system's components, tokens, copy patterns, and motion before applying these defaults. Match adjacent product screens where the system leaves a choice.
- Keep the task and content hierarchy consistent across platforms. Adapt the controls and navigation to each platform.

| Decision | iOS | Android |
| --- | --- | --- |
| Navigation and Back | Push hierarchical detail onto its tab's stack. Show Back below root and reserve the leading-edge back gesture. Dismiss a modal with Close, Cancel, or Done as appropriate. | Show Up in the top app bar for hierarchy. Honor system Back button and predictive edge gesture. Specify the actual Back destination for deep links, including when it differs from Up. |
| Top-level destinations | Use a tab bar for 2–5 peer destinations. Preserve each tab's place when switching. | Use a Material navigation bar for 3–5 peer destinations on phones. Use tabs within a destination for sibling views. |
| Screen title and toolbar | Use a large title on top-level screens where space permits, collapsing to inline on scroll. Use an inline title on detail. | Use a top app bar for title, Up, and contextual actions. Use a compact bar on detail and a larger title when a root screen warrants it. |
| Sheets and dialogs | Use a native sheet for a focused subtask, a system action sheet for short action choices, and an alert for an interrupting decision. Show the initial sheet height and a way to dismiss. | Use a Material bottom sheet for contextual actions or more involved content. Use a Material dialog for a short decision that must interrupt. Show its title and consequence in context. |
| Primary action and FAB | Put repeated actions such as Add in reachable content. Use a labeled Next or Continue in flow, or a contextual Done in the toolbar for short focused edits. | Use one FAB for a recurring high-priority action such as Add in a collection. Use a labeled button in flow for Next or Save. Keep secondary actions in context or in the app bar. |
| System type and scaling | Start with SF and named Dynamic Type roles. At default size, Large Title is 34 pt and Body is 17 pt. Reserve 11 pt for the smallest roles. Reflow at accessibility sizes. | Start with Material type roles measured in sp, such as Title Large 22, Body Large 16, and Label Large 14. Reflow with system font scaling and allow text containers to grow. |
| Insets and gestures | Keep content and controls clear of the cutout, rounded corners, and home indicator. Keep the leading edge clear of competing gestures. | Let backgrounds extend edge to edge. Inset text and controls for bars, cutouts, and the keyboard. Leave side edges available for Back and the bottom edge for system gestures. |
| Pickers and system controls | Use system date/time pickers, switches for immediate binary settings, and segmented controls for switching between a few peer views. | Use Material date/time pickers, switches for immediate binary settings, and segmented buttons or filter chips matching the selection model. |
| Routine feedback | Confirm small changes in the affected content. Use an alert only when a response is required. | Use a snackbar for transient feedback with an optional Undo. Keep persistent status in the affected content. |

- Keep destination changes in navigation and task commands in action slots. Show the selected destination and current screen title.
- Give multi-step tasks a full-screen layout when sheet height would crowd their content or actions.
- Keep form input and the next required control reachable when the keyboard opens. Assign the keyboard and return-key action to the field's intent.
- Protect unsaved work on dismissal by retaining the draft or showing a discard decision when edits would be lost.

## Ergonomics [impeccable adapt.native.md, critique.md; apple-design; mobile-native]

- Place repeated actions in the lower central reach area for either hand. Reserve top corners for infrequent actions and retain familiar system Back placement.
- Separate repeated controls from high-consequence neighbors. For gloved use, leave extra open space around the capture and confirm controls and keep their positions stable between shots.
- Prefer selection, reuse of known values, or a safe default where users would otherwise type while standing or holding equipment.
- In field flows, put essential status and the next action on a stable surface clear of imagery that changes with glare or camera exposure. Keep ongoing work and its last known status legible after interruption.
- Give swipe, drag, and long-press actions a visible tap path when they are required to complete the task. Assign an axis and scroll owner where gestures meet.

## Hierarchy and restraint [impeccable craft-floor.md, layout.md, typeset.md, colorize.md, polish.md, distill.md, quieter.md]

- Give one action screen-level emphasis, if the screen calls for action. Keep section actions visibly subordinate and near the content they affect.
- Put the main task's inputs, decisive facts, and next step in reading order. Carry prior choices forward where they affect the current decision.
- Keep related items closer together than neighboring groups. Use stronger separation between tasks and smaller intervals between a heading and its content.
- Use containers for distinct surfaces, interactions, or work units. Flatten nested containers when spacing and alignment already establish membership.
- Keep frequent scan-and-act lists compact. Use more room around choices that need context, and disclose infrequent controls as needed.
- Reuse role sizes, weights, spacing, and alignment across related screens and states. Establish hierarchy with size, weight, and spacing before adding decoration.
- Reserve the strongest accent for an action or selection. Keep the meanings of status and selection treatments stable across the flow.
- Keep aligned values comparable at a glance. Use tabular numerals where adjacent or changing figures need stable widths.

## Content and copy [impeccable clarify.md, onboard.md, harden.md; apple-design]

- Name destinations for their contents and actions for their outcome. Use the same term for the same object or action throughout the flow.
- Put the fact that changes the user's decision first. Keep timing, consequences, and instructions only where they affect that decision.
- Put format or eligibility constraints by the field before entry. Place validation beside the affected field and tell the user what to correct.
- Write complete, reorderable messages for named values and counts. Keep important terms readable when labels expand in translation.
- Teach unfamiliar actions at their point of use. Start with an action that produces a real result. Let users skip optional instruction.

## Motion notes [animate; review-animations STANDARDS.md; emil-design-eng; apple-design; impeccable ios.md, android.md]

- Decide how often the motion will run and what it communicates before choosing a transition and timing. For actions repeated hundreds of times, update instantly and keep immediate press feedback. For actions repeated dozens of times, use a cut or brief feedback. Animate occasional changes when motion explains state, origin, or outcome.
- Use the platform or system transition for navigation. On iOS, push along the navigation axis and reverse on Back. Present sheets from the bottom and dismiss along that path. On Android, preserve predictive Back and use shared-axis for related custom transitions or fade-through for peer changes when needed.
- For custom motion without a system preset, use fast-start ease-out (0.23, 1, 0.32, 1) for reveals and dismissals and ease-in-out (0.77, 0, 0.175, 1) for visible repositioning. Use linear motion for constant-rate indicators.
- Budget 100–160 ms for press feedback, 125–200 ms for anchored menus/popovers, 150–250 ms for local state changes, and 200–300 ms for custom sheet/modal transitions. Allow up to 500 ms for a large transition when it needs extra spatial continuity. Start feedback immediately.
- Let a dragged sheet follow the finger, settle toward a stop or dismissal based on position and release velocity, and allow reversal mid-settle. Use a restrained spring when a native preset is unavailable.
- Use a brief fade or immediate change under reduced motion. Keep the destination and completion feedback available in the reduced-motion state.

## Variants [prototype SKILL.md, PICKER.md; impeccable new-work.md, generate.md]

- Explore variants for open decisions. Extend an established local pattern directly when the brief already settles the structure.
- Draw three directions by default when exploring. Expand to five for a broad decision or by request. Drop a direction that converges with another.
- Name the decision each option tests and make it visible at a glance. Vary information order, grouping or density, action placement, or task structure and interaction. Compare motion only when it changes the interaction under review.
- Keep the platform, system, task, required content, and comparable state constant. Draw each option at the same scale in equivalent surrounding context.

## Handoff annotations [impeccable audit.native.md, adapt.native.md, harden.md; animate; apple-design]

- Key notes to the artboard and control. Name the trigger, destination or state, Back and dismissal paths, and what selection, input, and scroll position persist.
- Identify scroll owners, fixed regions, keyboard behavior, sheet stops, and what wraps, stacks, or moves at larger type sizes.
- Map non-obvious elements to system component names and semantic roles. Call out custom interactions and platform differences.
- Specify where native focus lands on entry, error, and dismissal. Name the status changes the app should announce.
- For custom motion, record start/end state, direction, timing or preset, interruption behavior, and reduced-motion behavior. Tie any haptic to the actual commit or snap.
