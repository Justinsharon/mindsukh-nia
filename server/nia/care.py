"""Care journey helpers: counsellor matching and booking, goals and progress, week insight, after-call summary.
Rule-based and explainable on purpose: a match % is a fit between needs and a counsellor, never a score about the person."""
from __future__ import annotations
import datetime, re
from zoneinfo import ZoneInfo
from . import content, store

IST = ZoneInfo("Asia/Kolkata")
SESSIONS_COVERED = 6

COUNSELLORS = [
    {"id": "priya", "name": "Priya Menon", "initials": "PM", "title": "Psychologist", "years": 9, "languages": ["Hindi", "English"],
     "areas": ["managing_workload", "better_sleep", "energy_recovery", "calming_worry"], "style": "structured",
     "slots": [(0, 20, 0), (1, 18, 30), ("sat", 11, 0)]},
    {"id": "arjun", "name": "Arjun Rao", "initials": "AR", "title": "Counsellor", "years": 6, "languages": ["English", "Kannada"],
     "areas": ["calming_worry", "feeling_connected", "kinder_to_yourself", "managing_workload"], "style": "talking it through",
     "slots": [(1, 9, 0), ("mon", 19, 0), ("mon", 20, 0)]},
    {"id": "sana", "name": "Dr. Sana Khan", "initials": "SK", "title": "Psychiatrist", "years": 12, "languages": ["Hindi", "Urdu", "English"],
     "areas": ["lifting_low_mood", "better_sleep"], "style": "medical review", "referral": True, "slots": []},
]
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def now_ist() -> datetime.datetime:
    return datetime.datetime.now(IST)


def label(ts: float) -> str:
    d = datetime.datetime.fromtimestamp(ts, IST); today = now_ist().date()
    t = d.strftime("%I:%M %p").lstrip("0")
    if d.date() == today:
        return f"Today, {t}"
    if d.date() == today + datetime.timedelta(days=1):
        return f"Tomorrow, {t}"
    return f"{d.strftime('%A')}, {t}"


def short(ts: float) -> str:
    d = datetime.datetime.fromtimestamp(ts, IST); today = now_ist().date()
    t = d.strftime("%I:%M").lstrip("0") if d.minute else d.strftime("%I").lstrip("0") + ":00"
    day = "Today" if d.date() == today else "Tmrw" if d.date() == today + datetime.timedelta(days=1) else d.strftime("%a")
    return f"{day} {t}"


def _slot_ts(spec) -> float | None:
    day, h, m = spec; n = now_ist()
    if isinstance(day, int):
        d = n.date() + datetime.timedelta(days=day)
    else:
        ahead = (DAYS.index(day) - n.weekday()) % 7 or 7
        d = n.date() + datetime.timedelta(days=ahead)
    dt = datetime.datetime(d.year, d.month, d.day, h, m, tzinfo=IST)
    if dt <= n + datetime.timedelta(minutes=30):
        dt += datetime.timedelta(days=1)
    return dt.timestamp()


def booked(uid: str) -> list[dict]:
    return sorted([b for b in store.list_docs("bookings", 500) if b.get("uid") == uid and b.get("status") == "booked"],
                  key=lambda b: b.get("at", 0))


def matches(uid: str) -> dict:
    prof = store.get(f"users/{uid}") or {}
    areas = prof.get("focusAreas", [])
    lang = (prof.get("consent") or {}).get("language", "mixed")
    out = []
    for c in COUNSELLORS:
        overlap = [a for a in areas if a in c["areas"]]
        hindi = "Hindi" in c["languages"]
        score = 70 + 8 * len(overlap) + (8 if hindi and lang in ("hi", "mixed") else 0) + (2 if c["years"] >= 8 else 0)
        why = [content.AREA_NAMES.get(a, a).lower() for a in overlap[:2]]
        if c["style"] == "structured":
            why.append("structured support")
        if hindi and lang in ("hi", "mixed"):
            why.append("speaks Hinglish")
        slots = [{"id": f"{c['id']}-{i}", "ts": ts, "short": short(ts), "label": label(ts)}
                 for i, ts in enumerate(_slot_ts(s) for s in c["slots"])]
        slots.sort(key=lambda s: s["ts"])
        out.append({k: c[k] for k in ("id", "name", "initials", "title", "years", "languages")} |
                   {"match": min(score, 97), "why": ", ".join(why) or "general support", "referral": c.get("referral", False), "slots": slots})
    out.sort(key=lambda c: (c["referral"], -c["match"]))
    used = len(booked(uid))
    return {"counsellors": out, "covered": SESSIONS_COVERED, "left": max(0, SESSIONS_COVERED - used)}


