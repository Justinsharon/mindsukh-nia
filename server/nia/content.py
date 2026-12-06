"""Content library, focus areas and the psychiatrist-written rule table (KB M06 §6, M07 §3)."""
from __future__ import annotations

LIBRARY = [
    {"id": "AU-07", "title": "Mindful 5-minute walk", "mins": 5, "cover": "walk", "areas": ["energy_recovery", "moving_more"]},
    {"id": "AU-06", "title": "Wind-down for sleep", "mins": 5, "cover": "sleep", "areas": ["better_sleep"]},
    {"id": "AU-01", "title": "30-second grounding", "mins": 1, "cover": "worry", "areas": ["calming_worry"]},
    {"id": "AU-08", "title": "Desk reset", "mins": 3, "cover": "focus", "areas": ["managing_workload", "energy_recovery"]},
    {"id": "AU-02", "title": "Gentle breathing", "mins": 1, "cover": "worry", "areas": ["calming_worry"]},
    {"id": "AU-03", "title": "Making room", "mins": 3, "cover": "worry", "areas": ["lifting_low_mood"]},
    {"id": "AU-04", "title": "Self-kindness", "mins": 3, "cover": "sleep", "areas": ["kinder_to_yourself"]},
    {"id": "AU-05", "title": "Unhooking a sticky thought", "mins": 4, "cover": "focus", "areas": ["kinder_to_yourself", "calming_worry"]},
]
AREA_NAMES = {
    "managing_workload": "Managing workload", "calming_worry": "Calming worry", "better_sleep": "Better sleep",
    "energy_recovery": "Energy & recovery", "kinder_to_yourself": "Being kinder to yourself",
    "feeling_connected": "Feeling connected", "lifting_low_mood": "Lifting low mood", "moving_more": "Moving more",
}
TAG_TO_AREA = {
    "workload": "managing_workload", "deadline": "managing_workload", "uncertainty": "calming_worry",
    "worry": "calming_worry", "sleep_difficulty": "better_sleep", "short_sleep": "better_sleep",
    "exhaustion": "energy_recovery", "no_breaks": "energy_recovery", "self_critical": "kinder_to_yourself",
    "low_support": "feeling_connected", "low_mood": "lifting_low_mood", "sedentary": "moving_more",
}
DAY0 = ["OB-01", "OB-02", "OB-03", "OB-04", "OB-05"]
WEEK1 = {1: "OB-07", 2: "OB-08", 3: "OB-09", 4: "OB-10", 5: "OB-11", 6: "OB-12", 7: "OB-14"}
QUESTIONS = {
    "OB-01": "How have you been feeling about work and life this week?",
    "OB-02": "What's been weighing on you the most lately?",
    "OB-03": "How has your sleep been lately?",
    "OB-04": "Is there someone you feel comfortable talking to when things get heavy?",
    "OB-05": "If things were a bit better in a few weeks, what would be different?",
    "OB-07": "What tends to make the day feel harder, and what makes it a bit easier?",
    "OB-08": "How do you usually feel at the end of a workday: energised, okay, or drained?",
    "OB-09": "Do you find yourself worrying even when nothing in particular is wrong?",
    "OB-10": "During the workday, do you get to step away for lunch or a short break?",
    "OB-11": "Is there anything, movement, a hobby, anything you enjoy, that you've been doing lately?",
    "OB-12": "Have you been through a stretch like this before? What helped back then?",
    "OB-14": "Have you ever spoken to a counsellor? Would you prefer structured, mindfulness-based, or mostly talking it through?",
}
RULES = {  # first exercise, audio, default goal
    "managing_workload": ("Stressor mapping with Nia", "AU-08", "One task broken into a first step, daily"),
    "calming_worry": ("Facts vs predictions with Nia", "AU-01", "Grounding once a day when worry spikes"),
    "better_sleep": ("Wind-down routine", "AU-06", "Same wake-up time 5 days this week"),
    "energy_recovery": ("What I can control", "AU-07", "A 5-minute walk after lunch, 3×/week"),
    "kinder_to_yourself": ("Unhooking a thought", "AU-04", "Notice one harsh thought a day and name it"),
    "feeling_connected": ("Values-based small step", "AU-03", "Send one message to someone you trust this week"),
    "lifting_low_mood": ("One small activity", "AU-03", "One small thing for yourself each day"),
    "moving_more": ("One small activity", "AU-07", "10 minutes of movement, 3 days this week"),
}


def focus_areas(tags: list[str]) -> list[str]:
    seen: list[str] = []
    for t in tags:
        a = TAG_TO_AREA.get(t)
        if a and a not in seen:
            seen.append(a)
    return seen[:3]


