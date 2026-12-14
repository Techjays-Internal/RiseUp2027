---

name: svg-post-design
description: Rules and layout recipe for a 1080x1080 Instagram post image drawn as safe, self-contained SVG.
allowed-tools: save_svg
---

# Designing a post image in SVG

## Hard rules (the save tool rejects anything else)

- Root element: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 1080" width="1080" height="1080">`.
- Allowed: `rect`, `circle`, `ellipse`, `line`, `polyline`, `polygon`, `path`, `g`, `text`, `tspan`,
  `defs`, `linearGradient`, `radialGradient`, `stop`, `clipPath`, `pattern`.
- Not allowed: `<script>`, `<image>`, `<foreignObject>`, event attributes (`onclick`…), external links,
  `@import`, DOCTYPE or entities. Internal references like `fill="url(#bg)"` are fine.
- Fonts: use generic families only: `font-family="Georgia, serif"` or `"Helvetica, Arial, sans-serif"`.
- Keep the file under 60,000 characters.

## Layout recipe

1. **Background:** one full-size `rect`, solid or a soft two-stop gradient.
2. **Safe area:** keep all text inside x 90–990, y 90–990.
3. **Headline:** 1–2 short lines, 72–110 px, bold, high contrast with the background.
   Wrap long text manually with `<tspan x="…" dy="…">`; SVG does not wrap.
4. **Illustration:** simple flat shapes for the product (a cup, a loaf, a bowl): 3–8 shapes, no fine detail.
5. **Footer:** business name (and city if useful) at 36–44 px near the bottom.

## Style

- 2–3 colours plus white or near-black. Warm, friendly palettes suit food and retail.
- Contrast: light text on dark backgrounds or dark text on light ones; never mid-tone on mid-tone.
- No prices, dates or offers on the image unless they are in the brief.
- Text on the image must match the caption's facts exactly.
