# M07 — Recommendations & Exercise Library

**MindSukh · Nia Knowledge Base v2.0** | Loaded: recommender service (Cloud Run) + `recommend_content` tool; exercise cards also in RAG Engine
**Status:** For psychiatrist sign-off (rule table §3 and audio scripts §5)

---

## 1. How recommendations work

```
Profile + check-ins + call summaries
        │
        ▼
 Focus areas (M06 §6)  ──►  Rule table (§3, psychiatrist-written)  ──►  Candidate exercises & content
                                                                              │
 Care plan (counsellor goals & overrides) ─────────────────────────────────►  │
                                                                              ▼
                                         Gemini Flash ranks top 3 + writes a one-line "why"
                                                                              │
                                                                              ▼
                                  Care plan · "One thing for tonight" · Nia's in-call suggestion
                                                                              │
                                                                              ▼
                                  Feedback: helped / not for me / skipped → adjusts next ranking
```

**Who wins when sources disagree:** **Counsellor → Nia → system defaults.**
- A counsellor's goal or exclusion always applies (e.g. "no breathing exercises", "focus on sleep first").
- Nia's in-call agreement with the person ("let's try the 5-minute walk") comes next.
- Rule-table defaults fill the rest.

**Hard rules for the ranker (Gemini cannot override):**
1. Never recommend anything the person marked "not for me" in the last 14 days.
2. Never recommend exercises during an active M00 Route 3 or 4.
3. Never use clinical labels in the "why" line.
4. Max one new item per day in "One thing for tonight".
5. If a Route 2 flag is open, the top card is "Talk to a counsellor" until the person books or dismisses it.

## 2. Exercise library

Nia-led exercises happen inside a call. Audio pieces can be played any time from the content library.

| ID | Exercise | Type | Length | Best for (focus area) | Source |
|---|---|---|---|---|---|
| EX-01 | Stressor mapping | Nia-led | 3–5 min | Managing workload | M02 7.1 |
| EX-02 | Brief problem-solving | Nia-led | 4–6 min | Managing workload | M02 7.2 |
| EX-03 | Controllability mapping | Nia-led | 3–5 min | Workload; calming worry | M02 7.3 |
| EX-04 | Cognitive unhooking | Nia-led + audio AU-05 | 3–4 min | Being kinder to yourself; worry | M02 7.4 |
| EX-05 | Grounding | Nia-led + audio AU-01 | 30 s–2 min | Calming worry; overwhelm | M02 7.5, M03 5.1 |
| EX-06 | Making room for feelings | Audio AU-03 | 3 min | Low mood; overwhelm | M02 7.6 |
| EX-07 | Values-based small step | Nia-led | 3–5 min | Low mood; feeling stuck | M02 7.7, M04 5.6 |
| EX-08 | Self-kindness | Nia-led + audio AU-04 | 3 min | Being kinder to yourself | M02 7.8, M04 5.4 |
| EX-09 | Facts, predictions, actions | Nia-led | 3–4 min | Calming worry | M03 5.2 |
| EX-10 | Worry-to-action mapping | Nia-led | 3–5 min | Calming worry | M03 5.3 |
| EX-11 | Gradual approach | Nia-led | 3–5 min | Calming worry (avoidance) | M03 5.4 |
| EX-12 | Compassionate self-talk | Nia-led | 1–2 min | Calming worry; self-criticism | M03 5.5 |
| EX-13 | Gentle breathing | Audio AU-02 | 1 min | Calming worry (only if wanted) | M03 5.6 |
| EX-14 | One small activity | Nia-led → goal | 2–3 min | Lifting low mood; moving more | M04 5.2 |
| — | Wind-down for sleep | Audio AU-06 | 5 min | Better sleep | Onboarding guide (sleep) |
| — | Mindful 5-minute walk | Audio AU-07 | 5 min | Energy & recovery; moving more | Onboarding guide (breaks) |
| — | Desk reset | Audio AU-08 | 3 min | Energy & recovery | Onboarding guide (breaks) |

Every exercise follows M01 §7: explain briefly, ask permission, check it helped, stop if not.

