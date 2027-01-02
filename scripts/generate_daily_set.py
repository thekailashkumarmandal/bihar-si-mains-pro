#!/usr/bin/env python3
"""
Bihar SI Mains Pro v2 — Complete Automated Daily Generator
1. Daily 4:00 AM Auto Mains Set (100 Bilingual Qs — BPSSC 2026 Blueprint)
2. Weekly Section-wise NCERT + PYQ Bank — PERMANENTLY DISABLED (existing bank preserved)
3. Daily Current Affairs Pack (10 Bilingual PIB + Bihar + National + Intl Notes with Memory Tricks; CA MCQs disabled)
3B. Daily Auto-Generated Two-Speaker Interactive Hinglish Audio Quiz (Ananya & Aarav — Gemini 3.8 TTS)
4. Exact 25/25/25/25 A/B/C/D option balancing + 503 retry + 3:55 AM Telegram Alert
"""

import asyncio
import base64
import datetime
import io
import json
import math
import os
import random
import re
import shutil
import subprocess
import tempfile
import sys
import time
import wave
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
SECTION_BANK_INTERVAL_DAYS = max(1, int(os.environ.get("SECTION_BANK_INTERVAL_DAYS", "7") or "7"))

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
MODEL_NAME = "gemini-helium"
THINKING_LEVEL = "high"
MODEL_CANDIDATES = ["gemini-helium", "gemini-3.5-flash-lite", "gemini-3.8-flash"]

# Study-Group Audio Quiz hosts & Gemini 3.8 native multi-speaker TTS config
HOST_FEMALE = "Ananya"
HOST_MALE = "Aarav"
TTS_MODEL_CANDIDATES = ["gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"]
TTS_VOICE_FEMALE = "Leda"   # Youthful, bright study-partner energy
TTS_VOICE_MALE = "Achird"   # Friendly, easy-going peer
TTS_SAMPLE_RATE = 24000
TTS_MP3_BITRATE = "80k"

