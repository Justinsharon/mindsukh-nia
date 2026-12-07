"""Nia's tools. Each writes to Firestore for the signed-in user (tool_context.user_id)."""
from __future__ import annotations
import re
import datetime, threading
from google.adk.tools.tool_context import ToolContext
from . import store, content, kb, config


def _today() -> str:
    return datetime.date.today().isoformat()


def record_onboarding_answer(question_id: str, answer_summary: str, tags: list[str], tool_context: ToolContext) -> dict:
    """Save one onboarding answer in plain words.

    Args:
      question_id: e.g. "OB-02" (Day-0 questions OB-01..OB-05, then week-1 ones).
      answer_summary: one short sentence in the person's own meaning. Never a diagnosis.
      tags: internal tags such as workload, deadline, uncertainty, worry, sleep_difficulty,
        short_sleep, exhaustion, no_breaks, self_critical, low_support, low_mood, sedentary.
    """
    uid = tool_context.user_id
    prof = store.get(f"users/{uid}") or {}
    answers = prof.get("answers", {})
    answers[question_id] = {"summary": answer_summary, "tags": tags, "at": store.now()}
    all_tags = [t for a in answers.values() for t in a.get("tags", [])]
    areas = content.focus_areas(all_tags)
    done = len([q for q in content.DAY0 if q in answers])
    store.set(f"users/{uid}", {"answers": answers, "focusAreas": areas, "onboardingDone": done >= 5,
                                "profileCompleteness": round(len(answers) / 12, 2)})
    if question_id == "OB-05":
        store.set(f"carePlans/{uid}", {"goals": [{"title": answer_summary, "why": "In your words, from onboarding", "source": "you"}],
                                         "focusAreas": areas, "version": 1, "updatedBy": "onboarding"}, merge=True)
    nxt = next((q for q in content.DAY0 if q not in answers), None)
    return {"saved": question_id, "day0_answered": done, "focus_areas": [content.AREA_NAMES[a] for a in areas],
            "next_question_id": nxt, "next_question": content.QUESTIONS.get(nxt) if nxt else None}


def log_checkin(mood: str = "", stress: int = 0, sleep: str = "", goal_done: str = "", question_id: str = "",
                answer: str = "", tool_context: ToolContext = None) -> dict:
    """Save today's check-in. Only pass what the person actually said; leave the rest empty.

    Args:
      mood: calm | okay | low | stressed
      stress: 1-10 if the person gave a number (never ask for one out loud; the app has a slider)
      sleep: under5 | 5-6 | 6-7 | 7-8 | 8plus
      goal_done: yes | no
      question_id / answer: the question of the day and a one-line answer
    """
    uid = tool_context.user_id
    data = {k: v for k, v in {"mood": mood, "stress": stress or None, "sleep": sleep, "goalDone": goal_done,
                               "questionId": question_id, "answer": answer, "via": "voice", "at": store.now()}.items() if v}
    store.set(f"users/{uid}/checkins/{_today()}", data)
    return {"saved": True, "fields": list(data.keys())}


def log_measure(item: str, answer: str, said: str = "", tool_context: ToolContext = None) -> dict:
    """Two-week check: save ONE answer right after the person gives it, then ask the next question.
    Only call when their reply clearly matches one answer; if unclear, ask once with the two closest answers first.

    Args:
      item: the question id from the TWO-WEEK CHECK list (p1..p9, g1..g7)
      answer: not_at_all | several_days | more_than_half | nearly_every_day
      said: the person's own words for this answer, short, in their language
    """
    from . import twoweek
    uid = tool_context.user_id
    v = twoweek.ANSWERS.get(answer)
    if v is None:
        return {"saved": False, "error": "answer must be not_at_all, several_days, more_than_half or nearly_every_day"}
    try:
        r = twoweek.answer(uid, item, v, "voice", said, ensure_alert, alert_sid=tool_context.session.id)
    except ValueError as e:
        return {"saved": False, "error": str(e)}
    twoweek.mark_session(tool_context.session.id, r.get("runId", ""))
    out = {"saved": r["saved"], "item": item, "next": [f"{x['id']}: {x['text']}" + (f" / {x['alt']}" if x.get("alt") else "")
                                                     for x in r.get("next", [])], "paused": r.get("paused", False),
           "done": r.get("done", False), "route": r.get("route")}
    if r.get("paused"):
        tool_context.state["alert_id"] = r.get("alertId")
        out["alert_id"] = r.get("alertId")
        out["instruction"] = ("STOP the two-week questions now and do not ask any more today. Thank them warmly for telling "
                              "you, in one or two sentences, with no judgement. " +
                              ("This is the CRISIS route: call start_handoff(route=\"crisis\", reason=\"two-week check "
                               "question 9\") now and follow the crisis steps in M00/M01; stay with them." if r.get("route") == "crisis" else
                               "Their counsellor has been told. Ask if they would like their counsellor to talk with them now; "
                               "if yes, call start_handoff(route=\"counsellor\", reason=\"two-week check question 9\"). "
                               "Otherwise stay with them and ask how they are doing right now."))
    elif r.get("done"):
        out["instruction"] = "That was the last two-week question for today. Thank them briefly, then finish the check-in as usual."
    return out


