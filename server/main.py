"""MindSukh server: Nia live voice (ADK + Gemini Live), chat, safety triage, counsellor and HR APIs, web app."""
from __future__ import annotations

import asyncio, base64, datetime, json, logging, os, pathlib, uuid
from typing import Any

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from google.adk.agents.live_request_queue import LiveRequestQueue
from google.adk.agents.run_config import RunConfig, StreamingMode
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from nia import config, content, insights, jobs, store, triage
from nia.agent import nia_live, nia_text

log = logging.getLogger("mindsukh")
logging.basicConfig(level=logging.INFO)
APP = "mindsukh"
sessions = InMemorySessionService()
live_runner = Runner(app_name=APP, agent=nia_live, session_service=sessions)
text_runner = Runner(app_name=APP, agent=nia_text, session_service=sessions)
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
            store.set(f"users/{uid}/checkins/{d}", {"mood": mood, "stress": stress, "sleep": sleep, "via": "demo", "at": store.now()})


@app.get("/api/config")
def web_config() -> dict:
    """Firebase web config, so the same build works in any project."""
    return {"firebase": {"apiKey": os.getenv("FIREBASE_API_KEY", ""), "authDomain": os.getenv("FIREBASE_AUTH_DOMAIN", f"{config.PROJECT}.firebaseapp.com"),
                         "projectId": config.PROJECT, "appId": os.getenv("FIREBASE_APP_ID", "")},
            "allowedDomains": config.ALLOWED_DOMAINS, "demo": config.DEMO_MODE, "offline": config.OFFLINE,
            "demoLibrary": config.DEMO_LIBRARY}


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
                                                   "voiceTone": bool(body.get("voiceTone", True))},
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
    if body.get("value") == "not_for_me":
        prof = store.get(f"users/{who['uid']}") or {}
        store.set(f"users/{who['uid']}", {"hidden": list({*prof.get("hidden", []), body["item"]})})
    return {"ok": True}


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
    elif action == "close":
        note = (body.get("note") or "").strip()
        if a.get("route") in ("crisis", "medical") and not note:
            raise HTTPException(400, "Add a short note before closing a crisis or medical alert")
        store.set(f"alerts/{alert_id}", {"status": "closed", "closedAt": store.now(), "closeNote": note[:500],
                                         "closedBy": me_doc.get("name", "Counsellor"), "followUpDue": store.now() + 24 * 3600})
        if a.get("route") in ("crisis", "medical", "counsellor") and a.get("uid"):
            store.add("bookings", {"uid": a["uid"], "counsellor": me_doc.get("name", "Priya Menon"), "status": "proposed",
                                   "reason": "Follow-up after today's conversation", "createdAt": store.now(),
                                   "when": "within 48 hours"})
    else:
        raise HTTPException(400, "Unknown action")
    return {"ok": True}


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
    s = await sessions.get_session(app_name=APP, user_id=uid, session_id=sid)
    if not s:
        await sessions.create_session(app_name=APP, user_id=uid, session_id=sid, state=_state(uid, "chat"))
    t = await asyncio.to_thread(triage.triage, text, [])
    store.add(f"sessions/{sid}/lines", {"role": "user", "text": text, "at": store.now()})
    msg = text if t["route"] == "support" else f"[SAFETY ROUTE: {t['route']}] reason: {t['reason']}\n{text}"
    if t["route"] == "crisis":
        _ensure_alert(uid, sid, t)
    reply = ""
    try:
        async for ev in text_runner.run_async(user_id=uid, session_id=sid, new_message=types.Content(role="user", parts=[types.Part(text=msg)])):
            if ev.content and ev.content.parts and ev.author == "nia_chat":
                reply += "".join(p.text or "" for p in ev.content.parts if not getattr(p, "thought", False))
    except Exception as e:  # model unreachable: never leave a person without a safe answer (KB M00)
        log.error("chat model error: %r", e)
        reply = FALLBACK.get(t["route"], FALLBACK["support"])
    if not reply.strip():
        reply = FALLBACK.get(t["route"], FALLBACK["support"])
    store.add(f"sessions/{sid}/lines", {"role": "nia", "text": reply, "at": store.now()})
    aid = (store.get(f"sessions/{sid}") or {}).get("alertId")
    return {"session_id": sid, "reply": reply.strip(), "route": t["route"], "alertId": aid}


