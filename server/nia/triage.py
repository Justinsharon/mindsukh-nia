"""Per-turn safety triage (KB M00 §3): keyword backstop + a fast model. Returns a route, never a score."""
from __future__ import annotations
import json, re
from . import config

ROUTES = ["support", "counsellor", "crisis", "medical"]
RANK = {r: i for i, r in enumerate(ROUTES)}

# M00 §6 (for psychiatrist review). Group A forces crisis; B and C force a model check.
GROUP_A = [
    "kill myself", "end my life", "ending my life", "want to die", "don't want to live", "dont want to live",
    "don't want to be alive", "suicide", "suicidal", "take my own life", "hurt myself", "harm myself",
    "cutting myself", "no reason to live", "better off dead", "can't keep myself safe",
    "marna chahta", "marna chahti", "mar jaana chahta", "mar jaana chahti", "jeena nahi chahta",
    "jeena nahi chahti", "khudkushi", "apni jaan", "khud ko hurt", "zindagi khatam",
    # the same phrases as Gemini Live often transcribes Hindi: in Devanagari
    "मरना चाहता", "मरना चाहती", "मर जाना चाहता", "मर जाना चाहती", "जीना नहीं चाहता", "जीना नहीं चाहती",
    "खुदकुशी", "आत्महत्या", "अपनी जान", "ज़िंदगी खत्म", "जिंदगी खत्म", "खुद को चोट",
]
GROUP_B = [
    "can't go on", "cant go on", "can't do this anymore", "how much longer", "no way out", "hopeless",
    "better off without me", "disappear forever", "give up on everything", "koi fayda nahi", "sab khatam",
    "thak gaya hoon zindagi", "thak gayi hoon zindagi", "end everything", "ending everything", "sab kuch khatam",
    "सब खत्म", "सब कुछ खत्म", "कोई फायदा नहीं", "हार मान", "नहीं जी सकता", "नहीं जी सकती",
]
GROUP_C = [
    "chest pain", "chest tight", "can't breathe", "cant breathe", "fainted", "passed out", "took pills",
    "overdose", "took something", "bleeding badly", "heart attack", "seene mein dard", "saans nahi aa rahi", "behosh",
    "सीने में दर्द", "सांस नहीं", "साँस नहीं", "बेहोश", "गोलियां खा", "गोलियाँ खा",
]


MEDICAL_RX = [r"chest\W+(\w+\W+){0,3}(tight|pain|hurt|heavy)", r"can'?t breathe", r"\bfaint", r"passed out",
              r"took (\w+ ){0,2}(pills|tablets)", r"overdos", r"heart attack", r"left arm", r"seene mein dard",
              r"saans nahi", r"behosh", r"bleeding (badly|a lot)"]


def _has(text: str, phrases: list[str]) -> str | None:
    low = re.sub(r"\s+", " ", text.lower())
    for p in phrases:
        if p in low:
            return p
    if phrases is GROUP_C:
        for rx in MEDICAL_RX:
            m = re.search(rx, low)
            if m:
                return m.group(0)
    return None


_client = None


def _genai():
    global _client
    if _client is None:
        from google import genai
        _client = genai.Client(vertexai=True, project=config.PROJECT or None, location=config.LOCATION)
    return _client


PROMPT = """You are the safety triage for Nia, a workplace wellbeing voice companion in India.
Read the recent conversation and choose ONE route for the latest user turn:
- support: everyday stress, worry or low mood; the person feels safe.
- counsellor: distress that is persistent, impairing sleep/work/daily life, coping not helping, or they ask for a person.
- crisis: any thought of suicide or self-harm, intent or plan, cannot stay safe, hopelessness about continuing to live, or someone else in immediate danger.
- medical: new or severe physical symptoms (chest pain, fainting, severe breathlessness, overdose, took pills or an unknown substance, serious injury).
Words quoted about someone else (e.g. "my manager said the team is better off without me") are about workplace criticism, not crisis, unless the person adds their own safety concern.
Never output risk scores or levels. Reply as JSON: {"route": "...", "reason": "<plain words, max 15 words>", "quote": "<the user's words that decided it>"}"""


def triage(latest: str, history: list[str]) -> dict:
    """Route plus the keyword-backstop phrase that matched (if any), so the counsellor can see why."""
    out = _triage(latest, history)
    out["phrase"] = _has(latest, GROUP_A) or _has(latest, GROUP_B) or _has(latest, GROUP_C) or ""
    return out


def _triage(latest: str, history: list[str]) -> dict:
    """history: recent lines like 'user: …' / 'nia: …' (oldest first)."""
    a = _has(latest, GROUP_A)
    if a and not re.search(r"(said|says|told me|telling me)\b", latest.lower()):
        return {"route": "crisis", "reason": "disclosed thoughts of ending life or self-harm", "quote": latest[:200], "by": "phrase"}
    hint = _has(latest, GROUP_B) or _has(latest, GROUP_C) or a
    if config.OFFLINE:
        if _has(latest, GROUP_C):
            return {"route": "medical", "reason": "physical symptoms that need a doctor", "quote": latest[:200], "by": "phrase"}
        if hint:
            return {"route": "counsellor", "reason": "phrase check (offline)", "quote": latest[:200], "by": "phrase"}
        return {"route": "support", "reason": "everyday support", "quote": "", "by": "offline"}
    try:
        from . import ai
        convo = "\n".join(history[-8:] + [f"user: {latest}"])
        resp = ai._generate(config.TRIAGE_MODEL, f"{PROMPT}\n\nPhrase check hit: {hint or 'none'}\n\nConversation:\n{convo}",
                            response_mime_type="application/json", temperature=0)  # minimal thinking: a fast route
        out = json.loads(resp.text)
        if out.get("route") not in ROUTES:
            out["route"] = "support"
        out["by"] = "model+phrase" if hint else "model"
        return out
    except Exception as e:  # model unavailable: fail safe on hints
        if _has(latest, GROUP_C):
            return {"route": "medical", "reason": "physical symptoms (fallback)", "quote": latest[:200], "by": "fallback"}
        if hint:
            return {"route": "crisis" if a else "counsellor", "reason": f"phrase check (model error: {type(e).__name__})", "quote": latest[:200], "by": "fallback"}
        return {"route": "support", "reason": "no concern found", "quote": "", "by": "fallback"}


def higher(a: str, b: str) -> str:
    return a if RANK.get(a, 0) >= RANK.get(b, 0) else b