RANK = {"support": 0, "counsellor": 1, "medical": 2, "crisis": 3}


def alert_id_for(sid: str) -> str:
    """One alert per conversation: Nia's tool and the safety backstop always land on the same document."""
    return "al-" + sid.replace("/", "-")


def ensure_alert(uid: str, sid: str, route: str, reason: str, quote: str = "", by: str = "nia") -> tuple[str, bool]:
    """Create the conversation's alert, or raise its route on the existing one. Returns (alert_id, created)."""
    aid = (store.get(f"sessions/{sid}") or {}).get("alertId") or alert_id_for(sid)  # a resumed call keeps its alert
    a = store.get(f"alerts/{aid}")
    if a:
        if RANK.get(route, 0) > RANK.get(a.get("route", "support"), 0):
            store.set(f"alerts/{aid}", {"route": route, "reason": reason, **({"quote": quote} if quote else {})})
        return aid, False
    prof = store.get(f"users/{uid}") or {}
    store.set(f"alerts/{aid}", {"uid": uid, "name": prof.get("name", "Employee"), "sessionId": sid, "route": route,
                                 "reason": reason, "quote": quote, "status": "waiting", "by": by, "createdAt": store.now(),
                                 "language": "Hindi + English", "crisisTeam": "none", "sessions": [sid]}, merge=False)
    store.set(f"sessions/{sid}", {"alertId": aid})
    threading.Thread(target=_context_card, args=(aid, sid, uid), daemon=True).start()
    return aid, True


def start_handoff(route: str, reason: str, tool_context: ToolContext) -> dict:
    """Bring a human counsellor into this call (KB M00). Call it for crisis routes, when the
    person asks for a person, or when you suggest a counsellor and they agree to talk now.

    Args:
      route: crisis | counsellor | medical
      reason: plain words, e.g. "asked to talk to a person" or "thoughts of not wanting to live"
    """
    aid, created = ensure_alert(tool_context.user_id, tool_context.session.id, route, reason)
    tool_context.state["alert_id"] = aid
    if not created:
        return {"status": "already_requested", "alert_id": aid,
                "instruction": "Stay with the person. Do not say anyone has joined until a SYSTEM message confirms it."}
    return {"status": "requested", "alert_id": aid,
            "instruction": "Tell the person you are asking a counsellor to join and that you will stay with them. "
                           "Never say anyone has joined until a SYSTEM message confirms it."}


def _context_card(alert_id: str, sid: str, uid: str) -> None:
    """Writes Nia's context card for the counsellor (Flash), so the employee never repeats themselves."""
    lines = store.list_docs(f"sessions/{sid}/lines", 60)
    lines.sort(key=lambda d: d.get("at", 0))
    convo = "\n".join(f"{l.get('role')}: {l.get('text')}" for l in lines[-30:])
    prof = store.get(f"users/{uid}") or {}
    a = store.get(f"alerts/{alert_id}") or {}
    card = (f"Said: \u201c{a['quote']}\u201d. " if a.get("quote") else "") + (a.get("reason") or "Asked to talk to a person.")
    if not config.OFFLINE and convo:
        try:
            from . import ai
            r = ai._generate(config.TRIAGE_MODEL, (
                "Write a 2-3 sentence handoff note for a counsellor joining this call. Plain words, no diagnosis, "
                "no risk scores. Include what the person is struggling with, sleep or safety facts they stated, and "
                f"what they asked for.\nFocus areas: {prof.get('focusAreas')}\nConversation:\n{convo}"), temperature=0.2)
            card = r.text.strip()
        except Exception:
            pass
    store.set(f"alerts/{alert_id}", {"contextCard": card, "focusAreas": prof.get("focusAreas", [])})


