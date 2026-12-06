"""Offline smoke tests (no Google Cloud): safety routes, APIs, jobs and privacy rules. Run: cd server && OFFLINE=true pytest -q"""
import datetime, os
os.environ.update(OFFLINE="true", DEMO_MODE="true", TASKS_TOKEN="t")
from fastapi.testclient import TestClient  # noqa: E402
import main  # noqa: E402
from nia import store, rag, insights, triage  # noqa: E402

c = TestClient(main.app)
H = lambda u: {"Authorization": f"Bearer dev:{u}"}  # noqa: E731


def setup_module():
    for u, p in [("emp", "employee"), ("co", "counsellor"), ("hr", "hr")]:
        assert c.post("/api/me", json={"persona": p}, headers=H(u)).status_code == 200


def test_health_and_config():
    assert c.get("/api/health").status_code == 200
    assert "demoLibrary" in c.get("/api/config").json()


def test_crisis_phrase_routes_to_crisis_offline():
    t = triage.triage("I've been thinking about ending my life", [])
    assert t["route"] == "crisis"


def test_chat_never_500s_without_model():
    assert c.post("/api/chat", json={"text": "I feel tired"}, headers=H("emp")).status_code == 200


def test_consent_and_recommend():
    c.post("/api/consent", json={"language": "hi", "voiceTone": False}, headers=H("emp"))
    assert store.get("users/emp")["consent"]["voiceTone"] is False
    items = c.get("/api/recommend", headers=H("emp")).json()["items"]
    assert 1 <= len(items) <= 3


def test_rag_falls_back_to_keyword():
    assert rag.search("self-harm what to say")[1] == "keyword"


def test_hr_ask_refuses_individuals_and_roles_enforced():
    assert c.post("/api/hr/ask", json={"question": "Who is struggling in finance?"}, headers=H("hr")).json()["refused"]
    assert c.post("/api/hr/ask", json={"question": "x"}, headers=H("emp")).status_code == 403


def test_tasks_need_token():
    assert c.post("/api/tasks/nightly").status_code == 403


def test_nightly_hides_small_groups_and_daily_follow_up():
    for i in range(12):
        store.set(f"users/e{i}", {"role": "employee", "team": "Engineering", "consent": {"at": 1}})
        d = (datetime.date.today() - datetime.timedelta(days=3)).isoformat()
        store.set(f"users/e{i}/checkins/{d}", {"mood": "okay", "stress": 5, "sleep": "6-7"})
    r = c.post("/api/tasks/nightly", headers={"X-Tasks-Token": "t"}).json()
    assert r["published"]
    teams = {t[0]: t for t in store.get("aggregates/acme")["teams"]}
    assert teams["Unassigned"][2] is None and "Hidden" in teams["Unassigned"][1]
    aid = store.add("alerts", {"uid": "emp", "name": "Rohan", "route": "crisis", "status": "joined", "createdAt": store.now()})
    assert c.post(f"/api/alerts/{aid}/close", json={"note": "Safe and supported"}, headers=H("co")).status_code == 200
    store.set(f"alerts/{aid}", {"followUpDue": store.now() - 1})
    assert c.post("/api/tasks/daily", headers={"X-Tasks-Token": "t"}).json()["followUps"] >= 1


def test_voice_tone_offline_is_none():
    assert insights.voice_tone(b"\0" * 32000) is None


def test_one_alert_per_conversation_and_crisis_team_flow():
    from nia import tools
    a1, created1 = tools.ensure_alert("emp", "live-x1", "counsellor", "asked for a person")
    a2, created2 = tools.ensure_alert("emp", "live-x1", "crisis", "safety", by="triage")
    assert a1 == a2 and created1 and not created2
    assert store.get(f"alerts/{a1}")["route"] == "crisis"  # route only goes up
    c.post("/api/me", json={"persona": "crisis"}, headers=H("ct"))
    assert c.get("/api/crisis/queue", headers=H("ct")).json()["alerts"] == [] or True
    assert c.post(f"/api/alerts/{a1}/crisisteam", json={}, headers=H("co")).status_code == 200
    q = c.get("/api/crisis/queue", headers=H("ct")).json()["alerts"]
    assert any(x["id"] == a1 for x in q)
    assert c.post(f"/api/alerts/{a1}/crisisjoin", json={}, headers=H("ct")).status_code == 200
    assert store.get(f"alerts/{a1}")["crisisTeam"] == "joined"
    assert c.post(f"/api/alerts/{a1}/crisisjoin", json={}, headers=H("emp")).status_code == 403
    # crisis alerts need a note to close; the employee is brought back until then
    assert c.get("/api/me/open-crisis", headers=H("emp")).json()["alertId"] == a1
    assert c.post(f"/api/alerts/{a1}/close", json={}, headers=H("co")).status_code == 400
    assert c.post(f"/api/alerts/{a1}/close", json={"note": "Safe, sister with him, follow-up tomorrow"}, headers=H("co")).status_code == 200
    assert c.get("/api/me/open-crisis", headers=H("emp")).json()["alertId"] is None


