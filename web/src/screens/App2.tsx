import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, config, logout, me, type Me } from "../lib/api";
import { Phone, Orb, Top, Dock, Ic, A, MOODS, COVERS } from "../ui";
import { SCRIPTS, SCRIPTS_HI } from "../content";
import { useNia } from "../lib/live";
import { EXTERNAL, ext } from "../library";

/** Shown when someone left a crisis or medical conversation in the last 24 h that nobody has closed. */
export function ComeBack() {
  const nav = useNavigate(); const [sp] = useState(() => new URLSearchParams(location.search));
  const id = sp.get("id") || ""; const who = sp.get("c") || "";
  return <Phone bg="safe"><div className="top"><span className="serif" style={{ fontSize: 20 }}>MindSukh</span></div>
    <div className="safe-card" style={{ margin: 12, flex: 1 }}><div className="eb">Welcome back</div>
      <h1>{who ? `${who.split(" ")[0]} is still here for you.` : "Our care team is still here for you."}</h1>
      <p>You left the conversation earlier. Nia and our counsellor are ready to pick up where you left off. Nothing you said needs repeating.</p>
      <button className="btn pine" style={{ marginTop: "auto" }} onClick={() => nav(`/call?resume=${encodeURIComponent(id)}`)}><Ic.mic />Talk now</button>
      <button className="link" style={{ color: "var(--forest)" }} onClick={() => { sessionStorage.setItem("ms_comeback_skip", id); nav("/home"); }}>Not right now</button></div></Phone>;
}