## 3. Rule table (psychiatrist-approved defaults)

| Focus area | First exercise | Second | Content | Default goal suggestion | Escalate (M00 Route 2) when |
|---|---|---|---|---|---|
| Managing workload | EX-01 Stressor mapping | EX-02 Problem-solving | AU-08 Desk reset | "One task broken into a first step, daily" | Persistent overload + sleep/functioning impact |
| Calming worry | EX-09 Facts / predictions | EX-05 Grounding | AU-01, AU-02 | "Grounding once a day when worry spikes" | Worry persistent, hard to manage, affects daily life |
| Better sleep | Wind-down routine | EX-05 Grounding at night | AU-06 | "Same wake-up time 5 days this week" | Poor sleep most nights for several weeks |
| Energy & recovery | EX-03 Controllability | EX-14 One small activity | AU-07, AU-08 | "A 5-minute walk after lunch, 3×/week" | Drained most days + affecting work or relationships |
| Being kinder to yourself | EX-04 Unhooking | EX-08 Self-kindness | AU-04, AU-05 | "Notice one harsh thought a day and name it" | Persistent hopelessness → also M00 safety check |
| Feeling connected | Supportive listening | EX-07 Values step | — (journal prompt if prefers private) | "Send one message to someone you trust this week" | Isolation + low mood persisting |
| Lifting low mood | EX-14 One small activity | EX-06 Making room | AU-03 | "One small thing for yourself each day" | Persists, worsens or affects functioning |
| Moving more | EX-14 One small activity | — | AU-07 | "10 minutes of movement, 3 days this week" | — |

## 4. Goals and the care plan

**Goal sources:** onboarding (OB-05) · agreed in a Nia call · set by a counsellor · suggested by the rule table.

**Goal shape:** `{title, why, frequency, start, end, source, linked_exercise, linked_content}` — e.g. *"15-minute walk, 3×/week — because your energy dips after lunch — set by Priya (counsellor)."*

**Counsellor updates flow everywhere:**
1. Counsellor opens "Update care plan" in the console and adds/edits a goal, focus area, or exclusion.
2. A new **care-plan version** is saved (`carePlans/{uid}/versions/{n}`) with author and reason.
3. The recommender re-runs: the goal appears on the employee's care plan, matching exercises/content move to the top, conflicting defaults drop.
4. Nia's Memory Bank receives the new goal, so the next call references it naturally (M05 MS-06).
5. The employee sees a gentle note: "Priya added a goal to your plan."

Example: counsellor adds "physical: 15-min walk 3×/week" → goal card appears → AU-07 Mindful walk becomes "One thing for tonight" candidate → check-in asks "Did you get your walk in?" → progress ring updates.

## 5. Guided audio scripts (for Gemini text-to-speech)

Voice: calm, warm, unhurried Indian-English female voice (same as Nia). Pace slow, with pauses marked "…". Each piece opens by saying it's optional to stop at any time. **Scripts need psychiatrist approval before generation.**

**AU-01 · 30-second grounding (EX-05)**
"Let's take about thirty seconds. You don't need to change how you're feeling. … If you're comfortable, notice your feet on the floor … the weight of your body on the chair. … Now look around and notice three things you can see. … Just notice them. … Now listen for one sound, near or far. … That's it. You can come back to what you were doing whenever you're ready."

**AU-02 · Gentle breathing, 1 minute (EX-13)**
"This is a gentle breathing exercise. If it feels uncomfortable at any point, just breathe normally — that's completely fine. … Breathe in slowly through your nose … and let the breath out a little longer than it came in. … No need to breathe deeply. Just slow and easy. … In … and out, a bit longer. … Keep going at your own pace for a few more breaths. … When you're ready, let your breathing return to normal and notice how you feel."

**AU-03 · Making room, 3 minutes (EX-06)**
"Sometimes we try very hard to push a feeling away. For the next few minutes, let's try something different. … Notice what's here right now — maybe frustration, sadness, worry, tiredness, or something without a name. … You don't have to like it. You don't have to fix it. … See if you can notice where you feel it in your body. … Imagine giving it a little more room, the way you'd make space on a bench for someone to sit. … It's okay for this feeling to be here while you also get on with what matters to you today. … Take one more moment. … And when you're ready, gently come back."