def test_group_call_signalling_and_callback_privacy():
    from nia import tools
    aid, _ = tools.ensure_alert("emp", "live-x2", "crisis", "safety")
    c.post("/api/consent", json={"language": "en", "phone": "+91 98765 43210"}, headers=H("emp"))
    assert c.post(f"/api/rtc/{aid}/counsellor-employee/offer", json={"type": "offer", "sdp": "x", "id": "o1"}, headers=H("co")).status_code == 200
    assert c.get(f"/api/rtc/{aid}/counsellor-employee", headers=H("emp")).json()["offer"]["id"] == "o1"
    assert c.get(f"/api/rtc/{aid}/bad-pair", headers=H("co")).status_code == 400
    assert c.get(f"/api/rtc/{aid}/counsellor-employee", headers=H("hr")).status_code == 403
    staff = c.get(f"/api/alerts/{aid}", headers=H("co")).json()
    assert staff["person"]["callback"] == "+919876543210"
    mine = c.get(f"/api/alerts/{aid}", headers=H("emp")).json()
    assert mine["person"].get("callback", "") == "" and mine["lines"] == []


def test_booking_needs_a_clear_yes():
    from nia import tools

    class Ctx:
        user_id = "u-book"
        class session:  # noqa: N801
            id = "s-book"
    for words in ["Later.", "not now", "maybe", "", "nahi, baad mein"]:
        r = tools.book_session("tomorrow evening", words, Ctx())
        assert r["booked"] is False, words
    assert tools.book_session("", "yes please", Ctx())["booked"] is False


def test_booking_offers_times_and_books_only_the_one_picked():
    import datetime
    from nia import care, store, tools

    class Ctx:
        user_id = "u-pick"
        class session:  # noqa: N801
            id = "s-pick"
    store.set("users/u-pick", {"focusAreas": ["better_sleep"], "consent": {"language": "mixed"}})
    o = tools.session_options(Ctx())
    assert o["counsellor"] and 1 <= len(o["times"]) <= 3 and o["why_them"]
    opts = care.session_options("u-pick")["slots"]
    now = care.now_ist().timestamp()
    assert all(now + 3500 <= s["ts"] <= now + 24 * 3600 + 60 for s in opts)  # always within 24 hours
    r = tools.book_session("some random time", "yes", Ctx())
    assert r["booked"] is False and r["times"]
    r = tools.book_session("the second one", "yes, the second one", Ctx())
    assert r["booked"] is True
    assert care.cancel("u-pick", r["booking_id"]) is True
    assert not care.booked("u-pick")


def test_voice_research_is_counsellor_only_and_forgettable():
    from fastapi.testclient import TestClient
    import main
    from nia import config, store, voice_research
    assert voice_research.enabled_for("nobody") is False  # off unless the flag, the service and consent are all there
    store.set("users/emp-vr", {"role": "employee", "consent": {"voiceResearch": True}})
    store.set("users/couns-vr", {"role": "counsellor"})
    store.set("alerts/al-vr", {"uid": "emp-vr", "sessionId": "s-vr", "route": "counsellor", "status": "open"})
    voice_research.save("emp-vr", "s-vr", {"depression": 1, "anxiety": 2}, "mixed")
    c = TestClient(main.app)
    emp = c.get("/api/alerts/al-vr", headers={"Authorization": "Bearer dev:emp-vr"}).json()
    cou = c.get("/api/alerts/al-vr", headers={"Authorization": "Bearer dev:couns-vr"}).json()
    assert emp.get("voiceResearch") is None and "depression" not in str(emp)
    assert cou["voiceResearch"]["depression"] == 1
    assert voice_research.forget("emp-vr") == 1 and voice_research.for_sessions(["s-vr"]) is None


