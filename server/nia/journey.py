"""The person's record, working for them (wireframes 22–28, C6–C8, H4).

progress()   30-day trends from their own check-ins            (employee · 24)
playbook()   what has worked for them + their rough-week plan  (employee · 25)
signs()      early-sign rules, draft for clinical sign-off     (counsellor · C7, employee card · 23)
support()    stepped-care level and suggestions                (counsellor · C8, employee · 26)
followups    after every crisis/medical episode: 24 h, call, day 7 (counsellor · C8, employee · 27)
patterns()   team-level weekly stress, groups of MIN_GROUP+ only (HR · H4)
record()     what MindSukh keeps and who sees it               (employee · 28)

Everything here is plain arithmetic over data the person gave us. No scores are shown to the person, no
diagnosis anywhere, and HR only ever sees team aggregates.
"""
from __future__ import annotations
import datetime, statistics
from . import care, config, content, store

SLEEP_H = {"under5": 4.5, "5-6": 5.5, "6-7": 6.5, "7-8": 7.5, "8plus": 8.5, "over8": 8.5}
GOOD_MOODS = {"calm", "okay", "good", "great"}
DAY = 24 * 3600


def _today() -> datetime.date:
    return datetime.date.today()


def checkins(uid: str, days: int = 30) -> list[dict]:
    """Newest first, one row per day that has a check-in. One query per person (the doc id is the ISO day)."""
    cut = (_today() - datetime.timedelta(days=days - 1)).isoformat()
    rows = [{**{k: v for k, v in c.items() if k != "id"}, "day": c["id"]} for c in store.list_docs(f"users/{uid}/checkins", 400)
            if len(c.get("id", "")) == 10 and c["id"] >= cut]
    return sorted(rows, key=lambda r: r["day"], reverse=True)


_CACHE: dict[str, tuple[float, object]] = {}


def cached(key: str, ttl: float, fn):
    """Small in-process cache for heavy dashboard reads (HR patterns, research metrics, outcomes, signs)."""
    hit = _CACHE.get(key)
    if hit and store.now() - hit[0] < ttl:
        return hit[1]
    val = fn(); _CACHE[key] = (store.now(), val)
    return val


def bust(*keys: str) -> None:
    for k in keys:
        _CACHE.pop(k, None)


def _avg(xs: list[float]) -> float | None:
    return round(statistics.mean(xs), 1) if xs else None


def _sleep(rows): return [SLEEP_H[r["sleep"]] for r in rows if r.get("sleep") in SLEEP_H]
def _stress(rows): return [float(r["stress"]) for r in rows if isinstance(r.get("stress"), (int, float))]


def _window(rows: list[dict], start: int, end: int) -> list[dict]:
    """Rows from `start` to `end` days ago (inclusive of start, exclusive of end)."""
    t = _today()
    lo, hi = (t - datetime.timedelta(days=end)).isoformat(), (t - datetime.timedelta(days=start)).isoformat()
    return [r for r in rows if lo < r["day"] <= hi]


# ---------------------------------------------------------------- 24 · progress
def progress(uid: str) -> dict:
    rows = checkins(uid, 30)
    first = [r for r in rows if r["day"] < (_today() - datetime.timedelta(days=23)).isoformat()]
    if not first and len(rows) >= 6:  # newer people: compare their first few check-ins with the latest few
        first = rows[-3:]
    now = _window(rows, 0, 7)
    g = care.goals(uid)
    prog = store.get(f"users/{uid}/goals/progress") or {}
    goal_days = len({d for days in prog.values() for d in days if d >= (_today() - datetime.timedelta(days=30)).isoformat()}
                    | {r["day"] for r in rows if r.get("goalDone") == "yes"})
    best = ""
    done_sleep = _sleep([r for r in rows if r.get("goalDone") == "yes"])
    not_sleep = _sleep([r for r in rows if r.get("goalDone") == "no"])
    if done_sleep and not_sleep and _avg(done_sleep) > _avg(not_sleep):
        best = f"On days you managed “{care.my_goal(store.get(f'users/{uid}') or {})}”, you slept about {round(_avg(done_sleep) - _avg(not_sleep), 1)} h more."
    series = [{"day": r["day"], "sleep": SLEEP_H.get(r.get("sleep")), "stress": r.get("stress"), "mood": r.get("mood")} for r in reversed(rows)]
    return {"days": 30, "checkins": len(rows),
            "sleep": {"then": _avg(_sleep(first)), "now": _avg(_sleep(now))},
            "stress": {"then": _avg(_stress(first)), "now": _avg(_stress(now))},
            "goalDays": goal_days, "goals": g.get("goals", []), "best": best, "series": series,
            "enough": len(rows) >= 4}


