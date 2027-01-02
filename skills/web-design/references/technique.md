# Pictures, motion, weight and rights

Checked on 31 December 2026. Browser support, terms and prices change: check again what a decision hangs on.

## Pictures

Model, price and general prompt rules are `create-image`'s. This is what a page adds.

- **The text's place first.** Decide where the headline sits, then write the empty zone as part of the scene, with its
  size: "the upper left 50% is calm, dark, almost empty sky". Place the subject the same way.
- **The real person's place stays empty**: a bank of pale mist, a bright opening, a plain wall where the cut-out will
  stand.
- **The phone picture is another picture**, not a crop: made with the approved wide one as reference, the upper 40 to
  45% plain, the subject in the lower half and away from the edges.
- **A family** shares one closing sentence, word for word (material, light, palette), and the approved picture as
  reference, with its role: "image 1 gives the material, the light and the colors". A close-up too is a new picture made
  this way, "same style and material" (four out of four at the first try): an enlarged detail is blurred.
- **Describe in positive words** what is there ("an empty room"). For a still picture a short closing exclusion of
  generic things (people, text, logo) is fine: "No people, no text" held in our takes with `nano_banana_pro`, though
  Google's guide advises positive words; not tried with Codex's tool. In a video prompt, never.
- **A hint named in the prompt comes out literal.** A ridge described as an animal's back, with a faint rhythm of scales,
  came back scaled and spiked. Describe the ordinary thing ("a chain of rounded peaks", "it is always rock") and get the
  hint from shape and arrangement, with an accepted picture as reference.
- **Recoloring a finished picture** worked at the first try as an edit: "image 1" for the composition ("pixel-identical,
  change only the colors and the paint"), "image 2" for palette and material. Every contour stayed (lay the two edge maps
  over each other), so masks and traced lines were still good. The size came back slightly different: scale it back.
- **After two misses, edit** the nearest take with one change instead of writing a third prompt.
- **A ground that must match the page's color** never quite does: a uniform ground asked by hex came back up to 8 levels
  off, and different in each corner. Cut the object out, or take the page's color from the picture and fade the edges.
- **Planes**: 2 to 4, cut with a real alpha channel along an edge the scene already has (a crest, a fold, a table). The
  front one covers where the portrait's photo is cut. What it hid must exist on the plane behind: ask for "the same scene
  without the front <thing>, everything else identical".
- **Cut-outs** follow the contour, never a circle or a gradient in its place. Look at hair and shoulders at 200% on the
  final ground. One uniform correction of light and color, to sit in the scene.

Skeletons, from the prompts whose pictures were used:

```
WIDE      [Medium, or type of shot] of [subject], [materials and colors]. It enters from the [side] and [one wide
          movement], [largest] in the [right third]. The upper left 50% is calm, almost empty [sky, wall, cloth].
          In the [center right] a wide area of [pale light] stays free. [One light source] from the [side], [2 or 3
          real textures]. No people, no text, no logo. Wide 16:9.
PHONE     Recompose the reference image as a tall vertical picture, identical style, palette, materials and light.
          The upper 45% is calm, empty [surface]. In the lower half [subject, position], away from the edges.
          No people, no text. Vertical 9:16.
EDIT      Edit the reference image. Keep the same [subject, pose, proportions, material, ground, light]. One change:
          [change]. Nothing else in the picture.
MATERIAL  Macro studio photograph of [material] filling the frame edge to edge, [colors], [one wide movement from … to
          …], one large smooth quiet area on the [left]. [Light]. No objects, no text. Wide 16:9.
```

## Which motion

| What it must do | Use |
|---|---|
| Be there, sharp | **Still.** The default, and the base under all the others |
| Drift, gain depth, draw a line, answer scroll or pointer | **Code over the still**: light, sharp text, stops cleanly |
| Water, smoke, cloth, hands, a mechanism, a camera that really moves | **Video**, 5 to 10 s |
| Let the visitor control time: an assembly, a before and after | **Scroll sequence**, loaded after the first paint |
| Show a thing from all its sides | **3D**, once a page |

Depth from a single photo (a depth map in a shader) holds for a shift of a few percent of the width; beyond that hair and
edges tear: use planes or video. Of the Depth Anything V2 models only Small may be used for clients (Apache-2.0).

## Planes and WebGL

- **CSS first**: `<img>` planes in one box, moved with `transform`. It works from a file and has its still version for
  free. WebGL only to bend a picture, run light over it, or move many pieces.
- **From `file://` WebGL cannot read external pictures.** Embed them as data URIs in a `.js` file
  (`window.TEX = {sky: 'data:image/webp;base64,…'}`), one per screen shape so that only one loads, with `defer`, after the
  still version is on screen. They weigh a third more. On a server use normal files.