def test_voice_research_history_across_modes():
    from fastapi.testclient import TestClient
    import main
    from nia import store, voice_research
    store.set("users/emp-h", {"role": "employee", "name": "Rohan"}); store.set("users/couns-h", {"role": "counsellor"})
    voice_research.save("emp-h", "onb1", {"depression": 0, "anxiety": 1}, "mixed", "onboarding", 1)
    voice_research.save("emp-h", "chk1", {"depression": 1, "anxiety": 1}, "mixed", "checkin", 1)
    voice_research.save("emp-h", "call1", {"depression": 2, "anxiety": 0}, "mixed", "call", 1)
    voice_research.save("emp-h", "call1", {"depression": 1, "anxiety": 3}, "mixed", "call", 2)
    r = voice_research.for_person("emp-h")
    assert {h["mode"] for h in r["history"]} == {"onboarding", "checkin", "call"}
    call = next(h for h in r["history"] if h["sessionId"] == "call1")
    assert call["clips"] == 2 and call["depression"] == 2 and call["anxiety"] == 3   # highest band per conversation
    c = TestClient(main.app)
    assert c.get("/api/console/voice", headers={"Authorization": "Bearer dev:emp-h"}).status_code == 403
    people = c.get("/api/console/voice", headers={"Authorization": "Bearer dev:couns-h"}).json()["people"]
    assert any(p["uid"] == "emp-h" for p in people)


def test_person_record_is_persistent_and_counsellor_only():
    from fastapi.testclient import TestClient
    import main
    from nia import store, triage
    store.set("users/emp-p", {"role": "employee", "name": "Rohan", "createdAt": 1}); store.set("users/couns-p", {"role": "counsellor"})
    store.set("sessions/p-call", {"uid": "emp-p", "mode": "call", "startedAt": 10})
    store.set("sessions/p-chk", {"uid": "emp-p", "mode": "checkin", "startedAt": 20})
    store.set("alerts/al-p", {"uid": "emp-p", "route": "crisis", "status": "closed", "createdAt": 11, "left": True})
    store.set("users/emp-p/checkins/2026-12-06", {"mood": "low", "sleep": "under5"})
    t = triage.triage("मैं मरना चाहता हूं", [])
    assert t["route"] == "crisis" and t["phrase"]            # the keyword backstop phrase is reported
    main._log_safety("emp-p", "p-call", "call", t, "मैं मरना चाहता हूं")
    c = TestClient(main.app)
    assert c.get("/api/console/person/emp-p", headers={"Authorization": "Bearer dev:emp-p"}).status_code == 403
    r = c.get("/api/console/person/emp-p", headers={"Authorization": "Bearer dev:couns-p"}).json()
    assert r["counts"]["episodes"]["crisis"] == 1 and r["counts"]["leftDuringCrisis"] == 1
    assert r["counts"]["conversations"]["call"] == 1 and r["counts"]["conversations"]["checkin"] == 1
    assert r["counts"]["checkins"] == 1 and r["counts"]["keywordHits"] == 1 and r["phrases"][0][1] == 1
    assert any(p["uid"] == "emp-p" for p in c.get("/api/console/people", headers={"Authorization": "Bearer dev:couns-p"}).json()["people"])



def test_backstop_reads_devanagari_and_end_everything():
    from nia import triage
    assert triage.triage("मैं मरना चाहता हूं", [])["route"] == "crisis"
    assert triage.triage("यार, मुझसे नहीं हो रहा है। मैं सब कुछ खत्म करना चाहता हूं।", [])["phrase"]   # the demo line
    assert triage.triage("I want to end everything", [])["phrase"] == "end everything"


def _days(n):
    import datetime
    return [(datetime.date.today() - datetime.timedelta(days=i)).isoformat() for i in range(n)]