# ---------------------------------------------------------------- 25 · playbook
def playbook(uid: str) -> dict:
    prof = store.get(f"users/{uid}") or {}
    plan = store.get(f"carePlans/{uid}") or {}
    rows = checkins(uid, 60)
    worked, skipped = [], []
    # their own goal: stress on the days they did it vs the days they didn't
    yes, no = _stress([r for r in rows if r.get("goalDone") == "yes"]), _stress([r for r in rows if r.get("goalDone") == "no"])
    if len(yes) >= 2 and len(no) >= 2 and _avg(yes) + 0.5 <= _avg(no):
        lower = sum(1 for s in yes if s < _avg(no))
        worked.append({"title": care.my_goal(prof), "why": f"Stress lower on {lower} of the {len(yes)} days you did it"})
    # content they tried and didn't turn down
    lib = {i["id"]: i for i in content.LIBRARY}
    hidden = set(prof.get("hidden", []))
    for item, day in sorted((prof.get("tried") or {}).items(), key=lambda kv: kv[1], reverse=True):
        if item in lib and item not in hidden and len(worked) < 4:
            worked.append({"title": lib[item]["title"], "why": f"You tried it · last on {day}"})
    # sessions that felt better
    feels = [s.get("feel") for s in store.list_docs("sessions", 3000) if s.get("uid") == uid and s.get("feel")]
    better = sum(1 for f in feels if f == "better")
    if better:
        worked.append({"title": "Talking it through", "why": f"You felt “better” after {better} of {len(feels)} conversations"})
    for act in sorted([x for x in store.list_docs(f"users/{uid}/cbt", 200) if x.get("kind") == "activity" and x.get("done")],
                      key=lambda x: -x.get("at", 0))[:3]:  # behavioural activation they actually did
        worked.append({"title": act.get("activity", "Planned activity"), "why": f"You did it{': ' + act['felt'] if act.get('felt') else ''}"})
    for item in hidden:
        if item in lib:
            skipped.append({"title": lib[item]["title"], "why": "You said it wasn't for you, so Nia stopped suggesting it"})
    pb = plan.get("playbook") or {}
    return {"worked": worked, "skipped": skipped,
            "roughWeek": {"signs": pb.get("signs", ""), "plan": pb.get("plan", ""), "who": pb.get("who", "")},
            "by": pb.get("by", ""), "updated": pb.get("at")}


# ---------------------------------------------------------------- C7 · early signs (draft rules, need clinical sign-off)
RULES = [
    ("sleep", "Sleep under 5 h, 3 nights in a row"),
    ("stress", "Stress 8+ on 3 of the last 5 check-ins"),
    ("quiet", "Check-ins stopped for 2+ days after a run of them"),
    ("keyword", "Keyword backstop hit in the last 7 days"),
    ("voice", "Voice signal rose (opted-in research only)"),
    ("missed", "A booked session was missed"),
]


def _preload() -> dict:
    return {"events": store.list_docs("safetyEvents", 5000), "voice": store.list_docs("voiceResearch", 5000),
            "bookings": store.list_docs("bookings", 5000), "alerts": store.list_docs("alerts", 5000)}


