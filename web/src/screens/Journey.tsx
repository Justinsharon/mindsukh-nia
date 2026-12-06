/** 24–28 · The person's record, working for them: progress, what helps, support level, follow-up, what we keep. */
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../lib/api";
import { Phone, Top, Dock, Ic, A } from "../ui";

const Check = () => <span className="jd"><Ic.check s={13} /></span>;
const hrs = (x?: number | null) => (x == null ? "–" : `${x} h`);

function Ring({ value, max, label, tone = "var(--peach)" }: { value: number; max: number; label: string; tone?: string }) {
  const r = 22, c = 2 * Math.PI * r, f = Math.max(0, Math.min(1, value / max));
  return <svg width="56" height="56" viewBox="0 0 56 56" role="img" aria-label={label}><circle cx="28" cy="28" r={r} fill="#26352D" stroke="rgba(251,246,240,.16)" strokeWidth="5" />
    <circle cx="28" cy="28" r={r} fill="none" stroke={tone} strokeWidth="5" strokeDasharray={`${c * f} ${c}`} strokeLinecap="round" transform="rotate(-90 28 28)" />
    <text x="28" y="32" textAnchor="middle" fill="var(--cream)" style={{ font: "700 11px var(--sans)" }}>{label}</text></svg>;
}

/** 24 · Your progress: 30 days, in their own numbers, never a score. */
export function Progress() {
  const [p, setP] = useState<any>(null); useEffect(() => { api("/api/me/progress").then(setP).catch(() => setP({})); }, []);
  const sl = p?.sleep || {}, st = p?.stress || {};
  const more = sl.now != null && sl.then != null ? Math.round((sl.now - sl.then) * 10) / 10 : null;
  return <Phone bg="ridge"><Top back="/plan" title={<span className="pill">Your progress · 30 days</span>} />
    <div className="scroll tiles">
      <h1 className="serif span" style={{ fontSize: 32, margin: 0 }}>{!p?.enough ? <>A few more check-ins and <em>your trends</em> show here</> : more && more > 0 ? <>Sleeping <em>{more} h more</em></> : st.now != null && st.then != null && st.now < st.then ? <>A little <em>lighter</em> than a month ago</> : <>Your month, <em>honestly</em></>}</h1>
      <div className="glass span" style={{ paddingTop: 6 }}>
        {[["Sleep", sl.now != null ? Math.min(9, sl.now) : 0, 9, sl.now != null ? `${sl.now}h` : "–", `${hrs(sl.then)} at the start → ${hrs(sl.now)} this week`, "#CFE6D4"],
          ["Stress you tapped", st.now != null ? 10 - st.now : 0, 10, st.now != null ? `${st.now}` : "–", st.then != null ? `Weekly average, from ${st.then}` : "Weekly average", "var(--peach)"],
          ["Goal days", p?.goalDays || 0, 30, `${p?.goalDays || 0}`, "Days you did a goal this month", "#FAD9C0"],
          ["Check-ins", p?.checkins || 0, 30, `${p?.checkins || 0}`, `${p?.checkins || 0} of the last 30 days`, "#CFE6D4"]].map(([t, v, m, l, d, tone], i) =>
          <div key={t as string} className="row" style={{ padding: "10px 0", borderTop: i ? "1px solid var(--line)" : undefined }}><Ring value={v as number} max={m as number} label={l as string} tone={tone as string} /><div className="grow"><b>{t}</b><div className="small muted">{d}</div></div></div>)}
      </div>
      {p?.best && <div className="glass row span"><img src={A("hills.webp")} alt="" style={{ width: 84, height: 60, objectFit: "cover", borderRadius: 14 }} /><div className="grow"><div className="eyebrow">What made the difference</div><div className="small" style={{ marginTop: 4 }}>{p.best}</div></div></div>}
      <Link className="btn s span" to="/playbook">See what helps me</Link>
    </div><Dock on="plan" /></Phone>;
}

