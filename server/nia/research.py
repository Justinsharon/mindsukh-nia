"""Research groundwork for MindSukh's own voice + words model (plan items 1–5).

1  keep_clips()/store_clip(): separate opt-in to KEEP 32 s voice clips. Private bucket in asia-south1, pseudonymous
   paths, deleted on withdrawal or "delete everything". Without that opt-in, audio is scored and thrown away as before.
2  PHQ-9 + GAD-7 every 14 days (tap only). Totals and bands are for the counsellor; the employee never sees a score.
3  Safety: PHQ-9 question 9 > 0 always reaches a person (1 = counsellor today, 2–3 = crisis route now); total ≥ 20 too.
4  Clip metadata: language mix (from the transcript so far), device, background noise, optional age band and gender.
5  rate_transcript(): Gemini rates the PHQ-9 / GAD-7 symptoms it hears, with the words it's based on. Clinicians only.
   pairs()/metrics(): every clip paired with the questionnaire taken within ±3 days; agreement at the clinical cut-off
   (PHQ-9 ≥ 10, GAD-7 ≥ 10) by language, gender and age band, for the Research tab.
Thresholds here are standard defaults and need the clinical lead's sign-off before real use.
"""
from __future__ import annotations
import datetime, hashlib, io, logging, math, re, struct, wave
from . import ai, config, store

log = logging.getLogger("mindsukh.research")
DAY = 24 * 3600
PAIR_DAYS = 3

# ---------------------------------------------------------------- 2 · questionnaires (Hindi wording: draft, clinical lead to confirm)
OPTIONS = {"en": ["Not at all", "Several days", "More than half the days", "Nearly every day"],
           "hi": ["बिल्कुल नहीं", "कुछ दिन", "आधे से ज़्यादा दिन", "लगभग हर दिन"]}
STEM = {"en": "Over the last 2 weeks, how often have you been bothered by…",
        "hi": "पिछले 2 हफ़्तों में, आप इनसे कितनी बार परेशान रहे…"}
PHQ9 = [("Little interest or pleasure in doing things", "काम करने में कम दिलचस्पी या खुशी"),
        ("Feeling down, depressed or hopeless", "उदास, निराश या नाउम्मीद महसूस करना"),
        ("Trouble falling or staying asleep, or sleeping too much", "नींद आने या सोते रहने में परेशानी, या बहुत ज़्यादा सोना"),
        ("Feeling tired or having little energy", "थकान महसूस करना या ऊर्जा कम होना"),
        ("Poor appetite or overeating", "भूख कम लगना या ज़रूरत से ज़्यादा खाना"),
        ("Feeling bad about yourself, or that you are a failure or have let yourself or your family down",
         "अपने बारे में बुरा महसूस करना, या लगना कि आप नाकाम हैं या आपने खुद को या परिवार को निराश किया है"),
        ("Trouble concentrating on things, such as reading or watching TV", "चीज़ों पर ध्यान लगाने में परेशानी, जैसे पढ़ना या टीवी देखना"),
        ("Moving or speaking so slowly that others could notice, or being so restless that you move around a lot more than usual",
         "इतना धीरे चलना या बोलना कि दूसरों को पता चले, या इतना बेचैन रहना कि आप सामान्य से बहुत ज़्यादा इधर-उधर हों"),
        ("Thoughts that you would be better off dead, or of hurting yourself in some way",
         "यह ख़याल कि आपका न रहना बेहतर होगा, या खुद को किसी तरह चोट पहुँचाने के ख़याल")]
GAD7 = [("Feeling nervous, anxious or on edge", "घबराहट, चिंता या बेचैनी महसूस करना"),
        ("Not being able to stop or control worrying", "चिंता को रोक न पाना या उस पर काबू न कर पाना"),
        ("Worrying too much about different things", "अलग-अलग बातों को लेकर बहुत ज़्यादा चिंता करना"),
        ("Trouble relaxing", "आराम करने में परेशानी"),
        ("Being so restless that it's hard to sit still", "इतना बेचैन होना कि शांत बैठना मुश्किल हो"),
        ("Becoming easily annoyed or irritable", "जल्दी चिढ़ जाना या गुस्सा आ जाना"),
        ("Feeling afraid, as if something awful might happen", "डर लगना, जैसे कुछ बहुत बुरा होने वाला है")]
