#!/usr/bin/env python3
"""
Bihar SI Mains Pro v2 — Complete Automated Daily Generator
1. Daily 5:00 PM Auto Mains Set (100 Bilingual Qs — BPSSC 2026 Blueprint)
2. Separate Daily Section-wise NCERT + Bihar SI PYQ Bank (30 fresh Qs/day across 6 subjects)
3. Daily Current Affairs Pack (10 Bilingual PIB + Bihar + National + Intl Notes with Memory Tricks + 10 CA MCQs)
3B. Daily Auto-Generated Two-Speaker Interactive Hinglish Audio Podcast (edge-tts Neural Female + Male)
4. Exact 25/25/25/25 A/B/C/D option balancing + 503 retry + 4:55 PM Telegram Alert
"""

import asyncio
import datetime
import json
import os
import random
import re
import shutil
import subprocess
import tempfile
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

import requests
from google import genai
from google.genai import types

ROOT = Path(__file__).resolve().parent.parent
SETS_DIR = ROOT / "sets"
HISTORY_FILE = SETS_DIR / "history.json"
INDEX_FILE = SETS_DIR / "index.json"
LATEST_FILE = SETS_DIR / "latest.json"
SECTION_BANK_FILE = SETS_DIR / "section_bank.json"
SECTION_LATEST_FILE = SETS_DIR / "section_latest.json"
CA_LATEST_FILE = SETS_DIR / "ca_latest.json"
CA_ARCHIVE_FILE = SETS_DIR / "ca_archive.json"
LATEST_PODCAST_FILE = SETS_DIR / "latest_ca_podcast.mp3"
ARCHIVE_MANIFEST_FILE = SETS_DIR / "archive_manifest.json"

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
MODEL_NAME = "gemini-helium"
THINKING_LEVEL = "high"
MODEL_CANDIDATES = ["gemini-helium", "gemini-3.5-flash-lite", "gemini-3.8-flash"]

# 1) Daily 5 PM Mains Set Batches (4 x 25 = 100 Qs)
DAILY_BATCHES = [
    {
        "name": "Daily Batch 1 — Science, Computer & CA (20 Qs)",
        "count": 20,
        "breakdown": "15 science (NCERT Class 9-10 Physics, Chemistry, Biology + 2 Computer/IT basics) + 5 ca (2026 Current Affairs, Awards, Defence & Static GK)",
        "patterns": "2 assertion_reason, 2 multi_statement, 4 match_columns, 12 standard_mcq",
    },
    {
        "name": "Daily Batch 2 — History, Bihar & Economy (20 Qs)",
        "count": 20,
        "breakdown": "14 history (Ancient, Medieval, Modern NCERT Class 6-12) + 4 bihar (Bihar History, Literature & GK) + 2 economy (Indian & Bihar Economy)",
        "patterns": "4 multi_statement, 2 match_columns, 3 chronology, 11 standard_mcq",
    },
    {
        "name": "Daily Batch 3 — Geography, Environment & Polity-I (20 Qs)",
        "count": 20,
        "breakdown": "14 geography (Indian & World Geography, Rivers, Soil, Climate, Environment & Ecology NCERT) + 6 polity (Constitution Articles, Federalism, Judiciary)",
        "patterns": "2 assertion_reason, 5 multi_statement, 4 match_columns, 2 chronology, 7 standard_mcq",
    },
    {
        "name": "Daily Batch 4 — Polity-II & Maths (20 Qs)",
        "count": 20,
        "breakdown": "10 polity (Parliament, Money Bill, Governor, Fundamental Rights, Political Theory) + 10 maths (Profit/Loss, CI, Mensuration, Probability, Algebra, AP, Trigonometry — include 1 Maths A-R and 1 S1/S2)",
        "patterns": "2 assertion_reason, 4 multi_statement, 2 match_columns, 12 standard_mcq",
    },
    {
        "name": "Daily Batch 5 — Reasoning, Maths & CA (20 Qs)",
        "count": 20,
        "breakdown": "15 reasoning (Coding-Decoding, Dice, Clocks, Analogy, Blood Relations, Inequalities, Ages, Statement-Conclusion) + 2 maths (Quantitative Aptitude) + 3 ca (Current Affairs, Books/Authors, Days, International Orgs)",
        "patterns": "2 multi_statement, 18 standard_mcq",
    },
]

