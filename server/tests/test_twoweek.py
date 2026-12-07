"""Two-week check inside the daily check-in: screen, split, question-9 safety, scoring, leakage guard, counsellor view.
Run: cd server && OFFLINE=true pytest -q"""
import datetime, os
os.environ.update(OFFLINE="true", DEMO_MODE="true", TASKS_TOKEN="t")
from fastapi.testclient import TestClient  # noqa: E402
import main  # noqa: E402
from nia import research, store, twoweek  # noqa: E402

c = TestClient(main.app)
H = lambda u: {"Authorization": f"Bearer dev:{u}"}  # noqa: E731
NOALERT = lambda *a, **k: ("x", True)  # noqa: E731


def setup_module():
    assert c.post("/api/me", json={"persona": "counsellor"}, headers=H("co2")).status_code == 200


def _user(uid, **extra):
    store.set(f"users/{uid}", {"role": "employee", "name": "Rohan", "onboardingDone": True, "consent": {"language": "mixed", **extra}})
    return H(uid)


def test_negative_screen_is_four_questions_only():
    me = _user("tw-neg")
    t = c.get("/api/me/twoweek", headers=me).json()
    assert [x["id"] for x in t["items"]] == ["p1", "p2", "g1", "g2"] and t["part"] == "screen" and t["items"][0]["alt"]
    for i in ("p1", "p2", "g1"):
        r = c.post("/api/me/twoweek", json={"item": i, "value": 1, "via": "tap"}, headers=me).json()
        assert not r["done"] and not r["next"]
    r = c.post("/api/me/twoweek", json={"item": "g2", "value": 0, "via": "tap"}, headers=me).json()
    assert r["done"] and not r["next"] and "phq" not in str(r).lower()          # no score goes back
    assert c.get("/api/me/twoweek", headers=me).json()["items"] == []          # done for this fortnight
    assert not c.get("/api/me/measures", headers=me).json()["due"]             # the run counts as the last check
    run = twoweek.runs("tw-neg")[0]
    assert run["status"] == "done" and run["screen"] == {"phq2": 2, "gad2": 1, "positive": False}


def test_positive_screen_asks_q9_same_day_and_pauses():
    me = _user("tw-q9")
    for i, v in (("p1", 2), ("p2", 1), ("g1", 0)):
        c.post("/api/me/twoweek", json={"item": i, "value": v}, headers=me)
    r = c.post("/api/me/twoweek", json={"item": "g2", "value": 0}, headers=me).json()
    assert [x["id"] for x in r["next"]] == ["p9"] and not r["done"]             # PHQ-2 = 3: safety question today
    assert [x["id"] for x in c.get("/api/me/twoweek", headers=me).json()["items"]] == ["p9"]
    r = c.post("/api/me/twoweek", json={"item": "p9", "value": 1}, headers=me).json()
    assert r["paused"] and r["route"] == "counsellor" and store.get(f"alerts/{r['alertId']}")["by"] == "phq9"
    t = c.get("/api/me/twoweek", headers=me).json()
    assert t["items"] == [] and t["part"] == "paused"
    assert c.post("/api/me/twoweek", json={"item": "p3", "value": 1}, headers=me).json()["paused"]


def test_q9_two_or_more_is_crisis():
    me = _user("tw-cr")
    for i in ("p1", "p2", "g1", "g2"):
        r = c.post("/api/me/twoweek", json={"item": i, "value": 2}, headers=me).json()
    r = c.post("/api/me/twoweek", json={"item": "p9", "value": 2}, headers=me).json()
    assert r["paused"] and r["route"] == "crisis" and store.get(f"alerts/{r['alertId']}")["route"] == "crisis"


