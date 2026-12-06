import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, logout } from "../lib/api";
import { startCall } from "../lib/rtc";
import { A, Phone, Logo, Ic } from "../ui";

function useEvery<T>(fn: () => Promise<T>, ms: number, deps: unknown[] = []) {
  const [v, setV] = useState<T | null>(null); const [err, setErr] = useState("");
  useEffect(() => { let on = true; const tick = () => fn().then((x) => on && (setV(x), setErr(""))).catch((e) => on && setErr(e.message)); tick(); const t = setInterval(tick, ms); return () => { on = false; clearInterval(t); }; }, deps); // eslint-disable-line
  return [v, err] as const;
}

export function Banner({ who, on }: { who: "Care" | "HR" | "Crisis"; on: string }) {
  const nav = useNavigate();
  const links = who === "Care" ? [["Alerts", "/console"], ["People", "/console/people"], ["Sessions & notes", "/console/notes"]] : who === "Crisis" ? [["Standby", "/crisis"]] : [["Overview", "/hr"], ["Business impact", "/hr/impact"]];
  return <div className="dban"><img src={A("ph_banner.webp")} alt="" /><nav aria-label={who}>
    <span className="serif" style={{ color: "var(--cream)", fontSize: 24, marginRight: 8 }}>MindSukh {who}</span>
    {links.map(([l, to]) => <Link key={to} className={"pill" + (on === l ? " on" : "")} to={to}>{l}</Link>)}
    <span style={{ flex: 1 }} /><button className="pill" onClick={async () => { await logout(); nav("/"); }}>Sign out</button></nav></div>;
}

const ROUTE: Record<string, [string, string]> = { crisis: ["CRISIS ROUTE", "#B5473A"], medical: ["MEDICAL", "#B5473A"], counsellor: ["ASKED FOR A PERSON", "#2E4A3A"], support: ["SUPPORT", "#2E4A3A"], followup: ["24-HOUR FOLLOW-UP", "#2E4A3A"] };
const ago = (t?: number) => (t ? `${Math.max(0, Math.round(Date.now() / 1000 - t))} s` : "");

export function Queue() {
  const [d, err] = useEvery(() => api("/api/alerts"), 2000);
  return <div className="desk"><Banner who="Care" on="Alerts" /><main className="dmain">
    <div className="k">Alert queue</div><h1 className="serif" style={{ fontSize: 44, margin: "6px 0 18px" }}>{d?.alerts?.filter((a: any) => a.status === "waiting").length || "No one"} <em style={{ color: "var(--pine)" }}>waiting</em> for a person</h1>
    {err && <div className="err">{err}</div>}
    {new URLSearchParams(location.search).get("closed") && <div className="panel" role="status" style={{ marginBottom: 12, background: "#E4ECE6" }}>Alert closed. A follow-up session has been proposed, and a 24-hour check-in will appear here tomorrow.</div>}
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>{d?.alerts?.map((a: any) => { const [label, col] = ROUTE[a.route] || ROUTE.support;
      return <Link key={a.id} to={`/console/alert/${a.id}`} className="panel" style={{ display: "flex", gap: 14, alignItems: "center", flexWrap: "wrap", textDecoration: "none", color: "inherit", border: a.route === "crisis" ? "2px solid #B5473A" : undefined }}>
        <span className="tag" style={{ background: col, color: "#fff" }}>{label}</span>{a.left && <span className="tag" style={{ background: "#7A2A20", color: "#fff" }}>LEFT DURING CRISIS</span>}{a.crisisTeam === "requested" && <span className="tag" style={{ background: "#F7E5E2", color: "#7A2A20" }}>CRISIS TEAM RINGING</span>}
        <div style={{ flex: "1 1 300px" }}><b>{a.name}</b> · <span style={{ color: "#56615A" }}>{a.language}</span><div style={{ color: "#3B463F", marginTop: 4 }}>{a.quote ? `Said: “${a.quote}”` : a.reason}</div></div>
        <b>{a.status === "joined" ? `Joined in ${a.secondsToJoin}s` : ago(a.createdAt)}</b><span className="btn p" style={{ minHeight: 44 }}>{a.status === "joined" ? "Open" : "Join now"}</span></Link>; })}
      {d && !d.alerts?.length && <div className="panel">Nothing waiting. Crisis routes ring every on-call counsellor; if nobody joins in 60 s, the crisis support team is brought in automatically and Nia stays on.</div>}</div>
  </main></div>;
}