PHQ_BANDS = [(4, "Minimal"), (9, "Mild"), (14, "Moderate"), (19, "Moderately severe"), (27, "Severe")]
GAD_BANDS = [(4, "Minimal"), (9, "Mild"), (14, "Moderate"), (21, "Severe")]
SAFETY = {"q9_counsellor": 1, "q9_crisis": 2, "phq_total_counsellor": 20}   # draft thresholds: clinical sign-off


def band(total: int, bands) -> str:
    return next(l for hi, l in bands if total <= hi)


def questions(lang: str) -> dict:
    hi = lang == "hi"; both = lang == "mixed"
    pick = lambda pair: {"text": pair[1] if hi else pair[0], **({"alt": pair[1]} if both else {})}  # noqa: E731
    return {"stem": STEM["hi" if hi else "en"], "stemAlt": STEM["hi"] if both else "",
            "options": OPTIONS["hi" if hi else "en"], "optionsAlt": OPTIONS["hi"] if both else [],
            "phq9": [pick(p) for p in PHQ9], "gad7": [pick(p) for p in GAD7]}


def measures(uid: str) -> list[dict]:
    return sorted(store.list_docs(f"users/{uid}/measures", 500), key=lambda m: -m.get("at", 0))


def due(uid: str) -> dict:
    prof = store.get(f"users/{uid}") or {}
    last = next(iter(measures(uid)), None)
    snooze = (prof.get("research") or {}).get("measureSnoozeUntil", 0)
    # the two-week check inside the daily check-in starts a "run"; its start counts as the last questionnaire
    started = max([r.get("startedAt", 0) for r in store.list_docs(f"users/{uid}/measureRuns", 200)] + [last.get("at", 0) if last else 0])
    is_due = bool(prof.get("onboardingDone")) and store.now() >= snooze and (not started or store.now() - started >= 14 * DAY)
    lang = (prof.get("consent") or {}).get("language", "mixed")
    return {"due": is_due, "lastAt": last.get("at") if last else None, "language": lang}


def snooze(uid: str, days: int = 3) -> None:
    prof = store.get(f"users/{uid}") or {}
    store.set(f"users/{uid}", {"research": {**(prof.get("research") or {}), "measureSnoozeUntil": store.now() + days * DAY}})


def save_measure(uid: str, phq: list[int], gad: list[int], lang: str, ensure_alert, extra: dict | None = None,
                 alert_sid: str = "") -> dict:
    """Store one questionnaire and apply the safety rules. ensure_alert(uid, sid, route, reason, quote, by) -> (id, created)."""
    if len(phq) != 9 or len(gad) != 7 or any(not isinstance(x, int) or not 0 <= x <= 3 for x in phq + gad):
        raise ValueError("PHQ-9 needs 9 answers and GAD-7 needs 7, each 0–3")
    pt, gt = sum(phq), sum(gad)
    mid = store.add(f"users/{uid}/measures", {"phq9": phq, "gad7": gad, "phqTotal": pt, "gadTotal": gt, "language": lang,
                                              "phqBand": band(pt, PHQ_BANDS), "gadBand": band(gt, GAD_BANDS), "at": store.now(),
                                              **(extra or {})})
    q9, route, reason = phq[8], None, ""
    if q9 >= SAFETY["q9_crisis"]:
        route, reason = "crisis", f"PHQ-9 question 9 (thoughts of being better off dead or self-harm): “{OPTIONS['en'][q9]}”"
    elif q9 >= SAFETY["q9_counsellor"]:
        route, reason = "counsellor", f"PHQ-9 question 9 answered “{OPTIONS['en'][q9]}”: needs a counsellor today"
    elif pt >= SAFETY["phq_total_counsellor"]:
        route, reason = "counsellor", f"PHQ-9 total {pt} (severe range)"
    alert = None
    if route:
        alert, _ = ensure_alert(uid, alert_sid or f"measure-{mid}", route, reason, "", by="phq9")
        store.set(f"users/{uid}/measures/{mid}", {"alertId": alert, "route": route})
    return {"id": mid, "route": route, "alertId": alert}


