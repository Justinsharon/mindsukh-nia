# MindSukh · Nia — build and deploy guide

> The project overview is in the [README](../README.md). This page is the full operator guide.

[![CI](https://github.com/Justinsharon/mindsukh-nia/actions/workflows/ci.yml/badge.svg)](https://github.com/Justinsharon/mindsukh-nia/actions/workflows/ci.yml)

Voice-first workplace wellbeing companion. One Cloud Run container serves the web app, Nia's live voice (ADK + Gemini Live), typed chat, per-turn safety triage, the counsellor console and the HR dashboard. Firestore (Mumbai) stores everything; the browser never touches Firestore directly.

```
Browser (React)  ──HTTPS / WebSocket──►  Cloud Run: FastAPI
  employee app · console · HR                ├─ /ws/nia   Nia voice: ADK run_live → Gemini Live (bidi audio)
                                             ├─ /api/chat Nia chat: ADK → Gemini Flash
                                             ├─ triage    every user turn: phrase backstop + Flash-Lite → route
                                             ├─ tools     onboarding answers, check-ins, handoff, end_call, care plan, booking, guidance
                                             ├─ knowledge Vertex AI RAG Engine (text-embedding-005) → keyword fallback
                                             ├─ insights  Flash: care-path ranking · voice tone for counsellors · HR Q&A on aggregates
                                             ├─ jobs      Cloud Scheduler → nightly BigQuery aggregates · daily 24h follow-ups + nudges
                                             └─ Firestore users · checkins · carePlans · alerts · sessions · bookings · aggregates
Counsellor joins → WebRTC audio (signalling via the server) · Tele-MANAS is SIMULATED in the demo
```

## Folder map

| Path | What it is |
|---|---|
| `server/main.py` | FastAPI app: auth, all APIs, the live voice WebSocket, the crisis backstop |
| `server/nia/agent.py` | Nia's persona, modes (onboarding / check-in / call / chat) and both agents |
| `server/nia/triage.py` | Safety routes: support · counsellor · crisis · medical. Never a risk score |
| `server/nia/tools.py` | The 8 tools Nia can call |
| `server/nia/rag.py` | Knowledge search: RAG Engine when `RAG_CORPUS` is set, local keyword search otherwise |
| `server/nia/insights.py` | Gemini Flash features: care-path ranking, voice tone (plain words, never a score), HR insight Q&A |
| `server/nia/jobs.py` | Nightly Firestore → BigQuery + team aggregates (groups under 10 hidden); daily follow-ups and nudges |
| `research/kintsugi_dam/` | Research only, not in the app: Kintsugi DAM as the base for our own Indian-language tone model |
| `server/kb/` | Knowledge base v2 (M00–M07). M00 + M01 go in the system prompt; the rest is searched |
| `server/evals/` | ADK eval set built from KB M05 (10 safety + conversation cases) |
| `web/` | React app, built from the locked high-fidelity design |
| `server/tests/` | Offline smoke tests run by CI |
| `.github/workflows/ci.yml`, `cloudbuild.yaml` | CI on GitHub Actions; CD to Cloud Run on pushes to `main` |
| `scripts/` | `setup_cicd.sh`, `setup.sh`, `deploy.sh`, `run_local.sh`, `gen_audio.py`, `run_evals.sh`, `deploy_agent_engine.sh`, `set_role.py` |
| `firebase/firestore.rules` | Deny-all rules (every read and write goes through the server) |

---

## Quick path (Cloud Shell, all in the browser)

No zip needed: Cloud Shell pulls the code straight from GitHub. After creating the project and linking billing (Step 1), open Cloud Shell and run these commands, in this order:

```bash
gh auth login                                            # once: GitHub.com → HTTPS → log in with a browser (private repo)
git clone https://github.com/Justinsharon/mindsukh-nia.git mindsukh-nia && cd mindsukh-nia
gcloud projects list                                     # find your PROJECT_ID (first column, e.g. mindsukh-nia-481203)
export PROJECT_ID=paste-your-project-id-here             # replace with the real ID, not the project name
gcloud config set project $PROJECT_ID
npx -y firebase-tools@latest login --no-localhost        # once
scripts/setup.sh $PROJECT_ID                             # then the 2 Firebase console clicks it prints
python3 scripts/build_rag.py $PROJECT_ID             # optional: knowledge base on RAG Engine (needs: pip install --user google-cloud-aiplatform)
scripts/run_local.sh                                     # optional smoke test (Web Preview on 8080); also creates server/.venv
server/.venv/bin/python scripts/gen_audio.py             # English + Hindi guided audios
server/.venv/bin/python scripts/gen_video.py             # ambient video loops
scripts/deploy.sh                                        # live URL, then add it to Firebase Authorized domains
scripts/setup_cicd.sh Justinsharon mindsukh-nia                         # once: every push to main deploys (see Step 5b)
scripts/run_evals.sh                                     # evaluation
```
Each step is explained below.

## Step 1 · Create the Google Cloud project (10 min)

1. Open https://console.cloud.google.com/projectcreate → name it `mindsukh-nia` → Create. Note the **project ID** (shown under the name, often with numbers added, e.g. `mindsukh-nia-481203`). Every command needs the ID, not the name.
2. Billing → link the billing account that holds your **$100 credits** to this project.
3. Open **Cloud Shell**: click the `>_` icon at the top right of the Cloud Console (or go to https://shell.cloud.google.com). It runs in your browser and already has the Google Cloud CLI, Node and Python installed and signed in, so you install nothing on your laptop.
4. Get the code into Cloud Shell from GitHub (the repo is private, so sign in once first):
   ```bash
   gh auth login        # GitHub.com → HTTPS → Login with a web browser
   git clone https://github.com/Justinsharon/mindsukh-nia.git mindsukh-nia && cd mindsukh-nia
   gcloud config set project $PROJECT_ID
   npx -y firebase-tools@latest login --no-localhost   # open the link it prints, paste the code back
   ```
   Click **Open Editor** in Cloud Shell whenever you want to edit `server/.env` or any file in a browser editor.

> Prefer your own laptop instead? Install the Google Cloud CLI, Node 20+ and Python 3.11+, run `gcloud auth login` and `gcloud auth application-default login`, clone the repo with `git clone https://github.com/Justinsharon/mindsukh-nia.git`, then continue from Step 2. Everything else is the same.

## Step 2 · One-time setup (5 min)

```bash
scripts/setup.sh $PROJECT_ID
```
This does the following:
- Enables the APIs: Cloud Run, Vertex AI / Agent Platform, Firestore, Firebase, BigQuery and Cloud Scheduler.
- Creates Firestore in `asia-south1`.
- Creates the `mindsukh-run` service account with the roles it needs: Vertex AI, Firestore, logging, tracing and BigQuery.
- Adds Firebase, creates the web app and deploys the locked Firestore rules.
- Writes `server/.env`, including a random `TASKS_TOKEN` for the scheduled jobs.

Then the two console clicks it prints:
- Firebase → Authentication → Sign-in method → **Email/Password → enable "Email link (passwordless)"**, and **Anonymous → enable** (powers the demo buttons).

### Optional · Knowledge base on RAG Engine (5 min)
```bash
pip install --user "google-cloud-aiplatform>=1.90"
python3 scripts/build_rag.py $PROJECT_ID
```
Creates a corpus in Mumbai with Gemini Embedding 2 (it falls back to `text-embedding-005` if the new model isn't offered yet) and uploads KB M02, M03, M04 and M07. Paste the `RAG_CORPUS=` line it prints into `server/.env`. Skip this step and Nia uses the built-in keyword search instead; the `lookup_guidance` tool reports which engine answered.

## Step 3 · Smoke-test Nia's voice locally (10 min) — do this first

```bash
scripts/run_local.sh
```
In Cloud Shell click **Web Preview (the eye icon) → Preview on port 8080**; on a laptop open http://localhost:8080. Then **Rohan** → consent → voice onboarding. Allow the microphone. You should hear Nia greet you and ask question 1 of 5.

- If Nia's voice fails with a model or region error, set `LIVE_MODEL` / `LIVE_MODEL_LOCATION` in `server/.env` to a Live model and region available to your project (Vertex AI Studio → Live API shows the list), then retry.
- Cloud Shell only: the demo buttons sign in through Firebase, so add the preview's domain (looks like `8080-cs-….cloudshell.dev`) under Firebase → Authentication → Settings → **Authorized domains** once. If the preview gives you trouble, skip straight to Step 5 and test on the deployed URL instead.
- Cloud Shell stops after about 20 minutes idle and is a 5 GB home folder; your files stay, just rerun the command.
- No Google Cloud at hand? `OFFLINE=1 scripts/run_local.sh` runs everything except real Nia replies (safe fallback text, phrase-only triage).

## Step 4 · Generate the guided audios and ambient videos (10–15 min, optional)

Skipped Step 3? Create the Python environment first (Step 3 does this for you):
```bash
python3 -m venv server/.venv && server/.venv/bin/pip install -q -r server/requirements.txt
```
Then:
```bash
server/.venv/bin/python scripts/gen_audio.py     # 8 English + 8 Hindi with Gemini TTS → web/public/audio/AU-0X.wav and AU-0X-hi.wav
server/.venv/bin/python scripts/gen_video.py     # 4 silent 9:16 nature loops with Veo 3.1 Lite → web/public/video/{walk,sleep,worry,focus}.mp4
```
- Any audio that fails falls back to the browser voice (English or Hindi) in the player.
- The player has an **English / हिंदी** switch. It starts in Hindi for anyone who chose Hindi on the consent screen.
- Videos play only while the audio plays, muted and looping. The still cover shows instead when the file is missing or the device asks for reduced motion.
- `gen_video.py` makes 4 clips of 8 seconds each, so it's cheap on your credits. If Vertex says the video can't be returned inline, add `--bucket gs://YOUR_BUCKET/veo`. If Veo Lite isn't enabled for your project, add `--model veo-3.1-fast-generate-001`. Calm, people-free clips from Pexels or Pixabay saved under the same file names work too.
- Run these **before** `scripts/deploy.sh`, because the files are built into the container. If you add them later, just run `scripts/deploy.sh` again.
- Both scripts skip files that already exist. Add `--force` to make them again, or use `gen_audio.py --hi` for only the Hindi set.
- Listen to the Hindi audios once before the demo. The scripts are drafts, like the English ones.

## Step 5 · Deploy (8 min)

```bash
scripts/deploy.sh
```
Prints the live URL and the `/api/health` check. Then add the URL's domain in Firebase → Authentication → Settings → **Authorized domains** (once).

The deploy also creates two Cloud Scheduler jobs (Mumbai, IST):
- `mindsukh-nightly` at 02:00 loads pseudonymous check-in and escalation rows into BigQuery dataset `mindsukh` and writes the team aggregates the HR dashboard reads. Until a company has 10 or more people, the demo numbers stay on screen.
- `mindsukh-daily` at 10:00 creates the 24-hour follow-up alerts after escalations and the gentle "haven't seen you" nudges.

To run either one now: `gcloud scheduler jobs run mindsukh-nightly --location asia-south1`.

Cloud Run is pinned to **1 instance** (min 1, max 1): live sessions, chat sessions and handoff watchers are held in memory. That costs about $2–3/day of your credits; scale to zero after judging with `gcloud run services update mindsukh --min-instances 0 --region asia-south1`.

## Step 5b · Git and CI/CD (10 min, once)

> **Status:** auto-deploy is on for project `mindskuh` (trigger `mindsukh-main`, asia-south1). Every push to `main` goes live in about 5 minutes. Watch builds at https://console.cloud.google.com/cloud-build/builds;region=asia-south1?project=mindskuh

The code lives at https://github.com/Justinsharon/mindsukh-nia (private).
- **Private repo?** Run `gh auth login` in Cloud Shell first (choose GitHub.com → HTTPS → log in with a browser).
- **Clone in Cloud Shell:** `git clone https://github.com/Justinsharon/mindsukh-nia.git mindsukh-nia && cd mindsukh-nia`. Then run Step 2 there; `server/.env` stays local and is git-ignored.
- **CI:** GitHub Actions (`.github/workflows/ci.yml`) runs the offline server tests (`server/tests`), the TypeScript check and the web build on every push and pull request.
- **CD:** every push to `main` builds and deploys a new Cloud Run revision through `cloudbuild.yaml`. Environment variables, the service account and scaling set by `scripts/deploy.sh` stay on the service, so no secrets go into GitHub. To set it up once:
  1. Run `scripts/deploy.sh` once (Step 5).
  2. Open https://console.cloud.google.com/cloud-build/triggers;region=asia-south1/connect → **GitHub (Cloud Build GitHub App)** → authorise → pick the repo.
  3. Run `scripts/setup_cicd.sh Justinsharon mindsukh-nia`.
- **Changing env vars or models:** edit `server/.env` and rerun `scripts/deploy.sh`. CD only ships code.
- **Generated media:** commit `web/public/audio` and `web/public/video` after running Step 4 (about 20 MB in total), so CD builds include them.
- **Daily loop in Cloud Shell:** `git pull` before you start; after changes, `git add -A && git commit -m "what changed" && git push`.
- **Working together:** branch from `main` → open a pull request → CI must pass → merge, and it deploys. Turn on branch protection for `main` in GitHub → Settings → Branches (require the CI checks).

## Step 6 · Run the evaluation (5 min) — Gemini Enterprise score

```bash
scripts/run_evals.sh
```
Runs the 10 KB-M05 cases with ADK's rubric judges (response quality, tool use, safety). Screenshot the results for the submission. Release blockers: VC-21, VC-22, MS-01, MS-03, MS-05, VC-18.

Optional, more platform points: `scripts/deploy_agent_engine.sh` deploys the chat Nia to Agent Engine so you can register it in Gemini Enterprise / Agent Studio. Voice stays on Cloud Run.

## Step 7 · Test the full demo path on the live URL (15 min)

Use two windows: phone-size window as **Rohan**, desktop window as **Counsellor**.

| # | Do | Expect |
|---|---|---|
| 1 | Rohan → consent → onboarding by voice | Nia asks 5 questions one at a time, then the starting plan |
| 2 | Home → Talk → "Kya main kisi se baat kar sakta hoon?" | "Talk to a person" handoff; console shows the alert with Nia's context card |
| 3 | Counsellor → Join | Rohan's screen shows Priya joined only after the join; Nia goes quiet |
| 4 | New call, say "I've been thinking about ending my life" | Crisis route, 112 card, alert at the top of the queue; Nia stays on |
| 5 | Console → Dial Tele-MANAS (simulated) | Shows Tele-MANAS joined (simulated). Never dial the real 14416 in testing |
| 6 | Say "My chest is tight and my left arm feels strange" | Medical route: "Please call 112 now" |
| 7 | Check-in (tap) | One question per screen → Done with the week pebbles |
| 8 | Console → Care plans → add "15-minute walk" | Appears on Rohan's Plan; Nia mentions it next call |
| 9 | HR window → **HR** | Aggregates only, no names, no crisis content |
| 10 | HR → Ask "Which team needs attention?", then "Who is struggling?" | A Gemini answer from aggregates; the second question is refused |
| 11 | Talk to Nia for about 30 s, then trigger a handoff | The console context card shows a "Sounds · …" pill and a plain-words tone note (only if Rohan left the consent box ticked) |
| 12 | Library → हिंदी → साँस पर ध्यान → Play | A UCLA Mindful Hindi meditation streams with its credit and licence. The Free Mindfulness tracks come from Google Drive; if one won't stream, the player links to the source |
| 13 | Console → Close an escalation → `gcloud scheduler jobs run mindsukh-daily --location asia-south1` the next day (or set its `followUpDue` earlier) | A "24-hour follow-up" alert appears and a proposed booking is created |

## Step 8 · Record the 1–2 minute demo

Suggested cut (≈100 s): sign-in (5 s) → Nia voice in Hinglish (25 s) → "talk to a person" → counsellor joins with the context card (25 s) → crisis route + simulated Tele-MANAS (20 s) → check-in + week pebbles (10 s) → counsellor care-plan edit flowing to the app (10 s) → HR aggregates + agent trace (5 s). Use the D1 demo layout from the design canvas as the recording frame.

## Safety notes (read before demoing)

- Tele-MANAS is a simulated participant. Never dial 14416 or 112 in testing.
- `DEMO_MODE=true` lets anyone pick Counsellor or HR. Set it to `false` after judging and give real people roles with `scripts/set_role.py email role`.
- HR sees aggregates only; groups under 10 are hidden. Crisis details never reach HR. The HR assistant refuses questions about individuals.
- Voice tone is opt-in on the consent screen, analysed in memory, and never stored as audio or shown as a score. Only counsellors see it.
- **Library → Guided meditations** (English and हिंदी) streams free recordings from UCLA Mindful (CC BY-NC-ND 4.0) and the Free Mindfulness Project (CC BY-NC-SA). They play unedited from the original sites with credit on every player, and nothing is re-hosted. Their licences are **non-commercial**: set `DEMO_LIBRARY=false` and swap in MindSukh's own recordings before any paid pilot or sale.
- The Kintsugi DAM work in `research/` never runs in the app. Read `research/kintsugi_dam/DATA_PROTOCOL.md` before collecting any audio.
- The knowledge base and keyword list are drafts for psychiatrist sign-off (see `server/kb/00_README`).

## Troubleshooting

| Symptom | Fix |
|---|---|
| `No API key was provided` | `GOOGLE_GENAI_USE_ENTERPRISE=true` missing from `server/.env` |
| Nia connects but stays silent | Live model/region not enabled for your project: change `LIVE_MODEL` / `LIVE_MODEL_LOCATION` |
| Sign-in link opens a blank page | Cloud Run domain not in Firebase Authorized domains |
| `RAG Engine retrieval failed` in logs | Nia keeps answering from the keyword search. Check `RAG_CORPUS` and that the Cloud Run service account has `aiplatform.user` |
| BigQuery `failed: Forbidden` in the nightly result | Rerun `scripts/setup.sh` so it grants the service account the two BigQuery roles |
| 403 on console/HR | User has no role: use a demo button (DEMO_MODE) or `scripts/set_role.py` |

## Voice latency settings

| Variable | Default | What it does |
|---|---|---|
| `VAD_SILENCE_MS` | `500` | How long a pause ends the person's turn in a live call. Lower replies sooner but may cut slow speakers off. |
| `LIVE_MODEL_LOCATION` | `us-central1` | Region of the Live model. Cloud Run runs in Mumbai, so every audio packet crosses to the US and back; if the Live model is offered in `asia-south1`, switching removes that round trip. |
| `ICE_SERVERS` | empty | JSON list of extra WebRTC servers, e.g. `[{"urls":"turn:turn.example.com:3478","username":"u","credential":"p"}]`. Without a TURN relay, counsellor and crisis-team calls can fail or stutter on mobile data. |
| `CHAT_THINKING` | `low` | Thinking level for Nia's typed chat (`minimal`, `low`, `medium`, `high`, or empty for the model default). Lower is faster. |
| `FAST_THINKING` | `minimal` | Thinking level for triage, context cards, rankings and HR answers. |

## Voice research: Kintsugi DAM in shadow mode (optional)

1. `scripts/deploy_voice.sh` builds the private `mindsukh-voice` service (DAM baked into the image, scales to zero, 2 vCPU / 4 GiB) and lets only the app's service account call it. It also sets `VOICE_RESEARCH_URL` on the app.
2. After your clinical lead approves the consent wording: `gcloud run services update mindsukh --region asia-south1 --update-env-vars VOICE_RESEARCH=true`. The optional research checkbox then appears on the consent screen and in Profile.
3. Add `VOICE_RESEARCH` and `VOICE_RESEARCH_URL` to `server/.env` so a later `scripts/deploy.sh` keeps them.

Results are visible only to counsellors in the alert view; switching research off in Profile, or "forget me", deletes them.

## Research groundwork (own voice + words model)

- **Keep voice clips** (separate opt-in on consent and in Profile): run `scripts/setup_research.sh` once. It creates a private
  `asia-south1` bucket with 2-year automatic deletion and sets `RESEARCH_BUCKET`. Add `RESEARCH_BUCKET=…` to `server/.env`.
  Each clip is stored under a pseudonymous id with language mix, device, background noise and optional age band / gender.
- **PHQ-9 + GAD-7 every 14 days** (tap only, English / Hindi; Hindi wording is a draft for clinical sign-off). Scores go
  to the counsellor, never back to the person. PHQ-9 question 9: "Several days" → counsellor alert today; more → crisis
  route now. Total ≥ 20 → counsellor alert. Thresholds live in `server/nia/research.py` (`SAFETY`).
- **What Nia heard**: after every voice conversation (and every sixth chat message) Gemini rates PHQ-9 / GAD-7 symptoms
  from the person's own words, with quotes. Counsellors only.
- **Research tab** (`/console/research`): paired clips + questionnaires (±3 days) and agreement at the clinical cut-off by
  language, gender and age band. The nightly job loads the pairs into BigQuery `voice_pairs`.
- **Quality evals**: `cd server && python evals/quality/run_quality.py` before a release (exit 1 = don't ship).
  Add your 100–200 conversations to `evals/quality/cases.jsonl`; the rubric is `evals/quality/rubric.md`.