export function AlertView() {
  const { id = "" } = useParams(); const [d, err] = useEvery(() => api(`/api/alerts/${id}`), 2000, [id]);
  const [inCall, setInCall] = useState(false); const [peers, setPeers] = useState<Record<string, boolean>>({}); const stopRef = useRef<() => void>();
  const a = d?.alert; const crisis = a?.route === "crisis" || a?.route === "medical";
  const join = async () => { await api(`/api/alerts/${id}/join`, {}); stopRef.current?.(); stopRef.current = await startCall(id, "counsellor", (peer, live) => setPeers((p) => ({ ...p, [peer]: live }))); setInCall(true); };
  const bringTeam = () => api(`/api/alerts/${id}/crisisteam`, {});
  useEffect(() => () => stopRef.current?.(), []);
  const nav = useNavigate(); const [closing, setClosing] = useState(false); const [closeErr, setCloseErr] = useState("");
  const close = async () => {
    let note = "";
    if (crisis) { note = prompt("Before closing a crisis alert, add a short note: is the person safe, and who is following up?") || ""; if (!note.trim()) return; }
    setClosing(true); setCloseErr("");
    try { await api(`/api/alerts/${id}/close`, { note }); stopRef.current?.(); nav("/console?closed=1"); }
    catch (e: any) { setCloseErr("Couldn't close: " + (e.message || "try again")); setClosing(false); }
  };
  if (!a) return <div className="desk"><Banner who="Care" on="Alerts" /><main className="dmain">{err ? <div className="err">{err}</div> : "Loading…"}</main></div>;
  return <div className="desk" style={crisis ? { background: "#F4F1EC" } : undefined}><Banner who="Care" on="Alerts" /><main className="dmain">
    <div className="k" style={crisis ? { color: "#9A3B2F" } : undefined}>{(ROUTE[a.route] || ROUTE.support)[0]} · {a.name} · <Link to={`/console/person/${a.uid}`}>Open {a.name}'s record ›</Link></div>
    <h1 className="serif" style={{ fontSize: 40, margin: "6px 0 18px" }}>{a.status === "joined" ? "You're on the call. You decide what happens next." : "Read this, then join. They won't repeat themselves."}</h1>
    <div className="grid2">
      <section style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <div className="panel ink"><div className="k" style={{ color: "#F4C4A1" }}>Context card · written by Nia</div><p className="serif" style={{ fontSize: 21, lineHeight: 1.35, margin: "8px 0 0" }}>{a.contextCard || a.reason}</p>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 10 }}><span className="pill">Route · {a.route}</span><span className="pill">{a.language}</span>{a.tone && <span className="pill" title={a.tone.notes}>Sounds · {a.tone.tone}</span>}{d.person?.focusAreas?.map((f: string) => <span key={f} className="pill">{f}</span>)}</div></div>
        {d.voiceResearch && <VoiceResearch v={d.voiceResearch} />}
        {a.tone?.notes && <div className="panel"><div className="k">How they sound · Gemini read of voice tone</div><p style={{ margin: "6px 0" }}>{a.tone.notes}</p><div style={{ fontSize: 13, color: "#56615A" }}>Energy {a.tone.energy} · pace {a.tone.pace}. A hint, not an assessment. Audio is not stored.</div></div>}
        {a.quote && <div className="panel"><div className="k">Why this route</div><p style={{ borderLeft: "4px solid #B5473A", paddingLeft: 12 }}>“{a.quote}”</p><div style={{ fontSize: 13, color: "#56615A" }}>Route set by {a.by === "triage" ? "triage + phrase check" : "Nia"}. No risk score is used.</div></div>}
        {a.left && <div className="panel" role="alert" style={{ border: "2px solid #B5473A", background: "#F7E5E2" }}><b style={{ color: "#7A2A20" }}>Left during crisis{a.leftAt ? `, ${Math.round((Date.now() / 1000 - a.leftAt) / 60)} min ago` : ""}</b><div style={{ fontSize: 14, marginTop: 4 }}>{d.person?.callback ? <>Call them back: <a href={`tel:${d.person.callback}`}><b>{d.person.callback}</b></a> (shared with consent for exactly this).</> : "No callback number on file. If they reopen the app within 24 hours they come straight back here."}</div></div>}
        {a.backAt && !a.left && <div className="panel" style={{ background: "#E4ECE6" }}><b>{a.name} came back</b> and is talking to Nia again. Join to reconnect.</div>}
        {crisis && <div className="panel" style={{ border: "2px solid #B5473A" }}><b style={{ color: "#9A3B2F" }}>Crisis support team</b>
          <p style={{ fontSize: 14 }}>Bring them into this call. The person doesn't have to dial anything. {a.crisisTeamBy === "auto" && a.crisisTeam !== "joined" ? "Already requested automatically: no counsellor joined within 60 seconds." : ""}</p>
          <button className="btn" style={{ background: "#B5473A", color: "#fff", width: "100%" }} disabled={a.crisisTeam === "requested" || a.crisisTeam === "joined"} onClick={bringTeam}>{a.crisisTeam === "joined" ? `Crisis team on the call${peers.crisis ? " · voice connected" : ""}` : a.crisisTeam === "requested" ? "Crisis team is being rung…" : "Bring in crisis team"}</button>
          {d.crisisTeamPhone && <a className="btn s" style={{ width: "100%", marginTop: 8 }} href={`tel:${d.crisisTeamPhone}`}>Call crisis team phone · {d.crisisTeamPhone}</a>}
          {d.person?.callback && !a.left && <div style={{ fontSize: 13, marginTop: 8, color: "#56615A" }}>Callback number (crisis only): <a href={`tel:${d.person.callback}`}>{d.person.callback}</a></div>}
          <div style={{ fontSize: 12.5, marginTop: 8, color: "#56615A" }}>Demo: the crisis team stands in for Tele-MANAS. The real 14416 is never dialled.</div></div>}
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>{a.status !== "joined" ? <button className="btn p" style={{ flex: 1 }} onClick={join}>Join call</button> : !inCall ? <button className="btn p" style={{ flex: 1 }} onClick={join}>Reconnect audio</button> : <span className="pill" style={{ background: "#E4ECE6", color: "var(--pine)" }}>{peers.employee ? "Voice connected" : "Connecting voice…"}</span>}
          <Link className="btn s" style={{ flex: 1 }} to={`/console/plan/${a.uid}`}>Update care plan</Link><button className="btn s" disabled={closing} onClick={close}>{closing ? "Closing…" : "Close"}</button></div>
        {closeErr && <div className="err">{closeErr}</div>}
      </section>
      <section className="panel"><div className="k">Live transcript · shared with you only</div><div style={{ maxHeight: 520, overflow: "auto" }}>{d.lines.map((l: any, i: number) => <div key={i} className="line"><b style={l.role === "nia" ? { color: "#8A4B22" } : undefined}>{l.role === "nia" ? "NIA" : a.name.toUpperCase()}</b>{l.text}</div>)}</div></section>
    </div></main></div>;
}