# ---------------------------------------------------------------- 1 / 4 · keeping clips, with metadata
def pid(uid: str) -> str:
    return hashlib.sha256(f"{config.PROJECT}:{uid}".encode()).hexdigest()[:16]


def keep_clips(uid: str) -> bool:
    return bool(((store.get(f"users/{uid}") or {}).get("consent") or {}).get("keepClips"))


_HINGLISH = set("hai hain nahi nahin kya kyun kaise mujhe mera meri mere tum aap bahut thoda yaar kal aaj neend kaam ghar "
                "acha accha theek thik lag raha rahi raha hoon hu ho gaya gayi karna kar sab kuch bhi phir abhi".split())


def lang_mix(texts: list[str]) -> dict:
    """What the person spoke so far: share of Devanagari, romanised Hindi and English words."""
    words = re.findall(r"[ऀ-ॿ]+|[A-Za-z']+", " ".join(texts))
    if not words:
        return {"label": "unknown", "devanagari": 0, "hinglish": 0, "english": 0}
    dev = sum(1 for w in words if re.match(r"[ऀ-ॿ]", w)); rom = sum(1 for w in words if w.lower() in _HINGLISH)
    n = len(words); en = n - dev - rom
    share = {"devanagari": round(dev / n, 2), "hinglish": round(rom / n, 2), "english": round(max(en, 0) / n, 2)}
    hi = share["devanagari"] + share["hinglish"]
    return {"label": "hi" if hi >= 0.7 else "en" if hi <= 0.1 else "mixed", **share}