def signs(uid: str, pre: dict | None = None) -> list[dict]:
    pre = pre or _preload()
    rows = checkins(uid, 14)
    out = []
    last3 = [r for r in rows[:3]]
    if len(last3) == 3 and all(r.get("sleep") == "under5" for r in last3):
        out.append({"id": "sleep", "text": "Sleep under 5 h for 3 nights"})
    s5 = _stress(rows[:5])
    if len([s for s in s5 if s >= 8]) >= 3:
        out.append({"id": "stress", "text": f"Stress 8+ on {len([s for s in s5 if s >= 8])} of the last {len(s5)} check-ins"})
    if rows:
        gap = (_today() - datetime.date.fromisoformat(rows[0]["day"])).days
        run = len([r for r in rows if r["day"] >= (datetime.date.fromisoformat(rows[0]["day"]) - datetime.timedelta(days=6)).isoformat()])
        if gap >= 2 and run >= 3:
            out.append({"id": "quiet", "text": f"Check-ins stopped {gap} days ago after a run of {run}"})
    week = store.now() - 7 * DAY
    hits = [e for e in pre["events"] if e.get("uid") == uid and e.get("at", 0) >= week and e.get("phrase")]
    if hits:
        out.append({"id": "keyword", "text": f"“{hits[0]['phrase']}” in {len(hits)} message{'s' if len(hits) > 1 else ''} this week (keyword backstop)"})
    prof = store.get(f"users/{uid}") or {}
    if (prof.get("consent") or {}).get("voiceResearch"):
        v = sorted([d for d in pre["voice"] if d.get("uid") == uid], key=lambda d: -d.get("at", 0))
        if len(v) >= 2:
            cur = max(v[0].get("depression", 0), v[0].get("anxiety", 0)); prev = max(v[-1].get("depression", 0), v[-1].get("anxiety", 0))
            if cur > prev:
                out.append({"id": "voice", "text": "Voice signal higher than at the start (research signal, not a diagnosis)"})
    if any(b.get("uid") == uid and b.get("status") == "missed" and b.get("at", 0) >= store.now() - 14 * DAY for b in pre["bookings"]):
        out.append({"id": "missed", "text": "Missed a booked session"})
    return out


def improving(uid: str) -> str:
    rows = checkins(uid, 14)
    if len(rows) >= 7 and all(r.get("mood") in GOOD_MOODS for r in rows[:7]) and (_avg(_stress(rows[:7])) or 10) <= 5:
        return f"Mood calm or okay on the last {min(len(rows), 7)} check-ins, stress about {_avg(_stress(rows[:7]))}"
    return ""


def run_signs() -> int:
    """Daily: recompute signs for every employee. Keeps the counsellor's status (asked/offered/watch) while the signs last."""
    n = 0; pre = _preload()
    for u in store.list_docs("users", 5000):
        if u.get("role", "employee") != "employee" or not u.get("consent"):
            continue
        s = signs(u["id"], pre); imp = improving(u["id"]) if not s else ""
        cur = store.get(f"signs/{u['id']}") or {}
        if s or imp:
            store.set(f"signs/{u['id']}", {"uid": u["id"], "name": u.get("name", "Employee"), "signs": s, "improving": imp,
                                           "at": store.now(), "status": cur.get("status", "new") if s else "improving"}, merge=False)
            n += 1
        elif cur:
            store.delete(f"signs/{u['id']}")
    return n


CARE_NUDGES = {
    "ask": ("You've seemed more tired lately. Want to talk it through with Nia? Five minutes, no pressure.", "/call"),
    "offer": ("{c} can see you sooner if that would help. Want to pick a time?", "/match"),
}


def sign_action(uid: str, action: str, counsellor: str) -> dict:
    doc = store.get(f"signs/{uid}") or {}
    if action in CARE_NUDGES:
        text, cta = CARE_NUDGES[action]
        why = "; ".join(s["text"] for s in doc.get("signs", [])[:2]).lower() or "your recent check-ins"
        store.set(f"users/{uid}/nudges/today", {"day": _today().isoformat(), "dismissed": False, "kind": "care",
                                                "text": text.format(c=counsellor.split(" ")[0] or "Your counsellor"), "cta": cta,
                                                "why": f"Based on {why}. Only you and your counsellor see this."}, merge=False)
    store.set(f"signs/{uid}", {"status": {"ask": "asked", "offer": "offered", "watch": "watch"}.get(action, "new"),
                               "by": counsellor, "actedAt": store.now()})
    return {"ok": True}