QUESTION_SYSTEM_INSTRUCTION = """You are an expert BPSSC Bihar SI (Daroga) Mains & BPSC exam paper setter.
Return ONLY a valid JSON array of bilingual (Hindi + English) question objects with this exact schema:
{
  "id": "unique_str",
  "subject": "history|geography|polity|economy|science|bihar|maths|reasoning|ca",
  "pattern_type": "assertion_reason|multi_statement|match_columns|chronology|standard_mcq",
  "source_type": "pyq or expected_ncert",
  "pyq_tag": "e.g. 'Bihar SI PYQ' when source_type is pyq, else null",
  "ncert_ref": "exact NCERT Class & Chapter reference",
  "hi": {
    "stem": "Hindi question",
    "assertion": "(only if assertion_reason)",
    "reason": "(only if assertion_reason)",
    "statements": ["(only if multi_statement)"],
    "list_1": ["(only if match_columns, 4 items)"],
    "list_2": ["(only if match_columns, 4 items)"],
    "events": ["(only if chronology, 4 items)"],
    "options": ["4 Hindi options"],
    "explanation": "Concise accurate Hindi explanation"
  },
  "en": {
    "stem": "English question",
    "assertion": "(only if assertion_reason)",
    "reason": "(only if assertion_reason)",
    "statements": ["(only if multi_statement)"],
    "list_1": ["(only if match_columns, 4 items)"],
    "list_2": ["(only if match_columns, 4 items)"],
    "events": ["(only if chronology, 4 items)"],
    "options": ["4 English options"],
    "explanation": "Concise accurate English explanation"
  },
  "correct_index": 0
}
Rules: exactly 4 options in both hi and en, double-checked Maths/Reasoning answers, zero duplicate stems.
- Follow the EXACT BPSSC Post 1799 (27.05.2026 Mains) official exam style: NCERT Class 9-12 analytical questions, SHUFFLED Assertion-Reason option templates (do NOT always put "Both true & correct explanation" at index 0 — vary A/B/C/D order just like official BPSSC papers!), Maths Assertion-Reason & S1/S2 statements, Case-based NCERT hint questions, Chronology/Area descending order, Match the Columns, and Computer/IT basics."""

CA_SYSTEM_INSTRUCTION = """You are a senior BPSSC Bihar SI Mains, BPSC & PIB National Daily Current Affairs editor.
Return ONLY a single valid JSON object with two keys: "notes" (array of EXACTLY 10 bilingual current affairs notes) and "questions" (array of EXACTLY 10 bilingual MCQs).
Schema:
{
  "notes": [
    {
      "id": "ca_note_1",
      "date": "DD Mon YYYY",
      "category": "pib_national|bihar|national|international",
      "hi": {
        "title": "Crisp Hindi Headline",
        "oneliner": "1-2 line high-yield exam summary in Hindi",
        "points": ["Detailed exam fact 1 (Ministry/Scheme/Date/Figures)", "Detailed exam fact 2 (Static GK link / Exam angle)"],
        "memory_trick": "इसको ऐसे याद रख सकते हो: [Short clever Hindi mnemonic, acronym, or visual association hook]"
      },
      "en": {
        "title": "Crisp English Headline",
        "oneliner": "1-2 line high-yield exam summary in English",
        "points": ["Detailed exam fact 1 (Ministry/Scheme/Date/Figures)", "Detailed exam fact 2 (Static GK link / Exam angle)"],
        "memory_trick": "Memory Hook: [Short clever English/Hinglish mnemonic, acronym, or visual association hook]"
      }
    }
  ],
  "questions": [
    {
      "id": "ca_q_1",
      "subject": "ca",
      "pattern_type": "standard_mcq|multi_statement|match_columns|assertion_reason",
      "source_type": "expected_2026",
      "pyq_tag": "Daily PIB & CA",
      "ncert_ref": "PIB / Current Affairs Digest",
      "hi": {"stem": "...", "options": ["4 Hindi options"], "explanation": "..."},
      "en": {"stem": "...", "options": ["4 English options"], "explanation": "..."},
      "correct_index": 0
    }
  ]
}
Category distribution for the 10 notes (EXACT):
- 4 "pib_national" notes (Press Information Bureau official Union Ministry schemes, Cabinet decisions, Defence, Space/ISRO, Economy, Parliamentary Bills, Reports & Indices)
- 3 "bihar" notes (Bihar Government schemes, infrastructure, culture, awards, BPSC/BPSSC Bihar Special)
- 2 "national" notes (Supreme Court, Sports, Science/Tech, Summits, Appointments)
- 1 "international" note (Major global summit, treaty, bilateral relation, or international index)
Every single note MUST include a sharp, memorable "memory_trick" in both Hindi and English. The 10 MCQs must directly test these 10 notes."""

