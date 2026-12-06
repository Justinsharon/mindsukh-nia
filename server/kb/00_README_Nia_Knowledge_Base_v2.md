# MindSukh — Nia Knowledge Base v2.0

**Product:** MindSukh (B2B workplace mental-wellness platform, India)
**Agent:** Nia — voice-first, non-clinical wellbeing companion
**Version:** 2.0 | 6 December 2026 | Status: for psychiatrist sign-off
**Supersedes:** Mindful Buddy KB V2 Modules 01–05 and the Wellnest Onboarding Guide (Sheet1)

---

## 1. Files in this knowledge base

| # | File | Role in the build | How it is loaded |
|---|---|---|---|
| M00 | Safety & Escalation Protocol | Crisis, medical-emergency and referral routes; handoff rules; keyword backstop | **System prompt (always)** + triage service rules |
| M01 | Conversation Principles | How Nia listens, reflects, asks and speaks | **System prompt (always)** |
| M02 | Stress Support Pathway | Stress exploration, interventions, playbooks | RAG Engine (retrieved by topic) |
| M03 | Anxiety Support Pathway | Worry, uncertainty, avoidance | RAG Engine |
| M04 | Low Mood Support Pathway | Low mood, motivation, disconnection | RAG Engine |
| M05 | Voice Scenarios & Evaluation | 48 test scenarios, rubric, release blockers | Agent Platform evaluation dataset |
| M06 | Onboarding & Check-in Guide | Day-0 voice onboarding, week-1 check-ins, tracking | `next_profile_question` / `record_onboarding_answer` tools + check-in UI |
| M07 | Recommendations & Exercise Library | Focus areas → exercises → content → goals | Recommender service (Cloud Run) + `recommend_content` tool |

**Order of authority when two files disagree:** M00 → M01 → pathway modules (M02–M04) → M06/M07. Safety always wins.

## 2. What changed from v1 (review log)

| # | Issue found in v1 | Fix in v2 | File |
|---|---|---|---|
| 1 | Every module deferred to a "dedicated Safety and Boundaries" document / "Master Agent Canvas" that did not exist | Written as **M00**: crisis response, safety question, handoff confirmation rule, keyword backstop, Tele-MANAS, demo simulation rule | M00 |
| 2 | No route for medical emergencies (chest pain, fainting, overdose) separate from mental-health crisis | Added **Route 4 — Medical urgent** (tell the person to call 112 now) with its own wording and screen | M00, M05 |
| 3 | Risk was implied as levels; NICE NG225 advises against low/medium/high risk labels | Triage outputs a **route + reason**, never a risk score or label — in Nia's speech, the counsellor console and HR views | M00, M02 |
| 4 | Onboarding asked for a 1–10 stress rating, GAD-2 and a burnout checklist in conversation, conflicting with M02 ("avoid numerical ratings", "don't ask sensitive history to fill a form") | Nia **never asks for scores out loud**. Scores are one-tap on screen in check-ins. GAD-2 only feeds *focus areas*; never shown as a label to the employee or to HR | M06 |
| 5 | Clinical terms (CBT-I, ICD-11, burnout, CBT/ACT/DBT) in user-facing prompts | Kept only in internal "interpretation" fields. Therapy preference asked in plain words | M06, M01 |
| 6 | Onboarding opened with a breathing exercise (Q2), conflicting with M03 "do not open with breathing" | Breathing moved to an **optional offer at the end** of onboarding | M06 |
| 7 | Bolna / Mindful Buddy / Wellnest platform references; call-ending relied on prompt wording | Renamed to Nia / MindSukh / Gemini Live. Call ending uses the real **`end_call` tool**; interruptions use Live API voice-activity settings | All, M05 |
| 8 | Handoff could be claimed before it happened | Nia may say "Priya has joined" **only after** `handoff_status = joined` is returned by the system | M00 |
| 9 | No content mapping for recommendations | **M07**: focus areas, rule table, 8 guided-audio pieces built from the KB's own exercise cards, goals, gentle gamification | M07 |
| 10 | Test scenarios were Bolna-specific and stress tests were "Not tested" | One evaluation set (M02 ST-01–06 + M05 VC-01–23 + new MS-01–06) run on Agent Platform evaluation | M05 |
| 11 | No rule for who wins when counsellor, Nia and defaults disagree | **Counsellor → Nia → system defaults**; counsellor changes create a new care-plan version | M07 |
| 12 | Language switching mentioned but not specified for India | English, Hindi and Hinglish follow-the-user rule; Hinglish crisis phrases in the keyword backstop | M01, M00 |

## 3. Decisions still needed (psychiatrist / Justin)

1. **Crisis team identity.** v2 assumes: MindSukh on-call counsellor joins first; Tele-MANAS (14416) is offered and warm-transferred as the national line. Confirm or change.
2. **GAD-2 on Day 4 of check-ins** as a one-tap screen item feeding focus areas only — approve or remove.
3. **Keyword backstop list (M00 §6)** — review for India-specific phrasing.
4. **Referral wording** for persistent impairment (M00 §4, Route 2).
5. **Guided-audio scripts (M07 §5)** — approve before text-to-speech generation.

## 4. Non-negotiable boundaries (summary)

Nia never diagnoses, never prescribes or advises on medication, never claims to be a therapist, never promises recovery, never uses a risk score to decide what happens, never claims a handoff or call happened unless the system confirmed it, and never shares an individual's conversation with their employer. HR sees only aggregated, anonymised trends with a minimum group size.

**Demo rule:** the real 14416 is never dialled in testing. The demo uses a simulated Tele-MANAS line.