/** 25 · What helps me: their own playbook, from what they did, plus the rough-week plan made with their counsellor. */
export function Playbook() {
  const [b, setB] = useState<any>(null); useEffect(() => { api("/api/me/playbook").then(setB).catch(() => setB({})); }, []);
  const rw = b?.roughWeek || {};
  return <Phone bg="ridge"><Top back="/plan" title={<span className="pill">What helps me</span>} />
    <div className="scroll tiles">
      <h1 className="serif span" style={{ fontSize: 32, margin: 0 }}>Your own <em>playbook</em></h1>
      <div className="glass span"><div className="eyebrow">What has worked for you</div>
        {(b?.worked || []).map((w: any) => <div key={w.title} className="jrow"><Check /><div><div>{w.title}</div><div className="small muted">{w.why}</div></div></div>)}
        {(b?.skipped || []).map((w: any) => <div key={w.title} className="jrow" style={{ opacity: 0.65 }}><span className="jd" style={{ background: "rgba(251,246,240,.12)", color: "var(--muted)" }}>·</span><div><div>{w.title}</div><div className="small muted">{w.why}</div></div></div>)}
        {b && !b.worked?.length && !b.skipped?.length && <p className="small muted">As you try things and check in, what works for you shows up here.</p>}</div>
      <div className="glass span"><div className="eyebrow">If a rough week comes</div>
        {[["Early signs", rw.signs], ["Your plan", rw.plan], ["Who to call", rw.who]].map(([k, v]) => <div key={k} className="row small" style={{ justifyContent: "space-between", padding: "10px 0", borderTop: k !== "Early signs" ? "1px solid var(--line)" : undefined }}><span className="muted">{k}</span><b style={{ textAlign: "right" }}>{v || "Add with your counsellor"}</b></div>)}
        {b?.by && <div className="small muted" style={{ marginTop: 6 }}>Written with {b.by}</div>}</div>
      <Link className="btn s span" to="/session">Edit with your counsellor</Link>
    </div><Dock on="plan" /></Phone>;
}

