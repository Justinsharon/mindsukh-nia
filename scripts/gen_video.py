"""Generate the 4 ambient video loops for the audio player with Veo 3.1 Lite on Vertex AI.
web/public/video/<cover>.mp4 for cover in walk, sleep, worry, focus. Silent, portrait, no people.
Usage: server/.venv/bin/python scripts/gen_video.py [--force] [--model veo-3.1-fast-generate-001] [--bucket gs://your-bucket/veo]
- Each clip is 8 s. If ffmpeg is installed, it is turned into a seamless 16 s loop (forward + reverse) and compressed.
- If Vertex refuses to return the video inline, pass --bucket (a GCS path you own); the script downloads from there.
- Prefer stock? Drop any calm, people-free Pexels or Pixabay clip at the same path instead. The player uses whatever is there,
  and shows the still cover when a file is missing or the device asks for reduced motion."""
import os, sys, time, shutil, subprocess, pathlib
from dotenv import load_dotenv
ROOT = pathlib.Path(__file__).resolve().parent.parent
load_dotenv(ROOT / "server" / ".env")
from google import genai
from google.genai import types

args = sys.argv[1:]
MODEL = args[args.index("--model") + 1] if "--model" in args else "veo-3.1-lite-generate-001"
BUCKET = args[args.index("--bucket") + 1] if "--bucket" in args else None
STYLE = ("Slow, calm, meditative nature footage. Gentle continuous motion only, locked-off or very slow drifting camera. "
         "Soft natural light, warm muted palette of peach, sand and deep pine green. No people, no animals, no text, "
         "no logos, no sudden movement, no flashing. Suitable as a looping background for a guided relaxation.")
PROMPTS = {
    "walk": "A quiet forest path in soft morning light, leaves moving slightly in a light breeze, dappled sunlight on the ground.",
    "sleep": "A still lake at dusk under a deep blue sky, faint stars appearing, very slow clouds, gentle reflections on the water.",
    "worry": "Close view of calm water with slow concentric ripples spreading and fading, warm late-afternoon light.",
    "focus": "Soft mist drifting slowly over layered green hills at sunrise, distant ridgelines fading into peach light.",
}
out = ROOT / "web/public/video"; out.mkdir(parents=True, exist_ok=True)
client = genai.Client(enterprise=True, project=os.environ["GOOGLE_CLOUD_PROJECT"], location=os.getenv("VEO_LOCATION", "global"))
ffmpeg = shutil.which("ffmpeg")

for cover, prompt in PROMPTS.items():
    target = out / f"{cover}.mp4"
    if target.exists() and "--force" not in args:
        print("skip", cover); continue
    print(f"generating {cover} with {MODEL} (1-3 min)…")
    cfg = types.GenerateVideosConfig(aspect_ratio="9:16", duration_seconds=8, number_of_videos=1, generate_audio=False,
                                     negative_prompt="people, faces, hands, animals, text, watermark, fast motion, flicker",
                                     **({"output_gcs_uri": BUCKET} if BUCKET else {}))
    try:
        op = client.models.generate_videos(model=MODEL, prompt=f"{prompt} {STYLE}", config=cfg)
        while not op.done:
            time.sleep(15); op = client.operations.get(op)
        if op.error:
            raise RuntimeError(op.error)
        vid = op.response.generated_videos[0].video
        raw = out / f"{cover}.raw.mp4"
        if vid.video_bytes:
            raw.write_bytes(vid.video_bytes)
        elif vid.uri:
            subprocess.run(["gcloud", "storage", "cp", vid.uri, str(raw)], check=True)
        else:
            raise RuntimeError("no video returned; try --bucket gs://YOUR_BUCKET/veo")
    except Exception as e:  # noqa: BLE001
        print("  FAILED", cover, type(e).__name__, str(e)[:200], "(the player will show the still cover)")
        continue
    if ffmpeg:  # seamless loop: play forward then reversed, 720 px wide, no audio, small file
        subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(raw), "-filter_complex",
                        "[0:v]scale=720:-2,fps=24,split[a][b];[b]reverse[r];[a][r]concat=n=2:v=1[v]", "-map", "[v]",
                        "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "28", "-movflags", "+faststart",
                        "-pix_fmt", "yuv420p", str(target)], check=True)
        raw.unlink()
    else:
        raw.rename(target)
    print("ok", cover, f"{target.stat().st_size // 1024} KB")