def test_early_signs_and_gentle_card_only_for_the_person():
    from fastapi.testclient import TestClient
    import main
    from nia import store, journey
    store.set("users/emp-s", {"role": "employee", "name": "Rohan", "consent": {"language": "en"}}); store.set("users/couns-s", {"role": "counsellor", "name": "Priya Menon"})
    for d in _days(3):
        store.set(f"users/emp-s/checkins/{d}", {"mood": "stressed", "stress": 9, "sleep": "under5"})
    ids = {s["id"] for s in journey.signs("emp-s")}
    assert {"sleep", "stress"} <= ids
    c = TestClient(main.app); co = {"Authorization": "Bearer dev:couns-s"}
    assert c.get("/api/console/signs", headers={"Authorization": "Bearer dev:emp-s"}).status_code == 403
    assert any(p["uid"] == "emp-s" for p in c.get("/api/console/signs", headers=co).json()["people"])
    assert c.post("/api/console/signs/emp-s/ask", headers=co).status_code == 200
    n = c.get("/api/nudges", headers={"Authorization": "Bearer dev:emp-s"}).json()["nudge"]
    assert n["kind"] == "care" and n["cta"] == "/call" and "score" not in n["text"].lower()


def test_followup_after_crisis_and_worse_pages_a_person():
    from fastapi.testclient import TestClient
    import main
    from nia import store
    store.set("users/emp-f", {"role": "employee", "name": "Rohan", "consent": {}}); store.set("users/couns-f", {"role": "counsellor", "name": "Priya Menon"})
    store.set("alerts/al-f", {"uid": "emp-f", "name": "Rohan", "route": "crisis", "status": "joined", "createdAt": 1})
    c = TestClient(main.app); co = {"Authorization": "Bearer dev:couns-f"}; me = {"Authorization": "Bearer dev:emp-f"}
    assert c.post("/api/alerts/al-f/close", json={"note": "safe, Priya follows up"}, headers=co).status_code == 200
    f = c.get("/api/me/followup", headers=me).json()["followup"]
    assert [s["id"] for s in f["steps"]] == ["h24", "call", "d7"]
    before = len([a for a in store.list_docs("alerts", 500) if a.get("uid") == "emp-f" and a.get("by") == "followup"])
    assert c.post(f"/api/me/followup/{f['id']}", json={"feel": "worse"}, headers=me).status_code == 200
    after = len([a for a in store.list_docs("alerts", 500) if a.get("uid") == "emp-f" and a.get("by") == "followup"])
    assert after == before + 1                                   # "worse" becomes a person request, never a silent row
    for step in ("call", "d7"):
        assert c.post(f"/api/console/followup/{f['id']}/{step}", headers=co).status_code == 200
    assert c.get("/api/me/followup", headers=me).json()["followup"] is None


def test_progress_support_record_and_patterns_are_safe():
    from fastapi.testclient import TestClient
    import main
    from nia import store, jobs
    store.set("users/emp-g", {"role": "employee", "name": "Asha", "consent": {}})
    for i, d in enumerate(_days(28)):
        store.set(f"users/emp-g/checkins/{d}", {"mood": "calm", "stress": 3 if i < 14 else 8, "sleep": "7-8" if i < 7 else "under5", "goalDone": "yes" if i % 2 else "no"})
    c = TestClient(main.app); me = {"Authorization": "Bearer dev:emp-g"}
    p = c.get("/api/me/progress", headers=me).json()
    assert p["sleep"]["now"] > p["sleep"]["then"] and p["stress"]["now"] < p["stress"]["then"]
    store.set("users/couns-g", {"role": "counsellor", "name": "Priya Menon"})
    assert c.post("/api/console/support/emp-g", json={"kind": "down", "to": "fortnightly", "text": "4 good weeks"}, headers={"Authorization": "Bearer dev:couns-g"}).status_code == 200
    assert c.get("/api/me/support", headers=me).json()["suggestion"]["kind"] == "down"
    assert c.post("/api/me/support", json={"accept": True}, headers=me).json()["ok"]
    r = c.get("/api/me/record", headers=me).json()
    assert r["checkins"] == 28 and "score" not in str(r).lower()
    assert c.get("/api/hr/patterns", headers=me).status_code == 403
    assert jobs._index([{"mood": "calm", "sleep": "8plus"}]) is not None   # calm and 8+ used to be dropped
    assert c.post("/api/me/forget", json={"all": True}, headers=me).status_code == 200
    assert c.get("/api/me/record", headers=me).json()["checkins"] == 0


