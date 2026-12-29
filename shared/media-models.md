# Which model, and how to ask it

For `create-image` and `create-video`. Checked on 29 December 2026; models and discounts change every few weeks, so
the credits of a take always come from `media.py quote`, never from here. When this file is more than two months old,
or a model is missing from `media.py prices`, check the current leaderboards before trusting the picks.

## Picks

One video model covers most needs. The others are exceptions, each with its reason.

| Need | Model | Credits (29/12) |
|---|---|---|
| Any picture, first try and often the final one | Codex's image tool | none |
| Photo or edit that needs an exact ratio, 2K, or runs where Codex may not work | `nano_banana_3`, `resolution` 2k | 0.75 |
| Set of flat illustrations, icons, cut-outs | `gpt_image_2_6` | 0.75 |
| Same person or room across several pictures | `nano_banana_3` with the first picture as reference; `nano_banana_pro` if the face drifts | 0.75; 2 |
| Quick tries where Codex may not work | `gpt_image_2_5`: top of the public blind tests, not tried in our takes yet | 0.25 |
| Storyboard in motion, small loop, animated icon | Codex's image tool with `--gif` | none |
| **Video: people, action, gags, speech (Italian too)** | `kling_4_5_preview`, draft then final | 1 a second draft, 2.5 a second final |
| Many short silent clips, one simple movement between two known frames | `seedance_2_0_mini`, 720p | 1 a second |
| Speech that must follow a given voice file, or many references | `seedance_2_6_flash`; `seedance_2_5` 480p if it fails | 1.5 a second at 720p; 3 |
| Copying the movement of another video | `happy_wan` | 2 a second at 720p |
| Big fast body movement that Kling 4.5 deforms | `kling4_0` | 2.5 a second at 720p |
| Sound effect, 5 s | `mirelo_text_to_sfx_2`; `num_variants` 4 only for a sound that carries the scene | 2.4; 9.5 |
| Voice line | `seed_audio_1_5`, or `text2speech_v2` for a chosen voice | 0.2-0.4 |
| Music bed | `sonilo_music` for the draft, `elevenlabs_music_v2_5` if it is the subject | 2; 4.4 for 30 s |

**Kling's 1 and 2.5 are a launch discount until 3 January 2027; the list price is 2 and 7.75.** After that day quote a
1080p take of `wan3_0` and `seedance_2_6_flash` (3 a second on 29/12) next to Kling's final, and draft on the one that
will make the final.

Do not reach for full Seedance 2.5 or 2.6 at 1080p (16 a second): several times Kling's final for no advantage seen in
our takes. Seedance's final from a draft costs as much as a new 1080p take; if a Seedance draft is the one, the pro
upscale is about 2 a second.

## Draft, then final

- Kling: `draft: true` makes a 480p take. The final is a take whose only parameter is `draft_job_id`: same movement,
  frame by frame (measured: similarity 0.99 on a 3 s take), real extra detail, about a minute. Any other parameter
  is refused. Finish it within a week: old drafts expire.
- A new take at full quality is a new movement: what the user liked in the draft is gone. Finish the draft instead.
- Never judge a model by a cheaper one's draft: a test on one model says nothing about another.
- At a small size (a slide's corner, a thumbnail) the 480p draft may already be the final. Look at it at its real size.

## Prompts

Say what happens, in order, in positive words.

- **Never write what must not happen**: models draw the words. "He never looks down" made him look down; "eyes on the
  friends in the room, chin up" worked.
- **Time the beats**: "0 to 2 seconds: … 2 to 5 seconds: …". One action per beat, one more second than feels needed.
- **One camera behaviour.** Still: "Locked-off camera on a tripod, the framing never changes, the whole door stays
  visible." A "fixed camera with a slight push-in" cropped the key object.
- **Count things**: "exactly five steps", "two people".
- **Starting from a picture**, the prompt says only the movement: the picture already says the rest.
- **Several shots**: one continuity paragraph (hair, clothes, props, light, room) pasted word for word in each. Make
  the "after" picture by editing the "before".
- **Edits**: "Edit this exact image. Keep the camera, the framing, … pixel-identical. Change only …".
- **References**: name what each one is for ("image 1 is the room, image 2 is the person").
- **Text, logos, app screens**: never generated. Put the real ones on in the edit. For a phone in a hand, ask for a flat
  pure green screen with four visible corners and replace it.
- **Tone**: say how big the reaction is ("a small clumsy slip, he laughs it off"), or it comes out dramatic.

## Sound

- Video models add sound unless told not to; Kling 4.5 has no switch. For a silent clip strip it: `ffmpeg -i in.mp4
  -c copy -an out.mp4`.
- Keep the clip's own sound when it is speech or one simple shot. Otherwise voice, music and effects are separate files,
  so each can be changed alone.
- Effects: "Close microphone, completely dry, starts immediately." `media.py run` prints when the sound starts: cut the
  silence before it.
- Music models take no reference recording, and ignore "no fade-out": cut on the bar and cross-fade.
- The assistant cannot hear. Ask the user one precise question ("is the click at 0:03 too loud?").
- Music that will be published: read the licence of the plan and the model before generating.
