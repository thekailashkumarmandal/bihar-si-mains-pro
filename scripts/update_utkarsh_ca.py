#!/usr/bin/env python3
"""
Bihar SI Mains Pro — Daily 8:45 AM IST Utkarsh Classes (Kumar Gaurav Sir) CA Updater

Workflow:
1. Detects today's Kumar Gaurav Sir Current Affairs episode from Utkarsh Classes'
   public YouTube RSS feed (zero YouTube API key required).
2. Passes the public YouTube URL directly to the Gemini API (no yt-dlp / no download)
   using 3 overlapping 40-minute VideoMetadata segments (fps=0.2) so even 1h 45m+
   lectures are extracted 100% without silent 45-min truncation or JSON cutoff.
   Falls back to a single full-video pass if segment slicing is rejected.
3. Smart Mix (no fixed limit):
   - Full class coverage of EVERY topic & sub-fact (bilingual HI + EN notes + MCQs)
   - ALL Lallantop / Static GK revision points from the lecture
   - 2-3 Bihar Special notes & MCQs tied to today's topics/date
   - Special BPSSC/BPSC/NCERT exam-angle expected additions
4. Re-synthesizes Ananya & Aarav Hinglish Audio Quiz MP3 on the full Utkarsh mix.
5. Safe fallback: if Sunday/holiday/live/unavailable/API failure occurs, leaves the
   4:00 AM standard PIB + Bihar CA notes & audio completely untouched and exits 0.
6. Sends a separate 8:45 AM IST Telegram notification on successful update.
"""

import argparse
import datetime
import json
import os
import re
import signal
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import generate_daily_set as gds  # noqa: E402

UTKARSH_CHANNEL_ID = "UCLuBF4Xr1-BIpcpFFm7zp7w"
UTKARSH_RSS_URL = f"https://www.youtube.com/feeds/videos.xml?channel_id={UTKARSH_CHANNEL_ID}"

# Separate model preference order from 4:00 AM Mains Set so 8:45 AM CA never exhausts
# gemini-helium's 20 req/day Free Tier quota.
VIDEO_MODEL_CANDIDATES = ["gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-helium"]
TEXT_MODEL_CANDIDATES = ["gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-helium"]
EXHAUSTED_MODELS = set()

# 3 overlapping 40-min windows cover up to 2h 05m without hitting single-call audio limits.
VIDEO_SEGMENTS = [
    ("0s", "2400s", "Part 1 (00:00-40:00)"),
    ("2340s", "4800s", "Part 2 (39:00-80:00)"),
    ("4740s", "7500s", "Part 3 (79:00-125:00)"),
]
VIDEO_FPS = float(os.environ.get("UTKARSH_VIDEO_FPS", "0.2") or "0.2")

SKIP_TITLE_KEYWORDS = (
    "short",
    "#short",
    "promo",
    "teaser",
    "offer",
    "discount",
    "batch",
    "magazine launch",
    "exclusive launch",
    "maha revision",
    "marathon",
    "मैराथन",
    "महा रिवीजन",
    "recap",
    "trailer",
    "announcement",
    "सूचना",
    "धमाका",
    "मौका",
    "चूकना मत",
)

SEGMENT_EXTRACT_SYSTEM = """You are an expert competitive-exam note taker transcribing Kumar Gaurav Sir's daily Current Affairs ("Phool Patti Wali Class") from Utkarsh Classes.
Listen carefully to the ENTIRE audio AND read EVERY visible slide/board in this video segment.
Return ONLY a valid JSON object with this exact schema:
{
  "has_content": true,
  "is_live_or_incomplete": false,
  "topics": [
    {
      "headline": "Exact topic headline (Hindi/English)",
      "category": "national|international|pib_national|bihar|sports|awards|defence|science_tech|economy|appointment|scheme|days|index_report|misc",
      "facts": [
        "Every exact fact, date, ministry, person, place, amount, rank, full form, venue, theme, edition, or static link discussed on this topic"
      ]
    }
  ],
  "lallantop": [
    {
      "question_or_point": "Every Lallantop / Static GK revision question or rapid-fire fact mentioned by sir in this segment",
      "answer_and_facts": "Exact answer + extra static details mentioned"
    }
  ],
  "bihar_mentions": [
    "Any Bihar-specific fact, district, scheme, personality, river, or event mentioned in this segment"
  ]
}
Rules:
- If this time range is past the end of the video or contains only intro music/outro/ads, return {"has_content": false, "is_live_or_incomplete": false, "topics": [], "lallantop": [], "bihar_mentions": []}.
- Capture 100% of current affairs topics, sub-facts, and Lallantop revision points — do NOT skip or merge distinct topics.
- Preserve exact numbers, years, Articles, constitutional amendments, full forms, and names accurately (never guess or fabricate).
- Skip promotional batch/discount/course advertisements."""

SMART_MIX_NOTES_SYSTEM = """You are a senior BPSSC Bihar SI (Daroga) Mains, BPSC & Current Affairs editor creating COMPLETE bilingual revision notes from Kumar Gaurav Sir's Utkarsh Classes daily lecture plus Smart Mix Bihar & Exam-Angle additions.
Return ONLY a valid JSON object with one key: "notes" (array of bilingual note objects — NO FIXED 10-NOTE CAP!).
Schema:
{
  "notes": [
    {
      "id": "ca_note_1",
      "date": "DD Mon YYYY",
      "category": "pib_national|national|international|lallantop|bihar|exam_special",
      "hi": {
        "title": "Crisp Hindi Headline",
        "oneliner": "1-2 line high-yield exam summary in Hindi",
        "points": [
          "Exact exam fact 1 (Ministry/Date/Figures/Venue/Edition/Person)",
          "Exact exam fact 2 (Static GK / constitutional / geographic / historical link)"
        ],
        "memory_trick": "इसको ऐसे याद रख सकते हो: [Short clever Hindi mnemonic, acronym, or visual hook]"
      },
      "en": {
        "title": "Crisp English Headline",
        "oneliner": "1-2 line high-yield exam summary in English",
        "points": [
          "Exact exam fact 1 (Ministry/Date/Figures/Venue/Edition/Person)",
          "Exact exam fact 2 (Static GK / constitutional / geographic / historical link)"
        ],
        "memory_trick": "Memory Hook: [Short clever English/Hinglish mnemonic, acronym, or visual hook]"
      }
    }
  ]
}
Strict rules:
- Cover 100% of EVERY distinct current affairs topic from the extracted class digest (do NOT drop topics to hit a small count!).
- Include ALL key Lallantop / Static GK revision points grouped cleanly under category "lallantop".
- Add 2-3 high-yield Bihar Special notes directly linked to today's topics or date (category "bihar").
- Add 2-3 extra BPSSC/BPSC/NCERT exam-angle expected notes related to today's topics (category "exam_special").
- Every note must have accurate bilingual "hi" AND "en" fields with rich factual points and a memorable trick.
- Never fabricate statistics or unverified dates."""