def recommend(areas: list[str], plan: dict | None, hidden: list[str] | None = None, limit: int = 3) -> list[dict]:
    """Counsellor goals win, then focus-area rules, then defaults (M07 §1)."""
    hidden = set(hidden or [])
    excl = set((plan or {}).get("exclusions", []))
    out: list[dict] = []
    for g in (plan or {}).get("goals", []):
        item = next((i for i in LIBRARY if i["id"] == g.get("content")), None)
        if item and item["id"] not in hidden:
            out.append({**item, "why": g.get("why") or f"Goes with your goal: {g.get('title')}", "source": g.get("source", "counsellor")})
    for a in areas:
        if a in RULES:
            item = next(i for i in LIBRARY if i["id"] == RULES[a][1])
            if item["id"] not in hidden and not any(o["id"] == item["id"] for o in out):
                out.append({**item, "why": f"For your focus area: {AREA_NAMES[a]}", "source": "rules"})
    for item in LIBRARY:
        if len(out) >= limit:
            break
        if item["id"] not in hidden and not any(o["id"] == item["id"] for o in out):
            out.append({**item, "why": "A short one to try", "source": "default"})
    return [o for o in out if not ("breathing" in excl and o["id"] == "AU-02")][:limit]


# Demo-only external meditations (web/src/library.ts has the stream URLs and credits). NonCommercial licences:
# switched off with DEMO_LIBRARY=false and to be replaced by MindSukh recordings before any paid pilot.
EXTERNAL = [
    {"id": "UC-BREATH-EN", "title": "Breathing meditation (UCLA Mindful)", "mins": 5, "cover": "worry", "areas": ["calming_worry"], "lang": "en"},
    {"id": "UC-BREATH-HI", "title": "साँस पर ध्यान · UCLA Mindful", "mins": 5, "cover": "worry", "areas": ["calming_worry"], "lang": "hi"},
    {"id": "UC-SCAN-EN", "title": "Short body scan (UCLA Mindful)", "mins": 3, "cover": "focus", "areas": ["energy_recovery", "managing_workload"], "lang": "en"},
    {"id": "UC-SCAN-HI", "title": "छोटा बॉडी स्कैन · UCLA Mindful", "mins": 3, "cover": "focus", "areas": ["energy_recovery", "managing_workload"], "lang": "hi"},
    {"id": "UC-KIND-EN", "title": "Loving kindness (UCLA Mindful)", "mins": 9, "cover": "sleep", "areas": ["kinder_to_yourself", "feeling_connected"], "lang": "en"},
    {"id": "UC-KIND-HI", "title": "मैत्री ध्यान · UCLA Mindful", "mins": 9, "cover": "sleep", "areas": ["kinder_to_yourself", "feeling_connected"], "lang": "hi"},
    {"id": "UC-HARD-EN", "title": "Working with difficulties (UCLA Mindful)", "mins": 7, "cover": "worry", "areas": ["lifting_low_mood", "calming_worry"], "lang": "en"},
    {"id": "UC-HARD-HI", "title": "मुश्किलों के साथ · UCLA Mindful", "mins": 7, "cover": "worry", "areas": ["lifting_low_mood", "calming_worry"], "lang": "hi"},
    {"id": "UC-SLEEP-EN", "title": "Body scan for sleep (UCLA Mindful)", "mins": 13, "cover": "sleep", "areas": ["better_sleep"], "lang": "en"},
    {"id": "FM-3MIN-EN", "title": "Three-minute breathing (Free Mindfulness)", "mins": 4, "cover": "worry", "areas": ["calming_worry"], "lang": "en"},
    {"id": "FM-SPACE-EN", "title": "Three-step breathing space (Free Mindfulness)", "mins": 4, "cover": "focus", "areas": ["managing_workload"], "lang": "en"},
    {"id": "FM-TENSION-EN", "title": "Tension release (Breathworks)", "mins": 6, "cover": "walk", "areas": ["energy_recovery", "moving_more"], "lang": "en"},
]


def external_for(areas: list[str], language: str, hidden: set[str], exclusions: set[str]) -> list[dict]:
    """Extra candidates for the Gemini care-path ranker, matched by focus area and preferred language."""
    langs = {"en": {"en"}, "hi": {"hi"}}.get(language, {"en", "hi"})
    out = [e for e in EXTERNAL if e["lang"] in langs and e["id"] not in hidden and set(e["areas"]) & set(areas)]
    if "breathing" in exclusions:
        out = [e for e in out if "BREATH" not in e["id"] and "3MIN" not in e["id"] and "SPACE" not in e["id"]]
    return [{**e, "kind": "guided meditation", "source": "library"} for e in out][:4]