/** 26 · Your support, adjusted: stepped care, always the person's choice. */
export function Support() {
  const nav = useNavigate(); const [s, setS] = useState<any>(null); const [done, setDone] = useState("");
  useEffect(() => { api("/api/me/support").then(setS).catch(() => setS({})); }, []);
  const sg = s?.suggestion;
  const answer = async (accept: boolean) => { await api("/api/me/support", { accept }); setDone(accept ? "Done. Your counsellor will see your choice." : "Keeping things as they are."); api("/api/me/support").then(setS); };
  return <Phone bg="ridge"><Top back="/plan" title={<span className="pill">Your support</span>} />
    <div className="scroll tiles">
      <h1 className="serif span" style={{ fontSize: 32, margin: 0 }}>{sg?.kind === "down" ? <>Good weeks. <em>Lighter support?</em></> : sg?.kind === "up" ? <>Let's add <em>a little more</em> support</> : <>Support that <em>fits you</em></>}</h1>
      {sg && <div className="glass span"><div className="row"><div className="av serif" style={{ width: 46, height: 46, fontSize: 18, background: "var(--forest)", color: "var(--peach)", fontStyle: "italic", border: "1px solid rgba(255,255,255,.2)" }}>{(sg.by || "PM").split(" ").map((x: string) => x[0]).join("")}</div><div><div className="serif" style={{ fontSize: 20 }}>{(sg.by || "Your counsellor").split(" ")[0]} suggests</div><div className="small muted">{sg.text}</div></div></div>
        <div className="row small" style={{ justifyContent: "space-between", padding: "10px 0 0", marginTop: 10, borderTop: "1px solid var(--line)" }}><span className="muted">Suggested</span><b>{sg.kind === "down" ? "Sessions every two weeks" : "A review with a psychiatrist"}</b></div>
        <div className="row small" style={{ justifyContent: "space-between", padding: "10px 0 0" }}><span className="muted">Stays the same</span><b>Nia, check-ins, your plan</b></div></div>}
      <div className="glass span"><div className="eyebrow">Your support, step by step</div>
        {(s?.levels || []).map((l: any, i: number) => <div key={l.id} className="jrow"><span className="jd" style={l.on ? { background: "var(--btn)", color: "var(--forest)" } : undefined}>{i + 1}</span><div><div style={{ fontWeight: l.on ? 700 : 400 }}>{l.label}</div><div className="small muted">{l.on ? `You are here${s.sessionsLeft != null ? ` · ${s.sessionsLeft} covered sessions left` : ""}` : i === 0 ? "Always on" : "Only if needed, with your agreement"}</div></div></div>)}</div>
      {done && <div className="glass small span" role="status">{done}</div>}
      {sg ? <div className="row span"><button className="btn p grow" onClick={() => answer(true)}>{sg.kind === "down" ? "Fortnightly" : "Yes, add it"}</button><button className="btn s grow" onClick={() => answer(false)}>{sg.kind === "down" ? "Keep weekly" : "Not now"}</button></div>
        : <button className="btn s span" onClick={() => nav("/match")}>Talk to a counsellor</button>}
      <div className="row small muted span"><Ic.lock />You can step back up anytime, no questions asked.</div>
    </div><Dock on="plan" /></Phone>;
}

/** 27 · After a hard night: the follow-up plan agreed with the counsellor. */
export function FollowUp() {
  const nav = useNavigate(); const [f, setF] = useState<any>(undefined); const [feel, setFeel] = useState("");
  useEffect(() => { api("/api/me/followup").then((r) => setF(r.followup)).catch(() => setF(null)); }, []);
  const answer = async (v: string) => { setFeel(v); await api(`/api/me/followup/${f.id}`, { feel: v }); };
  const icon: Record<string, JSX.Element> = { h24: <Ic.chat s={13} />, call: <Ic.phone s={13} />, d7: <Ic.check s={13} /> };
  const who = (f?.counsellor || "Your counsellor").split(" ")[0];
  return <Phone bg="sky"><Top title={<span className="pill">Checking in</span>} right={<button className="icb" aria-label="Close" onClick={() => nav("/home")}><Ic.x /></button>} />
    <div className="scroll">
      <h1 className="serif" style={{ fontSize: 32, margin: 0 }}>Thinking of you <em>today.</em></h1>
      {f === null && <div className="glass">Nothing to follow up right now.</div>}
      {f && <>
        <div className="bub nia" style={{ maxWidth: "100%" }}><span className="w">NIA</span>{who} and I wanted to see how today is going. How are you feeling compared to last time?</div>
        <div className="glass"><div className="eyebrow">Compared to last time</div><div className="row" style={{ marginTop: 10, gap: 6 }}>{["better", "same", "worse"].map((v) => <button key={v} className={"chip grow" + ((feel || f.answer) === v ? " on" : "")} aria-pressed={(feel || f.answer) === v} onClick={() => answer(v)}>{v[0].toUpperCase() + v.slice(1)}</button>)}</div>
          {(feel || f.answer) === "worse" && <p className="small" role="status" style={{ marginTop: 10 }}>Thank you for telling us. {who} has been asked to reach you today. You can also talk to Nia right now.</p>}</div>
        <div className="glass"><div className="eyebrow">What happens next · agreed with {who}</div>
          {f.steps.map((s: any) => <div key={s.id} className="jrow"><span className="jd" style={s.status === "done" ? { background: "rgba(143,179,154,.35)" } : undefined}>{s.status === "done" ? <Ic.check s={13} /> : icon[s.id]}</span><div><div style={{ fontWeight: s.status === "due" || s.status === "overdue" ? 700 : 400 }}>{s.id === "call" ? `${who} calls you` : s.id === "d7" ? `You and ${who} look at your plan` : "A quick check-in"}</div><div className="small muted">{s.status === "done" ? "Done" : s.dueLabel}</div></div></div>)}</div>
      </>}
    </div>
    <div className="foot"><div className="row"><Link className="btn p grow" to="/call">Talk to Nia</Link><Link className="btn s grow" to="/call?ask=person">Talk to a person</Link></div>
      <div className="center small muted">In crisis? Tele-MANAS 14416 · Emergency 112</div></div></Phone>;
}

/** 28 · What MindSukh keeps: who sees what, and the controls to change it. */
export function Record() {
  const [r, setR] = useState<any>(null); const [msg, setMsg] = useState("");
  const load = () => api("/api/me/record").then(setR); useEffect(() => { load(); }, []);
  const exportData = async () => { const d = await api("/api/me/export"); const url = URL.createObjectURL(new Blob([JSON.stringify(d, null, 2)], { type: "application/json" })); const a = document.createElement("a"); a.href = url; a.download = "mindsukh-my-data.json"; a.click(); };
  const wipe = async () => { if (!confirm("Delete everything? Conversations, check-ins, what Nia remembers and your follow-ups are removed. This can't be undone.")) return; const d = await api("/api/me/forget", { all: true }); setMsg(`Deleted ${d.deleted} items.`); load(); };
  const Row = ({ l, v, onClick, red }: { l: string; v?: any; onClick?: () => void; red?: boolean }) => <button className="row jli" onClick={onClick} disabled={!onClick}><span className="grow" style={red ? { color: "#F6B3A6" } : undefined}>{l}</span><span className="small muted">{v}</span></button>;
  return <Phone bg="ridge"><Top title={<span className="pill">What MindSukh keeps</span>} />
    <div className="scroll tiles">
      <h1 className="serif span" style={{ fontSize: 30, margin: 0 }}>Yours to see, <em>fix or delete.</em></h1>
      <div className="glass" style={{ paddingTop: 4 }}>
        <Row l="What Nia remembers" v={r ? (r.remember ? (r.recap.join(", ") || "Nothing yet") : "Off") : "…"} />
        <Row l="Calls and chats with Nia" v={r?.conversations ?? "…"} />
        <Row l="Check-ins" v={r ? `${r.checkins} days` : "…"} />
        <Row l="Counsellor notes" v={r ? `${r.notes} · ask for a copy` : "…"} />
        <Row l="Voice research (optional)" v={r ? (r.voiceResearch ? "On" : "Off") : "…"} /></div>
      <div className="glass" style={{ paddingTop: 4 }}>
        <Row l="You" v="Everything" /><Row l="Your counsellor" v="Notes, check-ins, safety" /><Row l={r?.company ? String(r.company) : "Your employer"} v="Totals for 10+ people only" /></div>
      <div className="glass span" style={{ paddingTop: 4 }}><Row l="Change what Nia remembers" v="Profile ›" onClick={() => (location.href = "/me")} /><Row l="Download my data" v="›" onClick={exportData} /><Row l="Delete everything" v="›" onClick={wipe} red />{msg && <div className="small" role="status" style={{ paddingTop: 8 }}>{msg}</div>}</div>
      <div className="row small muted span"><Ic.lock />Your employer never sees your name, your conversations or anything Nia notices.</div>
    </div><Dock on="me" /></Phone>;
}

/** Two-weekly PHQ-9 + GAD-7: one question per screen, tap only. The person never sees a score. */
export function Measures() {
  const nav = useNavigate(); const [q, setQ] = useState<any>(null); const [i, setI] = useState(-1); const [ans, setAns] = useState<number[]>([]); const [busy, setBusy] = useState(false);
  useEffect(() => { api("/api/me/measures").then(setQ).catch(() => setQ({ due: false })); }, []);
  const items = q ? [...q.questions.phq9, ...q.questions.gad7] : []; const N = items.length;
  const pick = async (v: number) => {
    const next = [...ans.slice(0, i), v]; setAns(next);
    if (i + 1 < N) { setI(i + 1); return; }
    setBusy(true);
    try { const r = await api("/api/me/measures", { phq9: next.slice(0, 9), gad7: next.slice(9), language: q.language });
      if (r.route === "crisis" && r.alertId) nav(`/call?resume=${encodeURIComponent(r.alertId)}`); else setI(N); }
    finally { setBusy(false); } };
  const it = items[i];
  return <Phone bg="sky">
    <div className="top"><button className="icb" aria-label="Back" onClick={() => (i > 0 && i < N ? setI(i - 1) : nav("/home"))}><Ic.back /></button>
      <div className="grow center">{i >= 0 && i < N && <span className="pill">{i + 1} of {N}</span>}</div><span style={{ width: 48 }} /></div>
    <div className="mid">
      {i < 0 && <div className="glass center"><h1 className="q">How have the last <em>two weeks</em> been?</h1><p className="muted">16 quick taps, about 2 minutes. Your answers go to your counsellor so they can see how things are changing. Your employer never sees them.</p></div>}
      {it && <div className="glass"><div className="small muted center" style={{ fontWeight: 600 }}>{q.questions.stem}</div>{q.questions.stemAlt && <div className="small muted center">{q.questions.stemAlt}</div>}
        <h1 className="q center" style={{ marginTop: 10, fontSize: 25 }}>{it.text}</h1>{it.alt && <p className="center muted" style={{ margin: "6px 0 0" }}>{it.alt}</p>}
        <div style={{ display: "flex", flexDirection: "column", gap: 10, marginTop: 18 }}>{q.questions.options.map((o: string, k: number) => <button key={o} className={"chip" + (ans[i] === k ? " on" : "")} disabled={busy} onClick={() => pick(k)}>{o}{q.questions.optionsAlt?.[k] ? <span className="small" style={{ opacity: 0.75 }}>&nbsp;· {q.questions.optionsAlt[k]}</span> : null}</button>)}</div></div>}
      {i === N && N > 0 && <div className="glass center"><h1 className="q">Thank you. <em>That's done.</em></h1><p className="muted">Your answers are with your counsellor. If anything you said needs a person, they'll reach out today.</p></div>}
      {q && !q.due && i < 0 && <div className="glass small center">Nothing due right now. This comes round every two weeks.</div>}
    </div>
    <div className="foot">{i < 0 && q?.due && <><button className="btn p" onClick={() => setI(0)}>Start</button><button className="link center" onClick={async () => { await api("/api/me/measures/snooze", {}); nav("/home"); }}>Remind me in 3 days</button></>}
      {i === N && <Link className="btn p" to="/home">Back to home</Link>}
      <div className="center small muted">In crisis? Tele-MANAS 14416 · Emergency 112</div></div>
  </Phone>;
}

/** My exercises: thought records, small planned activities and parked worries from conversations with Nia. */
export function Exercises() {
  const [d, setD] = useState<any>(null); const load = () => api("/api/me/cbt").then(setD); useEffect(() => { load(); }, []);
  const items = (d?.items || []) as any[];
  const acts = items.filter((x) => x.kind === "activity"), thoughts = items.filter((x) => x.kind === "thought"), worries = items.filter((x) => x.kind === "worry" && x.parked);
  return <Phone bg="ridge"><Top back="/plan" title={<span className="pill">My exercises</span>} />
    <div className="scroll tiles">
      <h1 className="serif span" style={{ fontSize: 32, margin: 0 }}>Small things, <em>done with Nia</em></h1>
      <div className="glass span"><div className="eyebrow">Planned activities</div>
        {acts.map((a) => <div key={a.id} className="jrow"><span className="jd">{a.done ? <Ic.check s={13} /> : "·"}</span><div className="grow"><div>{a.activity}</div><div className="small muted">{a.done == null ? a.when : a.done ? `Done${a.felt ? ` · ${a.felt}` : ""}` : "Didn't happen, and that's fine"}</div>
          {a.done == null && <div className="row" style={{ gap: 6, marginTop: 8 }}><button className="pill" onClick={async () => { await api(`/api/me/cbt/${a.id}`, { done: true, felt: "" }); load(); }}>Did it ✓</button><button className="pill" onClick={async () => { await api(`/api/me/cbt/${a.id}`, { done: false }); load(); }}>Not this time</button></div>}</div></div>)}
        {d && !acts.length && <p className="small muted">When energy is low, Nia can help you plan one small thing you'd usually enjoy.</p>}</div>
      <div className="glass"><div className="eyebrow">Thought records</div>
        {thoughts.map((t) => <div key={t.id} className="jrow"><span className="jd">{t.after != null && t.before > t.after ? "↓" : "·"}</span><div><div>“{t.thought}”</div><div className="small muted">{t.balanced ? `Kinder thought: ${t.balanced}` : t.situation}{t.after != null ? ` · ${t.feeling} ${t.before} → ${t.after}` : ""}</div></div></div>)}
        {d && !thoughts.length && <p className="small muted">When a harsh thought keeps coming back, Nia can walk through it with you, step by step.</p>}</div>
      <div className="glass"><div className="eyebrow">Worry time{d?.worryTime ? ` · daily at ${d.worryTime}` : ""}</div>
        {worries.map((w) => <div key={w.id} className="jrow"><span className="jd">·</span><div className="grow">{w.worry}</div><button className="pill" onClick={async () => { await api(`/api/me/cbt/${w.id}`, { resolved: true }); load(); }}>Let go</button></div>)}
        {d && !worries.length && <p className="small muted">{d?.worryTime ? "No worries parked. Nice." : "Nia can set a daily 15-minute worry slot and park worries there for you."}</p>}</div>
      <Link className="btn s span" to="/call"><Ic.mic />Do one with Nia</Link>
    </div><Dock on="plan" /></Phone>;
}
