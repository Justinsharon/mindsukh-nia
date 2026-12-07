"""MindSukh server: Nia live voice (ADK + Gemini Live), chat, safety triage, counsellor and HR APIs, web app."""
from __future__ import annotations

import asyncio, base64, datetime, json, logging, os, pathlib, uuid
from typing import Any

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from google.adk.agents.live_request_queue import LiveRequestQueue
from google.adk.agents.run_config import RunConfig, StreamingMode, ToolThreadPoolConfig
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from nia import ai, care, config, content, insights, jobs, journey, research, store, triage, twoweek, voice_research
from nia.agent import nia_live, nia_text, nia_text_plain

log = logging.getLogger("mindsukh")
_BG: set = set()  # background tasks that must outlive a request (e.g. scoring the last clip of a call)
logging.basicConfig(level=logging.INFO)
APP = "mindsukh"
sessions = InMemorySessionService()
live_runner = Runner(app_name=APP, agent=nia_live, session_service=sessions)
text_runner = Runner(app_name=APP, agent=nia_text, session_service=sessions)
text_runner_plain = Runner(app_name=APP, agent=nia_text_plain, session_service=sessions)  # if short thinking is rejected
app = FastAPI(title="MindSukh")
STATIC = pathlib.Path(os.getenv("STATIC_DIR", pathlib.Path(__file__).resolve().parent.parent / "web" / "dist"))

# ---------------------------------------------------------------- auth
_fb = None


def _firebase():
    global _fb
    if _fb is None:
        import firebase_admin
        _fb = firebase_admin.initialize_app(options={"projectId": config.PROJECT}) if not firebase_admin._apps else firebase_admin.get_app()
    return _fb


def verify(token: str | None) -> dict:
    """Returns {uid, email}. Firebase ID tokens in production; 'dev:<uid>' only when OFFLINE."""
    if not token:
        raise HTTPException(401, "Sign in first")
    if config.OFFLINE and token.startswith("dev:"):
        return {"uid": token[4:], "email": f"{token[4:]}@acmetech.in"}
    from firebase_admin import auth
    try:
        d = auth.verify_id_token(token, app=_firebase())
    except Exception as e:
        raise HTTPException(401, f"Invalid sign-in: {type(e).__name__}")
    return {"uid": d["uid"], "email": d.get("email", "")}


def bearer(req: Request) -> dict:
    h = req.headers.get("authorization", "")
    return verify(h[7:] if h.lower().startswith("bearer ") else None)


def role_of(uid: str) -> str:
    return (store.get(f"users/{uid}") or {}).get("role", "employee")


def need_role(uid: str, *roles: str) -> None:
    if role_of(uid) not in roles:
        raise HTTPException(403, "Not allowed for your role")


# ---------------------------------------------------------------- profile
PERSONAS = {
    "employee": {"name": "Rohan", "role": "employee", "company": "Acme Tech"},
    "counsellor": {"name": "Priya Menon", "role": "counsellor", "company": "MindSukh"},
    "hr": {"name": "Anita (HR)", "role": "hr", "company": "Acme Tech"},
    "crisis": {"name": "Crisis team", "role": "crisis", "company": "MindSukh"},
}


DEMO_DAYS = [("stressed", 8, "under5"), ("stressed", 7, "5-6"), ("low", 6, "5-6"), ("okay", 5, "6-7")]
DEMO_AGG = {"kpis": [["Wellbeing index", "68", "↑ 4 since October"], ["Using support", "31%", "↑ from 6% with the EAP"],
                     ["First session in", "1.2 days", "↓ from 9 days"], ["Show-up rate", "88%", "↑ from 75%"]],
            "index": [["Jun", 52], ["Jul", 54], ["Aug", 57], ["Sep", 61], ["Oct", 64], ["Nov", 68]],
            "supported": [["Nia only", "71%"], ["Counsellor", "24%"], ["Urgent help", "5%"]],
            "teams": [["Engineering", "34%", 64, "↑ 5"], ["Customer success", "29%", 66, "↑ 3"], ["Finance", "Hidden · fewer than 10 people", None, None]],
            "sample": True}


def _demo_week(uid: str) -> None:
    """Demo only: four earlier days of check-ins, so Your week has something to show. Today stays empty."""
    today = datetime.date.today()
    for i, (mood, stress, sleep) in enumerate(DEMO_DAYS):
        d = (today - datetime.timedelta(days=len(DEMO_DAYS) - i)).isoformat()
        if not store.get(f"users/{uid}/checkins/{d}"):
            store.set(f"users/{uid}/checkins/{d}", {"mood": mood, "stress": stress, "sleep": sleep, "via": "demo",
                                                    "goalDone": "yes" if i % 2 else "no", "at": store.now()})
    prof = store.get(f"users/{uid}") or {}
    if not prof.get("myGoal"):
        store.set(f"users/{uid}", {"myGoal": "Switch off by 11 PM", "focusAreas": prof.get("focusAreas") or ["managing_workload", "better_sleep"]})
    if not store.get(f"carePlans/{uid}"):
        store.set(f"carePlans/{uid}", {"version": 2, "updatedBy": "Priya Menon", "goals": [
            {"title": "15-min walk, 3×/week", "why": "Your energy dips after lunch. Let's build on the walk that helped.",
             "source": "counsellor", "by": "Priya Menon", "content": "AU-07", "at": store.now()},
            {"title": "Outline first, then build", "why": "One task broken into a first step, on workdays",
             "source": "nia", "at": store.now()}]}, merge=False)


@app.get("/api/config")
def web_config() -> dict:
    """Firebase web config, so the same build works in any project."""
    return {"firebase": {"apiKey": os.getenv("FIREBASE_API_KEY", ""), "authDomain": os.getenv("FIREBASE_AUTH_DOMAIN", f"{config.PROJECT}.firebaseapp.com"),
                         "projectId": config.PROJECT, "appId": os.getenv("FIREBASE_APP_ID", "")},
            "allowedDomains": config.ALLOWED_DOMAINS, "demo": config.DEMO_MODE, "offline": config.OFFLINE,
            "demoLibrary": config.DEMO_LIBRARY, "iceServers": _ice_servers(),
            "voiceResearch": bool(config.VOICE_RESEARCH and config.VOICE_RESEARCH_URL),
            "keepClips": bool(config.RESEARCH_BUCKET) or config.OFFLINE}


def _ice_servers() -> list:
    """STUN always; add a TURN relay through ICE_SERVERS so calls connect on mobile networks that block direct links."""
    extra = []
    if config.ICE_SERVERS:
        try:
            extra = json.loads(config.ICE_SERVERS)
        except ValueError:
            log.warning("ICE_SERVERS is not valid JSON; ignoring it")
    return [{"urls": "stun:stun.l.google.com:19302"}] + extra


@app.post("/api/me")
async def me(req: Request) -> dict:
    who = bearer(req)
    body = await req.json() if req.headers.get("content-length") not in (None, "0") else {}
    uid, email = who["uid"], who["email"]
    doc = store.get(f"users/{uid}") or {}
    persona = body.get("persona")
    if persona and config.DEMO_MODE and persona in PERSONAS:
        doc.update(PERSONAS[persona]); doc.setdefault("createdAt", store.now())
        store.set(f"users/{uid}", doc)
        if persona == "employee":
            _demo_week(uid)
    elif not doc:
        domain = email.split("@")[-1].lower() if "@" in email else ""
        if domain not in config.ALLOWED_DOMAINS:
            raise HTTPException(403, "MindSukh isn't active for this email's company yet.")
        doc = {"name": email.split("@")[0].split(".")[0].title(), "email": email, "role": "employee",
               "company": domain.split(".")[0].title(), "createdAt": store.now()}
        store.set(f"users/{uid}", doc)
    return {"uid": uid, **doc}


@app.post("/api/consent")
async def consent(req: Request) -> dict:
    who = bearer(req); body = await req.json()
    phone = "".join(ch for ch in str(body.get("phone", "")) if ch.isdigit() or ch == "+")[:16]
    store.set(f"users/{who['uid']}", {"consent": {"at": store.now(), "language": body.get("language", "mixed"),
                                                   "voiceTone": bool(body.get("voiceTone", True)),
                                                   # separate, optional research opt-in (Kintsugi DAM shadow mode)
                                                   "voiceResearch": bool(body.get("voiceResearch", False)),
                                                   # separate again: KEEP 32 s clips for building MindSukh's own model
                                                   "keepClips": bool(body.get("keepClips", False)), "keepClipsAt": store.now() if body.get("keepClips") else None,
                                                   "ageBand": str(body.get("ageBand", ""))[:12], "gender": str(body.get("gender", ""))[:20]},
                                      # optional; only shown to the care team on a crisis or medical alert
                                      "phone": phone if len(phone.lstrip("+")) >= 10 else ""})
    return {"ok": True}


@app.post("/api/checkin")
async def checkin(req: Request) -> dict:
    """Tap check-in (the voice check-in uses Nia's log_checkin tool)."""
    who = bearer(req); body = await req.json()
    day = datetime.date.today().isoformat()
    keep = {k: body[k] for k in ("mood", "stress", "sleep", "goalDone", "questionId", "answer") if k in body}
    store.set(f"users/{who['uid']}/checkins/{day}", {**keep, "via": "tap", "at": store.now()})
    return {"ok": True, "day": day}