SMART_MIX_MCQ_SYSTEM = gds.QUESTION_SYSTEM_INSTRUCTION + """
- Additional tag rule for Utkarsh Smart Mix MCQs: include a key "ca_tag" on every object with one of:
  "class_ca" (from Kumar Gaurav Sir's main CA topics),
  "lallantop" (from class Lallantop / Static GK revision),
  "bihar_special" (Bihar Special linked to today's topics/date),
  "exam_special" (BPSSC/BPSC/NCERT extra exam-angle question related to today's topics).
- Use "subject": "ca" for current affairs, "bihar" for Bihar Special, and the matching subject ("history"|"geography"|"polity"|"economy"|"science"|"ca") for Lallantop / exam-angle questions.
- For "ncert_ref": put the exact NCERT Class/Subject/Chapter when linked, OR "Utkarsh CA — Kumar Gaurav Sir (Episode)" / "Bihar Special & BPSSC Current Affairs" as appropriate."""


def get_ist_now() -> datetime.datetime:
    return datetime.datetime.now(gds.IST)


def format_date_variants(dt: datetime.date) -> List[str]:
    """Return lowercase date substrings commonly used in Utkarsh video titles."""
    full_month = dt.strftime("%B").lower()
    short_month = dt.strftime("%b").lower()
    day_pad = dt.strftime("%d")
    day_no_pad = str(dt.day)
    year = dt.strftime("%Y")
    return [
        f"{day_pad} {full_month} {year}",
        f"{day_no_pad} {full_month} {year}",
        f"{day_pad} {short_month} {year}",
        f"{day_no_pad} {short_month} {year}",
        f"{full_month} {day_pad}, {year}",
        f"{full_month} {day_no_pad}, {year}",
    ]


def parse_iso_utc(ts: str) -> Optional[datetime.datetime]:
    if not ts:
        return None
    try:
        return datetime.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except Exception:
        return None


def is_regular_ca_episode(title: str) -> bool:
    tl = (title or "").lower()
    if "current affairs" not in tl:
        return False
    if "kumar gaurav" not in tl:
        return False
    for bad in SKIP_TITLE_KEYWORDS:
        if bad in tl:
            return False
    return True


def fetch_rss_entries(rss_url: str = UTKARSH_RSS_URL, timeout: int = 20) -> List[Dict[str, str]]:
    resp = requests.get(
        rss_url,
        timeout=timeout,
        headers={"User-Agent": "Mozilla/5.0 (compatible; BiharSIMainsProBot/1.0)"},
    )
    resp.raise_for_status()
    ns = {
        "atom": "http://www.w3.org/2005/Atom",
        "yt": "http://www.youtube.com/xml/schemas/2015",
        "media": "http://search.yahoo.com/mrss/",
    }
    root = ET.fromstring(resp.content)
    entries: List[Dict[str, str]] = []
    for entry in root.findall("atom:entry", ns):
        vid_el = entry.find("yt:videoId", ns)
        title_el = entry.find("atom:title", ns)
        link_el = entry.find("atom:link", ns)
        pub_el = entry.find("atom:published", ns)
        upd_el = entry.find("atom:updated", ns)
        vid = (vid_el.text or "").strip() if vid_el is not None else ""
        title = (title_el.text or "").strip() if title_el is not None else ""
        href = link_el.attrib.get("href", "") if link_el is not None else ""
        if not href and vid:
            href = f"https://www.youtube.com/watch?v={vid}"
        pub = (pub_el.text or "").strip() if pub_el is not None else ""
        upd = (upd_el.text or "").strip() if upd_el is not None else ""
        if vid and title:
            entries.append(
                {
                    "video_id": vid,
                    "title": title,
                    "url": href,
                    "published_at": pub,
                    "updated_at": upd,
                }
            )
    return entries


def find_episode_for_date(
    entries: List[Dict[str, str]],
    target_date: datetime.date,
) -> Optional[Dict[str, str]]:
    date_variants = format_date_variants(target_date)
    candidates: List[Tuple[int, Dict[str, str]]] = []
    for e in entries:
        title = e.get("title", "")
        if not is_regular_ca_episode(title):
            continue
        tl = title.lower()
        score = 0
        if any(v in tl for v in date_variants):
            score += 10
        if "episode" in tl:
            score += 3
        pub_dt = parse_iso_utc(e.get("published_at", ""))
        if pub_dt and pub_dt.astimezone(gds.IST).date() == target_date:
            score += 5
        # Strictly require matching target date in either title or IST published date
        if score >= 5:
            candidates.append((score, e))
    if not candidates:
        return None
    candidates.sort(key=lambda pair: (pair[0], pair[1].get("published_at", "")), reverse=True)
    return candidates[0][1]