# 1) Daily 4 AM Mains Set Batches — EXACT BPSSC Post 1799 (27.05.2026 Mains) 10x10 = 100 Qs Blueprint
# Subject totals: Polity 16, Science 15, Reasoning 15, History 14, Geography 14, Maths 12, CA 8, Bihar 4, Economy 2 = 100 Qs
DAILY_BATCHES = [
    {
        "name": "Blueprint Block 1 (Q1-Q10) — NCERT Science-I, Maths-I & Polity-I",
        "count": 10,
        "subjects": ["science", "maths", "polity"],
        "breakdown": (
            "5 science (NCERT Class 9-11 Physics/Biology: 2 assertion_reason on real-life Physics/Bio principles, "
            "2 multi_statement with i/ii/iii/iv on cell/plant/human physiology, 1 direct NCERT Bio/Physics application MCQ) + "
            "2 maths (1 Profit/Loss percentage with realistic rupee values, 1 3D combined solid volume like cone+hemisphere or cylinder+cone in terms of pi) + "
            "3 polity (NCERT Class 10-12 Political Theory/Security: 1 match_columns of 4 political/security terms with meanings, "
            "1 conceptual distinction MCQ comparing two political concepts, 1 4-statement conceptual MCQ on government/democracy)"
        ),
        "patterns": "2 assertion_reason, 3 multi_statement, 1 match_columns, 4 standard_mcq",
    },
    {
        "name": "Blueprint Block 2 (Q11-Q20) — Polity A-R, Science Chem/Physics Numericals & History-I",
        "count": 10,
        "subjects": ["polity", "science", "history"],
        "breakdown": (
            "1 polity (1 SHUFFLED-option assertion_reason from NCERT Class 10-11 Polity) + "
            "7 science (4 match_columns: [a] Periodic Table trends/elements, [b] 4 chemical equations matched to reaction types, "
            "[c] 4 elements matched to electronic configurations, [d] 4 physical quantities matched to formulas & SI units; "
            "1 NCERT Class 10 Chemistry process MCQ; 2 Physics numericals: Work vs Power comparison + Parallel/Series resistor current I=V/R) + "
            "2 history (2 NCERT Class 10/12 History multi_statement on medieval travellers, print culture, or colonial society)"
        ),
        "patterns": "1 assertion_reason, 2 multi_statement, 4 match_columns, 3 standard_mcq",
    },
    {
        "name": "Blueprint Block 3 (Q21-Q30) — NCERT History-II, Geography A-R & Maths-II",
        "count": 10,
        "subjects": ["history", "geography", "maths"],
        "breakdown": (
            "4 history (1 character-scenario multi_statement like 'X wanted to follow Bhakti/Sufi/Reform ideals—pick aligned qualities', "
            "1 fill-in-the-blank dynasty successor 'In place of X, ____ and ____ rose', 1 'NOT a major centre/feature' MCQ, 1 Ancient Indian text mention MCQ) + "
            "1 geography (1 SHUFFLED-option assertion_reason from NCERT Class 11 Physical Geography/Climate) + "
            "5 maths (1 Compound Interest dual-case '(i) annual, (ii) half-yearly', 1 Hollow Sphere/Cylinder inner surface area, "
            "1 Two-dice probability, 1 3-variable algebraic polynomial factorization (ax+by+cz)^2, 1 Maths assertion_reason on mensuration/geometry)"
        ),
        "patterns": "2 assertion_reason, 1 multi_statement, 7 standard_mcq",
    },
    {
        "name": "Blueprint Block 4 (Q31-Q40) — Deep Polity-III & NCERT Geography-II",
        "count": 10,
        "subjects": ["polity", "geography"],
        "breakdown": (
            "5 polity (1 'Identify the incorrect pair' MCQ on Constitution/Leaders, 1 5-statement A-E MCQ on Parliament/Bills, "
            "1 6-feature a-f selection MCQ on Federal/Constitutional traits, 1 5-statement a-e MCQ on Governor/President powers, 1 specific Article MCQ) + "
            "5 geography (1 4-step natural/energy process sequence chronology, 1 hint-based case-study multi_statement 'A student gave 4 hints about a soil/forest/mineral', "
            "1 match_columns on clouds/winds/landforms, 1 3-statement NCERT drainage/physiography MCQ, 1 5-item a-e descending area/length chronology)"
        ),
        "patterns": "5 multi_statement, 1 match_columns, 2 chronology, 2 standard_mcq",
    },
    {
        "name": "Blueprint Block 5 (Q41-Q50) — Political Theory, History Chronology/Match & Computer-I",
        "count": 10,
        "subjects": ["polity", "history", "geography", "science"],
        "breakdown": (
            "2 polity (1 Political Thinker 4-statement MCQ on equality/liberty/justice, 1 3-statement Judiciary/PIL/Committees MCQ) + "
            "6 history (1 4-event Peasant/Tribal revolt chronology, 1 3-statement Buddhism/Jainism/Philosophy multi_statement, "
            "1 4-event British agrarian/constitutional chronology, 1 match_columns of 4 British officials/thinkers & roles, "
            "1 match_columns of 4 Harappan/Ancient sites & findings, 1 4-item Sufi/Bhakti/Dynasty chronology) + "
            "1 geography (1 Indian Environmental/Wildlife statutory Act MCQ) + "
            "1 science (1 Computer Awareness 'Which is NOT a presentation/browser/OS/spreadsheet program' MCQ)"
        ),
        "patterns": "3 multi_statement, 2 match_columns, 3 chronology, 2 standard_mcq",
    },
    {
        "name": "Blueprint Block 6 (Q51-Q60) — CA/Static-I, Bihar-I, Cyber Reasoning & Geo-IV",
        "count": 10,
        "subjects": ["ca", "bihar", "reasoning", "science", "geography"],
        "breakdown": (
            "4 ca (1 National/International Day, 1 2025-26 Science/Tech Award, 1 newly designated Ramsar/Conservation site, 1 World Peak/Mountaineering or Cultural Commemoration CA) + "
            "1 bihar (1 Bihar Literature/Folk Culture famous author & work) + "
            "1 reasoning (1 Cyber/Tech Statement + 2 Conclusions multi_statement) + "
            "1 science (1 Clinical/Medical practical science MCQ like administration route or diagnostic/first-aid principle) + "
            "3 geography (1 match_columns of 4 Mineral/Iron-ore/Power regions to States, 1 3-statement NCERT Class 10 Crop conditions MCQ, 1 River 'NOT true' MCQ)"
        ),
        "patterns": "2 multi_statement, 1 match_columns, 7 standard_mcq",
    },
    {
        "name": "Blueprint Block 7 (Q61-Q70) — Geo/Polity Case Study & Reasoning Block-I",
        "count": 10,
        "subjects": ["geography", "polity", "reasoning"],
        "breakdown": (
            "1 geography (1 match_columns of 4 Drought/Hazard/National Park/Biosphere zones to Indian regions) + "
            "1 polity (1 Researcher/Student Case-Study MCQ identifying the exact statutory body/authority to visit for data) + "
            "8 reasoning (1 5-person Age-Average ordering puzzle, 1 3-line Word-Code '3a, 2b, 7c' decoding, "
            "1 Letter-to-Operator BODMAS expression, 1 4-position Colour/Symbol Dice opposite face, "
            "1 2-position Number Dice opposite face, 1 Clock Mirror/Water image time, 1 Letter-Pair Analogy 'AG:?::EK:MS', "
            "1 Coded Blood Relations expression with +,-,x,/,*,#)"
        ),
        "patterns": "1 match_columns, 9 standard_mcq",
    },
    {
        "name": "Blueprint Block 8 (Q71-Q80) — Maths Block-III, Polity-V & Human Geography",
        "count": 10,
        "subjects": ["reasoning", "maths", "polity", "geography", "bihar"],
        "breakdown": (
            "1 reasoning (1 Coded Blood Relations second expression finding relation between two members) + "
            "5 maths (1 Algebraic Property assertion_reason, 1 Trigonometry dual-statement S1 & S2 multi_statement, "
            "1 Urn/Ticket range probability 'numbered a..b, greater than X and multiple of Y', "
            "1 Surds rationalization x=(sqrt(a)+b)/(sqrt(a)-b) find x^2+y^2+-xy, 1 Arithmetic Progression count of terms) + "
            "2 polity (1 match_columns of 4 Constitutional Articles to Provisions, 1 Political Thinker famous quote/concept MCQ) + "
            "1 geography (1 match_columns of Human Geography rural settlements/tribes/grasslands) + "
            "1 bihar (1 Bihar Modern History revolt/movement year or leader)"
        ),
        "patterns": "1 assertion_reason, 1 multi_statement, 2 match_columns, 6 standard_mcq",
    },
    {
        "name": "Blueprint Block 9 (Q81-Q90) — History/Geo/Defence/Economy/Computer/Bihar",
        "count": 10,
        "subjects": ["history", "geography", "polity", "bihar", "economy", "science", "ca"],
        "breakdown": (
            "2 history (1 Classic Modern Indian freedom-era book & author, 1 Classic Indian/World literature book & author) + "
            "2 geography (1 Himalayan Glacier/Mountain Pass/Range, 1 Indian State Capital/NE State fact) + "
            "1 polity (1 Tri-Service Indian Defence Rank Equivalence Army/Navy/IAF) + "
            "2 bihar (1 Bihar Geography/Wetland/River fact, 1 Bihar Governance/Personality/Scheme fact) + "
            "2 economy (1 Bihar/India Economic Survey sectoral growth or NITI/RBI metric, 1 NCERT Macroeconomics/Banking/Monetary policy tool) + "
            "1 science (1 Computer Awareness 'Which is NOT a DBMS / Protocol / Hardware / Language' MCQ)"
        ),
        "patterns": "10 standard_mcq",
    },
    {
        "name": "Blueprint Block 10 (Q91-Q100) — CA/Full-Forms & Reasoning Block-III",
        "count": 10,
        "subjects": ["ca", "polity", "reasoning"],
        "breakdown": (
            "4 ca (1 Tech/Business 'Who is NOT a founder' MCQ, 1 Global/National Day, 1 International Award 2024-26 Pulitzer/Booker/Nobel, 1 Defence/Space/Maritime Full Form like IFC-IOR/NavIC) + "
            "1 polity (1 International Organisation Full Form like UNSC/UNHCR/BIMSTEC) + "
            "5 reasoning (1 Coded Inequalities with Greek/symbol operators, 1 Direct Letter Substitution coding, "
            "1 Symbol-Digit word coding, 1 Opposite-Letter/Shift coding, 1 Non-Verbal text-described 2x2 or rotation figure series)"
        ),
        "patterns": "10 standard_mcq",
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
  "ncert_ref": "detailed NCERT Class, Subject & Chapter reference (e.g. 'NCERT Class 12 Biology, Chapter 12 (Ecosystem) & Class 11 Geography, Chapter 5') — ALWAYS keep this field full and specific",
  "diagram_svg": "(optional — REQUIRED for diagram/figure/circuit/dice/cube/open-net/non-verbal/Venn/geometry/3D-solid/clock/mirror/direction-map questions! Clean self-contained inline '<svg viewBox=\"0 0 380 180\" xmlns=\"http://www.w3.org/2000/svg\">...</svg>' using stroke=\"currentColor\" and clear contrasting colors readable in both Light & Dark mode; NO scripts or external links)",
  "diagram_caption": "(optional short label when diagram_svg is provided, else null)",
  "hi": {
    "stem": "Hindi question",
    "assertion": "(only if assertion_reason)",
    "reason": "(only if assertion_reason)",
    "statements": ["(only if multi_statement)"],
    "list_1": ["(only if match_columns, 4 items)"],
    "list_2": ["(only if match_columns, 4 items)"],
    "events": ["(only if chronology, 4 items)"],
    "options": ["4 Hindi options"],
    "explanation": "Crisp, high-yield Hindi explanation (fact-packed, NO fluff): directly explain core concept/facts, exact Article/Year/Formula or step-by-step calculation, factual correction of any wrong statement (without repeating option letters or generic lead-ins), plus 1 useful related exam fact."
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
    "explanation": "Crisp, high-yield English explanation (fact-packed, NO fluff): directly explain core concept/facts, exact Article/Year/Formula or step-by-step calculation, factual correction of any wrong statement (without repeating option letters or generic lead-ins), plus 1 useful related exam fact."
  },
  "correct_index": 0
}
Rules: exactly 4 options in both hi and en, double-checked Maths/Reasoning answers, zero duplicate stems.
- MATH & EQUATION FORMATTING RULE (STRICT — ZERO RAW $ LaTeX):
  NEVER wrap equations or chemical formulas in $...$ or $$...$$ or use LaTeX backslashes (\\frac, \\sqrt, \\times, \\div, \\circ, \\text, etc.)! Always write clean Unicode math directly: ×, ÷, ±, √, π, θ, Ω, Δ, °, ≤, ≥, ≠, ≈, →, ², ³, ⁴, ⁻¹, H₂O, CO₂, CH₄, SO₂, and clear fractions like (a + b)/c. (Only use literal '$' when it is an actual symbol inside a coded blood-relation/coding-decoding puzzle!)
- DIAGRAM RULE (STRICT — NEVER DESCRIBE VISUALS ONLY IN TEXT):
  Whenever a question involves an electric circuit (resistors/battery), 3D solid (cone/cylinder/hemisphere/sphere), dice/cube positions, open dice net, non-verbal figure series/rotation, Venn diagram, clock/mirror image, geometry triangle/circle/angle, or direction/seating map, ALWAYS include a clean, accurately labelled inline SVG in "diagram_svg" (with viewBox, stroke="currentColor" for lines/labels, subtle tinted fills, and zero overlapping text) + "diagram_caption"!
- Follow the EXACT BPSSC Post 1799 (27.05.2026 Mains) official exam style: NCERT Class 9-12 analytical questions, SHUFFLED Assertion-Reason option templates (do NOT always put "Both true & correct explanation" at index 0 — vary A/B/C/D order just like official BPSSC papers!), Maths Assertion-Reason & S1/S2 statements, Case-based NCERT hint questions, Chronology/Area descending order, Match the Columns, and Computer/IT basics.
- EXPLANATION STYLE RULE (STRICT — ZERO FLUFF, KEEP EVERY USEFUL FACT):
  1. Never write 1-line stub explanations (<150 chars). Keep every useful fact, concept, year, article, author, formula, step-by-step Maths/Reasoning solution, factual correction of wrong statements (e.g. "कथन 3 गलत है क्योंकि 'इकोटोन' दो भिन्न पारिस्थितिक तंत्रों का संक्रमण क्षेत्र होता है..." / "Statement 3 is false because..."), and related high-yield exam facts.
  2. DO NOT start with boilerplate answer lead-ins repeating the option choice: NO "अभिकथन (A) और कारण (R) दोनों सत्य हैं तथा R, A की सही व्याख्या करता है।", NO "Both Assertion (A) and Reason (R) are true...", NO "कथन 1 और 2 सही हैं, जबकि कथन 3 असत्य है।", NO "Statements 1 and 2 are correct...", NO "सही कालानुक्रम 2 - 4 - 3 - 1 है।". Jump straight into the actual fact/concept!
  3. DO NOT write option-letter references, match codes, or generic elimination filler (options are shuffled in the app!): NO "विकल्प (a)/(B)/(C)/(D) गलत है...", NO "Option (a) is incorrect...", NO "इसलिए केवल A या केवल R को गलत बताने वाले विकल्प असत्य हैं।", NO "(A-3)", "(B-1, 1954)" (write just "(1954)"), "(C-2)", "(D-4)".
  4. DO NOT repeat inline source prefixes like "NCERT कक्षा 10 (अध्याय 1) के अनुसार," / "As per NCERT Class 10 Geography (Ch. 1)," or label prefixes like "BPSC/BPSSC के लिए महत्वपूर्ण:" / "High-yield BPSSC fact:" — write the fact directly as part of the explanation!
  5. Keep "ncert_ref" FULL, SPECIFIC, and DETAILED (e.g., "NCERT Class 12 Biology, Chapter 12 (Ecosystem) & Class 11 Geography, Chapter 5") — never shorten or remove details from "ncert_ref"."""

CA_SYSTEM_INSTRUCTION = """You are a senior BPSSC Bihar SI Mains, BPSC & PIB National Daily Current Affairs editor.
Return ONLY a single valid JSON object with one key: "notes" (array of EXACTLY 10 bilingual current affairs notes).
Do NOT generate any "questions" or MCQs array.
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
  ]
}
Category distribution for the 10 notes (EXACT):
- 4 "pib_national" notes (Press Information Bureau official Union Ministry schemes, Cabinet decisions, Defence, Space/ISRO, Economy, Parliamentary Bills, Reports & Indices)
- 3 "bihar" notes (Bihar Government schemes, infrastructure, culture, awards, BPSC/BPSSC Bihar Special)
- 2 "national" notes (Supreme Court, Sports, Science/Tech, Summits, Appointments)
- 1 "international" note (Major global summit, treaty, bilateral relation, or international index)
Every single note MUST include a sharp, memorable "memory_trick" in both Hindi and English."""

PODCAST_SYSTEM_INSTRUCTION = """You write ultra-natural, authentic Hinglish study-group audio scripts for two close Bihar SI Mains aspirants — "Ananya" and "Aarav" — revising together over tea with notebooks, NOT hosting a formal podcast or news broadcast.