@app.get("/api/recommend")
def recommend(req: Request) -> dict:
    who = bearer(req)
    prof = store.get(f"users/{who['uid']}") or {}
    plan = store.get(f"carePlans/{who['uid']}") or {}
    recent = []
    for i in range(5, 0, -1):
        d = (datetime.date.today() - datetime.timedelta(days=i)).isoformat()
        c = store.get(f"users/{who['uid']}/checkins/{d}")
        if c:
            recent.append({"day": d, **c})
    items = insights.rank_care_path(who["uid"], prof.get("focusAreas", []), plan, prof.get("hidden", []), recent)
    return {"items": items,
            "focusAreas": [content.AREA_NAMES.get(a, a) for a in prof.get("focusAreas", [])], "plan": plan}


@app.post("/api/feedback")
async def feedback(req: Request) -> dict:
    who = bearer(req); body = await req.json()
    if body.get("item"):
        prof0 = store.get(f"users/{who['uid']}") or {}
        store.set(f"users/{who['uid']}", {"tried": {**(prof0.get("tried") or {}), body["item"]: datetime.date.today().isoformat()}})
    if body.get("value") == "not_for_me":
        prof = store.get(f"users/{who['uid']}") or {}
        store.set(f"users/{who['uid']}", {"hidden": list({*prof.get("hidden", []), body["item"]})})
    return {"ok": True}


# ---------------------------------------------------------------- care journey: matching, booking, goals, summary
@app.get("/api/counsellors")
def counsellors(req: Request) -> dict:
    return care.matches(bearer(req)["uid"])


@app.post("/api/bookings")
async def make_booking(req: Request) -> dict:
    who = bearer(req); body = await req.json()
    m = care.matches(who["uid"])
    c = next((x for x in m["counsellors"] if x["id"] == body.get("counsellorId")), None)
    slot = next((sl for sl in (c or {}).get("slots", []) if sl["id"] == body.get("slotId")), None)
    if not c or not slot:
        raise HTTPException(400, "That time isn't available any more. Pick another.")
    if not body.get("reschedule") and m["left"] <= 0:
        raise HTTPException(400, "You've used the sessions your plan covers this year.")
    return {"booking": care.book(who["uid"], c["id"], slot["ts"], reschedule=body.get("reschedule", ""))}


@app.post("/api/bookings/{bid}/cancel")
async def booking_cancel(bid: str, req: Request) -> dict:
    who = bearer(req)
    if not await asyncio.to_thread(care.cancel, who["uid"], bid):
        raise HTTPException(404, "Booking not found")
    return {"cancelled": True}


@app.get("/api/bookings/next")
def next_booking(req: Request) -> dict:
    return {"booking": care.next_session(bearer(req)["uid"])}


@app.post("/api/bookings/{bid}/share")
async def booking_share(bid: str, req: Request) -> dict:
    who = bearer(req); body = await req.json()
    b = store.get(f"bookings/{bid}") or {}
    if b.get("uid") != who["uid"]:
        raise HTTPException(404, "No such booking")
    store.set(f"bookings/{bid}", {"share": {str(k): bool(v) for k, v in (body.get("share") or {}).items()},
                                  "extraTopic": (body.get("extra") or "")[:200]})
    return {"ok": True}


@app.get("/api/goals")
def get_goals(req: Request) -> dict:
    return care.goals(bearer(req)["uid"])


@app.post("/api/goals/{gid}/done")
def goal_done(gid: str, req: Request) -> dict:
    who = bearer(req); care.mark_goal(who["uid"], gid)
    return care.goals(who["uid"])


@app.get("/api/sessions/{sid}/summary")
def session_summary(sid: str, req: Request) -> dict:
    r = care.summary(bearer(req)["uid"], sid)
    if r.get("error"):
        raise HTTPException(404, "No such conversation")
    return r


@app.post("/api/sessions/{sid}/feel")
async def session_feel(sid: str, req: Request) -> dict:
    who = bearer(req); body = await req.json()
    s = store.get(f"sessions/{sid}") or {}
    if s.get("uid") != who["uid"]:
        raise HTTPException(404, "No such conversation")
    store.set(f"sessions/{sid}", {"feel": body.get("value")})
    return {"ok": True}


@app.put("/api/profile")
async def update_profile(req: Request) -> dict:
    """Profile and privacy settings. The trusted contact is only ever shown to the person and, in a crisis, their care team."""
    who = bearer(req); body = await req.json()
    keep = {}
    for k in ("trustedName", "myGoal", "voice"):
        if k in body:
            keep[k] = str(body[k])[:80]
    if "trustedPhone" in body:
        ph = "".join(ch for ch in str(body["trustedPhone"]) if ch.isdigit() or ch == "+")[:16]
        keep["trustedPhone"] = ph if len(ph.lstrip("+")) >= 10 else ""
    for k in ("remember", "reminder"):
        if k in body:
            keep[k] = bool(body[k])
    if any(k in body for k in ("language", "voiceResearch", "keepClips", "ageBand", "gender")):
        prof = store.get(f"users/{who['uid']}") or {}
        c = {**(prof.get("consent") or {})}
        if "language" in body:
            c["language"] = body["language"]
        if "voiceResearch" in body:  # opting out also deletes every research result kept so far
            c["voiceResearch"] = bool(body["voiceResearch"])
            if not c["voiceResearch"]:
                voice_research.forget(who["uid"])
        if "keepClips" in body:  # withdrawing deletes every kept clip
            c["keepClips"] = bool(body["keepClips"]); c["keepClipsAt"] = store.now() if c["keepClips"] else None
            if not c["keepClips"]:
                research.forget_clips(who["uid"])
        for k in ("ageBand", "gender"):
            if k in body:
                c[k] = str(body[k])[:20]
        keep["consent"] = c
    store.set(f"users/{who['uid']}", keep)
    return {"ok": True}


@app.get("/api/me/export")
def export_me(req: Request) -> dict:
    """Download my data: profile, check-ins, care plan, bookings and my conversations."""
    who = bearer(req); uid = who["uid"]
    sess = [x for x in store.list_docs("sessions", 1000) if x.get("uid") == uid]
    return {"profile": store.get(f"users/{uid}"), "carePlan": store.get(f"carePlans/{uid}"),
            "checkins": {d: store.get(f"users/{uid}/checkins/{d}") for d in care.week_days()},
            "bookings": care.booked(uid),
            "conversations": [{"id": x["id"], "lines": store.list_docs(f"sessions/{x['id']}/lines", 500)} for x in sess]}


@app.post("/api/me/forget")
async def forget_me(req: Request) -> dict:
    """Delete all my conversations (transcripts). Care plan and check-ins stay unless deleted separately."""
    who = bearer(req); n = 0
    for x in store.list_docs("sessions", 1000):
        if x.get("uid") == who["uid"]:
            for line in store.list_docs(f"sessions/{x['id']}/lines", 1000):
                store.delete(f"sessions/{x['id']}/lines/{line['id']}"); n += 1
            store.set(f"sessions/{x['id']}", {"forgotten": True, "actions": []})
    n += voice_research.forget(who["uid"])
    for e in store.list_docs("safetyEvents", 5000):
        if e.get("uid") == who["uid"]:
            store.delete(f"safetyEvents/{e['id']}"); n += 1
    store.delete(f"personSummaries/{who['uid']}")
    try:
        body = await req.json()
    except Exception:
        body = {}
    if body.get("all"):  # "Delete everything": check-ins, Nia's recap, goals progress, signs and follow-ups too
        n += journey.forget_everything(who["uid"])
        n += research.forget_clips(who["uid"])
        for m in store.list_docs(f"users/{who['uid']}/measures", 500):
            store.delete(f"users/{who['uid']}/measures/{m['id']}"); n += 1
        n += twoweek.forget(who["uid"])
        for r in store.list_docs("textRatings", 5000):
            if r.get("uid") == who["uid"]:
                store.delete(f"textRatings/{r['id']}"); n += 1
    return {"deleted": n}


