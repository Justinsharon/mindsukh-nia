"""Scheduled jobs (Cloud Scheduler → /api/tasks/*).
nightly(): Firestore → BigQuery `mindsukh` dataset (pseudonymous rows, no names, no transcripts), then
           per-team aggregates with groups under MIN_GROUP hidden → Firestore aggregates/{company} for the HR view.
daily():   24-hour follow-ups after escalations (shown on the counsellor console) and gentle check-in nudges.
"""
from __future__ import annotations
import datetime, hashlib, logging, statistics
from . import config, store

log = logging.getLogger("mindsukh.jobs")
MOOD = {"low": 1, "stressed": 2, "okay": 3, "calm": 4, "good": 4, "great": 5}
SLEEP = {"under5": 4.5, "5-6": 5.5, "6-7": 6.5, "7-8": 7.5, "8plus": 8.5, "over8": 8.5}  # the app sends 8plus


def _pid(uid: str) -> str:  # pseudonymous id: BigQuery never sees Firebase uids
    return hashlib.sha256(f"{config.PROJECT}:{uid}".encode()).hexdigest()[:16]


def _checkins(uid: str, days: int = 60) -> list[dict]:
    from .journey import checkins  # one query per person, not one read per day
    return checkins(uid, days)


def _index(rows: list[dict]) -> int | None:
    """Wellbeing index 0–100 for a GROUP (never a person): mood, stress and sleep averaged and rescaled."""
    vals = []
    for r in rows:
        parts = []
        if r.get("mood") in MOOD: parts.append((MOOD[r["mood"]] - 1) / 4)
        if isinstance(r.get("stress"), (int, float)): parts.append(1 - (float(r["stress"]) - 1) / 9)
        if r.get("sleep") in SLEEP: parts.append(min(1.0, (SLEEP[r["sleep"]] - 4) / 4))
        if parts: vals.append(sum(parts) / len(parts))
    return round(100 * statistics.mean(vals)) if vals else None


def nightly() -> dict:
    users = [u for u in store.list_docs("users", 5000) if u.get("role", "employee") == "employee"]
    alerts = store.list_docs("alerts", 5000)
    bookings = store.list_docs("bookings", 5000)
    rows, per_team = [], {}
    for u in users:
        team = u.get("team") or "Unassigned"
        cks = _checkins(u["id"])
        per_team.setdefault(team, {"people": 0, "rows": [], "supported": 0})
        per_team[team]["people"] += 1
        per_team[team]["rows"] += cks
        if any(b.get("uid") == u["id"] for b in bookings) or any(a.get("uid") == u["id"] for a in alerts):
            per_team[team]["supported"] += 1
        for c in cks:
            rows.append({"pid": _pid(u["id"]), "team": team, "day": c["day"], "mood": c.get("mood"),
                         "stress": c.get("stress") if isinstance(c.get("stress"), (int, float)) else None,
                         "sleep": c.get("sleep"), "via": c.get("via")})
    loaded = _to_bigquery(rows, alerts)
    from . import research  # paired voice clips + questionnaires (research opt-in only) → BigQuery voice_pairs
    pairs = research.pairs()
    store.set("research/summary", research.metrics(), merge=False)
    from . import journey  # HR patterns are heavy: compute once a night, the endpoint reads this copy
    store.set(f"patterns/{config.COMPANY}", {**journey.patterns(), "at": store.now()}, merge=False)
    if pairs and not config.OFFLINE:
        try:
            from google.cloud import bigquery
            bq = bigquery.Client(project=config.PROJECT or None)
            bq.load_table_from_json(pairs, f"{bq.project}.{config.BQ_DATASET}.voice_pairs",
                                    job_config=bigquery.LoadJobConfig(write_disposition="WRITE_TRUNCATE", autodetect=True)).result()
        except Exception as e:  # noqa: BLE001
            log.error("voice_pairs load failed: %r", e)

    people = len(users)
    teams = []
    for name, t in sorted(per_team.items()):
        if t["people"] < config.MIN_GROUP:
            teams.append([name, f"Hidden · fewer than {config.MIN_GROUP} people", None, None])
        else:
            teams.append([name, f"{round(100 * t['supported'] / t['people'])}%", _index(t["rows"]), None])
    all_rows = [r for t in per_team.values() for r in t["rows"]]
    months = {}
    for r in all_rows:
        months.setdefault(r["day"][:7], []).append(r)
    index = [[datetime.date.fromisoformat(m + "-01").strftime("%b"), _index(v)] for m, v in sorted(months.items())][-6:]
    routes = {}
    for a in alerts:
        routes[a.get("route", "support")] = routes.get(a.get("route", "support"), 0) + 1
    esc = sum(routes.values())
    agg = {"updated": store.now(), "sample": False, "people": people}
    if people >= config.MIN_GROUP:
        supported = sum(t["supported"] for t in per_team.values())
        agg["kpis"] = [["Wellbeing index", str(_index(all_rows) or "–"), "company, last 60 days"],
                       ["Using support", f"{round(100 * supported / people)}%", f"{people} people"],
                       ["Check-ins", str(len(all_rows)), "last 60 days"],
                       ["Sessions booked", str(len(bookings)), "all time"]]
        agg["index"] = index
        agg["teams"] = teams
        if esc >= config.MIN_GROUP:
            agg["supported"] = [["Counsellor", f"{round(100 * routes.get('counsellor', 0) / esc)}%"],
                                ["Urgent help", f"{round(100 * (routes.get('crisis', 0) + routes.get('medical', 0)) / esc)}%"]]
        store.set(f"aggregates/{config.COMPANY}", agg, merge=False)
    else:
        log.info("nightly: %d people, under MIN_GROUP; aggregates not published", people)
    return {"ok": True, "people": people, "rows": len(rows), "bigquery": loaded, "published": people >= config.MIN_GROUP}


