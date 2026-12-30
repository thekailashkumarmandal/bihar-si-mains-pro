# Bihar SI Mains Pro — iPadOS Smoothness & Proactive QA Rules

Target device: **iPad (Safari / WebKit / Home Screen PWA)**. Optimize for locked silky-smooth motion and zero layout jitter over desktop/mobile tricks.

## 1. Animation & WebKit Performance Invariants
- **GPU-only motion:** Animate `transform` (`translate3d` / `scale3d`) and `opacity` only. Never use `transition-all`, `animate-pulse`, `animate-ping`, or per-card `background-color` / `border-color` transitions on bulk card selectors (`main .bg-white`, `.dark main .dark\:bg-slate-900`).
- **No forced synchronous reflows:** Never use `void el.offsetWidth;` (use `requestAnimationFrame` / double-`rAF` when resetting transitions), and never call `getBoundingClientRect()` inside `requestAnimationFrame` loops (use `ResizeObserver` / `resize` handlers).
- **Contain continuous & offscreen work:**
  - Wrap tickers/radars/marquee SVGs in `contain: layout paint` + `isolation: isolate` with `will-change: transform` and `backface-visibility: hidden`.
  - Apply `content-visibility: auto` (`.perf-card` / `.ca-note-card`) to long lists (CA notes, Archive folders, Saved/Mistake cards).
  - Never stack `backdrop-filter` / `backdrop-blur` pills over live animated SVG/canvas, and only apply modal blur when `#modalOverlay.modal-open` is active.
- **Lazy heavy content & audio:** Use `preload="none"` on `<audio>` and lazily render collapsible lists (like the 38-turn script) on first open.
- **Keep modals & widgets responsive:** Update pickers (e.g., Theme Studio) in-place instead of rebuilding full modal DOM + re-rendering background views on every tap. Run `lucide.createIcons()` *before* starting view-slide animations.
- **Defer `localStorage` writes:** Always debounce/delay `saveState()` / session saves *past* active transition durations so JSON serialization never stalls a frame.

## 2. Explanation & Quiz Smoothness
- **Open:** Keep zero-reflow pure opacity reveal (`.quiz-exp-panel.open`) with explicit locked `font-size` (`15px` desktop/iPad, `14.5px` small) and `-webkit-text-size-adjust: 100%` — no `scale()`, no faux-bold `800`, no height jump.
- **Close (`Clear Option`):** Use smooth frozen-text height collapse (`.is-closing` with `minHeight` lock + double-`rAF` to `0px`), defer session save (`300ms`), and always clean up inline styles in `cancelQuizExpAnim()` so rapid re-select mid-close never gets stuck.

## 3. Standing App Rules
- Do **not** push to `origin/main` unless the user explicitly asks (`Push`).
- Keep `ncert_ref` full & detailed in `scripts/generate_daily_set.py`; keep weekly NCERT section bank generation permanently disabled and CA MCQs generation disabled.
- Keep `sw.js` audio bypass (`isAudioRequest`) so `.mp3` streams online without filling iPad storage.
- Do not change the Study Sidekick position/sizing unless the user asks.

## 4. Proactive Full-App QA Before Reporting Back
Before telling the user any UI change is done, proactively audit **all** impacted surfaces (not just the single changed button) in a live iPad Landscape (`1024×768`) browser check:
- Switch across **Home, NCERT, CA, Saved, Stats** + **Theme Studio** (confirm smooth in-place updates, zero clipping, zero console JS errors).
- In **Quiz** (Practice & Exam), test option select, `Clear Option` close, rapid mid-close re-select, `Next/Prev`, and `Grid`.
- Check for leftover `transition-all`, `void ...offsetWidth`, `animate-pulse`, `animate-ping`, or stacked `backdrop-blur` in `index.html`.
- Fix any rough edges found in the **same turn** so the user doesn't have to hunt for bugs manually.