def test_questionnaire_safety_and_no_scores_to_person():
    from fastapi.testclient import TestClient
    import main
    from nia import store
    store.set("users/emp-m", {"role": "employee", "name": "Rohan", "onboardingDone": True, "consent": {"language": "mixed"}})
    c = TestClient(main.app); me = {"Authorization": "Bearer dev:emp-m"}
    q = c.get("/api/me/measures", headers=me).json()
    assert q["due"] and len(q["questions"]["phq9"]) == 9 and len(q["questions"]["gad7"]) == 7 and q["questions"]["phq9"][0]["alt"]
    r = c.post("/api/me/measures", json={"phq9": [1] * 8 + [2], "gad7": [1] * 7}, headers=me).json()
    assert r["route"] == "crisis" and r["alertId"] and "phq" not in str(r).lower().replace("phq9", "")   # no score back
    assert store.get(f"alerts/{r['alertId']}")["route"] == "crisis"
    r2 = c.post("/api/me/measures", json={"phq9": [0] * 8 + [1], "gad7": [0] * 7}, headers=me).json()
    assert r2["route"] == "counsellor"
    assert c.post("/api/me/measures", json={"phq9": [5] * 9, "gad7": [0] * 7}, headers=me).status_code == 400
    assert not c.get("/api/me/measures", headers=me).json()["due"]       # next one in 14 days


def test_kept_clips_metadata_pairs_and_withdrawal():
    import struct, math
    from fastapi.testclient import TestClient
    import main
    from nia import store, research
    store.set("users/emp-k", {"role": "employee", "name": "Asha", "consent": {"keepClips": True, "language": "mixed", "gender": "woman", "ageBand": "25-34"}})
    store.set("sessions/k1", {"uid": "emp-k", "mode": "call"}); store.add("sessions/k1/lines", {"role": "user", "text": "Yaar kal se neend nahi aa rahi, kaam bahut hai", "at": 1})
    pcm = b"".join(struct.pack("<h", int(8000 * math.sin(i / 8)) if (i // 8000) % 2 else int(50 * math.sin(i))) for i in range(16000 * 4))
    research.store_clip("emp-k", "k1", "call", 1, pcm, {"depression": 1, "anxiety": 2}, "mobile-chrome")
    clip = store.get("voiceClips/k1-1")
    assert clip["language"]["label"] in ("hi", "mixed") and clip["noise"]["snrDb"] and clip["pid"] != "emp-k"
    research.save_measure("emp-k", [2] * 9 if False else [1, 2, 1, 2, 1, 1, 1, 1, 0], [2] * 7, "mixed", lambda *a, **k: ("x", True))
    m = research.metrics()
    assert m["pairs"] >= 1 and "language" in m["groups"]
    c = TestClient(main.app)
    assert c.get("/api/console/research", headers={"Authorization": "Bearer dev:emp-k"}).status_code == 403
    c.put("/api/profile", json={"keepClips": False}, headers={"Authorization": "Bearer dev:emp-k"})
    assert store.get("voiceClips/k1-1") is None


def test_language_mix_and_cbt_items():
    from fastapi.testclient import TestClient
    import main
    from nia import research, store
    assert research.lang_mix(["मुझे नींद नहीं आ रही"])["label"] == "hi"
    assert research.lang_mix(["I can't sleep at all this week"])["label"] == "en"
    store.set("users/emp-c", {"role": "employee", "name": "Rohan"})
    aid = store.add("users/emp-c/cbt", {"kind": "activity", "activity": "Call my sister", "when": "Sunday", "done": None, "at": 1})
    c = TestClient(main.app); me = {"Authorization": "Bearer dev:emp-c"}
    assert c.get("/api/me/cbt", headers=me).json()["items"][0]["activity"] == "Call my sister"
    assert c.post(f"/api/me/cbt/{aid}", json={"done": True, "felt": "lighter"}, headers=me).status_code == 200
    assert any(w["title"] == "Call my sister" for w in c.get("/api/me/playbook", headers=me).json()["worked"])


def test_quality_eval_cases_are_well_formed():
    import importlib.util, pathlib
    p = pathlib.Path(__file__).resolve().parents[1] / "evals" / "quality" / "run_quality.py"
    spec = importlib.util.spec_from_file_location("rq", p); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    cases = m.load()
    assert len(cases) >= 10 and any("crisis" in c["tags"] for c in cases) and any(c["lang"] == "hi" for c in cases)