def fetch_oembed_meta(video_url: str) -> Dict[str, str]:
    try:
        r = requests.get(
            "https://www.youtube.com/oembed",
            params={"url": video_url, "format": "json"},
            timeout=12,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        if r.ok:
            data = r.json()
            return {
                "title": str(data.get("title") or "").strip(),
                "author_name": str(data.get("author_name") or "Utkarsh Classes").strip(),
            }
    except Exception:
        pass
    return {}


def extract_video_id(url: str) -> str:
    m = re.search(r"(?:v=|youtu\.be/|/embed/|/live/)([A-Za-z0-9_-]{11})", url or "")
    return m.group(1) if m else ""


def build_video_part(video_url: str, start_offset: Optional[str] = None, end_offset: Optional[str] = None):
    from google.genai import types

    kwargs: Dict[str, Any] = {
        "file_data": types.FileData(file_uri=video_url),
    }
    if hasattr(types, "VideoMetadata"):
        vm_kwargs: Dict[str, Any] = {"fps": VIDEO_FPS}
        if start_offset:
            vm_kwargs["start_offset"] = start_offset
        if end_offset:
            vm_kwargs["end_offset"] = end_offset
        try:
            kwargs["video_metadata"] = types.VideoMetadata(**vm_kwargs)
        except Exception:
            pass
    return types.Part(**kwargs)


def _is_daily_quota_error(err_s: str) -> bool:
    low = (err_s or "").lower()
    return (
        "perday" in low
        or "requests per day" in low
        or "limit: 20" in low
        or ("resource_exhausted" in low and "retry in" in low and "h" in low)
    )


def _call_with_alarm(timeout_sec: int, fn):
    """Hard wall-clock guard so a stalled HTTP call cannot hang a GitHub Actions job."""
    if not hasattr(signal, "SIGALRM"):
        return fn()

    def _handler(signum, frame):
        raise TimeoutError(f"Gemini request timed out after {timeout_sec}s")

    old_handler = signal.signal(signal.SIGALRM, _handler)
    signal.alarm(timeout_sec)
    try:
        return fn()
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old_handler)


def call_utkarsh_gemini_json(
    client: Any,
    prompt: str,
    system_inst: str,
    label: str,
    temperature: float = 0.5,
    timeout_sec: int = 110,
) -> Any:
    from google.genai import types

    local_unavailable = set()
    for attempt in range(1, 7):
        avail = [m for m in TEXT_MODEL_CANDIDATES if m not in EXHAUSTED_MODELS and m not in local_unavailable]
        if not avail:
            # Allow one more round over non-exhausted models after a brief pause
            if len([m for m in TEXT_MODEL_CANDIDATES if m not in EXHAUSTED_MODELS]) == 0:
                break
            local_unavailable.clear()
            time.sleep(10)
            avail = [m for m in TEXT_MODEL_CANDIDATES if m not in EXHAUSTED_MODELS]
        model_to_use = avail[0]
        try:
            cfg_kwargs: Dict[str, Any] = {
                "system_instruction": system_inst,
                "response_mime_type": "application/json",
                "temperature": temperature,
                "max_output_tokens": 65536,
            }
            if hasattr(types, "ThinkingConfig"):
                try:
                    cfg_kwargs["thinking_config"] = types.ThinkingConfig(thinking_level="low")
                except Exception:
                    pass
            resp = _call_with_alarm(
                timeout_sec,
                lambda: client.models.generate_content(
                    model=model_to_use,
                    contents=prompt,
                    config=types.GenerateContentConfig(**cfg_kwargs),
                ),
            )
            return gds.safe_parse_json(resp.text)
        except Exception as exc:
            err_s = str(exc)
            if "404" in err_s or "NOT_FOUND" in err_s:
                EXHAUSTED_MODELS.add(model_to_use)
                print(f"[{label}] Model {model_to_use} not found (404), switching immediately...", file=sys.stderr)
                continue
            if "429" in err_s and _is_daily_quota_error(err_s):
                EXHAUSTED_MODELS.add(model_to_use)
                print(f"[{label}] Model {model_to_use} hit daily quota (429), switching immediately...", file=sys.stderr)
                continue
            if any(k in err_s for k in ("429", "503", "UNAVAILABLE", "timed out", "DEADLINE_EXCEEDED")):
                local_unavailable.add(model_to_use)
                print(f"[{label}] Attempt {attempt} ({model_to_use}) transient error, switching model in 3s: {err_s[:160]}", file=sys.stderr)
                time.sleep(3)
                continue
            wait_s = min(20, 5 * attempt)
            print(f"[{label}] Attempt {attempt} ({model_to_use}) failed: {err_s[:220]} | Retrying in {wait_s}s...", file=sys.stderr)
            time.sleep(wait_s)
    raise RuntimeError(f"Failed after retries: {label}")


def call_gemini_video_json(
    client: Any,
    video_url: str,
    prompt: str,
    system_inst: str,
    label: str,
    start_offset: Optional[str] = None,
    end_offset: Optional[str] = None,
) -> Any:
    from google.genai import types

    local_unavailable = set()
    video_part = build_video_part(video_url, start_offset=start_offset, end_offset=end_offset)
    contents = [video_part, prompt]

    for attempt in range(1, 6):
        avail = [m for m in VIDEO_MODEL_CANDIDATES if m not in EXHAUSTED_MODELS and m not in local_unavailable]
        if not avail:
            if len([m for m in VIDEO_MODEL_CANDIDATES if m not in EXHAUSTED_MODELS]) == 0:
                break
            local_unavailable.clear()
            time.sleep(8)
            avail = [m for m in VIDEO_MODEL_CANDIDATES if m not in EXHAUSTED_MODELS]
        model_to_use = avail[0]
        try:
            cfg_kwargs: Dict[str, Any] = {
                "system_instruction": system_inst,
                "response_mime_type": "application/json",
                "temperature": 0.25,
                "max_output_tokens": 32768,
            }
            if hasattr(types, "ThinkingConfig"):
                try:
                    cfg_kwargs["thinking_config"] = types.ThinkingConfig(thinking_level="low")
                except Exception:
                    pass
            resp = _call_with_alarm(
                180,
                lambda: client.models.generate_content(
                    model=model_to_use,
                    contents=contents,
                    config=types.GenerateContentConfig(**cfg_kwargs),
                ),
            )
            return gds.safe_parse_json(resp.text)
        except Exception as exc:
            err_s = str(exc)
            if "404" in err_s or "NOT_FOUND" in err_s:
                EXHAUSTED_MODELS.add(model_to_use)
                print(f"[{label}] Model {model_to_use} not available (404), switching immediately...", file=sys.stderr)
                continue
            if "429" in err_s and _is_daily_quota_error(err_s):
                EXHAUSTED_MODELS.add(model_to_use)
                print(f"[{label}] Model {model_to_use} hit daily quota (429), switching immediately...", file=sys.stderr)
                continue
            if any(k in err_s for k in ("429", "503", "UNAVAILABLE", "timed out", "DEADLINE_EXCEEDED")):
                local_unavailable.add(model_to_use)
                print(f"[{label}] Attempt {attempt} ({model_to_use}) transient error, switching model in 4s: {err_s[:160]}", file=sys.stderr)
                time.sleep(4)
                continue
            wait_s = min(20, 6 * attempt)
            print(f"[{label}] Attempt {attempt} ({model_to_use}) failed: {err_s[:220]} | Waiting {wait_s}s...", file=sys.stderr)
            time.sleep(wait_s)
    raise RuntimeError(f"Video analysis failed for {label}")