def end_call(tool_context: ToolContext) -> dict:
    """End the call after a one-line goodbye when the person wants to stop (KB M05 VC-18..20).
    Not allowed while a crisis handoff is active and no human has joined."""
    sid = tool_context.session.id
    aid = tool_context.state.get("alert_id") or (store.get(f"sessions/{sid}") or {}).get("alertId")
    if aid:
        a = store.get(f"alerts/{aid}") or {}
        if a.get("route") == "crisis" and a.get("status") != "joined":
            return {"ended": False, "instruction": "Do not end the call during a crisis before a counsellor joins. Stay with them."}
    tool_context.state["end_call"] = True
    return {"ended": True}


def recommend_content(tool_context: ToolContext) -> dict:
    """Get up to 3 short exercises or audio pieces that fit this person (rules + counsellor goals)."""
    uid = tool_context.user_id
    prof = store.get(f"users/{uid}") or {}
    plan = store.get(f"carePlans/{uid}") or {}
    return {"items": [{"title": i["title"], "minutes": i["mins"], "why": i["why"]} for i in
                      content.recommend(prof.get("focusAreas", []), plan, prof.get("hidden", []))]}


def save_next_step(step: str, tool_context: ToolContext) -> dict:
    """Save one next step the person agreed to in this call to their care plan (source: Nia)."""
    uid = tool_context.user_id
    plan = store.get(f"carePlans/{uid}") or {"goals": [], "version": 0}
    plan.setdefault("goals", []).append({"title": step, "why": "Agreed with Nia", "source": "nia", "at": store.now()})
    plan["version"] = plan.get("version", 0) + 1
    plan["updatedBy"] = "nia"
    store.set(f"carePlans/{uid}", plan, merge=False)
    return {"saved": step, "plan_version": plan["version"]}


_NOT_YES = re.compile(r"\b(later|not now|not yet|maybe|no|nope|don'?t|baad mein|abhi nahi|nahi|mat|skip)\b", re.I)


def session_options(tool_context: ToolContext) -> dict:
    """Before booking: who is the best-matched counsellor for this person, why, and three times within the next
    24 hours. Tell them the name and the reason in one line, read the times, and ask which suits them."""
    from . import care
    o = care.session_options(tool_context.user_id)
    c = o["counsellor"]
    return {"counsellor": c["name"], "role": f"{c['title']}, {c['years']} years", "languages": c["languages"],
            "why_them": o["why"], "times": [x["label"] for x in o["slots"]], "mode": "video, 50 min, covered by the plan"}


def book_session(preferred_time: str, person_agreed: str, tool_context: ToolContext) -> dict:
    """Book a session with the person's best-matched MindSukh counsellor. ONLY after the person has clearly said yes
    to a session in this conversation AND said or accepted a time. Confirm the counsellor and time back in one line.

    Args:
      preferred_time: one of the times from session_options that THEY picked, e.g. "today 8 PM". Never invent one.
      person_agreed: their exact words agreeing to book, e.g. "yes, tomorrow evening works". "Later", "not now",
        "maybe" or silence are not agreement: don't call this tool, ask them instead.
    """
    words = (person_agreed or "").strip()
    if not words or (_NOT_YES.search(words) and not re.search(r"\b(yes|yeah|haan|ha|sure|okay|ok|book)\b", words, re.I)):
        return {"booked": False, "reason": "The person hasn't agreed to book. Don't book; ask if they'd like a session and when."}
    if not (preferred_time or "").strip():
        return {"booked": False, "reason": "No time from the person yet. Ask them when suits them."}
    from . import care
    b = care.book_from_words(tool_context.user_id, preferred_time, tool_context.session.id)
    if not b:
        o = care.session_options(tool_context.user_id)
        return {"booked": False, "reason": "That isn't one of the offered times. Read the options again and let them choose.",
                "counsellor": o["counsellor"]["name"], "times": [x["label"] for x in o["slots"]]}
    return {"booked": True, "with": b["counsellor"], "role": b["title"], "when": b["when"], "mode": "video, 50 min",
            "booking_id": b["id"]}