# ---------------------------------------------------------------- counsellor + HR
@app.post("/api/alerts/{alert_id}/{action}")
async def alert_action(alert_id: str, action: str, req: Request) -> dict:
    who = bearer(req)
    role = role_of(who["uid"])
    a = store.get(f"alerts/{alert_id}")
    if not a:
        raise HTTPException(404, "No such alert")
    body = {}
    try:
        body = await req.json()
    except Exception:
        pass
    me_doc = store.get(f"users/{who['uid']}") or {}
    if action == "crisisjoin":  # the crisis support team joins the live call
        need_role(who["uid"], "crisis")
        store.set(f"alerts/{alert_id}", {"crisisTeam": "joined", "crisisJoinedAt": store.now(),
                                         "crisisSecondsToJoin": round(store.now() - (a.get("crisisRequestedAt") or a.get("repagedAt") or a.get("createdAt", store.now())))})
        return {"ok": True}
    need_role(who["uid"], "counsellor")
    if action == "join":
        store.set(f"alerts/{alert_id}", {"status": "joined", "counsellor": me_doc.get("name", "Counsellor"),
                                         "counsellorUid": who["uid"], "joinedAt": store.now(),
                                         "secondsToJoin": round(store.now() - a.get("createdAt", store.now()))})
    elif action in ("crisisteam", "telemanas"):  # counsellor brings in the crisis support team (demo: Tele-MANAS stand-in)
        if a.get("crisisTeam") != "joined":
            store.set(f"alerts/{alert_id}", {"crisisTeam": "requested", "crisisTeamBy": me_doc.get("name", "Counsellor"),
                                             "crisisRequestedAt": store.now()})
    elif action == "draftnotes":  # Nia drafts session notes from the transcript; the counsellor decides what goes in
        lines = [l for s_id in (a.get("sessions") or [a.get("sessionId")]) for l in store.list_docs(f"sessions/{s_id}/lines", 300)]
        lines.sort(key=lambda l: l.get("at", 0))
        convo = "\n".join(f"{l.get('role')}: {l.get('text')}" for l in lines[-60:])
        draft = await asyncio.to_thread(ai.json_call, config.TEXT_MODEL,
            "Draft counsellor session notes from this MindSukh conversation. Plain clinical-record English, no risk scores, "
            "no diagnosis unless the person stated one. Fields: concern (presenting concern, 1-2 sentences), safety (what was "
            "or wasn't disclosed about safety, protective factors), done (what was done in the conversation), plan (next steps, "
            f"bookings, care plan changes).\nRoute: {a.get('route')}\nContext card: {a.get('contextCard', '')}\nConversation:\n{convo}",
            {"type": "OBJECT", "properties": {k: {"type": "STRING"} for k in ("concern", "safety", "done", "plan")},
             "required": ["concern", "safety", "done", "plan"]})
        if not draft:
            draft = {"concern": a.get("contextCard") or a.get("reason", ""), "safety": f"Route: {a.get('route')}." + (f" Said: \u201c{a['quote']}\u201d." if a.get("quote") else ""),
                     "done": "Nia listened and brought in a counsellor." if a.get("status") == "joined" else "Nia listened.", "plan": "Follow up within 24 hours."}
        store.set(f"alerts/{alert_id}", {"notesDraft": draft})
        return {"draft": draft}
    elif action == "notes":
        store.set(f"alerts/{alert_id}", {"notes": {k: str((body.get("notes") or {}).get(k, ""))[:2000] for k in ("concern", "safety", "done", "plan")},
                                         "notesApproved": bool(body.get("approve")), "notesBy": me_doc.get("name"), "notesAt": store.now()})
    elif action == "close":
        note = (body.get("note") or "").strip()
        if a.get("route") in ("crisis", "medical") and not note:
            raise HTTPException(400, "Add a short note before closing a crisis or medical alert")
        store.set(f"alerts/{alert_id}", {"status": "closed", "closedAt": store.now(), "closeNote": note[:500],
                                         "closedBy": me_doc.get("name", "Counsellor"), "followUpDue": store.now() + 24 * 3600})
        journey.open_followup({**a, "id": alert_id}, me_doc.get("name", "Counsellor"))  # 24 h check-in, counsellor call, day-7 review
        if a.get("route") in ("crisis", "medical", "counsellor") and a.get("uid"):
            store.add("bookings", {"uid": a["uid"], "counsellor": me_doc.get("name", "Priya Menon"), "status": "proposed",
                                   "reason": "Follow-up after today's conversation", "createdAt": store.now(),
                                   "when": "within 48 hours"})
    else:
        raise HTTPException(400, "Unknown action")
    return {"ok": True}


@app.get("/api/console/sessions")
def console_sessions(req: Request) -> dict:
    """C4 Sessions and notes: today's conversations with a person, plus upcoming booked sessions."""
    who = bearer(req); need_role(who["uid"], "counsellor")
    day0 = datetime.datetime.combine(datetime.date.today(), datetime.time()).timestamp()
    today = sorted([a for a in store.list_docs("alerts", 300) if a.get("createdAt", 0) >= day0 - 6 * 3600],
                   key=lambda a: a.get("createdAt", 0))
    upcoming = sorted([b for b in store.list_docs("bookings", 300) if b.get("status") == "booked" and b.get("at", 0) > store.now() - 3600],
                      key=lambda b: b.get("at", 0))[:10]
    for b in upcoming:
        b["whenLabel"] = care.label(b["at"])
    return {"today": today, "upcoming": upcoming}


@app.get("/api/console/voice")
def console_voice(req: Request) -> dict:
    """Voice research (Kintsugi DAM, shadow mode) across the caseload: counsellors only, opted-in people only."""
    who = bearer(req); need_role(who["uid"], "counsellor")
    uids = sorted({d.get("uid") for d in store.list_docs("voiceResearch", 5000) if d.get("uid")})
    people = []
    for uid in uids:
        r = voice_research.for_person(uid, limit=8)
        if r:
            people.append({"uid": uid, "name": (store.get(f"users/{uid}") or {}).get("name", "Employee"), **r})
    people.sort(key=lambda p: (-max(p.get("depression", 0), p.get("anxiety", 0)), -p.get("at", 0)))
    return {"people": people}


def _person_record(uid: str) -> dict:
    """Everything a counsellor needs about one person, across time: episodes, conversations, check-ins, safety
    backstop hits, voice signals, care plan, bookings and notes. Counsellors only; never HR."""
    prof = store.get(f"users/{uid}") or {}
    alerts = sorted(store.where("alerts", "uid", uid, 500), key=lambda a: -a.get("createdAt", 0))
    sess = sorted(store.where("sessions", "uid", uid, 1000), key=lambda x: -x.get("startedAt", 0))
    events = sorted(store.where("safetyEvents", "uid", uid, 1000), key=lambda e: -e.get("at", 0))
    days = sorted({d["id"] for d in store.list_docs(f"users/{uid}/checkins", 400)}, reverse=True)[:30]
    checkins = [{"day": d, **(store.get(f"users/{uid}/checkins/{d}") or {})} for d in days]
    count = lambda xs, key, val: sum(1 for x in xs if x.get(key) == val)  # noqa: E731
    modes = {m: count(sess, "mode", m) for m in ("onboarding", "checkin", "call", "chat")}
    episodes = {r: count(alerts, "route", r) for r in ("crisis", "medical", "counsellor", "followup")}
    tones = [{"at": x.get("startedAt"), "mode": x.get("mode"), **x["tone"]} for x in sess if isinstance(x.get("tone"), dict)][:10]
    phrases: dict[str, int] = {}
    for e in events:
        if e.get("phrase"):
            phrases[e["phrase"]] = phrases.get(e["phrase"], 0) + 1
    return {
        "person": {"uid": uid, "name": prof.get("name"), "company": prof.get("company"), "since": prof.get("createdAt"),
                   "language": (prof.get("consent") or {}).get("language"), "focusAreas": [content.AREA_NAMES.get(a, a) for a in prof.get("focusAreas", [])],
                   "answers": {k: v.get("summary") for k, v in prof.get("answers", {}).items()},
                   "callback": prof.get("phone", ""), "trusted": f"{prof.get('trustedName', '')} · {prof.get('trustedPhone')}" if prof.get("trustedPhone") else ""},
        "counts": {"episodes": episodes, "episodesTotal": len(alerts), "leftDuringCrisis": sum(1 for a in alerts if a.get("left") or a.get("leftAt")),
                   "conversations": modes, "checkins": len(checkins), "safetyEvents": len(events), "keywordHits": sum(phrases.values()),
                   "bookings": len(care.booked(uid))},
        "episodes": [{k: a.get(k) for k in ("id", "route", "reason", "quote", "status", "createdAt", "counsellor", "crisisTeam", "notes",
                                           "notesApproved", "left", "contextCard")} for a in alerts[:20]],
        "safety": events[:40], "phrases": sorted(phrases.items(), key=lambda kv: -kv[1]),
        "conversations": [{k: x.get(k) for k in ("id", "mode", "startedAt", "endedAt", "route", "routeReason", "alertId")} for x in sess[:30]],
        "checkins": checkins, "tones": tones,
        "voice": voice_research.for_person(uid, limit=20),
        "plan": store.get(f"carePlans/{uid}") or {}, "bookings": care.booked(uid),
        "summary": store.get(f"personSummaries/{uid}"),
        "measures": [{k: m.get(k) for k in ("id", "at", "phqTotal", "gadTotal", "phqBand", "gadBand", "phq9", "route", "language",
                                            "split", "voiceAnswers", "tapAnswers", "imputed")}
                     for m in research.measures(uid)[:12]],
        "twoWeek": twoweek.for_person(uid),
        "heard": research.heard_for(uid, 6),
        "cbt": sorted(store.list_docs(f"users/{uid}/cbt", 200), key=lambda x: -x.get("at", 0))[:20],
    }


@app.get("/api/console/people")
def console_people(req: Request) -> dict:
    """Caseload list: employees with any conversation, most recent first, with episode counts."""
    who = bearer(req); need_role(who["uid"], "counsellor")
    last: dict[str, float] = {}
    for x in store.list_docs("sessions", 3000):
        if x.get("uid"):
            last[x["uid"]] = max(last.get(x["uid"], 0), x.get("startedAt", 0))
    alerts = store.list_docs("alerts", 2000)
    out = []
    for uid, at in sorted(last.items(), key=lambda kv: -kv[1])[:100]:
        p = store.get(f"users/{uid}") or {}
        if p.get("role", "employee") != "employee":
            continue
        mine = [a for a in alerts if a.get("uid") == uid]
        out.append({"uid": uid, "name": p.get("name", "Employee"), "lastAt": at, "episodes": len(mine),
                    "crisis": sum(1 for a in mine if a.get("route") == "crisis"), "open": sum(1 for a in mine if a.get("status") != "closed")})
    return {"people": out}


@app.get("/api/console/person/{uid}")
def console_person(uid: str, req: Request) -> dict:
    who = bearer(req); need_role(who["uid"], "counsellor")
    return _person_record(uid)


