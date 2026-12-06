# MindSukh · Nia

**A real-time Hinglish voice agent that turns "I'm not okay" into the right care, in one conversation.**

Built for **Build with Gemini · Shape What's Next** (YourStory × Google Cloud × Hack2skill), **Track 3: Customer and frontline voice agents**.

[![CI](https://github.com/Justinsharon/mindsukh-nia/actions/workflows/ci.yml/badge.svg)](https://github.com/Justinsharon/mindsukh-nia/actions/workflows/ci.yml)

| | |
|---|---|
| **Live app** | https://mindsukh-ncl2al4fhq-el.a.run.app |
| **Try it as** | Employee, Counsellor, HR or Crisis team (persona picker on the sign-in screen) |
| **Stack** | ADK · Gemini 3.8 Live · Gemini 3.8 Flash · Gemini 3.5 Flash-Lite · Vertex AI RAG Engine · Cloud Run · Firestore · BigQuery · Firebase Auth |
| **Team** | Justin S Sharon and Amisha K, MindSukh |

---

## The problem

Most Indian companies already pay for counselling or an EAP, yet most employees never use it, and many who book never show up. The first step is a form, a booking page and a stranger. People don't fill in forms when they're not okay; they talk.

## What Nia does, in a single call

1. **Listens in real time, in Hindi, English or both.** Native audio on Gemini 3.8 Live through ADK `run_live`, streamed both ways over a WebSocket. You can interrupt her mid-sentence.
2. **Reads risk on every turn.** Gemini 3.5 Flash-Lite routes each turn to *support*, *counsellor*, *crisis* or *medical*, backed by a phrase list that never depends on the model. Nia never shows a person a score.
3. **Answers from a psychiatrist-approved knowledge base.** Vertex AI RAG Engine over our CBT-informed library (text-embedding-005, Mumbai), with a local keyword fallback.
4. **Acts, mid-call, through tools.** Logs the check-in, saves the next step to the care plan, recommends content and books the best-matched counsellor.
5. **Hands off to a human without a form.** "Talk to a person" or a red flag rings the on-call counsellor, who joins the **same live call** with Nia's context card. In a crisis the counsellor (or a 60-second timeout) brings in the crisis team. **Nobody in crisis is asked to dial a number.**
6. **Proves impact to HR without exposing anyone.** HR sees a wellbeing index, utilisation and ROI from nightly BigQuery aggregates. Groups under 10 are hidden, and a Gemini insight agent refuses questions about individuals.

## How it meets Track 3

| Requirement | How the prototype meets it |
|---|---|
| Natural, low-latency voice | Gemini 3.8 Live native audio, bidirectional streaming, barge-in |
| Regional language and code-switching | Hindi, English and Hinglish in one call; guided audio in English and Hindi (Gemini TTS) |
| Takes real actions | 8 ADK tools called mid-conversation: check-ins, care plan, booking, content, guidance, hand-off |
| Human hand-off | Counsellor and crisis team join the same WebRTC call, with Nia's context card and a plain-words voice-tone hint |
| Safe and measurable | Routes not scores; ADK evaluation set from clinician-written cases; offline tests in CI on every push; HR sees aggregates only |

## Where each Gemini model is used

| When the employee… | Gemini | Result |
|---|---|---|
| speaks | `gemini-3.8-live` | Nia replies out loud, in Hinglish, and can be interrupted |
| types | `gemini-3.8-flash` | Same persona and tools, as text |
| says anything (every turn) | `gemini-3.5-flash-lite` + phrase backstop | Safety route; may start a hand-off |
| asks for help | Vertex AI RAG Engine | Answer grounded in the approved knowledge base |
| consents to voice tone | `gemini-3.8-flash` | A plain-words tone hint for the counsellor (about 25 s of audio, never stored) |
| ends the call | `gemini-3.8-flash` | Context card, after-call summary, session-note draft |
| opens the plan | `gemini-3.8-flash` | Care path ranked, with a "why" |
| (HR) asks a question | `gemini-3.8-flash` | Answer from BigQuery aggregates only |
| plays a meditation | `gemini-3.8-flash-tts` · `veo-3.1-lite` | 16 guided audios (EN + HI) and silent ambient loops |

## Architecture

```
Employee app (React PWA, phone + laptop)
   │  WebSocket (live audio)  ·  HTTPS
   ▼
Cloud Run · FastAPI  (asia-south1)
   ├─ /ws/nia      ADK run_live ─────────► Gemini 3.8 Live (bidirectional audio)
   ├─ /api/chat    ADK runner ───────────► Gemini 3.8 Flash
   ├─ triage       every turn ───────────► Gemini 3.5 Flash-Lite + phrase backstop
   ├─ tools (8)    check-in · care plan · booking · content · guidance · hand-off · end_call
   ├─ knowledge    Vertex AI RAG Engine (Mumbai) → keyword fallback
   ├─ insights     Flash: care-path ranking · voice tone · HR Q&A on aggregates
   ├─ WebRTC       signalling for the 3-way call: employee · counsellor · crisis team
   └─ jobs         Cloud Scheduler → nightly BigQuery aggregates · daily 24 h follow-ups
         │
         ▼
Firestore (Mumbai): users · check-ins · care plans · alerts · sessions · bookings
BigQuery: pseudonymous rows → team aggregates (groups under 10 hidden) → HR dashboard
```

Firebase Auth handles sign-in; Firestore rules deny all client access, so every read and write goes through the server. Pushes to `main` run CI on GitHub Actions and deploy through Cloud Build to Cloud Run.

## Safety and privacy, by construction

- **Never diagnoses or scores a person.** Triage returns a route, not a number.
- **A crisis always pages a human,** even if the model forgets: the phrase backstop and a server-side alert run on every turn, one alert per conversation.
- **Nia can't end a call in an open crisis,** and a crisis alert can only be closed with a counsellor's note.
- **If the person leaves mid-crisis,** the alert is flagged, a callback number (if given) is shown to staff, and reopening the app brings them straight back.
- **Conversations stay in MindSukh's own Google Cloud project** (Mumbai). HR never sees transcripts or crisis details.
- **Voice tone is opt-in;** audio is analysed in memory and never stored.
- **Download or delete my data** at any time from the profile.

## Real vs demo

| Real in the prototype | Demo stand-ins |
|---|---|
| Live Hinglish voice, triage, RAG, tool calls, counsellor and crisis-team joins, booking, care plans, Hindi audio, HR aggregates, CI/CD | **Tele-MANAS is played by our own crisis team**; the real 14416 is never dialled. Guided meditations from UCLA Mindful and the Free Mindfulness Project are non-commercial and used for the demo only. `DEMO_MODE` lets judges pick any persona without an account. |

The knowledge base and the crisis protocol (`server/kb/M00`) are drafts awaiting our psychiatrist's sign-off. Voice tone in the app comes from Gemini. **Kintsugi DAM** (Apache-2.0) is hosted as a private research service in **shadow mode**, off by default: only for people who opt in, their voice in every conversation with Nia (onboarding, voice check-ins, calls) scored in memory every ~30 seconds, results visible only to their counsellor as a research signal, never to the employee or HR. It is English-trained and unvalidated for Hindi and Hinglish; `research/kintsugi_dam/` has the evaluation and fine-tuning groundwork.

## Try it in 2 minutes

1. Open the [live app](https://mindsukh-ncl2al4fhq-el.a.run.app) and pick **Employee**.
2. Tap **Talk**, allow the microphone and say, for example: *"Yaar, kal se neend nahi aa rahi. Deadline ka bahut pressure hai."*
3. Ask for a counsellor tomorrow evening, end the call and look at **"Nia took care of it"** and **Your plan**.
4. In a second window pick **Counsellor** to see alerts, Nia's context card and the notes Nia drafts.
5. Pick **HR** to see the dashboard, and ask the insight agent about a team, then about a named person.

## Repository map

| Path | What it is |
|---|---|
| `server/main.py` | FastAPI app: auth, APIs, the live voice WebSocket, the crisis backstop, WebRTC signalling |
| `server/nia/agent.py` | Nia's persona and modes (onboarding, check-in, call, chat) |
| `server/nia/tools.py` | The 8 tools Nia can call |
| `server/nia/triage.py` | Safety routes: support · counsellor · crisis · medical |
| `server/nia/rag.py` | RAG Engine retrieval with keyword fallback |
| `server/nia/insights.py` | Care-path ranking, voice tone, HR insight agent |
| `server/nia/care.py` | Counsellor matching, booking, goals, after-call summary |
| `server/nia/jobs.py` | Nightly BigQuery aggregates; daily follow-ups and nudges |
| `server/kb/` | Knowledge base v2 (M00–M07), written with our psychiatrist |
| `server/evals/` | ADK evaluation set: 10 cases from KB M05 (crisis, Hinglish crisis, overdose, chest pain…) |
| `server/tests/` | 11 offline tests run in CI |
| `web/` | React + TypeScript PWA, responsive for phone and laptop |
| `scripts/` | Setup, deploy, RAG build, audio/video generation, evals |
| `voice/` | Kintsugi DAM scoring service (private Cloud Run, shadow mode) |
| `research/kintsugi_dam/` | DAM evaluation and fine-tuning groundwork, and the data protocol |

## Run it yourself

Everything runs from Google Cloud Shell in a browser. The full step-by-step guide (project setup, RAG Engine, audio and video generation, deploy, CI/CD, evaluation, troubleshooting) is in **[docs/BUILD_AND_DEPLOY.md](docs/BUILD_AND_DEPLOY.md)**.

```bash
git clone https://github.com/Justinsharon/mindsukh-nia.git && cd mindsukh-nia
export PROJECT_ID=your-project-id && gcloud config set project $PROJECT_ID
scripts/setup.sh $PROJECT_ID     # APIs, Firestore, BigQuery, service account
scripts/deploy.sh                # builds and deploys to Cloud Run, prints the URL
```

## What's next

1. Psychiatrist sign-off on the crisis protocol.
2. A real crisis line: warm transfer to Tele-MANAS, with consent.
3. Our own voice model on consented Indian-language speech (research only today).
4. MindSukh's own guided content in place of the demo meditations.
5. A pilot with one company of about 1,000 employees.