export function Home() {
  const nav = useNavigate(); const [u, setU] = useState<Me | null>(null); const [rec, setRec] = useState<any>(null); const [nudge, setNudge] = useState<any>(null); const [fu, setFu] = useState<any>(null); const [tw, setTw] = useState<any>(null);
  useEffect(() => { api("/api/me/followup").then((r) => setFu(r.followup)).catch(() => {}); api("/api/me/twoweek").then(setTw).catch(() => {}); }, []);
  const twN = tw?.items?.length || 0;
  useEffect(() => { api("/api/me/open-crisis").then((r: any) => { if (r.alertId && sessionStorage.getItem("ms_comeback_skip") !== r.alertId) nav(`/comeback?id=${encodeURIComponent(r.alertId)}&c=${encodeURIComponent(r.counsellor || "")}`); }).catch(() => {}); }, []); // eslint-disable-line
  useEffect(() => { me().then(setU); api("/api/recommend").then(setRec).catch(() => {}); api("/api/nudges").then((r) => setNudge(r.nudge)).catch(() => {}); }, []);
  const hour = new Date().getHours(); const greet = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
  const top = rec?.items?.[0];
  return <Phone bg="sky">
    <Top title="" right={<Link to="/me" className="icb" aria-label="Your profile" style={{ fontFamily: "var(--serif)", fontSize: 18 }}>{u?.name?.[0] || "·"}</Link>} />
    <div style={{ padding: "0 22px 10px" }}><div className="eyebrow">{greet}{u ? `, ${u.name}` : ""}</div><h1 className="serif" style={{ fontSize: 32, lineHeight: 1.08, margin: "6px 0 0" }}>How are you <em>really</em> feeling?</h1></div>
    <div className="scroll tiles">
      {fu && <Link className="glass row span" to="/followup" style={{ textDecoration: "none", borderColor: "rgba(244,196,161,.45)" }}><Orb size={52} state="speaking" /><div className="grow"><div className="eyebrow">Checking in</div><b>How are you today?</b><div className="small muted">{(fu.counsellor || "Your counsellor").split(" ")[0]} and Nia wanted to see how you're doing</div></div><Ic.send /></Link>}
      {nudge && nudge.kind !== "care" && <div className="glass row span" role="status"><div className="grow small">{nudge.text}</div><button className="pill" onClick={() => { setNudge(null); api("/api/nudges/dismiss", {}).catch(() => {}); }}>Not now</button></div>}
      {nudge?.kind === "care" ? <div className="glass row span" role="status"><Link to={nudge.cta || "/call"} aria-label="Talk to Nia"><Orb size={70} state="speaking" /></Link>
        <div className="grow"><div className="serif" style={{ fontSize: 20 }}>{nudge.cta === "/match" ? <>Someone can see you <em>sooner</em></> : <>Want to talk it <em>through?</em></>}</div><div className="small muted">{nudge.text}</div>
          <div className="row" style={{ marginTop: 8 }}><Link className="btn p grow" style={{ minHeight: 48 }} to={nudge.cta || "/call"}>{nudge.cta === "/match" ? "Pick a time" : <><Ic.mic />Talk</>}</Link><button className="btn s grow" style={{ minHeight: 48 }} onClick={() => { setNudge(null); api("/api/nudges/dismiss", {}).catch(() => {}); }}>Later</button></div>
          <details className="small muted" style={{ marginTop: 8 }}><summary style={{ cursor: "pointer" }}>Why am I seeing this?</summary>{nudge.why}</details></div></div>
      : <div className="glass row span"><Link to="/call" aria-label="Talk to Nia"><Orb size={70} state="speaking" /></Link>
        <div className="grow"><div className="serif" style={{ fontSize: 20 }}>Talk it through with <em>Nia</em></div><div className="small muted">Hindi &amp; English · private</div>
          <div className="row" style={{ marginTop: 8 }}><Link className="btn p grow" style={{ minHeight: 48 }} to="/call"><Ic.mic />Talk</Link><Link className="btn s grow" style={{ minHeight: 48 }} to="/chat"><Ic.chat />Chat</Link></div></div></div>}
      <Link className="glass row" to="/checkin" style={{ textDecoration: "none" }}><img src={A("pb_okay.webp")} alt="" style={{ width: 56 }} /><div className="grow"><b>{twN ? "Today's check-in" : "Today's 2-minute check-in"}</b><div className="small muted">{twN ? `Plus ${twN} two-week question${twN > 1 ? "s" : ""} · about ${Math.max(10, twN * 6)} seconds more` : "Mood, stress, sleep, your goal and one question"}</div></div>{twN > 0 && <span className="pill">+{twN}</span>}</Link>
      {top && <Link className="glass row" to={`/play/${top.id}`} style={{ textDecoration: "none" }}><img src={A(COVERS[top.cover])} alt="" style={{ width: 52, height: 52, borderRadius: 14 }} /><div className="grow"><div className="eyebrow">One thing for tonight</div><b>{top.title}</b> <span className="muted">· {top.mins} min</span><div className="small muted">{top.why}</div></div></Link>}
      <Link className="glass row" to="/week" style={{ textDecoration: "none" }}><div className="grow"><b>Your week</b><div className="small muted">See how this week has felt</div></div><Ic.send /></Link>
      <Link className="glass row" to="/progress" style={{ textDecoration: "none" }}><div className="grow"><b>Your progress</b><div className="small muted">30 days, in your own check-ins</div></div><Ic.send /></Link>
    </div>
    <Dock on="home" />
  </Phone>;
}

export function Chat() {
  const [lines, setLines] = useState<{ role: string; text: string }[]>([{ role: "nia", text: "Hi. How's today been?" }]);
  const [t, setT] = useState(""); const [sid, setSid] = useState<string>(); const [busy, setBusy] = useState(false); const [route, setRoute] = useState("support"); const [alertId, setAlertId] = useState("");
  const ref = useRef<HTMLDivElement>(null); useEffect(() => { ref.current?.scrollTo({ top: 1e6 }); }, [lines]);
  const send = async (text: string) => { setLines((l) => [...l, { role: "user", text }]); setBusy(true);
    try { const r = await api("/api/chat", { text, session_id: sid, turn: lines.filter((l) => l.role === "user").length + 1 }); setSid(r.session_id); setRoute(r.route); if (r.alertId) setAlertId(r.alertId); setLines((l) => [...l, { role: "nia", text: r.reply }]); } catch (e: any) { setLines((l) => [...l, { role: "nia", text: "Sorry, I couldn't reply just now. " + e.message }]); } setBusy(false); };
  return <Phone bg="sky">
    <Top back="/home" title={<span className="pill"><img src={A("orb_idle.webp")} alt="" style={{ width: 22 }} />Nia</span>} right={<Link className="icb" to="/call" aria-label="Switch to voice"><Ic.mic /></Link>} />
    {route === "medical" && <div style={{ padding: "0 14px" }}><a className="call112" href="tel:112"><Ic.alert s={24} /><span><b style={{ display: "block" }}>Call 112 now</b>Ambulance and emergency services</span></a></div>}
    {route === "crisis" && <div style={{ padding: "0 14px" }}><div className="safe-card"><b>A counsellor is being asked to join. Nia is staying with you.</b><span className="small">You don't need to call anyone.{alertId ? " To talk by voice when they join, switch to a call." : ""}</span>{alertId && <Link className="btn pine" to={`/call?resume=${encodeURIComponent(alertId)}`}><Ic.mic />Switch to a voice call</Link>}</div></div>}
    <div ref={ref} className="scroll" aria-live="polite">{lines.map((l, i) => <div key={i} className={"bub " + l.role}><span className="w">{l.role === "nia" ? "NIA" : "YOU"}</span>{l.text}</div>)}{busy && <div className="bub nia">…</div>}</div>
    <form className="foot" onSubmit={(e) => { e.preventDefault(); if (t.trim() && !busy) { send(t.trim()); setT(""); } }}>
      <div className="row"><input className="field" aria-label="Message Nia" placeholder="Message Nia…" value={t} onChange={(e) => setT(e.target.value)} /><button className="icb" aria-label="Send" style={{ background: "var(--btn)", color: "var(--forest)" }}><Ic.send /></button></div>
      {route !== "crisis" && <div className="center small muted">In crisis? Tele-MANAS 14416 · Emergency 112</div>}</form>
  </Phone>;
}

const SLEEP = [["under5", "Under 5"], ["5-6", "5–6"], ["6-7", "6–7"], ["7-8", "7–8"], ["8plus", "8+"]];
const SLEEP_LABEL: Record<string, string> = { under5: "Under 5 h", "5-6": "5–6 h", "6-7": "6–7 h", "7-8": "7–8 h", "8plus": "8+ h" };

/** 11–17 · Daily check-in: one question at a time, by tap or by voice (same screens, spoken). */
export function Checkin() {
  const nav = useNavigate(); const [step, setStep] = useState(0); const [d, setD] = useState<any>({ stress: 5 }); const [wk, setWk] = useState<any>(null);
  const [voice, setVoice] = useState(false); const [goal, setGoal] = useState("your goal");
  const n = useNia("checkin");
  const set = (k: string, v: any, next = true) => { setD((x: any) => ({ ...x, [k]: v })); if (next) setStep((s) => Math.min(6, s + 1)); };
  const [name, setName] = useState("");
  // Two-week check: on its days the question-of-the-day step becomes these questions, one at a time, by tap or voice
  const [tw, setTw] = useState<any>(null); const [ti, setTi] = useState(0); const [twAns, setTwAns] = useState<Record<string, number>>({});
  const [paused, setPaused] = useState<any>(null); const [more, setMore] = useState(false); const [twBusy, setTwBusy] = useState(false);
  const twItems: any[] = tw?.items || []; const has2w = twItems.length > 0;
  useEffect(() => { api("/api/checkins").then((r) => setGoal(r.myGoal)).catch(() => {}); me().then((u) => setName(u?.name || "")).catch(() => {}); api("/api/me/twoweek").then(setTw).catch(() => {}); }, []);
  const twNext = (items: any[], ans: Record<string, number>) => { const k = items.findIndex((x) => ans[x.id] === undefined); if (k < 0) setStep(6); else setTi(k); };
  const addNext = (next: any[]) => { if (!next?.length) return twItems; const items = [...twItems, ...next.filter((x) => !twItems.some((y) => y.id === x.id))]; setTw((t: any) => ({ ...t, items })); return items; };
  const twTap = async (id: string, v: number) => {
    setTwBusy(true);
    try { const r = await api("/api/me/twoweek", { item: id, value: v, via: "tap" }); const ans = { ...twAns, [id]: v }; setTwAns(ans); setMore(!r.done);
      if (r.paused) { setPaused(r); if (r.route === "crisis" && r.alertId) nav(`/call?resume=${encodeURIComponent(r.alertId)}`); return; }
      twNext(addNext(r.next), ans);
    } catch { twNext(twItems, { ...twAns, [id]: v }); } finally { setTwBusy(false); } };
  const twSkip = () => { const k = ti + 1; if (k < twItems.length) setTi(k); else setStep(6); };
  // voice: Nia saves each answer with log_measure; the screen follows, and every heard answer can be changed by tap
  useEffect(() => {
    const last = [...n.tools].reverse().find((t) => t.name === "log_measure" && t.result);
    if (!last || !last.result.saved) return;
    const vmap: Record<string, number> = { not_at_all: 0, several_days: 1, more_than_half: 2, nearly_every_day: 3 };
    const id = last.args?.item; const v = vmap[last.args?.answer]; if (id === undefined || v === undefined) return;
    const ans = { ...twAns, [id]: v }; setTwAns(ans); setMore(!last.result.done);
    const next = (last.result.next || []).map((s: string) => { const [i, ...rest] = s.split(": "); const [text, alt] = rest.join(": ").split(" / "); return { id: i, text, alt: alt || "" }; });
    const items = addNext(next);
    if (last.result.paused) { setPaused({ route: last.result.route, alertId: last.result.alert_id }); return; }
    setStep(5); twNext(items, ans);
  }, [n.tools.length]); // eslint-disable-line
  useEffect(() => { if (step === 6) { if (voice) n.stop(); api("/api/checkin", d).then(() => api("/api/checkins")).then(setWk).catch(() => {}); } }, [step]); // eslint-disable-line
  // voice mode: Nia logs each answer as she hears it; the screen follows
  useEffect(() => {
    if (n.tools[n.tools.length - 1]?.name !== "log_checkin") return;   // two-week answers are handled above
    const last = [...n.tools].reverse().find((t) => t.name === "log_checkin" && t.args);
    if (!last) return; const a = last.args;
    setD((x: any) => ({ ...x, ...(a.mood ? { mood: a.mood } : {}), ...(a.stress ? { stress: Number(a.stress) } : {}), ...(a.sleep ? { sleep: a.sleep } : {}), ...(a.goal_done ? { goalDone: a.goal_done } : {}), ...(a.answer ? { questionId: a.question_id || "OB-10", answer: a.answer } : {}) }));
    setStep(a.answer ? 6 : a.goal_done ? 5 : a.sleep ? 4 : a.stress ? 3 : a.mood ? 2 : 1);
  }, [n.tools.length]); // eslint-disable-line
  useEffect(() => { if (voice && n.status === "ended" && step < 6 && !paused) setStep(6); }, [n.status]); // eslint-disable-line
  const startVoice = () => { setVoice(true); setStep(1); n.start(); };
  const toTap = () => { setVoice(false); n.stop(); };
  const nDots = has2w ? 4 + twItems.length : 5; const curDot = step === 5 && has2w ? 5 + ti : step;
  const dots = <div className={"dots" + (nDots > 6 ? " many" : "")} role="img" aria-label={`Step ${Math.min(curDot, nDots)} of ${nDots}`}>{Array.from({ length: nDots }, (_, k) => k + 1).map((i) => <i key={i} className={i < curDot ? "on" : i === curDot ? "cur" : ""} />)}</div>;
  const back = () => { if (step === 5 && has2w && ti > 0) setTi(ti - 1); else if (step && step < 6) setStep(step - 1); else nav("/home"); };
  const top = <div className="top"><button className="icb" aria-label="Back" onClick={back}><Ic.back /></button>{dots}{step > 0 && step < 6 ? <button className="icb" aria-label={voice ? "Tap instead" : "Talk instead"} onClick={voice ? toTap : startVoice} style={voice ? { background: "var(--btn)", color: "var(--forest)" } : undefined}><Ic.mic /></button> : <span style={{ width: 48 }} />}</div>;
  const thumb = d.stress <= 3 ? "pb_calm.webp" : d.stress <= 6 ? "pb_mid.webp" : "pb_stress.webp";
  const niaLine = [...n.lines].reverse().find((l) => l.role === "nia")?.text;
  const youLine = n.lines[n.lines.length - 1]?.role === "user" ? n.lines[n.lines.length - 1].text : "";
  const heard = [d.mood && step > 1 && ["Mood", MOODS.find((m) => m.id === d.mood)?.label || d.mood, 1], step > 2 && ["Stress", d.stress, 2], d.sleep && step > 3 && ["Sleep", SLEEP_LABEL[d.sleep] || d.sleep, 3], d.goalDone && step > 4 && ["Goal", d.goalDone === "yes" ? "did it" : "not today", 4]].filter(Boolean) as [string, any, number][];
  const lastHeardRaw = [...n.tools].reverse().find((t) => t.name === "log_measure" && t.result?.saved);
  const lastHeard = lastHeardRaw && twAns[lastHeardRaw.args?.item] !== undefined ? { id: lastHeardRaw.args.item, label: (tw?.options || [])[twAns[lastHeardRaw.args.item]] || "" } : null;
  const voiceBar = voice && step > 0 && step < 6 &&<div style={{ display: "flex", flexDirection: "column", gap: 8, padding: "0 14px" }}>
    {niaLine && <div className="bub nia" style={{ maxWidth: "100%" }}><span className="w">NIA</span>{niaLine}</div>}
    <div className="bub user" style={{ maxWidth: "100%", alignSelf: "stretch" }}><span className="w">YOU · {n.status === "speaking" ? "NIA IS TALKING" : "LISTENING"}</span>{youLine ? `“${youLine}”` : "…"}</div>
    {heard.length > 0 && step < 5 && <div className="row wrap" style={{ gap: 6 }}><span className="small muted">Heard</span>{heard.map(([k, v, s2]) => <button key={k} className="pill" onClick={() => { toTap(); setStep(s2); }}>{k}: {v} ✎</button>)}</div>}
    {step === 5 && has2w && lastHeard && <div className="row wrap" style={{ gap: 6 }}><span className="small muted">Heard</span><button className="pill" onClick={() => { toTap(); setTi(twItems.findIndex((x) => x.id === lastHeard.id)); }}>{lastHeard.label} ✎ change</button></div>}
    {n.status === "mic_blocked" && <div className="err">Microphone blocked. Tap your answers instead.</div>}
  </div>;
  const body = [
    <div key={0} className="mid center"><Orb size={170} state="speaking" /><div className="glass"><h1 className="q">Hi{name ? ` ${name}` : ""}, <em>30 seconds</em> for today?</h1><p className="muted">{has2w ? `Mood, stress, sleep, your goal and ${twItems.length} two-week question${twItems.length > 1 ? "s" : ""}. Skip anything.` : "Mood, stress, sleep, your goal and one question. Skip anything."}</p>
      <div className="row" role="group" aria-label="How to check in" style={{ justifyContent: "center", marginTop: 12, gap: 0, background: "rgba(30,42,36,.5)", borderRadius: 99, padding: 4, border: "1px solid var(--line)", width: "fit-content", marginLeft: "auto", marginRight: "auto" }}>
        <button className={"chip" + (!voice ? " on" : "")} style={{ minHeight: 44, border: "none", padding: "0 18px" }} aria-pressed={!voice} onClick={() => setVoice(false)}><Ic.chat />&nbsp;Tap</button>
        <button className={"chip" + (voice ? " on" : "")} style={{ minHeight: 44, border: "none", padding: "0 18px", background: voice ? undefined : "transparent" }} aria-pressed={voice} onClick={() => setVoice(true)}><Ic.mic />&nbsp;Talk instead</button></div></div></div>,
    <div key={1} className="mid"><div className="glass"><h1 className="q center">How's today <em>been?</em></h1><p className="muted center">Mood today · tap one</p><div className="moods">{MOODS.map((m) => <button key={m.id} className="mood" aria-pressed={d.mood === m.id} onClick={() => set("mood", m.id)}><img src={A(m.img)} alt="" />{m.label}</button>)}</div><p className="small muted center">Picking one moves you on. You can change it later.</p></div></div>,
    <div key={2} className="mid"><div className="glass"><h1 className="q center">How stressed do you feel <em>right now?</em></h1><p className="muted center" style={{ margin: "4px 0 0" }}>Just slide it.</p><div className="center" style={{ margin: "10px 0 8px" }}><div className="eyebrow">Stress right now</div><div className="serif" style={{ fontSize: 72 }}>{d.stress}</div></div>
      <div className="sld"><img src={A(thumb)} alt="" style={{ left: `calc(38px + (100% - 76px) * ${(d.stress - 1) / 9})` }} /><input type="range" min={1} max={10} value={d.stress} onChange={(e) => set("stress", Number(e.target.value), false)} aria-label="Stress right now, from 1 calm to 10 very stressed" /></div>
      <div className="row" style={{ justifyContent: "space-between", marginTop: 10, fontWeight: 600 }}><span>Calm</span><span>Very stressed</span></div></div></div>,
    <div key={3} className="mid"><div className="glass"><h1 className="q center">How did you <em>sleep?</em></h1><p className="muted center">Sleep last night · tap one</p><div style={{ display: "grid", gridTemplateColumns: "repeat(5,1fr)", gap: 6, marginTop: 18 }}>{SLEEP.map(([k, l]) => <button key={k} className={"chip" + (d.sleep === k ? " on" : "")} style={{ fontSize: 13, padding: 0 }} onClick={() => set("sleep", k)}>{l}</button>)}</div><p className="small muted center">Hours a night. Picking one moves you on.</p></div></div>,
    <div key={4} className="mid"><div className="glass center"><div className="eyebrow">Your goal</div><h1 className="q" style={{ marginTop: 8 }}><em>{goal}</em></h1><p className="muted">Did you manage it last night?</p><div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10, marginTop: 14 }}><button className={"chip" + (d.goalDone === "yes" ? " on" : "")} onClick={() => set("goalDone", "yes")}>Did it ✓</button><button className={"chip" + (d.goalDone === "no" ? " on" : "")} onClick={() => set("goalDone", "no")}>Not today</button></div><p className="muted small">Not today is fine. No streaks to lose.</p></div></div>,
    <div key={5} className="mid">{has2w ? (paused ? <div className="glass"><div className="center"><Orb size={96} state="speaking" /></div><h1 className="q center" style={{ marginTop: 8 }}>Thank you for <em>telling me.</em></h1>
      <p className="muted center">I've stopped the questions for today. {paused.route === "crisis" ? "Someone from the care team is joining now." : "Your counsellor has been told and would like to talk with you."}</p>
      <div className="small" style={{ marginTop: 12, padding: 12, borderRadius: 18, background: "rgba(251,246,240,.08)", border: "1px solid rgba(255,255,255,.22)" }}><b>Only your counsellor and the care team see this.</b> Nothing goes to your employer.</div></div>
      : twItems[ti] && <div className="glass"><div className="eyebrow center">Two-week check · {tw?.part === "rest" ? `day ${tw.dayOf} of 3 · ` : ""}{ti + 1} of {twItems.length}</div>
      <p className="small muted center" style={{ margin: "8px 0 0" }}>{tw.stem}{tw.stemAlt ? <><br />{tw.stemAlt}</> : null}</p>
      <h1 className="q center" style={{ marginTop: 8, fontSize: 26 }}>{twItems[ti].text}?</h1>{twItems[ti].alt && <p className="center muted" style={{ margin: "4px 0 0" }}>{twItems[ti].alt}</p>}
      <div role="radiogroup" aria-label="How often" style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 16 }}>{(tw.options || []).map((o: string, k: number) => <button key={o} role="radio" aria-checked={twAns[twItems[ti].id] === k} className={"chip" + (twAns[twItems[ti].id] === k ? " on" : "")} disabled={twBusy} onClick={() => twTap(twItems[ti].id, k)}>{o}{tw.optionsAlt?.[k] ? <span className="small" style={{ opacity: 0.75 }}>&nbsp;· {tw.optionsAlt[k]}</span> : null}</button>)}</div>
      <div className="center"><button className="link" onClick={twSkip}>Skip</button></div></div>)
      : <div className="glass"><div className="eyebrow center">Question of the day · 4 of 7</div><h1 className="q center" style={{ marginTop: 8 }}>Do you get to <em>step away</em> during the workday?</h1><div style={{ display: "flex", flexDirection: "column", gap: 10, marginTop: 18 }}>{["Most days", "Sometimes", "Rarely"].map((a) => <button key={a} className="chip" onClick={() => setD((x: any) => { const y = { ...x, questionId: "OB-10", answer: a }; setStep(6); return y; })}>{a}</button>)}</div><div className="center"><button className="link" onClick={() => setStep(6)}>Skip</button></div></div>}</div>,
    <div key={6} className="mid"><div className="glass center"><Orb size={110} state="speaking" /><h1 className="q">Thank you. <em>That's today done.</em></h1><p className="small muted" style={{ margin: "6px 0 0" }}>Check-in saved{wk?.profilePct ? ` · Profile now ${wk.profilePct}% complete` : ""}</p>
      {has2w && Object.keys(twAns).length > 0 && !paused && more && <div className="small" style={{ marginTop: 12, padding: 12, borderRadius: 18, background: "rgba(251,246,240,.08)", border: "1px solid rgba(255,255,255,.22)" }}>Nia will add a few more questions to your next check-ins, about 40 seconds each.</div>}
      <div className="eyebrow" style={{ marginTop: 16 }}>This week</div>
      <div className="wk7" style={{ marginTop: 8 }}>{(wk?.week || []).map((w: any) => { const m = MOODS.find((x) => x.id === w.mood); const isToday = w.day === new Date().toISOString().slice(0, 10);
        return <div key={w.day} className={isToday ? "today" : ""}><img src={A(m ? m.img : "pb_ghost.webp")} alt={`${new Date(w.day).toLocaleDateString("en-IN", { weekday: "long" })}: ${m ? m.label : "no check-in"}`} style={m ? undefined : { opacity: 0.6 }} />{new Date(w.day).toLocaleDateString("en-IN", { weekday: "narrow" })}</div>; })}</div>
      {wk?.insight && <div className="small" style={{ marginTop: 14, padding: 12, borderRadius: 18, background: "rgba(244,196,161,.14)", border: "1px solid rgba(244,196,161,.35)" }}>{wk.insight}</div>}</div></div>,
  ];
  return <Phone bg="sky">{top}{voiceBar}{body[step]}<div className="foot">
    {step === 0 && <button className="btn p" onClick={() => (voice ? startVoice() : setStep(1))}>{voice ? <><Ic.mic />Start talking</> : "Start"}</button>}
    {step === 2 && <button className="btn p" onClick={() => setStep(3)}>Next</button>}
    {step === 5 && paused && (voice
      ? <button className="btn p" onClick={() => n.say("Yes, I'd like to talk to my counsellor now, please.")}>Yes, talk to my counsellor now</button>
      : <><button className="btn p" onClick={() => nav(paused.alertId ? `/call?resume=${encodeURIComponent(paused.alertId)}` : "/call?ask=person")}>Yes, talk to my counsellor now</button><Link className="btn s" to="/call">Talk with Nia instead</Link></>)}
    {step === 5 && has2w && !paused && <div className="center small muted">Shared with your counsellor. Never with your employer.</div>}
    {step === 5 && paused && <div className="center small muted">In crisis? Tele-MANAS 14416 · Emergency 112</div>}
    {voice && step > 0 && step < 6 && !paused && <div className="center small muted">{step === 5 && has2w ? "Nia reads each question exactly as written. Tap an answer to change it." : "Numbers are always a tap. Tap an answer to change it."}</div>}
    {step === 6 && <><button className="btn p" onClick={() => nav("/tonight")}>One thing for tonight →</button><Link className="link center" to="/week">See your week</Link></>}
  </div></Phone>;
}