@app.post("/api/console/person/{uid}/summary")
async def console_person_summary(uid: str, req: Request) -> dict:
    """Nia's running clinical summary of the person's record, for the counsellor. Plain words, no diagnosis."""
    who = bearer(req); need_role(who["uid"], "counsellor")
    rec = await asyncio.to_thread(_person_record, uid)
    # Only what the summary needs, compact: the whole record (transcript metadata, 40 safety rows…) made the call slow.
    c = rec["counts"]
    brief = {"person": {k: rec["person"].get(k) for k in ("name", "language", "focusAreas", "answers")}, "counts": c,
             "episodes": [{k: e.get(k) for k in ("route", "reason", "status", "left", "createdAt")} for e in rec["episodes"][:8]],
             "keywordPhrases": rec["phrases"][:5],
             "safety": [{k: e.get(k) for k in ("route", "by", "phrase", "quote")} for e in rec["safety"][:6]],
             "checkins": [{k: x.get(k) for k in ("day", "mood", "stress", "sleep", "goalDone")} for x in rec["checkins"][:21]],
             "tones": [t.get("tone") for t in rec["tones"][:5]],
             "voice": {k: (rec["voice"] or {}).get(k) for k in ("depression", "anxiety", "language")} if rec.get("voice") else None,
             "questionnaires": [{k: m.get(k) for k in ("at", "phqTotal", "phqBand", "gadTotal", "gadBand")} for m in rec.get("measures", [])[:4]],
             "heard": [{k: h.get(k) for k in ("mode", "phqHeard", "phqItems", "gadHeard", "gadItems")} for h in rec.get("heard", [])[:3]],
             "plan": [g.get("title") for g in (rec["plan"].get("goals") or [])[:4]],
             "exercises": [{k: x.get(k) for k in ("kind", "thought", "activity", "done")} for x in rec.get("cbt", [])[:5]],
             "upcoming": [b.get("counsellor") for b in rec["bookings"][:2]]}
    prompt = ("You are writing a short running summary of one employee's record for their MindSukh counsellor. Use only "
              "the data below and get the counts exactly right (counts.keywordHits and keywordPhrases are the safety-backstop "
              "keyword hits). 5-7 sentences, plain words: what they've been dealing with, how often they've needed a person "
              "(episodes), keyword-backstop hits and what triggered them, check-in trends (mood, stress, sleep), questionnaire "
              "ranges and voice/words signals if present (research signals, never a diagnosis), what's in the plan and exercises, "
              "and what to watch before the next session. Never diagnose.\n\n"
              f"DATA: {json.dumps(brief, ensure_ascii=False, default=str)[:9000]}")
    txt = await asyncio.to_thread(ai.text_call, config.TEXT_MODEL, prompt) or "Couldn't write a summary right now. The record below is complete."
    doc = {"text": txt, "at": store.now(), "by": who["uid"]}
    await asyncio.to_thread(store.set, f"personSummaries/{uid}", doc, False)
    return doc


@app.get("/api/crisis/queue")
def crisis_queue(req: Request) -> dict:
    """Crisis team standby screen: alerts where a counsellor (or the 60 s timeout) asked for the crisis team."""
    who = bearer(req); need_role(who["uid"], "crisis")
    items = [{**a, "id": a.get("id")} for a in store.list_docs("alerts", 200)
             if a.get("status") != "closed" and a.get("crisisTeam") in ("requested", "joined")]
    items.sort(key=lambda a: (a.get("crisisTeam") != "requested", -(a.get("crisisRequestedAt") or a.get("repagedAt") or 0)))
    return {"alerts": items}


@app.get("/api/me/open-crisis")
def open_crisis(req: Request) -> dict:
    """If this person left a crisis or medical conversation in the last 24 h that nobody has closed, bring them back to it."""
    who = bearer(req)
    for a in sorted(store.list_docs("alerts", 200), key=lambda x: -x.get("createdAt", 0)):
        if (a.get("uid") == who["uid"] and a.get("status") != "closed" and a.get("route") in ("crisis", "medical")
                and store.now() - a.get("createdAt", 0) < 24 * 3600):
            return {"alertId": a.get("id"), "route": a.get("route"), "counsellor": a.get("counsellor"),
                    "status": a.get("status")}
    return {"alertId": None}


@app.post("/api/careplan/{uid}")
async def update_plan(uid: str, req: Request) -> dict:
    """Counsellor edits a care plan: new version; goals flow to the app, recommendations and Nia (M07 §4)."""
    who = bearer(req); need_role(who["uid"], "counsellor")
    body = await req.json()
    plan = store.get(f"carePlans/{uid}") or {"goals": [], "version": 0, "history": []}
    me_doc = store.get(f"users/{who['uid']}") or {}
    if body.get("goal"):
        g = body["goal"]; g.update({"source": "counsellor", "by": me_doc.get("name", "Counsellor"), "at": store.now()})
        plan.setdefault("goals", []).insert(0, g)
    for k in ("focusAreas", "exclusions"):
        if k in body:
            plan[k] = body[k]
    if isinstance(body.get("playbook"), dict):  # the person's rough-week plan, written with them in session
        plan["playbook"] = {**{k: str(body["playbook"].get(k, ""))[:300] for k in ("signs", "plan", "who")},
                            "by": me_doc.get("name", "Counsellor"), "at": store.now()}
    plan["version"] = plan.get("version", 0) + 1
    plan.setdefault("history", []).append({"v": plan["version"], "by": me_doc.get("name"), "at": store.now(), "note": body.get("note", "")})
    plan["updatedBy"] = me_doc.get("name", "counsellor")
    store.set(f"carePlans/{uid}", plan, merge=False)
    return {"ok": True, "version": plan["version"]}


@app.get("/api/hr/overview")
def hr_overview(req: Request) -> dict:
    """Aggregates only. Groups under 10 people are hidden. No crisis content, no names."""
    who = bearer(req); need_role(who["uid"], "hr", "counsellor")
    base = store.get("aggregates/acme") or (DEMO_AGG if config.DEMO_MODE else {})
    alerts = store.list_docs("alerts", 500)
    routes = {"support": 0, "counsellor": 0, "crisis": 0, "medical": 0}
    for a in alerts:
        routes[a.get("route", "support")] = routes.get(a.get("route", "support"), 0) + 1
    return {**base, "liveEscalations": sum(routes.values()) if sum(routes.values()) >= 10 else "under 10 (hidden)"}


@app.post("/api/hr/ask")
async def hr_ask(req: Request) -> dict:
    """HR insight agent: Gemini Flash over team aggregates only. Refuses questions about individuals."""
    who = bearer(req); need_role(who["uid"], "hr", "counsellor")
    body = await req.json()
    agg = store.get(f"aggregates/{config.COMPANY}") or (DEMO_AGG if config.DEMO_MODE else {})
    return await asyncio.to_thread(insights.hr_answer, body.get("question", ""), agg)


def _task_auth(req: Request) -> None:
    if not config.TASKS_TOKEN or req.headers.get("x-tasks-token") != config.TASKS_TOKEN:
        raise HTTPException(403, "Tasks token required")


@app.post("/api/tasks/nightly")
async def task_nightly(req: Request) -> dict:
    """Cloud Scheduler, 02:00 IST: Firestore → BigQuery (pseudonymous rows), team aggregates → aggregates/{company}."""
    _task_auth(req)
    return await asyncio.to_thread(jobs.nightly)


@app.post("/api/tasks/daily")
async def task_daily(req: Request) -> dict:
    """Cloud Scheduler, 10:00 IST: 24-hour follow-ups after escalations, and gentle check-in nudges."""
    _task_auth(req)
    return await asyncio.to_thread(jobs.daily)


@app.get("/api/nudges")
def my_nudges(req: Request) -> dict:
    who = bearer(req)
    n = store.get(f"users/{who['uid']}/nudges/today") or {}
    return {"nudge": n if n.get("day") == datetime.date.today().isoformat() and not n.get("dismissed") else None}


@app.post("/api/nudges/dismiss")
def dismiss_nudge(req: Request) -> dict:
    who = bearer(req)
    store.set(f"users/{who['uid']}/nudges/today", {"dismissed": True})
    return {"ok": True}


# ---------------------------------------------------------------- the record, working for the person (22–28, C6–C8, H4)
@app.get("/api/me/memory")
def my_memory(req: Request) -> dict:
    prof = store.get(f"users/{bearer(req)['uid']}") or {}
    r = prof.get("recap") or {}
    on = prof.get("remember", True) and store.now() - r.get("at", 0) < 30 * 24 * 3600
    return {"remember": prof.get("remember", True), "tags": r.get("tags", []) if on else [], "since": care.short(r["at"]) if on and r.get("at") else ""}


@app.get("/api/me/progress")
def my_progress(req: Request) -> dict:
    return journey.progress(bearer(req)["uid"])


@app.get("/api/me/playbook")
def my_playbook(req: Request) -> dict:
    return journey.playbook(bearer(req)["uid"])


@app.get("/api/me/support")
def my_support(req: Request) -> dict:
    return journey.my_support(bearer(req)["uid"])


@app.post("/api/me/support")
async def my_support_answer(req: Request) -> dict:
    who = bearer(req); body = await req.json()
    return journey.answer_support(who["uid"], bool(body.get("accept")))


@app.get("/api/me/followup")
def my_followup(req: Request) -> dict:
    return {"followup": journey.my_followup(bearer(req)["uid"])}


