# Humanized Study-Group Audio Quiz (Ananya & Aarav) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the slow, robotic Doordarshan-style `Meera & Aarav` `edge-tts` podcast with a natural, high-effort **Ananya & Aarav** student study-group discussion & active-recall quiz — script written by **`gemini-helium`** (`thinking_level="high"`), voiced by **`gemini-3.8-flash-tts`** (`v1beta` multi-speaker), with resilient fallback and studio `ffmpeg` mastering.

**Architecture:** `scripts/generate_daily_set.py` keeps the existing `gemini-helium` high-thinking JSON generator (adding an optional `temperature` param for livelier dialogue), rewrites `PODCAST_SYSTEM_INSTRUCTION` into a rapid peer-quizzing Hinglish study-group prompt (`Ananya & Aarav`), adds modular turn-normalization / chunking / Gemini 3.8 TTS / `edge-tts` fallback / `ffmpeg` mastering helpers, and updates `index.html`, `.github/workflows/daily_5pm_set.yml`, and `requirements.txt`.

**Tech Stack:** Python 3.11+, `google-genai >= 2.25.0` (`v1beta` Interactions API for TTS, `models.generate_content` for `gemini-helium`), `edge-tts` (fallback), `ffmpeg`, single-file HTML/JS (`index.html`).