export function Tonight() {
  const nav = useNavigate(); const [r, setR] = useState<any>(null); const [i, setI] = useState(0);
  useEffect(() => { api("/api/recommend").then(setR); }, []);
  const item = r?.items?.[i];
  return <Phone bg="sky"><Top back="/home" title={<span className="pill">One thing for tonight</span>} />
    <div className="mid">{item && <div className="glass"><img src={A(COVERS[item.cover])} alt="" style={{ width: "100%", height: 200, objectFit: "cover", borderRadius: 18 }} />
      <h1 className="q" style={{ marginTop: 14, fontSize: 27 }}>{item.title}</h1><div className="small muted" style={{ marginTop: 6 }}>{item.mins} min audio · Hindi or English</div>
      <p style={{ lineHeight: 1.5 }}><b>Why this:</b> {item.why}</p></div>}</div>
    <div className="foot"><button className="btn p" disabled={!item} onClick={() => nav(`/play/${item.id}`)}><Ic.play />Play</button><button className="link" onClick={() => setI((x) => (x + 1) % (r?.items?.length || 1))}>Something else</button></div></Phone>;
}

const OWN_COVER: Record<string, string> = { "AU-01": "worry", "AU-02": "worry", "AU-03": "worry", "AU-04": "sleep", "AU-05": "focus", "AU-06": "sleep", "AU-07": "walk", "AU-08": "focus" };
const calmMotion = () => typeof matchMedia === "function" && !matchMedia("(prefers-reduced-motion: reduce)").matches;