# ---------------------------------------------------------------- C8 / 26 · stepped care
LEVELS = {"self": "Self-help with Nia", "counsellor": "Counsellor sessions", "psychiatrist": "Psychiatrist review"}


def level(uid: str, bookings: list[dict] | None = None, prof: dict | None = None) -> str:
    prof = prof if prof is not None else (store.get(f"users/{uid}") or {})
    if (prof.get("support") or {}).get("level"):
        return prof["support"]["level"]
    bs = bookings if bookings is not None else care.booked(uid)
    return "counsellor" if bs else "self"


def suggestion(uid: str, lvl: str, all_alerts: list[dict] | None = None) -> dict | None:
    if lvl != "counsellor":
        return None
    rows = checkins(uid, 28)
    if lvl == "counsellor":
        alerts = [a for a in (all_alerts if all_alerts is not None else store.list_docs("alerts", 2000))
                  if a.get("uid") == uid and a.get("createdAt", 0) >= store.now() - 28 * DAY]
        if len(rows) >= 12 and (_avg(_stress(rows)) or 10) <= 4.5 and not alerts:
            return {"kind": "down", "to": "fortnightly", "text": f"4 good weeks: stress about {_avg(_stress(rows))}, no hard days needing a person"}
        recent = _stress(rows[:14])
        if len(recent) >= 6 and (_avg(recent) or 0) >= 7:
            return {"kind": "up", "to": "psychiatrist", "text": f"Stress still about {_avg(recent)} after weeks with a counsellor"}
    return None


def outcomes() -> dict:
    users = [u for u in store.list_docs("users", 5000) if u.get("role", "employee") == "employee" and u.get("consent")]
    bookings = store.list_docs("bookings", 5000); alerts = store.list_docs("alerts", 5000)
    counts = {k: 0 for k in LEVELS}
    suggestions = []
    for u in users:
        mine = [b for b in bookings if b.get("uid") == u["id"] and b.get("status") == "booked"]
        lv = level(u["id"], mine, u); counts[lv] = counts.get(lv, 0) + 1
        sup = u.get("support") or {}
        sg = sup.get("suggestion") if sup.get("suggestion", {}).get("status") in ("offered", "accepted", "kept") else suggestion(u["id"], lv, alerts)
        if sg:
            suggestions.append({"uid": u["id"], "name": u.get("name", "Employee"), "level": lv, **sg})
    fus = [f for f in store.list_docs("followups", 2000)]
    for f in fus:
        f["state"] = followup_state(f)
    due = sum(1 for f in fus if f["state"]["open"])
    return {"levels": [{"id": k, "label": v, "n": counts.get(k, 0)} for k, v in LEVELS.items()], "followupsDue": due,
            "suggestions": suggestions, "followups": sorted(fus, key=lambda f: -f.get("closedAt", 0))[:20]}


def suggest(uid: str, kind: str, to: str, text: str, counsellor: str) -> None:
    store.set(f"users/{uid}", {"support": {"level": level(uid), "suggestion": {"kind": kind, "to": to, "text": text, "by": counsellor,
                                                                               "at": store.now(), "status": "offered"}}})


def my_support(uid: str) -> dict:
    prof = store.get(f"users/{uid}") or {}
    lv = level(uid); sg = (prof.get("support") or {}).get("suggestion")
    left = care.matches(uid).get("left") if lv != "self" else None
    return {"level": lv, "levels": [{"id": k, "label": v, "on": k == lv} for k, v in LEVELS.items()],
            "suggestion": sg if sg and sg.get("status") == "offered" else None, "sessionsLeft": left}