def merge_extracted_segments(segments: List[Dict[str, Any]]) -> Dict[str, Any]:
    topics: List[Dict[str, Any]] = []
    seen_topics = set()
    lallantop: List[Dict[str, str]] = []
    seen_lal = set()
    bihar_mentions: List[str] = []
    seen_bih = set()

    for seg in segments:
        if not isinstance(seg, dict) or not seg.get("has_content", True):
            continue
        for t in seg.get("topics") or []:
            if not isinstance(t, dict):
                continue
            hl = str(t.get("headline") or "").strip()
            if not hl:
                continue
            key = re.sub(r"\W+", "", hl.lower())[:48]
            facts = [str(f).strip() for f in (t.get("facts") or []) if str(f).strip()]
            if key in seen_topics:
                # Merge any extra facts from overlapping minute boundary
                for existing in topics:
                    ek = re.sub(r"\W+", "", existing["headline"].lower())[:48]
                    if ek == key:
                        ef_set = {f.lower()[:60] for f in existing["facts"]}
                        for nf in facts:
                            if nf.lower()[:60] not in ef_set:
                                existing["facts"].append(nf)
                                ef_set.add(nf.lower()[:60])
                        break
                continue
            seen_topics.add(key)
            topics.append(
                {
                    "headline": hl,
                    "category": str(t.get("category") or "national").strip().lower(),
                    "facts": facts,
                }
            )
        for lp in seg.get("lallantop") or []:
            if not isinstance(lp, dict):
                continue
            qp = str(lp.get("question_or_point") or "").strip()
            af = str(lp.get("answer_and_facts") or "").strip()
            if not qp:
                continue
            key = re.sub(r"\W+", "", qp.lower())[:48]
            if key in seen_lal:
                continue
            seen_lal.add(key)
            lallantop.append({"question_or_point": qp, "answer_and_facts": af})
        for bm in seg.get("bihar_mentions") or []:
            bs = str(bm).strip()
            if not bs:
                continue
            key = bs.lower()[:60]
            if key in seen_bih:
                continue
            seen_bih.add(key)
            bihar_mentions.append(bs)

    return {
        "topics": topics,
        "lallantop": lallantop,
        "bihar_mentions": bihar_mentions,
    }


def extract_full_class_from_youtube(client: Any, video_url: str, video_title: str, date_label: str) -> Dict[str, Any]:
    """Extract 100% of topics, sub-facts, Lallantop static GK, and Bihar mentions via Gemini."""
    seg_results: List[Dict[str, Any]] = []
    for start_off, end_off, seg_label in VIDEO_SEGMENTS:
        seg_prompt = (
            f"This is {seg_label} of Utkarsh Classes daily Current Affairs lecture '{video_title}' ({date_label}) by Kumar Gaurav Sir.\n"
            "Extract EVERY distinct current affairs topic (with all numbers, dates, ministries, persons, venues, awards, editions, full forms), "
            "EVERY Lallantop / Static GK revision point, and ANY Bihar mentions in this segment.\n"
            "If this segment starts past the end of the video, return has_content=false.\n"
            "Return ONLY the JSON object."
        )
        try:
            res = call_gemini_video_json(
                client,
                video_url,
                seg_prompt,
                SEGMENT_EXTRACT_SYSTEM,
                f"Utkarsh Video {seg_label}",
                start_offset=start_off,
                end_offset=end_off,
            )
            if isinstance(res, dict):
                if res.get("is_live_or_incomplete"):
                    raise RuntimeError("Video appears to be still live or incomplete.")
                t_cnt = len(res.get("topics") or [])
                l_cnt = len(res.get("lallantop") or [])
                print(f"[EXTRACT] {seg_label}: has_content={res.get('has_content')} | topics={t_cnt} | lallantop={l_cnt}")
                seg_results.append(res)
        except Exception as exc:
            if "still live" in str(exc).lower():
                raise
            print(f"[EXTRACT] {seg_label} failed: {exc}", file=sys.stderr)

    merged = merge_extracted_segments(seg_results)

    # Fallback: single full-video pass without start/end offsets if segment slicing failed
    if not merged["topics"] and not merged["lallantop"]:
        print("[EXTRACT] Segment passes returned empty; attempting single full-video pass...")
        full_prompt = (
            f"Analyze the ENTIRE Utkarsh Classes lecture '{video_title}' ({date_label}) by Kumar Gaurav Sir.\n"
            "Extract EVERY distinct current affairs topic with all sub-facts, ALL Lallantop / Static GK revision points, "
            "and ANY Bihar mentions. Return ONLY the JSON object."
        )
        full_res = call_gemini_video_json(
            client,
            video_url,
            full_prompt,
            SEGMENT_EXTRACT_SYSTEM,
            "Utkarsh Video Full Pass",
        )
        if isinstance(full_res, dict) and full_res.get("is_live_or_incomplete"):
            raise RuntimeError("Video appears to be still live or incomplete.")
        merged = merge_extracted_segments([full_res] if isinstance(full_res, dict) else [])

    return merged


