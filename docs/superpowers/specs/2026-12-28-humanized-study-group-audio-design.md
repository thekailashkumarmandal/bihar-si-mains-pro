# Humanized Study-Group Audio Quiz (Gemini 3.8 TTS) — Design

**Date:** 2026-12-28  
**Target Files:** `scripts/generate_daily_set.py`, `index.html`, `.github/workflows/daily_5pm_set.yml`, `requirements.txt`  
**Out of Scope / Untouched:** `.github/workflows/generate_daily_set.py` (unused legacy copy), `.github/workflows/index.html`, `sets/` historical files (new runs produce the upgraded format).  
**Size:** Small-to-medium self-contained upgrade

## Intent & Why
Today's Daily Auto Audio (`sets/2026-12-28/ca_podcast.mp3`, `11.86 MB`) sounds robotic, slow, and overly formal—like a Doordarshan textbook podcast generated with `edge-tts` (`SwaraNeural` slowed to `-5%`) and dead `220ms` silence gaps. The user wants a **high-effort, genuinely human-sounding student study-group discussion and quiz** built with **Gemini** (Option 1), and wants the female host name **Meera** replaced.

## Goals
- Replace the stiff podcast monologue prompt with a crisp, natural **Bihar SI Mains peer study-group discussion & active-recall quiz** script (`Riya` & `Aarav` quizzing, guessing, catching traps, sharing memory tricks, and running a quick lightning recap).
- Upgrade audio synthesis to **Gemini 3.8 Flash TTS** (`gemini-3.8-flash-tts`, `api_version="v1beta"`, `client.interactions.create`) with native multi-speaker orchestration, per-turn `speech_metadata.style` acting directions, and inline vocal cues (`<laugh>`, `<chuckle>`, `<short pause>`, `<breath>`).
- Keep the episode snappy and high-retention (~5–7 min, 32–42 short turns instead of 16 min of monologues) and compact via `ffmpeg` studio voice mastering (`highpass`, gentle compression, `loudnorm`, `80k` mono 24kHz MP3 ≈ 3–4 MB).
- Replace **Meera** with **Riya** across the generator prompt, Telegram alert, default script, and UI labels (while remaining backward-compatible when viewing older archived JSON scripts).
- Provide resilient multi-tier fallback: `gemini-3.8-flash-tts` → `gemini-3.8-flash-lite-tts` → faster humanized `edge-tts` (`+8%` / `+6%` pace, dynamic pauses, `ffmpeg` vocal polish) so the daily 5 PM workflow never drops audio silently on quota/network hiccups.

## Non-Goals
- No third-party paid voice APIs (ElevenLabs / OpenAI) and no new GitHub secrets beyond the existing `GEMINI_API_KEY`.
- No retroactive rewriting or re-uploading of older `sets/2026-12-24..28` audio archives.
- No changes to the 100Q mains set generation, section bank, or 3D sidekick engine.

## Anti-Goals
- Do not let vocal tags like `<laugh>` or `<short pause>` leak into the readable chat-bubble transcript displayed in `index.html`.
- Do not exceed single-request timeouts or blow up repo size with huge WAV/high-bitrate MP3s (chunk into 3–4 topic blocks and encode `80k` mono MP3).
- Do not leave formal newsreader Hindi clichés (`"कितना सुकून मिलता है"`, `"मन गर्व से भर जाता है"`, `"बहुत अच्छा सवाल है"`, etc.) in scripts.

## Constraints
- Gemini 3.8 TTS requires **`google-genai >= 2.25.0`** and explicit **`http_options={"api_version": "v1beta"}`** (v3+ SDK defaults to `v1`, which returns `404` for TTS models).
- `response_format={"type": "audio"}` returns a complete WAV file (24 kHz mono 16-bit PCM) on unary requests; handle `bytes` vs base64 `str` safely.
- Must use `ffmpeg` (already installed in `.github/workflows/daily_5pm_set.yml`) to concatenate chunk WAVs cleanly with subtle conversational gaps and broadcast-level mastering.
- Keep `sets/latest_ca_podcast.mp3` and `sets/YYYY-MM-DD/ca_podcast.mp3` paths unchanged for full UI/bookmark compatibility.

## Approaches Considered
1. **Gemini 3.8 Native Multi-Speaker TTS + Student-Quiz Script (Selected):** Reuses the repo's existing `GEMINI_API_KEY` with Google's flagship `gemini-3.8-flash-tts` model for lifelike two-student acting, natural Hinglish code-switching, breathing/laughter, and chunked `ffmpeg` mastering—backed by `gemini-3.8-flash-lite-tts` and tuned `edge-tts` fallbacks.
2. **Script Rewrite + Tuned `edge-tts` Only:** Zero quota risk, but still sounds noticeably AI/newsreader-like.
3. **Paid External Voice API (ElevenLabs / OpenAI):** Extra recurring cost and manual secret setup.

## Key Calls Made (Mine — Reviewable)
- **New female name:** **`Riya`** (pairs naturally with `Aarav`; easy constant `HOST_FEMALE = "Riya"` if the user prefers another name like `Priya`, `Ananya`, or `Kavya`).
- **Voice pairing:** **`Leda`** (*Youthful*, Riya) + **`Achird`** (*Friendly*, Aarav) — youthful college study-buddy energy. (Easy top-level constants `TTS_VOICE_FEMALE` / `TTS_VOICE_MALE`.)
- **Chunked synthesis:** Split dialogue into balanced chunks of ~10–12 turns (respecting natural boundaries), sleep gently between calls (`2s`), retry transient 429/503 errors with backoff, then stitch with `300ms` room-tone gaps and `ffmpeg` mastering (`highpass=f=70,acompressor=threshold=-20dB:ratio=2.2:attack=15:release=180,loudnorm=I=-16:TP=-1.5:LRA=9`, `24kHz`, mono, `80k` MP3).
- **Turn schema:** Each turn stores `speaker` (`"female"|"male"`), `name` (`"Riya"|"Aarav"`), `text` (clean readable transcript for UI, zero tags), `tts_text` (optional transcript with `<laugh>`, `<short pause>`, `<breath>` for Gemini TTS), and `style` (short turn-level acting direction for `speech_metadata.style`).
- **UI compatibility:** `index.html` strips any stray `<...>` tags when displaying script bubbles, renames UI chrome from `Meera` / `Daily Auto Audio Podcast` to `Riya × Aarav • Study Group Quiz`, and still displays `turn.name` accurately on older archived JSONs.

## Left to Builder
- Exact regex stripping for stray angle-bracket tags in display text and retry backoff tuning.
- Exact `edge-tts` fallback speed/pause randomization values (`+6%`–`+9%`, `140–340ms`).
- Unit tests mocking `google.genai` Interactions API + `ffmpeg` chunk stitching without calling live paid endpoints.