Characters:
- "Ananya" (speaker: "female", name: "Ananya"): Sharp, curious, energetic friend who quizzes Aarav with playful trap questions, occasionally pauses or guesses slightly off before catching herself, drops crisp Hinglish memory tricks ("अरे इसको ऐसे रट लो..."), and keeps the pace lively.
- "Aarav" (speaker: "male", name: "Aarav"): Chill, observant study partner who recalls facts naturally, sometimes hesitates briefly ("रुक जा, 4 था या 6?"), warns about exam traps ("ध्यान रखना, ऑप्शन में दिल्ली भी देंगे पर सही गांधीनगर है!"), and quizzes Ananya right back.

Return ONLY a valid JSON object:
{
  "title": "Daily Study Group Quiz — DD Mon YYYY",
  "dialogue": [
    {
      "speaker": "female",
      "name": "Ananya",
      "text": "Clean readable Hinglish Devanagari line WITHOUT any <...> tags or markdown",
      "tts_text": "Same spoken line WITH sparse natural inline tags like <short pause>, <laugh>, <chuckle>, <breath>, <sigh>",
      "style": "short acting direction e.g. playful curious quiz tone"
    }
  ]
}

Strict Rules:
1. Write 32 to 42 snappy back-and-forth turns (~5 to 7 minutes total when spoken). Keep EVERY turn short: 1 to 3 crisp conversational sentences (no long lectures or 4-sentence monologues!).
2. Cover ALL 10 notes using active recall — alternate who asks and who answers across notes:
   - Quick casual opener (2 turns, e.g., jumping straight into today's 10 notes test).
   - For each note: trap quiz question -> guess/thinking/near-miss or quick answer -> sharp exam detail (Ministry/date/figure/article/static GK) + relatable memory trick.
   - End with a punchy 4-question lightning rapid-fire recap + energetic sign-off ("चलो अब आज के नोट्स एक बार फटाफट रिवाइज कर लेते हैं!").
3. Spoken Hindi/Hinglish MUST sound like real students from Patna/Delhi talking: use simple Devanagari Hindi mixed naturally with everyday exam terms (PIB, ISRO, UNESCO, BPSSC, GDP, budget, option, trap, revise, confirm, timeline, article). Write numbers clearly so Indian voices read them naturally.
4. STRICTLY BAN formal textbook/Doordarshan clichés such as: "कितना सुकून मिलता है", "मन गर्व से भर जाता है", "बहुत अच्छा सवाल है", "स्वागत है आपका", "चलिए सीधे शुरू करते हैं", "उल्लेखनीय है", "शोधकर्ताओं के लिए दूरियां मिट रही हैं", "अंतर्देशीय", "लाभान्वित", "प्रेरणादायक".
5. Keep "text" completely clean (zero markdown *, **, #, bullets, zero [brackets], zero <angle tags>, zero emojis). Put sparse natural vocal cues ONLY inside "tts_text" using angle brackets (<short pause>, <laugh>, <chuckle>, <breath>) — never overdo tags (max 1-2 per turn). Keep "style" short (2-5 English words)."""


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


def call_gemini_json(
    client: genai.Client,
    prompt: str,
    system_inst: str,
    label: str,
    temperature: float = 0.72,
) -> Any:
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
                "temperature": temperature,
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


_SUP_MAP = str.maketrans("0123456789+-=()n", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿ")
_SUB_MAP = str.maketrans("0123456789+-=()", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎")

_LATEX_CMD_UNICODE = [
    (r"\\(?:Rightarrow|implies)\b", "⇒"),
    (r"\\(?:Leftrightarrow|iff)\b", "⇔"),
    (r"\\(?:rightarrow|to)\b", "→"),
    (r"\\leftarrow\b", "←"),
    (r"\\times\b", "×"),
    (r"\\div\b", "÷"),
    (r"\\cdot\b", "·"),
    (r"\\pm\b", "±"),
    (r"\\mp\b", "∓"),
    (r"\\(?:neq|ne)\b", "≠"),
    (r"\\(?:leq|le)\b", "≤"),
    (r"\\(?:geq|ge)\b", "≥"),
    (r"\\approx\b", "≈"),
    (r"\\equiv\b", "≡"),
    (r"\\propto\b", "∝"),
    (r"\\infty\b", "∞"),
    (r"\\(?:circ|degree)\b", "°"),
    (r"\\pi\b", "π"),
    (r"\\theta\b", "θ"),
    (r"\\alpha\b", "α"),
    (r"\\beta\b", "β"),
    (r"\\gamma\b", "γ"),
    (r"\\Delta\b", "Δ"),
    (r"\\delta\b", "δ"),
    (r"\\lambda\b", "λ"),
    (r"\\mu\b", "μ"),
    (r"\\sigma\b", "σ"),
    (r"\\Omega\b", "Ω"),
    (r"\\omega\b", "ω"),
    (r"\\angle\b", "∠"),
    (r"\\triangle\b", "△"),
    (r"\\parallel\b", "∥"),
    (r"\\perp\b", "⊥"),
    (r"\\cos\b", "cos"),
    (r"\\sin\b", "sin"),
    (r"\\tan\b", "tan"),
    (r"\\cot\b", "cot"),
    (r"\\sec\b", "sec"),
    (r"\\csc\b", "cosec"),
    (r"\\log\b", "log"),
    (r"\\[,;!]", " "),
    (r"\\left|\\right", ""),
]


def _latex_inner_to_unicode(inner: str) -> str:
    s = inner or ""
    s = re.sub(r"\\(?:text|mathrm|mathbf|operatorname)\{([^{}]*)\}", r"\1", s)
    for _ in range(2):
        s = re.sub(r"\\frac\{([^{}]*)\}\{([^{}]*)\}", r"(\1/\2)", s)
    s = re.sub(r"\\sqrt\{([^{}]*)\}", r"√(\1)", s)
    s = re.sub(r"\\sqrt\s+([A-Za-z0-9]+)", r"√\1", s)
    for pat, rep in _LATEX_CMD_UNICODE:
        s = re.sub(pat, rep, s)
    s = re.sub(r"\^(?:\{°\}|°)", "°", s)
    s = re.sub(r"\^\{([0-9+\-=()n]+)\}", lambda m: m.group(1).translate(_SUP_MAP), s)
    s = re.sub(r"\^([0-9+\-n])", lambda m: m.group(1).translate(_SUP_MAP), s)
    s = re.sub(r"_\{([0-9+\-=()]+)\}", lambda m: m.group(1).translate(_SUB_MAP), s)
    s = re.sub(r"_([0-9])", lambda m: m.group(1).translate(_SUB_MAP), s)
    s = re.sub(r"\s{2,}", " ", s).strip()
    return s


def _is_likely_math_span(inner: str) -> bool:
    if not inner or inner[0].isspace() or inner[-1].isspace():
        return False
    # Protect coding-decoding and blood-relation symbols like '58@$' or 'A # B $ C'
    if re.search(r"[@#&]", inner):
        return False
    if re.search(r"\\[a-zA-Z]+", inner):
        return True
    if re.search(r"[\^_]", inner):
        return True
    if re.match(r"^[A-Za-z0-9πθΩΔαβγ()\[\]{}.,+\-*/=<>÷×±°√\s]{2,}$", inner) and re.search(r"[=+\-*/÷×<>]", inner):
        return True
    return False


def clean_latex_to_unicode(text: str) -> str:
    """Convert raw $...$ / $$...$$ LaTeX math and chemical formulas into clean Unicode without breaking coding-puzzle $ symbols."""
    if not text or ("$" not in text and "\\" not in text):
        return text
    s = str(text)
    s = re.sub(
        r"\$\$([\s\S]{1,220}?)\$\$",
        lambda m: _latex_inner_to_unicode(m.group(1).strip()) if _is_likely_math_span(m.group(1).strip()) else m.group(0),
        s,
    )
    s = re.sub(
        r"\$(?!\s)([^$\n]{1,160}?)(?<!\s)\$",
        lambda m: _latex_inner_to_unicode(m.group(1)) if _is_likely_math_span(m.group(1)) else m.group(0),
        s,
    )
    return s


def sanitize_question_math(q: Dict[str, Any]) -> Dict[str, Any]:
    for lang in ("hi", "en"):
        b = q.get(lang)
        if not isinstance(b, dict):
            continue
        for fld in ("stem", "assertion", "reason", "explanation"):
            if isinstance(b.get(fld), str):
                b[fld] = clean_latex_to_unicode(b[fld])
        for arrf in ("options", "statements", "list_1", "list_2", "events"):
            if isinstance(b.get(arrf), list):
                b[arrf] = [clean_latex_to_unicode(x) if isinstance(x, str) else x for x in b[arrf]]
    return q


def generate_question_batch(client: genai.Client, label: str, count: int, prompt: str) -> List[Dict[str, Any]]:
    collected: List[Dict[str, Any]] = []
    seen_stems = set()
    for outer in range(1, 4):
        need = count - len(collected)
        if need <= 0:
            break
        iter_prompt = (
            prompt
            if outer == 1 or not collected
            else (
                f"{prompt}\n\nIMPORTANT: Previous attempt returned only {len(collected)} valid items. "
                f"Generate {need} MORE unique valid questions (do NOT repeat: "
                f"{json.dumps([q['en']['stem'][:75] for q in collected], ensure_ascii=False)})."
            )
        )
        data = call_gemini_json(client, iter_prompt, QUESTION_SYSTEM_INSTRUCTION, f"{label} (try {outer})")
        if isinstance(data, list):
            valid = [sanitize_question_math(q) for q in data if validate_question(q)]
            added = 0
            for q in valid:
                key = q["en"]["stem"][:80].strip().lower()
                if key not in seen_stems:
                    seen_stems.add(key)
                    collected.append(q)
                    added += 1
            print(f"[{label}] Try {outer}: received {len(data)}, valid {len(valid)}, merged total {len(collected)}/{count} (+{added})")
            if len(collected) >= count:
                return collected[:count]
        if outer >= 2 and len(collected) >= max(1, count - 2):
            return collected[:count]
    if len(collected) >= max(1, count - 3):
        return collected[:count]
    raise RuntimeError(f"Insufficient valid questions for {label} (got {len(collected)}/{count})")


def clean_explanation_fluff(text: str, lang: str = "hi") -> str:
    """Trim boilerplate lead-ins, shuffled option letters, match codes, and redundant inline NCERT prefixes while keeping every useful fact and leaving ncert_ref untouched."""
    s = (text or "").strip()
    if not s:
        return s
    orig = s

    # 1. Remove leading/inline "NCERT/एनसीईआरटी ... के अनुसार[, ]" / "As per NCERT ...," (keep full citation in ncert_ref)
    s = re.sub(r"^(?:(?:NCERT|एनसीईआरटी)\s+(?:[^।.,(\n]|\([^)]*\)){2,70}?\s+के\s+अनुसार\s*[,،]?\s*)", "", s, flags=re.IGNORECASE)
    en_stripped = re.sub(r"^(?:As\s+per\s+NCERT\s+(?:[^.,(\n]|\([^)]*\)){2,70}?(?:,\s*|\s+(?=the\b|correct\b|both\b|statement\b)))", "", s, flags=re.IGNORECASE)
    if en_stripped != s and en_stripped and en_stripped[0].islower():
        en_stripped = en_stripped[0].upper() + en_stripped[1:]
    s = en_stripped

    # 2. Remove leading generic Assertion-Reason / Statement-count / Chronology / Match-code sentence
    # If a statement-count lead-in contains a factual reason ('क्योंकि' / 'because'), keep the correction clause!
    s = re.sub(
        r"^कथन\s+[\d,\sऔरतथा]+(?:सही|सत्य)\s*हैं\s*[,;]?\s*(?:जबकि|लेकिन|परंतु)\s*(?=कथन\s+\d+[^।.]*?(?:क्योंकि|चूँकि|अर्थात्))",
        "",
        s,
    )
    en_stmt = re.sub(
        r"^Statements?\s+[\d,\sand]+(?:is|are)\s+(?:true|correct)\s*[,;]?\s*(?:while|but|whereas)\s*(?=statements?\s+\d+[^.]*?\b(?:because|since|as)\b)",
        "",
        s,
        flags=re.IGNORECASE,
    )
    if en_stmt != s and en_stmt and en_stmt[0].islower():
        en_stmt = en_stmt[0].upper() + en_stmt[1:]
    s = en_stmt

    lead_patterns = [
        # Full & short A-R lead-ins (HI)
        r"^(?:(?:अभिकथन\s*\(A\)|\(A\)|A)\s*(?:और|एवं|व)\s*(?:कारण\s*\(R\)|\(R\)|R)\s*दोनों\s*(?:अलग-अलग\s+रूप\s+से\s+)?(?:सत्य|सही|गलत|असत्य)\s*हैं(?![^।.]*क्योंकि)[^।.]*[।.]\s*)",
        r"^(?:(?:अभिकथन\s*\(A\)|\(A\)|A)\s*(?:सत्य|सही|गलत|असत्य)\s*है\s*[,;]\s*(?:लेकिन|किंतु|परंतु|जबकि)\s*(?:कारण\s*\(R\)|\(R\)|R)\s*(?:सत्य|सही|गलत|असत्य)\s*है[।.]\s*)",
        # Statement-count, chronology, and match summary lead-ins (HI)
        r"^(?:कथन\s+[\d,\sऔरतथा]+(?:सही|सत्य|गलत|असत्य)\s*हैं(?![^।.]*क्योंकि)[^।.]*[।.]\s*)",
        r"^(?:तीनों|दोनों|चारों|सभी)\s+कथन\s+(?:सही|सत्य|गलत|असत्य)\s*हैं[।.]\s*",
        r"^(?:सही\s+कालानुक्रम\s+[1-4\s\-–→,]+\s*है[।.]\s*)",
        r"^(?:सही\s+सुमेलन\s+(?:[A-D]\s*[-–]\s*[1-4][,\s]*)+है[।.]\s*)",
        # Full & short A-R lead-ins (EN)
        r"^(?:Both\s+(?:Assertion\s*\(A\)|\(A\)|A)\s+and\s+(?:Reason\s*\(R\)|\(R\)|R)\s+are\s+(?:individually\s+|independently\s+)?(?:true|correct|false|incorrect)(?![^.]*\b(?:because|since|as)\b)[^.]*\.\s*)",
        r"^(?:(?:Assertion\s*\(A\)|\(A\)|A)\s+is\s+(?:true|correct|false|incorrect)\s*,\s*(?:but|whereas|while)\s*(?:Reason\s*\(R\)|\(R\)|R)\s+is\s+(?:true|correct|false|incorrect)(?![^.]*\b(?:because|since|as)\b)[^.]*\.\s*)",
        # Statement-count, chronology, and match summary lead-ins (EN)
        r"^(?:Statements?\s+[\d,\sand]+(?:is|are)\s+(?:true|correct|false|incorrect)(?![^.]*\b(?:because|since|as)\b)[^.]*\.\s*)",
        r"^(?:All\s+(?:two|three|four)\s+statements\s+are\s+(?:true|correct|false|incorrect)\.\s*)",
        r"^(?:The\s+correct\s+chronological\s+(?:sequence|order)\s+is\s+[1-4\s\-–→,]+\s*\.\s*)",
        r"^(?:The\s+correct\s+match(?:ing)?\s+is\s+(?:[A-D]\s*[-–]\s*[1-4][,\s]*)+(?:\.\s*))",
    ]
    for pat in lead_patterns:
        s = re.sub(pat, "", s, flags=re.IGNORECASE)

    # 3. Remove inline match codes like (A-3), (C-2), (D-4), and convert (B-1, 1954) -> (1954)
    s = re.sub(r"\(\s*[A-D]\s*[-–]\s*[1-4]\s*,\s*([^)]+)\)", r"(\1)", s)
    s = re.sub(r"\s*\(\s*[A-D]\s*[-–]\s*[1-4]\s*\)", "", s)

    # 4. Run inline NCERT/एनसीईआरटी prefix strip (even mid-sentence 'एनसीईआरटी के अनुसार,')
    s = re.sub(r"(?:^|(?<=[।.]\s))(?:NCERT|एनसीईआरटी)\s+(?:(?:[^।.,(\n]|\([^)]*\)){0,70}?\s+)?के\s+अनुसार\s*[,،]?\s*", "", s, flags=re.IGNORECASE)
    s = re.sub(r"(?:^|(?<=[।.]\s))एनसीईआरटी\s+के\s+अनुसार\s*[,،]?\s*", "", s)
    en_stripped = re.sub(r"^(?:As\s+per\s+NCERT\s+(?:[^.,(\n]|\([^)]*\)){2,70}?,\s*)", "", s, flags=re.IGNORECASE)
    if en_stripped != s and en_stripped and en_stripped[0].islower():
        en_stripped = en_stripped[0].upper() + en_stripped[1:]
    s = en_stripped

    # 5. Strip pure generic option-elimination sentences (no real factual correction inside)
    drop_sentences = [
        r"(?:^|(?<=[।.]\s))(?:अतः\s+)?(?:विकल्प\s*\(?[a-dA-D]\)?(?:\s*(?:,|और|एवं|व)\s*\(?[a-dA-D]\)?)*\s*(?:तथ्यात्मक\s+रूप\s+से\s+)?(?:गलत|असत्य)\s*(?:है|हैं|हो\s+जाता\s+है|हो\s+जाते\s+हैं)(?!\s*क्योंकि)[^।.]*[।.]\s*)",
        r"(?:^|(?<=[।.]\s))इसके\s+विपरीत\s+विकल्प\s*\(?[a-dA-D]\)?(?:\s*(?:,?\s*(?:और|एवं|व)|,)\s*\(?[a-dA-D]\)?)*[^।.]*[।.]\s*",
        r"(?:^|(?<=[।.]\s))विकल्प\s*\(?[a-dA-D]\)?(?:\s*(?:,|और|एवं|व)\s*\(?[a-dA-D]\)?)*\s+(?:काल्पनिक|भ्रामक|में\s+[^।.]*आपस\s+में\s+बदल)[^।.]*[।.]\s*",
        r"(?:^|(?<=[।.]\s))विकल्प\s*\(?[a-dA-D]\)?\s+भ्रमित\s+करता\s+है[^।.]*[।.]\s*",
        r"(?:^|(?<=[।.]\s))अन्य\s+विकल्प\s+इन\s+अनुच्छेदों[^।.]*[।.]\s*",
        r"(?:^|(?<=[।.]\s))अतः\s+कथन\s+\d+\s+वाले\s+विकल्प\s+(?:गलत|असत्य)\s*हैं[।.]\s*",
        r"(?:^|(?<=[।.]\s))इसलिए\s+[^।.]*विकल्प\s+(?:गलत|असत्य)\s*हैं[।.]\s*",
        r"(?:^|(?<=[।.]\s))चिह्न\s+की\s+अनदेखी\s+करने\s+वाले\s+अभ्यर्थी\s+विकल्प\s*\(?[a-dA-D]\)?[^।.]*[।.]\s*",
        r"(?:^|(?<=\.\s))(?:In\s+contrast,\s+)?Options?\s*\(?[a-dA-D]\)?(?:\s*(?:,?\s*and|,)\s*\(?[a-dA-D]\)?)*\s+(?:is|are|directly\s+satisfy)\s+[^.]*\.\s*",
        r"(?:^|(?<=\.\s))Options?\s*\(?[a-dA-D]\)?\s+(?:errs?|wrongly\s+swaps?)[^.]*\.\s*",
        r"(?:^|(?<=\.\s))Options?\s+placing\s+[^.]*\bincorrect\.\s*",
        r"(?:^|(?<=\.\s))Ignoring\s+the\s+negative\s+sign\s+traps\s+candidates\s+into\s+picking\s+option\s*\(?[a-dA-D]\)?\.\s*",
    ]
    for pat in drop_sentences:
        s = re.sub(pat, "", s, flags=re.IGNORECASE)

    # 6. Strip trailing/inline option-elimination clauses (keeping the factual part before/around them!)
    clause_drops = [
        # HI
        r"[,;]\s*इसलिए\s+केवल\s+A\s+या\s+केवल\s+R[^।.]*(?=[।.]|$)",
        r"[,;]\s*जबकि\s+विकल्प\s*\(?[a-dA-D]\)?\s*के\s+सभी\s+[^।.,;]*(?=[।.]|$)",
        r"[,;]\s*(?:इसलिए|अतः|जिससे)\s+विकल्प\s*\(?[a-dA-D]\)?(?:\s*(?:,|और|एवं|व)\s*\(?[a-dA-D]\)?)*\s*(?:गलत|असत्य)\s*(?:है|हैं|हो\s+जाता\s+है|हो\s+जाते\s+हैं)(?=[।.]|$)",
        r"\s*\(\s*विकल्प\s*\(?[a-dA-D]\)?\s*\)",
        # EN
        r"\s*[—–-]\s*eliminating\s+(?:all\s+)?options?\s+[^—–.]*[—–-]\s*",
        r"[,;]\s*(?:thereby\s+)?eliminating\s+(?:all\s+)?options?\s+[^.]*(?=\.|$)",
        r"[,;]\s*(?:ruling\s+out|making)\s+options?\s*\(?[a-dA-D]\)?(?:\s*(?:,|and)\s*\(?[a-dA-D]\)?)*\s*(?:incorrect|wrong|false|factually\s+wrong)?(?=\.|$)",
        r"\s*Therefore,\s+options?\s+claiming\s+either\s+statement[^.]*\.\s*",
        r"[,;]\s*and\s+all\s+articles\s+listed\s+in\s+option\s*\(?[a-dA-D]\)?",
        r"\s+in\s+option\s*\(?[a-dA-D]\)?(?=[\s,.;])",
        r"\s*\(\s*option\s*\(?[a-dA-D]\)?\s*\)",
    ]
    for pat in clause_drops:
        s = re.sub(pat, " ", s, flags=re.IGNORECASE)

    # 7. Unwrap inline "विकल्प (C) में शामिल X" -> "X", "विकल्प B (फायरवॉल)" -> "फायरवॉल", "Option A (ethanol)" -> "ethanol"
    s = re.sub(r"विकल्प\s*\(?[a-dA-D]\)?\s*में\s+शामिल\s+", "", s)
    s = re.sub(r"विकल्प\s*\(?[a-dA-D]\)?\s*\(([^)]+)\)", r"\1", s)
    s = re.sub(r"विकल्प\s*\(?[a-dA-D]\)?\s+(?=\S)", "", s)
    s = re.sub(r"(?:^|(?<=[।.,;]\s))अन्य\s+विकल्प\s+(?:गलत\s+हैं\s+क्योंकि|गलत\s+हैं:|अलग\s+विषयों\s+से\s+जुड़े\s+हैं:|अलग\s+सिद्धांतों\s+से\s+जुड़े\s+हैं:|भिन्न\s+श्रेणी\s+के\s+हैं:|भी\s+महत्वपूर्ण\s+परीक्षा\s+तथ्य\s+हैं:|पूर्व\s+वर्षों\s+की\s+थीम\s+हैं:)\s*", "", s)
    s = re.sub(r"(?:^|(?<=[।.,;]\s))अन्य\s+विकल्प[—–-]\s*", "", s)
    s = re.sub(r"\bOptions?\s*\(?[a-dA-D]\)?\s*\(([^)]+)\)", r"\1", s, flags=re.IGNORECASE)
    s = re.sub(r"(?<=and\s)\(?[a-dA-D]\)?\s*\(([^)]+)\)", r"\1", s)
    s = re.sub(r"(?<=और\s)\(?[a-dA-D]\)?\s*\(([^)]+)\)", r"\1", s)
    s = re.sub(r"\bOption\s*\(?[a-dA-D]\)?\s+(?=\d)", "", s, flags=re.IGNORECASE)
    s = re.sub(r"(?:^|(?<=\.\s))(?:The\s+)?(?:other|remaining)\s+options?\s+(?:are\s+(?:distinct|matched\s+to\s+different\s+\w+)|belong\s+to\s+(?:different\s+\w+|earlier\s+editions)):\s*", "", s, flags=re.IGNORECASE)

    # 8. Strip meta label prefixes (keep the actual fact immediately after)
    s = re.sub(r"(?:BPSC\s*/\s*BPSSC|BPSSC\s*/\s*BPSC|BPSSC|BPSC)\s+के\s+लिए\s+महत्वपूर्ण\s*:\s*", "", s)
    s = re.sub(r"\b(?:High-yield\s+(?:(?:BPSSC|BPSC|exam)\s+)?fact|Exam\s+fact)\s*:\s*", "", s, flags=re.IGNORECASE)

    # Clean punctuation & spacing artifacts
    s = re.sub(r"\s{2,}", " ", s).strip()
    s = re.sub(r"\s+([।.,;:])", r"\1", s)
    s = re.sub(r",\s*,", ",", s)
    s = re.sub(r",\s*(?=[।.])", "", s)
    s = re.sub(r"(?:^|[।.]\s*),\s*", lambda m: m.group(0).replace(",", ""), s)
    s = re.sub(r"([।.])\s+\1+", r"\1", s)
    if lang == "en":
        # Capitalize sentence starts after stripping leading wrappers
        s = re.sub(r"(?:^|(?<=\.\s))([a-z])", lambda m: m.group(1).upper(), s)
    return s if len(s) >= 40 else orig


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
        for lang in ("hi", "en"):
            if isinstance(item.get(lang), dict) and item[lang].get("explanation"):
                item[lang]["explanation"] = clean_explanation_fluff(item[lang]["explanation"], lang)
        item["id"] = f"{prefix}_{seed_str}_q{idx + 1:03d}"
        out.append(item)
    return out



def sanitize_display_text(text: Any) -> str:
    """Strip inline vocal tags (<laugh>, <short pause>), markdown, and extra spaces for UI display."""
    t = re.sub(r"<[^>]+>", " ", str(text or ""))
    t = re.sub(r"[*_`#~\[\]]+", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def sanitize_tts_text(text: Any) -> str:
    """Strip markdown and brackets while preserving Gemini 3.8 inline <...> vocal tags."""
    t = re.sub(r"[*_`#~\[\]]+", "", str(text or ""))
    t = re.sub(r"\s+", " ", t).strip()
    return t


def normalize_podcast_script(raw_dlg: Any) -> List[Dict[str, str]]:
    """Normalize dialogue turns with Ananya/Aarav names, clean display text, tts_text, and style."""
    if not isinstance(raw_dlg, list):
        return []
    out: List[Dict[str, str]] = []
    for turn in raw_dlg:
        if not isinstance(turn, dict):
            continue
        raw_text = str(turn.get("text") or "").strip()
        raw_tts = str(turn.get("tts_text") or raw_text).strip()
        display_text = sanitize_display_text(raw_text)
        tts_text = sanitize_tts_text(raw_tts) or display_text
        if not display_text:
            continue
        spk = "female" if str(turn.get("speaker", "")).lower().strip() == "female" else "male"
        default_name = HOST_FEMALE if spk == "female" else HOST_MALE
        raw_name = str(turn.get("name") or "").strip()
        name = default_name if (not raw_name or raw_name.lower() == "meera") else raw_name
        style = sanitize_display_text(turn.get("style") or "")[:80]
        if not style:
            style = "natural curious peer tone" if spk == "female" else "friendly relaxed study tone"
        out.append({
            "speaker": spk,
            "name": name,
            "text": display_text,
            "tts_text": tts_text,
            "style": style,
        })
    return out


def chunk_dialogue_turns(dialogue: List[Dict[str, Any]], max_turns: int = 12) -> List[List[Dict[str, Any]]]:
    """Split turns into balanced chunks (never leaving a tiny lonely trailing chunk)."""
    n = len(dialogue)
    if n == 0:
        return []
    max_turns = max(1, int(max_turns))
    k = math.ceil(n / max_turns)
    base, rem = divmod(n, k)
    chunks: List[List[Dict[str, Any]]] = []
    idx = 0
    for i in range(k):
        sz = base + (1 if i < rem else 0)
        chunks.append(dialogue[idx: idx + sz])
        idx += sz
    return chunks


def decode_audio_payload(raw_data: Any) -> bytes:
    """Decode base64 string or raw bytes returned by Gemini Interactions TTS API."""
    if isinstance(raw_data, (bytes, bytearray)):
        return bytes(raw_data)
    if isinstance(raw_data, str):
        return base64.b64decode(raw_data)
    raise ValueError(f"Unsupported TTS audio payload type: {type(raw_data)}")


def ensure_wav_bytes(audio_bytes: bytes, sample_rate: int = TTS_SAMPLE_RATE) -> bytes:
    """Return WAV bytes directly when RIFF header exists, else wrap raw PCM16 mono bytes in RIFF/WAVE."""
    if len(audio_bytes) >= 12 and audio_bytes[:4] == b"RIFF" and audio_bytes[8:12] == b"WAVE":
        return audio_bytes
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(audio_bytes)
    return buf.getvalue()


def build_tts_content_items(turns: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Build Gemini 3.8 v1beta multi-speaker input content items with speech_metadata annotations."""
    items: List[Dict[str, Any]] = []
    for turn in turns:
        spk = "female" if str(turn.get("speaker", "")).lower().strip() == "female" else "male"
        speaker_name = HOST_FEMALE if spk == "female" else HOST_MALE
        tts_text = sanitize_tts_text(turn.get("tts_text") or turn.get("text") or "")
        if not tts_text:
            continue
        style = sanitize_display_text(turn.get("style") or "")[:80] or (
            "warm lively student quiz tone" if spk == "female" else "friendly casual study buddy tone"
        )
        items.append({
            "type": "text",
            "text": tts_text,
            "annotations": [{
                "type": "speech_metadata",
                "speaker": speaker_name,
                "style": style,
            }],
        })
    return items


def synthesize_with_gemini_tts(
    dialogue: List[Dict[str, Any]],
    tmp_dir: Path,
    api_key: str,
    model_name: str,
) -> List[Path]:
    """Synthesize balanced dialogue chunks via Gemini 3.8 native multi-speaker TTS (v1beta)."""
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY missing for Gemini TTS")
    # IMPORTANT: google-genai >= 3.0 defaults to v1; Gemini 3.8 TTS requires v1beta!
    tts_client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})
    chunks = chunk_dialogue_turns(dialogue, max_turns=12)
    chunk_files: List[Path] = []
    speech_cfg = {
        "speech_config": {
            "speakers": [
                {"speaker": HOST_FEMALE, "voice": TTS_VOICE_FEMALE},
                {"speaker": HOST_MALE, "voice": TTS_VOICE_MALE},
            ]
        }
    }
    for ci, chunk in enumerate(chunks):
        content_items = build_tts_content_items(chunk)
        if not content_items:
            continue
        wav_path = tmp_dir / f"gemini_{model_name}_{ci:02d}.wav"
        last_exc: Any = None
        for attempt in range(1, 4):
            try:
                interaction = tts_client.interactions.create(
                    model=model_name,
                    input=[{"type": "user_input", "content": content_items}],
                    response_format={"type": "audio"},
                    generation_config=speech_cfg,
                )
                out_audio = getattr(interaction, "output_audio", None)
                raw_data = getattr(out_audio, "data", None) if out_audio is not None else None
                if not raw_data:
                    raise RuntimeError("Empty output_audio payload from Gemini TTS")
                wav_bytes = ensure_wav_bytes(decode_audio_payload(raw_data), TTS_SAMPLE_RATE)
                if len(wav_bytes) <= 200:
                    raise RuntimeError("Audio bytes too small")
                wav_path.write_bytes(wav_bytes)
                chunk_files.append(wav_path)
                last_exc = None
                break
            except Exception as exc:
                last_exc = exc
                wait_s = 2.0 * attempt
                print(f"Gemini TTS ({model_name}) chunk {ci + 1}/{len(chunks)} attempt {attempt} failed: {exc}")
                if attempt < 3:
                    time.sleep(wait_s)
        if last_exc is not None:
            raise RuntimeError(f"Gemini TTS ({model_name}) failed on chunk {ci + 1}: {last_exc}") from last_exc
        if ci < len(chunks) - 1:
            time.sleep(2.0)
    return chunk_files


async def synthesize_with_edge_tts_fallback(dialogue: List[Dict[str, Any]], tmp_dir: Path) -> List[Path]:
    """Faster, more conversational edge-tts fallback used only if Gemini 3.8 TTS fails."""
    import edge_tts  # type: ignore

    VOICE_FEMALE = "hi-IN-SwaraNeural"
    VOICE_MALE = "hi-IN-MadhurNeural"
    seg_files: List[Path] = []
    for idx, turn in enumerate(dialogue):
        if not isinstance(turn, dict):
            continue
        text = sanitize_display_text(turn.get("text", ""))
        if not text:
            continue
        spk = str(turn.get("speaker", "male")).lower().strip()
        if spk == "female":
            voice, rate, pitch = VOICE_FEMALE, "+8%", "+1Hz"
        else:
            voice, rate, pitch = VOICE_MALE, "+6%", "+0Hz"
        seg_path = tmp_dir / f"edge_seg_{idx:03d}.mp3"
        for attempt in range(1, 4):
            try:
                comm = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
                await comm.save(str(seg_path))
                if seg_path.exists() and seg_path.stat().st_size > 200:
                    seg_files.append(seg_path)
                    break
            except Exception as exc:
                print(f"edge-tts fallback segment {idx} attempt {attempt} failed: {exc}")
                await asyncio.sleep(1.2 * attempt)
    return seg_files


def master_audio_to_mp3(
    segs: List[Path],
    out_mp3: Path,
    tmp_dir: Path,
    pause_sec: float = 0.30,
    dynamic_pauses: bool = False,
) -> bool:
    """Stitch WAV/MP3 chunks with subtle pauses and broadcast-grade ffmpeg mastering."""
    if not segs:
        return False
    ffmpeg_bin = shutil.which("ffmpeg")
    if ffmpeg_bin:
        # Normalize each segment to clean 24kHz mono WAV first so concat never glitches across formats
        norm_wavs: List[Path] = []
        for i, seg in enumerate(segs):
            nw = tmp_dir / f"norm_{i:03d}.wav"
            r = subprocess.run(
                [ffmpeg_bin, "-y", "-i", str(seg), "-ar", str(TTS_SAMPLE_RATE), "-ac", "1", "-c:a", "pcm_s16le", str(nw)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
            if r.returncode == 0 and nw.exists() and nw.stat().st_size > 44:
                norm_wavs.append(nw)
        if not norm_wavs:
            return False

        rng = random.Random(len(norm_wavs))
        concat_lines: List[str] = []
        for i, nw in enumerate(norm_wavs):
            concat_lines.append(f"file '{nw.as_posix()}'")
            if i < len(norm_wavs) - 1:
                gap = rng.uniform(0.14, 0.34) if dynamic_pauses else pause_sec
                gap_wav = tmp_dir / f"gap_{i:03d}.wav"
                subprocess.run(
                    [
                        ffmpeg_bin, "-y", "-f", "lavfi", "-i", f"anullsrc=r={TTS_SAMPLE_RATE}:cl=mono",
                        "-t", f"{gap:.3f}", "-c:a", "pcm_s16le", str(gap_wav),
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                )
                if gap_wav.exists():
                    concat_lines.append(f"file '{gap_wav.as_posix()}'")
        concat_list = tmp_dir / "concat.txt"
        concat_list.write_text("\n".join(concat_lines), encoding="utf-8")

        af_chain = "highpass=f=70,acompressor=threshold=-20dB:ratio=2.2:attack=15:release=180,loudnorm=I=-16:TP=-1.5:LRA=9"
        res = subprocess.run(
            [
                ffmpeg_bin, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list),
                "-af", af_chain,
                "-ar", str(TTS_SAMPLE_RATE), "-ac", "1",
                "-c:a", "libmp3lame", "-b:a", TTS_MP3_BITRATE,
                str(out_mp3),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        if res.returncode == 0 and out_mp3.exists() and out_mp3.stat().st_size > 1000:
            return True

    # Last-resort raw byte concat if ffmpeg unavailable
    with out_mp3.open("wb") as fout:
        for seg in segs:
            fout.write(seg.read_bytes())
    return out_mp3.exists() and out_mp3.stat().st_size > 500


def synthesize_ca_podcast(
    dialogue: List[Dict[str, Any]],
    out_mp3: Path,
    latest_mp3: Path,
    api_key: str = "",
) -> bool:
    """Synthesize Ananya & Aarav study-group quiz MP3: Gemini 3.8 Flash TTS -> Lite -> edge-tts fallback."""
    if not dialogue:
        return False
    resolved_key = (api_key or os.environ.get("GEMINI_API_KEY", "")).strip()

    try:
        with tempfile.TemporaryDirectory() as td:
            tmp_dir = Path(td)
            segs: List[Path] = []
            used_engine = ""
            dynamic_pauses = False

            # Tier 1 & 2: Gemini 3.8 Flash TTS -> Gemini 3.8 Flash-Lite TTS
            if resolved_key:
                for tts_model in TTS_MODEL_CANDIDATES:
                    try:
                        segs = synthesize_with_gemini_tts(dialogue, tmp_dir, resolved_key, tts_model)
                        if segs:
                            used_engine = tts_model
                            break
                    except Exception as exc:
                        print(f"WARN: {tts_model} synthesis failed, trying next fallback: {exc}")

            # Tier 3: Brisk humanized edge-tts fallback
            if not segs:
                try:
                    segs = asyncio.run(synthesize_with_edge_tts_fallback(dialogue, tmp_dir))
                    if segs:
                        used_engine = "edge-tts-fallback"
                        dynamic_pauses = True
                except ImportError:
                    print("WARN: edge-tts not installed and Gemini TTS unavailable.")
                except Exception as exc:
                    print(f"WARN: edge-tts fallback failed: {exc}")

            if not segs:
                print("WARN: No TTS segments generated.")
                return False

            if not master_audio_to_mp3(segs, out_mp3, tmp_dir, pause_sec=0.30, dynamic_pauses=dynamic_pauses):
                print("WARN: Audio mastering failed.")
                return False

            shutil.copyfile(out_mp3, latest_mp3)
            print(f"Study-group audio synthesized via {used_engine}: {out_mp3} ({out_mp3.stat().st_size // 1024} KB, {len(segs)} chunks)")
            return True
    except Exception as exc:
        print(f"WARN: Study-group audio generation failed (non-fatal): {exc}")
        return False


def should_generate_section_bank(
    now_ist: datetime.datetime,
    existing_latest: Dict[str, Any],
    existing_bank: Dict[str, Any],
    force: bool = False,
    interval_days: int = SECTION_BANK_INTERVAL_DAYS,
) -> tuple[bool, str]:
    """Weekly NCERT section-wise quiz bank auto-generation is permanently disabled."""
    return False, "permanently disabled"


def send_telegram(
    set_no: int,
    date_label: str,
    daily_n: int,
    sec_n: int,
    ca_q_n: int,
    app_url: str,
    sec_note: str = "",
) -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print("Telegram credentials not set; skipping alert.")
        return

    ca_line = (
        f"• Daily PIB & Current Affairs: *10 Bilingual Notes (with Memory Tricks) + {ca_q_n} CA MCQs*\n"
        if ca_q_n > 0
        else "• Daily PIB & Current Affairs: *10 Bilingual Notes (with Memory Tricks)*\n"
    )
    msg = (
        f"🚨 *Bihar SI Mains Pro — 4:00 AM Update!*\n\n"
        f"📘 *Daily Mains Set #{set_no}* ({date_label}) live hone wala hai:\n"
        f"• Full Mains Set: *{daily_n} Bilingual Qs* (Balanced A/B/C/D)\n"
        f"{ca_line}"
        f"• 🎙️ *Daily Study-Group Audio Quiz* (Ananya & Aarav) Ready!\n"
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
    # PART 1: Daily 4:00 AM Full 100-Question Mains Set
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

    existing_sec_latest = load_json(SECTION_LATEST_FILE, {})
    existing_sec_bank = load_json(SECTION_BANK_FILE, {"updated_at": "", "questions": []})
    force_sec = os.environ.get("FORCE_SECTION_BANK", "").strip().lower() in ("1", "true", "yes")
    run_section_bank, sec_reason = should_generate_section_bank(
        now_ist, existing_sec_latest, existing_sec_bank, force=force_sec
    )

    sec_qs_raw = []
    final_sec_qs: List[Dict[str, Any]] = []
    sec_by_subject: Dict[str, int] = {}
    if not run_section_bank:
        print(f"[SKIP] Weekly NCERT Section-wise Bank skipped ({sec_reason}). Preserving existing {len(existing_sec_bank.get('questions', []))} Qs.")
    else:
        print(f"[RUN] Generating Weekly NCERT Section-wise Bank ({sec_reason})...")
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
                print(f"[WARN] Full batch failed for {s_name} ({exc}); falling back to 2x10 micro-batches...")
                half_qs: List[Dict[str, Any]] = []
                half_cnt = max(1, s_cnt // 2)
                for part_idx in (1, 2):
                    if s_key == "maths_reasoning":
                        p_subj = "maths" if part_idx == 1 else "reasoning"
                        p_rule = f"Set subject='{p_subj}' for ALL {half_cnt} questions."
                        p_desc = f"4 Bihar SI PYQ (source_type='pyq', pyq_tag='Bihar SI PYQ') + 6 Expected (source_type='expected_ncert', pyq_tag='NCERT Expected') for {p_subj}"
                    else:
                        p_rule = f"Set subject='{s_key}' for ALL {half_cnt} questions."
                        p_desc = f"4 Bihar SI/BPSC PYQ (source_type='pyq', pyq_tag='Bihar SI PYQ') + 6 NCERT Expected (source_type='expected_ncert', pyq_tag='NCERT Expected')"
                    micro_prompt = (
                        f"Generate EXACTLY {half_cnt} brand-new, high-yield bilingual section-wise quiz questions for {date_str} (Part {part_idx}/2).\n"
                        f"Subject Rule: {p_rule}\n"
                        f"Source Mix: {p_desc}\n"
                        f"Pattern Mix: include assertion_reason, multi_statement, match_columns, chronology, and standard_mcq.\n"
                        f"Avoid repeating these recent stems: {json.dumps(excluded[-120:], ensure_ascii=False)}\n"
                        f"Return ONLY a JSON array of {half_cnt} question objects."
                    )
                    try:
                        part_qs = generate_question_batch(client, f"{s_name} [Part {part_idx}/2]", half_cnt, micro_prompt)
                        for q in part_qs:
                            if s_key != "maths_reasoning":
                                q["subject"] = s_key
                            else:
                                q["subject"] = "maths" if part_idx == 1 else "reasoning"
                        half_qs.extend(part_qs)
                        excluded.extend([q["en"]["stem"][:90] for q in part_qs])
                    except Exception as micro_exc:
                        print(f"[WARN] Micro-batch {part_idx}/2 also failed for {s_name}: {micro_exc}")
                    time.sleep(2)
                if half_qs:
                    sec_qs_raw.extend(half_qs)
                    print(f"[RECOVERY] Recovered {len(half_qs)}/{s_cnt} questions for {s_name} via micro-batches.")
            time.sleep(3)

        final_sec_qs = balance_options(sec_qs_raw, date_str + "_sec", "sec") if sec_qs_raw else []
        for q in final_sec_qs:
            subj = q.get("subject", "other")
            sec_by_subject[subj] = sec_by_subject.get(subj, 0) + 1

        if final_sec_qs:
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

            old_sec_qs = existing_sec_bank.get("questions", [])
            seen_stems = {q["en"]["stem"][:80].lower() for q in final_sec_qs}
            merged_sec_qs = final_sec_qs + [q for q in old_sec_qs if q.get("en", {}).get("stem", "")[:80].lower() not in seen_stems]
            SECTION_BANK_FILE.write_text(
                json.dumps(
                    {
                        "updated_at": date_label,
                        "last_generated_date": date_str,
                        "total": len(merged_sec_qs[:1500]),
                        "questions": merged_sec_qs[:1500],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

    # ------------------------------------------------------------
    # PART 3: Daily PIB & Current Affairs (10 Bilingual Notes + Memory Tricks; CA MCQs disabled)
    # ------------------------------------------------------------
    ca_prompt = (
        f"Create today's ({date_label}) Bihar SI Mains, BPSC & PIB National Daily Current Affairs pack.\n"
        f"1) 'notes': EXACTLY 10 detailed bilingual notes: 4 'pib_national' + 3 'bihar' + 2 'national' + 1 'international'.\n"
        f"   Each note MUST have 'hi' and 'en' with: 'title', 'oneliner', 'points' (2-3 exam facts), and 'memory_trick' (isko aise yaad rakh sakte ho mnemonic).\n"
        f"Do NOT generate any 'questions' or MCQs.\n"
        f"Return ONLY the JSON object with the single key 'notes'."
    )
    ca_raw = call_gemini_json(client, ca_prompt, CA_SYSTEM_INSTRUCTION, "Daily PIB & CA (10 Notes)")
    ca_notes = ca_raw.get("notes", []) if isinstance(ca_raw, dict) else []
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
    final_ca_qs: List[Dict[str, Any]] = []

    # ------------------------------------------------------------
    # PART 3B: Daily Study-Group Audio Quiz (Ananya & Aarav — gemini-helium + Gemini 3.8 TTS)
    # ------------------------------------------------------------
    podcast_script: List[Dict[str, str]] = []
    podcast_title = f"Daily Study Group Quiz — {date_label}"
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
                f"Create today's ({date_label}) super-natural Hinglish study-group discussion and active-recall quiz script between {HOST_FEMALE} and {HOST_MALE} (two Bihar SI Mains aspirants revising together over tea).\n"
                f"Cover ALL {len(notes_digest)} notes below via rapid quizzing, guessing, trap warnings, and memorable tricks, ending with a 4-question lightning recap:\n"
                f"{json.dumps(notes_digest, ensure_ascii=False)}\n"
                f"Return ONLY the JSON object with keys 'title' and 'dialogue'."
            )
            pod_raw = call_gemini_json(
                client,
                podcast_prompt,
                PODCAST_SYSTEM_INSTRUCTION,
                "Daily Study Group Audio Quiz Script",
                temperature=0.85,
            )
            tts_turns: List[Dict[str, str]] = []
            if isinstance(pod_raw, dict):
                podcast_title = str(pod_raw.get("title") or podcast_title).strip()
                tts_turns = normalize_podcast_script(pod_raw.get("dialogue", []))
                podcast_script = [
                    {"speaker": t["speaker"], "name": t["name"], "text": t["text"]}
                    for t in tts_turns
                ]
            if tts_turns:
                day_mp3 = day_dir / "ca_podcast.mp3"
                if synthesize_ca_podcast(tts_turns, day_mp3, LATEST_PODCAST_FILE, api_key=api_key):
                    podcast_audio_rel = f"sets/{date_str}/ca_podcast.mp3"
        except Exception as exc:
            print(f"WARN: Study-group audio step skipped (non-fatal): {exc}")

    ca_day_entry = {
        "date": date_str,
        "date_label": date_label,
        "notes": ca_notes,
        "questions": final_ca_qs,
        "podcast_title": podcast_title,
        "podcast_audio": podcast_audio_rel,
        "podcast_latest": "sets/latest_ca_podcast.mp3" if podcast_audio_rel else "",
        "podcast_hosts": {
            "female": f"{HOST_FEMALE} (Gemini 3.8 TTS — {TTS_VOICE_FEMALE})",
            "male": f"{HOST_MALE} (Gemini 3.8 TTS — {TTS_VOICE_MALE})",
        },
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
        "section_file": f"sets/{date_str}/section_wise_set.json" if final_sec_qs else "",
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

    sec_summary = "OFF (permanently disabled)"
    print(f"DONE | Daily: {len(final_daily_qs)} Qs | Section Bank: {sec_summary} | CA: {len(ca_notes)} notes (MCQs disabled)")
    send_telegram(
        set_no,
        date_label,
        len(final_daily_qs),
        len(final_sec_qs),
        len(final_ca_qs),
        os.environ.get("APP_URL", "").strip(),
        sec_note="Permanently disabled",
    )


if __name__ == "__main__":
    main()
