# Bihar SI Mains Pro — iPadOS Smoothness & Proactive QA Rules

Target device: **iPad (Safari / WebKit / Home Screen PWA)**. Optimize for locked silky-smooth motion and zero layout jitter over desktop/mobile tricks.

## 1. Animation & WebKit Performance Invariants
- **GPU-only motion:** Animate `transform` (`translate3d` / `scale3d`) and `opacity` only. Never use `transition-all`, `animate-pulse`, `animate-ping`, or per-card `background-color` / `border-color` transitions on bulk card selectors (`main .bg-white`, `.dark main .dark\:bg-slate-900`).
- **No forced synchronous reflows:** Never use `void el.offsetWidth;` (use `requestAnimationFrame` / double-`rAF` when resetting transitions), and never call `getBoundingClientRect()` inside `requestAnimationFrame` loops (use `ResizeObserver` / `resize` handlers).
- **Contain continuous & offscreen work:**
  - Wrap tickers/radars/marquee SVGs in `contain: layout paint` + `isolation: isolate`; use explicit SVG `transform-origin: 40px 40px` (avoid `transform-box: fill-box` inside sliding ancestors on Safari) and delay continuous animations (`0.24s`) until after tab slides finish.
  - Apply `content-visibility: auto` (`.perf-card`) only to long lists (Archive folders, Saved/Mistake cards, and `All Saved Notes` CA lists > 15 items) — never on the 10 daily `.ca-note-card` items (prevents mid-slide height pop).
  - Keep `.view-slide-next/prev` lightweight (no full-page `will-change` bitmap allocation on tall tabs); cache `:root` theme CSS writes via `lastThemeCssKey`; reset `window.scrollTo(0, 0)` *before* rendering a new tab.
  - Never stack `backdrop-filter` / `backdrop-blur` pills over live animated SVG/canvas, and only apply modal blur when `#modalOverlay.modal-open` is active.
- **Lazy heavy content & audio:** Use `preload="none"` on `<audio>` and lazily render collapsible lists (like the 38-turn script) on first open.
- **In-place updates (zero blink):** Update pickers (Theme Studio) and NCERT subject/filter controls (`syncNcertUIInPlace()`) in-place instead of calling `renderApp()` and rebuilding DOM. Keep `stagger-card` cascading entrance on initial NCERT tab open. Run `lucide.createIcons()` *before* starting view-slide animations.
- **Defer `localStorage` writes:** Always debounce/delay `saveState()` / session saves *past* active transition durations so JSON serialization never stalls a frame.

## 2. Explanation, Quiz & 3D Buddy Smoothness
- **Open:** Keep zero-reflow GPU opacity + `6px` rise reveal (`.quiz-exp-panel.open`) with explicit locked `font-size` (`15px` desktop/iPad, `14.5px` small) and `-webkit-text-size-adjust: 100%` — no `scale()`, no faux-bold `800`, no height jump.
- **Close (`Clear Option`):** Use two-stage snap-free collapse (`110ms` GPU fade-up with `minHeight` lock → `120ms` `expSwapTimer` drops heavy pill DOM → `280ms` empty-shell `height` glide to `0px` with `contain: layout paint style;`, never `contain: strict`). Defer session save (`360ms`), and always clean up both timers + inline styles in `cancelQuizExpAnim()` so rapid re-select mid-close never gets stuck.
- **3D Buddy reactions:**
  - Do not change the Study Sidekick position/sizing unless the user asks.
  - Keep Practice Mode popup instant (next-frame `requestAnimationFrame` with `0.36s` spring bounce + pre-warmed rigs via `prewarmNextQuizBuddyRig()` — no `320ms` delay).
  - Keep cute emotion chirps (`playSoftSound`) and offline `SpeechSynthesis` lines (`speakBuddyCuteReaction`, invoked synchronously inside user click gesture for iPadOS Safari, `BUDDY_VOICE_PROFILES` pitch/rate per character), gated by `state.soundMuted`.
  - Smoothly exit the buddy (`dismissQuizBuddySmoothly()` preserving current scale, resetting `bodyGroup.scale`) on `Clear Option` and call `stopBuddyVoice()` on `Clear`, `Next/Prev`, `Exit`, and `Mute`.

## 3. Standing App Rules
- Do **not** push to `origin/main` unless the user explicitly asks (`Push`).
- Keep `ncert_ref` full & detailed in `scripts/generate_daily_set.py`; keep weekly NCERT section bank generation permanently disabled and CA MCQs generation disabled.
- Keep `sw.js` audio bypass (`isAudioRequest`) so `.mp3` streams online without filling iPad storage.

## 4. Proactive Full-App QA Before Reporting Back
Before telling the user any UI change is done, proactively audit **all** impacted surfaces (not just the single changed button) in a live iPad Landscape (`1024×768`) browser check:
- Switch across **Home, NCERT, CA, Saved, Stats** + **Theme Studio** (confirm smooth in-place updates, zero clipping, zero console JS errors).
- In **Quiz** (Practice & Exam), test instant buddy popup, `Clear Option` two-stage close + smooth buddy exit, rapid mid-close re-select, `#soundToggle` mute/unmute, `Next/Prev`, and `Grid`.
- Check for leftover `transition-all`, `void ...offsetWidth`, `animate-pulse`, `animate-ping`, `contain: strict`, or stacked `backdrop-blur` in `index.html`.
- Fix any rough edges found in the **same turn** so the user doesn't have to hunt for bugs manually.