def test_splits_over_days_and_scores(monkeypatch):
    me = _user("tw-full")
    day = {"d": datetime.date.today()}
    monkeypatch.setattr(twoweek, "_today", lambda: day["d"].isoformat())
    for i, v in (("p1", 1), ("p2", 1), ("g1", 2), ("g2", 2)):                 # GAD-2 = 4 positive; PHQ-2 = 2, no q9 today
        r = c.post("/api/me/twoweek", json={"item": i, "value": v}, headers=me).json()
    assert not r["next"] and c.get("/api/me/twoweek", headers=me).json()["items"] == []
    seen = []
    for k in (1, 2):
        day["d"] = datetime.date.today() + datetime.timedelta(days=k)
        t = c.get("/api/me/twoweek", headers=me).json()
        assert t["part"] == "rest" and 1 <= len(t["items"]) <= twoweek.PER_DAY
        for x in t["items"]:
            seen.append(x["id"])
            r = c.post("/api/me/twoweek", json={"item": x["id"], "value": 0 if x["id"] == "p9" else 1}, headers=me).json()
    assert r["done"] and seen[0] == "p9" and sorted(seen) == sorted(["p9"] + twoweek.REST)
    m = research.measures("tw-full")[0]
    assert m["phqTotal"] == 8 and m["gadTotal"] == 9 and m["split"] and m["tapAnswers"] == 16 and m["imputed"] == []


def test_expiry_prorates_one_missing(monkeypatch):
    me = _user("tw-exp")
    for i in ("p1", "p2", "g1", "g2"):
        c.post("/api/me/twoweek", json={"item": i, "value": 2}, headers=me)
    for i in ["p9"] + twoweek.REST[:-1]:                                        # everything but g7
        twoweek.answer("tw-exp", i, 0 if i == "p9" else 2, "tap", "", NOALERT)
    real = store.now
    monkeypatch.setattr(store, "now", lambda: real() + 5 * 24 * 3600)
    twoweek.today("tw-exp")                                                     # past 4 days: closes the run
    m = research.measures("tw-exp")[0]
    assert m["imputed"] == ["g7"] and m["gadTotal"] == 14 and twoweek.runs("tw-exp")[0]["status"] == "scored"


def test_expiry_with_too_many_missing_is_incomplete(monkeypatch):
    me = _user("tw-inc")
    for i in ("p1", "p2", "g1", "g2"):
        c.post("/api/me/twoweek", json={"item": i, "value": 2}, headers=me)
    real = store.now
    monkeypatch.setattr(store, "now", lambda: real() + 5 * 24 * 3600)
    twoweek.today("tw-inc")
    assert twoweek.runs("tw-inc")[0]["status"] == "incomplete" and not research.measures("tw-inc")


def test_two_week_answers_never_become_training_words():
    store.set("sessions/s-tw", {"uid": "tw-leak", "twoWeek": "r1"})
    store.set("textRatings/s-tw", {"uid": "tw-leak", "sessionId": "s-tw", "phqHeard": 12, "gadHeard": 9, "hasMeasure": True})
    store.set("voiceClips/c-tw", {"uid": "tw-leak", "sessionId": "s-tw", "at": store.now(), "pid": "p"})
    research.save_measure("tw-leak", [1] * 8 + [0], [1] * 7, "en", NOALERT)
    row = next(p for p in research.pairs() if p["clip"] == "c-tw")
    assert row["textPhq"] is None and row["textGad"] is None and row["measureSession"] and row["phq9"] == 8


def test_record_for_counsellor_only_and_deleted_with_everything():
    me = _user("tw-rec")
    c.post("/api/me/twoweek", json={"item": "p1", "value": 1, "said": "kaam mein mann nahi lagta", "via": "voice"}, headers=me)
    rec = c.get("/api/console/person/tw-rec", headers=H("co2")).json()
    a = rec["twoWeek"][0]["answers"][0]
    assert a["answer"] == "Several days" and a["via"] == "voice" and a["said"].startswith("kaam")
    assert c.get("/api/console/person/tw-rec", headers=me).status_code == 403
    assert c.post("/api/me/forget", json={"all": True}, headers=me).status_code == 200
    assert twoweek.runs("tw-rec") == []


def test_checkin_voice_state_carries_items_and_nia_reads_them():
    from nia import agent
    _user("tw-st")
    st = main._state("tw-st", "checkin")
    assert st["twoweek"].startswith("p1: Little interest") and main._state("tw-st", "call")["twoweek"] == ""
    class Ctx:
        state = {**st, "mode": "checkin"}
    text = agent.instruction(Ctx())
    assert "TWO-WEEK CHECK items: p1: Little interest" in text and "EXACTLY" in text and "{step5}" not in text
    Ctx.state = {**st, "twoweek": ""}
    assert "5 the question of the day" in agent.instruction(Ctx())