export function PlanEditor() {
  const { uid = "" } = useParams(); const nav = useNavigate(); const [d, setD] = useState<any>(null); const [msg, setMsg] = useState("");
  const [g, setG] = useState({ title: "15-minute walk", frequency: "3 times a week", why: "Your energy dips after lunch. Let's build on the walk that helped.", content: "AU-07" });
  useEffect(() => { api(`/api/careplan/${uid}`).then(setD); }, [uid]);
  const save = async () => { const r = await api(`/api/careplan/${uid}`, { goal: { ...g, title: `${g.title}, ${g.frequency}` }, note: "added goal" }); setMsg(`Saved as plan v${r.version}. It now shows on their care plan, re-ranks recommendations and Nia will pick it up next call.`); api(`/api/careplan/${uid}`).then(setD); };
  return <div className="desk"><Banner who="Care" on="Alerts" /><main className="dmain">
    <div className="k">Update care plan · {d?.name}</div><h1 className="serif" style={{ fontSize: 40, margin: "6px 0 18px" }}>Your change flows into their goals, content and Nia.</h1>
    <div className="grid2"><section className="panel" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <label>Goal, in words they'll see<input value={g.title} onChange={(e) => setG({ ...g, title: e.target.value })} /></label>
      <label>How often<input value={g.frequency} onChange={(e) => setG({ ...g, frequency: e.target.value })} /></label>
      <label>Why (shown to them)<textarea rows={2} value={g.why} onChange={(e) => setG({ ...g, why: e.target.value })} /></label>
      <label>Link content<select value={g.content} onChange={(e) => setG({ ...g, content: e.target.value })}>{d?.library?.map((i: any) => <option key={i.id} value={i.id}>{i.title}</option>)}</select></label>
      <button className="btn p" onClick={save}>Save as new plan version</button>{msg && <div className="panel" style={{ background: "#E4ECE6" }}>{msg}</div>}
      <button className="btn s" onClick={() => nav(-1)}>Back</button></section>
      <aside className="panel ink"><div className="k">Current plan · v{d?.plan?.version || 0}</div>{(d?.plan?.goals || []).map((x: any, i: number) => <div key={i} className="line" style={{ borderColor: "rgba(255,255,255,.15)", color: "var(--cream)" }}>{x.title} <span style={{ opacity: 0.7 }}>· {x.source}</span></div>)}
        <div className="k" style={{ marginTop: 16 }}>Who wins</div><p>Counsellor goals beat Nia's suggestions, which beat defaults.</p></aside></div>
  </main></div>;
}

function AskHR() {
  const [q, setQ] = useState(""); const [busy, setBusy] = useState(false); const [log, setLog] = useState<{ q: string; a: string; refused?: boolean }[]>([]);
  const ask = async (text: string) => { if (!text.trim()) return; setBusy(true); setQ("");
    try { const r = await api("/api/hr/ask", { question: text }); setLog((l) => [...l, { q: text, a: r.answer, refused: r.refused }]); }
    catch (e: any) { setLog((l) => [...l, { q: text, a: e.message || "Couldn't answer right now." }]); } finally { setBusy(false); } };
  return <div className="panel" style={{ marginTop: 14 }}><div className="k">Ask about your people · Gemini, aggregates only</div>
    {log.map((m, i) => <div key={i} style={{ margin: "10px 0" }}><b>{m.q}</b><div style={{ margin: "4px 0", color: m.refused ? "#9A3B2F" : undefined }}><Rich text={m.a} /></div></div>)}
    <div style={{ display: "flex", gap: 8, flexWrap: "wrap", margin: "8px 0" }}>{["Which team needs attention?", "Is support use going up?", "What should we try next month?"].map((s) => <button key={s} className="pill" disabled={busy} onClick={() => ask(s)}>{s}</button>)}</div>
    <form onSubmit={(e) => { e.preventDefault(); ask(q); }} style={{ display: "flex", gap: 8 }}><input aria-label="Your question" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ask about trends or teams. Never about a person." style={{ flex: 1, minHeight: 48, borderRadius: 14, border: "1px solid #D9D2C8", padding: "0 14px", font: "inherit" }} /><button className="btn p" disabled={busy}>{busy ? "Thinking…" : "Ask"}</button></form></div>;
}

export function HR() {
  const [d, err] = useEvery(() => api("/api/hr/overview"), 15000);
  const idx: [string, number][] = d?.index || [["Jun", 52], ["Jul", 54], ["Aug", 57], ["Sep", 61], ["Oct", 64], ["Nov", 68]];
  const sup: [string, string][] = d?.supported || [["Nia only", "71%"], ["Counsellor", "24%"], ["Urgent help", "5%"]];
  return <div className="desk"><Banner who="HR" on="Overview" /><main className="dmain">
    <div className="panel" style={{ background: "#E4ECE6", boxShadow: "none" }}>Aggregates only. Groups under 10 people are hidden. Crisis details never appear here.</div>
    {err && <div className="err" style={{ marginTop: 10 }}>{err}</div>}
    <div className="k" style={{ marginTop: 18 }}>Wellbeing overview · {d?.company || "Acme Tech"} · {d?.month || "November"}</div><h1 className="serif" style={{ fontSize: 44, margin: "6px 0 18px" }}>Your people are <em style={{ color: "var(--pine)" }}>feeling better.</em></h1>
    <div style={{ display: "flex", flexWrap: "wrap", gap: 14 }}>{(d?.kpis || [["Wellbeing index", "68", "↑ 4 since October"], ["Using support", "31%", "↑ from 6% with the EAP"], ["First session in", "1.2 days", "↓ from 9 days"], ["Show-up rate", "88%", "↑ from 75%"]]).map(([k, v, s]: string[]) => <div key={k} className="panel" style={{ flex: "1 1 200px" }}><div className="k">{k}</div><div className="serif" style={{ fontSize: 48 }}>{v}</div><b style={{ color: "#3D6B4F", fontSize: 13 }}>{s}</b></div>)}</div>
    <div className="grid2" style={{ marginTop: 14 }}><div className="panel"><div className="k">Wellbeing index · last six months</div><div style={{ display: "flex", gap: 16, alignItems: "center", flexWrap: "wrap" }}><img src={A("iso_index.webp")} alt="Isometric bars of the wellbeing index rising" style={{ flex: "1 1 240px", maxWidth: 360 }} /><table className="t" style={{ flex: "1 1 200px" }}><tbody>{idx.map(([m, v]) => <tr key={m}><td>{m}</td><td><b>{v}</b></td></tr>)}</tbody></table></div></div>
      <div className="panel"><div className="k">How people were supported</div><div style={{ display: "flex", gap: 14, alignItems: "center" }}><img src={A("iso_support.webp")} alt="" style={{ width: 110 }} /><table className="t"><tbody>{sup.map(([k, v]) => <tr key={k}><td>{k}</td><td><b>{v}</b></td></tr>)}</tbody></table></div><p style={{ fontSize: 13, color: "#56615A" }}>Everyone routed to urgent help reached a person. Live escalations: {d?.liveEscalations ?? "…"}.</p></div></div>
    {d?.teams && <div className="panel" style={{ marginTop: 14 }}><div className="k">Teams</div><table className="t"><tbody>{d.teams.map((t: any[]) => <tr key={t[0]}><td>{t[0]}</td><td>{t[1]}</td><td><b>{t[2] ?? ""}</b></td><td>{t[3] ?? ""}</td></tr>)}</tbody></table></div>}
    <AskHR />
  </main></div>;
}


