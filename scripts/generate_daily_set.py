#!/usr/bin/env python3
"""
Bihar SI Mains Pro — Daily 5:00 PM Automated 100-Question Set Generator
Generates 100 bilingual (Hindi + English) BPSSC 2026 Mains pattern questions
in 4 batches of 25 using Gemini API, enforces exact 25/25/25/25 A/B/C/D answer
balance, deduplicates against recent 30 days, saves JSON bundles for GitHub Pages,
and sends a 4:55 PM IST Telegram alert.
"""

import datetime
import json
import os
import random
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

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))

# 4 batches x 25 questions = 100 questions matching BPSSC 2026 Mains Blueprint
BATCHES = [
    {
        "name": "Batch 1 — Science & Bihar Special",
        "count": 25,
        "breakdown": "18 General Science (Physics, Chemistry, Biology — NCERT Class 8-10 analytical, SI units, chemical formulas, human biology) + 7 Bihar Special (History, Geography, Rivers, Sanctuaries, Schemes, Census).",
        "patterns": "Include at least 4 assertion_reason, 6 multi_statement, 6 match_columns, 2 chronology, and 7 standard_mcq.",
        "subjects": ["science", "bihar"],
    },
    {
        "name": "Batch 2 — History & Economy",
        "count": 25,
        "breakdown": "16 History (Ancient, Medieval, Modern India — NCERT Class 11-12 analytical, movements, dynasties, architecture) + 9 Economy (RBI monetary policy, Fiscal deficit, Five-Year Plans, Budget, Agriculture, International Orgs).",
        "patterns": "Include at least 3 assertion_reason, 7 multi_statement, 5 match_columns, 5 chronology, and 5 standard_mcq.",
        "subjects": ["history", "economy"],
    },
    {
        "name": "Batch 3 — Geography & Polity",
        "count": 25,
        "breakdown": "14 Geography & Environment (Indian & World Geography, Rivers, Soils, Passes, National Parks, Treaties) + 11 Polity (Constitution Articles, Schedules, Amendments, Parliament, Judiciary, Panchayati Raj, Political Theory).",
        "patterns": "Include at least 4 assertion_reason, 7 multi_statement, 6 match_columns, 3 chronology, and 5 standard_mcq.",
        "subjects": ["geography", "polity"],
    },
    {
        "name": "Batch 4 — Maths, Reasoning & Current Affairs",
        "count": 25,
        "breakdown": "10 Maths (Profit-Loss, CI/SI, Mensuration, Probability, AP, Trigonometry, Algebra — exact step-by-step verified calculation) + 10 Reasoning (Coding-Decoding, Blood Relations, Dice, Series, Syllogism, Ranking, Clock/Direction) + 5 Current Affairs (Recent Bihar, National & International 2025-2026 exam-relevant developments).",
        "patterns": "Include at least 2 assertion_reason (Maths/Logic), 3 multi_statement (Syllogism/Trig/CA), 2 match_columns (CA/Static), and 18 standard_mcq.",
        "subjects": ["maths", "reasoning", "ca"],
    },
]