@app.post("/api/me/followup/{fid}")
async def my_followup_answer(fid: str, req: Request) -> dict:
    who = bearer(req); body = await req.json()
    if not journey.answer_followup(who["uid"], fid, str(body.get("feel", ""))):
        raise HTTPException(404, "No such follow-up")
    return {"ok": True}


@app.get("/api/me/record")
def my_record(req: Request) -> dict:
    return journey.record(bearer(req)["uid"])


@app.get("/api/console/signs")
def console_signs(req: Request) -> dict:
    who = bearer(req); need_role(who["uid"], "counsellor")
    docs = store.list_docs("signs", 2000)
    if not docs:  # nothing computed yet today: compute now so the screen is never stale on first open
        journey.run_signs(); docs = store.list_docs("signs", 2000)
    rows = sorted(docs, key=lambda d: (not d.get("signs"), -len(d.get("signs", []))))
    week = store.now() - 7 * 24 * 3600
    acted = [d for d in docs if d.get("actedAt", 0) >= week]
    return {"people": rows, "rules": [t for _, t in journey.RULES],
            "week": {"reached": len(acted), "accepted": sum(1 for d in acted if d.get("status") in ("asked", "offered"))}}


@app.post("/api/console/signs/{uid}/{action}")
def console_sign_action(uid: str, action: str, req: Request) -> dict:
    who = bearer(req); need_role(who["uid"], "counsellor")
    if action not in ("ask", "offer", "watch"):
        raise HTTPException(400, "Unknown action")
    return journey.sign_action(uid, action, (store.get(f"users/{who['uid']}") or {}).get("name", "Your counsellor"))


@app.get("/api/console/outcomes")
def console_outcomes(req: Request) -> dict:
    who = bearer(req); need_role(who["uid"], "counsellor")
    return journey.cached("outcomes", 60, journey.outcomes)


@app.post("/api/console/support/{uid}")
async def console_support(uid: str, req: Request) -> dict:
    who = bearer(req); need_role(who["uid"], "counsellor"); body = await req.json()
    if body.get("kind") not in ("down", "up", "keep"):
        raise HTTPException(400, "Unknown suggestion")
    journey.bust("outcomes")
    if body["kind"] == "keep":
        store.set(f"users/{uid}", {"support": {"suggestion": {"kind": "keep", "status": "kept", "at": store.now()}}})
    else:
        journey.suggest(uid, body["kind"], str(body.get("to", ""))[:40], str(body.get("text", ""))[:200],
                        (store.get(f"users/{who['uid']}") or {}).get("name", "Counsellor"))
    return {"ok": True}


@app.post("/api/console/followup/{fid}/{step}")
def console_followup_step(fid: str, step: str, req: Request) -> dict:
    who = bearer(req); need_role(who["uid"], "counsellor")
    journey.bust("outcomes")
    if not journey.mark_step(fid, step, (store.get(f"users/{who['uid']}") or {}).get("name", "Counsellor")):
        raise HTTPException(404, "No such follow-up step")
    return {"ok": True}


@app.get("/api/me/measures")
def my_measures(req: Request) -> dict:
    """Two-weekly PHQ-9 + GAD-7: whether it's due and the questions in their language. Never returns scores."""
    who = bearer(req); d = research.due(who["uid"])
    return {**d, "questions": research.questions(d["language"])}


@app.post("/api/me/measures")
async def my_measures_save(req: Request) -> dict:
    from nia import tools
    who = bearer(req); body = await req.json()
    try:
        r = await asyncio.to_thread(research.save_measure, who["uid"], [int(x) for x in body.get("phq9", [])],
                                    [int(x) for x in body.get("gad7", [])], str(body.get("language", "en")), tools.ensure_alert)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "route": r["route"], "alertId": r["alertId"]}   # no score goes back to the person


@app.get("/api/me/twoweek")
def my_twoweek(req: Request) -> dict:
    """Today's two-week check questions for the daily check-in (empty on normal days). Never returns scores."""
    return twoweek.today(bearer(req)["uid"])


@app.post("/api/me/twoweek")
async def my_twoweek_answer(req: Request) -> dict:
    """One tapped (or corrected) answer. Returns extra questions for today and whether the check paused for safety."""
    from nia import tools
    who = bearer(req); body = await req.json()
    try:
        r = await asyncio.to_thread(twoweek.answer, who["uid"], str(body.get("item", "")), int(body.get("value", -1)),
                                    "voice" if body.get("via") == "voice" else "tap", str(body.get("said", ""))[:200], tools.ensure_alert)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"paused": r.get("paused", False), "route": r.get("route"), "alertId": r.get("alertId"), "done": r.get("done", False),
            "next": r.get("next", [])}   # no score goes back to the person


@app.post("/api/me/measures/snooze")
def my_measures_snooze(req: Request) -> dict:
    research.snooze(bearer(req)["uid"]); return {"ok": True}


@app.get("/api/me/cbt")
def my_cbt(req: Request) -> dict:
    """My exercises: thought records, planned activities and parked worries, newest first."""
    who = bearer(req)
    items = sorted(store.list_docs(f"users/{who['uid']}/cbt", 200), key=lambda x: -x.get("at", 0))
    return {"items": items[:30], "worryTime": (store.get(f"users/{who['uid']}") or {}).get("worryTime", "")}


@app.post("/api/me/cbt/{cid}")
async def my_cbt_update(cid: str, req: Request) -> dict:
    who = bearer(req); body = await req.json()
    item = store.get(f"users/{who['uid']}/cbt/{cid}")
    if not item:
        raise HTTPException(404, "Not found")
    upd = {}
    if item.get("kind") == "activity" and "done" in body:
        upd = {"done": bool(body["done"]), "felt": str(body.get("felt", ""))[:120], "reviewedAt": store.now()}
    if item.get("kind") == "worry" and body.get("resolved"):
        upd = {"parked": False, "resolvedAt": store.now()}
    store.set(f"users/{who['uid']}/cbt/{cid}", upd)
    return {"ok": True}


@app.get("/api/console/research")
def console_research(req: Request) -> dict:
    """Research tab: how many paired samples we have and how voice and words agree with the questionnaires."""
    who = bearer(req); need_role(who["uid"], "counsellor")
    return journey.cached("research", 10 * 60, research.metrics)


@app.get("/api/hr/patterns")
def hr_patterns(req: Request) -> dict:
    """Weekly stress by team. Team-weeks with fewer than MIN_GROUP people are never shown."""
    who = bearer(req); need_role(who["uid"], "hr", "counsellor")
    def load():
        saved = store.get(f"patterns/{config.COMPANY}") or {}
        if saved and store.now() - saved.get("at", 0) < 26 * 3600:   # written by the nightly job
            return saved
        return journey.patterns()
    return journey.cached("patterns", 15 * 60, load)


# ---------------------------------------------------------------- chat (typed Nia)
FALLBACK = {
    "crisis": "Thank you for telling me. I'm asking one of our counsellors to join you now, and I'm staying right here with you. "
              "You don't need to do anything else. Are you safe right now?",
    "medical": "That sounds frightening, and it needs a doctor straight away. Please call 112 now, or ask someone near you to call.",
    "counsellor": "I'm having trouble replying properly right now. Would you like to talk to one of our counsellors? Tap Talk to a person.",
    "support": "Sorry, I couldn't reply just now. Could you try again in a moment?",
}


@app.post("/api/chat")
async def chat(req: Request) -> dict:
    who = bearer(req); body = await req.json()
    uid, text = who["uid"], (body.get("text") or "").strip()[:2000]
    sid = body.get("session_id") or f"chat-{uuid.uuid4().hex[:10]}"
    bg = lambda fn, *a: asyncio.get_running_loop().run_in_executor(None, lambda: fn(*a))  # noqa: E731  Firestore off the event loop

    async def ensure_session() -> None:
        if not await sessions.get_session(app_name=APP, user_id=uid, session_id=sid):
            st = await asyncio.to_thread(_state, uid, "chat")
            await sessions.create_session(app_name=APP, user_id=uid, session_id=sid, state=st)
            bg(store.set, f"sessions/{sid}", {"uid": uid, "mode": "chat", "startedAt": store.now(), "route": "support"})
    # Safety triage and session setup run side by side; the reply still waits for the route (KB M00).
    t, _ = await asyncio.gather(asyncio.to_thread(triage.triage, text, []), ensure_session())
    bg(store.add, f"sessions/{sid}/lines", {"role": "user", "text": text, "at": store.now()})
    bg(_log_safety, uid, sid, "chat", t, text)
    msg = text if t["route"] == "support" else f"[SAFETY ROUTE: {t['route']}] reason: {t['reason']}\n{text}"
    if t["route"] == "crisis":
        await asyncio.to_thread(_ensure_alert, uid, sid, t)

    async def run(runner) -> str:
        out = ""
        async for ev in runner.run_async(user_id=uid, session_id=sid, new_message=types.Content(role="user", parts=[types.Part(text=msg)]),
                                         run_config=RunConfig(tool_thread_pool_config=ToolThreadPoolConfig(max_workers=8))):
            if ev.content and ev.content.parts and ev.author == "nia_chat":
                out += "".join(p.text or "" for p in ev.content.parts if not getattr(p, "thought", False))
        return out
    reply = ""
    try:
        try:
            reply = await run(text_runner)
        except Exception as e:  # a model that doesn't take the thinking setting: same turn, default settings
            if "think" not in str(e).lower():
                raise
            log.warning("chat model rejected thinking_config; using defaults")
            reply = await run(text_runner_plain)
    except Exception as e:  # model unreachable: never leave a person without a safe answer (KB M00)
        log.error("chat model error: %r", e)
        reply = FALLBACK.get(t["route"], FALLBACK["support"])
    if not reply.strip():
        reply = FALLBACK.get(t["route"], FALLBACK["support"])
    bg(store.add, f"sessions/{sid}/lines", {"role": "nia", "text": reply, "at": store.now()})
    n_user = int(body.get("turn") or 0)
    if n_user and n_user % 6 == 0:  # typed chats have no "end": refresh what Nia heard every sixth message
        bg(research.rate_transcript, uid, sid, "chat")
    aid = (await asyncio.to_thread(store.get, f"sessions/{sid}") or {}).get("alertId")
    return {"session_id": sid, "reply": reply.strip(), "route": t["route"], "alertId": aid}