/** Crisis support team standby (open on a phone). Rings when a counsellor, or the 60-second timeout, asks for the team. */
export function CrisisTeam() {
  const [armed, setArmed] = useState(false); const [d, err] = useEvery(() => api("/api/crisis/queue"), 2000);
  const [joinedId, setJoinedId] = useState(""); const [peers, setPeers] = useState<Record<string, boolean>>({});
  const stopRef = useRef<() => void>(); const ctx = useRef<AudioContext | null>(null);
  const ringing = (d?.alerts || []).filter((a: any) => a.crisisTeam === "requested");
  useEffect(() => { // ring + vibrate while someone needs the team
    if (!armed || !ringing.length || joinedId) return;
    const beep = () => { const c = ctx.current; if (!c) return; const o = c.createOscillator(); const g = c.createGain(); o.frequency.value = 880; g.gain.value = 0.25; o.connect(g); g.connect(c.destination); o.start(); o.stop(c.currentTime + 0.35); navigator.vibrate?.([300, 150, 300]); };
    beep(); const t = setInterval(beep, 1500); return () => clearInterval(t);
  }, [armed, ringing.length, joinedId]);
  useEffect(() => () => stopRef.current?.(), []);
  const arm = async () => { ctx.current = new AudioContext(); await ctx.current.resume(); try { await navigator.mediaDevices.getUserMedia({ audio: true }).then((s) => s.getTracks().forEach((t) => t.stop())); } catch { /* asked again on join */ } setArmed(true); };
  const join = async (id: string) => { await api(`/api/alerts/${id}/crisisjoin`, {}); setJoinedId(id); stopRef.current = await startCall(id, "crisis", (peer, live) => setPeers((p) => ({ ...p, [peer]: live }))); };
  const leave = () => { stopRef.current?.(); setJoinedId(""); setPeers({}); };
  const list = (d?.alerts || []) as any[];
  return <Phone bg="ridge">
    <div className="top"><Logo /><span className="grow" /><span className="pill" style={{ border: "1.5px solid var(--cream)" }}>Crisis team</span><button className="pill" onClick={async () => { await logout(); location.href = "/"; }}>Sign out</button></div>
    <div className="scroll">
      <div className="eyebrow" style={{ color: "#F6B3A6" }}>MindSukh crisis support team</div>
      <h1 className="serif" style={{ fontSize: 32, margin: 0 }}>{joinedId ? <>You're <em>on the call.</em></> : ringing.length ? <>Someone needs you <em>now.</em></> : armed ? <>On standby. <em>Keep this open.</em></> : <>Start standby <em>to be rung.</em></>}</h1>
      {!armed && <button className="btn p" style={{ minHeight: 64 }} onClick={arm}>Start standby (turns on sound and microphone)</button>}
      {err && <div className="err">{err}</div>}
      {list.map((a) => <div key={a.id} className={a.crisisTeam === "requested" ? "safe-card" : "glass"} style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        <div className="row wrap" style={{ gap: 8 }}><span className="tag" style={{ background: "#B5473A", color: "#fff" }}>{(ROUTE[a.route] || ROUTE.support)[0]}</span><b>{a.name}</b>{a.left && <span className="tag" style={{ background: "#7A2A20", color: "#fff" }}>LEFT</span>}</div>
        <div className="small" style={{ opacity: 0.85 }}>{a.status === "joined" ? `${a.counsellor} is on the call` : "No counsellor yet"} · requested by {a.crisisTeamBy === "auto" ? "the 60-second timeout" : a.crisisTeamBy}</div>
        <p className="serif" style={{ fontSize: 19, lineHeight: 1.35, margin: 0 }}>{a.contextCard || a.reason}</p>
        {a.tone?.tone && <div className="small" style={{ opacity: 0.85 }}>Sounds: {a.tone.tone}</div>}
        {joinedId === a.id
          ? <div className="row wrap"><span className="pill" style={{ background: "rgba(143,179,154,.3)" }}>{peers.employee ? `Talking with ${a.name}` : "Connecting voice…"}{peers.counsellor ? " · counsellor connected" : ""}</span><button className="btn s" onClick={leave}>Leave call</button></div>
          : <button className="btn red" style={{ minHeight: 60 }} disabled={!armed || !!joinedId} onClick={() => join(a.id)}><Ic.phone />Join call</button>}
      </div>)}
      {armed && !list.length && <div className="glass small">Nothing right now. This screen rings and vibrates when a counsellor brings you in, or when no counsellor has joined a crisis call within 60 seconds.</div>}
    </div></Phone>;
}


/** C4 · Sessions and notes: Nia drafts, the counsellor decides what goes in the record. */
export function Notes() {
  const [d, err] = useEvery(() => api("/api/console/sessions"), 5000);
  const [sel, setSel] = useState<string>(""); const [n, setN] = useState<any>(null); const [busy, setBusy] = useState(false); const [saved, setSaved] = useState("");
  const a = (d?.today || []).find((x: any) => x.id === sel);
  useEffect(() => { if (!sel && d?.today?.length) setSel(d.today[d.today.length - 1].id); }, [d]); // eslint-disable-line
  useEffect(() => { setSaved(""); setN(a?.notes || a?.notesDraft || null); }, [sel]); // eslint-disable-line
  const draft = async () => { setBusy(true); try { const r = await api(`/api/alerts/${sel}/draftnotes`, {}); setN(r.draft); } finally { setBusy(false); } };
  const save = async (approve: boolean) => { await api(`/api/alerts/${sel}/notes`, { notes: n, approve }); setSaved(approve ? "Approved and added to the record." : "Draft saved."); };
  const F: [string, string][] = [["concern", "Presenting concern"], ["safety", "Safety"], ["done", "Done in session"], ["plan", "Plan"]];
  const t = (x: number) => new Date(x * 1000).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" });
  return <div className="desk"><Banner who="Care" on="Sessions & notes" /><main className="dmain">
    <div className="k">Sessions and notes</div><h1 className="serif" style={{ fontSize: 40, margin: "6px 0 18px" }}>Nia drafts. <em style={{ color: "var(--pine)" }}>You</em> decide what goes in the record.</h1>
    {err && <div className="err">{err}</div>}
    <div className="grid2">
      <section className="panel"><div className="k">Today</div><table className="t"><tbody>
        {(d?.today || []).map((x: any) => <tr key={x.id} onClick={() => setSel(x.id)} style={{ cursor: "pointer", background: x.id === sel ? "#F1E6DA" : undefined }}><td>{t(x.createdAt)}</td><td><b>{x.name}</b> · {x.route === "crisis" ? "crisis handoff" : x.route === "medical" ? "medical" : "live handoff"}</td><td>{x.notesApproved ? "Done" : x.status === "closed" ? "Notes due" : x.status === "joined" ? "On call" : "Waiting"}</td></tr>)}
        {d && !d.today?.length && <tr><td>No handoffs today yet.</td></tr>}</tbody></table>
        <div className="k" style={{ marginTop: 18 }}>Upcoming sessions</div><table className="t"><tbody>
        {(d?.upcoming || []).map((b: any) => <tr key={b.id}><td>{b.whenLabel}</td><td><b>{b.counsellor}</b> · video, {b.mins || 50} min</td><td>{b.by === "nia" ? "Booked by Nia" : "Booked by employee"}</td></tr>)}
        {d && !d.upcoming?.length && <tr><td>No sessions booked.</td></tr>}</tbody></table>
        <VoiceCaseload /></section>
      <section className="panel">{!a ? <p>Pick a conversation on the left.</p> : <>
        <div className="k">Handoff notes · {a.name} · {t(a.createdAt)}</div>
        {!n ? <><p style={{ color: "#3B463F" }}>Nia can draft notes from the transcript and her context card. Nothing goes in the record until you approve it.</p><button className="btn p" disabled={busy} onClick={draft}>{busy ? "Drafting…" : "Draft notes with Nia"}</button></>
          : <div style={{ display: "flex", flexDirection: "column", gap: 10, marginTop: 8 }}><div style={{ fontSize: 13, color: "#56615A" }}>{a.notesApproved ? "In the record" : "Draft by Nia from the transcript. Edit anything."}</div>
            {F.map(([k, l]) => <label key={k}><b style={{ fontSize: 13 }}>{l}</b><textarea rows={3} value={n[k] || ""} onChange={(e) => setN({ ...n, [k]: e.target.value })} /></label>)}
            <div style={{ display: "flex", gap: 10 }}><button className="btn p" style={{ flex: 1 }} onClick={() => save(true)}>Approve to record</button><button className="btn s" onClick={() => save(false)}>Save draft</button><button className="btn s" disabled={busy} onClick={draft}>Redraft</button></div>
            {saved && <div role="status" style={{ fontSize: 14, color: "var(--pine)" }}>{saved}</div>}</div>}</>}</section>
    </div></main></div>;
}

/** H2 · Business impact: every assumption visible and editable. Sample inputs, not a promise. */
export function Impact() {
  const [v, setV] = useState({ employees: 1000, ctc: 1200000, attrition: 18, replace: 6, affected: 30, absent: 6, presentee: 10, attributable: 20, effect: 10, price: 1800 });
  const u = (k: keyof typeof v) => (e: any) => setV({ ...v, [k]: Number(e.target.value) || 0 });
  const day = v.ctc / 240, aff = v.employees * v.affected / 100;
  const absenteeism = aff * v.absent * day, presenteeism = aff * v.ctc * v.presentee / 100;
  const attrition = v.employees * v.attrition / 100 * v.attributable / 100 * v.ctc / 12 * v.replace;
  const cost = absenteeism + presenteeism + attrition, mind = v.price * v.employees, avoided = cost * v.effect / 100;
  const inr = (x: number) => "₹" + (x >= 1e7 ? (x / 1e7).toFixed(2) + " Cr" : (x / 1e5).toFixed(1) + " L");
  const In = ({ k, l, s = "" }: { k: keyof typeof v; l: string; s?: string }) => <label style={{ display: "block", marginBottom: 10 }}><span style={{ fontSize: 13, fontWeight: 600 }}>{l}{s && <span style={{ color: "#56615A", fontWeight: 400 }}> · {s}</span>}</span><input type="number" value={v[k]} onChange={u(k)} /></label>;
  return <div className="desk"><Banner who="HR" on="Business impact" /><main className="dmain">
    <div className="k">Acme Tech · aggregates only</div><h1 className="serif" style={{ fontSize: 40, margin: "6px 0 18px" }}>What poor mental health <em style={{ color: "#9A3B2F" }}>costs</em>, and what you get back</h1>
    <div className="grid2">
      <section className="panel"><div className="k">Your inputs</div>
        {In({ k: "employees", l: "Employees" })}{In({ k: "ctc", l: "Average annual cost to company (₹)" })}{In({ k: "attrition", l: "Annual attrition", s: "%" })}{In({ k: "replace", l: "Cost to replace one employee", s: "months of salary" })}
        <details><summary style={{ cursor: "pointer", fontWeight: 600, margin: "6px 0 10px" }}>Assumptions (editable)</summary>
          {In({ k: "affected", l: "Employees affected by poor mental health", s: "%" })}{In({ k: "absent", l: "Extra days absent per affected employee", s: "days/yr" })}{In({ k: "presentee", l: "Productivity lost while at work (affected)", s: "%" })}{In({ k: "attributable", l: "Share of attrition linked to mental health", s: "%" })}{In({ k: "effect", l: "Reduction with MindSukh", s: "% of that cost" })}{In({ k: "price", l: "MindSukh price per employee per year (₹)" })}</details>
        <p style={{ fontSize: 13, color: "#56615A" }}>Method: absenteeism, lost productivity and attrition, the same three cost lines as the Deloitte India estimate. Every assumption is shown and editable.</p></section>
      <section className="panel ink"><div className="k">Estimated yearly impact</div>
        <div style={{ display: "grid", gap: 10, marginTop: 10 }}>{[["Current cost of poor mental health", inr(cost)], ["· absenteeism", inr(absenteeism)], ["· lost productivity", inr(presenteeism)], ["· attrition", inr(attrition)], ["MindSukh cost", inr(mind)], ["Avoided absenteeism, productivity loss and attrition", inr(avoided)]].map(([l, x]) => <div key={l} style={{ display: "flex", justifyContent: "space-between", borderBottom: "1px solid rgba(251,246,240,.15)", paddingBottom: 8, opacity: l.startsWith("·") ? 0.75 : 1 }}><span>{l}</span><b>{x}</b></div>)}</div>
        <div className="serif" style={{ fontSize: 64, marginTop: 14 }}>{mind ? (avoided / mind).toFixed(1) : "–"}×</div><div>estimated return on sample inputs</div>
        <div style={{ display: "flex", gap: 8, alignItems: "flex-end", height: 120, marginTop: 16 }}><div style={{ flex: 1, background: "rgba(251,246,240,.35)", height: `${Math.min(100, 100 * mind / Math.max(mind, avoided))}%`, borderRadius: 8 }} /><div style={{ flex: 1, background: "var(--peach)", height: `${Math.min(100, 100 * avoided / Math.max(mind, avoided))}%`, borderRadius: 8 }} /></div>
        <div style={{ display: "flex", gap: 8, fontSize: 13 }}><span style={{ flex: 1 }}>MindSukh cost · 1.0×</span><span style={{ flex: 1 }}>Avoided cost · {mind ? (avoided / mind).toFixed(1) : "–"}×</span></div>
        <button className="btn s" style={{ marginTop: 14, color: "var(--cream)", borderColor: "rgba(251,246,240,.5)" }} onClick={() => print()}>Download for finance (PDF)</button></section>
    </div></main></div>;
}


/** Shows a short Gemini answer cleanly: bold for **text**, one line per numbered point, no stray markdown. */
function Rich({ text }: { text: string }) {
  const t = String(text || "").replace(/(^|[.:!?*])\s+(\d)\.\s+(?=[A-Z*])/g, "$1\n$2. ").replace(/\s*(\*\*[^*]{2,40}:\*\*)\s*(?=\n|$)/g, "\n$1").replace(/^#+\s*/gm, "").replace(/^[*-]\s+/gm, "• ");
  const lines = t.split(/\n+/).map((l) => l.trim()).filter(Boolean);
  const inline = (l: string) => l.split(/(\*\*[^*]+\*\*)/g).map((part, i) => part.startsWith("**") && part.endsWith("**") ? <b key={i}>{part.slice(2, -2)}</b> : <span key={i}>{part.replace(/\*/g, "")}</span>);
  return <>{lines.map((l, i) => <p key={i} style={{ margin: i ? "6px 0 0" : 0, paddingLeft: /^(\d+\.|•)/.test(l) ? 4 : 0 }}>{inline(l)}</p>)}</>;
}


/** Kintsugi DAM shadow result. Counsellors only, never the employee or HR. A research signal, not a diagnosis. */
function VoiceResearch({ v }: { v: any }) {
  const dep = ["No signs (PHQ-9 range 0–9)", "Signs in the PHQ-9 10–14 range", "Signs in the PHQ-9 15+ range"][v.depression] ?? "—";
  const anx = ["No signs (GAD-7 range 0–4)", "Signs in the GAD-7 5–9 range", "Signs in the GAD-7 10–14 range", "Signs in the GAD-7 15+ range"][v.anxiety] ?? "—";
  const tone = (n: number) => (n >= 2 ? "#9A3B2F" : n === 1 ? "#8E6418" : "#2E4A3A");
  const english = v.language === "en";
  return <div className="panel" style={{ borderLeft: "3px solid #8E6418" }}>
    <div className="k">Voice research signal · Kintsugi DAM · clinicians only</div>
    <div style={{ display: "grid", gap: 6, margin: "8px 0" }}>
      <div><b style={{ color: tone(v.depression) }}>Depression:</b> {dep}</div>
      <div><b style={{ color: tone(v.anxiety) }}>Anxiety:</b> {anx}</div>
    </div>
    <div style={{ fontSize: 13, color: "#56615A", lineHeight: 1.45 }}>
      Shadow mode, from {v.seconds ?? 30} s of their speech. {english ? "" : "This person talks in Hindi or a mix: the model is English-trained and unvalidated here, so treat this with extra caution. "}
      A screening signal to inform your own assessment, never a diagnosis. Not shown to the person or their employer. Audio was not stored.
    </div>
    {v.history?.length > 1 && <VoiceHistory h={v.history} />}
  </div>;
}

const MODE: Record<string, string> = { onboarding: "Onboarding", checkin: "Voice check-in", call: "Nia call" };
const band = (n: number) => ["·", "↑", "↑↑", "↑↑↑"][n] ?? "·";
function VoiceHistory({ h }: { h: any[] }) {
  const day = (x: number) => new Date(x * 1000).toLocaleDateString("en-IN", { day: "numeric", month: "short" });
  return <table className="t" style={{ marginTop: 10 }}><tbody>
    <tr><td><b>Conversation</b></td><td><b>Depression</b></td><td><b>Anxiety</b></td><td><b>Clips</b></td></tr>
    {h.map((c) => <tr key={c.sessionId}><td>{day(c.at)} · {MODE[c.mode] || c.mode}</td><td>{band(c.depression)}</td><td>{band(c.anxiety)}</td><td>{c.clips}</td></tr>)}
  </tbody></table>;
}

/** Caseload view: everyone who opted in to voice research, highest signal first. Counsellors only. */
function VoiceCaseload() {
  const [d] = useEvery(() => api("/api/console/voice"), 30000);
  if (!d?.people?.length) return null;
  return <>
    <div className="k" style={{ marginTop: 18 }}>Voice research · Kintsugi DAM · opted-in people</div>
    <table className="t"><tbody>
      <tr><td><b>Person</b></td><td><b>Latest</b></td><td><b>Conversations</b></td></tr>
      {d.people.map((p: any) => <tr key={p.uid}><td><Link to={`/console/person/${p.uid}`}><b>{p.name}</b></Link></td>
        <td>Dep {band(p.depression)} · Anx {band(p.anxiety)}</td>
        <td>{p.history.map((c: any) => MODE[c.mode] || c.mode).slice(0, 4).join(", ")}</td></tr>)}
    </tbody></table>
    <div style={{ fontSize: 12, color: "#56615A", marginTop: 6 }}>↑ = higher PHQ-9 / GAD-7 range from voice. A research signal for your judgement, not a diagnosis; English-trained, unvalidated for Hindi and Hinglish.</div>
  </>;
}


const when = (x?: number) => (x ? new Date(x * 1000).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "");
const MOODC: Record<string, string> = { calm: "Calm", okay: "Okay", low: "Low", stressed: "Stressed", good: "Good", great: "Great" };
const SLEEPC: Record<string, string> = { under5: "<5 h", "5-6": "5–6 h", "6-7": "6–7 h", "7-8": "7–8 h", "8plus": "8+ h", over8: "8+ h" };

/** Caseload: every employee who has talked to Nia, most recent first. */
export function People() {
  const [d, err] = useEvery(() => api("/api/console/people"), 15000);
  return <div className="desk"><Banner who="Care" on="People" /><main className="dmain">
    <div className="k">Your caseload</div><h1 className="serif" style={{ fontSize: 40, margin: "6px 0 18px" }}>Everyone, <em style={{ color: "var(--pine)" }}>over time.</em></h1>
    {err && <div className="err">{err}</div>}
    <section className="panel"><table className="t"><tbody>
      <tr><td><b>Person</b></td><td><b>Last talked</b></td><td><b>Episodes</b></td><td><b>Crisis</b></td><td><b>Open</b></td></tr>
      {(d?.people || []).map((p: any) => <tr key={p.uid}><td><Link to={`/console/person/${p.uid}`}><b>{p.name}</b></Link></td><td>{when(p.lastAt)}</td><td>{p.episodes}</td><td style={{ color: p.crisis ? "#9A3B2F" : undefined }}>{p.crisis}</td><td>{p.open}</td></tr>)}
      {d && !d.people?.length && <tr><td>No conversations yet.</td></tr>}
    </tbody></table></section></main></div>;
}

/** One person's persistent record for their counsellor: episodes, conversations, check-ins, safety backstop hits,
 *  voice signals, plan and Nia's running summary. Counsellors only; never HR, never the employee. */
export function Person() {
  const { uid = "" } = useParams(); const [d, err] = useEvery(() => api(`/api/console/person/${uid}`), 20000, [uid]);
  const [sum, setSum] = useState<any>(null); const [busy, setBusy] = useState(false);
  const summarise = async () => { setBusy(true); try { setSum(await api(`/api/console/person/${uid}/summary`, {})); } finally { setBusy(false); } };
  if (!d) return <div className="desk"><Banner who="Care" on="People" /><main className="dmain">{err ? <div className="err">{err}</div> : "Loading…"}</main></div>;
  const c = d.counts, p = d.person, s = sum || d.summary;
  const Stat = ({ n, l, red }: { n: any; l: string; red?: boolean }) => <div className="panel" style={{ padding: "12px 14px" }}><div className="serif" style={{ fontSize: 32, color: red ? "#9A3B2F" : undefined }}>{n}</div><div style={{ fontSize: 13, color: "#56615A" }}>{l}</div></div>;
  return <div className="desk"><Banner who="Care" on="People" /><main className="dmain">
    <div className="k">Person record · counsellors only · <Link to={`/console/plan/${uid}`}>Edit care plan ›</Link></div>
    <h1 className="serif" style={{ fontSize: 40, margin: "6px 0 6px" }}>{p.name}</h1>
    <div style={{ color: "#56615A", marginBottom: 16 }}>{p.company} · with MindSukh since {when(p.since).split(",")[0]} · talks in {{ en: "English", hi: "Hindi", mixed: "Hindi + English" }[p.language as "en"] || "—"}{p.focusAreas?.length ? ` · focus: ${p.focusAreas.join(", ")}` : ""}</div>
    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(130px,1fr))", gap: 10, marginBottom: 14 }}>
      <Stat n={c.episodesTotal} l="Episodes (a person was paged)" /><Stat n={c.episodes.crisis} l="Crisis episodes" red={c.episodes.crisis > 0} />
      <Stat n={c.leftDuringCrisis} l="Left during a crisis" red={c.leftDuringCrisis > 0} /><Stat n={c.conversations.call} l="Nia calls" />
      <Stat n={c.conversations.chat} l="Nia chats" /><Stat n={c.checkins} l="Check-ins (30 days)" />
      <Stat n={c.keywordHits} l="Keyword backstop hits" red={c.keywordHits > 0} /><Stat n={c.bookings} l="Sessions booked" />
    </div>
    <section className="panel ink" style={{ marginBottom: 14 }}><div className="k" style={{ color: "#F4C4A1" }}>Nia's running summary{s?.at ? ` · ${when(s.at)}` : ""}</div>
      <p className="serif" style={{ fontSize: 19, lineHeight: 1.4, margin: "8px 0" }}>{s?.text || "No summary yet. Nia can write one from everything below."}</p>
      <button className="btn s" disabled={busy} onClick={summarise}>{busy ? "Writing…" : s ? "Refresh summary" : "Summarise with Nia"}</button></section>
    <div className="grid2">
      <section style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <div className="panel"><div className="k">Episodes</div><table className="t"><tbody>
          {d.episodes.map((e: any) => <tr key={e.id}><td>{when(e.createdAt)}</td><td><Link to={`/console/alert/${e.id}`}><b style={{ color: e.route === "crisis" || e.route === "medical" ? "#9A3B2F" : undefined }}>{(ROUTE[e.route] || ROUTE.support)[0]}</b></Link><div style={{ fontSize: 13, color: "#56615A" }}>{e.reason}{e.left ? " · left during the call" : ""}</div></td><td>{e.notesApproved ? "Notes in record" : e.status}</td></tr>)}
          {!d.episodes.length && <tr><td>No episodes.</td></tr>}</tbody></table></div>
        <div className="panel"><div className="k">Safety backstop · what triggered it</div>
          {d.phrases.length > 0 && <div style={{ display: "flex", gap: 6, flexWrap: "wrap", margin: "8px 0" }}>{d.phrases.map(([ph, n]: [string, number]) => <span key={ph} className="pill">“{ph}” × {n}</span>)}</div>}
          <table className="t"><tbody>{d.safety.map((e: any) => <tr key={e.id}><td>{when(e.at)}</td><td><b>{e.route}</b> · {e.by === "phrase" ? "keyword" : e.by === "model+phrase" ? "keyword + Gemini" : e.by}<div style={{ fontSize: 13, color: "#56615A" }}>“{e.quote}”{e.phrase ? ` · matched “${e.phrase}”` : ""}</div></td><td>{MODE[e.mode] || e.mode}</td></tr>)}
            {!d.safety.length && <tr><td>No safety flags.</td></tr>}</tbody></table></div>
        {d.voice && <VoiceResearch v={d.voice} />}
      </section>
      <section style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <div className="panel"><div className="k">Check-ins · last 30 days</div><table className="t"><tbody>
          <tr><td><b>Day</b></td><td><b>Mood</b></td><td><b>Stress</b></td><td><b>Sleep</b></td><td><b>Goal</b></td></tr>
          {d.checkins.map((x: any) => <tr key={x.day}><td>{x.day}</td><td>{MOODC[x.mood] || "—"}</td><td>{x.stress ?? "—"}</td><td>{SLEEPC[x.sleep] || "—"}</td><td>{x.goalDone || "—"}</td></tr>)}
          {!d.checkins.length && <tr><td>No check-ins yet.</td></tr>}</tbody></table></div>
        <div className="panel"><div className="k">Conversations</div><table className="t"><tbody>
          {d.conversations.map((x: any) => <tr key={x.id}><td>{when(x.startedAt)}</td><td>{MODE[x.mode] || (x.mode === "chat" ? "Nia chat" : x.mode)}</td><td style={{ color: x.route === "crisis" || x.route === "medical" ? "#9A3B2F" : undefined }}>{x.route}{x.routeReason ? ` · ${x.routeReason}` : ""}</td></tr>)}</tbody></table></div>
        {d.tones.length > 0 && <div className="panel"><div className="k">How they've sounded · Gemini tone reads</div><table className="t"><tbody>
          {d.tones.map((t: any, i: number) => <tr key={i}><td>{when(t.at)}</td><td>{t.tone}</td><td>energy {t.energy} · pace {t.pace}</td></tr>)}</tbody></table></div>}
        <div className="panel"><div className="k">What they've told Nia</div>{Object.entries(p.answers || {}).map(([k, v]) => <p key={k} style={{ margin: "6px 0" }}><b>{k}</b> {String(v)}</p>)}
          {d.plan?.goals?.length > 0 && <><div className="k" style={{ marginTop: 10 }}>Care plan goals</div>{d.plan.goals.map((g: any, i: number) => <p key={i} style={{ margin: "4px 0" }}>{g.title} <span style={{ color: "#56615A", fontSize: 13 }}>· {g.source || "plan"}</span></p>)}</>}</div>
      </section>
    </div></main></div>;
}
