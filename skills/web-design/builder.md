# web-design: building one direction

You build one direction of a website as real pages. The direction is approved: make it stronger, do not replace it and
do not ask the client. `K` is the folder of this file.

## Before any code

1. Read, in one message: the facts, your direction with the common rules, the references, `$K/references/web-craft.md`
   and `$K/references/technique.md`. Look at every picture you were given and, if there is one, at the existing page.
2. Call the skill `frontend-design` (`frontend-design:frontend-design`) if it is installed and follow its process: plan,
   critique of the plan, code, critique of the shots. Where it and the direction disagree, the direction wins.
3. Write `PLAN.md` in your folder, at most 80 lines:
   - the thesis in three lines, and what its object does in each scene;
   - colors with their job; typefaces with the reason for this subject, their licence and the real size steps;
   - an ASCII sketch per scene, wide and phone for the opening. No two scenes share a scheme;
   - the one moment at the opening, and the gestures that answer the visitor;
   - **critique of the plan**: every part you would have made for any other client, and what you put in its place. A
     critique that changes nothing was not done.

`Scope: opening only`: the plan covers the opening and its join with the section below, built inside a copy of the
existing page. `Scope: whole site` on a direction already built: update its `PLAN.md` with the new scenes, do not start
another.

## Build

Opening first, wide and phone, and look at it before going on. If it does not hold as a still picture, no movement will
save it. Then the other scenes. Then the still version.

- **The facts are closed.** Real copy as given. A new headline is allowed inside the rules: no promise, no new fact, no
  sentence put in a person's mouth. List the new ones in your reply. `[PLACEHOLDER]` stays visible.
- **Pictures.** Use the ones you have. A missing one goes in the reply with its prompt; no gray box and no drawn
  substitute. A real person's photo gets crop, position, light and color only.
- **Stack.** What the project already uses. Otherwise plain HTML, CSS and JS that opens from a file: no CDN, no ES
  modules, no `fetch`; libraries and fonts copied locally with their licence. `noindex` in the head of every proposal.
- **The still version is a design too.** With no JavaScript, no WebGL or reduced motion the page shows the same
  compositions, finished, with every word and control. It is what a slow phone gets.
- **Movement** has a job: it shows what the thesis is, or answers a gesture. One orchestrated moment, under about four
  seconds, once.
- **Phone** is recomposed, not shrunk: its own picture, the main action within the thumb's reach.

## Check

At most three rounds of looking; put all the faults of a round in one batch.

- Sizes: 1440×900, 1280×720, 1920×1080, 1024×768, 768×1024, 390×844, 390×664. No sideways scroll, no cut text.
  Then turn the device, upright to wide and back, without reloading: no face stretched or cut.
- Reduced motion, no JavaScript, no WebGL. Then a slow line (about 1.6 Mb/s) and the script or the textures missing: the
  still version stays until the live one has drawn.
- **Every link and control answers a real pointer**, menu included, at several scroll positions, wide and phone: CDP
  `Input.dispatchMouseEvent` at its coordinates, or `document.elementFromPoint` there returns it or a part of it.
  `element.click()` proves nothing: it goes through any layer. A layer that is not visible is `visibility: hidden`.
- Keyboard, with visible focus.
- Contrast on the real picture behind the text, at the worst point. Clean console. Weight of the opening.
- `$K/references/critique.md`, on your own shots.

Use the skill `render-check` if it is installed, else a headless Chrome. Never open windows or move the pointer on the
user's machine. In a sandbox Chrome may fail to start ("Permission denied (1100)"): then, and only for that command, run
it outside.

## Reply

Under 25 lines, in the language asked: the idea in two lines; the new headlines; what you checked and at which sizes;
**what you did not check and what does not convince you yet**; missing pictures with their prompts; links that lead
nowhere; the path of the page and of 4 to 8 shots, each with what it shows.

A later message with changes: change what it names, keep the rest, check again only what moved.