PODCAST_SYSTEM_INSTRUCTION = """You are the creative scriptwriter for 'Bihar SI Mains Pro Daily PIB & CA Audio Show' — an intimate, engaging, interactive two-host Hinglish study podcast.
Two hosts interact naturally:
- "Meera" (speaker: "female"): Soothing, warm, smooth, velvety, charming female co-host who greets the listener warmly, asks smart exam-oriented follow-up questions, shares clever 'Isko aise yaad rakh sakte ho...' memory tricks, and keeps the vibe calm, pleasant, and captivating.
- "Aarav" (speaker: "male"): Confident, friendly, knowledgeable male mentor who breaks down every PIB National, Bihar Special, National, and International news item with crisp exam details (Ministry, dates, figures, static GK links) and plays off Meera's cues naturally.

Return ONLY a valid JSON object:
{
  "title": "Daily PIB & CA Audio Revision — DD Mon YYYY",
  "dialogue": [
    {"speaker": "female", "name": "Meera", "text": "..."},
    {"speaker": "male", "name": "Aarav", "text": "..."}
  ]
}
Rules:
1. Write 22 to 26 natural back-and-forth conversational turns covering ALL 10 notes cleanly (intro -> 2 turns per note covering full exam details + 'isko aise yaad rakh sakte ho' memory trick -> warm encouraging sign-off).
2. Write spoken text in natural conversational Hindi/Hinglish using clean Devanagari Hindi (with common English acronyms like PIB, ISRO, UNESCO, BPSSC, GDP written simply so Indian neural TTS pronounces them smoothly).
3. Do NOT use markdown (*, **, #, bullets), brackets, stage directions like [laughs], or emojis inside 'text'. Keep each turn 2 to 4 smooth sentences for crisp natural pacing."""


def load_json(path: Path, default: Any) -> Any:
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return default
    return default


def validate_question(q: Dict[str, Any]) -> bool:
    try:
        if q.get("subject") not in {"history", "geography", "polity", "economy", "science", "bihar", "maths", "reasoning", "ca"}:
            return False
        if q.get("pattern_type") not in {"assertion_reason", "multi_statement", "match_columns", "chronology", "standard_mcq"}:
            return False
        for lang in ("hi", "en"):
            b = q.get(lang, {})
            if not b.get("stem") or not b.get("explanation"):
                return False
            if not isinstance(b.get("options"), list) or len(b["options"]) != 4:
                return False
        return isinstance(q.get("correct_index"), int) and q["correct_index"] in (0, 1, 2, 3)
    except Exception:
        return False


def safe_parse_json(raw_text: str) -> Any:
    text = (raw_text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Clean trailing commas before ] or }
        cleaned = re.sub(r",\s*([}\]])", r"\1", text)
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            # Salvage valid JSON objects from a partially malformed JSON array
            if cleaned.lstrip().startswith("["):
                decoder = json.JSONDecoder()
                objs = []
                idx = cleaned.find("{")
                while idx != -1 and idx < len(cleaned):
                    try:
                        obj, end = decoder.raw_decode(cleaned, idx)
                        if isinstance(obj, dict):
                            objs.append(obj)
                        idx = cleaned.find("{", end)
                    except json.JSONDecodeError:
                        idx = cleaned.find("{", idx + 1)
                if len(objs) >= 5:
                    print(f"[JSON-REPAIR] Salvaged {len(objs)} valid objects from malformed array.", file=sys.stderr)
                    return objs
            raise


def call_gemini_json(client: genai.Client, prompt: str, system_inst: str, label: str) -> Any:
    unavailable_models = set()
    for attempt in range(1, 9):
        # Strictly prioritize gemini-helium (thinking_level=high) for attempts 1-6;
        # only use fallback models on attempts 7-8 or if gemini-helium is 404.
        if MODEL_NAME not in unavailable_models and attempt <= 6:
            model_to_use = MODEL_NAME
        else:
            fallbacks = [m for m in MODEL_CANDIDATES if m != MODEL_NAME and m not in unavailable_models]
            model_to_use = fallbacks[(attempt - 1) % len(fallbacks)] if fallbacks else MODEL_NAME
        try:
            cfg_kwargs = {
                "system_instruction": system_inst,
                "response_mime_type": "application/json",
                "temperature": 0.72,
                "max_output_tokens": 65536,
            }
            if hasattr(types, "ThinkingConfig"):
                try:
                    cfg_kwargs["thinking_config"] = types.ThinkingConfig(thinking_level=THINKING_LEVEL)
                except Exception:
                    pass
            resp = client.models.generate_content(
                model=model_to_use,
                contents=prompt,
                config=types.GenerateContentConfig(**cfg_kwargs),
            )
            return safe_parse_json(resp.text)
        except Exception as exc:
            err_str = str(exc)
            if "404" in err_str or "NOT_FOUND" in err_str:
                unavailable_models.add(model_to_use)
                print(f"[{label}] Model {model_to_use} not available (404), switching...", file=sys.stderr)
                time.sleep(2)
                continue
            wait_s = min(60, 10 * attempt)
            print(f"[{label}] Attempt {attempt} ({model_to_use}) failed: {exc} | Retrying in {wait_s}s...", file=sys.stderr)
            time.sleep(wait_s)
    raise RuntimeError(f"Failed after 8 attempts: {label}")


