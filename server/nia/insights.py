"""Gemini Flash features around Nia. Each one has a rule-based fallback and none produces a score.
- rank_care_path: re-orders rule candidates for one person and writes a plain "why" (counsellor goals stay pinned).
- voice_tone: plain-words read of how someone sounds (counsellor context only, never shown as a number).
- hr_answer: answers HR questions from team aggregates only, refuses anything about individuals.
"""
from __future__ import annotations
import datetime, json, logging, re
from . import ai, config, content, store

log = logging.getLogger("mindsukh.insights")

# ------------------------------------------------------------------ care path
RANK_SCHEMA = {"type": "OBJECT", "properties": {"picks": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
    "id": {"type": "STRING"}, "why": {"type": "STRING"}}, "required": ["id", "why"]}}}, "required": ["picks"]}


def rank_care_path(uid: str, areas: list[str], plan: dict, hidden: list[str], recent: list[dict]) -> list[dict]:
    """Up to 3 items. Hard rules first: counsellor goals pinned, exclusions and hidden items removed.
    Flash then orders the remaining candidates and explains each in one short sentence. Cached per day."""
    day = datetime.date.today().isoformat()
    key = f"users/{uid}/carePath/{day}"
    sig = json.dumps([config.DEMO_LIBRARY, areas, plan.get("version"), sorted(hidden), [r.get("day") for r in recent]])
    cached = store.get(key)
    if cached and cached.get("sig") == sig:
        return cached["items"]
    base = content.recommend(areas, plan, hidden, limit=8)
    pinned = [b for b in base if b["source"] == "counsellor"]
    pool = [b for b in base if b["source"] != "counsellor"]
    if config.DEMO_LIBRARY:
        lang = ((store.get(f"users/{uid}") or {}).get("consent") or {}).get("language", "mixed")
        pool += content.external_for(areas, lang, set(hidden), set(plan.get("exclusions", [])))
    items = base[:3]
    if pool and len(pinned) < 3:
        prompt = ("You help order short self-help items for an employee in a workplace wellbeing app in India.\n"
                  f"Their focus areas: {[content.AREA_NAMES.get(a, a) for a in areas] or 'not set'}.\n"
                  f"Their last check-ins (newest last): {[{k: r.get(k) for k in ('day', 'mood', 'stress', 'sleep')} for r in recent]}.\n"
                  f"Candidates: {[{'id': p['id'], 'title': p['title'], 'kind': p.get('kind'), 'mins': p.get('mins')} for p in pool]}.\n"
                  f"Pick the {3 - len(pinned)} most useful today, best first. For each, write 'why' in one plain sentence, "
                  "under 14 words, warm, second person. Never diagnose, never mention scores, risk, or conditions. "
                  "Only use ids from the candidates.")
        out = ai.json_call(config.TRIAGE_MODEL, prompt, RANK_SCHEMA)
        ids = {p["id"]: p for p in pool}
        if out and out.get("picks"):
            ranked = [{**ids[p["id"]], "why": p["why"][:120], "source": "gemini"} for p in out["picks"] if p.get("id") in ids]
            if ranked:
                items = (pinned + ranked)[:3]
    store.set(key, {"sig": sig, "items": items, "at": store.now()}, merge=False)
    return items


# ------------------------------------------------------------------ voice tone
TONE_SCHEMA = {"type": "OBJECT", "properties": {
    "tone": {"type": "STRING", "description": "2 to 4 plain words, e.g. 'tired, speaking slowly'"},
    "energy": {"type": "STRING", "enum": ["low", "steady", "high"]},
    "pace": {"type": "STRING", "enum": ["slow", "even", "fast"]},
    "notes": {"type": "STRING", "description": "one sentence a counsellor would find useful, no diagnosis"},
    "speech_detected": {"type": "BOOLEAN"}}, "required": ["tone", "energy", "pace", "notes", "speech_detected"]}

TONE_PROMPT = ("Listen to this short clip of someone talking to a wellbeing assistant. Describe only HOW they sound "
               "(energy, pace, steadiness, signs of tiredness or tension), not what they say. Plain words a counsellor "
               "can read in two seconds. Do NOT diagnose, do NOT name conditions such as depression or anxiety, do NOT give "
               "scores or risk levels. If there is no clear speech, set speech_detected false. The speaker may use Hindi, "
               "English or a mix.")


def voice_tone(pcm16k: bytes) -> dict | None:
    """Gemini Flash audio understanding on ~25 s of 16 kHz PCM. The audio is analysed in memory and never stored."""
    from google.genai import types
    wav = ai.pcm_to_wav(pcm16k, 16000)
    out = ai.json_call(config.TEXT_MODEL, TONE_PROMPT, TONE_SCHEMA,
                       parts=[types.Part.from_bytes(data=wav, mime_type="audio/wav")], temperature=0.1)
    if not out or not out.get("speech_detected"):
        return None
    bad = re.compile(r"depress|anxiet|disorder|suicid|risk|score|diagnos", re.I)
    if bad.search(out.get("tone", "") + out.get("notes", "")):
        out["notes"] = ""; out["tone"] = bad.sub("", out.get("tone", "")).strip(" ,") or "hard to read"
    return {"tone": out["tone"][:60], "energy": out["energy"], "pace": out["pace"], "notes": out["notes"][:200],
            "model": config.TEXT_MODEL, "at": store.now()}


# ------------------------------------------------------------------ HR insight agent
INDIVIDUAL = re.compile(r"\b(who|which (employee|person|people)|name[sd]?|individual|specific (person|employee)|"
                        r"email|is \w+ (okay|ok|struggling)|crisis|suicid|transcript|what did .* say)\b", re.I)
HR_REFUSAL = ("I can only talk about teams of 10 or more people, never about individuals or what anyone said to Nia. "
              "Try asking about trends, teams or how support is being used.")


def hr_answer(question: str, agg: dict) -> dict:
    q = (question or "").strip()[:500]
    if not q:
        return {"answer": "Ask me about trends, teams or how support is being used.", "refused": False}
    if INDIVIDUAL.search(q):
        return {"answer": HR_REFUSAL, "refused": True}
    safe = {k: agg.get(k) for k in ("kpis", "index", "supported", "teams", "sample", "updated")}
    prompt = ("You are MindSukh's HR insight assistant. Answer the HR manager's question ONLY from the aggregate data "
              "below. Rules: never guess about individuals; teams marked hidden have fewer than 10 people, so say the "
              "data is hidden for privacy; no clinical language, no risk labels; if the data cannot answer, say so and "
              "suggest what to look at. Keep it to 3 short sentences, then at most 2 practical suggestions for HR "
              "(policies, workload, manager nudges). Plain English.\n\n"
              f"DATA: {json.dumps(safe, ensure_ascii=False)}\n\nQUESTION: {q}")
    txt = ai.text_call(config.TEXT_MODEL, prompt)
    if not txt:
        best = max((t for t in safe.get("teams") or [] if t[2] is not None), key=lambda t: t[2], default=None)
        txt = ("I can't reach the insight model right now. From the dashboard: "
               + "; ".join(f"{k[0]} {k[1]} ({k[2]})" for k in (safe.get("kpis") or [])[:3])
               + (f". Highest team index: {best[0]} at {best[2]}." if best else "."))
    return {"answer": txt, "refused": False, "sample": bool(safe.get("sample"))}