def book(uid: str, counsellor_id: str, ts: float, by: str = "you", sid: str = "", reschedule: str = "") -> dict:
    c = next((x for x in COUNSELLORS if x["id"] == counsellor_id), COUNSELLORS[0])
    doc = {"uid": uid, "counsellorId": c["id"], "counsellor": c["name"], "initials": c["initials"],
           "title": c["title"], "years": c["years"], "at": ts, "when": label(ts), "mode": "video", "mins": 50,
           "status": "booked", "by": by, "sessionId": sid, "createdAt": store.now()}
    if reschedule and (old := store.get(f"bookings/{reschedule}")) and old.get("uid") == uid:
        store.set(f"bookings/{reschedule}", {**doc, "createdAt": old.get("createdAt", store.now()), "rescheduledAt": store.now()})
        return {**doc, "id": reschedule}
    bid = store.add("bookings", doc)
    return {**doc, "id": bid}


NEXT_DAY_TIMES = [(9, 0), (11, 0), (13, 0), (16, 0), (18, 30), (20, 0)]


def session_options(uid: str) -> dict:
    """The best-matched counsellor for this person (not a referral), why, and 3 times within the next 24 hours.
    MindSukh's promise is a first session within 24 hours; the person still chooses the time."""
    best = next(c for c in matches(uid)["counsellors"] if not c["referral"])
    n = now_ist(); out = []
    for day in (0, 1):
        d = n.date() + datetime.timedelta(days=day)
        for h, m in NEXT_DAY_TIMES:
            dt = datetime.datetime(d.year, d.month, d.day, h, m, tzinfo=IST)
            if n + datetime.timedelta(hours=1) <= dt <= n + datetime.timedelta(hours=24):
                out.append(dt.timestamp())
    # spread the 3 choices across the window (soonest, middle, latest) so there's a real choice
    picks = sorted({out[0], out[len(out) // 2], out[-1]}) if out else []
    slots = [{"id": f"{best['id']}-24h-{i}", "ts": ts, "short": short(ts), "label": label(ts)} for i, ts in enumerate(picks)]
    return {"counsellor": best, "why": best["why"], "slots": slots}


def book_from_words(uid: str, words: str, sid: str = "") -> dict | None:
    """Nia's book_session tool: the best-matched counsellor at the offered time the person picked. Returns None if
    their words don't match one of the offered times, so Nia asks again instead of guessing."""
    w = (words or "").lower()
    opts = session_options(uid)
    best = opts["counsellor"]
    slots = opts["slots"]

    # their words must actually name a day, part of day or time; otherwise there is nothing to match, so ask again
    said = re.search(r"\b(today|tonight|aaj|tomorrow|kal|morning|afternoon|evening|night|shaam|dopahar|monday|tuesday|"
                     r"wednesday|thursday|friday|saturday|sunday|\d{1,2}(:\d{2})?\s*(am|pm)?)\b", w)

    def fits(s):
        if not said:
            return False
        d = datetime.datetime.fromtimestamp(s["ts"], IST); today = now_ist().date()
        ok = True
        if "tomorrow" in w or "kal" in w:
            ok &= d.date() == today + datetime.timedelta(days=1)
        elif "today" in w or "aaj" in w or "tonight" in w:
            ok &= d.date() == today
        for i, name in enumerate(["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]):
            if name in w:
                ok &= d.weekday() == i
        if "morning" in w:
            ok &= d.hour < 12
        if "evening" in w or "night" in w or "shaam" in w:
            ok &= d.hour >= 17
        if "afternoon" in w or "dopahar" in w:
            ok &= 12 <= d.hour < 17
        hm = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b", w)
        if hm:  # an exact time they said, e.g. "8 pm", "6:30"
            h = int(hm.group(1)) % 12 + (12 if (hm.group(3) == "pm" or (not hm.group(3) and int(hm.group(1)) < 8)) else 0)
            ok &= d.hour == h and (not hm.group(2) or d.minute == int(hm.group(2)))
        return ok
    order = [("first", 0), ("pehla", 0), ("1st", 0), ("second", 1), ("doosra", 1), ("dusra", 1), ("2nd", 1),
             ("third", 2), ("teesra", 2), ("3rd", 2), ("last", -1), ("aakhri", -1)]
    by_order = next((slots[i] for k, i in order if re.search(rf"\b{k}\b", w) and slots), None)
    pick = by_order or next((s for s in slots if fits(s)), None)
    if not pick:
        return None
    return book(uid, best["id"], pick["ts"], by="nia", sid=sid)


def cancel(uid: str, bid: str) -> bool:
    b = store.get(f"bookings/{bid}")
    if not b or b.get("uid") != uid or b.get("status") != "booked":
        return False
    store.set(f"bookings/{bid}", {"status": "cancelled", "cancelledAt": store.now()})
    return True


def topics(uid: str) -> list[str]:
    prof = store.get(f"users/{uid}") or {}
    ans = prof.get("answers", {})
    out = [v.get("summary") for k, v in sorted(ans.items()) if k in ("OB-02", "OB-03", "OB-01") and v.get("summary")]
    if not out:
        out = [f"{content.AREA_NAMES.get(a, a)} lately" for a in prof.get("focusAreas", [])[:2]] or ["How work has been feeling lately"]
    return [o[0].upper() + o[1:] for o in out[:2]]


def next_session(uid: str) -> dict | None:
    up = [b for b in booked(uid) if b.get("at", 0) > store.now() - 3600]
    if not up:
        return None
    b = up[0]
    return {**b, "when": label(b["at"]), "topics": topics(uid), "share": b.get("share", {})}


# ---------------------------------------------------------------- goals
def week_days() -> list[str]:
    today = datetime.date.today(); start = today - datetime.timedelta(days=today.weekday())
    return [(start + datetime.timedelta(days=i)).isoformat() for i in range(7)]


def _target(title: str, source: str) -> int:
    m = re.search(r"(\d)\s*(?:×|x|times)", title)
    if m:
        return int(m.group(1))
    if "daily" in title.lower() or "each day" in title.lower() or "11 pm" in title.lower():
        return 7
    return 4 if source == "nia" else 5 if "5 days" in title else 7


def my_goal(prof: dict) -> str:
    if prof.get("myGoal"):
        return prof["myGoal"]
    for a in prof.get("focusAreas", []):
        if a in content.RULES:
            return content.RULES[a][2]
    return "Switch off by 11 PM"


def goals(uid: str) -> dict:
    prof = store.get(f"users/{uid}") or {}
    plan = store.get(f"carePlans/{uid}") or {}
    days = week_days()
    checks = {d: store.get(f"users/{uid}/checkins/{d}") or {} for d in days}
    done_map = store.get(f"users/{uid}/goals/progress") or {}
    out = []
    for i, g in enumerate(plan.get("goals", [])):
        if g.get("source") not in ("counsellor", "nia"):
            continue
        gid = f"g{i}"
        done = [d for d in days if d in done_map.get(gid, [])]
        out.append({"id": gid, "title": g.get("title"), "why": g.get("why", ""), "source": g.get("source"),
                    "by": g.get("by", ""), "target": g.get("target") or _target(g.get("title", ""), g.get("source")), "done": len(done), "days": done})
    mine = my_goal(prof)
    mdone = [d for d in days if checks[d].get("goalDone") == "yes" or d in done_map.get("mine", [])]
    out.append({"id": "mine", "title": mine, "source": "you", "target": _target(mine, "you"), "done": len(mdone), "days": mdone})
    order = {"counsellor": 0, "you": 1, "nia": 2}
    out.sort(key=lambda g: order.get(g["source"], 3))
    checked = sum(1 for d in days if checks[d].get("mood") or checks[d].get("stress"))
    tried = len([k for k, v in (prof.get("tried") or {}).items() if v >= days[0]])
    return {"goals": out, "week": days, "checkedIn": checked, "tried": tried}


def mark_goal(uid: str, gid: str, day: str | None = None) -> None:
    day = day or datetime.date.today().isoformat()
    p = store.get(f"users/{uid}/goals/progress") or {}
    cur = set(p.get(gid, []))
    cur.symmetric_difference_update({day})
    p[gid] = sorted(cur)
    store.set(f"users/{uid}/goals/progress", p, merge=False)


# ---------------------------------------------------------------- week insight
SLEEP_H = {"under5": 4.5, "5-6": 5.5, "6-7": 6.5, "7-8": 7.5, "8plus": 8.5, "over8": 8.5}


def week_insight(uid: str, rows: list[dict]) -> str:
    """One plain-words observation from the person's own week. Never a score, never clinical."""
    done = [SLEEP_H[r["sleep"]] for r in rows if r.get("goalDone") == "yes" and r.get("sleep") in SLEEP_H]
    notdone = [SLEEP_H[r["sleep"]] for r in rows if r.get("goalDone") == "no" and r.get("sleep") in SLEEP_H]
    if done and notdone and sum(done) / len(done) > sum(notdone) / len(notdone):
        return "Sleep was better on the days you managed your goal."
    stress = [r["stress"] for r in rows if isinstance(r.get("stress"), (int, float))]
    if len(stress) >= 3 and stress[-1] < max(stress[:-1]):
        return "Today felt a little lighter than the hardest day this week."
    n = len([r for r in rows if r.get("mood")])
    return f"You've checked in {n} day{'s' if n != 1 else ''} this week. That's how patterns start to show." if n else "Your first check-in this week. Small and steady is the point."


def profile_pct(prof: dict) -> int:
    answered = len(prof.get("answers", {}))
    return min(100, round(100 * answered / 12))


# ---------------------------------------------------------------- after-call summary
SLEEP_WORD = {"under5": "poor", "5-6": "poor", "6-7": "okay", "7-8": "good", "8plus": "good"}


def summary(uid: str, sid: str) -> dict:
    s = store.get(f"sessions/{sid}") or {}
    if s.get("uid") != uid:
        return {"error": "not found"}
    mins = max(1, round(((s.get("endedAt") or store.now()) - s.get("startedAt", store.now())) / 60))
    acts, booking = [], None
    for a in s.get("actions", []):
        n, x, r = a.get("name"), a.get("args", {}), a.get("result", {})
        if n == "log_checkin":
            bits = [f"Mood: {x['mood']}" if x.get("mood") else "", f"stress: {x['stress']}" if x.get("stress") else "",
                    f"sleep: {SLEEP_WORD.get(x.get('sleep'), x.get('sleep'))}" if x.get("sleep") else ""]
            acts.append({"title": "Logged your voice check-in", "sub": " · ".join(b for b in bits if b)})
        elif n == "save_next_step":
            acts.append({"title": "Updated your care plan", "sub": f"Saved your next step: “{x.get('step', '')}”"})
        elif n == "book_session" and r.get("booking_id"):
            first = len(booked(uid)) <= 1
            acts.append({"title": "Booked your first session" if first else "Booked a session", "sub": f"You chose {x.get('preferred_time', 'a time')}"})
            booking = store.get(f"bookings/{r['booking_id']}")
            if booking:
                booking = {**booking, "id": r["booking_id"], "when": label(booking["at"])}
        elif n == "start_handoff":
            acts.append({"title": "Brought in a counsellor", "sub": "They have Nia's notes, so you won't need to repeat yourself"})
        elif n == "recommend_content" and r.get("items"):
            acts.append({"title": "Picked one thing for tonight", "sub": r["items"][0].get("title", "")})
    seen, uniq = set(), []
    for a in acts:  # keep the last of each kind
        if a["title"] not in seen:
            uniq.append(a); seen.add(a["title"])
    # "booking" is only one made in THIS conversation; an earlier booking is shown separately as "upcoming"
    up = None if booking else next_session(uid)
    return {"minutes": mins, "actions": uniq, "booking": booking, "upcoming": up, "feel": s.get("feel")}
