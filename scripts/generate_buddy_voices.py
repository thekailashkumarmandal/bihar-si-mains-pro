#!/usr/bin/env python3
"""
Generate cute short Study Buddy voice reaction MP3 clips using Ananya's EXACT voice:
Gemini 3.8 TTS ("Leda" on v1beta), falling back to edge-tts (hi-IN-SwaraNeural) if needed.
Writes sets/buddy_voices/*.mp3 and sets/buddy_voices/manifest.json.
"""

import asyncio
import base64
import io
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path
from typing import Any, Dict, List

from google import genai

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "sets" / "buddy_voices"
MANIFEST_FILE = OUT_DIR / "manifest.json"

TTS_VOICE_FEMALE = "Leda"
TTS_MODEL_CANDIDATES = ["gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"]
SAMPLE_RATE = 24000
MP3_BITRATE = "64k"
GEMINI_CALL_TIMEOUT_SEC = 45
EDGE_CALL_TIMEOUT_SEC = 25

CLIPS: List[Dict[str, str]] = [
    {"mood": "happy", "id": "happy_1", "text": "शाबाश! बिल्कुल सही जवाब!", "style": "cheerful warm cute smiling peer praise"},
    {"mood": "happy", "id": "happy_2", "text": "वाह! मस्त जवाब है!", "style": "playful excited happy friend tone"},
    {"mood": "happy", "id": "happy_3", "text": "अरे वाह, सही पकड़े हो!", "style": "bright cheerful laughing congratulations"},
    {"mood": "happy", "id": "happy_4", "text": "टॉपर मूव यार!", "style": "proud bubbly smiling friend cheer"},
    {"mood": "fire",  "id": "fire_1",  "text": "वाह! हैट्रिक! कमाल कर दिया!", "style": "super excited celebratory best friend cheer"},
    {"mood": "fire",  "id": "fire_2",  "text": "अरे वाह, फुल फॉर्म में हो!", "style": "energetic joyful thrilled peer reaction"},
    {"mood": "sad",   "id": "sad_1",   "text": "अरे कोई बात नहीं, अगला पक्का सही होगा!", "style": "soft warm empathetic encouraging friend smile"},
    {"mood": "sad",   "id": "sad_2",   "text": "ओह हो, चलो एक नया पॉइंट सीख लिया!", "style": "gentle sweet comforting oops tone"},
    {"mood": "sad",   "id": "sad_3",   "text": "कोई नहीं, ध्यान से पढ़ो, याद हो जाएगा!", "style": "caring soft motivating study partner tone"},
]


def decode_audio_payload(raw_data: Any) -> bytes:
    if isinstance(raw_data, (bytes, bytearray)):
        return bytes(raw_data)
    if isinstance(raw_data, str):
        return base64.b64decode(raw_data)
    raise ValueError(f"Unsupported TTS audio payload type: {type(raw_data)}")


def ensure_wav_bytes(audio_bytes: bytes, sample_rate: int = SAMPLE_RATE) -> bytes:
    if len(audio_bytes) >= 12 and audio_bytes[:4] == b"RIFF" and audio_bytes[8:12] == b"WAVE":
        return audio_bytes
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(audio_bytes)
    return buf.getvalue()


def to_mp3(src_audio: Path, dst_mp3: Path) -> None:
    # Trim only leading/trailing silence so natural mid-sentence pauses stay intact
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(src_audio),
            "-ac", "1", "-ar", str(SAMPLE_RATE),
            "-b:a", MP3_BITRATE,
            "-af", "silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse,loudnorm=I=-16:TP=-1.5:LRA=11",
            str(dst_mp3),
        ],
        check=True,
        timeout=25,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _alarm_handler(_signum: int, _frame: Any) -> None:
    raise TimeoutError(f"Gemini TTS timed out after {GEMINI_CALL_TIMEOUT_SEC}s")