def generate_question_batch(client: genai.Client, label: str, count: int, prompt: str) -> List[Dict[str, Any]]:
    for outer in range(1, 3):
        data = call_gemini_json(client, prompt, QUESTION_SYSTEM_INSTRUCTION, f"{label} (try {outer})")
        if isinstance(data, list):
            valid = [q for q in data if validate_question(q)]
            print(f"[{label}] Received {len(data)}, valid {len(valid)}")
            if len(valid) >= max(1, count - 3):
                return valid[:count]
    raise RuntimeError(f"Insufficient valid questions for {label}")


def balance_options(questions: List[Dict[str, Any]], seed_str: str, prefix: str) -> List[Dict[str, Any]]:
    rng = random.Random(seed_str)
    slots = [i % 4 for i in range(len(questions))]
    rng.shuffle(slots)
    out = []
    for idx, q in enumerate(questions):
        item = json.loads(json.dumps(q))
        cur, tgt = item["correct_index"], slots[idx]
        if cur != tgt:
            for lang in ("hi", "en"):
                o = item[lang]["options"]
                o[cur], o[tgt] = o[tgt], o[cur]
            item["correct_index"] = tgt
        item["id"] = f"{prefix}_{seed_str}_q{idx + 1:03d}"
        out.append(item)
    return out



def synthesize_ca_podcast(dialogue: List[Dict[str, Any]], out_mp3: Path, latest_mp3: Path) -> bool:
    """Synthesize two-speaker interactive Hinglish podcast MP3 using free Microsoft Neural edge-tts."""
    if not dialogue:
        return False
    try:
        import edge_tts  # type: ignore
    except ImportError:
        print("WARN: edge-tts not installed; skipping podcast audio synthesis.")
        return False

    VOICE_FEMALE = "hi-IN-SwaraNeural"
    VOICE_MALE = "hi-IN-MadhurNeural"

    def _clean_spoken(txt: str) -> str:
        t = re.sub(r"[*_`#~\[\]]+", "", str(txt or ""))
        t = re.sub(r"\s+", " ", t).strip()
        return t

    async def _gen_segments(tmp_dir: Path) -> List[Path]:
        seg_files: List[Path] = []
        for idx, turn in enumerate(dialogue):
            if not isinstance(turn, dict):
                continue
            text = _clean_spoken(turn.get("text", ""))
            if not text:
                continue
            spk = str(turn.get("speaker", "male")).lower().strip()
            if spk == "female":
                voice, rate, pitch = VOICE_FEMALE, "-5%", "-2Hz"
            else:
                voice, rate, pitch = VOICE_MALE, "+0%", "-1Hz"
            seg_path = tmp_dir / f"seg_{idx:03d}.mp3"
            for attempt in range(1, 4):
                try:
                    comm = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
                    await comm.save(str(seg_path))
                    if seg_path.exists() and seg_path.stat().st_size > 200:
                        seg_files.append(seg_path)
                        break
                except Exception as exc:
                    print(f"TTS segment {idx} attempt {attempt} failed: {exc}")
                    await asyncio.sleep(1.5 * attempt)
        return seg_files

    try:
        with tempfile.TemporaryDirectory() as td:
            tmp_dir = Path(td)
            segs = asyncio.run(_gen_segments(tmp_dir))
            if not segs:
                print("WARN: No TTS segments generated.")
                return False

            ffmpeg_bin = shutil.which("ffmpeg")
            if ffmpeg_bin:
                # Generate a 220ms natural conversational pause between speakers
                pause_mp3 = tmp_dir / "pause.mp3"
                subprocess.run(
                    [
                        ffmpeg_bin, "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
                        "-t", "0.22", "-c:a", "libmp3lame", "-b:a", "96k", str(pause_mp3),
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                )
                concat_list = tmp_dir / "concat.txt"
                lines = []
                for i, seg in enumerate(segs):
                    lines.append(f"file '{seg.as_posix()}'")
                    if pause_mp3.exists() and i < len(segs) - 1:
                        lines.append(f"file '{pause_mp3.as_posix()}'")
                concat_list.write_text("\n".join(lines), encoding="utf-8")
                res = subprocess.run(
                    [
                        ffmpeg_bin, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list),
                        "-ar", "24000", "-ac", "1", "-c:a", "libmp3lame", "-b:a", "96k", str(out_mp3),
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                )
                if res.returncode != 0 or not out_mp3.exists() or out_mp3.stat().st_size < 1000:
                    # Fallback to raw byte concatenation
                    with out_mp3.open("wb") as fout:
                        for seg in segs:
                            fout.write(seg.read_bytes())
            else:
                with out_mp3.open("wb") as fout:
                    for seg in segs:
                        fout.write(seg.read_bytes())

            shutil.copyfile(out_mp3, latest_mp3)
            print(f"Podcast audio synthesized: {out_mp3} ({out_mp3.stat().st_size // 1024} KB, {len(segs)} turns)")
            return True
    except Exception as exc:
        print(f"WARN: Podcast audio generation failed (non-fatal): {exc}")
        return False


def send_telegram(set_no: int, date_label: str, daily_n: int, sec_n: int, ca_q_n: int, app_url: str) -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print("Telegram credentials not set; skipping alert.")
        return

    msg = (
        f"🚨 *Bihar SI Mains Pro — 4:55 PM Update!*\n\n"
        f"📘 *Daily Mains Set #{set_no}* ({date_label}) live hone wala hai:\n"
        f"• Full Mains Set: *{daily_n} Bilingual Qs* (Balanced A/B/C/D)\n"
        f"• Fresh Section-wise NCERT + Bihar SI PYQs: *+{sec_n} Naye Qs*\n"
        f"• Daily PIB & Current Affairs: *10 Bilingual Notes (with Memory Tricks) + {ca_q_n} CA MCQs*\n"
        f"• 🎙️ *Daily Interactive Audio Podcast* (Meera & Aarav) Ready!\n"
    )
    if app_url:
        msg += f"\n👉 [Open Bihar SI Mains Pro]({app_url})"

    resp = requests.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        json={"chat_id": chat_id, "text": msg, "parse_mode": "Markdown"},
        timeout=15,
    )
    print(f"Telegram alert status: {resp.status_code}")


