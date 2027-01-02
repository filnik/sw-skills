# Critique of a rendered page

- Do the row "Drawn shape" first. Then read the facts, the direction and its common rules. Look at shots at 1440×900
  and 390×844, opening and whole page, then at the code for the rest. The files named here are in this folder.
- **Look** = judged on a shot. **Run** = tried in the browser. **Code** = read in the files.
- Blocker: the visitor cannot act or is told something false. Major: the direction or a main scene fails. Minor: a local
  fault. Do not reopen what the user decided.

## Idea and first screen

| Check | Severity | How to detect |
| --- | --- | --- |
| Lead | blocker | Look. Name what the opening says first. It is the lead in the facts, not a striking detail. |
| Person or product | major | Look. Whoever the facts want in the first screen is there whole and named, wide and phone. |
| Fold | major | Look. 1280×720 and 390×664: headline, plain sentence, main action and subject in view. |
| What it is | blocker | Look. After five seconds a stranger can say what this is, for whom and what to do. |
| Neighbour test | major | Look. Put a competitor's name on it. If it still fits, name the part to change. |
| Swap test | major | Look. With several directions, exchange their pictures. If both still work, one is redundant. |
| Thesis at work | major | Look. Per scene, what the direction's object does. Flag scenes where removing it changes nothing. |
| Same scheme | major | Look. Sketch each scene as blocks. Flag two alike, and splits that only change side. |

## Craft

| Check | Severity | How to detect |
| --- | --- | --- |
| Drawn shape | major | Look, text hidden, before reading what it should be. Write what each one looks like; it must match the direction. |
| Empty or thin section | major | Look. Heading and paragraph beside nothing; section headings under 40 px. |
| Pictures | major | Look. Halos and cut hair at 200%, visible seams, planes with different light, blur from enlarging. |
| Tells | major | Look. The two lists of tells in `web-craft.md`. Flag each one that carries no fact. |
| Type and color roles | minor | Code. More than two families, colors outside the variables, the action's color on something else. |
| Real copy | major | Run. Longest words and names at 390 px: cut, overlapped, one word alone on a line. |

## Motion

| Check | Severity | How to detect |
| --- | --- | --- |
| Still version | blocker | Run. Reduced motion, no JavaScript, no WebGL: every word and control there, composition finished. |
| Slow start | blocker | Run. At about 1.6 Mb/s, and with the script or textures missing: the still stays until the live one has drawn. |
| Turned device | major | Run. Upright to wide and back, no reload: no face stretched or cut. |
| One moment | major | Run. Repeated entrances on scroll, or an opening longer than about 4 s. |
| Scroll | major | Run. The page stalls, jumps or moves faster than the finger; a blank stretch between scenes. |
| Pause | major | Run. Anything moving alone past 5 s has a visible control and stops off screen. |

## Phone, access, weight

| Check | Severity | How to detect |
| --- | --- | --- |
| Recomposed | major | Look. The phone has its own picture and order; the main action is in the lower half or a bar. |
| Sideways scroll, targets | major | Run. 390 and 768 px: page wider than the screen, controls under 44 px or touching. |
| Contrast | major | Run. Measure text on the real picture at the worst point: 4.5:1, large text 3:1. |
| Pointer | blocker | Run. CDP `Input.dispatchMouseEvent` or `document.elementFromPoint` on every control, at several scroll positions, wide and phone. Never `element.click()`. |
| Keyboard | blocker | Run. Tab through: visible focus, nothing hidden under a header, menu opens and closes. |
| Structure | minor | Code. One `h1`, heading order, `lang`, `alt`, labels, buttons and links used as such. |
| Weight | major | Run. Bytes for the opening and the page against `technique.md` §Budgets; opening's picture not lazy. |
| Console and files | major | Run. Errors, 404s, requests to other hosts, pictures without `width` and `height`. |

## Truth

| Check | Severity | How to detect |
| --- | --- | --- |
| Claims | blocker | Code. Every number, date, title, quote, review and logo has its line in the facts. |
| Forbidden words and names | blocker | Code. Search the page and its metadata for each forbidden word; check the names letter by letter. |
| Pictures passed as real | blocker | Look. A generated person, place, product or result a visitor would take as the client's. |
| Dead ends | major | Run. Every link and form: where it goes, what it says when it sends nothing. |
| Not public yet | blocker | Code. `noindex` on every page of a proposal; `[PLACEHOLDER]` still visible, none filled by guess. |

## Findings format

One line per finding, ordered blocker, major, minor, in this field order. `WHERE` is a scene and a width, or
`file:line`. Three idea findings are worth more than twenty minor ones: list at most ten minor.

`SEVERITY | WHERE | CHECK | PROBLEM | CONCRETE FIX`

Last line: `Not checked: …`