def synth_gemini_clip(client: genai.Client, model_name: str, text: str, style: str, wav_path: Path) -> None:
    # Single-speaker Gemini 3.8 TTS (v1beta) MUST pass speech_config as a list: [{"voice": "..."}]
    # and omit "speaker" inside speech_metadata.
    kwargs: Dict[str, Any] = {
        "model": model_name,
        "input": [{
            "type": "user_input",
            "content": [{
                "type": "text",
                "text": text,
                "annotations": [{
                    "type": "speech_metadata",
                    "style": style,
                }],
            }],
        }],
        "response_format": {"type": "audio"},
        "generation_config": {
            "speech_config": [{"voice": TTS_VOICE_FEMALE}],
        },
    }

    has_alarm = hasattr(signal, "SIGALRM")
    prev_handler = None
    if has_alarm:
        prev_handler = signal.signal(signal.SIGALRM, _alarm_handler)
        signal.alarm(GEMINI_CALL_TIMEOUT_SEC + 5)
    try:
        try:
            interaction = client.interactions.create(**kwargs, timeout=float(GEMINI_CALL_TIMEOUT_SEC))
        except TypeError:
            interaction = client.interactions.create(**kwargs)
    finally:
        if has_alarm:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, prev_handler)

    out_audio = getattr(interaction, "output_audio", None)
    raw_data = getattr(out_audio, "data", None) if out_audio is not None else None
    if not raw_data:
        raise RuntimeError("Empty output_audio payload")
    wav_bytes = ensure_wav_bytes(decode_audio_payload(raw_data), SAMPLE_RATE)
    if len(wav_bytes) <= 200:
        raise RuntimeError("Audio bytes too small")
    wav_path.write_bytes(wav_bytes)


async def synth_edge_clip(text: str, mp3_path: Path) -> None:
    import edge_tts
    comm = edge_tts.Communicate(text=text, voice="hi-IN-SwaraNeural", rate="+4%", pitch="+4Hz")
    await asyncio.wait_for(comm.save(str(mp3_path)), timeout=EDGE_CALL_TIMEOUT_SEC)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    tts_client = (
        genai.Client(api_key=api_key, http_options={"api_version": "v1beta", "timeout": GEMINI_CALL_TIMEOUT_SEC * 1000})
        if api_key
        else None
    )
    if not tts_client:
        print("[WARN] GEMINI_API_KEY not found; will fall back to edge-tts.", file=sys.stderr)

    result: Dict[str, List[str]] = {"happy": [], "fire": [], "sad": []}
    engines_used = set()

    with tempfile.TemporaryDirectory() as td:
        tmp_dir = Path(td)
        for clip in CLIPS:
            cid = clip["id"]
            mood = clip["mood"]
            text = clip["text"]
            style = clip["style"]
            out_mp3 = OUT_DIR / f"{cid}.mp3"
            ok = False

            if tts_client:
                for model_name in TTS_MODEL_CANDIDATES:
                    for attempt in range(1, 3):
                        t0 = time.monotonic()
                        try:
                            wav_p = tmp_dir / f"{cid}.wav"
                            synth_gemini_clip(tts_client, model_name, text, style, wav_p)
                            to_mp3(wav_p, out_mp3)
                            engines_used.add(f"{model_name} ({TTS_VOICE_FEMALE})")
                            print(f"[OK] {cid}.mp3 via {model_name} ({TTS_VOICE_FEMALE}) in {time.monotonic() - t0:.1f}s ({out_mp3.stat().st_size} bytes)")
                            ok = True
                            break
                        except Exception as exc:
                            msg = str(exc)
                            print(f"[WARN] {cid} ({model_name} attempt {attempt}, {time.monotonic() - t0:.1f}s): {msg}", file=sys.stderr)
                            # Don't burn retries on deterministic 400 request schema errors
                            if "invalid_request" in msg or "Error code: 400" in msg:
                                break
                            time.sleep(2.0 * attempt)
                    if ok:
                        break

            if not ok:
                try:
                    t0 = time.monotonic()
                    raw_mp3 = tmp_dir / f"{cid}_edge.mp3"
                    asyncio.run(synth_edge_clip(text, raw_mp3))
                    to_mp3(raw_mp3, out_mp3)
                    engines_used.add("edge-tts (hi-IN-SwaraNeural)")
                    print(f"[OK-FALLBACK] {cid}.mp3 via edge-tts in {time.monotonic() - t0:.1f}s ({out_mp3.stat().st_size} bytes)")
                    ok = True
                except Exception as exc:
                    print(f"[ERROR] Failed {cid}: {exc}", file=sys.stderr)

            if ok and out_mp3.exists() and out_mp3.stat().st_size > 200:
                result[mood].append(f"./sets/buddy_voices/{cid}.mp3")
            time.sleep(0.6)

    total = sum(len(v) for v in result.values())
    manifest = {
        "ready": total > 0,
        "voice": ", ".join(sorted(engines_used)) or "Ananya (Gemini 3.8 TTS — Leda)",
        "total": total,
        "clips": result,
    }
    MANIFEST_FILE.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"DONE: {total}/{len(CLIPS)} clips saved to {OUT_DIR} | voice={manifest['voice']}")


if __name__ == "__main__":
    main()