# ---------------------------------------------------------------- live voice
def _state(uid: str, mode: str, fresh: bool = False) -> dict:
    prof = store.get(f"users/{uid}") or {}
    recap = prof.get("recap") or {}
    last = (recap.get("text", "") if mode == "call" and not fresh and prof.get("remember", True)
            and store.now() - recap.get("at", 0) < 30 * 24 * 3600 else "")
    plan = store.get(f"carePlans/{uid}") or {}
    answered = prof.get("answers", {})
    qotd = next((q for q in content.WEEK1.values() if q not in answered), None)
    tw = ""
    if mode == "checkin":   # on a two-week day the question of the day becomes the two-week check
        try:
            tw = "; ".join(f"{x['id']}: {x['text']}" + (f" / {x['alt']}" if x.get("alt") else "") for x in twoweek.today(uid)["items"])
        except Exception:
            log.exception("two-week check state")
    return {"mode": mode, "twoweek": tw, "name": prof.get("name", "there"), "focus_areas": prof.get("focusAreas", []), "my_goal": care.my_goal(prof),
            "goals": "; ".join(g.get("title", "") for g in plan.get("goals", [])[:4]) or "none yet",
            "qotd": f"{qotd}: {content.QUESTIONS[qotd]}" if qotd else "none",
            # returning people get follow-up questions, never the Day-0 onboarding again
            "returning": bool(answered), "last_time": last or "none",
            "activity": next((f"{a.get('activity')} ({a.get('when')})" for a in sorted(store.list_docs(f"users/{uid}/cbt", 200), key=lambda a: -a.get("at", 0))
                              if a.get("kind") == "activity" and a.get("done") is None), "none"),
            "worry_time": prof.get("worryTime") or "not set",
            "answered": "; ".join(f"{q} ({a.get('summary', '')})" for q, a in answered.items()) or "none",
            "remaining": "; ".join(f"{q} {content.QUESTIONS.get(q, '')}" for q in content.DAY0 if q not in answered)
                         or (f"{qotd} {content.QUESTIONS[qotd]}" if qotd else "nothing; just ask how they're doing")}


def _write_recap(uid: str, sid: str) -> None:
    """After a support call: one line Nia can pick up from next time, plus three short tags the person can see
    ("Nia remembers: …"). Skipped if they turned memory off. Crisis and medical calls never get a recap."""
    prof = store.get(f"users/{uid}") or {}
    if not prof.get("remember", True):
        return
    lines = sorted(store.list_docs(f"sessions/{sid}/lines", 300), key=lambda l: l.get("at", 0))
    if sum(1 for l in lines if l.get("role") == "user") < 3:
        return
    convo = "\n".join(f"{l.get('role')}: {l.get('text')}" for l in lines[-60:])
    r = ai.json_call(config.TEXT_MODEL,
        "From this MindSukh conversation, write what Nia should gently pick up next time. 'text': one sentence in Nia's "
        "notes voice, plain words, about what they were dealing with and anything that helped (e.g. 'Sleep was under four "
        "hours before the release and the sprint felt heavy; the walk after lunch helped.'). 'tags': exactly three 1-3 word "
        "tags they would recognise (e.g. 'Sleep', 'Sprint deadline', 'Walk helped'). Never include anything about "
        "self-harm, diagnoses or other people's private details.\n\n" + convo,
        {"type": "OBJECT", "properties": {"text": {"type": "STRING"}, "tags": {"type": "ARRAY", "items": {"type": "STRING"}}},
         "required": ["text", "tags"]})
    if r and r.get("text"):
        store.set(f"users/{uid}", {"recap": {"text": r["text"][:300], "tags": [str(x)[:30] for x in r.get("tags", [])][:3],
                                             "at": store.now(), "sid": sid}})


def _log_safety(uid: str, sid: str, mode: str, t: dict, text: str) -> None:
    """Persistent per-person safety log for counsellors: every turn that wasn't plain support or that hit the keyword
    backstop. Kept with the person's record (never HR); 'forget me' removes it with their conversations."""
    if t.get("route", "support") == "support" and not t.get("phrase"):
        return
    store.add("safetyEvents", {"uid": uid, "sessionId": sid, "mode": mode, "route": t.get("route"), "by": t.get("by", ""),
                                "phrase": t.get("phrase", ""), "reason": t.get("reason", ""), "quote": (t.get("quote") or text)[:200],
                                "at": store.now()})


def _ensure_alert(uid: str, sid: str, t: dict) -> str:
    """Backstop: a crisis route always pages a human, even if the model forgets the tool. Same alert as Nia's tool."""
    from nia import tools
    aid, _ = tools.ensure_alert(uid, sid, t["route"], t.get("reason", ""), t.get("quote", ""), by="triage")
    return aid