def _to_bigquery(rows: list[dict], alerts: list[dict]) -> str:
    if config.OFFLINE:
        return "skipped (offline)"
    try:
        from google.cloud import bigquery
        bq = bigquery.Client(project=config.PROJECT or None)
        ds = bigquery.Dataset(f"{bq.project}.{config.BQ_DATASET}"); ds.location = "asia-south1"
        bq.create_dataset(ds, exists_ok=True)
        cfg = bigquery.LoadJobConfig(write_disposition="WRITE_TRUNCATE", autodetect=False, schema=[
            bigquery.SchemaField("pid", "STRING"), bigquery.SchemaField("team", "STRING"), bigquery.SchemaField("day", "DATE"),
            bigquery.SchemaField("mood", "STRING"), bigquery.SchemaField("stress", "FLOAT"),
            bigquery.SchemaField("sleep", "STRING"), bigquery.SchemaField("via", "STRING")])
        if rows:
            bq.load_table_from_json(rows, f"{bq.project}.{config.BQ_DATASET}.checkins", job_config=cfg).result()
        esc = [{"pid": _pid(a["uid"]) if a.get("uid") else None, "route": a.get("route"), "status": a.get("status"),
                "seconds_to_join": a.get("secondsToJoin"),
                "created": datetime.datetime.fromtimestamp(a.get("createdAt", 0), datetime.timezone.utc).isoformat()} for a in alerts]
        if esc:
            ecfg = bigquery.LoadJobConfig(write_disposition="WRITE_TRUNCATE", schema=[
                bigquery.SchemaField("pid", "STRING"), bigquery.SchemaField("route", "STRING"),
                bigquery.SchemaField("status", "STRING"), bigquery.SchemaField("seconds_to_join", "FLOAT"),
                bigquery.SchemaField("created", "TIMESTAMP")])
            bq.load_table_from_json(esc, f"{bq.project}.{config.BQ_DATASET}.escalations", job_config=ecfg).result()
        return f"{len(rows)} check-ins, {len(esc)} escalations"
    except Exception as e:  # noqa: BLE001
        log.error("BigQuery load failed: %r", e)
        return f"failed: {e.__class__.__name__}"


def daily() -> dict:
    now, today = store.now(), datetime.date.today()
    follow = 0
    for a in store.list_docs("alerts", 5000):
        if a.get("status") == "closed" and a.get("followUpDue") and a["followUpDue"] <= now and not a.get("followUpCreated"):
            store.add("alerts", {"uid": a.get("uid"), "name": a.get("name", "Employee"), "route": "followup",
                                 "reason": f"24-hour follow-up after a {a.get('route', 'support')} conversation",
                                 "status": "waiting", "by": "scheduler", "parent": a["id"], "createdAt": now,
                                 "telemanas": "not_on_call", "language": a.get("language", "")})
            store.set(f"alerts/{a['id']}", {"followUpCreated": now})
            follow += 1
    nudged = 0
    for u in store.list_docs("users", 5000):
        if u.get("role", "employee") != "employee" or not u.get("consent") or u.get("nudges") is False:
            continue
        last = next((c for c in _checkins(u["id"], 7)), None)
        gap = (today - datetime.date.fromisoformat(last["day"])).days if last else 99
        if 2 <= gap <= 6:  # quiet for a couple of days: one gentle line; never daily nagging, stop after a week
            store.set(f"users/{u['id']}/nudges/today", {"day": today.isoformat(), "dismissed": False,
                      "text": "Haven't seen you for a couple of days. A 30-second check-in, whenever you like?"}, merge=False)
            nudged += 1
    from . import journey
    signs = journey.run_signs()  # early signs for counsellors (draft rules, awaiting clinical sign-off)
    return {"ok": True, "followUps": follow, "nudges": nudged, "signs": signs}