def main() -> None:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("ERROR: GEMINI_API_KEY missing.")

    SETS_DIR.mkdir(parents=True, exist_ok=True)
    now_ist = datetime.datetime.now(IST)
    date_str = now_ist.strftime("%Y-%m-%d")
    date_label = now_ist.strftime("%d %b %Y")

    hist = load_json(HISTORY_FILE, {"set_counter": 42, "recent_stems": []})
    set_no = int(hist.get("set_counter", 42)) + 1
    excluded = list(hist.get("recent_stems", []))

    client = genai.Client(api_key=api_key)

    # ------------------------------------------------------------
    # PART 1: Daily 5:00 PM Full 100-Question Mains Set
    # ------------------------------------------------------------
    daily_qs: List[Dict[str, Any]] = []
    for batch in DAILY_BATCHES:
        prompt = (
            f"Generate EXACTLY {batch['count']} unique bilingual BPSSC Bihar SI Mains 2026 questions for {date_str}.\n"
            f"Breakdown: {batch['breakdown']}\n"
            f"Patterns: {batch['patterns']}\n"
            f"Do NOT repeat these recent stems: {json.dumps(excluded[-60:], ensure_ascii=False)}\n"
            f"Return ONLY a JSON array."
        )
        qs = generate_question_batch(client, batch["name"], batch["count"], prompt)
        daily_qs.extend(qs)
        excluded.extend([q["en"]["stem"][:90] for q in qs])
        time.sleep(2)

    random.Random(f"daily_ord_{date_str}").shuffle(daily_qs)
    final_daily_qs = balance_options(daily_qs, date_str, "daily")

    daily_payload = {
        "set_no": set_no,
        "date": date_str,
        "date_label": date_label,
        "generated_at_ist": now_ist.isoformat(),
        "total_questions": len(final_daily_qs),
        "max_marks": len(final_daily_qs) * 2,
        "negative_marks": 0.2,
        "questions": final_daily_qs,
    }
    day_dir = SETS_DIR / date_str
    day_dir.mkdir(parents=True, exist_ok=True)

    (day_dir / "mains_set_100q.json").write_text(json.dumps(daily_payload, ensure_ascii=False), encoding="utf-8")
    (SETS_DIR / f"{date_str}.json").write_text(json.dumps(daily_payload, ensure_ascii=False), encoding="utf-8")
    LATEST_FILE.write_text(json.dumps(daily_payload, ensure_ascii=False), encoding="utf-8")

    idx_list = load_json(INDEX_FILE, [])
    idx_list = [x for x in idx_list if x.get("date") != date_str]
    idx_list.insert(0, {
        "date": date_str,
        "date_label": date_label,
        "set_no": set_no,
        "total_questions": len(final_daily_qs),
        "file": f"sets/{date_str}/mains_set_100q.json",
    })
    INDEX_FILE.write_text(json.dumps(idx_list, ensure_ascii=False, indent=2), encoding="utf-8")

    # ------------------------------------------------------------
    # PART 2: Separate Daily Section-wise NCERT + Bihar SI PYQ Bank
    # Generates 20 fresh Qs PER SUBJECT (8 Bihar SI PYQ + 12 NCERT Expected)
    # across History, Geography, Polity, Economy, Science, Bihar GK + 20 Maths/Reasoning
    # ------------------------------------------------------------
    section_batches = [
        ("Section — History (20 Qs)", "history", 20, "8 Bihar SI/BPSC PYQ (source_type='pyq', pyq_tag='Bihar SI PYQ') + 12 NCERT Class 6-12 Expected (source_type='expected_ncert', pyq_tag='NCERT Expected')"),
        ("Section — Geography (20 Qs)", "geography", 20, "8 Bihar SI/BPSC PYQ (source_type='pyq', pyq_tag='Bihar SI PYQ') + 12 NCERT Class 6-12 Expected (source_type='expected_ncert', pyq_tag='NCERT Expected')"),
        ("Section — Polity (20 Qs)", "polity", 20, "8 Bihar SI/BPSC PYQ (source_type='pyq', pyq_tag='Bihar SI PYQ') + 12 NCERT/Laxmikanth Expected (source_type='expected_ncert', pyq_tag='NCERT Expected')"),
        ("Section — Economy (20 Qs)", "economy", 20, "8 Bihar SI/BPSC PYQ (source_type='pyq', pyq_tag='Bihar SI PYQ') + 12 NCERT Class 9-12 Economy Expected (source_type='expected_ncert', pyq_tag='NCERT Expected')"),
        ("Section — Science (20 Qs)", "science", 20, "8 Bihar SI/BPSC PYQ (source_type='pyq', pyq_tag='Bihar SI PYQ') + 12 NCERT Class 9-10 Science Expected (source_type='expected_ncert', pyq_tag='NCERT Expected')"),
        ("Section — Bihar GK (20 Qs)", "bihar", 20, "8 Bihar SI/BPSC Bihar Special PYQ (source_type='pyq', pyq_tag='Bihar SI PYQ') + 12 Bihar History/Geography/Polity/Schemes Expected (source_type='expected_ncert', pyq_tag='NCERT Expected')"),
        ("Section — Maths & Reasoning (20 Qs)", "maths_reasoning", 20, "10 maths (subject='maths') + 10 reasoning (subject='reasoning'), mix of 8 Bihar SI PYQ (source_type='pyq', pyq_tag='Bihar SI PYQ') + 12 Expected (source_type='expected_ncert', pyq_tag='NCERT Expected')"),
    ]

    sec_qs_raw = []
    for s_name, s_key, s_cnt, s_desc in section_batches:
        subj_rule = (
            "Set subject='maths' for 10 questions and subject='reasoning' for 10 questions."
            if s_key == "maths_reasoning"
            else f"Set subject='{s_key}' for ALL {s_cnt} questions."
        )
        sec_prompt = (
            f"Generate EXACTLY {s_cnt} brand-new, high-yield bilingual section-wise quiz questions for {date_str} "
            f"(COMPLETELY DIFFERENT from the Daily Mains Set above).\n"
            f"Subject Rule: {subj_rule}\n"
            f"Source Mix: {s_desc}\n"
            f"Pattern Mix: include assertion_reason, multi_statement, match_columns, chronology, and standard_mcq.\n"
            f"Avoid repeating these recent stems: {json.dumps(excluded[-120:], ensure_ascii=False)}\n"
            f"Return ONLY a JSON array of {s_cnt} question objects."
        )
        try:
            batch_qs = generate_question_batch(client, s_name, s_cnt, sec_prompt)
            for q in batch_qs:
                if s_key != "maths_reasoning":
                    q["subject"] = s_key
            sec_qs_raw.extend(batch_qs)
            excluded.extend([q["en"]["stem"][:90] for q in batch_qs])
        except Exception as exc:
            print(f"[WARN] Skipping {s_name} after retries: {exc}")
        time.sleep(3)

    final_sec_qs = balance_options(sec_qs_raw, date_str + "_sec", "sec") if sec_qs_raw else []

    sec_by_subject = {}
    for q in final_sec_qs:
        subj = q.get("subject", "other")
        sec_by_subject[subj] = sec_by_subject.get(subj, 0) + 1

    sec_latest_payload = {
        "set_no": set_no,
        "date": date_str,
        "date_label": date_label,
        "count": len(final_sec_qs),
        "by_subject": sec_by_subject,
        "questions": final_sec_qs,
    }
    (day_dir / "section_wise_set.json").write_text(json.dumps(sec_latest_payload, ensure_ascii=False), encoding="utf-8")
    SECTION_LATEST_FILE.write_text(json.dumps(sec_latest_payload, ensure_ascii=False), encoding="utf-8")

    existing_sec_bank = load_json(SECTION_BANK_FILE, {"updated_at": "", "questions": []})
    old_sec_qs = existing_sec_bank.get("questions", [])
    seen_stems = {q["en"]["stem"][:80].lower() for q in final_sec_qs}
    merged_sec_qs = final_sec_qs + [q for q in old_sec_qs if q.get("en", {}).get("stem", "")[:80].lower() not in seen_stems]
    SECTION_BANK_FILE.write_text(
        json.dumps({"updated_at": date_label, "total": len(merged_sec_qs[:1500]), "questions": merged_sec_qs[:1500]}, ensure_ascii=False),
        encoding="utf-8",
    )

    # ------------------------------------------------------------
    # PART 3: Daily PIB & Current Affairs (10 Bilingual Notes + Memory Tricks + 10 CA MCQs)
    # ------------------------------------------------------------
    ca_prompt = (
        f"Create today's ({date_label}) Bihar SI Mains, BPSC & PIB National Daily Current Affairs pack.\n"
        f"1) 'notes': EXACTLY 10 detailed bilingual notes: 4 'pib_national' + 3 'bihar' + 2 'national' + 1 'international'.\n"
        f"   Each note MUST have 'hi' and 'en' with: 'title', 'oneliner', 'points' (2-3 exam facts), and 'memory_trick' (isko aise yaad rakh sakte ho mnemonic).\n"
        f"2) 'questions': EXACTLY 10 bilingual MCQs (subject='ca') directly testing these 10 notes.\n"
        f"Return ONLY the JSON object with keys 'notes' and 'questions'."
    )
    ca_raw = call_gemini_json(client, ca_prompt, CA_SYSTEM_INSTRUCTION, "Daily PIB & CA (10 Notes + 10 MCQs)")
    ca_notes = ca_raw.get("notes", []) if isinstance(ca_raw, dict) else []
    ca_qs_valid = [q for q in (ca_raw.get("questions", []) if isinstance(ca_raw, dict) else []) if validate_question(q)]
    normalized_notes = []
    for n_idx, note in enumerate(ca_notes):
        if not isinstance(note, dict):
            continue
        def _clean_lang(block, fallback):
            b = block if isinstance(block, dict) else {}
            fb = fallback if isinstance(fallback, dict) else {}
            title = str(b.get("title") or b.get("headline") or note.get("title") or fb.get("title") or "").strip()
            oneliner = str(b.get("oneliner") or b.get("one_liner") or b.get("summary") or note.get("oneliner") or fb.get("oneliner") or "").strip()
            pts = b.get("points") or b.get("bullets") or b.get("key_points") or note.get("points") or fb.get("points") or []
            if isinstance(pts, str):
                pts = [s.strip() for s in pts.split("\n") if s.strip()]
            pts = [str(p).strip() for p in pts if str(p).strip()]
            trick = str(b.get("memory_trick") or b.get("trick") or b.get("mnemonic") or note.get("memory_trick") or fb.get("memory_trick") or "").strip()
            return {"title": title, "oneliner": oneliner, "points": pts, "memory_trick": trick}
        hi_b = _clean_lang(note.get("hi"), note.get("en"))
        en_b = _clean_lang(note.get("en"), note.get("hi"))
        if not (hi_b["title"] or hi_b["oneliner"]):
            continue
        raw_cat = str(note.get("category", "national")).lower().strip().replace(" ", "_").replace("-", "_")
        if raw_cat in ("pib", "pib_national", "pib_india"):
            cat = "pib_national"
        elif raw_cat in ("bihar", "national", "international"):
            cat = raw_cat
        else:
            cat = "national"
        normalized_notes.append({
            "id": f"ca_{date_str}_n{n_idx + 1}",
            "date": date_label,
            "category": cat,
            "hi": hi_b,
            "en": en_b,
        })
    ca_notes = normalized_notes[:10]
    final_ca_qs = balance_options(ca_qs_valid[:10], date_str + "_ca", "ca")

    # ------------------------------------------------------------
    # PART 3B: Daily Interactive Two-Speaker Podcast (Meera & Aarav)
    # ------------------------------------------------------------
    podcast_script: List[Dict[str, str]] = []
    podcast_title = f"Daily PIB & CA Audio Revision — {date_label}"
    podcast_audio_rel = ""
    if ca_notes:
        try:
            notes_digest = [
                {
                    "no": i + 1,
                    "category": n["category"],
                    "title_hi": n["hi"]["title"],
                    "title_en": n["en"]["title"],
                    "oneliner_hi": n["hi"]["oneliner"],
                    "points_hi": n["hi"]["points"],
                    "memory_trick_hi": n["hi"].get("memory_trick", ""),
                }
                for i, n in enumerate(ca_notes)
            ]
            podcast_prompt = (
                f"Create today's ({date_label}) interactive two-speaker Hinglish audio podcast script between Meera (soothing, warm female co-host) and Aarav (friendly male mentor).\n"
                f"Cover ALL {len(notes_digest)} notes below in detail AND explain 'isko aise yaad rakh sakte ho...' memory tricks naturally in conversation:\n"
                f"{json.dumps(notes_digest, ensure_ascii=False)}\n"
                f"Return ONLY the JSON object with keys 'title' and 'dialogue'."
            )
            pod_raw = call_gemini_json(client, podcast_prompt, PODCAST_SYSTEM_INSTRUCTION, "Daily Interactive CA Podcast Script")
            if isinstance(pod_raw, dict):
                podcast_title = str(pod_raw.get("title") or podcast_title).strip()
                raw_dlg = pod_raw.get("dialogue", [])
                if isinstance(raw_dlg, list):
                    for turn in raw_dlg:
                        if not isinstance(turn, dict):
                            continue
                        txt = str(turn.get("text") or "").strip()
                        if not txt:
                            continue
                        spk = "female" if str(turn.get("speaker", "")).lower().strip() == "female" else "male"
                        name = str(turn.get("name") or ("Meera" if spk == "female" else "Aarav")).strip()
                        podcast_script.append({"speaker": spk, "name": name, "text": txt})
            if podcast_script:
                day_mp3 = day_dir / "ca_podcast.mp3"
                if synthesize_ca_podcast(podcast_script, day_mp3, LATEST_PODCAST_FILE):
                    podcast_audio_rel = f"sets/{date_str}/ca_podcast.mp3"
        except Exception as exc:
            print(f"WARN: Podcast script/audio step skipped (non-fatal): {exc}")

    ca_day_entry = {
        "date": date_str,
        "date_label": date_label,
        "notes": ca_notes,
        "questions": final_ca_qs,
        "podcast_title": podcast_title,
        "podcast_audio": podcast_audio_rel,
        "podcast_latest": "sets/latest_ca_podcast.mp3" if podcast_audio_rel else "",
        "podcast_hosts": {"female": "Meera (Soothing Neural)", "male": "Aarav (Mentor Neural)"},
        "podcast_script": podcast_script,
    }
    (day_dir / "current_affairs.json").write_text(json.dumps(ca_day_entry, ensure_ascii=False), encoding="utf-8")
    CA_LATEST_FILE.write_text(json.dumps(ca_day_entry, ensure_ascii=False), encoding="utf-8")

    ca_archive = load_json(CA_ARCHIVE_FILE, [])
    ca_archive = [d for d in ca_archive if d.get("date") != date_str]
    ca_archive.insert(0, ca_day_entry)
    CA_ARCHIVE_FILE.write_text(json.dumps(ca_archive, ensure_ascii=False), encoding="utf-8")

    # Lifetime Master Manifest of all date-wise set folders (NEVER deleted)
    manifest = load_json(ARCHIVE_MANIFEST_FILE, [])
    manifest = [m for m in manifest if m.get("date") != date_str]
    manifest.insert(0, {
        "date": date_str,
        "date_label": date_label,
        "set_no": set_no,
        "folder": f"sets/{date_str}",
        "mains_file": f"sets/{date_str}/mains_set_100q.json",
        "section_file": f"sets/{date_str}/section_wise_set.json",
        "ca_file": f"sets/{date_str}/current_affairs.json",
        "podcast_file": podcast_audio_rel,
        "mains_count": len(final_daily_qs),
        "section_count": len(final_sec_qs),
        "section_by_subject": sec_by_subject,
        "ca_notes_count": len(ca_notes),
        "ca_mcq_count": len(final_ca_qs),
    })
    ARCHIVE_MANIFEST_FILE.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    # Save deduplication history
    hist["set_counter"] = set_no
    hist["recent_stems"] = excluded[-1800:]
    HISTORY_FILE.write_text(json.dumps(hist, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"DONE | Daily: {len(final_daily_qs)} Qs | Section Bank: +{len(final_sec_qs)} Qs | CA: {len(ca_notes)} notes + {len(final_ca_qs)} MCQs")
    send_telegram(set_no, date_label, len(final_daily_qs), len(final_sec_qs), len(final_ca_qs), os.environ.get("APP_URL", "").strip())


if __name__ == "__main__":
    main()