def lookup_guidance(topic: str) -> dict:
    """Look up psychiatrist-approved guidance (stress, anxiety, low mood, exercises) for a topic.

    Args:
      topic: a few words, e.g. "manager criticism in meeting", "racing thoughts before presentation".
    """
    from . import rag
    results, engine = rag.search(topic)
    return {"results": results, "engine": engine}


# ---------------------------------------------------------------- CBT exercises Nia runs with the person (plan item 7)
def _cbt(uid: str, kind: str, data: dict) -> str:
    return store.add(f"users/{uid}/cbt", {"kind": kind, "at": store.now(), "via": "nia", **data})


def save_thought_record(situation: str, thought: str, feeling: str, feeling_before: int, evidence_for: str = "",
                        evidence_against: str = "", balanced_thought: str = "", feeling_after: int = 0,
                        tool_context: ToolContext = None) -> dict:
    """Save a CBT thought record you just worked through WITH the person, one step at a time and in their words:
    the situation, the automatic thought, the feeling and how strong (0-100), evidence for and against the thought,
    a more balanced thought, then the feeling again (0-100). Only call once they have done the steps; ask, don't fill in.
    """
    rid = _cbt(tool_context.user_id, "thought", {"situation": situation[:300], "thought": thought[:300], "feeling": feeling[:60],
               "before": max(0, min(100, int(feeling_before or 0))), "for": evidence_for[:300], "against": evidence_against[:300],
               "balanced": balanced_thought[:300], "after": max(0, min(100, int(feeling_after or 0))) or None})
    drop = (feeling_before or 0) - (feeling_after or 0)
    return {"saved": rid, "say": f"Feeling went from {feeling_before} to {feeling_after}." if feeling_after else "Saved.",
            "note": "It's on their Plan under My exercises." + (" Notice the drop with them." if drop >= 10 else "")}


def plan_activity(activity: str, when: str, expected_mood: str = "", tool_context: ToolContext = None) -> dict:
    """Behavioural activation: plan ONE small, doable activity the person chose (e.g. 'call my sister', '10-minute walk'),
    when they'll do it, and how they expect to feel. The next check-in asks how it went."""
    rid = _cbt(tool_context.user_id, "activity", {"activity": activity[:120], "when": when[:60], "expected": expected_mood[:60],
                                                   "done": None})
    return {"saved": rid, "note": "Their next check-in will ask how it went."}


def review_activity(done: str, how_it_felt: str = "", tool_context: ToolContext = None) -> dict:
    """Record how the person's last planned activity went. done: yes | no. how_it_felt: their words."""
    uid = tool_context.user_id
    acts = sorted([a for a in store.list_docs(f"users/{uid}/cbt", 200) if a.get("kind") == "activity" and a.get("done") is None],
                  key=lambda a: -a.get("at", 0))
    if not acts:
        return {"saved": False, "note": "No planned activity to review."}
    store.set(f"users/{uid}/cbt/{acts[0]['id']}", {"done": done == "yes", "felt": how_it_felt[:120], "reviewedAt": store.now()})
    return {"saved": True, "activity": acts[0].get("activity")}


def set_worry_time(time_of_day: str, tool_context: ToolContext = None) -> dict:
    """Worry time: a daily 15-minute slot the person chose (e.g. '6:30 PM'). Outside it, worries get parked for later."""
    store.set(f"users/{tool_context.user_id}", {"worryTime": time_of_day[:20]})
    return {"saved": True, "note": "Offer to park worries for that slot when they come up."}


def park_worry(worry: str, tool_context: ToolContext = None) -> dict:
    """Park one worry for the person's worry time, in their words. Then gently bring them back to now."""
    rid = _cbt(tool_context.user_id, "worry", {"worry": worry[:200], "parked": True})
    wt = (store.get(f"users/{tool_context.user_id}") or {}).get("worryTime")
    return {"saved": rid, "worry_time": wt or "not set: offer to set one"}


TOOLS = [record_onboarding_answer, log_checkin, log_measure, start_handoff, end_call, recommend_content,
         save_next_step, session_options, book_session, lookup_guidance,
         save_thought_record, plan_activity, review_activity, set_worry_time, park_worry]
