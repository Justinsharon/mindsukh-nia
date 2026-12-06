"""Generate the 8 guided audio pieces (KB M07 §5) with Gemini TTS: web/public/audio/AU-0X.wav (English) and AU-0X-hi.wav (Hindi).
The player falls back to the browser's voice for any file that is missing.
Usage: server/.venv/bin/python scripts/gen_audio.py      (needs Google Cloud auth; run before deploy)
       add --hi for only the Hindi set, --force to regenerate"""
import os, re, sys, wave, pathlib
from dotenv import load_dotenv
ROOT = pathlib.Path(__file__).resolve().parent.parent
load_dotenv(ROOT / "server" / ".env")
from google import genai
from google.genai import types

src = (ROOT / "web/src/content.ts").read_text()
en_block, _, hi_block = src.partition("SCRIPTS_HI")
pat = r'"(AU-\d\d)":\s*"((?:[^"\\]|\\.)*)"'
STYLE_HI = "Read this in natural, everyday Hindi as a calm, warm, unhurried wellbeing guide. Leave soft pauses between sentences."
jobs = [(aid, text, "", None) for aid, text in re.findall(pat, en_block)] + \
       [(aid, text, "-hi", STYLE_HI) for aid, text in re.findall(pat, hi_block)]
out = ROOT / "web/public/audio"; out.mkdir(parents=True, exist_ok=True)
client = genai.Client(enterprise=True, project=os.environ["GOOGLE_CLOUD_PROJECT"], location="global")
models = [os.getenv("TTS_MODEL", "gemini-3.8-flash-tts"), "gemini-2.5-flash-tts"]
STYLE = "Read this as a calm, warm, unhurried wellbeing guide with a gentle Indian English accent. Leave soft pauses between sentences."

only_hi = "--hi" in sys.argv
for aid, text, suffix, style in jobs:
    if only_hi and not suffix:
        continue
    target = out / f"{aid}{suffix}.wav"
    if target.exists() and "--force" not in sys.argv:
        print("skip", aid); continue
    for m in models:
        try:
            r = client.models.generate_content(model=m, contents=f"{style or STYLE}\n\n{text}", config=types.GenerateContentConfig(
                response_modalities=["AUDIO"], speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=os.getenv("NIA_VOICE", "Aoede"))))))
            pcm = r.candidates[0].content.parts[0].inline_data.data
            with wave.open(str(target), "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(pcm)
            print("ok", aid + suffix, m, f"{len(pcm)/48000:.0f}s"); break
        except Exception as e:
            print("  ", m, "failed:", type(e).__name__, str(e)[:120])
    else:
        print("FAILED", aid + suffix, "(the app will use the browser voice for this one)")
