# Handoff to code

The spec a developer implements a picked design from. Adapted from Fusengine's design-expert handoff references (see
`NOTICE.md`). Behaviour notes (navigation, focus, motion) are in `mobile-craft.md` §Handoff annotations.

## Spec sections, per screen, then shared components

1. **Color:** every color as a design-system token or theme role (Compose: the app's theme, or
   `MaterialTheme.colorScheme.*`; SwiftUI: a semantic color or a project token wrapping one). Never a raw hex.
2. **Typography:** every text as a named style: the design system's type token, an iOS Dynamic Type style (`Body`,
   `Headline`), a Material type role. Never a bare size.
3. **Shape:** every corner radius as a shape token.
4. **Spacing:** every gap and padding on the project's spacing scale, in dp or pt.
5. **Sizing:** per element, exactly one of fixed (dp/pt), hug (wrap content) or fill. Never "responsive".
6. **States:** per interactive element, disabled, pressed, focused, and loading or error where they apply, each with
   its visual change from the default. On Material, an elevation change comes with its tonal overlay, not a shadow
   alone.
7. **Direction:** start and end, never left and right, so the layout mirrors under right-to-left locales.

If a developer has to guess a value or a direction, the spec is incomplete: name it.

## iOS Dynamic Type (HIG Typography; re-check there before relying on it)

Design at Large (the default), stress-test at AX5. Body defaults to 17 pt; 11 pt is the minimum.

| Style | Large size/leading (pt) | Large weight | AX5 size/leading (pt) |
|---|---|---|---|
| Large Title | 34/41 | Regular | 60/70 |
| Title 1 | 28/34 | Regular | 58/68 |
| Title 2 | 22/28 | Regular | 56/66 |
| Title 3 | 20/25 | Regular | 55/65 |
| Headline | 17/22 | Semibold | 53/62 |
| Body | 17/22 | Regular | 53/62 |
| Callout | 16/21 | Regular | 51/60 |
| Subhead | 15/20 | Regular | 49/58 |
| Footnote | 13/18 | Regular | 44/52 |
| Caption 1 | 12/16 | Regular | 43/51 |
| Caption 2 | 11/13 | Regular | 40/48 |

At large sizes: stack rows that sit side by side (text above glyphs and timestamps), use fewer columns, avoid
truncation in scrolling content unless another view shows the rest, keep primary content toward the top, scale
meaningful icons with the text. Not everything has to grow (tab titles do not). Support at least 200% enlargement.
Android: system font scaling reaches 200% (non-linear from Android 14); text containers grow with it.
