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
    c.post(f"/api/alerts/{aid}/close", json={}, headers=H("co"))
    store.set(f"alerts/{aid}", {"followUpDue": store.now() - 1})
    assert c.post("/api/tasks/daily", headers={"X-Tasks-Token": "t"}).json()["followUps"] >= 1


def test_voice_tone_offline_is_none():
    assert insights.voice_tone(b"\0" * 32000) is None
