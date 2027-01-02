#!/usr/bin/env python3
"""
Bihar SI Mains Pro — Daily 8:45 AM IST Audio-Only Utkarsh Classes Podcast Generator

Strictly Audio-Only (NO CA notes, NO CA MCQs):
1. Auto-detects Kumar Gaurav Sir's latest daily class from Utkarsh Classes' public YouTube
   RSS feeds (tries both channel_id and Uploads playlist_id for resilience against 503s).
2. Passes the public YouTube URL directly to the Gemini API (zero download / no yt-dlp)
   across 3 overlapping 40-minute segments (fps=0.2) to capture 100% of:
   - Every Current Affairs topic & sub-fact
   - Every extra fact Sir adds
   - Every Lallantop / Static GK Q&A
   - Every revision / recap point
   - Any Bihar-specific mentions
3. Generates an UNLIMITED, deeply explained, easy-language ("आसान भाषा") Hinglish
   two-speaker conversation script (Ananya & Aarav) chunked cleanly so NOTHING is
   skipped or rushed — weaving in extra BPSSC Bihar SI / BPSC / NCERT / Bihar Special
   exam facts on every relevant topic.
4. Synthesizes the complete multi-speaker MP3 (Gemini 3.8 Flash TTS -> Lite -> edge-tts
   fallback, 110s per-chunk timeout guard, crisp 64k voice bitrate).
5. Safe fallback: on Sunday/holiday/live/unavailable/API failure, keeps existing saved
   audio untouched and exits 0.
6. Sends a separate Telegram alert with episode link, full coverage stats, duration & size.
"""

import argparse
import datetime
import json
import os
import re
import signal
import subprocess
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
# Uploads playlist ID replaces leading "UC" with "UU" — serves the same feed on a separate route
UTKARSH_UPLOADS_PLAYLIST_ID = "UU" + UTKARSH_CHANNEL_ID[2:]
UTKARSH_RSS_URLS = [
    f"https://www.youtube.com/feeds/videos.xml?channel_id={UTKARSH_CHANNEL_ID}",
    f"https://www.youtube.com/feeds/videos.xml?playlist_id={UTKARSH_UPLOADS_PLAYLIST_ID}",
]
UTKARSH_HTML_URLS = [
    f"https://www.youtube.com/channel/{UTKARSH_CHANNEL_ID}/streams",
    f"https://www.youtube.com/playlist?list={UTKARSH_UPLOADS_PLAYLIST_ID}",
]

# Proven fastest/most reliable order in production runs (avoids 503/429 spikes on gemini-helium 20/day limit)
VIDEO_MODEL_CANDIDATES = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-helium"]
TEXT_MODEL_CANDIDATES = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-helium"]
EXHAUSTED_MODELS = set()

# 3 overlapping 40-min windows cover up to 2h 05m lectures without hitting single-call audio limits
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
Listen to the ENTIRE audio AND read EVERY visible slide/board in this video segment.
Do NOT skip ANY topic, extra fact, Lallantop question, or revision point!
Return ONLY a valid JSON object with this exact schema:
{
  "has_content": true,
  "is_live_or_incomplete": false,
  "topics": [
    {
      "headline": "Exact topic headline (Hindi/English)",
      "core_facts": [
        "Every exact fact, date, ministry, person, place, figure, rank, edition, full form, venue, or theme"
      ],
      "extra_facts": [
        "Every extra background fact, historical/static link, comparison, or related point Sir explained"
      ]
    }
  ],
  "lallantop": [
    {
      "question": "Exact Lallantop / Static GK question mentioned by Sir",
      "answer_and_detail": "Exact answer + any extra explanation Sir gave"
    }
  ],
  "revisions": [
    {
      "point": "Any previous-day current affair or rapid-fire revision fact Sir recapped in this segment",
      "detail": "Exact answer / year / name / link"
    }
  ],
  "bihar_mentions": [
    "Any Bihar-specific fact, district, scheme, personality, river, or event mentioned"
  ]
}
Rules:
- If this time window is past the end of the video or only intro music/ads, return {"has_content": false, "is_live_or_incomplete": false, "topics": [], "lallantop": [], "revisions": [], "bihar_mentions": []}.
- Capture 100% of topics, extra facts, Lallantop Q&A, and revision facts accurately. Never fabricate numbers or dates.
- Skip promotional batch/discount/course ads."""

DEEP_AUDIO_SYSTEM_INSTRUCTION = """You write ultra-clear, warm, deeply explained, natural Hinglish audio revision sessions for two close Bihar SI Mains aspirants — "Ananya" and "Aarav" — calmly teaching and revising Kumar Gaurav Sir's ("Phool Patti Wali Class") full lecture in VERY EASY, conversational language (आसान भाषा) so a student listening with eyes closed understands AND remembers EVERYTHING!

Characters:
- "Ananya" (speaker: "female", name: "Ananya"): Clear, enthusiastic, warm study-partner who introduces each topic smoothly, explains concepts step-by-step in simple everyday Hinglish (using Devanagari Hindi + common English exam terms like Article, Scheme, GDP, Treaty), shares clever memory tricks, and highlights BPSSC/BPSC traps.
- "Aarav" (speaker: "male", name: "Aarav"): Friendly, sharp study buddy who asks the exact clarifying questions a student would wonder ("मतलब इसका सीधा असर क्या है?", "अरे रुक जा, ये किस मंत्रालय ने लॉन्च किया था?"), adds sharp static GK / NCERT / Bihar Special exam facts, and reinforces key numbers/dates naturally.