def noise(pcm16k: bytes) -> dict:
    """Rough signal-to-noise from 20 ms frame loudness: speech ≈ 90th percentile, floor ≈ 10th."""
    n = len(pcm16k) // 2
    if n < 3200:
        return {"label": "unknown", "snrDb": None}
    s = struct.unpack(f"<{n}h", pcm16k[: n * 2]); f = 320
    rms = sorted(math.sqrt(sum(x * x for x in s[i:i + f]) / f) + 1e-6 for i in range(0, n - f, f))
    lo, hi = rms[len(rms) // 10], rms[(len(rms) * 9) // 10]
    snr = round(20 * math.log10(hi / lo), 1)
    return {"label": "quiet" if snr >= 25 else "moderate" if snr >= 15 else "noisy", "snrDb": snr}


def _wav(pcm16k: bytes) -> bytes:
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(pcm16k)
    return b.getvalue()


def store_clip(uid: str, sid: str, mode: str, idx: int, pcm16k: bytes, dam: dict | None, device: str) -> str:
    prof = store.get(f"users/{uid}") or {}
    consent = prof.get("consent") or {}
    lines = [l.get("text", "") for l in store.list_docs(f"sessions/{sid}/lines", 300) if l.get("role") == "user"]
    path = f"clips/{pid(uid)}/{sid}-{idx}.wav"
    uri = ""
    if not config.OFFLINE and config.RESEARCH_BUCKET:
        try:
            from google.cloud import storage
            storage.Client(project=config.PROJECT or None).bucket(config.RESEARCH_BUCKET).blob(path).upload_from_string(
                _wav(pcm16k), content_type="audio/wav")
            uri = f"gs://{config.RESEARCH_BUCKET}/{path}"
        except Exception as e:  # noqa: BLE001  research must never affect the call
            log.warning("clip upload failed: %r", e)
            return ""
    doc = {"uid": uid, "pid": pid(uid), "sessionId": sid, "mode": mode, "clip": idx, "uri": uri, "seconds": round(len(pcm16k) / 32000, 1),
           "at": store.now(), "language": lang_mix(lines), "device": device[:40], "noise": noise(pcm16k),
           "ageBand": consent.get("ageBand", ""), "gender": consent.get("gender", ""),
           "dam": {k: dam.get(k) for k in ("depression", "anxiety")} if dam else None}
    store.set(f"voiceClips/{sid}-{idx}", doc, merge=False)
    return uri or path


def forget_clips(uid: str) -> int:
    n = 0
    docs = [d for d in store.list_docs("voiceClips", 20000) if d.get("uid") == uid]
    if docs and not config.OFFLINE and config.RESEARCH_BUCKET:
        try:
            from google.cloud import storage
            b = storage.Client(project=config.PROJECT or None).bucket(config.RESEARCH_BUCKET)
            for blob in b.list_blobs(prefix=f"clips/{pid(uid)}/"):
                blob.delete()
        except Exception as e:  # noqa: BLE001
            log.error("clip delete failed for %s: %r", pid(uid), e)
    for d in docs:
        store.delete(f"voiceClips/{d['id']}"); n += 1
    return n


# ---------------------------------------------------------------- 5 · what Nia heard (Gemini rates symptoms from the transcript)
def rate_transcript(uid: str, sid: str, mode: str) -> dict | None:
    lines = sorted(store.list_docs(f"sessions/{sid}/lines", 400), key=lambda l: l.get("at", 0))
    said = [l for l in lines if l.get("role") == "user"]
    if len(said) < 3:
        return None
    convo = "\n".join(f"{l.get('role')}: {l.get('text')}" for l in lines[-80:])
    item = {"type": "OBJECT", "properties": {"score": {"type": "INTEGER"}, "evidence": {"type": "STRING"}}, "required": ["score"]}
    r = ai.json_call(config.TEXT_MODEL,
        "You help a clinician. Read this conversation (English, Hindi or Hinglish) between an employee and Nia, an AI "
        "wellbeing companion. For each PHQ-9 item (1 interest, 2 low mood, 3 sleep, 4 energy, 5 appetite, 6 self-worth, "
        "7 concentration, 8 slowed/restless, 9 thoughts of death or self-harm) and each GAD-7 item (1 nervous, 2 can't stop "
        "worrying, 3 worrying about many things, 4 trouble relaxing, 5 restless, 6 irritable, 7 afraid something awful) give "
        "score 0-3 using PHQ frequency meaning (0 not at all ... 3 nearly every day) ONLY when the person's own words support "
        "it; use -1 when it was not mentioned. 'evidence': the person's short quote (original language) or empty. Never infer "
        "from Nia's words. Never diagnose.\n\n" + convo,
        {"type": "OBJECT", "properties": {"phq9": {"type": "ARRAY", "items": item}, "gad7": {"type": "ARRAY", "items": item}},
         "required": ["phq9", "gad7"]})
    if not r or len(r.get("phq9", [])) != 9 or len(r.get("gad7", [])) != 7:
        return None
    clamp = lambda xs: [{"score": max(-1, min(3, int(x.get("score", -1)))), "evidence": str(x.get("evidence", ""))[:160]} for x in xs]  # noqa: E731
    phq, gad = clamp(r["phq9"]), clamp(r["gad7"])
    heard = lambda xs: sum(x["score"] for x in xs if x["score"] >= 0)  # noqa: E731
    doc = {"uid": uid, "sessionId": sid, "mode": mode, "at": store.now(), "phq9": phq, "gad7": gad,
           # questionnaire answers were spoken in this conversation: its words must never be a training feature
           "hasMeasure": bool((store.get(f"sessions/{sid}") or {}).get("twoWeek")),
           "phqHeard": heard(phq), "gadHeard": heard(gad), "phqItems": sum(1 for x in phq if x["score"] >= 0),
           "gadItems": sum(1 for x in gad if x["score"] >= 0)}
    store.set(f"textRatings/{sid}", doc, merge=False)
    return doc


def heard_for(uid: str, limit: int = 10) -> list[dict]:
    return sorted(store.where("textRatings", "uid", uid, 500), key=lambda d: -d.get("at", 0))[:limit]


# ---------------------------------------------------------------- pairing and agreement (Research tab, nightly → BigQuery)
def pairs() -> list[dict]:
    clips = store.list_docs("voiceClips", 20000)
    by_uid: dict[str, list[dict]] = {}
    out = []
    for c in clips:
        uid = c.get("uid")
        if uid not in by_uid:
            by_uid[uid] = measures(uid)
        near = [m for m in by_uid[uid] if abs(m.get("at", 0) - c.get("at", 0)) <= PAIR_DAYS * DAY]
        if not near:
            continue
        m = min(near, key=lambda m: abs(m.get("at", 0) - c.get("at", 0)))
        tr = store.get(f"textRatings/{c.get('sessionId')}") or {}
        out.append({"pid": c.get("pid"), "clip": c.get("uri") or c.get("id"), "mode": c.get("mode"),
                    "language": (c.get("language") or {}).get("label", "unknown"), "device": c.get("device"),
                    "noise": (c.get("noise") or {}).get("label"), "ageBand": c.get("ageBand") or "not given",
                    "gender": c.get("gender") or "not given",
                    "damDepression": (c.get("dam") or {}).get("depression"), "damAnxiety": (c.get("dam") or {}).get("anxiety"),
                    "textPhq": None if tr.get("hasMeasure") else tr.get("phqHeard"),
                    "textGad": None if tr.get("hasMeasure") else tr.get("gadHeard"),
                    "measureSession": bool(tr.get("hasMeasure")),
                    "phq9": m.get("phqTotal"), "gad7": m.get("gadTotal"), "daysApart": round(abs(m["at"] - c["at"]) / DAY, 1)})
    return out


def _agree(rows: list[dict], pred, truth) -> dict:
    rows = [r for r in rows if pred(r) is not None and truth(r) is not None]
    if not rows:
        return {"n": 0}
    tp = sum(1 for r in rows if pred(r) and truth(r)); tn = sum(1 for r in rows if not pred(r) and not truth(r))
    pos = sum(1 for r in rows if truth(r)); neg = len(rows) - pos
    return {"n": len(rows), "sensitivity": round(tp / pos, 2) if pos else None, "specificity": round(tn / neg, 2) if neg else None,
            "accuracy": round((tp + tn) / len(rows), 2)}


def metrics() -> dict:
    """Agreement with the questionnaire at the clinical cut-off (PHQ-9 ≥ 10, GAD-7 ≥ 10), overall and by group."""
    ps = pairs()
    dam_dep = lambda r: None if r["damDepression"] is None else r["damDepression"] >= 1  # noqa: E731
    dam_anx = lambda r: None if r["damAnxiety"] is None else r["damAnxiety"] >= 2  # noqa: E731  (band 2 = GAD-7 10–14)
    txt_dep = lambda r: None if r["textPhq"] is None else r["textPhq"] >= 10  # noqa: E731
    phq10 = lambda r: None if r["phq9"] is None else r["phq9"] >= 10  # noqa: E731
    gad10 = lambda r: None if r["gad7"] is None else r["gad7"] >= 10  # noqa: E731
    def block(rows):
        return {"voiceDepression": _agree(rows, dam_dep, phq10), "voiceAnxiety": _agree(rows, dam_anx, gad10),
                "wordsDepression": _agree(rows, txt_dep, phq10)}
    groups = {}
    for key in ("language", "gender", "ageBand"):
        groups[key] = {v: block([r for r in ps if r[key] == v]) for v in sorted({r[key] for r in ps})}
    users = {u["id"] for u in store.list_docs("users", 5000)}
    kept = sum(1 for u in users if keep_clips(u))
    return {"pairs": len(ps), "people": len({r["pid"] for r in ps}), "clips": len(store.list_docs("voiceClips", 20000)),
            "questionnaires": sum(len(store.list_docs(f"users/{u}/measures", 500)) for u in users), "keepingClips": kept,
            "overall": block(ps), "groups": groups, "updated": store.now(), "target": {"people": 1000, "pairs": 3000}}