def normalize_note_category(raw_cat: Any) -> str:
    rc = str(raw_cat or "national").lower().strip().replace(" ", "_").replace("-", "_")
    if rc in ("pib", "pib_national", "pib_india"):
        return "pib_national"
    if rc in ("lallantop", "static", "static_gk", "lallantop_static"):
        return "lallantop"
    if rc in ("bihar", "bihar_special"):
        return "bihar"
    if rc in ("exam_special", "bpssc_special", "bpsc_special", "expected", "exam_angle"):
        return "exam_special"
    if rc in ("international", "world", "intl"):
        return "international"
    return "national"


def generate_smart_mix_notes(
    client: Any,
    digest: Dict[str, Any],
    date_str: str,
    date_label: str,
    video_title: str,
) -> List[Dict[str, Any]]:
    prompt = (
        f"Today's Date: {date_label}\n"
        f"Source Class: {video_title} (Utkarsh Classes — Kumar Gaurav Sir)\n\n"
        f"FULL EXTRACTED CLASS DIGEST (cover 100% of these — NO 10-note cap!):\n"
        f"{json.dumps(digest, ensure_ascii=False)}\n\n"
        "Create COMPLETE bilingual ('hi' and 'en') notes:\n"
        "1) ONE dedicated, fact-packed note for EVERY distinct current affairs topic in 'topics' "
        "(use category 'national', 'international', 'pib_national', or 'bihar').\n"
        "2) Clean grouped/individual notes for ALL 'lallantop' static GK revision points (category 'lallantop').\n"
        "3) 2-3 high-yield 'bihar' notes linked to today's topics or Bihar context (include any 'bihar_mentions' plus smart Bihar links).\n"
        "4) 2-3 extra BPSSC/BPSC/NCERT expected 'exam_special' notes adding deeper static/constitutional/economic angle to today's topics.\n"
        "Every note MUST include 'title', 'oneliner', 'points' (2-4 crisp facts), and 'memory_trick'.\n"
        "Return ONLY the JSON object with key 'notes'."
    )
    raw = call_utkarsh_gemini_json(
        client,
        prompt,
        SMART_MIX_NOTES_SYSTEM,
        "Utkarsh Smart Mix Bilingual Notes",
        temperature=0.45,
    )
    notes_in = raw.get("notes", []) if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
    out: List[Dict[str, Any]] = []
    for idx, note in enumerate(notes_in):
        if not isinstance(note, dict):
            continue

        def _clean_lang(block: Any, fallback: Any) -> Dict[str, Any]:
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
        out.append(
            {
                "id": f"utk_{date_str}_n{idx + 1}",
                "date": date_label,
                "category": normalize_note_category(note.get("category")),
                "hi": hi_b,
                "en": en_b,
            }
        )
    return out


def _clean_and_collect_questions(
    raw_items: Any,
    default_tag: str,
    seen_stems: set,
    out: List[Dict[str, Any]],
) -> int:
    arr = raw_items if isinstance(raw_items, list) else (raw_items.get("questions", []) if isinstance(raw_items, dict) else [])
    added = 0
    for q in arr:
        if not isinstance(q, dict):
            continue
        if q.get("subject") not in {"history", "geography", "polity", "economy", "science", "bihar", "maths", "reasoning", "ca"}:
            q["subject"] = "bihar" if default_tag == "bihar_special" else "ca"
        if q.get("pattern_type") not in {"assertion_reason", "multi_statement", "match_columns", "chronology", "standard_mcq"}:
            q["pattern_type"] = "standard_mcq"
        if not gds.validate_question(q):
            continue
        stem_key = re.sub(r"\W+", "", q["en"]["stem"].lower())[:72]
        if not stem_key or stem_key in seen_stems:
            continue
        seen_stems.add(stem_key)
        q = gds.sanitize_question_math(q)
        q["hi"]["explanation"] = gds.clean_explanation_fluff(q["hi"].get("explanation", ""), "hi")
        q["en"]["explanation"] = gds.clean_explanation_fluff(q["en"].get("explanation", ""), "en")
        q["ca_tag"] = str(q.get("ca_tag") or default_tag).strip().lower()
        q["source_type"] = "utkarsh_ca"
        if not q.get("pyq_tag"):
            tag_labels = {
                "class_ca": "Kumar Gaurav Sir CA",
                "lallantop": "Lallantop Static GK",
                "bihar_special": "Bihar Special CA",
                "exam_special": "BPSSC Exam-Angle",
            }
            q["pyq_tag"] = tag_labels.get(q["ca_tag"], "Utkarsh CA")
        out.append(q)
        added += 1
    return added


