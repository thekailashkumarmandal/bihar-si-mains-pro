# Vibrant 3D Sidekick Characters Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Upgrade the 5 interactive 3D Three.js sidekicks (`Sprout`, `Spark`, `Fluffy`, `Blaze`, `Aqua`) in root `index.html` with saturated anime-toy colors, colored `BackSide` outlines, offline procedural `CanvasTexture` micro-details, expressive eyebrows/eyes, sculpted character accessories, and subtle live-wallpaper elemental ambiance.

**Architecture:** All changes stay inside the self-contained Three.js r128 sidekick section of root `index.html` (CSS lines ~297–450 and JS lines ~2174–3260). Task 1 builds reusable rendering helpers (shared 4-band toon gradient map, procedural `CanvasTexture` generators, colored outline helper, safe GPU disposal, crisp studio lighting). Task 2 upgrades `build3DSidekickRig()` across all 5 characters while preserving existing rig property names and adding `eyebrows`, `eyePupils`, `auraGroup`, and `secondaryMotion`. Task 3 upgrades `drawElementalParticle()`, adds subtle capped idle ambient motes, animates the new rig parts across every mode/mood, and verifies all 5 characters visually in both Light and Dark themes.

**Tech Stack:** Single-file HTML/CSS/Vanilla JS, Three.js `0.128.0` (already loaded via CDN), HTML5 2D Canvas (`CanvasTexture` + `#buddyTrailCanvas`).

