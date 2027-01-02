# Hero patterns

Choose by what the visitor must believe in the first three seconds, not by what is in fashion. Give two directions of
the same project two different patterns.

| Pattern | Fits when | Fails when | How it is built | On the phone |
|---|---|---|---|---|
| **The thing as actor** | one physical product with character | the photo is weak; heavy 3D for a flat object | cut-out photo or short clip on a ground of its own color, huge | upright in the lower half, headline above |
| **Type as the image** | a sharp, true claim and few pictures | a vague slogan set large | one display face at poster size, one gesture on the letters | fewer words, not smaller ones |
| **The place or the craft, full screen** | the visit is the product: hotel, kitchen, workshop | stock footage, text on a busy part, tens of MB | real photo or a 5 to 10 s loop with a calm zone | its own vertical shot |
| **A field of real things** | catalogue, collection, portfolio | clutter, no focal point | many real photos placed by hand, one clearly larger | 3 to 5 things, one dominant |
| **A painted or built world** | a story to tell, no strong photos yet | the style has nothing to do with the offer | a generated or commissioned picture cut in 2 to 4 planes | a portrait picture with the same planes |
| **The person in the scene** | trust in one person decides | a smiling photo in a box beside the text | a real cut-out standing between two planes | whole face and name above the fold |
| **The action is the opening** | visitors come to do one thing: book, search, order | a form that never says why to stay | the working control on real data, set large, with one line of promise | the first step only, within reach |
| **An object to explore** | the visitor must see it from all sides | a loading screen, the message hidden in the toy | a still first, 3D on top once it is ready | the still, or one axis to drag |
| **A process told by scrolling** | steps, an assembly, a transformation | nothing to see before scrolling; the scroll feels stuck | a stage that stays in place, planes or a frame sequence | fewer steps, vertical |
| **Plain claim, proof, one action** | local services, B2B, urgent needs | nothing but copy to set it apart: the generic page | type, one real photo, the phone number or the free times | the action fixed at the bottom |

The last one is the honest baseline: if a richer idea does not beat it at saying what this is, use it and spend the
effort on the copy and the photo.

## What makes one remembered

- **Only this client could own it.** Put a competitor's logo on it: if it still works, it is generic.
- **The subject is the picture**: the real product, place, work, person, or art made for it. Not a gradient, not a
  floating dashboard, not stock smiles.
- **The type has a reason** that comes from the subject: how it was cut, painted, printed, engraved.
- **One movement with a job**, on one element. The rest holds still.
- **It still says what this is**, in plain words, in the first screen, without a preloader or a gate before it.
- **The first paint is already the design**: a finished picture, with movement added after.

Worth a look (awards of 2025 and 2026; read about, not measured by us): Floema, a catalogue as a field of small objects,
https://www.awwwards.com/floema-spaces-for-people-made-for-life.html ; Oryzo, a cork coaster launched like a great
product, https://lusion.co/projects/oryzo_ai/ ; Getty's Tracing Art, artworks on one curve and light on phones,
https://www.getty.edu/tracingart/ ; Aventura Dental Arts, a practice that looks like a fashion house,
https://www.awwwards.com/sites/aventura-dental-arts . An award says nothing about speed: some winners load 18 to 38 MB on
a phone.

## Three worked examples

From one real project, after a first round was refused. They show the method: an idea from the subject, a technique, a
still version. Do not reuse their objects or colors.

**1. A real portrait inside a painted scene** (the direction close to the client's old site)
- *Idea*: the old site had painted shapes as a background. They become a space, and the owner stands in it.
- *Technique*: one generated landscape with a bright empty area where the person goes. Three planes: far scene, portrait
  cut out of a real photo, front shape cut out of the same painting. The front plane covers the bust and the photo's cut
  edge, and rises over the person on scroll. The planes move a little, at different speeds.
- *Phone*: headline above, person in the bright area, name and action on the dark front plane.
- *Still*: the same planes stacked with CSS.
- *What did not work*: a frame drawn behind the portrait was decoration until it got a second job, turning into a real
  object of the premises further down. Photos of the rooms in perspective at its sides looked like any carousel and hid
  it: removed.

**2. A mountain chain that becomes a seated spine** (a subject about the body)
- *Idea*: ridges look like vertebrae. The landscape of the opening becomes a back in the second scene.
- *Technique*: about twenty peaks cut out of the painting, one per vertebra, placed along a curve that goes from lying to
  seated with the scroll. One drawn line continues where the painting ends. The topics stand on the body where they
  belong, as large words, without dots or connecting lines.
- *Still*: the seated figure saved as a finished picture, wide and portrait.
- *What did not work*: a spine drawn in SVG was an icon. A dark ground with an elegant thin serif and gold was the luxury
  page that always comes out: a sturdier typeface, and the accent never on text. The first painting showed a
  literal animal, because its prompt named the one it should only hint at (`technique.md` §Pictures).

**3. A ribbon behind and in front of the person**
- *Idea*: one material with three jobs: it wraps the person, it is the border between two grounds, it writes the first
  letter of the key words.
- *Technique*: a studio picture of the material on a ground of its own color, so that picture and page are one surface.
  The front stretch is cut out and laid over the portrait. In the later scenes it is a 3D strip with the light from the
  same side and the colors sampled from the picture.
- *Still*: frames rendered by the same code and saved; when the shape changes they must be rendered again.
- *What did not work*: a list with the ribbon along the margin was the page anybody would get, so the ribbon became the
  layout. The part that hides the photo's cut sleeve cannot move: it stays still while the rest does. A drawn material
  beside a photographed one is the real risk: compare them side by side, and redo the scene if it looks fake.
