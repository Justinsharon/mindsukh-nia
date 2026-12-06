"""Kintsugi DAM scoring service (research, shadow mode).

POST /score with raw 16 kHz mono 16-bit PCM in the body. Returns quantized levels:
  depression 0 (PHQ-9 <= 9) | 1 (10-14) | 2 (>= 15)
  anxiety    0 (GAD-7 <= 4) | 1 (5-9) | 2 (10-14) | 3 (>= 15)
plus raw model outputs. Nothing is written to disk. Cloud Run IAM decides who may call it
(only the MindSukh app's service account)."""
from __future__ import annotations
import io, logging, sys, threading, time, wave
from fastapi import FastAPI, HTTPException, Request

sys.path.insert(0, "/models/dam")
log = logging.getLogger("dam")
app = FastAPI(title="mindsukh-voice")
_pipe = None
_lock = threading.Lock()
MIN_SECONDS = 20          # DAM prefers 30 s of speech; shorter clips are refused rather than guessed
DEPRESSION = {0: "PHQ-9 range 0-9", 1: "PHQ-9 range 10-14", 2: "PHQ-9 range 15+"}
ANXIETY = {0: "GAD-7 range 0-4", 1: "GAD-7 range 5-9", 2: "GAD-7 range 10-14", 3: "GAD-7 range 15+"}


def pipe():
    global _pipe
    with _lock:
        if _pipe is None:
            from pipeline import Pipeline  # from the KintsugiHealth/dam repo
            t = time.time()
            try:
                _pipe = Pipeline(device="cpu")
            except TypeError:  # older signature without a device argument (it picks CPU when there's no GPU)
                _pipe = Pipeline()
            log.warning("DAM loaded in %.1fs", time.time() - t)
    return _pipe


@app.on_event("startup")
def warm() -> None:
    threading.Thread(target=pipe, daemon=True).start()


@app.get("/health")
def health() -> dict:
    return {"ok": True, "loaded": _pipe is not None}


@app.post("/score")
async def score(req: Request) -> dict:
    pcm = await req.body()
    secs = len(pcm) / 32000
    if secs < MIN_SECONDS:
        raise HTTPException(422, f"need at least {MIN_SECONDS} s of speech, got {secs:.1f} s")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(pcm)
    buf.seek(0)
    p = pipe(); t = time.time()
    q = p.run_on_file(buf, quantize=True)
    buf.seek(0)
    raw = p.run_on_file(buf, quantize=False)
    num = lambda v: float(v.item() if hasattr(v, "item") else (v[0] if isinstance(v, (list, tuple)) else v))  # noqa: E731
    dep, anx = int(num(q["depression"])), int(num(q["anxiety"]))
    return {"model": "KintsugiHealth/dam 3.1", "seconds": round(secs, 1), "ms": round(1000 * (time.time() - t)),
            "depression": dep, "anxiety": anx, "depressionBand": DEPRESSION.get(dep, "?"), "anxietyBand": ANXIETY.get(anx, "?"),
            "raw": {"depression": num(raw["depression"]), "anxiety": num(raw["anxiety"])}}