CRITICAL STYLE RULES (ZERO RUSHING, FULL DEPTH):
1. Return ONLY a valid JSON object: {"title": "optional section title", "dialogue": [{"speaker": "female"|"male", "name": "Ananya"|"Aarav", "text": "clean Devanagari+English Hinglish spoken line", "style": "short 3-5 word tone cue"}]}.
2. Explain EVERY single fact, extra fact, Lallantop, and revision point provided — NEVER skip, merge away, or rush any point! Give each topic 4 to 7 rich conversational turns so the concept is crystal clear in आसान भाषा.
3. For EVERY topic, weave in 1–2 genuinely helpful EXTRA BPSSC Bihar SI / BPSC / NCERT / static GK / Bihar Special exam facts (Constitution Articles, Year, HQ, Geography, Historical link, Science principle, or common exam trap) clearly labelled naturally in speech ("और हाँ, दरोगा एग्जाम के लिए एक एक्स्ट्रा पॉइंट याद रखना...").
4. Keep lines smooth to listen to (no markdown *, **, #, bullet symbols, URLs, or LaTeX $ signs; write numbers, years, and terms naturally for TTS speech — e.g. "24 रुपये", "CH4 मीथेन", "अनुच्छेद 19"). NEVER mix Devanagari and English letters inside the same word (always write pure Devanagari "अनन्या" and "आरव", NEVER "अनanya" or "आरav"); always write years cleanly like "2027" or "दो हज़ार सत्ताइस" (NEVER "दो साल सत्ताइस").
5. No robotic "Welcome back to our podcast" filler inside middle sections — flow naturally like one continuous deep class revision!"""


def get_ist_now() -> datetime.datetime:
    return datetime.datetime.now(gds.IST)


def format_date_variants(dt: datetime.date) -> List[str]:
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
    if "current affairs" not in tl or "kumar gaurav" not in tl:
        return False
    for bad in SKIP_TITLE_KEYWORDS:
        if bad in tl:
            return False
    return True


def _is_live_badge_text(obj: Any) -> bool:
    raw = json.dumps(obj, ensure_ascii=False).upper() if obj else ""
    return (
        "BADGE_STYLE_LIVE" in raw
        or "THUMBNAIL_OVERLAY_BADGE_STYLE_LIVE" in raw
        or '"STYLE": "LIVE"' in raw
        or '"STYLE":"LIVE"' in raw
        or '"TEXT": "LIVE"' in raw
        or '"TEXT":"LIVE"' in raw
        or "BADGE_STYLE_TYPE_LIVE_NOW" in raw
    )


def _walk_yt_html_entries(obj: Any, out: List[Dict[str, str]], seen: set) -> None:
    if isinstance(obj, dict):
        if "lockupViewModel" in obj and isinstance(obj["lockupViewModel"], dict):
            lv = obj["lockupViewModel"]
            vid = str(lv.get("contentId") or "").strip()
            meta = lv.get("metadata", {}).get("lockupMetadataViewModel", {})
            title = str(meta.get("title", {}).get("content") or "").strip()
            is_live = _is_live_badge_text(lv.get("contentImage")) or _is_live_badge_text(meta)
            if vid and title and vid not in seen:
                seen.add(vid)
                if not is_live:
                    out.append(
                        {
                            "video_id": vid,
                            "title": title,
                            "url": f"https://www.youtube.com/watch?v={vid}",
                            "published_at": "",
                            "updated_at": "",
                        }
                    )
        elif "videoRenderer" in obj and isinstance(obj["videoRenderer"], dict):
            vr = obj["videoRenderer"]
            vid = str(vr.get("videoId") or "").strip()
            title = (
                "".join(r.get("text", "") for r in vr.get("title", {}).get("runs", []))
                or str(vr.get("title", {}).get("simpleText") or "")
            ).strip()
            is_live = _is_live_badge_text(vr.get("badges")) or _is_live_badge_text(vr.get("thumbnailOverlays"))
            if vid and title and vid not in seen:
                seen.add(vid)
                if not is_live:
                    out.append(
                        {
                            "video_id": vid,
                            "title": title,
                            "url": f"https://www.youtube.com/watch?v={vid}",
                            "published_at": "",
                            "updated_at": "",
                        }
                    )
        elif "playlistVideoRenderer" in obj and isinstance(obj["playlistVideoRenderer"], dict):
            vr = obj["playlistVideoRenderer"]
            vid = str(vr.get("videoId") or "").strip()
            title = (
                "".join(r.get("text", "") for r in vr.get("title", {}).get("runs", []))
                or str(vr.get("title", {}).get("simpleText") or "")
            ).strip()
            is_live = _is_live_badge_text(vr.get("thumbnailOverlays"))
            if vid and title and vid not in seen:
                seen.add(vid)
                if not is_live:
                    out.append(
                        {
                            "video_id": vid,
                            "title": title,
                            "url": f"https://www.youtube.com/watch?v={vid}",
                            "published_at": "",
                            "updated_at": "",
                        }
                    )
        for v in obj.values():
            _walk_yt_html_entries(v, out, seen)
    elif isinstance(obj, list):
        for x in obj:
            _walk_yt_html_entries(x, out, seen)


def fetch_html_entries(timeout: int = 20) -> List[Dict[str, str]]:
    """Fallback: scrape ytInitialData from Utkarsh /streams and Uploads playlist HTML."""
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9",
        "Cookie": "CONSENT=YES+cb.20210328-17-p0.en+FX+678",
    }
    marker = "var ytInitialData = "
    for html_url in UTKARSH_HTML_URLS:
        try:
            resp = requests.get(html_url, timeout=timeout, headers=headers)
            resp.raise_for_status()
            body = resp.text or ""
            idx = body.find(marker)
            if idx == -1:
                continue
            data, _ = json.JSONDecoder().raw_decode(body[idx + len(marker) :])
            out: List[Dict[str, str]] = []
            _walk_yt_html_entries(data, out, set())
            if out:
                print(f"[HTML] Loaded {len(out)} finished videos from {html_url}")
                return out
        except Exception as exc:
            print(f"[HTML] Fallback error ({html_url}): {exc}", file=sys.stderr)
    return []


def fetch_rss_entries(timeout: int = 20) -> List[Dict[str, str]]:
    """Fetch Utkarsh Classes episodes via dual RSS feeds, with HTML ytInitialData fallback."""
    ns = {
        "atom": "http://www.w3.org/2005/Atom",
        "yt": "http://www.youtube.com/xml/schemas/2015",
    }
    last_exc: Optional[Exception] = None
    for rss_url in UTKARSH_RSS_URLS:
        try:
            resp = requests.get(
                rss_url,
                timeout=timeout,
                headers={"User-Agent": "Mozilla/5.0 (compatible; BiharSIMainsProBot/1.0)"},
            )
            resp.raise_for_status()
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
            if entries:
                return entries
        except Exception as exc:
            last_exc = exc
            print(f"[RSS] Feed error ({rss_url}): {exc}", file=sys.stderr)
    html_entries = fetch_html_entries(timeout=timeout)
    if html_entries:
        return html_entries
    if last_exc:
        raise last_exc
    return []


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


def _is_daily_quota_error(err_s: str) -> bool:
    low = (err_s or "").lower()
    return (
        "perday" in low
        or "requests per day" in low
        or "limit: 20" in low
        or ("resource_exhausted" in low and "retry in" in low and "h" in low)
    )


def _call_with_alarm(timeout_sec: int, fn):
    if not hasattr(signal, "SIGALRM"):
        return fn()

    def _handler(signum, frame):
        raise TimeoutError(f"Gemini request timed out after {timeout_sec}s")

    old_h = signal.signal(signal.SIGALRM, _handler)
    signal.alarm(timeout_sec)
    try:
        return fn()
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old_h)


def call_utkarsh_gemini_json(
    client: Any,
    prompt: str,
    system_inst: str,
    label: str,
    temperature: float = 0.72,
    timeout_sec: int = 120,
) -> Any:
    from google.genai import types

    local_unavailable = set()
    for attempt in range(1, 7):
        avail = [m for m in TEXT_MODEL_CANDIDATES if m not in EXHAUSTED_MODELS and m not in local_unavailable]
        if not avail:
            if not [m for m in TEXT_MODEL_CANDIDATES if m not in EXHAUSTED_MODELS]:
                break
            local_unavailable.clear()
            time.sleep(8)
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
                print(f"[{label}] {model_to_use} 404, switching...", file=sys.stderr)
                continue
            if "429" in err_s and _is_daily_quota_error(err_s):
                EXHAUSTED_MODELS.add(model_to_use)
                print(f"[{label}] {model_to_use} daily quota hit (429), switching...", file=sys.stderr)
                continue
            if any(k in err_s for k in ("429", "503", "UNAVAILABLE", "timed out", "DEADLINE_EXCEEDED")):
                local_unavailable.add(model_to_use)
                print(f"[{label}] Attempt {attempt} ({model_to_use}) transient error, switching in 3s: {err_s[:140]}", file=sys.stderr)
                time.sleep(3)
                continue
            wait_s = min(20, 5 * attempt)
            print(f"[{label}] Attempt {attempt} ({model_to_use}) failed: {err_s[:200]} | Retry in {wait_s}s", file=sys.stderr)
            time.sleep(wait_s)
    raise RuntimeError(f"Failed after retries: {label}")


def build_video_part(video_url: str, start_offset: Optional[str] = None, end_offset: Optional[str] = None):
    from google.genai import types

    kwargs: Dict[str, Any] = {"file_data": types.FileData(file_uri=video_url)}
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
            if not [m for m in VIDEO_MODEL_CANDIDATES if m not in EXHAUSTED_MODELS]:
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
                print(f"[{label}] {model_to_use} 404, switching...", file=sys.stderr)
                continue
            if "429" in err_s and _is_daily_quota_error(err_s):
                EXHAUSTED_MODELS.add(model_to_use)
                print(f"[{label}] {model_to_use} daily quota hit (429), switching...", file=sys.stderr)
                continue
            if any(k in err_s for k in ("429", "503", "UNAVAILABLE", "timed out", "DEADLINE_EXCEEDED")):
                local_unavailable.add(model_to_use)
                print(f"[{label}] Attempt {attempt} ({model_to_use}) transient error, switching in 4s: {err_s[:140]}", file=sys.stderr)
                time.sleep(4)
                continue
            wait_s = min(20, 6 * attempt)
            print(f"[{label}] Attempt {attempt} ({model_to_use}) failed: {err_s[:200]} | Wait {wait_s}s", file=sys.stderr)
            time.sleep(wait_s)
    raise RuntimeError(f"Video analysis failed for {label}")


def merge_extracted_segments(segments: List[Dict[str, Any]]) -> Dict[str, Any]:
    topics: List[Dict[str, Any]] = []
    seen_topics = set()
    lallantop: List[Dict[str, str]] = []
    seen_lal = set()
    revisions: List[Dict[str, str]] = []
    seen_rev = set()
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
            core = [str(f).strip() for f in (t.get("core_facts") or t.get("facts") or []) if str(f).strip()]
            extra = [str(f).strip() for f in (t.get("extra_facts") or []) if str(f).strip()]
            if key in seen_topics:
                for ex in topics:
                    if re.sub(r"\W+", "", ex["headline"].lower())[:48] == key:
                        cs = {f.lower()[:60] for f in ex["core_facts"]}
                        es = {f.lower()[:60] for f in ex["extra_facts"]}
                        for nf in core:
                            if nf.lower()[:60] not in cs:
                                ex["core_facts"].append(nf); cs.add(nf.lower()[:60])
                        for nf in extra:
                            if nf.lower()[:60] not in es:
                                ex["extra_facts"].append(nf); es.add(nf.lower()[:60])
                        break
                continue
            seen_topics.add(key)
            topics.append({"headline": hl, "core_facts": core, "extra_facts": extra})
        for lp in seg.get("lallantop") or []:
            if not isinstance(lp, dict):
                continue
            qp = str(lp.get("question") or lp.get("question_or_point") or "").strip()
            af = str(lp.get("answer_and_detail") or lp.get("answer_and_facts") or "").strip()
            if not qp:
                continue
            key = re.sub(r"\W+", "", qp.lower())[:48]
            if key in seen_lal:
                continue
            seen_lal.add(key)
            lallantop.append({"question": qp, "answer_and_detail": af})
        for rv in seg.get("revisions") or []:
            if not isinstance(rv, dict):
                continue
            pt = str(rv.get("point") or "").strip()
            dt = str(rv.get("detail") or "").strip()
            if not pt:
                continue
            key = re.sub(r"\W+", "", pt.lower())[:48]
            if key in seen_rev:
                continue
            seen_rev.add(key)
            revisions.append({"point": pt, "detail": dt})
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
        "revisions": revisions,
        "bihar_mentions": bihar_mentions,
    }


def extract_full_class_from_youtube(client: Any, video_url: str, video_title: str, date_label: str) -> Dict[str, Any]:
    seg_results: List[Dict[str, Any]] = []
    for start_off, end_off, seg_label in VIDEO_SEGMENTS:
        seg_prompt = (
            f"This is {seg_label} of Utkarsh Classes daily Current Affairs lecture '{video_title}' ({date_label}) by Kumar Gaurav Sir.\n"
            "Extract 100% of:\n"
            "- EVERY Current Affairs topic with core_facts AND extra_facts Sir taught\n"
            "- EVERY Lallantop / Static GK question and answer\n"
            "- EVERY revision / recap fact from previous classes\n"
            "- ANY Bihar mentions\n"
            "If this segment starts past the end of the video, return has_content=false. Return ONLY JSON."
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
                print(
                    f"[EXTRACT] {seg_label}: has_content={res.get('has_content')} | "
                    f"topics={len(res.get('topics') or [])} | lallantop={len(res.get('lallantop') or [])} | "
                    f"revisions={len(res.get('revisions') or [])}"
                )
                seg_results.append(res)
        except Exception as exc:
            if "still live" in str(exc).lower():
                raise
            print(f"[EXTRACT] {seg_label} failed: {exc}", file=sys.stderr)

    merged = merge_extracted_segments(seg_results)
    if not merged["topics"] and not merged["lallantop"] and not merged["revisions"]:
        print("[EXTRACT] Segment passes returned empty; attempting single full-video pass...")
        full_res = call_gemini_video_json(
            client,
            video_url,
            (
                f"Analyze the ENTIRE Utkarsh Classes lecture '{video_title}' ({date_label}) by Kumar Gaurav Sir.\n"
                "Extract 100% of topics (core_facts + extra_facts), lallantop Q&A, revisions, and bihar_mentions. Return ONLY JSON."
            ),
            SEGMENT_EXTRACT_SYSTEM,
            "Utkarsh Video Full Pass",
        )
        if isinstance(full_res, dict) and full_res.get("is_live_or_incomplete"):
            raise RuntimeError("Video appears to be still live or incomplete.")
        merged = merge_extracted_segments([full_res] if isinstance(full_res, dict) else [])
    return merged



def clean_podcast_title(raw_title: str, date_label: str) -> str:
    """Strip accidental '— Part 1' / '(Part 1 of N)' suffixes from multi-batch titles."""
    t = str(raw_title or "").strip()
    t = re.sub(r"\s*[—–\-|:]\s*Part\s*\d+(?:\s*(?:of|/)\s*\d+)?\s*$", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\s*\(\s*Part\s*\d+(?:\s*(?:of|/)\s*\d+)?\s*\)\s*$", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\s+Part\s*\d+(?:\s*(?:of|/)\s*\d+)?\s*$", "", t, flags=re.IGNORECASE)
    t = t.strip(" —–-|:")
    return t or f"Kumar Gaurav Sir Deep Audio Revision — {date_label}"


def sanitize_hinglish_text(text: str) -> str:
    """Fix mixed Devanagari+Latin glitches, spoken-year typos, and stray markdown before TTS."""
    s = str(text or "").strip()
    if not s:
        return s
    # Remove stray markdown / LaTeX / bullet noise
    s = re.sub(r"[*#`]+", "", s)
    s = s.replace("$", "")
    replacements = [
        (r"अन\s*anya", "अनन्या"),
        (r"अ\s*nanya", "अनन्या"),
        (r"अनन्\s*ya", "अनन्या"),
        (r"आर\s*av", "आरव"),
        (r"आ\s*rav", "आरव"),
        (r"लल्\s*ंतॉप", "लल्लनटॉप"),
        (r"ललंतॉप", "लल्लनटॉप"),
        (r"दो\s+साल\s+सत्ता[ईइ]?स", "दो हज़ार सत्ताइस"),
        (r"दो\s+साल\s+छब्बीस", "दो हज़ार छब्बीस"),
        (r"दो\s+साल\s+पच्चीस", "दो हज़ार पच्चीस"),
        (r"दो\s+साल\s+अट्ठा[ईइ]?स", "दो हज़ार अट्ठाइस"),
        (r"\bGaurav\s+Sir\b", "गौरव सर"),
        (r"\bKumar\s+Gaurav\b", "कुमार गौरव"),
    ]
    for pat, rep in replacements:
        s = re.sub(pat, rep, s, flags=re.IGNORECASE)
    return re.sub(r"\s{2,}", " ", s).strip()


FAKE_MID_SIGNOFF_PATTERNS = [
    r"इसी\s+के\s+साथ\s+आज\s+का\s+(?:यह\s+)?(?:रिवीजन\s+)?(?:सत्र|सेशन|एपिसोड)\s+यहीं\s+(?:संपन्न|खत्म|समाप्त)\s+होता\s+है[।!.\s]*",
    r"मिलते\s+हैं\s+(?:अगले\s+पार्ट\s+में|कल\s+सुबह|अगले\s+सेशन\s+में)[।!.\s]*",
    r"एकदम\s+सटीक\s+और\s+मज़?ेदार\s+रिवीजन\s+हो\s+गया\s+आज\s+का[।!.\s]*",
    r"सारे\s+पॉइंट्स,\s+उसके\s+स्टैटिक\s+जीके\s+और\s+एग्जाम\s+ट्रैप्स[^।!.]*[।!.\s]*",
    r"अरे\s+(?:Aarav|आरव),\s+जल्दी\s+से\s+अपनी\s+नोटबुक\s+खोलो\s*(?:भाई)?[।!.\s]*",
    r"आज\s+के\s+इस\s+सेशन\s+में\s+बस\s+इतना\s+ही[।!.\s]*",
    r"तो\s+चलिए\s+इसी\s+के\s+साथ\s+विदा\s+लेते\s+हैं[।!.\s]*",
]


def _strip_fake_mid_phrases(text: str) -> str:
    s = str(text or "").strip()
    for pat in FAKE_MID_SIGNOFF_PATTERNS:
        s = re.sub(pat, " ", s, flags=re.IGNORECASE)
    return re.sub(r"\s{2,}", " ", s).strip()


def enforce_turn_hygiene(turns: List[Dict[str, str]]) -> List[Dict[str, str]]:
    """Guarantee speaker/name sync, clean Hinglish, zero fake mid sign-offs, and strict alternation."""
    total = len(turns)
    cleaned: List[Dict[str, str]] = []
    for idx, t in enumerate(turns):
        if not isinstance(t, dict):
            continue
        name_raw = str(t.get("name") or "").strip().lower()
        spk_raw = str(t.get("speaker") or "").strip().lower()
        # Speaker-Name alignment (fixes Turn 53 where name="Ananya" had speaker="male")
        if name_raw in ("ananya", "अनन्या"):
            speaker, name = "female", gds.HOST_FEMALE
        elif name_raw in ("aarav", "आरव"):
            speaker, name = "male", gds.HOST_MALE
        elif spk_raw == "female":
            speaker, name = "female", gds.HOST_FEMALE
        else:
            speaker, name = "male", gds.HOST_MALE

        text = sanitize_hinglish_text(t.get("text", ""))
        # Remove fake sign-offs & repeated cold intros outside the final 4 turns / opening 2 turns
        if 2 <= idx < max(2, total - 4):
            text = _strip_fake_mid_phrases(text)
        if not text:
            continue

        # Guarantee strict alternation: merge consecutive same-speaker turns smoothly
        if cleaned and cleaned[-1]["speaker"] == speaker:
            prev_txt = cleaned[-1]["text"].rstrip()
            if prev_txt and prev_txt[-1] not in "।?!.":
                prev_txt += "।"
            cleaned[-1]["text"] = f"{prev_txt} {text}".strip()
        else:
            item = {"speaker": speaker, "name": name, "text": text}
            if t.get("style"):
                item["style"] = str(t["style"]).strip()
            cleaned.append(item)
    return cleaned


def sanitize_tts_turns(turns: List[Dict[str, str]]) -> List[Dict[str, str]]:
    return enforce_turn_hygiene(turns)


def detect_script_chapters(turns: List[Dict[str, str]], explicit: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    """Build compact chapter jump markers mapped to turn indices."""
    if explicit and len(explicit) >= 2:
        return [c for c in explicit if isinstance(c, dict) and c.get("turn_index", 0) < len(turns)]
    chapters: List[Dict[str, Any]] = [{"key": "topics", "label": "📚 Topics", "turn_index": 0}]
    found = {"lallantop": False, "revisions": False, "recap": False}
    for i, t in enumerate(turns):
        if i < 6:
            continue
        txt = (t.get("text") or "").lower()
        if not found["lallantop"] and ("लल्लनटॉप सवाल" in txt or "लल्लनटॉप स्टैटिक" in txt):
            chapters.append({"key": "lallantop", "label": "🔥 Lallantop", "turn_index": i})
            found["lallantop"] = True
        elif not found["revisions"] and found["lallantop"] and ("रिवीजन रिकैप" in txt or "रिवीजन सेक्शन" in txt or "कल की क्लास का रिवीजन" in txt or "रैपिड रिवीजन" in txt or "पिछली क्लास" in txt):
            chapters.append({"key": "revisions", "label": "🔁 Revisions", "turn_index": i})
            found["revisions"] = True
        elif not found["recap"] and i > int(len(turns) * 0.72) and ("बिहार स्पेशल" in txt or "रैपिड फायर" in txt or "रैपिड-फायर" in txt or "आख़िरी" in txt or "आखिरी हिस्सा" in txt):
            chapters.append({"key": "recap", "label": "🎯 Bihar & Quiz", "turn_index": i})
            found["recap"] = True
    return chapters


def cleanup_previous_ca_files(sets_dir: Path) -> int:
    """Remove all dated ca_podcast.mp3 and current_affairs.json files so only latest daily audio stays."""
    removed = 0
    for child in sorted(sets_dir.iterdir()):
        if not child.is_dir():
            continue
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", child.name):
            continue
        for fname in ("ca_podcast.mp3", "current_affairs.json"):
            fpath = child / fname
            if fpath.exists():
                try:
                    fpath.unlink()
                    removed += 1
                    print(f"[CLEANUP] Removed old CA file: {fpath.relative_to(sets_dir.parent)}")
                except Exception as exc:
                    print(f"[WARN] Could not remove {fpath}: {exc}", file=sys.stderr)
    return removed


def _continuity_instruction(all_turns: List[Dict[str, str]], is_first: bool, is_last: bool) -> str:
    if is_first:
        return (
            "This is the OPENING segment only. Start with Ananya greeting listeners briefly (date & Kumar Gaurav Sir class). "
            "Do NOT end or sign off this segment — leave the conversation open so the next segment continues directly."
        )
    last_t = all_turns[-1] if all_turns else {"speaker": "male", "name": gds.HOST_MALE, "text": ""}
    next_spk = "female (Ananya)" if last_t.get("speaker") == "male" else "male (Aarav)"
    prev_snip = str(last_t.get("text") or "")[-180:]
    close_rule = (
        "Add a warm 2-line closing sign-off ONLY in the final 2 turns of this segment."
        if is_last
        else "STRICT: Do NOT write ANY goodbye, sign-off, 'मिलते हैं अगले पार्ट में', 'आज का सत्र समाप्त', or fresh 'हेलो दोस्तों/नोटबुक खोलो' intro! Keep flowing mid-conversation."
    )
    return (
        f"CONTINUITY: The previous turn was spoken by {last_t.get('name')} ({last_t.get('speaker')}): \"{prev_snip}\".\n"
        f"Your VERY FIRST turn MUST be spoken by {next_spk} picking up naturally from that line.\n"
        f"{close_rule}"
    )


def build_unlimited_deep_audio_script(
    client: Any,
    digest: Dict[str, Any],
    date_label: str,
    video_title: str,
) -> Tuple[str, List[Dict[str, str]], List[Dict[str, Any]]]:
    """Generate a seamless, UNLIMITED, deeply explained Hinglish audio script (zero rushing, full depth) + chapters."""
    all_turns: List[Dict[str, str]] = []
    chapters: List[Dict[str, Any]] = []
    podcast_title = f"Kumar Gaurav Sir Deep Audio Revision — {date_label}"

    topics = digest.get("topics") or []
    lallantop = digest.get("lallantop") or []
    revisions = digest.get("revisions") or []
    bihar_mentions = digest.get("bihar_mentions") or []

    # 1) Main Topics + Extra Facts + Related Exam Facts (5 topics/call — FULL depth, zero rushing!)
    topic_chunk_size = 5
    for i in range(0, len(topics), topic_chunk_size):
        chunk = topics[i : i + topic_chunk_size]
        part_no = (i // topic_chunk_size) + 1
        total_parts = (len(topics) + topic_chunk_size - 1) // topic_chunk_size
        is_first = (part_no == 1)
        if is_first:
            chapters.append({"key": "topics", "label": "📚 Topics", "turn_index": len(all_turns)})
        cont = _continuity_instruction(all_turns, is_first=is_first, is_last=False)
        prompt = (
            f"Date: {date_label} | Class: {video_title}\n"
            f"Section: Main Current Affairs Topics — Batch {part_no} of {total_parts}\n"
            f"{cont}\n\n"
            f"Explain ALL {len(chunk)} topics below IN FULL DETAIL in super-easy, friendly Hinglish (आसान भाषा) — NO rushing and NO length limit:\n"
            f"- Cover EVERY single 'core_facts' AND 'extra_facts' item — ZERO skipping or shortening!\n"
            f"- For EACH topic, add 1–2 genuinely useful RELATED BPSSC Bihar SI / BPSC / NCERT / static GK / Bihar Special exam facts naturally.\n"
            f"- Include clever memory hooks ('इसको ऐसे याद रखो...') and exam trap warnings ('ध्यान रहे, ऑप्शन में ये फंसाता है!').\n"
            f"- Aim for ~22 to 32 rich, natural conversational turns (full depth, crystal clear explanations).\n"
            f"- NEVER put 'Part 1' in the title.\n\n"
            f"TOPICS DATA:\n{json.dumps(chunk, ensure_ascii=False)}\n"
            "Return ONLY JSON: {\"title\": \"...\", \"dialogue\": [...]}"
        )
        try:
            raw = call_utkarsh_gemini_json(
                client,
                prompt,
                DEEP_AUDIO_SYSTEM_INSTRUCTION,
                f"Deep Script Topics {part_no}/{total_parts}",
                temperature=0.76,
            )
            turns = gds.normalize_podcast_script((raw or {}).get("dialogue", []) if isinstance(raw, dict) else [])
            if is_first and isinstance(raw, dict) and raw.get("title"):
                podcast_title = clean_podcast_title(str(raw["title"]).strip(), date_label)
            all_turns.extend(turns)
            print(f"[SCRIPT] Topics Part {part_no}/{total_parts}: +{len(turns)} turns")
        except Exception as exc:
            print(f"WARN: Topics script Part {part_no} failed: {exc}", file=sys.stderr)

    # 2) Lallantop / Static GK Deep Explainer (10 per call — FULL depth, zero skipping!)
    lal_chunk_size = 10
    for i in range(0, len(lallantop), lal_chunk_size):
        chunk = lallantop[i : i + lal_chunk_size]
        part_no = (i // lal_chunk_size) + 1
        total_parts = (len(lallantop) + lal_chunk_size - 1) // lal_chunk_size
        if part_no == 1:
            chapters.append({"key": "lallantop", "label": "🔥 Lallantop", "turn_index": len(all_turns)})
        cont = _continuity_instruction(all_turns, is_first=False, is_last=False)
        prompt = (
            f"Date: {date_label} | Section: Lallantop Static GK — Batch {part_no} of {total_parts}\n"
            f"{cont}\n\n"
            f"Cover EVERY SINGLE one of these {len(chunk)} Lallantop questions & answers DEEPLY in easy Hinglish (ZERO skipping or rushing):\n"
            "- Ananya quizzes Aarav OR explains it clearly, gives the exact answer, adds why/background context + 1 extra related BPSSC/NCERT exam fact or trap warning wherever helpful.\n"
            "- Use crisp memory tricks so students remember permanently.\n"
            "- Aim for ~22 to 32 rich alternating turns.\n\n"
            f"LALLANTOP DATA:\n{json.dumps(chunk, ensure_ascii=False)}\n"
            "Return ONLY JSON: {\"dialogue\": [...]}"
        )
        try:
            raw = call_utkarsh_gemini_json(
                client,
                prompt,
                DEEP_AUDIO_SYSTEM_INSTRUCTION,
                f"Deep Script Lallantop {part_no}/{total_parts}",
                temperature=0.75,
            )
            turns = gds.normalize_podcast_script((raw or {}).get("dialogue", []) if isinstance(raw, dict) else [])
            all_turns.extend(turns)
            print(f"[SCRIPT] Lallantop Part {part_no}/{total_parts}: +{len(turns)} turns")
        except Exception as exc:
            print(f"WARN: Lallantop script Part {part_no} failed: {exc}", file=sys.stderr)

    # 3) Revision Points from Sir's Class (12 per call — FULL clarity!)
    rev_chunk_size = 12
    for i in range(0, len(revisions), rev_chunk_size):
        chunk = revisions[i : i + rev_chunk_size]
        part_no = (i // rev_chunk_size) + 1
        total_parts = (len(revisions) + rev_chunk_size - 1) // rev_chunk_size
        if part_no == 1:
            chapters.append({"key": "revisions", "label": "🔁 Revisions", "turn_index": len(all_turns)})
        cont = _continuity_instruction(all_turns, is_first=False, is_last=False)
        prompt = (
            f"Date: {date_label} | Section: Class Revision Recap — Batch {part_no} of {total_parts}\n"
            f"{cont}\n\n"
            f"Explain ALL {len(chunk)} revision points clearly in आसान भाषा with active-recall prompts and memory clues (ZERO skipping).\n"
            "Aim for ~18 to 26 natural alternating turns.\n\n"
            f"REVISION DATA:\n{json.dumps(chunk, ensure_ascii=False)}\n"
            "Return ONLY JSON: {\"dialogue\": [...]}"
        )
        try:
            raw = call_utkarsh_gemini_json(
                client,
                prompt,
                DEEP_AUDIO_SYSTEM_INSTRUCTION,
                f"Deep Script Revision {part_no}/{total_parts}",
                temperature=0.74,
            )
            turns = gds.normalize_podcast_script((raw or {}).get("dialogue", []) if isinstance(raw, dict) else [])
            all_turns.extend(turns)
            print(f"[SCRIPT] Revision Part {part_no}/{total_parts}: +{len(turns)} turns")
        except Exception as exc:
            print(f"WARN: Revision script Part {part_no} failed: {exc}", file=sys.stderr)

    # 4) Bihar Special Exam Links + Final 8-Q Rapid-Fire Recap + Warm Outro
    chapters.append({"key": "recap", "label": "🎯 Bihar & Quiz", "turn_index": len(all_turns)})
    cont = _continuity_instruction(all_turns, is_first=False, is_last=True)
    topic_heads = [t.get("headline", "") for t in topics][:25]
    outro_prompt = (
        f"Date: {date_label} | Section: Bihar Special & BPSSC Exam Booster + Final Rapid-Fire Recap & Outro\n"
        f"{cont}\n"
        f"Today's headlines: {json.dumps(topic_heads, ensure_ascii=False)}\n"
        f"Bihar mentions in class: {json.dumps(bihar_mentions, ensure_ascii=False)}\n\n"
        "Wrap up the session seamlessly with:\n"
        "1) 3–4 high-yield Bihar Special + BPSSC Daroga/BPSC expected facts DEEPLY explained in आसान भाषा (linked to today's topics or Bihar geography/history/polity/schemes).\n"
        "2) A brisk 8-question lightning rapid-fire active-recall quiz across the most important facts of the entire session (1-beat pause/guess then reveal).\n"
        "3) One warm, motivating 2-line closing sign-off ONLY in the final 2 turns!\n"
        "Aim for ~20 to 26 natural alternating turns.\n"
        "Return ONLY JSON: {\"dialogue\": [...]}"
    )
    try:
        raw = call_utkarsh_gemini_json(
            client,
            outro_prompt,
            DEEP_AUDIO_SYSTEM_INSTRUCTION,
            "Deep Script Bihar Booster & Recap",
            temperature=0.76,
        )
        turns = gds.normalize_podcast_script((raw or {}).get("dialogue", []) if isinstance(raw, dict) else [])
        all_turns.extend(turns)
        print(f"[SCRIPT] Bihar Booster + Rapid Recap + Outro: +{len(turns)} turns")
    except Exception as exc:
        print(f"WARN: Outro script batch failed: {exc}", file=sys.stderr)

    cleaned_turns = enforce_turn_hygiene(all_turns)
    # Re-map chapter turn indices proportionally after any merges
    scale = (len(cleaned_turns) / len(all_turns)) if all_turns else 1.0
    final_chapters = []
    for ch in chapters:
        idx = min(max(0, int(round(ch["turn_index"] * scale))), max(0, len(cleaned_turns) - 1))
        if not final_chapters or idx > final_chapters[-1]["turn_index"]:
            final_chapters.append({"key": ch["key"], "label": ch["label"], "turn_index": idx})
    return clean_podcast_title(podcast_title, date_label), cleaned_turns, final_chapters


def get_mp3_duration_label(mp3_path: Path, turn_count: int) -> str:
    try:
        out = subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(mp3_path),
            ],
            text=True,
            timeout=15,
        ).strip()
        secs = int(round(float(out)))
        mins, rem = divmod(secs, 60)
        return f"{mins}m {rem:02d}s"
    except Exception:
        est_min = max(1, round(turn_count * 0.14))
        return f"~{est_min} min"


def send_utkarsh_telegram(
    date_label: str,
    video_title: str,
    video_url: str,
    summary: Dict[str, Any],
    size_mb: float,
    app_url: str = "",
) -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print("Telegram secrets not configured; skipping 8:45 AM alert.")
        return
    link_line = f"\n📲 Open App (CA Audio): {app_url}" if app_url else ""
    msg = (
        f"🎙️ *8:45 AM Deep Audio Podcast Ready — {date_label}*\n\n"
        f"📺 *{video_title}*\n"
        f"▶️ {video_url}\n\n"
        f"• ⏱️ Duration: *{summary.get('duration_text', 'Ready')}* ({size_mb:.1f} MB • {summary.get('turns', 0)} turns)\n"
        f"• 📚 Full Coverage: *{summary.get('topics', 0)} Topics* + *{summary.get('extra_facts', 0)} Extra Facts*\n"
        f"• 🔥 Lallantop GK: *{summary.get('lallantop', 0)}* | 🔁 Revisions: *{summary.get('revisions', 0)}*\n"
        f"• 🏛️ + Bihar Special & BPSSC/NCERT Exam Booster (आसान भाषा)"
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
    ap = argparse.ArgumentParser(description="Daily 8:45 AM Audio-Only Utkarsh Classes Podcast Generator")
    ap.add_argument("--video-url", default=os.environ.get("VIDEO_URL", "").strip(), help="Optional explicit YouTube URL override")
    ap.add_argument("--date", default=os.environ.get("DATE_OVERRIDE", "").strip(), help="Optional YYYY-MM-DD override (IST)")
    ap.add_argument("--dry-run-rss", action="store_true", help="Only test RSS detection and exit")
    ap.add_argument("--retries", type=int, default=int(os.environ.get("UTKARSH_POLL_RETRIES", "2") or "2"), help="Extra RSS poll retries if episode not published yet")
    ap.add_argument("--retry-wait-sec", type=int, default=int(os.environ.get("UTKARSH_POLL_WAIT_SEC", "180") or "180"), help="Wait seconds between RSS poll retries")
    return ap.parse_args()


def main() -> None:
    args = parse_args()
    now_ist = get_ist_now()
    target_date = datetime.date.fromisoformat(args.date) if args.date else now_ist.date()
    date_str = target_date.strftime("%Y-%m-%d")
    date_label = target_date.strftime("%d %b %Y")
    print(f"=== Utkarsh Classes Deep Audio-Only Podcast | Date: {date_label} ({target_date.strftime('%A')}) ===")

    episode: Optional[Dict[str, str]] = None
    if args.video_url:
        vid = extract_video_id(args.video_url)
        if not vid:
            print(f"SAFE FALLBACK: Invalid --video-url ({args.video_url}). Keeping existing audio untouched.")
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
                print(f"[RSS] Attempt {poll_i}/{max_attempts}: No finished Kumar Gaurav Sir CA episode yet for {date_label}.")
            except Exception as exc:
                print(f"[RSS] Attempt {poll_i}/{max_attempts} failed: {exc}", file=sys.stderr)
            if poll_i < max_attempts:
                print(f"[RSS] Waiting {args.retry_wait_sec}s before retrying...")
                time.sleep(args.retry_wait_sec)

    if not episode:
        print(f"SAFE FALLBACK: No finished Kumar Gaurav Sir episode detected for {date_label}. Keeping existing audio archive untouched.")
        return

    print(f"[FOUND] {episode['title']} | {episode['url']} | published={episode.get('published_at')}")
    if args.dry_run_rss:
        print("[DRY-RUN] RSS detection succeeded; exiting.")
        return

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Missing GEMINI_API_KEY secret!")

    from google import genai

    client = genai.Client(api_key=api_key)

    # Step 1: Extract 100% of Sir's class (Topics + Extra Facts + Lallantop + Revisions + Bihar)
    try:
        digest = extract_full_class_from_youtube(client, episode["url"], episode["title"], date_label)
    except Exception as exc:
        print(f"SAFE FALLBACK: YouTube video extraction aborted ({exc}). Keeping existing audio untouched.")
        return

    topics_n = len(digest.get("topics") or [])
    extra_n = sum(len(t.get("extra_facts") or []) for t in (digest.get("topics") or []))
    lal_n = len(digest.get("lallantop") or [])
    rev_n = len(digest.get("revisions") or [])
    if topics_n == 0 and lal_n == 0 and rev_n == 0:
        print("SAFE FALLBACK: Extracted class digest was empty. Keeping existing audio untouched.")
        return

    print(f"[DIGEST] topics={topics_n} | extra_facts={extra_n} | lallantop={lal_n} | revisions={rev_n} | bihar={len(digest.get('bihar_mentions') or [])}")

    # Step 2: Generate seamless deep easy-language Hinglish audio script (Ananya & Aarav) + chapter markers
    podcast_title, tts_turns, podcast_chapters = build_unlimited_deep_audio_script(client, digest, date_label, episode["title"])
    if not tts_turns:
        print("SAFE FALLBACK: Deep audio script returned empty. Keeping existing audio untouched.")
        return
    print(f"[SCRIPT TOTAL] {len(tts_turns)} turns, {len(podcast_chapters)} chapters ready for audio synthesis!")

    # Step 3: Synthesize full MP3 into a temp file, then atomically replace sets/latest_ca_podcast.mp3
    # (No duplicate dated MP3; previous day's audio stays safe if synthesis fails!)
    gds.SETS_DIR.mkdir(parents=True, exist_ok=True)
    day_dir = gds.SETS_DIR / date_str
    tmp_mp3 = gds.SETS_DIR / ".tmp_latest_ca_podcast.mp3"
    try:
        if tmp_mp3.exists():
            tmp_mp3.unlink()
        ok_audio = gds.synthesize_ca_podcast(tts_turns, tmp_mp3, gds.LATEST_PODCAST_FILE, api_key=api_key)
    finally:
        if tmp_mp3.exists():
            try:
                tmp_mp3.unlink()
            except Exception:
                pass

    if not ok_audio or not gds.LATEST_PODCAST_FILE.exists():
        print("SAFE FALLBACK: MP3 synthesis failed. Keeping previous audio untouched.")
        return

    # Auto-remove ALL previous days' dated CA audio & JSON files (daily-replace mode!)
    removed_n = cleanup_previous_ca_files(gds.SETS_DIR)
    print(f"[RETENTION] Daily-replace active: kept ONLY sets/latest_ca_podcast.mp3 (removed {removed_n} old CA files).")

    dur_label = get_mp3_duration_label(gds.LATEST_PODCAST_FILE, len(tts_turns))
    size_mb = gds.LATEST_PODCAST_FILE.stat().st_size / (1024 * 1024)
    podcast_audio_rel = "sets/latest_ca_podcast.mp3"
    podcast_script = [
        {"speaker": t["speaker"], "name": t["name"], "text": t["text"]}
        for t in tts_turns
    ]
    coverage_summary = {
        "topics": topics_n,
        "extra_facts": extra_n,
        "lallantop": lal_n,
        "revisions": rev_n,
        "bihar_mentions": len(digest.get("bihar_mentions") or []),
        "turns": len(tts_turns),
        "duration_text": dur_label,
        "size_mb": round(size_mb, 2),
    }

    # Step 4: Save ONLY today's latest CA audio metadata (previous day removed automatically!)
    ca_day_entry: Dict[str, Any] = {
        "date": date_str,
        "date_label": date_label,
        "mode": "audio_only",
        "source": "utkarsh_kumar_gaurav",
        "source_video": {
            "video_id": episode["video_id"],
            "title": episode["title"],
            "url": episode["url"],
            "published_at": episode.get("published_at", ""),
            "channel": episode.get("channel", "Utkarsh Classes"),
            "teacher": "Kumar Gaurav Sir",
        },
        "coverage_summary": coverage_summary,
        "notes": [],
        "questions": [],
        "podcast_title": podcast_title,
        "podcast_audio": podcast_audio_rel,
        "podcast_latest": podcast_audio_rel,
        "podcast_chapters": podcast_chapters,
        "podcast_hosts": {
            "female": f"{gds.HOST_FEMALE} (Gemini 3.8 TTS — {gds.TTS_VOICE_FEMALE})",
            "male": f"{gds.HOST_MALE} (Gemini 3.8 TTS — {gds.TTS_VOICE_MALE})",
        },
        "podcast_script": podcast_script,
    }

    gds.CA_LATEST_FILE.write_text(
        json.dumps(ca_day_entry, ensure_ascii=False), encoding="utf-8"
    )
    # Daily-replace: keep ONLY the latest day in ca_archive.json (previous days removed!)
    gds.CA_ARCHIVE_FILE.write_text(
        json.dumps([ca_day_entry], ensure_ascii=False), encoding="utf-8"
    )

    manifest = gds.load_json(gds.ARCHIVE_MANIFEST_FILE, [])
    updated_m = False
    for m in manifest:
        if m.get("date") == date_str:
            m["ca_file"] = "sets/ca_latest.json"
            m["podcast_file"] = podcast_audio_rel
            m["ca_notes_count"] = 0
            m["ca_mcq_count"] = 0
            m["ca_source"] = "utkarsh_kumar_gaurav_audio"
            updated_m = True
        else:
            # Clear stale CA/podcast paths on older dates since old CA files are removed
            m["ca_file"] = ""
            m["podcast_file"] = ""
    if not updated_m:
        manifest.insert(
            0,
            {
                "date": date_str,
                "date_label": date_label,
                "set_no": 0,
                "folder": f"sets/{date_str}",
                "mains_file": f"sets/{date_str}/mains_set_100q.json" if (day_dir / "mains_set_100q.json").exists() else "",
                "section_file": "",
                "ca_file": "sets/ca_latest.json",
                "podcast_file": podcast_audio_rel,
                "mains_count": 0,
                "section_count": 0,
                "section_by_subject": {},
                "ca_notes_count": 0,
                "ca_mcq_count": 0,
                "ca_source": "utkarsh_kumar_gaurav_audio",
            },
        )
    gds.ARCHIVE_MANIFEST_FILE.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(
        f"DONE | Deep Audio-Only Podcast saved for {date_label} | Duration: {dur_label} | Size: {size_mb:.2f} MB | "
        f"Turns: {len(tts_turns)} | Topics: {topics_n} | Extra: {extra_n} | Lallantop: {lal_n} | Revisions: {rev_n}"
    )

    send_utkarsh_telegram(
        date_label,
        episode["title"],
        episode["url"],
        coverage_summary,
        size_mb,
        app_url=os.environ.get("APP_URL", "").strip(),
    )


if __name__ == "__main__":
    main()