- **The page starts still and turns live after the first drawn frame.** The class that hides the still version is set
  then, never in the head: a slow line would show the wrong scene for seconds, a missing file for good. On
  `webglcontextlost` (`preventDefault()`, stop the loop) remove it.
- **When the orientation changes, load the other shape**: the old canvas stretches or cuts the face.
- **Stop when nobody looks**: `IntersectionObserver` and `visibilitychange` end the loop, and it draws only when something
  changes. Move by elapsed time, not by frame: phones saving power run at 30 a second.
- `powerPreference: 'low-power'`, pixel ratio capped at 2, textures no larger than shown.
- CSS scroll-driven animations work in all current engines (Firefox since 159, October 2026); inside
  `@media not (prefers-reduced-motion)`, with the still version for older browsers.

## Video

Made with `create-video`. For a loop: the same picture as first and last frame, locked camera, a movement with no ending.
The commands ran on ffmpeg 9.1 with a test clip; the quality numbers are starting points.

```bash
# a loop when the model cannot close it: crossfades the last second into the first (8 s in, 7 s out; offset = length - 2)
ffmpeg -i in.mp4 -an -filter_complex "[0:v]fps=30,split[a][b];[a]trim=start=1,setpts=PTS-STARTPTS[m];[b]trim=end=1,setpts=PTS-STARTPTS[h];[m][h]xfade=transition=fade:duration=1:offset=6,format=yuv420p[v]" -map "[v]" -c:v libx264 -crf 18 loop.mp4
# for the page: H.264, AV1, first frame as poster
ffmpeg -i loop.mp4 -an -vf scale=1280:-2 -c:v libx264 -preset slow -crf 26 -pix_fmt yuv420p -movflags +faststart hero.mp4
ffmpeg -i loop.mp4 -an -vf scale=1280:-2 -c:v libsvtav1 -preset 5 -crf 35 -pix_fmt yuv420p -movflags +faststart hero.av1.mp4
ffmpeg -i hero.mp4 -frames:v 1 -update 1 -q:v 2 poster.jpg
# driven by scroll: a keyframe every 8 frames, or a sequence of pictures drawn on a canvas
ffmpeg -i in.mp4 -an -vf scale=-2:720 -c:v libx264 -preset slow -crf 24 -pix_fmt yuv420p -g 8 -keyint_min 8 -sc_threshold 0 -movflags +faststart scrub.mp4
ffmpeg -i in.mp4 -vf "fps=12,scale=1280:-2" -c:v libwebp -quality 75 frames/f_%04d.webp
```

- `<video muted loop playsinline poster>` with the AV1 source first. A script starts it when it is seen, and never under
  reduced motion. iPhones in Low Power Mode may not start it at all: the poster is a finished opening.
- The crossfade suits soft movement; on a clear subject it shows a ghost.
- Scrubbing: set `currentTime` in `requestAnimationFrame`, not in the scroll handler, and try it on a real iPhone. Do not
  keep all frames decoded: one at 1280×720 takes 3.7 MB of memory.
- Transparent video: avoid it, cut-out planes do the job. Safari needs HEVC with alpha listed before VP9.

## Budgets

Sourced:

- Largest element painted within 2.5 s and answers within 200 ms, for 75% of visits
  (https://web.dev/articles/lcp, https://web.dev/articles/inp). It must be a real `<img>` or poster, not a canvas.
- Whole page under 1,600 KiB (https://developer.chrome.com/docs/lighthouse/performance/total-byte-weight).
- Movement that starts alone and lasts over 5 s beside other content needs a pause control
  (https://www.w3.org/WAI/WCAG22/Understanding/pause-stop-hide).

Ours, no standard behind them:

- Opening, everything needed for its first complete look: 900 KB.
- Loop: 2 MB wide, 1 MB phone. Poster: 150 KB and 90 KB. Scroll sequence: 8 MB and 2.5 MB, after the first paint.

## Rights

Not legal advice; when money or health is at stake the client's lawyer decides.

- **Higgsfield** (terms of 16 December 2026, https://higgsfield.ai/terms-of-use-agreement): claims no ownership and allows
  commercial use, but does not promise that a picture is unique or cleared, may train on what you upload, and leaves the
  liability to the user. So no confidential material, and no promise of exclusivity to the client: in the US a picture made
  only by AI has no copyright. For client work switch off automatic publishing to Explore; free plans may add a watermark.
- **EU AI Act, article 50** (https://artificialintelligenceact.eu/article/50/), since 2 August 2026: whoever publishes a
  generated picture that would pass for a real person, place, object or event must say so, visibly, where it is first
  seen. Plainly painted or abstract pictures are outside it, in our reading.
- **Whatever the label**: no invented staff, customers, premises, results or reviews, and no product looking better than
  it is. A label does not cure a misleading picture.
- Do not remove watermarks or provenance marks. Keep model, prompt and date of every picture, in `pictures/`.