**Spec:** [`docs/superpowers/specs/2026-12-28-humanized-study-group-audio-design.md`](file:///home/antigravity/thekailashkumarmandal/bihar-si-mains-pro/docs/superpowers/specs/2026-12-28-humanized-study-group-audio-design.md)

## Global Constraints
- Edit only `scripts/generate_daily_set.py`, `index.html`, `.github/workflows/daily_5pm_set.yml`, and `requirements.txt` (leave `.github/workflows/generate_daily_set.py`, `.github/workflows/index.html`, and historical `sets/2026-12-24..28` files untouched).
- Female host name is **`Ananya`** (`HOST_FEMALE = "Ananya"`), male host name is **`Aarav`** (`HOST_MALE = "Aarav"`).
- Script model is **`gemini-helium`** with **`thinking_level="high"`**; NEVER pass `thinking_config` to TTS models.
- Gemini 3.8 TTS requires **`google-genai >= 2.25.0`** and explicit **`http_options={"api_version": "v1beta"}`** on the TTS client.
- Keep `sets/latest_ca_podcast.mp3` and `sets/YYYY-MM-DD/ca_podcast.mp3` filenames unchanged.
- Never leak `<laugh>`, `<short pause>`, `<breath>`, etc. into readable UI transcript bubbles in `index.html`.
- Mastered output format: `24kHz`, mono, `80k` MP3 via `ffmpeg` (`highpass=f=70,acompressor=threshold=-20dB:ratio=2.2:attack=15:release=180,loudnorm=I=-16:TP=-1.5:LRA=9`).

## Review Focus
1. **Stray vocal tags in UI:** Gemini scripts may occasionally include `<laugh>` or `<short pause>` inside `text` as well as `tts_text`; both Python normalization and `index.html` rendering must strip them cleanly.
2. **SDK `v1` vs `v1beta` & payload format:** `google-genai >= 3.0.0` defaults to `v1` (returns 404 for TTS), and `output_audio.data` may arrive as base64 `str` or raw `bytes` (or raw headerless PCM vs RIFF WAV); TTS client must pin `v1beta` and decode safely.
3. **Chunk boundary imbalance:** A 37-turn dialogue split naively into 12-turn chunks leaves a lonely 1-turn trailing chunk that breaks conversational rhythm; chunking must rebalance trailing chunks evenly.
4. **Silent daily failure on Gemini TTS 429/503/missing key:** Fallback chain (`gemini-3.8-flash-tts` → `gemini-3.8-flash-lite-tts` → fast humanized `edge-tts`) must still produce a valid MP3 if primary TTS fails or `api_key` is absent.
5. **Backward compatibility with older archived scripts:** Archived days (`2026-12-24..28`) still contain `"name": "Meera"` inside saved JSON; `index.html` must keep honoring `turn.name` for historical entries while showing `Ananya` for new/default entries.

---

### Task 1: Study-Group Script Prompt, Host Constants, Turn Normalization & Dependency Pins

**Files:**
- Modify: `requirements.txt`
- Modify: `.github/workflows/daily_5pm_set.yml:24-30`
- Modify: `scripts/generate_daily_set.py` (constants ~lines 38–45, `PODCAST_SYSTEM_INSTRUCTION` ~lines 160–177, `call_gemini_json` signature ~line 237, `send_telegram` ~line 420, PART 3B ~lines 616–672)
- Test: scratch unit test `tests_audio_check.py` (in conversation scratch dir so repo stays clean)

**Interfaces:**
- Produces:
  - Constants: `HOST_FEMALE = "Ananya"`, `HOST_MALE = "Aarav"`, `TTS_MODEL_CANDIDATES = ["gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"]`, `TTS_VOICE_FEMALE = "Leda"`, `TTS_VOICE_MALE = "Achird"`, `TTS_SAMPLE_RATE = 24000`, `TTS_MP3_BITRATE = "80k"`
  - `sanitize_display_text(text: str) -> str`
  - `sanitize_tts_text(text: str) -> str`
  - `normalize_podcast_script(raw_dlg: Any) -> List[Dict[str, str]]` returning dicts with keys `speaker`, `name`, `text`, `tts_text`, `style`
  - `call_gemini_json(client, prompt, system_inst, label, temperature=0.72)`
  - Updated `PODCAST_SYSTEM_INSTRUCTION` enforcing 32–42 short rapid peer study-group quiz turns (banning formal Doordarshan clichés, encouraging Hinglish exam banter, trap questions, guesses, memory tricks, and a 4-question lightning recap)

- [ ] **Step 1: Write failing unit tests in scratch `verify_audio.py` for Task 1**

Assert:
- `HOST_FEMALE == "Ananya"`, `HOST_MALE == "Aarav"`, `MODEL_NAME == "gemini-helium"`, `THINKING_LEVEL == "high"`.
- `TTS_MODEL_CANDIDATES == ["gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"]`.
- `sanitize_display_text("वाह! <laugh> बिल्कुल सही <short pause> भाई **PIB**") == "वाह! बिल्कुल सही भाई PIB"`.
- `sanitize_tts_text("वाह! <laugh> **PIB** [notes]") == "वाह! <laugh> PIB notes"`.
- `normalize_podcast_script([{"speaker":"female","text":"सुनो <laugh> टेस्ट लें?","tts_text":"सुनो <laugh> टेस्ट लें?","style":"playful"}])` sets `name == "Ananya"`, strips `<laugh>` from `text`, keeps `<laugh>` in `tts_text`, preserves `style`.
- `PODCAST_SYSTEM_INSTRUCTION` contains `"Ananya"`, `"Aarav"`, zero occurrences of `"Meera"`, and bans newsreader clichés.
- `send_telegram` message text uses `Ananya & Aarav` (not `Meera`).

- [ ] **Step 2: Run test to verify RED**

Run: `python3 <scratch>/verify_audio.py task1`
Expected: FAIL (`AttributeError` / missing `HOST_FEMALE`).

- [ ] **Step 3: Update `requirements.txt`, `.github/workflows/daily_5pm_set.yml`, and Task 1 code in `scripts/generate_daily_set.py`**

- `requirements.txt`: `google-genai>=2.25.0`, `requests>=2.31.0`, `edge-tts>=7.0.0`.
- `.github/workflows/daily_5pm_set.yml`: `pip install --upgrade requests "google-genai>=2.25.0" "edge-tts>=7.0.0"`.
- Add constants, `sanitize_display_text`, `sanitize_tts_text`, `normalize_podcast_script`, optional `temperature: float = 0.72` on `call_gemini_json`.
- Rewrite `PODCAST_SYSTEM_INSTRUCTION` for vibrant natural **Ananya & Aarav** Bihar SI peer study-group discussion + quizzing (32–42 crisp 1–3 sentence turns, alternate asker/answerer, guessing + trap corrections + relatable memory tricks + 4Q lightning recap, clean `text` vs tagged `tts_text` + `style`).
- Update PART 3B to call `call_gemini_json(..., temperature=0.85)` and `normalize_podcast_script(...)`, update `podcast_hosts` metadata to `Ananya (Gemini 3.8 Flash TTS — Leda)` / `Aarav (Gemini 3.8 Flash TTS — Achird)`, and update `send_telegram` line 420 to `Ananya & Aarav`.

- [ ] **Step 4: Run test to verify GREEN**

Run: `python3 <scratch>/verify_audio.py task1`
Expected: `TASK1_OK` (exit 0).

- [ ] **Step 5: Commit**

```bash
git add requirements.txt .github/workflows/daily_5pm_set.yml scripts/generate_daily_set.py
git commit -m "feat(audio): rewrite study-group quiz prompt for Ananya & Aarav on gemini-helium high thinking"
```

---

### Task 2: Gemini 3.8 Flash TTS Multi-Speaker Engine, Chunking, Fallback & Studio Mastering

**Files:**
- Modify: `scripts/generate_daily_set.py` (lines ~308–405 and PART 3B call site passing `api_key=api_key`)
- Test: scratch unit test `verify_audio.py`

**Interfaces:**
- Consumes: `HOST_FEMALE`, `HOST_MALE`, `TTS_MODEL_CANDIDATES`, `TTS_VOICE_FEMALE`, `TTS_VOICE_MALE`, `TTS_SAMPLE_RATE`, `TTS_MP3_BITRATE`, `sanitize_tts_text`, `sanitize_display_text` from Task 1.
- Produces:
  - `chunk_dialogue_turns(dialogue: List[Dict[str, Any]], max_turns: int = 12) -> List[List[Dict[str, Any]]]`
  - `decode_audio_payload(raw_data: Any) -> bytes`
  - `ensure_wav_bytes(audio_bytes: bytes, sample_rate: int = 24000) -> bytes`
  - `build_tts_content_items(turns: List[Dict[str, Any]]) -> List[Dict[str, Any]]`
  - `synthesize_with_gemini_tts(dialogue, tmp_dir, api_key, model_name) -> List[Path]`
  - `synthesize_with_edge_tts_fallback(dialogue, tmp_dir) -> List[Path]`
  - `master_audio_to_mp3(segs: List[Path], out_mp3: Path, tmp_dir: Path, pause_sec: float = 0.30) -> bool`
  - `synthesize_ca_podcast(dialogue, out_mp3, latest_mp3, api_key: str = "") -> bool` (backward-compatible default `api_key` reading env var if omitted)

- [ ] **Step 1: Add failing unit tests in scratch `verify_audio.py` for Task 2**

Assert:
- `chunk_dialogue_turns(37_turns, max_turns=12)` yields balanced chunks with every chunk `<= 12` and NO lonely chunk `< 6` (e.g. `[10, 9, 9, 9]` or `[10, 10, 9, 8]`).
- `decode_audio_payload` decodes both base64 `str` and raw `bytes` identically.
- `ensure_wav_bytes` returns RIFF WAV untouched when header present, and wraps raw PCM16 mono 24kHz bytes with a valid `RIFF`/`WAVE` header when header missing.
- `build_tts_content_items` places `speech_metadata` (`speaker`, `style`) inside `annotations`, uses `tts_text` when available, never leaks `thinking_config`.
- Mocking `genai.Client` confirms `synthesize_ca_podcast`:
  - initializes client with `http_options={"api_version": "v1beta"}`
  - tries `gemini-3.8-flash-tts` first, falls back to `gemini-3.8-flash-lite-tts` on exception, and falls back to `edge-tts` if both fail
  - stitches real tiny synthetic WAV chunks via the VM's real `ffmpeg` into a valid non-empty MP3 (`out_mp3` & `latest_mp3`).

- [ ] **Step 2: Run test to verify RED**

Run: `python3 <scratch>/verify_audio.py task2`
Expected: FAIL (`chunk_dialogue_turns` missing).

- [ ] **Step 3: Implement Task 2 synthesis, fallback, and mastering helpers in `scripts/generate_daily_set.py`**

- Balanced chunking splits `n` turns into `k = math.ceil(n / max_turns)` even slices so no trailing 1–2 turn orphan occurs.
- `synthesize_with_gemini_tts` calls `client.interactions.create(model=model_name, input=[{"type":"user_input","content":items}], response_format={"type":"audio"}, generation_config={"speech_config":{"speakers":[{"speaker":HOST_FEMALE,"voice":TTS_VOICE_FEMALE},{"speaker":HOST_MALE,"voice":TTS_VOICE_MALE}]}})` with 3 retries/backoff and `2s` inter-chunk delay; writes `chunk_XXX.wav`.
- `synthesize_with_edge_tts_fallback` uses brisk conversational rates (`+8%` female / `+6%` male, `0Hz` neutral natural pitch) and variable `140–340ms` pauses.
- `master_audio_to_mp3` creates a `pause_sec` silence WAV via `anullsrc` (`24000` mono), normalizes/concatenates via `ffmpeg` filter/concat into `24kHz` mono `80k` MP3 with `highpass=f=70,acompressor=threshold=-20dB:ratio=2.2:attack=15:release=180,loudnorm=I=-16:TP=-1.5:LRA=9`.
- Pass `api_key=api_key` from `main()` into `synthesize_ca_podcast(...)`.

- [ ] **Step 4: Run test to verify GREEN (including real `ffmpeg` mastering check)**

Run: `python3 <scratch>/verify_audio.py task1 && python3 <scratch>/verify_audio.py task2`
Expected: `TASK1_OK` and `TASK2_OK` (exit 0, valid MP3 produced & verified).

- [ ] **Step 5: Commit**

```bash
git add scripts/generate_daily_set.py
git commit -m "feat(audio): add Gemini 3.8 Flash multi-speaker TTS with fallback and ffmpeg mastering"
```

---

### Task 3: UI Rename (`Meera` → `Ananya`), Study-Group Copy & Defensive Tag Stripping in `index.html`

**Files:**
- Modify: `index.html` (`DEFAULT_CA_PODCAST_SCRIPT` lines ~1837–1847, fallback metadata line ~2042, audio card lines ~5926–5984, player status strings lines ~6140–6160)
- Test: Node.js inline script & DOM template verification check

**Interfaces:**
- Consumes: `podcast_script` turns `{ speaker, name, text }` (backward-compatible with archived `"Meera"` entries).
- Produces: updated Study Group Audio Quiz card showing `Ananya × Aarav • Study Group Quiz`, clean stripped display text (`/<[^>]+>/g` removed), and lively student-quiz default script.

- [ ] **Step 1: Add failing Node.js check in scratch `verify_audio_ui.mjs`**

Assert:
- `index.html` inline script parses with zero syntax errors.
- `DEFAULT_CA_PODCAST_SCRIPT` uses `'Ananya'` (zero `'Meera'`).
- UI labels (`caPodcastCard`, status lines) reference `Ananya` & `Aarav` (zero `Meera` or `Soothing`).
- Script bubble renderer uses `turn.name` (so old archived `"Meera"` JSON stays accurate!) and strips inline `<laugh>` / `<short pause>` tags before `escapeHtml(...)`.

- [ ] **Step 2: Run check to verify RED**

Run: `node <scratch>/verify_audio_ui.mjs`
Expected: FAIL (`Meera` still present in `index.html`).

- [ ] **Step 3: Update `index.html` audio UI, default script, and defensive tag stripping**

- Rewrite `DEFAULT_CA_PODCAST_SCRIPT` into 10 crisp, lively, authentic **Ananya & Aarav** student-quiz Hinglish turns covering the built-in notes (zero formal podcast phrases!).
- Update fallback `podcast_title` (line ~2042) to `'Daily Study Group Audio Quiz (Ananya & Aarav)'`.
- Update audio card badges/buttons/labels (`Daily Auto Audio` → `🎙️ Study Group Quiz`, `Meera (Soothing) × Aarav (Mentor)` → `Ananya × Aarav • Gemini 3.8`, `Play Podcast` → `Play Quiz`, `Replay Podcast` → `Replay Quiz`, script toggle header `Ananya & Aarav Script`).
- In script bubble rendering, honor `escapeHtml(turn.name || (isFem ? 'Ananya' : 'Aarav'))` and strip any `<...>` vocal tags (`String(turn.text || '').replace(/<[^>]+>/g, '').replace(/\s+/g, ' ').trim()`) before escaping.
- Update `loadedmetadata` / `error` status texts from `Meera & Aarav` to `Ananya & Aarav`.

- [ ] **Step 4: Run Node.js check + full Python check + browser visual check of the CA Audio Card**

Run: `node <scratch>/verify_audio_ui.mjs && python3 <scratch>/verify_audio.py all`
Expected: `UI_AUDIO_OK`, `TASK1_OK`, `TASK2_OK`. Also open the Current Affairs tab locally in the `browser` subagent to visually inspect the updated `Ananya × Aarav` card & expanded script bubbles (both old archived `Meera` day AND clean layout on desktop/mobile).

- [ ] **Step 5: Commit**

```bash
git add index.html
git commit -m "feat(ui): rename Meera to Ananya and polish study-group audio quiz card"
```