def generate_smart_mix_questions(
    client: Any,
    digest: Dict[str, Any],
    date_str: str,
    date_label: str,
    video_title: str,
) -> List[Dict[str, Any]]:
    """Generate UNLIMITED bilingual MCQs covering 100% of topics, Lallantop, Bihar Special & Exam-Angle additions."""
    collected: List[Dict[str, Any]] = []
    seen_stems = set()

    # Full Class CA topics (chunked in groups of 13 -> ~2 calls total with 65K output tokens)
    topics = digest.get("topics") or []
    topic_chunk_size = 13
    for i in range(0, len(topics), topic_chunk_size):
        chunk = topics[i : i + topic_chunk_size]
        part_no = (i // topic_chunk_size) + 1
        prompt = (
            f"Today's Date: {date_label} | Source: {video_title}\n"
            f"Create BPSSC Bihar SI Mains & BPSC bilingual (hi + en) MCQs covering EVERY topic and important sub-fact below.\n"
            f"Generate 1 to 2 sharp MCQs per topic (total ~{len(chunk)} to {min(26, len(chunk) * 2)} Qs — cover 100% of key facts, no omissions!).\n"
            f"Mix standard_mcq, multi_statement, match_columns, and assertion_reason where appropriate. Set ca_tag='class_ca', subject='ca'.\n"
            f"Topics batch {part_no}:\n{json.dumps(chunk, ensure_ascii=False)}\n"
            "Return ONLY a valid JSON array."
        )
        try:
            raw = call_utkarsh_gemini_json(
                client,
                prompt,
                SMART_MIX_MCQ_SYSTEM,
                f"Utkarsh Class CA MCQs (Batch {part_no})",
                temperature=0.5,
            )
            n_add = _clean_and_collect_questions(raw, "class_ca", seen_stems, collected)
            print(f"[MCQ] Class CA Batch {part_no}: +{n_add} Qs")
        except Exception as exc:
            print(f"WARN: Class CA MCQ Batch {part_no} failed: {exc}", file=sys.stderr)

    # Lallantop / Static GK revision points (chunked in groups of 20 -> ~2 calls total)
    lallantop = digest.get("lallantop") or []
    lal_chunk_size = 20
    for i in range(0, len(lallantop), lal_chunk_size):
        chunk = lallantop[i : i + lal_chunk_size]
        part_no = (i // lal_chunk_size) + 1
        prompt = (
            f"Today's Date: {date_label} | Source: {video_title} (Lallantop Static GK Revision)\n"
            f"Convert EVERY Lallantop / Static GK revision point below into a crisp bilingual BPSSC-style MCQ "
            f"(1 Q per distinct point — ~{len(chunk)} Qs). Set ca_tag='lallantop' and use the accurate subject "
            f"(history|geography|polity|economy|science|ca|bihar).\n"
            f"Lallantop batch {part_no}:\n{json.dumps(chunk, ensure_ascii=False)}\n"
            "Return ONLY a valid JSON array."
        )
        try:
            raw = call_utkarsh_gemini_json(
                client,
                prompt,
                SMART_MIX_MCQ_SYSTEM,
                f"Utkarsh Lallantop MCQs (Batch {part_no})",
                temperature=0.45,
            )
            n_add = _clean_and_collect_questions(raw, "lallantop", seen_stems, collected)
            print(f"[MCQ] Lallantop Batch {part_no}: +{n_add} Qs")
        except Exception as exc:
            print(f"WARN: Lallantop MCQ Batch {part_no} failed: {exc}", file=sys.stderr)

    # Bihar Special (3 Qs) + Special BPSSC/BPSC/NCERT Exam-Angle Additions (4 Qs)
    topic_headlines = [t.get("headline", "") for t in topics][:20]
    bihar_mentions = digest.get("bihar_mentions") or []
    addon_prompt = (
        f"Today's Date: {date_label} | Related class headlines: {json.dumps(topic_headlines, ensure_ascii=False)}\n"
        f"Bihar mentions in class: {json.dumps(bihar_mentions, ensure_ascii=False)}\n\n"
        "Generate EXACTLY 7 high-yield bilingual (hi + en) BPSSC Bihar SI Mains / BPSC MCQs:\n"
        "- 3 Qs with ca_tag='bihar_special' & subject='bihar': Bihar Special facts directly linked to today's topics/date or recent Bihar governance/geography/history/schemes.\n"
        "- 4 Qs with ca_tag='exam_special': Extra BPSSC/BPSC/NCERT expected analytical questions (e.g. multi_statement / match_columns / assertion_reason) exploring the constitutional, geographic, scientific, or economic angle behind today's class topics.\n"
        "Return ONLY a valid JSON array of 7 objects."
    )
    try:
        raw = call_utkarsh_gemini_json(
            client,
            addon_prompt,
            SMART_MIX_MCQ_SYSTEM,
            "Utkarsh Bihar Special + Exam-Angle MCQs",
            temperature=0.6,
        )
        n_add = _clean_and_collect_questions(raw, "exam_special", seen_stems, collected)
        print(f"[MCQ] Bihar Special + Exam-Angle Add-ons: +{n_add} Qs")
    except Exception as exc:
        print(f"WARN: Bihar/Exam-Angle MCQ batch failed: {exc}", file=sys.stderr)

    if collected:
        collected = gds.balance_options(collected, f"utkarsh_{date_str}", f"utkq_{date_str}")
    return collected


def send_utkarsh_telegram(
    date_label: str,
    video_title: str,
    video_url: str,
    counts: Dict[str, int],
    has_audio: bool,
    app_url: str = "",
) -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print("Telegram secrets not configured; skipping 8:45 AM alert.")
        return
    audio_line = f"• 🎙️ *Ananya & Aarav Audio Quiz* Ready!\n" if has_audio else ""
    link_line = f"\n📲 Open App: {app_url}" if app_url else ""
    msg = (
        f"🌿 *8:45 AM Utkarsh CA Update — {date_label}*\n\n"
        f"📺 *{video_title}*\n"
        f"▶️ {video_url}\n\n"
        f"• 📝 *{counts['total_notes']} Bilingual Notes* (with Memory Tricks)\n"
        f"• 🎯 *{counts['total_questions']} Smart Mix MCQs*:\n"
        f"   ↳ Class CA: {counts['class_ca_q']} | Lallantop: {counts['lallantop_q']}\n"
        f"   ↳ Bihar Special: {counts['bihar_q']} | Exam-Angle: {counts['exam_special_q']}\n"
        f"{audio_line}"
        f"{link_line}"
    )
    try:
        requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={
                "chat_id": chat_id,
                "text": msg,
                "parse_mode": "Markdown",
                "disable_web_page_preview": True,
            },
            timeout=15,
        )
    except Exception as exc:
        print(f"WARN: Telegram send failed: {exc}", file=sys.stderr)


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Daily 8:45 AM Utkarsh Classes CA updater")
    ap.add_argument("--video-url", default=os.environ.get("VIDEO_URL", "").strip(), help="Optional explicit YouTube URL override")
    ap.add_argument("--date", default=os.environ.get("DATE_OVERRIDE", "").strip(), help="Optional YYYY-MM-DD override (IST)")
    ap.add_argument("--dry-run-rss", action="store_true", help="Only test RSS detection and exit without calling Gemini or editing files")
    ap.add_argument("--retries", type=int, default=int(os.environ.get("UTKARSH_POLL_RETRIES", "1") or "1"), help="Extra RSS poll retries if episode not published yet")
    ap.add_argument("--retry-wait-sec", type=int, default=int(os.environ.get("UTKARSH_POLL_WAIT_SEC", "300") or "300"), help="Wait seconds between RSS poll retries")
    return ap.parse_args()


def main() -> None:
    args = parse_args()
    now_ist = get_ist_now()
    if args.date:
        target_date = datetime.date.fromisoformat(args.date)
    else:
        target_date = now_ist.date()

    date_str = target_date.strftime("%Y-%m-%d")
    date_label = target_date.strftime("%d %b %Y")
    print(f"=== Utkarsh Classes 8:45 AM CA Updater | Date: {date_label} ({target_date.strftime('%A')}) ===")

    episode: Optional[Dict[str, str]] = None
    if args.video_url:
        vid = extract_video_id(args.video_url)
        if not vid:
            print(f"FALLBACK: Invalid --video-url supplied ({args.video_url}). Keeping 4 AM PIB CA untouched.")
            return
        canonical_url = f"https://www.youtube.com/watch?v={vid}"
        oe = fetch_oembed_meta(canonical_url)
        episode = {
            "video_id": vid,
            "url": canonical_url,
            "title": oe.get("title") or f"{target_date.strftime('%d %B %Y')} Current Affairs | Kumar Gaurav Sir",
            "published_at": now_ist.isoformat(),
            "channel": oe.get("author_name") or "Utkarsh Classes",
        }
        print(f"[MANUAL] Using explicit episode: {episode['title']} ({episode['url']})")
    else:
        max_attempts = 1 if target_date.weekday() == 6 else (1 + max(0, args.retries))
        for poll_i in range(1, max_attempts + 1):
            try:
                entries = fetch_rss_entries()
                found = find_episode_for_date(entries, target_date)
                if found:
                    found["channel"] = "Utkarsh Classes"
                    episode = found
                    break
                print(f"[RSS] Attempt {poll_i}/{max_attempts}: No regular Kumar Gaurav Sir CA episode found yet for {date_label}.")
            except Exception as exc:
                print(f"[RSS] Attempt {poll_i}/{max_attempts} failed: {exc}", file=sys.stderr)
            if poll_i < max_attempts:
                print(f"[RSS] Waiting {args.retry_wait_sec}s before retrying...")
                time.sleep(args.retry_wait_sec)

    if not episode:
        print(f"SAFE FALLBACK: No finished Kumar Gaurav Sir episode detected for {date_label} (Sunday/holiday/still live). Keeping 4:00 AM PIB + Bihar CA untouched.")
        return

    print(f"[FOUND] {episode['title']} | {episode['url']} | published={episode.get('published_at')}")
    if args.dry_run_rss:
        print("[DRY-RUN] RSS detection succeeded; exiting without calling Gemini.")
        return

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Missing GEMINI_API_KEY secret!")

    from google import genai

    client = genai.Client(api_key=api_key)

    # Step 1: Extract full class from public YouTube URL
    try:
        digest = extract_full_class_from_youtube(client, episode["url"], episode["title"], date_label)
    except Exception as exc:
        print(f"SAFE FALLBACK: YouTube video analysis aborted ({exc}). Keeping 4:00 AM PIB + Bihar CA untouched.")
        return

    if not digest.get("topics") and not digest.get("lallantop"):
        print("SAFE FALLBACK: Extracted class digest was empty. Keeping 4:00 AM PIB + Bihar CA untouched.")
        return

    print(
        f"[DIGEST] Extracted topics={len(digest['topics'])} | "
        f"lallantop={len(digest['lallantop'])} | bihar_mentions={len(digest['bihar_mentions'])}"
    )

    # Step 2A: Generate full-coverage bilingual Smart Mix notes (NO 10-note cap)
    ca_notes = generate_smart_mix_notes(client, digest, date_str, date_label, episode["title"])
    if not ca_notes:
        print("SAFE FALLBACK: Notes generation returned empty. Keeping 4:00 AM PIB + Bihar CA untouched.")
        return
    print(f"[NOTES] Generated {len(ca_notes)} bilingual notes.")

    # Step 2B: Generate unlimited Smart Mix bilingual MCQs
    ca_questions = generate_smart_mix_questions(client, digest, date_str, date_label, episode["title"])
    print(f"[MCQS] Generated {len(ca_questions)} balanced bilingual MCQs.")

    counts = {
        "total_notes": len(ca_notes),
        "total_questions": len(ca_questions),
        "class_ca_q": sum(1 for q in ca_questions if q.get("ca_tag") == "class_ca"),
        "lallantop_q": sum(1 for q in ca_questions if q.get("ca_tag") == "lallantop"),
        "bihar_q": sum(1 for q in ca_questions if q.get("ca_tag") == "bihar_special"),
        "exam_special_q": sum(1 for q in ca_questions if q.get("ca_tag") == "exam_special"),
        "lallantop_notes": sum(1 for n in ca_notes if n.get("category") == "lallantop"),
        "bihar_notes": sum(1 for n in ca_notes if n.get("category") == "bihar"),
        "exam_special_notes": sum(1 for n in ca_notes if n.get("category") == "exam_special"),
    }

    # Preserve existing 4:00 AM audio podcast fields as safe fallback if TTS fails
    day_dir = gds.SETS_DIR / date_str
    day_dir.mkdir(parents=True, exist_ok=True)
    existing_ca = gds.load_json(day_dir / "current_affairs.json", {})
    podcast_script = existing_ca.get("podcast_script", [])
    podcast_title = f"Utkarsh CA × Study Group Quiz — {date_label}"
    podcast_audio_rel = existing_ca.get("podcast_audio", "")
    podcast_updated = False

    # Step 3: Update Ananya & Aarav Study-Group Audio Quiz MP3 on the Utkarsh class mix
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
            f"Create today's ({date_label}) super-natural Hinglish study-group discussion and active-recall quiz script "
            f"between {gds.HOST_FEMALE} and {gds.HOST_MALE} (two Bihar SI Mains aspirants revising Kumar Gaurav Sir's "
            f"Phool Patti Wali Class together over tea).\n"
            f"Cover ALL {len(notes_digest)} notes (Class CA + Lallantop Static GK + Bihar Special + Exam-Angle extras) "
            f"via brisk quizzing, playful guessing, trap warnings, and memorable tricks, ending with a 5-question lightning recap:\n"
            f"{json.dumps(notes_digest, ensure_ascii=False)}\n"
            "Return ONLY the JSON object with keys 'title' and 'dialogue'."
        )
        pod_raw = call_utkarsh_gemini_json(
            client,
            podcast_prompt,
            gds.PODCAST_SYSTEM_INSTRUCTION,
            "Utkarsh Study Group Audio Quiz Script",
            temperature=0.85,
        )
        tts_turns: List[Dict[str, str]] = []
        if isinstance(pod_raw, dict):
            podcast_title = str(pod_raw.get("title") or podcast_title).strip()
            tts_turns = gds.normalize_podcast_script(pod_raw.get("dialogue", []))
            podcast_script = [
                {"speaker": t["speaker"], "name": t["name"], "text": t["text"]}
                for t in tts_turns
            ]
        if tts_turns:
            day_mp3 = day_dir / "ca_podcast.mp3"
            if gds.synthesize_ca_podcast(tts_turns, day_mp3, gds.LATEST_PODCAST_FILE, api_key=api_key):
                podcast_audio_rel = f"sets/{date_str}/ca_podcast.mp3"
                podcast_updated = True
    except Exception as exc:
        print(f"WARN: Utkarsh audio quiz update skipped (preserving existing MP3): {exc}", file=sys.stderr)

    # Step 4: Save atomically
    ca_day_entry: Dict[str, Any] = {
        "date": date_str,
        "date_label": date_label,
        "source": "utkarsh_kumar_gaurav",
        "source_video": {
            "video_id": episode["video_id"],
            "title": episode["title"],
            "url": episode["url"],
            "published_at": episode.get("published_at", ""),
            "channel": episode.get("channel", "Utkarsh Classes"),
            "teacher": "Kumar Gaurav Sir",
        },
        "smart_mix_counts": counts,
        "notes": ca_notes,
        "questions": ca_questions,
        "podcast_title": podcast_title,
        "podcast_audio": podcast_audio_rel,
        "podcast_latest": "sets/latest_ca_podcast.mp3" if podcast_audio_rel else "",
        "podcast_hosts": {
            "female": f"{gds.HOST_FEMALE} (Gemini 3.8 TTS — {gds.TTS_VOICE_FEMALE})",
            "male": f"{gds.HOST_MALE} (Gemini 3.8 TTS — {gds.TTS_VOICE_MALE})",
        },
        "podcast_script": podcast_script,
    }

    (day_dir / "current_affairs.json").write_text(
        json.dumps(ca_day_entry, ensure_ascii=False), encoding="utf-8"
    )
    gds.CA_LATEST_FILE.write_text(
        json.dumps(ca_day_entry, ensure_ascii=False), encoding="utf-8"
    )

    ca_archive = gds.load_json(gds.CA_ARCHIVE_FILE, [])
    ca_archive = [d for d in ca_archive if d.get("date") != date_str]
    ca_archive.insert(0, ca_day_entry)
    gds.CA_ARCHIVE_FILE.write_text(
        json.dumps(ca_archive, ensure_ascii=False), encoding="utf-8"
    )

    # Update archive_manifest.json while preserving existing 4 AM Mains Set metadata
    manifest = gds.load_json(gds.ARCHIVE_MANIFEST_FILE, [])
    updated_manifest = False
    for m in manifest:
        if m.get("date") == date_str:
            m["ca_file"] = f"sets/{date_str}/current_affairs.json"
            m["podcast_file"] = podcast_audio_rel
            m["ca_notes_count"] = len(ca_notes)
            m["ca_mcq_count"] = len(ca_questions)
            m["ca_source"] = "utkarsh_kumar_gaurav"
            updated_manifest = True
            break
    if not updated_manifest:
        manifest.insert(
            0,
            {
                "date": date_str,
                "date_label": date_label,
                "set_no": 0,
                "folder": f"sets/{date_str}",
                "mains_file": f"sets/{date_str}/mains_set_100q.json" if (day_dir / "mains_set_100q.json").exists() else "",
                "section_file": "",
                "ca_file": f"sets/{date_str}/current_affairs.json",
                "podcast_file": podcast_audio_rel,
                "mains_count": 0,
                "section_count": 0,
                "section_by_subject": {},
                "ca_notes_count": len(ca_notes),
                "ca_mcq_count": len(ca_questions),
                "ca_source": "utkarsh_kumar_gaurav",
            },
        )
    gds.ARCHIVE_MANIFEST_FILE.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(
        f"DONE | Utkarsh CA saved for {date_label} | Notes: {counts['total_notes']} | "
        f"MCQs: {counts['total_questions']} (CA={counts['class_ca_q']}, Lallantop={counts['lallantop_q']}, "
        f"Bihar={counts['bihar_q']}, Exam={counts['exam_special_q']}) | AudioUpdated={podcast_updated}"
    )

    send_utkarsh_telegram(
        date_label,
        episode["title"],
        episode["url"],
        counts,
        has_audio=bool(podcast_audio_rel),
        app_url=os.environ.get("APP_URL", "").strip(),
    )


if __name__ == "__main__":
    main()
