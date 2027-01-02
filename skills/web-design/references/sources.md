# Where to look, where to take code

Read on 31 December 2026. Limits and licences change: open the licence page before using anything in client work.

## Looking

Text is not a reference: open the picture (the MCP's result, an image address from the page, or one headless shot of the
site itself). One page at a time, no bulk download, nothing of theirs saved in the project but the link. A bot wall, a
403 or 429, or a login: skip the source, never work around it.

| Source | Address | How an agent reads it |
|---|---|---|
| One Page Love | https://onepagelove.com/section/hero , https://onepagelove.com/section/cta-hero | plain fetch, or its MCP |
| Hero Gallery | https://hero.gallery/ | plain fetch of an item's page; the home weighs 9 MB |
| Landingfolio | https://www.landingfolio.com/inspiration/hero (also `/food`, `/book`) | plain fetch |
| Supahero | https://supahero.io/ (items under `/hero/<slug>`) | plain fetch |
| Awwwards | https://www.awwwards.com/websites/sites_of_the_month/ | plain fetch; no hero filter |
| Minimal Gallery, Httpster | https://minimal.gallery/ , https://httpster.net/ | plain fetch; by trade, by style |
| Typewolf, Fonts In Use | https://www.typewolf.com/ , https://fontsinuse.com/in/2/formats/3/web | plain fetch, never `/search`; for typefaces |
| Codrops | https://tympanus.net/codrops/demos/ | WebFetch; for techniques |

- **One Page Love's MCP** is optional: no account or key while in beta. `search_inspiration` returns screenshots and the
  hero's words, `search_sections` wants a section type (`cta-hero`). Propose it, and add it only on the user's yes; it
  works from the next session: `claude mcp add --transport http onepagelove https://api.onepagelove.com/mcp`
- **Only if the account is already connected**: SiteInspire (https://siteinspire.com/mcp), Mobbin (its MCP only, the terms
  forbid scraping), Refero (paid).
- **Skip**: Land-book and Lapa Ninja (403 to every fetch), recent.design, once Godly (blocks Claude's crawlers).

## Taking code

Cheapest first: CSS and SVG by hand, then a small library, then a component.

| Source | Licence for client work | Notes |
|---|---|---|
| Lenis | MIT | 7 KB; smooth scroll, rarely needed |
| GSAP and ScrollTrigger | own free licence, https://gsap.com/standard-license ; not for no-code animation builders | 46 KB; in a project that uses it, its own skills: https://github.com/greensock/gsap-skills |
| Motion | MIT | 72 KB before tree-shaking |
| three.js | MIT; example models and textures may belong to others | about 200 KB; skills: https://github.com/CloudAI-X/threejs-skills |
| Paper Shaders | Apache-2.0 from version 0.0.77 | 66 KB; pin the version |
| Codrops demos | MIT unless the demo says otherwise, https://tympanus.net/codrops/licensing/ | one repo per demo; a technique to learn, not production code |
| shadcn/ui, Magic UI (free) | MIT | React and Tailwind; restyle them, or the site looks like all the others |
| React Bits | MIT with Commons Clause: fine inside a site, not in a kit you sell | React; many WebGL backgrounds |
| 21st.dev | each component has its own: read its page | search is free, 2 unlocks a day; good to look at, not a library |

Weights are gzipped. Install a third-party skill only on the user's yes, from the exact repository, after reading its
scripts: false copies of popular ones reached skills.sh in December 2026
(https://vercel.com/kb/bulletin/security-bulletin-malicious-agent-skills-listed-on-skills-sh).

## Pictures, video, fonts

- **Photos and clips**, free for commercial use: https://unsplash.com/license , https://www.pexels.com/license/ ,
  https://pixabay.com/service/license-summary/ , https://coverr.co/license . For places, materials and light; stock people
  never as the client's staff or customers.
- **Fonts** under the Open Font License, free to self-host: https://www.collletttivo.it/licensing ,
  https://www.theleagueofmoveabletype.com/ , and on https://uncut.wtf/ the families whose own file says so. On Fontshare
  only the ones marked `sil_ofl`: the others carry a licence with limits on passing files on. Copy the licence next to the
  font.

## Traps

1. **Aceternity**: no clear licence for the free components, and terms that forbid copying. Not for clients.
2. **Magic UI Pro**: may not be handed to a third party, the client included, without a written yes.
3. **Shadertoy**: non-commercial unless the shader says otherwise.
4. **Unicorn Studio** below the Legend plan: not for commercial use. **Spline and Rive** free exports show their brand.
5. **Mixkit**: only clips under https://mixkit.co/license/modal/videoFree/ ; the "Restricted" ones are personal use.
6. **LottieFiles** free files: the animation must stay under the same terms.
7. **Codrops "design freebies"** are not the demos: no redistribution, not even edited.
8. **Galleries**: neither the screenshots nor the sites in them are material to use.

For everything taken, write its address and licence in a `CREDITS.md` in the project.

## Not verified

- The licence pages of Shadertoy, Fontshare and Rive could not be opened: read in search results or on other sites.
- Unsplash, Pexels, Pixabay and Codrops were read through a tool that summarises: check the exact words before relying on
  a detail.
- How 21st.dev's "link back" rule applies to a client's site is unclear.