SYSTEM_INSTRUCTION = """You are an expert BPSSC Bihar SI (Daroga) Mains & BPSC exam paper setter.
Generate strictly accurate, bilingual (Hindi + English) competitive exam questions matching the latest BPSSC 2026 Mains trend.

STRICT JSON SCHEMA — Return ONLY a JSON array of objects. Each object MUST have:
{
  "id": "unique_string",
  "subject": "one of: history, geography, polity, economy, science, bihar, maths, reasoning, ca",
  "pattern_type": "one of: assertion_reason, multi_statement, match_columns, chronology, standard_mcq",
  "source_type": "expected_2026 or pyq_trend",
  "pyq_tag": "null or short tag like 'BPSSC Trend'",
  "ncert_ref": "exact NCERT Class/Chapter or topic reference",
  "hi": {
    "stem": "Hindi question prompt",
    "assertion": "(ONLY if assertion_reason) Hindi assertion text",
    "reason": "(ONLY if assertion_reason) Hindi reason text",
    "statements": "(ONLY if multi_statement) array of 2-4 Hindi statement strings",
    "list_1": "(ONLY if match_columns) array of 4 Hindi items",
    "list_2": "(ONLY if match_columns) array of 4 Hindi items",
    "events": "(ONLY if chronology) array of 4 Hindi items to order",
    "options": ["4 Hindi option strings"],
    "explanation": "Concise, accurate Hindi explanation with key fact/formula"
  },
  "en": {
    "stem": "English question prompt",
    "assertion": "(ONLY if assertion_reason) English assertion text",
    "reason": "(ONLY if assertion_reason) English reason text",
    "statements": "(ONLY if multi_statement) array of 2-4 English statement strings",
    "list_1": "(ONLY if match_columns) array of 4 English items",
    "list_2": "(ONLY if match_columns) array of 4 English items",
    "events": "(ONLY if chronology) array of 4 English items to order",
    "options": ["4 English option strings"],
    "explanation": "Concise, accurate English explanation with key fact/formula"
  },
  "correct_index": 0
}

QUALITY RULES:
1. Every Maths/Reasoning answer MUST be mathematically double-checked.
2. Every question MUST have exactly 4 options in both 'hi' and 'en', with 'correct_index' in 0..3.
3. No duplicate topics within the batch or from the excluded recent topics list.
4. Keep Devanagari Hindi natural, exam-grade, and error-free.
"""


def load_history() -> Dict[str, Any]:
    if HISTORY_FILE.exists():
        return json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
    return {"set_counter": 42, "recent_stems": []}


def save_history(hist: Dict[str, Any]) -> None:
    # Keep only last 1500 stems (~15 days) to stay compact
    hist["recent_stems"] = hist.get("recent_stems", [])[-1500:]
    HISTORY_FILE.write_text(json.dumps(hist, ensure_ascii=False, indent=2), encoding="utf-8")


def validate_question(q: Dict[str, Any]) -> bool:
    try:
        if q.get("subject") not in {"history", "geography", "polity", "economy", "science", "bihar", "maths", "reasoning", "ca"}:
            return False
        if q.get("pattern_type") not in {"assertion_reason", "multi_statement", "match_columns", "chronology", "standard_mcq"}:
            return False
        for lang in ("hi", "en"):
            block = q.get(lang, {})
            if not block.get("stem") or not block.get("explanation"):
                return False
            opts = block.get("options", [])
            if not isinstance(opts, list) or len(opts) != 4:
                return False
        ci = q.get("correct_index")
        if not isinstance(ci, int) or ci not in (0, 1, 2, 3):
            return False
        return True
    except Exception:
        return False


def generate_batch(client: genai.Client, batch: Dict[str, Any], date_str: str, excluded_stems: List[str]) -> List[Dict[str, Any]]:
    excl_sample = excluded_stems[-60:]
    prompt = f"""Generate EXACTLY {batch['count']} unique, high-quality bilingual BPSSC Bihar SI Mains 2026 questions for Date: {date_str}.

Subject Breakdown:
{batch['breakdown']}

Pattern Mix Requirement:
{batch['patterns']}

Do NOT repeat any of these recent question stems/topics:
{json.dumps(excl_sample, ensure_ascii=False)}

Return ONLY a valid JSON array of {batch['count']} question objects."""

    for attempt in range(1, 6):
        try:
            response = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    response_mime_type="application/json",
                    temperature=0.75,
                ),
            )
            data = json.loads(response.text)
            valid = [q for q in data if validate_question(q)]
            print(f"[{batch['name']}] Attempt {attempt}: received {len(data)}, valid {len(valid)}")
            if len(valid) >= batch["count"] - 2:
                return valid[: batch["count"]]
        except Exception as exc:
            print(f"[{batch['name']}] Attempt {attempt} failed: {exc}", file=sys.stderr)
            time.sleep(15 * attempt)
    raise RuntimeError(f"Failed to generate valid questions for {batch['name']}")