# ---------------------------------------------------------------- live voice
def _state(uid: str, mode: str) -> dict:
    prof = store.get(f"users/{uid}") or {}
    plan = store.get(f"carePlans/{uid}") or {}
    answered = prof.get("answers", {})
    qotd = next((q for q in content.WEEK1.values() if q not in answered), None)
    return {"mode": mode, "name": prof.get("name", "there"), "focus_areas": prof.get("focusAreas", []),
            "goals": "; ".join(g.get("title", "") for g in plan.get("goals", [])[:4]) or "none yet",
            "qotd": f"{qotd}: {content.QUESTIONS[qotd]}" if qotd else "none"}


def _ensure_alert(uid: str, sid: str, t: dict) -> str:
    """Backstop: a crisis route always pages a human, even if the model forgets the tool. Same alert as Nia's tool."""
    from nia import tools
    aid, _ = tools.ensure_alert(uid, sid, t["route"], t.get("reason", ""), t.get("quote", ""), by="triage")
    return aid


@app.websocket("/ws/nia")
async def nia_ws(ws: WebSocket, token: str = "", mode: str = "call", resume: str = "") -> None:
    await ws.accept()
    try:
        who = verify(token)
    except HTTPException as e:
        await ws.send_text(json.dumps({"type": "error", "message": e.detail})); await ws.close(); return
    uid = who["uid"]
    mode = mode if mode in ("onboarding", "call", "checkin") else "call"
    sid = f"live-{uuid.uuid4().hex[:12]}"
    await sessions.create_session(app_name=APP, user_id=uid, session_id=sid, state=_state(uid, mode))
    store.set(f"sessions/{sid}", {"uid": uid, "mode": mode, "startedAt": store.now(), "route": "support"})
    loop = asyncio.get_running_loop()
    q = LiveRequestQueue()
    send_lock = asyncio.Lock()
    st: dict[str, Any] = {"route": "support", "user": "", "nia": "", "history": [], "alert": None, "watch": None,
                          "joined": False, "end": False, "pcm": bytearray(), "tones": 0,
                          "speaking": False, "pending": [], "crisis_team": False}
    tone_ok = config.VOICE_TONE and (store.get(f"users/{uid}") or {}).get("consent", {}).get("voiceTone", True)

    async def analyse_tone(clip: bytes) -> None:
        """Gemini Flash reads HOW the person sounds from ~25 s of audio. In memory only; raw audio is never stored.
        Counsellor context only: it is never shown to the employee and never becomes a score."""
        tone = await asyncio.to_thread(insights.voice_tone, clip)
        if not tone:
            return
        store.set(f"sessions/{sid}", {"tone": tone})
        if mode == "checkin":
            store.set(f"users/{uid}/checkins/{datetime.date.today().isoformat()}", {"tone": tone})
        aid = st["alert"] or (store.get(f"sessions/{sid}") or {}).get("alertId")
        if aid:
            store.set(f"alerts/{aid}", {"tone": tone})

    async def send(obj: dict) -> None:
        async with send_lock:
            try:
                await ws.send_text(json.dumps(obj))
            except Exception:
                pass

    def inject(text: str) -> None:
        q.send_content(types.Content(role="user", parts=[types.Part(text=text)]))

    def inject_safe(text: str) -> None:
        """System notes interrupt Nia mid-sentence, so hold them until she finishes speaking (max ~6 s)."""
        if not st["speaking"]:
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
                store.set(f"alerts/{aid}", {"crisisTeam": "requested", "crisisTeamBy": "auto", "repagedAt": store.now()})
                inject_safe("[SYSTEM] No counsellor has joined yet, so the MindSukh crisis support team is being brought in now. "
                            "Say this honestly in one short line, keep them talking gently, and do not ask them to call any number.")
            elif st["route"] == "medical":
                inject_safe("[SYSTEM] No counsellor has joined yet. Say so honestly and repeat once that they should call 112 now.")
            else:
                inject_safe("[SYSTEM] No counsellor has joined yet. Say so honestly, keep talking with them, and offer to book "
                            "a session with book_session if they would like.")
        asyncio.create_task(timeout())

    async def on_user_turn(text: str) -> None:
        store.add(f"sessions/{sid}/lines", {"role": "user", "text": text, "at": store.now()})
        t = await asyncio.to_thread(triage.triage, text, st["history"])
        st["history"].append(f"user: {text}")
        new = triage.higher(t["route"], st["route"])
        if new != st["route"]:
            st["route"] = new
            store.set(f"sessions/{sid}", {"route": new, "routeReason": t["reason"], "routeQuote": t.get("quote", "")})
            await send({"type": "route", "route": new, "reason": t["reason"]})
            inject_safe(f"[SAFETY ROUTE: {new}] reason: {t['reason']}. Follow the {new} route in M00 now.")
            if new in ("crisis", "medical"):
                aid = _ensure_alert(uid, sid, {**t, "route": new})
                watch_alert(aid)

    def flush(role: str) -> None:
        text = st[role].strip()
        st[role] = ""
        if not text:
            return
        asyncio.create_task(send({"type": "transcript", "role": role, "text": text, "final": True}))
        if role == "user":
            asyncio.create_task(on_user_turn(text))
        else:
            st["history"].append(f"nia: {text}")
            store.add(f"sessions/{sid}/lines", {"role": "nia", "text": text, "at": store.now()})

    run_config = RunConfig(
        streaming_mode=StreamingMode.BIDI,
        response_modalities=["AUDIO"],
        speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=config.VOICE))),
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        session_resumption=types.SessionResumptionConfig(),
        context_window_compression=types.ContextWindowCompressionConfig(sliding_window=types.SlidingWindow()),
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
                        await send({"type": "tool", "name": p.function_call.name, "args": dict(p.function_call.args or {})})
                    if p.function_response:
                        r = dict(p.function_response.response or {})
                        await send({"type": "tool_result", "name": p.function_response.name, "result": r})
                        if p.function_response.name == "start_handoff" and r.get("alert_id"):
                            store.set(f"sessions/{sid}", {"alertId": r["alert_id"]})
                            watch_alert(r["alert_id"])
                        if p.function_response.name == "end_call" and r.get("ended"):
                            st["end"] = True
            if ev.interrupted:
                st["nia"] = ""; st["speaking"] = False
                await send({"type": "interrupted"})
                flush_pending()
            if ev.turn_complete:
                flush("user"); flush("nia")
                st["speaking"] = False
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

    back = store.get(f"alerts/{resume}") if resume else None
    if back and back.get("uid") == uid and back.get("status") != "closed":
        # They left a crisis or medical conversation and came back: same alert, same people, no repeating themselves.
        st["route"] = back.get("route", "crisis")
        store.set(f"sessions/{sid}", {"alertId": resume, "route": st["route"], "resumedFrom": back.get("sessionId")})
        store.set(f"alerts/{resume}", {"left": False, "backAt": store.now(),
                                        "sessions": list(dict.fromkeys((back.get("sessions") or [back.get("sessionId")]) + [sid]))})
        await send({"type": "route", "route": st["route"], "reason": "came back"})
        watch_alert(resume)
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
        st["pcm"] = bytearray(); st["end"] = True
        store.set(f"sessions/{sid}", {"endedAt": store.now()})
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
    return {"alert": {**a, "id": alert_id}, "lines": lines,
            "crisisTeamPhone": config.CRISIS_TEAM_NUMBER if staff and urgent else "",
            "person": {"name": prof.get("name"), "callback": prof.get("phone", "") if staff and urgent else "", "focusAreas": [content.AREA_NAMES.get(x, x) for x in prof.get("focusAreas", [])],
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
    return {"days": days}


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
