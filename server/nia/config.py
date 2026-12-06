"""All settings come from the environment (see .env.example)."""
import os
from dotenv import load_dotenv

load_dotenv()

PROJECT = os.getenv("GOOGLE_CLOUD_PROJECT", "")
LOCATION = os.getenv("GOOGLE_CLOUD_LOCATION", "global")          # text models
LIVE_LOCATION = os.getenv("LIVE_MODEL_LOCATION", "us-central1")  # Live models are regional
LIVE_MODEL = os.getenv("LIVE_MODEL", "gemini-3.8-live")
TEXT_MODEL = os.getenv("TEXT_MODEL", "gemini-3.8-flash")
TRIAGE_MODEL = os.getenv("TRIAGE_MODEL", "gemini-3.5-flash-lite")
VOICE = os.getenv("NIA_VOICE", "Aoede")
ALLOWED_DOMAINS = [d.strip().lower() for d in os.getenv("ALLOWED_DOMAINS", "acmetech.in").split(",") if d.strip()]
DEMO_MODE = os.getenv("DEMO_MODE", "true").lower() == "true"     # persona sign-in for judges
HANDOFF_TIMEOUT_S = int(os.getenv("HANDOFF_TIMEOUT_S", "60"))
# Local development without Google Cloud: in-memory store, no token checks.
OFFLINE = os.getenv("OFFLINE", "false").lower() == "true"

# --- added: RAG Engine, insights, scheduled tasks
RAG_CORPUS = os.getenv("RAG_CORPUS", "")            # projects/.../locations/asia-south1/ragCorpora/123 (scripts/build_rag.py)
RAG_LOCATION = os.getenv("RAG_LOCATION", "asia-south1")
BQ_DATASET = os.getenv("BQ_DATASET", "mindsukh")
TASKS_TOKEN = os.getenv("TASKS_TOKEN", "")          # shared secret for Cloud Scheduler calls to /api/tasks/*
COMPANY = os.getenv("COMPANY", "acme")
MIN_GROUP = int(os.getenv("MIN_GROUP", "10"))       # groups smaller than this are never shown to HR
VOICE_TONE = os.getenv("VOICE_TONE", "true").lower() == "true"   # Gemini Flash tone read for counsellors (consent-gated)
DEMO_LIBRARY = os.getenv("DEMO_LIBRARY", os.getenv("DEMO_MODE", "true")).lower() == "true"  # non-commercial UCLA / Free Mindfulness audio, demo only
CRISIS_TEAM_NUMBER = os.getenv("CRISIS_TEAM_NUMBER", "")  # demo crisis team phone (kept out of the code and GitHub)

VAD_SILENCE_MS = int(os.getenv("VAD_SILENCE_MS", "500"))   # pause (ms) that ends the person's turn in a live call
ICE_SERVERS = os.getenv("ICE_SERVERS", "")              # JSON list of extra WebRTC ICE servers, e.g. a TURN relay for mobile networks
CHAT_THINKING = os.getenv("CHAT_THINKING", "low")        # thinking level for typed chat: minimal | low | medium | high | "" (model default)
FAST_THINKING = os.getenv("FAST_THINKING", "minimal")    # triage, context cards, rankings: short structured answers
VOICE_RESEARCH = os.getenv("VOICE_RESEARCH", "false").lower() == "true"   # Kintsugi DAM shadow mode (needs consent too)
RESEARCH_BUCKET = os.getenv("RESEARCH_BUCKET", "")                         # kept voice clips (separate opt-in), asia-south1
VOICE_RESEARCH_URL = os.getenv("VOICE_RESEARCH_URL", "")                   # https://mindsukh-voice-…run.app (IAM-protected)
