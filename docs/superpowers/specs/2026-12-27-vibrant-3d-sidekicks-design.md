# Vibrant 3D Sidekick Characters Upgrade — Design

**Date:** 2026-12-27  
**Target File:** `index.html` (root; `.github/workflows/index.html` is an outdated copy and left untouched)  
**Size:** Small change (self-contained upgrade to the existing Three.js r128 sidekick engine)

## Intent & Why
The app's 5 interactive 3D study companions (`Sprout`, `Spark`, `Fluffy`, `Blaze`, `Aqua`) currently render with flat solid-color primitives, slightly muted `ACESFilmicToneMapping` colors, and no ambient aura. The goal is to elevate them into crisp, highly detailed, vibrantly colored 3D figurines with subtle "live wallpaper" elemental presence—without sacrificing smooth 360° touch rotation or existing reactions.

## Goals
- Replace flat solid fills with vibrant, non-washed-out anime/toy colors and a crisp colored inverted-hull outline (`BackSide`) per character.
- Add offline-ready procedural `CanvasTexture` micro-details (fur/leaf/skin gradients, leaf veins, spot markings, painted multi-layer iris eyes with catchlights).
- Upgrade sculpted 3D silhouettes and character-specific accessories (proper wrapped back stripes and `ExtrudeGeometry` lightning tail on Spark, plush neck ruff & muzzle tufts on Fluffy, veined leaf crest + flower bud + leaf band on Sprout, sporty scarf tail & flame-padded feet on Blaze, ribbed golden fin & spiral tail on Aqua, plus toe beans/paw pads and expressive eyebrows).
- Add subtle live-wallpaper elemental ambiance in `home` mode: a soft glowing ground halo ring and gentle rising/orbiting elemental particles (`leaf`, `electric`, `heart`/`star`, `fire` ember, `bubble`).
- Add GPU resource disposal when swapping characters so repeated morph swaps do not leak geometries, materials, or textures.

## Non-Goals
- No voxel/blocky rebuild or 2D pixel sprite replacement (user selected **Option 1: Rich Vibrant 3D**).
- No changes to quiz logic, sidekick roster IDs, `localStorage` key (`bihar_si_sidekick`), touch gestures (tap, double-tap morph swap, long-press hearts, 360° drag spin), or speech lines.
- No new external dependencies, CDN image files, or changes to `sw.js` / `sets/`.

## Anti-Goals
- Do not block or obscure quiz cards, header controls, or mobile viewports (keep ambient aura tight around the character anchor).
- Do not regress mobile FPS (cap idle ambient particle rate, keep geometry segment counts modest, dispose replaced rigs cleanly).
- Do not rely on washed-out lighting/tone-mapping that flattens saturation in either Light or Dark mode.

## Constraints
- Must stay compatible with the already-loaded `three@0.128.0` CDN build (`THREE.sRGBEncoding`, `CanvasTexture`, `MeshToonMaterial` / `MeshStandardMaterial` / `MeshPhysicalMaterial`, `ExtrudeGeometry`, `TubeGeometry`, `CatmullRomCurve3`).
- Single-file HTML/CSS/JS architecture inside `index.html`.
- Works cleanly offline once cached via the existing service worker.

## Approaches Considered
1. **Rich Vibrant 3D (Selected):** Upgrade the existing Three.js engine with saturated palettes, colored `BackSide` outlines, procedural `CanvasTexture` details, sculpted accessories, expressive eyebrows/eyes, and subtle elemental aura particles. Keeps smooth 360° rotation and all existing animations while making a dramatic visual leap.
2. **Blocky Voxel / 3D Pixel Art:** Rebuild all 5 rigs from cubes. Gives retro pixel nostalgia but loses sculpted curves and expressive glossy faces.
3. **2D Animated Pixel Sprites:** Replace WebGL with sprite sheets. Authentic GameBoy/DS wallpaper feel but removes the existing 360° touch orbit rotation.

## Decided Approach & Key Calls (Mine — Reviewable)
- **Tone mapping & lighting (my call):** Switch renderer tone mapping from `ACESFilmicToneMapping` to `NoToneMapping` with balanced bright studio lighting (crisp white key light, tinted cool/warm rim, soft hemisphere fill) and a slight emissive tint so colors stay punchy like Pokémon vinyl toys in both light and dark UI themes.
- **Material & outline style (my call):** Use a custom 4-band crisp `DataTexture` gradient map on `MeshToonMaterial` (hybrid with glossy `MeshPhysicalMaterial` for eyes, noses, Aqua's wet sheen) paired with slightly scaled colored `BackSide` outline shells (deep forest/espresso/wine/navy per character instead of harsh pure black).
- **Character details (my call):**
  - **Sprout:** Emerald/lime mottled body, veined twin sprout leaves + golden bud, warm amber snout with nostrils, leaf-collar band, chestnut paws with cream pads, gentle leaf motes.
  - **Spark:** Saturated canary-gold body with curved flush back stripes (via `CanvasTexture` + flush shells), sharp angled paddle ears with dark-espresso tips, glowing crimson cheek discs, black nose + `w` smile, beveled `ExtrudeGeometry` lightning tail with brown base, crackling mini sparks.
  - **Fluffy:** Cinnamon-russet painted fur gradient, layered plush cream neck ruff, pointed cream muzzle + glossy nose + cheek tufts, diamond ears with espresso inner fur + cream fuzz, curved multi-puff cream-tipped tail, warm drifting sparkles.
  - **Blaze:** Crisp ivory coat with subtle peach shading, tall flame-tipped rabbit ears with rose interiors, cheek plaster band + buck tooth, crimson-orange neck scarf with trailing knot, flame-soled bunny feet, rising embers.
  - **Aqua:** Glossy cerulean-to-turquoise gradient skin with darker back spots, ribbed golden head fin, teal belly stripes, curled spiral tail with gold tip, amber-ringed eyes, rising iridescent bubbles.
- **Mood eyebrows & aura (my call):** Add `eyebrows`, `eyeGroups`/`pupils`, and a soft rotating `auraRing` to the rig return object; animate brows for `happy`, `sad`, `think`, `fire`, `celebrate`, and `love_home`. Keep ambient `home` particles subtle (capped small count on `buddyTrailCanvas` so mobile stays smooth).
- **Verification (my call):** Serve locally, open in the browser subagent to visually inspect Light & Dark themes and cycle through all 5 characters (plus drag/tap/mood states), checking console for zero WebGL/JS errors.

## Left to Builder
- Exact procedural texture resolutions (e.g. `256×256`–`512×512`) and outline hull thicknesses tuned visually in-browser.
- Exact particle spawn cadence and aura opacity for clean readability against both light and dark backgrounds.
- Geometry/material cleanup helper inside `swap3DCharacter()`.
