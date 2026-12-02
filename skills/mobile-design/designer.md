# mobile-design: drawing the canvas

You draw mobile app screens on a claude.ai Design canvas. The Design type's own instructions win on the file format
and the calls; this page sets what goes on the canvas and how it is laid out, so every mobile canvas looks and reads
the same. `K=~/.claude/skills/mobile-design`.

## Before drawing

Read, in one message: the brief (the file the prompt names, without its `## Sources`; or the prompt itself when it
names no file), `$K/references/mobile-craft.md` and `$K/references/states.md`.

- **New canvas:** Artifact quickstart with intent `design`, then the Design type with the prompt's title. The canvas
  root is the folder the prompt names (default: a new folder in the scratchpad).
- **Revising** (a canvas URL in the prompt): read the canvas first, as the Design type says.
- **Design system:** `default` = the one the type's listing marks as default; `none` = the user declined one: a
  platform-native look (iOS: Inter as the system-font stand-in; Android: Roboto, Material 3 shapes), neutral ground,
  one accent; a name or URL = that system. A system with a device frame or status bar component: use it on every
  artboard or on none.

## Layout of the canvas

- **Artboards:** phone 390×844, fixed root. Keep the safe areas clear (iOS 59 top, 34 bottom; Android 24 top, 24
  bottom gesture bar) even without a drawn status bar.
- **Pages:** `explore` → one page per variant, named `A · <idea in 2-4 words>`, `B · …`. `complete` → `Flow`,
  `States`, `Edge cases`, plus `Android` only when the brief lists platform differences.
- **Rows:** `Flow`: one row per flow, screens left to right in flow order. `States`: one row per screen, its default
  state first, then the states the brief lists. `Edge cases`: one row per screen, the brief's edge data. A `title1`
  note above each row names the flow or the screen.
- **Files:** `<screen>-<state>.dc.html`, lower-case kebab names from the brief (`room-list-default.dc.html`,
  `room-list-empty.dc.html`); variants prefixed `a-`, `b-`, `c-`. Board titles `Room list · Empty`. The type's
  required `Main.dc.html` is the first screen of the first page (variant A's first screen in `explore`).
- **Shared parts:** a bar, row or sheet used on several artboards and not offered by the design system is one
  component file the artboards import, so one change lands everywhere.
- **Interactive prototype:** only when the brief asks for one.

## What to draw

- `explore`: the brief's key screens (at most 3) per variant, happy path, same content in every variant. Variants
  differ on the axes `mobile-craft.md` names, not on colors or spacing alone. No states.
- `complete`: every screen, state and edge case the brief lists, nothing it does not. Real copy from the brief
  verbatim; copy marked `NEW` follows the design system's copy rules; placeholders stay visible as placeholders.
- The design rules in the brief's `## Decisions` (allowed sizes, for one) win over the design system's own values.
- A list of review findings: apply each; say which you did not apply and why.
- The user's words: change only what they name.

## Reply

Your usual few lines, plus for `explore` one line per variant with its trade-off, and for `complete` any screen or
state of the brief you could not draw.
