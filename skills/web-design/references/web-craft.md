# Web craft

Read after the direction is settled. The direction and the facts win over this page; a habit does not. Sizes are for a
1440×900 window unless a line says otherwise.

## Only if `frontend-design` is not installed

- Three looks come out by default whatever the subject: warm cream with a high-contrast serif and a terracotta accent;
  near-black with one acid accent; newspaper columns with hairlines and square corners. Use one only if the brief asks.
- Default details, cut unless they carry a fact: a small label above the heading, spaced capitals, one word of the
  headline in another color or in italics, an arrow after link text, facts joined by middle dots, 01 / 02 / 03 on things
  that are not a sequence.
- One bold move per page; everything around it stays quiet.
- Before coding, compare the plan with what you would do for a similar client, and change what is the same.

## Composition

- **Fold test.** At 1280×720 and at 390×664 the headline, one plain sentence, the main action and the person or product
  are all in view.
- **One idea per screen**: about 80 words in any 900 px of height. The headings alone, read in order, tell the story.
- **Mass.** A section either spans at least 10 of 12 columns or is one statement set very large. A heading and a
  paragraph beside an empty half is the commonest way a page looks unfinished. The cure is a bigger picture or bigger
  type, never more words or a smaller gap.
- **Neighbours differ.** Two sections in a row never share a skeleton; swapping the sides of the same split does not
  count as different.
- Gaps between sections are at least 120 px and not all equal.
- Content sits in one centered container of at most about 1440 px, also at 1920; backgrounds and pictures may run past
  it, text keeps its edge.
- **Separate with the lightest means that works**: space, then a hairline, then a change of ground, then a card. A card
  is for something to open or compare; it has a border or a shadow, not both, and never holds another card.
- **Text over a picture** goes on its calm zone. No calm zone means the wrong picture: ask for a recomposed one before
  reaching for a dark veil.
- The order follows the visitor's questions, and the content sets the length. No section exists because pages have one.

## Type

- One or two families, clearly different if two, with the accents and signs of the page's language. Self-hosted
  `woff2`, only the weights used, `font-display: swap`, a fallback of similar build.
- **Real jumps**: body 16 to 20 px, section headings from 40, the opening about one and a half times that or more.
  The display size has no upper limit but the fold test and the longest word at 390 px.
- Line height without units: 1 to 1.15 for display, 1.2 to 1.3 for headings, 1.5 to 1.6 for body, never under 1.4 on
  text of three lines or more.
- Letter spacing: -0.01 to -0.03em from 24 px up, never tighter than -0.04em; 0 on body.
- Weight 400 or more below 18 px; 100 to 300 only from 28 px.
- 60 to 75 characters a line. `text-wrap: balance` on headings, `pretty` on paragraphs.
- Body never under 16 px, 18 or more for an older public; form fields 16 px or iOS zooms the page.
- `lang` set, that language's quotes, a real ellipsis, `tabular-nums` where figures line up or change.

## Color

- 4 to 6 colors, each with a job, as variables named by role (`--ground`, `--text`, `--action`). Components use only
  those.
- One color means "you can act here" and is used for nothing else. One filled button per view; the others are quieter.
- Plain white, black and gray are fine. Tint them only when it ties the page together.
- On a colored ground, secondary text takes a tint of that ground, never gray.
- **Measure contrast, never estimate it**: 4.5:1, or 3:1 from 24 px (18.5 px if bold). Over a picture measure behind the
  letters at the worst point; over a video, on the worst frame.
- Carry the palette into what the browser draws: `color-scheme`, `theme-color`, text selection, caret, focus ring.

## Motion

- One orchestrated moment at the opening, then movement only where the thesis needs it or the visitor asks for it. No
  section fades in on scroll, and nothing is hidden waiting for a script: a hidden start state exists only under a class
  the script adds.
- Arrivals `cubic-bezier(0.23, 1, 0.32, 1)`; movement across the screen `cubic-bezier(0.77, 0, 0.175, 1)`; hover `ease`;
  scroll-linked and constant movement linear. Never `ease-in`.
- Press 100 to 160 ms, menus 150 to 250 ms, leaving faster than entering, 30 to 80 ms between items that enter together.
- Animate `transform` and `opacity`; `clip-path`, `mask` and `filter` only where you saw them stay smooth. Name the
  properties: no `transition: all`.
- **The page always scrolls at the finger's speed.** A scene that stays in place while it changes takes at most about
  three screens of scroll per idea, and something is visible before the first scroll.
- Hover effects only inside `@media (hover: hover) and (pointer: fine)`, one signal, usually color; whatever hover shows
  can also be tapped and reached by keyboard.
- What moves by itself for more than 5 seconds has a visible pause control and stops off screen.

## Copy and conversion

- **One offer, one public, one main action**, with the same words everywhere it appears. The phone or the chat may stand
  beside it, quieter.
- **The action in its working form** where the visitor decides: the free times, the table for tonight, the price with
  its options, the first field. Not a button to a page that has it.
- The first screen says in plain words what this is, for whom and, for a place, where. A poetic headline needs that line
  under it.
- **Headline**: eight words or fewer, and wrong on a competitor's site. If it would fit there, use a noun only this
  client has.
- When visitors come from an ad or a campaign, the headline repeats its promise.
- Section headings say what the visitor gets, not the category ("Our services").
- Proof stands beside the claim it supports and is real. No proof, no claim. No fixed slot for logos or numbers.
- Answer what holds people back (price, time, risk, what happens next) before the last action.
- Sentence case. Buttons are a verb with its object: "Book a table", not "Submit" or "Learn more".
- A form without a destination says that nothing was sent; it never shows a success.
- End on the visitor's job: the action again, or address and hours. A newsletter only if subscribing is the job.

## Phone

- Compose it again: its own picture, its own order, a shorter headline rather than a tiny one.
- The main action sits in the lower half or in a bar at the bottom that covers neither content nor the focused element.
- Targets of at least 44 px with space between them; numbers and addresses open the phone and the map.
- Full-height scenes use `svh`, not `vh`, and respect `env(safe-area-inset-*)`.
- Nothing scrolls sideways except a row that shows its next item cut by the edge.

## Under the surface

- `<a>` to go, `<button>` to do; one `h1`, levels in order, landmarks, a skip link.
- Fields with a `<label>`, the right `type` and `autocomplete`; paste and zoom never blocked; errors beside the field say
  how to fix it.
- Pictures with `alt` (empty if decorative), `width` and `height`; the opening's picture with `fetchpriority="high"`, the
  ones below `loading="lazy"`.
- `:focus-visible` always drawn; anchors with `scroll-margin-top` under a sticky header.
- A real `<title>` and a one-sentence description.

## More tells of a generated page

Each may stay only if the brief asks for it or it carries a fact.

- Three equal cards of icon, title and two lines; one radius and one gray shadow on everything.
- A row of big numbers with small labels; a row of logos or stars nobody supplied.
- Text left and picture right in every section; everything centered.
- Gradient text, glows, glass panels, a colored bar down one side of a box, floating blobs or particles.
- Dashboards, phones or browser windows drawn with boxes when a screenshot exists; SVG drawings of people or things;
  emoji as icons.
- A pill above the headline, "scroll" with an arrow, vertical text, a version number.
- The closing band "Ready to…?" with the same button on a gradient.