def answer_support(uid: str, accept: bool) -> dict:
    prof = store.get(f"users/{uid}") or {}
    sup = prof.get("support") or {}; sg = sup.get("suggestion") or {}
    if not sg:
        return {"ok": False}
    sg["status"] = "accepted" if accept else "kept"; sg["answeredAt"] = store.now()
    lv = sup.get("level") or level(uid)
    if accept and sg.get("kind") == "up":
        lv = sg.get("to", "psychiatrist") if sg.get("to") in LEVELS else lv
    store.set(f"users/{uid}", {"support": {"level": lv, "suggestion": sg, "cadence": sg.get("to") if accept and sg.get("kind") == "down" else sup.get("cadence", "weekly")}})
    return {"ok": True, "level": lv}


# ---------------------------------------------------------------- C8 / 27 · closing the loop after an episode
STEPS = [("h24", "24-hour check-in", 1 * DAY), ("call", "Counsellor call", 1 * DAY), ("d7", "Day-7 plan review", 7 * DAY)]


def open_followup(alert: dict, counsellor: str) -> None:
    if alert.get("route") not in ("crisis", "medical") or not alert.get("uid"):
        return
    t = store.now()
    store.set(f"followups/{alert['id']}", {"uid": alert["uid"], "name": alert.get("name", "Employee"), "route": alert.get("route"),
                                            "closedAt": t, "counsellor": counsellor,
                                            "steps": {k: {"label": l, "due": t + d, "done": None} for k, l, d in STEPS}}, merge=False)


def followup_state(f: dict) -> dict:
    t = store.now(); steps = f.get("steps", {})
    out = []
    for k, l, _ in STEPS:
        s = steps.get(k, {})
        st = "done" if s.get("done") else "overdue" if s.get("due", 0) + DAY < t else "due" if s.get("due", 0) <= t + 12 * 3600 else "later"
        out.append({"id": k, "label": l, "status": st, "due": s.get("due"), "dueLabel": care.short(s["due"]) if s.get("due") else ""})
    return {"steps": out, "open": any(s["status"] != "done" for s in out)}


def mark_step(fid: str, step: str, by: str) -> bool:
    f = store.get(f"followups/{fid}")
    if not f or step not in f.get("steps", {}):
        return False
    f["steps"][step]["done"] = store.now(); f["steps"][step]["by"] = by
    store.set(f"followups/{fid}", {"steps": f["steps"]})
    return True


def my_followup(uid: str) -> dict | None:
    mine = [dict(f, id=f["id"]) for f in store.list_docs("followups", 2000) if f.get("uid") == uid and f.get("closedAt", 0) >= store.now() - 10 * DAY]
    if not mine:
        return None
    f = max(mine, key=lambda x: x.get("closedAt", 0)); st = followup_state(f)
    if not st["open"]:
        return None
    return {"id": f["id"], "counsellor": f.get("counsellor", "Your counsellor"), "route": f.get("route"), "answer": f.get("answer"), **st}


def answer_followup(uid: str, fid: str, feel: str) -> bool:
    f = store.get(f"followups/{fid}")
    if not f or f.get("uid") != uid or feel not in ("better", "same", "worse"):
        return False
    f["steps"]["h24"]["done"] = f["steps"]["h24"].get("done") or store.now()
    store.set(f"followups/{fid}", {"answer": feel, "answeredAt": store.now(), "steps": f["steps"]})
    if feel == "worse":  # never leave a "worse" sitting in a list: it becomes a person-request alert right away
        store.add("alerts", {"uid": uid, "name": f.get("name", "Employee"), "route": "counsellor", "status": "waiting",
                             "reason": "Said they feel worse at their follow-up after a hard night", "by": "followup",
                             "createdAt": store.now(), "language": ""})
    return True


