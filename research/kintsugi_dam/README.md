# Kintsugi DAM — groundwork for MindSukh's own voice model (research only)

**Status: optional shadow mode, off by default.** `voice/` hosts DAM as a private Cloud Run service. When `VOICE_RESEARCH=true`, people who opted in have every ~30 seconds of their voice scored in memory, in onboarding, voice check-ins and calls; the result is shown only to their counsellor as a research signal (see `DATA_PROTOCOL.md` §6). The scripts in this folder are for offline evaluation and fine-tuning.

## Why it's here
Live today, Nia uses **Gemini Flash** to describe *how* someone sounds in plain words ("tired, speaking slowly") for the counsellor's context card. It's consent-gated, the audio is analysed in memory and never stored, and it never produces a number.

Longer term we want our own speech model that works for **Indian English, Hindi and Hinglish**. Kintsugi Health open-sourced its Depression–Anxiety Model (DAM) under Apache-2.0: https://huggingface.co/KintsugiHealth/dam. It's a Whisper-small encoder fine-tuned on English speech, and it outputs depression and anxiety levels aligned to PHQ-9 and GAD-7.

We use it as a **starting checkpoint** for training, not as a product feature, because:
- it's English only and needs at least 30 seconds of single-speaker audio;
- its model card says it isn't for diagnosis or self-diagnosis without clinical oversight;
- MindSukh's rules say no risk scores, no diagnosis and no labels about a person.

## What's in this folder
| File | Purpose |
|---|---|
| `DATA_PROTOCOL.md` | The conditions that must all be met before any audio is collected for training |
| `shadow_score.py` | Offline evaluation: runs DAM on a consented, de-identified research clip set and compares it with clinician PHQ-9 and GAD-7 labels. Results are only for the research team |
| `finetune.py` | Fine-tune skeleton: DAM's encoder, a new head that outputs plain tone categories (energy, pace, tension) rather than clinical levels, trained on consented Indian-language clips |
| `requirements.txt` | Research-only dependencies (torch, transformers, librosa). Not part of the Cloud Run image |

## Path to production (only if all gates pass)
1. Ethics approval plus a clinical partner (see `DATA_PROTOCOL.md`).
2. Shadow evaluation shows it does no worse than the Gemini tone read across languages, genders and accents.
3. Its output is the same plain words the Gemini read gives today. It would replace that read, never sit alongside it as a score.