**Spec:** [`docs/superpowers/specs/2026-12-27-vibrant-3d-sidekicks-design.md`](file:///home/antigravity/thekailashkumarmandal/bihar-si-mains-pro/docs/superpowers/specs/2026-12-27-vibrant-3d-sidekicks-design.md)

## Global Constraints
- Edit only root `index.html`; leave `.github/workflows/index.html`, `sw.js`, and `sets/` untouched.
- Stay strictly compatible with `three@0.128.0` CDN build (no post-r128 APIs like `outputColorSpace`, `CapsuleGeometry`, or `SRGBColorSpace`; use `THREE.sRGBEncoding` and `THREE.RGBAFormat`).
- Zero new external dependencies or image URLs (all textures generated offline via `<canvas>`).
- Preserve all roster IDs (`sprout`, `spark`, `fluffy`, `blaze`, `aqua`), `localStorage` key (`bihar_si_sidekick`), touch gestures (tap, double-tap morph swap, long-press hearts, 360° drag spin), quiz reaction hooks, and speech lines.
- Preserve existing returned rig fields from `build3DSidekickRig`: `{ root, bodyGroup, headGroup, leftEar, rightEar, leftArm, rightArm, tailGroup, eyelids, shadow, smile }` (only add optional fields).
- Keep ambient aura compact around the character anchor and cap idle particle counts so mobile FPS stays smooth and quiz cards stay unobstructed.

## Review Focus
1. Repeated character swaps (`swap3DCharacter()` called 10+ times) must dispose unique geometries/materials/per-rig textures without disposing the shared 4-band `TOON_GRADIENT_MAP` singleton.
2. Inverted-hull `BackSide` outlines must not swallow eyes, eyelids, mouth arcs, or z-fight with cheek discs or Blaze's plaster band.
3. Three.js r128 API compatibility: `THREE.NoToneMapping`, `THREE.RGBAFormat` `DataTexture`, `ExtrudeGeometry` bevels, and `TubeGeometry` with `CatmullRomCurve3` must run with zero console/WebGL errors.
4. Idle live-wallpaper particles on `#buddyTrailCanvas` must stay bounded in count and stay tightly anchored around the character on both desktop and mobile (`< 640px`).
5. Contrast in both Light and Dark themes: Blaze's pearl-ivory body must stay crisp against light backgrounds (via colored outline + peach shading), and dark accents/shadows must stay legible in dark mode.

---

### Task 1: Toon/Outline Helpers, Procedural Textures, Disposal & Punchy Lighting

**Files:**
- Modify: `index.html` (`SIDEKICK_ROSTER` / `initWebGLSidekick` / `swap3DCharacter` region around lines 2174–2288 and 2585–2628)

**Interfaces:**
- Produces:
  - `getToonGradientMap()` -> cached 4-band `THREE.DataTexture` (`THREE.RGBAFormat`, `NearestFilter`, never disposed by `dispose3DRig`)
  - `createCanvasTex(size, drawFn)` -> `THREE.CanvasTexture` with `encoding = THREE.sRGBEncoding` and `needsUpdate = true`
  - `makeBodyTexture(charId)` -> `THREE.CanvasTexture` (`256×256` character-specific gradient + mottling/fur/back stripes/spots)
  - `makeLeafTexture()` -> `THREE.CanvasTexture` (`128×128` emerald gradient with midrib & veins)
  - `makeFinTexture()` -> `THREE.CanvasTexture` (`128×128` gold-to-amber ribbed crest pattern)
  - `makeEyeIrisTexture(irisHex, rimHex, pupilScale)` -> `THREE.CanvasTexture` (`256×256` layered glossy anime eye with dark upper shade, vivid lower iris ring, deep pupil, crisp double catchlights)
  - `makeAuraRingTexture(innerRgba, outerRgba)` -> `THREE.CanvasTexture` (`256×256` soft radial halo + subtle pixel-crisp rune/ring detail)
  - `addToonOutline(mesh, colorHex, scaleFactor = 1.065)` -> outline `THREE.Mesh` sharing `mesh.geometry` with `THREE.BackSide` `MeshBasicMaterial` (marked `userData.isOutline = true`), attached as a child or sibling helper
  - `dispose3DRig(rig)` -> safely disposes unique geometries, materials, and non-shared textures under `rig.root` (`!tex.userData?.shared`)
  - `initWebGLSidekick()` -> switches `toneMapping` to `THREE.NoToneMapping`, `toneMappingExposure = 1.0`, crisp bright studio lighting (`HemisphereLight`, white `DirectionalLight` key, vibrant rim light, warm/cool fill)
  - `swap3DCharacter(charId)` -> calls `dispose3DRig(glRig)` before removing and building the new rig

- [ ] **Step 1: Verify current `index.html` script block parses cleanly via Node.js baseline check**

Run a quick inline-script syntax check extracting `<script>` bodies from `index.html` (saving no permanent files in repo) to record baseline pass before edits.
Expected: exit 0 (`SYNTAX_OK`).

- [ ] **Step 2: Add procedural texture helpers, toon gradient singleton, outline helper, and `dispose3DRig()` right before `build3DSidekickRig()` in `index.html`**

Exact details:
- Keep `SIDEKICK_ROSTER` IDs unchanged; optionally enrich `colors` array with vibrant matching hues for particle bursts (`sprout`, `spark`, `fluffy`, `blaze`, `aqua`).
- `getToonGradientMap()` creates a 4×1 `THREE.RGBAFormat` `DataTexture` with brightness bands `[118, 178, 228, 255]`, `minFilter = magFilter = THREE.NearestFilter`, `generateMipmaps = false`, `userData = { shared: true }`, cached in a module variable.
- `makeBodyTexture(charId)` draws vertical gradients + character surface markings on `256×256` canvas:
  - `sprout`: vibrant emerald-to-lime gradient with subtle darker leaf-mottled dots
  - `spark`: saturated canary-gold (`#ffe119` to `#ffbd00`) with warm amber shading and two curved dark-espresso back stripes painted cleanly at UV back seam
  - `fluffy`: rich russet-cinnamon (`#df6b1d` to `#a94414`) with soft cream-tipped directional fur strokes
  - `blaze`: bright pearl-ivory (`#ffffff` to `#ffe8dc`) with delicate warm peach lower tint so it pops against white UI cards
  - `aqua`: vivid cerulean-to-aqua (`#00c8f8` to `#0277bd`) with glossy cyan highlights and darker cobalt dorsal spots
- `makeEyeIrisTexture(irisHex, rimHex, pupilScale = 0.56)` draws sclera white, dark upper eyelash crescent shadow, vivid radial gradient iris + lower bright crescent bounce, deep pupil, and crisp twin catchlights (large upper-right oval + small lower-left dot) plus tiny star twinkle.
- `addToonOutline(mesh, outlineHex, thickness = 1.065)` shares `mesh.geometry` with a `THREE.MeshBasicMaterial({ color: outlineHex, side: THREE.BackSide })` scaled uniformly (or custom `[sx, sy, sz]` array for non-uniform shapes like ears/feet) and returns the outline mesh; never apply to sclera, eyelids, nostrils, or `TorusGeometry` smile arcs.
- `dispose3DRig(rig)` traverses `rig.root`, collects unique `geometry` and `material` instances into `Set`s, disposes each texture property (`map`, `emissiveMap`, `alphaMap`, `gradientMap`) only if `!tex.userData || !tex.userData.shared`, then disposes materials and geometries.

- [ ] **Step 3: Update `initWebGLSidekick()` lighting/tone-mapping and `swap3DCharacter()` disposal**

- Change `glRenderer.toneMapping = THREE.NoToneMapping;` and `glRenderer.toneMappingExposure = 1.0;`.
- Replace lighting rig with crisp, saturated studio lighting:
  - `HemisphereLight(0xffffff, 0x334155, 0.78)`
  - `DirectionalLight(0xffffff, 1.15)` at `(4.5, 8.5, 10)`
  - `DirectionalLight(0x93c5fd, 0.72)` rim light at `(-7, 4.5, -5.5)`
  - `PointLight(0xfde68a, 0.35, 20)` warm bounce at `(3, -2.5, 6)`
- In `swap3DCharacter(charId)`, call `dispose3DRig(glRig)` before `glScene.remove(glRig.root)`.

- [ ] **Step 4: Run Node.js syntax + disposal unit check**

Verify extracted JS from `index.html` parses cleanly and write a quick `node -e` test loading the helper functions with a minimal Three.js stub to confirm:
- Calling `dispose3DRig()` on a rig containing a shared `TOON_GRADIENT_MAP` and per-rig `CanvasTexture` disposes the per-rig texture/material/geometry exactly once and does NOT dispose the shared gradient map.
- Calling `swap3DCharacter()` 10 times disposes each previous rig.
Expected: exit 0 (`TASK1_OK`).

- [ ] **Step 5: Commit**

```bash
git add index.html
git commit -m "feat(sidekick): add toon shading helpers, procedural textures, outlines, and rig disposal"
```

---

### Task 2: Sculpted Rich Details for All 5 3D Characters

**Files:**
- Modify: `index.html` (`build3DSidekickRig()` lines ~2241–2583)

**Interfaces:**
- Consumes: `getToonGradientMap()`, `makeBodyTexture()`, `makeLeafTexture()`, `makeFinTexture()`, `makeEyeIrisTexture()`, `makeAuraRingTexture()`, `addToonOutline()` from Task 1.
- Produces: `build3DSidekickRig(charId)` returning:
  `{ root, bodyGroup, headGroup, leftEar, rightEar, leftArm, rightArm, tailGroup, eyelids, shadow, smile, eyebrows, pupils, auraGroup, accentParts }`
  - `eyebrows`: array of 2 `{ mesh, baseY, baseRotZ, side }` entries for mood tilting
  - `pupils`: array of 2 pupil/iris `Mesh` or `Group` entries for subtle cursor tracking
  - `auraGroup`: `{ group, ring, innerRing }` positioned under the feet (`y = -0.56`) for subtle rotating live-wallpaper glow
  - `accentParts`: `{ headCrest, scarfTail, cheekMeshes }` (nullable entries) for secondary spring/flutter motion

- [ ] **Step 1: Upgrade shared materials, palette tokens, outlines, eyes, eyebrows, paw pads, and ground aura in `build3DSidekickRig()`**

Exact per-character vibrant palettes & outline ink colors:
- `sprout`: `main: 0x38d22b`, `belly: 0xb7f763`, `accent: 0xe6681c`, `face: 0xdff982`, `cheek: 0xff4f7b`, `outline: 0x11361c`, `iris: '#15803d'`, `aura: '#4ade80'`
- `spark`: `main: 0xffda08`, `belly: 0xfff078`, `accent: 0x3b1e0e`, `face: 0xffda08`, `cheek: 0xff1e3c`, `outline: 0x2e170a`, `iris: '#78350f'`, `aura: '#fde047'`
- `fluffy`: `main: 0xd66a1f`, `belly: 0xfff3cf`, `accent: 0x4b1f09`, `face: 0xd66a1f`, `cheek: 0xff6289`, `outline: 0x2f1508`, `iris: '#5c2d0c'`, `aura: '#fb923c'`
- `blaze`: `main: 0xfffdfc`, `belly: 0xfff5ed`, `accent: 0xff4d00`, `face: 0xfffdfc`, `cheek: 0xff813a`, `outline: 0x3b1818`, `iris: '#ea580c'`, `aura: '#ff6b1a'`
- `aqua`: `main: 0x06b6f4`, `belly: 0x8be9ff`, `accent: 0xffd000`, `face: 0x06b6f4`, `cheek: 0x0284c7`, `outline: 0x0a2540`, `iris: '#f59e0b'`, `aura: '#38bdf8'`

Shared facial & anatomical upgrades:
- Use `MeshToonMaterial` with `getToonGradientMap()`, `makeBodyTexture(charId)`, and subtle emissive self-illumination (`0.10–0.16`) so colors stay vivid even on shadow side; keep `MeshPhysicalMaterial` clearcoat on Aqua's skin, glossy noses, and eye catchlights.
- Attach `addToonOutline()` to torso, head, ears, arms/paws, feet, tail parts, and major crests with thickness `1.055–1.08` (scaled tightly to avoid swallowing cheeks/eyes).
- Paint multi-layer glossy eyes on curved discs/spheres facing `+z` using `makeEyeIrisTexture(...)` with slight separate glossy pupil/highlight group pushed cleanly in front of sclera so no outline clips over them, plus thick rounded blinking eyelids matching `main` color.
- Add 2 expressive rounded eyebrows (`eyebrows`) floating cleanly just above the eyes (`z = 0.50–0.54`, no outline bleed) so emotions read instantly.
- Add cute cream/pink paw pads (main pad + 3 tiny toe beans) on feet bottoms/fronts so 360° spin reveals thoughtful detail from every angle.
- Add `auraGroup` containing a flat circular ground halo (`PlaneGeometry(2.15, 2.15)`) with `makeAuraRingTexture(...)` (`transparent: true`, `depthWrite: false`, `blending: THREE.AdditiveBlending` or soft normal alpha scaled cleanly for Light mode) plus a crisp thin tilted orbiting ring (`TorusGeometry`) that rotates subtly in idle.

- [ ] **Step 2: Build character-specific sculpted details & accessories inside `build3DSidekickRig()`**

- **Sprout:** Terracotta snout with twin dark nostril dots; woven leaf-collar band (`TorusGeometry` + tiny side leaf tag); twin curved sculpted sprout leaves using `makeLeafTexture()` with a darker midrib vein + tiny golden-yellow flower bud nestled at the twig base (`accentParts.headCrest`); chestnut toes + soft cream paw pads; curled vine-green tail with leaf tip.
- **Spark:** Flush curved back stripes baked into `makeBodyTexture('spark')` plus subtle curved shoulder/tail stripe bands sitting flush against torso (`z = -0.44` curvature, no chunky floating boxes); sharp angled paddle ears with crisp charcoal-brown dipped tips and tiny ear crease; luminous crimson cheek discs (higher emissive glow so they sparkle on electricity reactions); tiny black triangular nose + crisp `w`-shaped `TubeGeometry` smile (`CatmullRomCurve3`); sharp flat-beveled `ExtrudeGeometry` lightning-bolt tail with brown base segment and yellow upper bolt.
- **Fluffy:** Lush layered cream neck ruff (11 varied-scale overlapping tufts rotated outward for plush volume); pointed cream fox muzzle with sculpted cream cheek-fluff cones flanking both sides and a dark glossy button nose; wide diamond fox ears with espresso inner fur + cute cream ear-base fuzz tufts; multi-puff curved sweeping fox tail ending in a scalloped bright cream flame-tip; soft dark-espresso socked paws with pink toe beans.
- **Blaze:** Sleek athletic pearl-ivory torso with subtle peach shade; tall upright articulated rabbit ears with rose-pink interiors, slight forward bend, and vibrant flame-orange dipped tips; bright orange plaster band cleanly offset in front of nose bridge (`z = 0.57` to avoid outline/head z-fighting) + cute white buck tooth + pink triangle nose; vibrant crimson-orange sporty collar scarf with a fluttering double-ribbon knot tail (`accentParts.scarfTail`); long athletic bunny feet with fiery orange toe pads and tiny yellow heel flame spurs; fluffy cream cotton tail.
- **Aqua:** Glossy wet-clearcoat cerulean-to-turquoise torso with curved aqua/teal belly scale stripes; bold golden curved head fin crest with `makeFinTexture()` and sculpted fin-ray ridges (`accentParts.headCrest`); tiny pale-cyan side cheek fins; amber-gold ringed chameleon eyes; cute tightly curled spiral tail ending in a golden tip orb; subtle webbed-toe details on feet.

- [ ] **Step 3: Run Node.js contract test mocking `THREE` for all 5 character IDs**

Execute a `node` script that stubs minimal `THREE` classes (Group, Mesh, Geometries, Materials, DataTexture, CanvasTexture, Shape, ExtrudeGeometry, CatmullRomCurve3, TubeGeometry) and calls `build3DSidekickRig(id)` for every ID in `['sprout', 'spark', 'fluffy', 'blaze', 'aqua']`, asserting:
- All legacy keys (`root, bodyGroup, headGroup, leftEar, rightEar, leftArm, rightArm, tailGroup, eyelids, shadow, smile`) are defined.
- New keys (`eyebrows` length 2, `pupils` length 2, `auraGroup.group`, `auraGroup.ring`) are defined.
- Zero exceptions thrown and outline meshes exist on every character.
Expected: exit 0 (`TASK2_OK: 5/5 rigs`).

- [ ] **Step 4: Commit**

```bash
git add index.html
git commit -m "feat(sidekick): upgrade all 5 3D character rigs with sculpted details and outlines"
```

---

### Task 3: Live-Wallpaper Ambient Ambiance, Mood Expressions & Visual Browser QA

**Files:**
- Modify: `index.html` (`spawnBuddyParticles`, `drawElementalParticle`, `startBuddyLoop`, `SIDEKICK_ROSTER` around lines 2177–2183, 2630–3063)

**Interfaces:**
- Consumes: `glRig.eyebrows`, `glRig.pupils`, `glRig.auraGroup`, `glRig.accentParts` from Task 2.
- Produces: upgraded particle rendering (`leaf`, `electric`, `heart`, `fire`, `bubble`, `star`, `sad`) with gentle glow and crisp edges, capped ambient idle motes in `home` mode, mood-driven eyebrow/pupil/aura/accessory animations in `tick()`.

- [ ] **Step 1: Upgrade `drawElementalParticle()` and `spawnBuddyParticles()` for crisp live-wallpaper vibes**

- Add crisp rendered styles:
  - `leaf`: curved glowing emerald leaf with light center vein
  - `electric`: sharp neon-yellow jagged bolt with soft outer glow
  - `fire`: vibrant layered teardrop ember (red-orange outer halo + bright yellow core)
  - `bubble`: iridescent glossy aqua sphere with dual curved white reflections & cyan rim
  - `heart`: existing glossy pink/crimson heart (keep look intact)
  - `star`: crisp 4-point diamond sparkle (for Fluffy idle motes & celebrate bursts)
  - `sad`: gentle soft blue teardrop
- Add optional `isAmbient = false` flag on `spawnBuddyParticles()` that spawns smaller, slower, softly rising/orbiting motes tightly inside a ~44–62px radius (scaled smaller on mobile `< 640px`) around `home` so it feels like a living wallpaper without obscuring study content.
- Cap ambient particle array length (e.g., skip ambient spawns whenever `buddyParticles.length >= 28` on mobile or `>= 42` on desktop) so FPS stays solid.

- [ ] **Step 2: Animate `eyebrows`, `pupils`, `auraGroup`, and `accentParts` in `startBuddyLoop()`**

- Reset `eyebrows` to base position/rotation at start of each visible frame, then pose by mode/mood:
  - `home` / `idle`: relaxed happy slight arch + gentle cursor-following `pupils` offset
  - `love_home`: lifted sweet curved happy brows + pulsing warm halo
  - `react_home`: upbeat raised brows + energetic accessory bounce
  - `sad`: inner corners lifted upward (empathetic worried slant) + slightly dimmed halo
  - `think`: one brow raised curiously, one slightly lowered + subtle side eye glance
  - `fire` / `celebrate`: excited fierce-happy determined angled brows + vibrant pulsing aura ring + faster spin
- Rotate `glRig.auraGroup.ring.rotation.z` and pulse `auraGroup.innerRing` scale/opacity gently every frame.
- Add gentle secondary motion:
  - Sprout leaf crest bobs subtly (`accentParts.headCrest.rotation.z`)
  - Blaze scarf tail flutters (`accentParts.scarfTail.rotation.x` / `z`)
  - Aqua golden head fin subtly sways
  - Spark cheek glow emissive pulses slightly on `fire`/`react_home`/`home`
- Every ~380–520ms in `home` mode (while visible and under particle cap), spawn 1–2 subtle ambient motes matching the active character (`leaf`, `electric`, `star`, `fire`, `bubble`).

- [ ] **Step 3: Serve locally and run full visual verification via `browser` subagent**

- Start a daemonized local HTTP server in repo root (e.g., `python3 -m http.server 8765 --bind 127.0.0.1` with `IsDaemon: true`).
- Delegate to the `browser` subagent to open `http://127.0.0.1:8765/index.html`, verify zero console/WebGL errors, inspect the home screen corner sidekick in **Light mode** and **Dark mode**, cycle through all 5 characters (`Sprout`, `Spark`, `Fluffy`, `Blaze`, `Aqua`) via double-tap / swap helper, drag-rotate to inspect side/back details (stripes, tails, paw pads), trigger a reaction/heart pet state, and capture screenshots of each character + dark mode.
- Inspect every screenshot via the host-verified paths; if any outline swallows a feature, any z-fighting shows up, any color looks washed-out/invisible against Light or Dark cards, or any accessory floats awkwardly, fix it in `index.html` and re-verify in browser.
- Stop the daemon server cleanly after QA passes (via `manage_task` kill).

- [ ] **Step 4: Commit**

```bash
git add index.html
git commit -m "feat(sidekick): add live-wallpaper ambient aura, expressive brows, and particle polish"
```

- [ ] **Step 5: Final check of `git status` and `git diff --stat`**

Verify only `index.html` (plus committed spec & plan under `docs/superpowers/`) changed, `.github/workflows/index.html` is untouched, and no stray scratch files remain in the repo.