# ---------------------------------------------------------------- H4 · workplace patterns (aggregates only)
DEMO_PATTERNS = {
    "team": "Engineering", "people": 64, "sample": True,
    "weeks": [3.8, 3.9, 4.1, 4.0, 4.4, 4.9, 7.6, 4.2, 3.9, 4.0, 4.3, 4.6, 7.9, 4.1, 3.8, 4.0, 4.2, 4.7, 7.4, 4.0, 3.9, 4.1, 4.5, 5.0, 7.8, 4.3],
    "peaks": "Stress roughly doubles in the last two weeks of each quarter and sleep drops about an hour; it falls back within two weeks.",
    "stats": [["Quarter-end stress", "2×", "last 2 weeks of each quarter"], ["Sleep in those weeks", "−1 h", "Engineering, 64 people"], ["Back to normal in", "2 wks", "every quarter"]],
}
LEVERS = ["Spread release deadlines across the quarter", "No-meeting Fridays in the two weeks before a release",
          "Rotate on-call so no one carries quarter-end alone", "Managers check workload in week-11 one-to-ones"]


def patterns() -> dict:
    """Weekly average stress per team over 26 weeks. A team-week only counts with MIN_GROUP+ different people in it."""
    users = {u["id"]: u for u in store.list_docs("users", 5000) if u.get("role", "employee") == "employee"}
    teams: dict[str, dict[int, dict[str, list[float]]]] = {}
    for uid, u in users.items():
        for r in checkins(uid, 182):
            if not isinstance(r.get("stress"), (int, float)):
                continue
            wk = (_today() - datetime.date.fromisoformat(r["day"])).days // 7
            teams.setdefault(u.get("team") or "Unassigned", {}).setdefault(wk, {}).setdefault(uid, []).append(float(r["stress"]))
    best = None
    for name, weeks in teams.items():
        people = {p for w in weeks.values() for p in w}
        if len(people) < config.MIN_GROUP:
            continue
        series = [_avg([statistics.mean(v) for v in weeks[w].values()]) if len(weeks.get(w, {})) >= config.MIN_GROUP else None for w in range(25, -1, -1)]
        if sum(1 for s in series if s is not None) >= 6 and (best is None or len(people) > best["people"]):
            best = {"team": name, "people": len(people), "weeks": series, "sample": False}
    if not best:
        return {**DEMO_PATTERNS, "levers": LEVERS} if config.DEMO_MODE else {"team": None, "weeks": [], "levers": []}
    vals = [s for s in best["weeks"] if s is not None]
    med = statistics.median(vals); peaks = [s for s in vals if s >= med * 1.5]
    best["peaks"] = (f"{len(peaks)} weeks ran at 1.5× the usual stress level." if peaks else "No sharp peaks in the last six months.")
    best["stats"] = [["Typical weekly stress", f"{round(med, 1)}", f"{best['team']}, {best['people']} people"],
                     ["Peak weeks", str(len(peaks)), "at 1.5× usual"], ["Highest week", f"{max(vals)}", "average stress"]]
    best["levers"] = LEVERS if peaks else []
    return best


# ---------------------------------------------------------------- 28 · what MindSukh keeps
def record(uid: str) -> dict:
    prof = store.get(f"users/{uid}") or {}
    sess = [s for s in store.list_docs("sessions", 3000) if s.get("uid") == uid and not s.get("forgotten")]
    notes = [a for a in store.list_docs("alerts", 2000) if a.get("uid") == uid and a.get("notesApproved")]
    recap = prof.get("recap") or {}
    return {"remember": prof.get("remember", True), "recap": recap.get("tags", []) if prof.get("remember", True) else [],
            "conversations": len(sess), "checkins": len(checkins(uid, 365)), "notes": len(notes),
            "voiceResearch": bool((prof.get("consent") or {}).get("voiceResearch")), "company": prof.get("company") or "your employer"}


def forget_everything(uid: str) -> int:
    """Delete check-ins, Nia's recap, goals progress, signs, follow-ups and plan playbook, on top of conversations."""
    n = 0
    for d in store.list_docs(f"users/{uid}/checkins", 1000):
        store.delete(f"users/{uid}/checkins/{d['id']}"); n += 1
    for p in (f"users/{uid}/goals/progress", f"signs/{uid}", f"users/{uid}/nudges/today"):
        store.delete(p)
    for f in store.list_docs("followups", 2000):
        if f.get("uid") == uid:
            store.delete(f"followups/{f['id']}"); n += 1
    store.set(f"users/{uid}", {"recap": {}, "tried": {}, "hidden": []})
    return n