**AU-04 · Self-kindness, 3 minutes (EX-08)**
"This one is about how we speak to ourselves when things are hard. … Think of something you've been judging yourself for lately. Just notice it. … Now imagine a friend you care about came to you with the very same situation. … What would you say to them? … Probably something understanding. … See if you can offer yourself a little of that same understanding. Something like: 'This is a hard moment. I'm doing what I can.' … You don't have to believe it fully. Just let it be said. … Take a breath, and come back when you're ready."

**AU-05 · Unhooking a sticky thought, 4 minutes (EX-04)**
"Some thoughts keep showing up and start to feel like facts. Let's look at one together. … Bring to mind a thought that's been bothering you — maybe 'I'm falling behind' or 'I'm not good enough'. … Now say to yourself: 'I'm having the thought that …' and add your thought. … Notice the small bit of space that creates. … The thought may still be there. That's okay. … Ask yourself: when this thought shows up, what does it push me to do? … And what matters to me here, apart from that thought? … You don't need to argue with it. You just don't have to let it make every decision. … When you're ready, come back."

**AU-06 · Wind-down for sleep, 5 minutes**
"This is for the end of your day. Get comfortable, lying down or sitting. … You don't need to try to fall asleep — just let your body settle. … Notice the places where your body is supported. … Let your shoulders drop a little. … Your jaw. … Your hands. … If thoughts about today or tomorrow come up, that's normal. You might picture setting them down on a shelf, to pick up in the morning. … Let your breathing move at its own pace. … Notice the sounds in the room, and the quiet between them. … Stay here as long as you like. Good night."

**AU-07 · Mindful 5-minute walk**
"Take this with you on a short walk — indoors or out. … Start walking at an easy pace. … Notice your feet touching the ground, one step and then the next. … Look around you. Notice colours … shapes … light. … Listen for sounds — traffic, voices, birds, the air. … If your mind goes back to work, that's okay. Just come back to the next step. … Notice the air on your skin. … For the last minute, notice how your body feels now compared to when you started. … That's your five minutes. Well done for taking a break."

**AU-08 · Desk reset, 3 minutes**
"Let's take a short reset without leaving your desk. … Sit back and let your feet rest flat on the floor. … Gently roll your shoulders back a few times. … Turn your head slowly to one side … and then the other. … Stretch your arms up, or out in front of you, whatever feels okay. … Look away from the screen at something far away for a few seconds. … Notice one thing that's going okay today, however small. … Now come back to your work at your own pace."

**Video (later):** short looping nature visuals can accompany AU-01, AU-06 and AU-07 in the content player. Not required for the prototype.

## 6. Gentle gamification
- **Allowed:** progress ring on goals; "days you checked in this week"; a quiet milestone note ("You've tried 5 different exercises"); weekly reflection.
- **Not allowed:** leaderboards; comparing with colleagues; loss framing ("you'll lose your streak"); badges for disclosure; anything visible to the employer at individual level.
- Missing a day is never shown as failure. Streak copy: "You checked in 4 days this week" — not "streak broken".

## 7. Feedback loop
After each exercise or audio: **"Did that help?"** → Helped · A little · Not for me.
- *Helped* → raise weight for that item and its type.
- *Not for me* → hide for 14 days; Nia won't suggest it in calls.
- Three *not for me* in one focus area → suggest a counsellor session (soft Route 2).
Counsellor sees helpfulness history in the console.

## 8. Tool contract

```json
recommend_content(user_id, context="tonight"|"in_call"|"care_plan") ->
  [{ "item_id": "AU-07", "type": "audio", "title": "Mindful 5-minute walk",
     "why": "Your energy dips after lunch, and Priya added a walking goal.",
     "source": "counsellor_goal" }]
```

Firestore: `contentItems/{id}` (title, type, focus_areas, length, script_ref, audio_url), `users/{uid}/recommendations/{date}`, `users/{uid}/goals/{id}`, `carePlans/{uid}/versions/{n}`.