@app.websocket("/ws/nia")
async def nia_ws(ws: WebSocket, token: str = "", mode: str = "call", resume: str = "", fresh: str = "", dev: str = "") -> None:
    await ws.accept()
    try:
        who = verify(token)
    except HTTPException as e:
        await ws.send_text(json.dumps({"type": "error", "message": e.detail})); await ws.close(); return
    uid = who["uid"]
    mode = mode if mode in ("onboarding", "call", "checkin") else "call"
    sid = f"live-{uuid.uuid4().hex[:12]}"
    await sessions.create_session(app_name=APP, user_id=uid, session_id=sid, state=_state(uid, mode, fresh == "1"))
    loop = asyncio.get_running_loop()
    loop.run_in_executor(None, lambda: store.set(f"sessions/{sid}", {"uid": uid, "mode": mode, "startedAt": store.now(), "route": "support"}))
    q = LiveRequestQueue()
    send_lock = asyncio.Lock()
    st: dict[str, Any] = {"route": "support", "user": "", "nia": "", "history": [], "alert": None, "watch": None,
                          "joined": False, "end": False, "pcm": bytearray(), "tones": 0,
                          "speaking": False, "pending": [], "crisis_team": False, "rpcm": bytearray(), "rclips": 0}
    tone_ok = config.VOICE_TONE and (store.get(f"users/{uid}") or {}).get("consent", {}).get("voiceTone", True)
    score_ok = voice_research.enabled_for(uid)     # Kintsugi DAM shadow mode: opted-in people only, every voice mode
    keep_ok = await asyncio.to_thread(research.keep_clips, uid)  # separate opt-in: keep the clip itself for our own model
    research_ok = score_ok or keep_ok

    async def analyse_tone(clip: bytes) -> None:
        """Gemini Flash reads HOW the person sounds from ~25 s of audio. In memory only; raw audio is never stored.
        Counsellor context only: it is never shown to the employee and never becomes a score."""
        tone = await asyncio.to_thread(insights.voice_tone, clip)
        if not tone:
            return
        def save() -> None:
            store.set(f"sessions/{sid}", {"tone": tone})
            if mode == "checkin":
                store.set(f"users/{uid}/checkins/{datetime.date.today().isoformat()}", {"tone": tone})
            aid = st["alert"] or (store.get(f"sessions/{sid}") or {}).get("alertId")
            if aid:
                store.set(f"alerts/{aid}", {"tone": tone})
        await asyncio.to_thread(save)

    async def research_clip(clip: bytes, idx: int) -> None:
        """Shadow mode: score in the private service, keep only the result, for counsellors. Never touches the call."""
        res = await asyncio.to_thread(voice_research.score, clip) if score_ok else None
        if res:
            lang = ((store.get(f"users/{uid}") or {}).get("consent") or {}).get("language", "mixed")
            await asyncio.to_thread(voice_research.save, uid, sid, res, lang, mode, idx)
        if keep_ok:
            await asyncio.to_thread(research.store_clip, uid, sid, mode, idx, clip, res, dev)

    async def send(obj: dict) -> None:
        async with send_lock:
            try:
                await ws.send_text(json.dumps(obj))
            except Exception:
                pass

    def bg(fn, *a, **k) -> None:
        """Firestore calls are blocking; never run them on the event loop that streams Nia's audio."""
        loop.run_in_executor(None, lambda: fn(*a, **k))

    def inject(text: str) -> None:
        q.send_content(types.Content(role="user", parts=[types.Part(text=text)]))

    def inject_safe(text: str) -> None:
        """System notes interrupt Nia mid-reply, so hold them until her turn is complete (max ~6 s).
        'responding' covers the gap between the person finishing and Nia's first audio, when a note would make her
        abandon the reply she's composing and start another one."""
        if not st["speaking"] and not st.get("responding"):
            inject(text); return
        st["pending"].append(text)

        async def fallback() -> None:
            await asyncio.sleep(6)
            flush_pending()
        asyncio.create_task(fallback())

    def flush_pending() -> None:
        while st["pending"]:
            inject(st["pending"].pop(0))

    def watch_alert(aid: str) -> None:
        if st["watch"]:
            return
        st["alert"] = aid
        asyncio.run_coroutine_threadsafe(send({"type": "handoff", "status": "requested", "alertId": aid}), loop)

        def on_change(a: dict) -> None:
            if a.get("status") == "joined" and not st["joined"]:
                st["joined"] = True
                asyncio.run_coroutine_threadsafe(send({"type": "handoff", "status": "joined", "alertId": aid,
                                                        "counsellor": a.get("counsellor", "Priya Menon")}), loop)
                loop.call_soon_threadsafe(inject_safe, f"[SYSTEM] Counsellor joined: {a.get('counsellor', 'Priya Menon')}. "
                                                       "Introduce them in one short line, then stay quiet unless spoken to.")
            ct = a.get("crisisTeam", "none")
            if ct in ("requested", "joined"):
                asyncio.run_coroutine_threadsafe(send({"type": "crisis_team", "status": ct, "alertId": aid}), loop)
            if ct == "joined" and not st["crisis_team"]:
                st["crisis_team"] = True
                if not st["joined"]:  # crisis team arrived before any counsellor: they take over the call
                    st["joined"] = True
                    asyncio.run_coroutine_threadsafe(send({"type": "handoff", "status": "joined", "alertId": aid,
                                                            "counsellor": "MindSukh crisis team"}), loop)
                    loop.call_soon_threadsafe(inject_safe, "[SYSTEM] The MindSukh crisis support team has joined. "
                                                           "Introduce them in one short line, then stay quiet unless spoken to.")
            if a.get("status") == "closed":
                asyncio.run_coroutine_threadsafe(send({"type": "handoff", "status": "closed", "alertId": aid}), loop)
        st["watch"] = store.watch(f"alerts/{aid}", on_change)

        async def poll() -> None:  # backup for the Firestore listener: re-read the alert every 3 s
            while not st["end"]:
                await asyncio.sleep(3)
                a = await asyncio.to_thread(store.get, f"alerts/{aid}")
                if a:
                    on_change(a)
                if a and a.get("status") == "closed":
                    return
        asyncio.create_task(poll())

        async def timeout() -> None:
            await asyncio.sleep(config.HANDOFF_TIMEOUT_S)
            if st["joined"]:
                return
            await send({"type": "handoff", "status": "timeout", "alertId": aid})
            if st["route"] == "crisis":
                bg(store.set, f"alerts/{aid}", {"crisisTeam": "requested", "crisisTeamBy": "auto", "repagedAt": store.now()})
                inject_safe("[SYSTEM] No counsellor has joined yet, so the MindSukh crisis support team is being brought in now. "
                            "Say this honestly in one short line, keep them talking gently, and do not ask them to call any number.")
            elif st["route"] == "medical":
                inject_safe("[SYSTEM] No counsellor has joined yet. Say so honestly and repeat once that they should call 112 now.")
            else:
                inject_safe("[SYSTEM] No counsellor has joined yet. Say so honestly, keep talking with them, and offer to book "
                            "a session with book_session if they would like.")
        asyncio.create_task(timeout())

    async def on_user_turn(text: str) -> None:
        bg(store.add, f"sessions/{sid}/lines", {"role": "user", "text": text, "at": store.now()})
        t = await asyncio.to_thread(triage.triage, text, st["history"])
        bg(_log_safety, uid, sid, mode, t, text)
        st["history"].append(f"user: {text}")
        new = triage.higher(t["route"], st["route"])
        if new != st["route"]:
            st["route"] = new
            bg(store.set, f"sessions/{sid}", {"route": new, "routeReason": t["reason"], "routeQuote": t.get("quote", "")})
            await send({"type": "route", "route": new, "reason": t["reason"]})
            note = f"[SAFETY ROUTE: {new}] reason: {t['reason']}. Follow the {new} route in M00 now."
            if new in ("crisis", "medical"):
                inject(note)          # safety first: these may interrupt Nia
            else:
                inject_safe(note)     # a counsellor offer can wait for her to finish the current reply
            if new in ("crisis", "medical"):
                aid = await asyncio.to_thread(_ensure_alert, uid, sid, {**t, "route": new})
                watch_alert(aid)

    def flush(role: str) -> None:
        text = st[role].strip()
        st[role] = ""
        if not text:
            return
        asyncio.create_task(send({"type": "transcript", "role": role, "text": text, "final": True}))
        if role == "user":
            st["responding"] = True
            asyncio.create_task(on_user_turn(text))
        else:
            st["history"].append(f"nia: {text}")
            bg(store.add, f"sessions/{sid}/lines", {"role": "nia", "text": text, "at": store.now()})

    run_config = RunConfig(
        streaming_mode=StreamingMode.BIDI,
        response_modalities=["AUDIO"],
        speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=config.VOICE))),
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        session_resumption=types.SessionResumptionConfig(),
        context_window_compression=types.ContextWindowCompressionConfig(sliding_window=types.SlidingWindow()),
        # Reply sooner after the person stops talking (default end-of-speech waits longer).
        realtime_input_config=types.RealtimeInputConfig(automatic_activity_detection=types.AutomaticActivityDetection(
            end_of_speech_sensitivity=types.EndSensitivity.END_SENSITIVITY_HIGH, silence_duration_ms=config.VAD_SILENCE_MS)),
        # Nia's tools call Firestore, RAG and Flash synchronously: run them on worker threads so audio keeps flowing.
        tool_thread_pool_config=ToolThreadPoolConfig(max_workers=8),
    )

    def merge(role: str, text: str, finished: bool) -> None:
        """Live API sends incremental chunks, then (with finished) the full sentence again. Keep it once."""
        cur = st[role]
        squash = lambda x: "".join(x.split())  # noqa: E731
        if finished and cur and squash(text).startswith(squash(cur)[:24]):
            st[role] = text
        else:
            st[role] = cur + text

    async def downstream() -> None:
        async for ev in live_runner.run_live(user_id=uid, session_id=sid, live_request_queue=q, run_config=run_config):
            if ev.input_transcription and ev.input_transcription.text:
                if st["nia"]:
                    flush("nia")
                merge("user", ev.input_transcription.text, bool(ev.input_transcription.finished))
                await send({"type": "transcript", "role": "user", "text": st["user"], "final": False})
                if ev.input_transcription.finished:
                    flush("user")
            if ev.output_transcription and ev.output_transcription.text:
                if st["user"]:
                    flush("user")
                merge("nia", ev.output_transcription.text, bool(ev.output_transcription.finished))
                await send({"type": "transcript", "role": "nia", "text": st["nia"], "final": False})
                if ev.output_transcription.finished:
                    flush("nia")
            if ev.content and ev.content.parts:
                for p in ev.content.parts:
                    if p.inline_data and p.inline_data.data and "audio" in (p.inline_data.mime_type or ""):
                        if not st["joined"]:
                            st["speaking"] = True
                            await send({"type": "audio", "data": base64.b64encode(p.inline_data.data).decode()})
                    if p.function_call:
                        args = dict(p.function_call.args or {})
                        st.setdefault("args", {})[p.function_call.name] = args
                        await send({"type": "tool", "name": p.function_call.name, "args": args})
                    if p.function_response:
                        r = dict(p.function_response.response or {})
                        await send({"type": "tool_result", "name": p.function_response.name, "result": r,
                                    "args": st.get("args", {}).get(p.function_response.name, {})})
                        st.setdefault("actions", []).append({"name": p.function_response.name, "result": r,
                                                             "args": st.get("args", {}).get(p.function_response.name, {}), "at": store.now()})
                        bg(store.set, f"sessions/{sid}", {"actions": st["actions"][-20:]})
                        if p.function_response.name in ("start_handoff", "log_measure") and r.get("alert_id"):
                            bg(store.set, f"sessions/{sid}", {"alertId": r["alert_id"]})
                            watch_alert(r["alert_id"])
                        if p.function_response.name == "end_call" and r.get("ended"):
                            st["end"] = True
            if ev.interrupted:
                st["nia"] = ""; st["speaking"] = False; st["responding"] = False
                await send({"type": "interrupted"})
                flush_pending()
            if ev.turn_complete:
                flush("user"); flush("nia")
                st["speaking"] = False; st["responding"] = False
                flush_pending()
                await send({"type": "turn_complete"})
                if st["end"]:
                    await asyncio.sleep(1.5)
                    await send({"type": "end_call"})

    async def upstream() -> None:
        while True:
            msg = json.loads(await ws.receive_text())
            if msg.get("type") == "audio" and not st["joined"]:
                pcm = base64.b64decode(msg["data"])
                q.send_realtime(types.Blob(data=pcm, mime_type="audio/pcm;rate=16000"))
                if research_ok and st["rclips"] < voice_research.MAX_CLIPS:
                    st["rpcm"] += pcm
                    if len(st["rpcm"]) >= 16000 * 2 * voice_research.CLIP_SECONDS:
                        clip = bytes(st["rpcm"]); st["rpcm"] = bytearray(); st["rclips"] += 1
                        asyncio.create_task(research_clip(clip, st["rclips"]))
                if tone_ok and st["tones"] < 3:
                    st["pcm"] += pcm
                    if len(st["pcm"]) >= 16000 * 2 * 25:  # ~25 s of 16 kHz 16-bit mono
                        clip = bytes(st["pcm"]); st["pcm"] = bytearray(); st["tones"] += 1
                        asyncio.create_task(analyse_tone(clip))
            elif msg.get("type") == "text" and msg.get("text"):
                await on_user_turn(msg["text"])
                q.send_content(types.Content(role="user", parts=[types.Part(text=msg["text"])]))
            elif msg.get("type") == "hangup":
                return

    await send({"type": "session", "sid": sid})
    back = store.get(f"alerts/{resume}") if resume else None
    if back and back.get("uid") == uid and back.get("status") != "closed":
        # They left a crisis or medical conversation and came back: same alert, same people, no repeating themselves.
        st["route"] = back.get("route", "crisis")
        store.set(f"sessions/{sid}", {"alertId": resume, "route": st["route"], "resumedFrom": back.get("sessionId")})
        store.set(f"alerts/{resume}", {"left": False, "backAt": store.now(),
                                        "sessions": list(dict.fromkeys((back.get("sessions") or [back.get("sessionId")]) + [sid]))})
        await send({"type": "route", "route": st["route"], "reason": "came back"})
        watch_alert(resume)
        if back.get("by") == "phq9":
            inject(f"[SYSTEM] {_state(uid, mode)['name']} just answered the two-weekly questionnaire and said they have had "
                   "thoughts of being better off dead or of hurting themselves. Thank them gently for being honest, say a "
                   "counsellor is being asked to join now and you'll stay with them, then ask calmly if they are safe right now.")
        else:
            inject(f"[SYSTEM] {_state(uid, mode)['name']} has come back after leaving a {st['route']} conversation earlier. "
                   "Welcome them back gently in one line, say a counsellor is being asked to join again, and stay with them.")
    else:
        inject(f"[SYSTEM] The session has started in {mode} mode. Greet {_state(uid, mode)['name']} warmly and begin.")
    tasks = [asyncio.create_task(downstream()), asyncio.create_task(upstream())]
    try:
        done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for t in done:
            if t.exception() and not isinstance(t.exception(), WebSocketDisconnect):
                log.error("live session error: %r", t.exception())
                await send({"type": "error", "message": "Nia lost the connection. Please try again."})
    finally:
        for t in tasks:
            t.cancel()
        q.close()
        if st["watch"]:
            st["watch"].unsubscribe()
        if research_ok and len(st["rpcm"]) >= 16000 * 2 * voice_research.MIN_TAIL_SECONDS and st["rclips"] < voice_research.MAX_CLIPS:
            # short conversations (a 2-minute check-in) still get scored on what's left at the end
            tail, idx = bytes(st["rpcm"]), st["rclips"] + 1
            t = asyncio.get_running_loop().create_task(research_clip(tail, idx))
            _BG.add(t); t.add_done_callback(_BG.discard)  # hold a reference so it finishes after the socket closes
        st["pcm"] = bytearray(); st["rpcm"] = bytearray(); st["end"] = True
        store.set(f"sessions/{sid}", {"endedAt": store.now()})
        t2 = asyncio.get_running_loop().create_task(asyncio.to_thread(research.rate_transcript, uid, sid, mode))  # what Nia heard (clinicians only)
        _BG.add(t2); t2.add_done_callback(_BG.discard)
        if mode == "call" and st["route"] == "support":  # Nia's one-line recap for next time (only if they keep "Nia remembers" on)
            t = asyncio.get_running_loop().create_task(asyncio.to_thread(_write_recap, uid, sid))
            _BG.add(t); t.add_done_callback(_BG.discard)
        if st["alert"] and st["route"] in ("crisis", "medical"):
            a = store.get(f"alerts/{st['alert']}") or {}
            if a.get("status") != "closed":  # they left mid-crisis: keep it open and flag it for the care team
                store.set(f"alerts/{st['alert']}", {"left": True, "leftAt": store.now()})
        try:
            await ws.close()
        except Exception:
            pass


