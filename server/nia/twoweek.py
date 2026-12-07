"""Two-week check inside the daily check-in (replaces the separate 16-question form card).

Every 14 days the question-of-the-day step of the check-in becomes the short screen: PHQ-2 + GAD-2 (4 questions).
Only if the screen is positive (PHQ-2 ≥ 3 or GAD-2 ≥ 3), or the person is in care or keeps voice clips for the study,
the other 12 questions are spread over the next check-ins (up to 6 a day) and must be finished within 4 days so the
answers still describe one fortnight. Every question keeps the validated "over the last 2 weeks" wording.

Safety: PHQ-9 question 9 is asked the same day the low-mood screen is positive, and any answer other than "not at all"
pauses the questions and reaches a person at once (research.SAFETY: 1 = counsellor, 2+ = crisis route).

By voice, Nia reads each question exactly as written and Gemini (Nia) maps the reply to one of the four answers with
the person's own words; the person sees it and can change it. Gemini's "why" notes and DAM voice results are context for
the counsellor only. They never change the score: the score is only what the person chose or confirmed.
Thresholds are standard defaults and need the clinical lead's sign-off before real use.
"""
from __future__ import annotations
import datetime, logging, threading
from . import ai, config, research, store

log = logging.getLogger("mindsukh.twoweek")
DAY = research.DAY
IDS = [f"p{i}" for i in range(1, 10)] + [f"g{i}" for i in range(1, 8)]
SCREEN = ["p1", "p2", "g1", "g2"]
REST = ["p3", "p4", "p5", "p6", "p7", "p8", "g3", "g4", "g5", "g6", "g7"]   # p9 is placed by the safety rule
SCREEN_CUT = 3          # PHQ-2 ≥ 3 or GAD-2 ≥ 3 = positive screen (standard cut-off)
PER_DAY = 6
FINISH_DAYS = 4
ANSWERS = {"not_at_all": 0, "several_days": 1, "more_than_half": 2, "nearly_every_day": 3}
LABELS = research.OPTIONS["en"]


def _today() -> str:
    return datetime.date.today().isoformat()


def item(iid: str, lang: str) -> dict:
    pair = research.PHQ9[int(iid[1:]) - 1] if iid[0] == "p" else research.GAD7[int(iid[1:]) - 1]
    hi = lang == "hi"
    return {"id": iid, "text": pair[1] if hi else pair[0], "alt": pair[1] if lang == "mixed" else "",
            "form": "PHQ-9" if iid[0] == "p" else "GAD-7", "n": int(iid[1:])}


def runs(uid: str) -> list[dict]:
    return sorted(store.list_docs(f"users/{uid}/measureRuns", 200), key=lambda r: -r.get("startedAt", 0))


def last_started(uid: str) -> int | None:
    r = next(iter(runs(uid)), None)
    return r.get("startedAt") if r else None


def _open(uid: str) -> dict | None:
    r = next(iter(runs(uid)), None)
    return r if r and r.get("status") in ("screen", "full") else None


def _lang(uid: str) -> str:
    return ((store.get(f"users/{uid}") or {}).get("consent") or {}).get("language", "mixed")


def _wants_full(uid: str) -> bool:
    """Screen-negative people still give the full form if they are in care or in the voice study (training labels)."""
    plan = store.get(f"carePlans/{uid}") or {}
    return research.keep_clips(uid) or bool(plan.get("goals") or plan.get("counsellor"))


def _phq2(a: dict) -> int:
    return sum(a[k]["v"] for k in ("p1", "p2") if k in a)


def _gad2(a: dict) -> int:
    return sum(a[k]["v"] for k in ("g1", "g2") if k in a)


def _expire(uid: str, run: dict) -> dict | None:
    """Past the 4-day window: score it if each form misses at most one answer, otherwise mark it incomplete."""
    if store.now() - run.get("startedAt", 0) < FINISH_DAYS * DAY:
        return run
    finish(uid, run, partial=True)
    return None