export function Player() {
  const { id = "AU-07" } = useParams(); const [playing, setPlaying] = useState(false); const [fb, setFb] = useState("");
  const audio = useRef<HTMLAudioElement>(null); const video = useRef<HTMLVideoElement>(null);
  const x = ext(id); const [xerr, setXerr] = useState(false);
  const [lang, setLang] = useState<"en" | "hi">("en"); const [hasVideo, setHasVideo] = useState(calmMotion());
  const cover = x ? x.cover : OWN_COVER[id] || "walk";
  useEffect(() => { if (!x) me().then((u: any) => u?.consent?.language === "hi" && setLang("hi")).catch(() => {}); }, [id]); // eslint-disable-line
  useEffect(() => { const v = video.current; if (!v || !hasVideo) return; playing ? v.play().catch(() => setHasVideo(false)) : v.pause(); }, [playing, hasVideo]);
  useEffect(() => () => { speechSynthesis.cancel(); }, []);
  const stop = () => { audio.current?.pause(); speechSynthesis.cancel(); setPlaying(false); };
  const toggle = async () => {
    if (playing) { stop(); return; }
    setPlaying(true);
    if (x) { try { if (audio.current!.src !== x.src) audio.current!.src = x.src; await audio.current!.play(); } catch { setPlaying(false); setXerr(true); } return; }
    const file = `/audio/${id}${lang === "hi" ? "-hi" : ""}.wav`;
    try { if (!audio.current!.src.endsWith(file)) audio.current!.src = file; await audio.current!.play(); }
    catch {
      const u = new SpeechSynthesisUtterance((lang === "hi" ? SCRIPTS_HI[id] : SCRIPTS[id]) || ""); u.rate = 0.85; u.lang = lang === "hi" ? "hi-IN" : "en-IN";
      u.onend = () => setPlaying(false); speechSynthesis.speak(u);
    }
  };
  const [t, setT] = useState(0); const [dur, setDur] = useState(0); const [why, setWhy] = useState("");
  useEffect(() => { api("/api/recommend").then((r) => setWhy(r.items?.find((i: any) => i.id === id)?.why || "")).catch(() => {}); }, [id]);
  const mmss = (v: number) => `${Math.floor(v / 60)}:${String(Math.floor(v % 60)).padStart(2, "0")}`;
  const pick = (l: "en" | "hi") => { if (l !== lang) { stop(); if (audio.current) audio.current.removeAttribute("src"); setLang(l); } };
  const send = async (v: string) => { setFb(v); await api("/api/feedback", { item: id, value: v }).catch(() => {}); };
  const frame = { width: 240, height: 300, borderRadius: 32, margin: "0 auto", objectFit: "cover" as const, boxShadow: "0 30px 60px -24px rgba(0,0,0,.6)", display: "block" };
  return <Phone bg="ridge"><Top back={true} />
    <div className="mid center">
      {hasVideo
        ? <video ref={video} src={`/video/${cover}.mp4`} poster={A(COVERS[cover])} muted loop playsInline preload="metadata" aria-hidden="true" style={frame} onError={() => setHasVideo(false)} />
        : <img src={A(COVERS[cover])} alt="" style={frame} />}
      {x ? <div className="glass" style={{ textAlign: "left" }}><div className="serif" style={{ fontSize: 22 }}>{x.title}</div><div className="small muted">{x.mins} min · {x.lang === "hi" ? "हिंदी" : "English"}</div>
          <p className="small" style={{ margin: "8px 0 0" }}>Guided by {x.credit}. <a href={x.licenseUrl} target="_blank" rel="noreferrer">{x.license}</a> · <a href={x.sourceUrl} target="_blank" rel="noreferrer">Source</a>. Shared free for non-commercial use; streamed unedited from the original.</p>
          {xerr && <p className="small" role="alert" style={{ color: "#9A3B2F" }}>Couldn't stream this one right now. <a href={x.sourceUrl} target="_blank" rel="noreferrer">Open it at the source</a>.</p>}</div>
        : <>
          <div className="row" role="group" aria-label="Language">{([["en", "English"], ["hi", "हिंदी"]] as const).map(([k, l]) => <button key={k} className={"chip grow" + (lang === k ? " on" : "")} aria-pressed={lang === k} onClick={() => pick(k)}>{l}</button>)}</div>
          <p className="glass serif" lang={lang} style={{ fontStyle: "italic", fontSize: 16, lineHeight: 1.45 }}>"{((lang === "hi" ? SCRIPTS_HI[id] : SCRIPTS[id]) || "").slice(0, 120)}…"</p></>}
      {why && !x && <div className="center"><span className="eyebrow">{why}</span></div>}
      {dur > 0 && <div><div style={{ height: 5, borderRadius: 5, background: "rgba(251,246,240,.2)" }}><div style={{ width: `${(100 * t) / dur}%`, height: "100%", borderRadius: 5, background: "var(--peach)" }} /></div><div className="row small muted" style={{ justifyContent: "space-between", marginTop: 4 }}><span>{mmss(t)}</span><span>{mmss(dur)}</span></div></div>}
      <button className="btn p" style={{ width: 120, margin: "0 auto" }} onClick={toggle}>{playing ? "Pause" : <><Ic.play />Play</>}</button></div>
    <div className="foot"><div className="glass"><b>After: did that help?</b><div className="row" style={{ marginTop: 8 }}>{[["helped", "Helped"], ["little", "A little"], ["not_for_me", "Not for me"]].map(([k, l]) => <button key={k} className={"chip grow" + (fb === k ? " on" : "")} onClick={() => send(k)}>{l}</button>)}</div><p className="small muted">"Not for me" hides it for 14 days. Nia won't suggest it either.</p></div></div>
    <audio ref={audio} preload="none" onTimeUpdate={(e) => setT(e.currentTarget.currentTime)} onLoadedMetadata={(e) => setDur(e.currentTarget.duration || 0)} onEnded={() => setPlaying(false)} onError={() => { if (x) { setPlaying(false); setXerr(true); } }} /></Phone>;
}

export function Library() {
  const [r, setR] = useState<any>(null); const [demoLib, setDemoLib] = useState(false); const [lang, setLang] = useState<"en" | "hi">("en");
  useEffect(() => { api("/api/recommend").then(setR); config().then((c: any) => setDemoLib(!!c.demoLibrary)); }, []);
  const all = [["AU-07", "Mindful 5-minute walk", "walk", 5], ["AU-06", "Wind-down for sleep", "sleep", 5], ["AU-01", "30-second grounding", "worry", 1], ["AU-08", "Desk reset", "focus", 3], ["AU-02", "Gentle breathing", "worry", 1], ["AU-03", "Making room", "worry", 3], ["AU-04", "Self-kindness", "sleep", 3], ["AU-05", "Unhooking a sticky thought", "focus", 4]] as const;
  return <Phone bg="ridge"><Top title={<span className="pill">Library</span>} />
    <div className="scroll"><h1 className="serif" style={{ fontSize: 30, margin: 0 }}>Short things that <em>help</em></h1><p className="small muted" style={{ margin: 0 }}>8 audio guides · reviewed by our psychiatrist advisor</p>
      <div className="cards">{all.map(([id, t, c, m]) => <Link key={id} to={`/play/${id}`} className="glass" style={{ padding: 8, textDecoration: "none" }}><img src={A(COVERS[c])} alt="" style={{ width: "100%", height: 110, objectFit: "cover", borderRadius: 16 }} /><b style={{ display: "block", marginTop: 6, fontSize: 14 }}>{t}</b><span className="small muted">{m} min{r?.items?.some((i: any) => i.id === id) ? " · for you" : ""}</span></Link>)}</div>
      {demoLib && <><h2 className="serif" style={{ fontSize: 22, margin: "18px 0 0" }}>Guided meditations</h2>
        <p className="small muted" style={{ margin: 0 }}>From UCLA Mindful and the Free Mindfulness Project, shared free for non-commercial use. Credits on each one.</p>
        <div className="row narrow">{([["en", "English"], ["hi", "हिंदी"]] as const).map(([k, l]) => <button key={k} className={"chip grow" + (lang === k ? " on" : "")} onClick={() => setLang(k)}>{l}</button>)}</div>
        <div className="cards">{EXTERNAL.filter((e) => e.lang === lang).map((e) => <Link key={e.id} to={`/play/${e.id}`} className="glass" style={{ padding: 8, textDecoration: "none" }}><img src={A(COVERS[e.cover])} alt="" style={{ width: "100%", height: 90, objectFit: "cover", borderRadius: 16 }} /><b style={{ display: "block", marginTop: 6, fontSize: 14 }}>{e.title}</b><span className="small muted">{e.mins} min · {e.credit.split(" · ")[0].split(",")[0]}{r?.items?.some((i: any) => i.id === e.id) ? " · for you" : ""}</span></Link>)}</div></>}
    </div>
    <Dock on="library" /></Phone>;
}

export function Week() {
  const [days, setDays] = useState<any[]>([]); useEffect(() => { api("/api/checkins").then((r) => setDays(r.days)); }, []);
  const n = days.filter((d) => d.mood).length;
  return <Phone bg="sky"><Top back="/home" title={<span className="pill">Your week</span>} />
    <div className="scroll tiles"><h1 className="q center span">{n ? <>You checked in <em>{n} of 7</em> days</> : <>Your week <em>starts here</em></>}</h1>
      <div className="glass"><div className="wk7">{days.map((w) => { const m = MOODS.find((x) => x.id === w.mood); return <div key={w.day}><img src={A(m ? m.img : "pb_ghost.webp")} alt={`${new Date(w.day).toLocaleDateString("en-IN", { weekday: "long" })}: ${m ? m.label : "no check-in"}`} style={m ? undefined : { opacity: 0.6 }} />{new Date(w.day).toLocaleDateString("en-IN", { weekday: "narrow" })}</div>; })}</div><p className="small muted center">Colour = mood you picked</p></div>
      <div className="glass"><div className="eyebrow">Stress you tapped · sleep</div>{days.map((w) => <div key={w.day} className="row small" style={{ padding: "6px 0" }}><span style={{ width: 34 }}>{new Date(w.day).toLocaleDateString("en-IN", { weekday: "short" })}</span><div className="grow" style={{ height: 8, borderRadius: 8, background: "rgba(251,246,240,.15)" }}><div style={{ width: `${(w.stress || 0) * 10}%`, height: "100%", borderRadius: 8, background: "var(--peach)" }} /></div><span style={{ width: 70, textAlign: "right" }}>{w.stress ? `stress ${w.stress}` : "—"}</span><span style={{ width: 48, textAlign: "right" }}>{w.sleep || ""}</span></div>)}</div>
    </div><Dock on="plan" /></Phone>;
}