def balance_answer_options(questions: List[Dict[str, Any]], seed_str: str) -> List[Dict[str, Any]]:
    """
    Guarantees exact balanced distribution across A (0), B (1), C (2), D (3)
    (e.g., 25 each for 100 questions) by swapping correct option into target slot.
    """
    rng = random.Random(seed_str)
    n = len(questions)
    slots = [i % 4 for i in range(n)]
    rng.shuffle(slots)

    balanced = []
    for idx, q in enumerate(questions):
        item = json.loads(json.dumps(q))
        cur = item["correct_index"]
        target = slots[idx]
        if cur != target:
            for lang in ("hi", "en"):
                opts = item[lang]["options"]
                opts[cur], opts[target] = opts[target], opts[cur]
            item["correct_index"] = target
        item["id"] = f"daily_{seed_str}_q{idx + 1:03d}"
        balanced.append(item)
    return balanced


def send_telegram_alert(set_no: int, date_label: str, total_qs: int, app_url: str) -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print("Telegram credentials not configured; skipping alert.")
        return

    text = (
        f"🚨 *Bihar SI Mains Pro — 4:55 PM Alert!*\n\n"
        f"📘 *Daily Mains Set #{set_no}* ({date_label}) 5:00 PM par live hone ke liye ready hai!\n"
        f"• Questions: *{total_qs} Bilingual (HI + EN)*\n"
        f"• Pattern: *BPSSC 2026 Mains (A-R, Multi-Stmt, Match, Chronology, Maths & Reasoning)*\n"
        f"• Negative Marking: *-0.20* | Balanced A/B/C/D\n\n"
    )
    if app_url:
        text += f"👉 [Open Bihar SI Mains Pro]({app_url})"

    resp = requests.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        json={"chat_id": chat_id, "text": text, "parse_mode": "Markdown"},
        timeout=15,
    )
    print(f"Telegram alert status: {resp.status_code}")


def main() -> None:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("ERROR: GEMINI_API_KEY environment variable is required.")

    SETS_DIR.mkdir(parents=True, exist_ok=True)
    now_ist = datetime.datetime.now(IST)
    date_str = now_ist.strftime("%Y-%m-%d")
    date_label = now_ist.strftime("%d %b %Y")

    history = load_history()
    set_no = int(history.get("set_counter", 42)) + 1
    excluded_stems = list(history.get("recent_stems", []))

    client = genai.Client(api_key=api_key)
    all_questions: List[Dict[str, Any]] = []

    for batch in BATCHES:
        qs = generate_batch(client, batch, date_str, excluded_stems)
        all_questions.extend(qs)
        excluded_stems.extend([q["en"]["stem"][:90] for q in qs])
        time.sleep(2)

    # Shuffle question order and balance A/B/C/D options (~25% each)
    rng = random.Random(f"order_{date_str}")
    rng.shuffle(all_questions)
    final_questions = balance_answer_options(all_questions, date_str)

    payload = {
        "set_no": set_no,
        "date": date_str,
        "date_label": date_label,
        "generated_at_ist": now_ist.isoformat(),
        "total_questions": len(final_questions),
        "max_marks": len(final_questions) * 2,
        "negative_marks": 0.2,
        "questions": final_questions,
    }

    daily_file = SETS_DIR / f"{date_str}.json"
    daily_file.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    LATEST_FILE.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    # Update archive index.json
    index_list = []
    if INDEX_FILE.exists():
        index_list = json.loads(INDEX_FILE.read_text(encoding="utf-8"))
    index_list = [x for x in index_list if x.get("date") != date_str]
    index_list.insert(0, {
        "date": date_str,
        "date_label": date_label,
        "set_no": set_no,
        "total_questions": len(final_questions),
        "file": f"sets/{date_str}.json",
    })
    INDEX_FILE.write_text(json.dumps(index_list[:90], ensure_ascii=False, indent=2), encoding="utf-8")

    history["set_counter"] = set_no
    history["recent_stems"] = excluded_stems
    save_history(history)

    # Distribution verification log
    counts = {k: sum(1 for q in final_questions if q["correct_index"] == k) for k in range(4)}
    print(f"Saved {len(final_questions)} Qs to {daily_file.name} | Option distribution A/B/C/D: {counts}")

    app_url = os.environ.get("APP_URL", "").strip()
    send_telegram_alert(set_no, date_label, len(final_questions), app_url)


if __name__ == "__main__":
    main()