def _assign(run: dict) -> list[str]:
    """Today's share of the remaining questions (kept stable for the day once handed out)."""
    days = dict(run.get("days") or {})
    if _today() in days:
        return days[_today()]
    left = [i for i in (["p9"] + REST) if i not in run.get("answers", {})]
    if not left:
        return []
    days_left = max(1, FINISH_DAYS - len(days) - 1)
    chunk = left[:max(1, min(PER_DAY, -(-len(left) // min(days_left, 2))))]
    days[_today()] = chunk
    store.set(f"users/{run['uid']}/measureRuns/{run['id']}", {"days": days})
    run["days"] = days
    return chunk


def today(uid: str) -> dict:
    """What the check-in should ask today. Empty list on normal days (the question of the day stays)."""
    lang = _lang(uid)
    run = _open(uid)
    if run:
        run = _expire(uid, run)
    base = {"language": lang, "stem": research.STEM["hi" if lang == "hi" else "en"],
            "stemAlt": research.STEM["hi"] if lang == "mixed" else "", "options": research.OPTIONS["hi" if lang == "hi" else "en"],
            "optionsAlt": research.OPTIONS["hi"] if lang == "mixed" else []}
    if not run:
        if not research.due(uid)["due"]:
            return {**base, "items": [], "part": None}
        return {**base, "items": [item(i, lang) for i in SCREEN], "part": "screen", "runId": None, "dayOf": 1, "days": 1}
    if run.get("paused"):
        return {**base, "items": [], "part": "paused", "runId": run["id"]}
    a = run.get("answers", {})
    if run["status"] == "screen":
        ids = [i for i in SCREEN if i not in a] + ([i for i in run.get("days", {}).get(_today(), []) if i not in a])
        return {**base, "items": [item(i, lang) for i in ids], "part": "screen", "runId": run["id"], "dayOf": 1, "days": 1}
    chunk = _assign(run)
    ids = [i for i in chunk if i not in a]
    n_days = len(run.get("days", {}))
    return {**base, "items": [item(i, lang) for i in ids], "part": "rest", "runId": run["id"],
            "dayOf": min(n_days + 1, 3), "days": 3}


def answer(uid: str, iid: str, value: int, via: str, said: str, ensure_alert, alert_sid: str = "") -> dict:
    """Save one answer. Returns what to add to today's check-in, and whether the questions are paused for safety."""
    if iid not in IDS or not isinstance(value, int) or not 0 <= value <= 3:
        raise ValueError("Unknown question or answer")
    run = _open(uid)
    if run:
        run = _expire(uid, run)
    if not run:
        if iid not in SCREEN:
            raise ValueError("No two-week check is open")
        rid = store.add(f"users/{uid}/measureRuns", {"uid": uid, "status": "screen", "startedAt": store.now(),
                                                     "language": _lang(uid), "answers": {}, "days": {}})
        run = {"id": rid, "uid": uid, "status": "screen", "startedAt": store.now(), "language": _lang(uid), "answers": {}, "days": {}}
    if run.get("paused"):
        return {"saved": False, "paused": True, "next": [], "runId": run["id"]}
    a = dict(run.get("answers") or {})
    a[iid] = {"v": value, "via": via if via in ("voice", "tap") else "tap", "said": (said or "")[:200], "day": _today(), "at": store.now()}
    upd: dict = {"answers": a}
    out: dict = {"saved": True, "paused": False, "next": [], "runId": run["id"], "route": None, "alertId": None, "done": False}

    if iid == "p9" and value >= research.SAFETY["q9_counsellor"]:
        route = "crisis" if value >= research.SAFETY["q9_crisis"] else "counsellor"
        reason = (f"PHQ-9 question 9 (thoughts of being better off dead or self-harm): “{LABELS[value]}”"
                  if route == "crisis" else f"PHQ-9 question 9 answered “{LABELS[value]}”: needs a counsellor today")
        aid, _ = ensure_alert(uid, alert_sid or f"twoweek-{run['id']}", route, reason, said or "", by="phq9")
        upd.update({"paused": True, "route": route, "alertId": aid})
        out.update({"paused": True, "route": route, "alertId": aid})

    if run["status"] == "screen" and all(k in a for k in SCREEN):
        p2, g2 = _phq2(a), _gad2(a)
        positive = p2 >= SCREEN_CUT or g2 >= SCREEN_CUT
        upd["screen"] = {"phq2": p2, "gad2": g2, "positive": positive}
        if positive or _wants_full(uid):
            upd["status"] = "full"
            days = dict(run.get("days") or {})
            if p2 >= SCREEN_CUT and "p9" not in a:      # low-mood screen positive: the safety question today, never later
                days[_today()] = ["p9"]
                out["next"] = [item("p9", run.get("language", "mixed"))]
            else:
                days[_today()] = []                     # the rest starts at the next check-in
            upd["days"] = days
        else:
            upd["status"] = "done"; upd["endedAt"] = store.now()
            out["done"] = True
    store.set(f"users/{uid}/measureRuns/{run['id']}", upd)
    run.update(upd)
    if run.get("status") == "full" and all(k in a for k in IDS):
        finish(uid, run, ensure_alert=ensure_alert, alert_sid=alert_sid)
        out["done"] = True
    elif upd.get("status") == "done":
        threading.Thread(target=explain, args=(uid, run["id"]), daemon=True).start()
    return out


def finish(uid: str, run: dict, partial: bool = False, ensure_alert=None, alert_sid: str = "") -> dict | None:
    """Score a finished (or expired) run through research.save_measure, so the safety rules and pairing stay in one place."""
    from . import tools
    a = run.get("answers", {})
    phq_ids, gad_ids = [f"p{i}" for i in range(1, 10)], [f"g{i}" for i in range(1, 8)]
    miss = [i for i in IDS if i not in a]
    if run.get("status") == "screen" or (partial and (sum(i in miss for i in phq_ids) > 1 or sum(i in miss for i in gad_ids) > 1)):
        store.set(f"users/{uid}/measureRuns/{run['id']}", {"status": "incomplete",
                                                            "endedAt": store.now(), "missing": miss})
        threading.Thread(target=explain, args=(uid, run["id"]), daemon=True).start()
        return None

    def form(ids):  # one missing answer: the mean of the others stands in (standard prorating), recorded as such
        got = [a[i]["v"] for i in ids if i in a]
        fill = round(sum(got) / len(got)) if got else 0
        return [a[i]["v"] if i in a else (0 if i == "p9" else fill) for i in ids]
    via = [x.get("via") for x in a.values()]
    extra = {"split": len(run.get("days") or {}) > 1, "runId": run["id"], "imputed": miss,
             "voiceAnswers": via.count("voice"), "tapAnswers": via.count("tap")}
    r = research.save_measure(uid, form(phq_ids), form(gad_ids), run.get("language", "mixed"), ensure_alert or tools.ensure_alert,
                              extra=extra, alert_sid=alert_sid or f"twoweek-{run['id']}")
    store.set(f"users/{uid}/measureRuns/{run['id']}", {"status": "scored", "endedAt": store.now(), "measureId": r["id"], "missing": miss})
    threading.Thread(target=explain, args=(uid, run["id"]), daemon=True).start()
    return r


def explain(uid: str, rid: str) -> dict | None:
    """Gemini Flash: a short "why" for each answer from the person's own words, and a flag where the words and the chosen
    answer clearly disagree. Counsellor context only; never changes the score."""
    run = store.get(f"users/{uid}/measureRuns/{rid}") or {}
    a = run.get("answers") or {}
    if not a:
        return None
    since = run.get("startedAt", 0) - 14 * DAY
    heard = [h for h in research.heard_for(uid, 20) if h.get("at", 0) >= since and not h.get("hasMeasure")]
    ev = []
    for h in heard:
        for k, xs in (("p", h.get("phq9", [])), ("g", h.get("gad7", []))):
            ev += [f"{k}{n + 1}: “{x.get('evidence')}”" for n, x in enumerate(xs) if x.get("evidence")]
    rows = [f"{i} | {item(i, 'en')['text']} | answer: {LABELS[v['v']]} ({v.get('via')}) | said: “{v.get('said', '')}”"
            for i, v in sorted(a.items(), key=lambda kv: IDS.index(kv[0]))]
    r = ai.json_call(config.TEXT_MODEL,
        "You help a clinician read a PHQ-9 / GAD-7 two-week check. For each answered question give 'why': at most 90 "
        "characters, what the person's OWN words say about it (their reply when answering by voice, or what they said to "
        "Nia in the last two weeks), in plain English; empty if there is nothing. Set 'disagree' true only when their own "
        "words clearly contradict the chosen answer (e.g. chose 'nearly every day' for sleep trouble but said 'sleep is "
        "fine'). Never diagnose, never suggest a different score.\n\nANSWERS:\n" + "\n".join(rows) +
        "\n\nWHAT THEY SAID TO NIA (by question id):\n" + ("\n".join(ev[:60]) or "nothing"),
        {"type": "OBJECT", "properties": {"items": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
            "id": {"type": "STRING"}, "why": {"type": "STRING"}, "disagree": {"type": "BOOLEAN"}}, "required": ["id"]}}},
         "required": ["items"]})
    if not r:
        return None
    why = {x["id"]: {"why": str(x.get("why", ""))[:120], "disagree": bool(x.get("disagree"))}
           for x in r.get("items", []) if x.get("id") in a}
    store.set(f"users/{uid}/measureRuns/{rid}", {"why": why})
    return why


def mark_session(sid: str, rid: str) -> None:
    """A conversation that carried questionnaire answers: its words must not become training features (label leakage)."""
    if sid and rid:
        store.set(f"sessions/{sid}", {"twoWeek": rid})


def for_person(uid: str) -> list[dict]:
    """Counsellor view: recent runs with answers (labels, how given, their words, Gemini's why) and the DAM results from
    voice check-ins in the same window."""
    out = []
    vr = [d for d in store.where("voiceResearch", "uid", uid, 1000) if d.get("mode") == "checkin"]
    for run in runs(uid)[:4]:
        a = run.get("answers") or {}
        start, end = run.get("startedAt", 0), run.get("endedAt") or store.now()
        dam = [d for d in vr if start - 3600 <= d.get("at", 0) <= end + 3600]
        m = store.get(f"users/{uid}/measures/{run['measureId']}") if run.get("measureId") else None
        out.append({"id": run["id"], "status": run.get("status"), "startedAt": start, "endedAt": run.get("endedAt"),
                    "screen": run.get("screen"), "paused": run.get("paused", False), "route": run.get("route"),
                    "days": len(run.get("days") or {}) or 1, "missing": run.get("missing", []),
                    "measure": {k: m.get(k) for k in ("phqTotal", "phqBand", "gadTotal", "gadBand", "imputed")} if m else None,
                    "answers": [{"id": i, "q": item(i, "en")["text"], "form": item(i, "en")["form"], "answer": LABELS[a[i]["v"]],
                                 "v": a[i]["v"], "via": a[i].get("via"), "said": a[i].get("said", ""), "day": a[i].get("day"),
                                 **((run.get("why") or {}).get(i) or {})} for i in IDS if i in a],
                    "dam": {"clips": len(dam), "seconds": sum(int(d.get("seconds", 0) or 0) for d in dam),
                            "depression": max((int(d.get("depression", 0)) for d in dam), default=None),
                            "anxiety": max((int(d.get("anxiety", 0)) for d in dam), default=None)} if dam else None})
    return out


def forget(uid: str) -> int:
    n = 0
    for r in store.list_docs(f"users/{uid}/measureRuns", 500):
        store.delete(f"users/{uid}/measureRuns/{r['id']}"); n += 1
    return n