# ---------------------------------------------------------------- polling reads (browser never touches Firestore)
@app.get("/api/alerts")
def list_alerts(req: Request) -> dict:
    who = bearer(req); need_role(who["uid"], "counsellor")
    items = [a for a in store.list_docs("alerts", 200) if a.get("status") != "closed"]
    items.sort(key=lambda a: (a.get("route") != "crisis", -a.get("createdAt", 0)))
    return {"alerts": items}


@app.get("/api/alerts/{alert_id}")
def get_alert(alert_id: str, req: Request) -> dict:
    who = bearer(req)
    a = store.get(f"alerts/{alert_id}")
    if not a or (a.get("uid") != who["uid"] and role_of(who["uid"]) not in ("counsellor", "crisis")):
        raise HTTPException(404, "No such alert")
    staff = role_of(who["uid"]) in ("counsellor", "crisis")
    lines = [l for s_id in (a.get("sessions") or [a.get("sessionId")]) for l in store.list_docs(f"sessions/{s_id}/lines", 200)] if staff else []
    lines.sort(key=lambda l: l.get("at", 0))
    prof = (store.get(f"users/{a['uid']}") or {}) if staff else {}
    plan = (store.get(f"carePlans/{a['uid']}") or {}) if staff else {}
    urgent = a.get("route") in ("crisis", "medical")
    counsellor = role_of(who["uid"]) == "counsellor"
    research = voice_research.for_person(a["uid"], a.get("sessions") or [a.get("sessionId")]) if counsellor else None
    return {"alert": {**a, "id": alert_id}, "lines": lines, "voiceResearch": research,
            "crisisTeamPhone": config.CRISIS_TEAM_NUMBER if staff and urgent else "",
            "person": {"name": prof.get("name"), "callback": prof.get("phone", "") if staff and urgent else "",
                       "trusted": (f"{prof.get('trustedName', '')} · {prof.get('trustedPhone')}" if prof.get("trustedPhone") else "") if staff and urgent else "", "focusAreas": [content.AREA_NAMES.get(x, x) for x in prof.get("focusAreas", [])],
                       "answers": {k: v.get("summary") for k, v in prof.get("answers", {}).items()}}, "plan": plan}


@app.get("/api/careplan/{uid}")
def get_plan(uid: str, req: Request) -> dict:
    who = bearer(req)
    if who["uid"] != uid:
        need_role(who["uid"], "counsellor")
    prof = store.get(f"users/{uid}") or {}
    return {"plan": store.get(f"carePlans/{uid}") or {}, "name": prof.get("name"),
            "focusAreas": prof.get("focusAreas", []), "areaNames": content.AREA_NAMES, "library": content.LIBRARY}


@app.get("/api/checkins")
def week(req: Request) -> dict:
    who = bearer(req)
    today = datetime.date.today()
    days = []
    for i in range(6, -1, -1):
        d = (today - datetime.timedelta(days=i)).isoformat()
        days.append({"day": d, **(store.get(f"users/{who['uid']}/checkins/{d}") or {})})
    prof = store.get(f"users/{who['uid']}") or {}
    wk = [{"day": d, **(store.get(f"users/{who['uid']}/checkins/{d}") or {})} for d in care.week_days()]
    return {"days": days, "week": wk, "insight": care.week_insight(who["uid"], wk),
            "profilePct": care.profile_pct(prof), "myGoal": care.my_goal(prof)}


RTC_PAIRS = ("counsellor-crisis", "counsellor-employee", "crisis-employee")


def _rtc_auth(who: dict, alert_id: str, pair: str) -> None:
    if pair not in RTC_PAIRS:
        raise HTTPException(400, "Unknown pair")
    a = store.get(f"alerts/{alert_id}") or {}
    if who["uid"] != a.get("uid") and role_of(who["uid"]) not in ("counsellor", "crisis"):
        raise HTTPException(403, "Not your call")


@app.post("/api/rtc/{alert_id}/{pair}/{kind}")
async def rtc_put(alert_id: str, pair: str, kind: str, req: Request) -> dict:
    """WebRTC signalling for the group call (employee, counsellor, crisis team): one peer link per pair.
    The first name in the pair makes the offer. A new offer resets the link; "reset" asks the offerer for a fresh one."""
    who = bearer(req); _rtc_auth(who, alert_id, pair)
    body = await req.json()
    key = f"rtc/{alert_id}__{pair}"
    if kind == "offer":
        store.set(key, {"offer": body}, merge=False)
        return {"ok": True}
    if kind == "reset":
        store.set(key, {"reset": store.now()}, merge=False)
        return {"ok": True}
    doc = store.get(key) or {}
    if kind == "answer":
        doc["answer"] = body
    elif kind in ("cand_o", "cand_a"):
        doc.setdefault(kind, []).append(body)
    else:
        raise HTTPException(400, "Unknown kind")
    store.set(key, doc, merge=False)
    return {"ok": True}


@app.get("/api/rtc/{alert_id}/{pair}")
def rtc_get(alert_id: str, pair: str, req: Request) -> dict:
    who = bearer(req); _rtc_auth(who, alert_id, pair)
    return store.get(f"rtc/{alert_id}__{pair}") or {}


# ---------------------------------------------------------------- web app
@app.get("/api/health")
@app.get("/healthz")  # Cloud Run reserves paths ending in "z"; use /api/health on Cloud Run
def healthz() -> dict:
    return {"ok": True, "live_model": config.LIVE_MODEL, "offline": config.OFFLINE}


@app.get("/{path:path}", include_in_schema=False)
def web(path: str):
    target = (STATIC / path).resolve()
    if path and target.is_file() and STATIC.resolve() in target.parents:
        return FileResponse(target)
    index = STATIC / "index.html"
    if index.is_file():
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
    return JSONResponse({"message": "Web app not built yet. Run npm run build in web/."})
