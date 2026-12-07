import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, logout } from "../lib/api";
import { startCall } from "../lib/rtc";
import { A, Phone, Logo, Ic } from "../ui";

function useEvery<T>(fn: () => Promise<T>, ms: number, deps: unknown[] = []) {
  // Polls one request at a time (the next starts only after the last finished) and pauses while the tab is hidden,
  // so slow reads never pile up on the server.
  const [v, setV] = useState<T | null>(null); const [err, setErr] = useState("");
  useEffect(() => { let on = true; let first = true; let t: ReturnType<typeof setTimeout>;
    const tick = async () => { if (!on) return;
      if (document.visibilityState === "visible" || first) { first = false; try { const x = await fn(); if (on) { setV(x); setErr(""); } } catch (e: any) { if (on) setErr(e.message); } }
      if (on) t = setTimeout(tick, ms); };
    tick(); return () => { on = false; clearTimeout(t); }; }, deps); // eslint-disable-line
  return [v, err] as const;
}

export function Banner({ who, on }: { who: "Care" | "HR" | "Crisis"; on: string }) {
  const nav = useNavigate();
  const links = who === "Care" ? [["Alerts", "/console"], ["People", "/console/people"], ["Early signs", "/console/signs"], ["Sessions & notes", "/console/notes"], ["Outcomes", "/console/outcomes"], ["Research", "/console/research"]]
    : who === "Crisis" ? [["Standby", "/crisis"]] : [["Overview", "/hr"], ["Business impact", "/hr/impact"], ["Patterns", "/hr/patterns"]];
  return <><div className="dbg" aria-hidden="true"><img src={A(who === "HR" ? "ph_sky.webp" : "ph_ridge.webp")} alt="" /></div>
    <div className="dban"><nav aria-label={who}>
    <span className="dlogo" aria-hidden="true"><svg viewBox="0 0 24 24" width="16" height="16"><path fill="#F4C4A1" d="M12 2c.6 4.6 2.9 7.4 10 10-7.1 2.6-9.4 5.4-10 10-.6-4.6-2.9-7.4-10-10 7.1-2.6 9.4-5.4 10-10z" /></svg></span>
    <span className="dbrand">MindSukh {who}</span>
    {links.map(([l, to]) => <Link key={to} className={"dlink" + (on === l ? " on" : "")} aria-current={on === l ? "page" : undefined} to={to}>{l}</Link>)}
    <span style={{ flex: 1 }} /><button className="dlink ghost" onClick={async () => { await logout(); nav("/"); }}>Sign out</button></nav></div></>;
}

const ROUTE: Record<string, [string, string]> = { crisis: ["CRISIS ROUTE", "#B5473A"], medical: ["MEDICAL", "#B5473A"], counsellor: ["ASKED FOR A PERSON", "#3D6B4F"], support: ["SUPPORT", "#3D6B4F"], followup: ["24-HOUR FOLLOW-UP", "#8A4B22"] };
const ago = (t?: number) => (t ? `${Math.max(0, Math.round(Date.now() / 1000 - t))} s` : "");

export function Queue() {
  const [d, err] = useEvery(() => api("/api/alerts"), 2000);
  return <div className="desk"><Banner who="Care" on="Alerts" /><main className="dmain">
    <div className="k">Alert queue</div><h1 className="serif" style={{ fontSize: 44, margin: "6px 0 18px" }}>{d?.alerts?.filter((a: any) => a.status === "waiting").length || "No one"} <em>waiting</em> for a person</h1>
    {err && <div className="err">{err}</div>}
    {new URLSearchParams(location.search).get("closed") && <div className="panel" role="status" style={{ marginBottom: 12, background: "rgba(143,179,154,.18)" }}>Alert closed. A follow-up session has been proposed, and a 24-hour check-in will appear here tomorrow.</div>}
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>{d?.alerts?.map((a: any) => { const [label, col] = ROUTE[a.route] || ROUTE.support;
      return <Link key={a.id} to={`/console/alert/${a.id}`} className="panel" style={{ display: "flex", gap: 14, alignItems: "center", flexWrap: "wrap", textDecoration: "none", color: "inherit", border: a.route === "crisis" ? "2px solid #B5473A" : undefined }}>
        <span className="tag" style={{ background: col, color: "#fff" }}>{label}</span>{a.left && <span className="tag" style={{ background: "#7A2A20", color: "#fff" }}>LEFT DURING CRISIS</span>}{a.crisisTeam === "requested" && <span className="tag" style={{ background: "rgba(224,122,104,.16)", color: "#F6B3A6" }}>CRISIS TEAM RINGING</span>}
        <div style={{ flex: "1 1 300px" }}><b>{a.name}</b> · <span style={{ color: "var(--muted)" }}>{a.language}</span><div style={{ color: "var(--muted)", marginTop: 4 }}>{a.quote ? `Said: “${a.quote}”` : a.reason}</div></div>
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
  return <div className={"desk" + (crisis ? " calm" : "")}><Banner who="Care" on="Alerts" /><main className="dmain">
    <div className="k" style={crisis ? { color: "#F6B3A6" } : undefined}>{(ROUTE[a.route] || ROUTE.support)[0]} · {a.name} · <Link to={`/console/person/${a.uid}`}>Open {a.name}'s record ›</Link></div>
    <h1 className="serif" style={{ fontSize: 40, margin: "6px 0 18px" }}>{a.status === "joined" ? "You're on the call. You decide what happens next." : "Read this, then join. They won't repeat themselves."}</h1>
    <div className="grid2">
      <section style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <div className="panel ink"><div className="k" style={{ color: "#F4C4A1" }}>Context card · written by Nia</div><p className="serif" style={{ fontSize: 21, lineHeight: 1.35, margin: "8px 0 0" }}>{a.contextCard || a.reason}</p>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 10 }}><span className="pill">Route · {a.route}</span><span className="pill">{a.language}</span>{a.tone && <span className="pill" title={a.tone.notes}>Sounds · {a.tone.tone}</span>}{d.person?.focusAreas?.map((f: string) => <span key={f} className="pill">{f}</span>)}</div></div>
        {d.voiceResearch && <VoiceResearch v={d.voiceResearch} />}
        {a.tone?.notes && <div className="panel"><div className="k">How they sound · Gemini read of voice tone</div><p style={{ margin: "6px 0" }}>{a.tone.notes}</p><div style={{ fontSize: 13, color: "var(--muted)" }}>Energy {a.tone.energy} · pace {a.tone.pace}. A hint, not an assessment. Audio is not stored.</div></div>}
        {a.quote && <div className="panel"><div className="k">Why this route</div><p style={{ borderLeft: "4px solid #B5473A", paddingLeft: 12 }}>“{a.quote}”</p><div style={{ fontSize: 13, color: "var(--muted)" }}>Route set by {a.by === "triage" ? "triage + phrase check" : "Nia"}. No risk score is used.</div></div>}
        {a.left && <div className="panel" role="alert" style={{ border: "2px solid #B5473A", background: "rgba(224,122,104,.16)" }}><b style={{ color: "#F6B3A6" }}>Left during crisis{a.leftAt ? `, ${Math.round((Date.now() / 1000 - a.leftAt) / 60)} min ago` : ""}</b><div style={{ fontSize: 14, marginTop: 4 }}>{d.person?.callback ? <>Call them back: <a href={`tel:${d.person.callback}`}><b>{d.person.callback}</b></a> (shared with consent for exactly this).</> : "No callback number on file. If they reopen the app within 24 hours they come straight back here."}</div></div>}
        {a.backAt && !a.left && <div className="panel" style={{ background: "rgba(143,179,154,.18)" }}><b>{a.name} came back</b> and is talking to Nia again. Join to reconnect.</div>}
        {crisis && <div className="panel" style={{ border: "2px solid #B5473A" }}><b style={{ color: "#F6B3A6" }}>Crisis support team</b>
          <p style={{ fontSize: 14 }}>Bring them into this call. The person doesn't have to dial anything. {a.crisisTeamBy === "auto" && a.crisisTeam !== "joined" ? "Already requested automatically: no counsellor joined within 60 seconds." : ""}</p>
          <button className="btn" style={{ background: "#B5473A", color: "#fff", width: "100%" }} disabled={a.crisisTeam === "requested" || a.crisisTeam === "joined"} onClick={bringTeam}>{a.crisisTeam === "joined" ? `Crisis team on the call${peers.crisis ? " · voice connected" : ""}` : a.crisisTeam === "requested" ? "Crisis team is being rung…" : "Bring in crisis team"}</button>
          {d.crisisTeamPhone && <a className="btn s" style={{ width: "100%", marginTop: 8 }} href={`tel:${d.crisisTeamPhone}`}>Call crisis team phone · {d.crisisTeamPhone}</a>}
          {d.person?.callback && !a.left && <div style={{ fontSize: 13, marginTop: 8, color: "var(--muted)" }}>Callback number (crisis only): <a href={`tel:${d.person.callback}`}>{d.person.callback}</a></div>}
          <div style={{ fontSize: 12.5, marginTop: 8, color: "var(--muted)" }}>Demo: the crisis team stands in for Tele-MANAS. The real 14416 is never dialled.</div></div>}
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>{a.status !== "joined" ? <button className="btn p" style={{ flex: 1 }} onClick={join}>Join call</button> : !inCall ? <button className="btn p" style={{ flex: 1 }} onClick={join}>Reconnect audio</button> : <span className="pill" style={{ background: "rgba(143,179,154,.18)", color: "var(--pine)" }}>{peers.employee ? "Voice connected" : "Connecting voice…"}</span>}
          <Link className="btn s" style={{ flex: 1 }} to={`/console/plan/${a.uid}`}>Update care plan</Link><button className="btn s" disabled={closing} onClick={close}>{closing ? "Closing…" : "Close"}</button></div>
        {closeErr && <div className="err">{closeErr}</div>}
      </section>
      <section className="panel"><div className="k">Live transcript · shared with you only</div><div style={{ maxHeight: 520, overflow: "auto" }}>{d.lines.map((l: any, i: number) => <div key={i} className="line"><b style={l.role === "nia" ? { color: "var(--peach)" } : undefined}>{l.role === "nia" ? "NIA" : a.name.toUpperCase()}</b>{l.text}</div>)}</div></section>
    </div></main></div>;
}

export function PlanEditor() {
  const { uid = "" } = useParams(); const nav = useNavigate(); const [d, setD] = useState<any>(null); const [msg, setMsg] = useState("");
  const [g, setG] = useState({ title: "15-minute walk", frequency: "3 times a week", why: "Your energy dips after lunch. Let's build on the walk that helped.", content: "AU-07" });
  const [pb, setPb] = useState({ signs: "", plan: "", who: "" }); const [pbMsg, setPbMsg] = useState("");
  useEffect(() => { api(`/api/careplan/${uid}`).then((x) => { setD(x); if (x?.plan?.playbook) setPb({ signs: x.plan.playbook.signs || "", plan: x.plan.playbook.plan || "", who: x.plan.playbook.who || "" }); }); }, [uid]);
  const savePb = async () => { const r = await api(`/api/careplan/${uid}`, { playbook: pb, note: "updated rough-week plan" }); setPbMsg(`Saved as plan v${r.version}. It shows on their "What helps me" screen.`); };
  const save = async () => { const r = await api(`/api/careplan/${uid}`, { goal: { ...g, title: `${g.title}, ${g.frequency}` }, note: "added goal" }); setMsg(`Saved as plan v${r.version}. It now shows on their care plan, re-ranks recommendations and Nia will pick it up next call.`); api(`/api/careplan/${uid}`).then(setD); };
  return <div className="desk"><Banner who="Care" on="Alerts" /><main className="dmain">
    <div className="k">Update care plan · {d?.name}</div><h1 className="serif" style={{ fontSize: 40, margin: "6px 0 18px" }}>Your change flows into their goals, content and Nia.</h1>
    <div className="grid2"><section className="panel" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <label>Goal, in words they'll see<input value={g.title} onChange={(e) => setG({ ...g, title: e.target.value })} /></label>
      <label>How often<input value={g.frequency} onChange={(e) => setG({ ...g, frequency: e.target.value })} /></label>
      <label>Why (shown to them)<textarea rows={2} value={g.why} onChange={(e) => setG({ ...g, why: e.target.value })} /></label>
      <label>Link content<select value={g.content} onChange={(e) => setG({ ...g, content: e.target.value })}>{d?.library?.map((i: any) => <option key={i.id} value={i.id}>{i.title}</option>)}</select></label>
      <button className="btn p" onClick={save}>Save as new plan version</button>{msg && <div className="panel" style={{ background: "rgba(143,179,154,.18)" }}>{msg}</div>}
      <button className="btn s" onClick={() => nav(-1)}>Back</button>
      <div className="k" style={{ marginTop: 14 }}>If a rough week comes · written with them, shown on their "What helps me"</div>
      <label>Early signs, in their words<input value={pb.signs} onChange={(e) => setPb({ ...pb, signs: e.target.value })} placeholder="Sleep under 5 hours, skipping lunch" /></label>
      <label>Their plan<input value={pb.plan} onChange={(e) => setPb({ ...pb, plan: e.target.value })} placeholder="Walk after lunch, wind-down at 10:30" /></label>
      <label>Who to call<input value={pb.who} onChange={(e) => setPb({ ...pb, who: e.target.value })} placeholder="Priya · Nia anytime" /></label>
      <button className="btn s" onClick={savePb}>Save rough-week plan</button>{pbMsg && <div className="small" role="status" style={{ color: "#CFE6D4" }}>{pbMsg}</div>}</section>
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
    {log.map((m, i) => <div key={i} style={{ margin: "10px 0" }}><b>{m.q}</b><div style={{ margin: "4px 0", color: m.refused ? "#F6B3A6" : undefined }}><Rich text={m.a} /></div></div>)}
    <div style={{ display: "flex", gap: 8, flexWrap: "wrap", margin: "8px 0" }}>{["Which team needs attention?", "Is support use going up?", "What should we try next month?"].map((s) => <button key={s} className="pill" disabled={busy} onClick={() => ask(s)}>{s}</button>)}</div>
    <form onSubmit={(e) => { e.preventDefault(); ask(q); }} style={{ display: "flex", gap: 8 }}><input aria-label="Your question" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ask about trends or teams. Never about a person." style={{ flex: 1 }} /><button className="btn p" disabled={busy}>{busy ? "Thinking…" : "Ask"}</button></form></div>;
}

export function HR() {
  const [d, err] = useEvery(() => api("/api/hr/overview"), 60000);
  const idx: [string, number][] = d?.index || [["Jun", 52], ["Jul", 54], ["Aug", 57], ["Sep", 61], ["Oct", 64], ["Nov", 68]];
  const sup: [string, string][] = d?.supported || [["Nia only", "71%"], ["Counsellor", "24%"], ["Urgent help", "5%"]];
  return <div className="desk"><Banner who="HR" on="Overview" /><main className="dmain">
    <div className="panel" style={{ background: "rgba(143,179,154,.18)", boxShadow: "none" }}>Aggregates only. Groups under 10 people are hidden. Crisis details never appear here.</div>
    {err && <div className="err" style={{ marginTop: 10 }}>{err}</div>}
    <div className="k" style={{ marginTop: 18 }}>Wellbeing overview · {d?.company || "Acme Tech"} · {d?.month || "November"}</div><h1 className="serif" style={{ fontSize: 44, margin: "6px 0 18px" }}>Your people are <em>feeling better.</em></h1>
    <div style={{ display: "flex", flexWrap: "wrap", gap: 14 }}>{(d?.kpis || [["Wellbeing index", "68", "↑ 4 since October"], ["Using support", "31%", "↑ from 6% with the EAP"], ["First session in", "1.2 days", "↓ from 9 days"], ["Show-up rate", "88%", "↑ from 75%"]]).map(([k, v, s]: string[]) => <div key={k} className="panel" style={{ flex: "1 1 200px" }}><div className="k">{k}</div><div className="big">{v}</div><div className="small" style={{ color: "#CFE6D4", marginTop: 6 }}>{s}</div></div>)}</div>
    <div className="grid2" style={{ marginTop: 14 }}><div className="panel"><div className="k">Wellbeing index · last six months</div><div style={{ display: "flex", gap: 16, alignItems: "center", flexWrap: "wrap" }}><img src={A("iso_index.webp")} alt="Isometric bars of the wellbeing index rising" style={{ flex: "1 1 240px", maxWidth: 360 }} /><table className="t" style={{ flex: "1 1 200px" }}><tbody>{idx.map(([m, v]) => <tr key={m}><td>{m}</td><td><b>{v}</b></td></tr>)}</tbody></table></div></div>
      <div className="panel"><div className="k">How people were supported</div><div style={{ display: "flex", gap: 14, alignItems: "center" }}><img src={A("iso_support.webp")} alt="" style={{ width: 110 }} /><table className="t"><tbody>{sup.map(([k, v]) => <tr key={k}><td>{k}</td><td><b>{v}</b></td></tr>)}</tbody></table></div><p style={{ fontSize: 13, color: "var(--muted)" }}>Everyone routed to urgent help reached a person. Live escalations: {d?.liveEscalations ?? "…"}.</p></div></div>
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
    <div className="k">Sessions and notes</div><h1 className="serif" style={{ fontSize: 40, margin: "6px 0 18px" }}>Nia drafts. <em>You</em> decide what goes in the record.</h1>
    {err && <div className="err">{err}</div>}
    <div className="grid2">
      <section className="panel"><div className="k">Today</div><table className="t"><tbody>
        {(d?.today || []).map((x: any) => <tr key={x.id} onClick={() => setSel(x.id)} style={{ cursor: "pointer", background: x.id === sel ? "rgba(244,196,161,.12)" : undefined }}><td>{t(x.createdAt)}</td><td><b>{x.name}</b> · {x.route === "crisis" ? "crisis handoff" : x.route === "medical" ? "medical" : "live handoff"}</td><td>{x.notesApproved ? "Done" : x.status === "closed" ? "Notes due" : x.status === "joined" ? "On call" : "Waiting"}</td></tr>)}
        {d && !d.today?.length && <tr><td>No handoffs today yet.</td></tr>}</tbody></table>
        <div className="k" style={{ marginTop: 18 }}>Upcoming sessions</div><table className="t"><tbody>
        {(d?.upcoming || []).map((b: any) => <tr key={b.id}><td>{b.whenLabel}</td><td><b>{b.counsellor}</b> · video, {b.mins || 50} min</td><td>{b.by === "nia" ? "Booked by Nia" : "Booked by employee"}</td></tr>)}
        {d && !d.upcoming?.length && <tr><td>No sessions booked.</td></tr>}</tbody></table>
        <VoiceCaseload /></section>
      <section className="panel">{!a ? <p>Pick a conversation on the left.</p> : <>
        <div className="k">Handoff notes · {a.name} · {t(a.createdAt)}</div>
        {!n ? <><p style={{ color: "var(--muted)" }}>Nia can draft notes from the transcript and her context card. Nothing goes in the record until you approve it.</p><button className="btn p" disabled={busy} onClick={draft}>{busy ? "Drafting…" : "Draft notes with Nia"}</button></>
          : <div style={{ display: "flex", flexDirection: "column", gap: 10, marginTop: 8 }}><div style={{ fontSize: 13, color: "var(--muted)" }}>{a.notesApproved ? "In the record" : "Draft by Nia from the transcript. Edit anything."}</div>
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
  const In = ({ k, l, s = "" }: { k: keyof typeof v; l: string; s?: string }) => <label style={{ display: "block", marginBottom: 10 }}><span style={{ fontSize: 13, fontWeight: 600 }}>{l}{s && <span style={{ color: "var(--muted)", fontWeight: 400 }}> · {s}</span>}</span><input type="number" value={v[k]} onChange={u(k)} /></label>;
  return <div className="desk"><Banner who="HR" on="Business impact" /><main className="dmain">
    <div className="k">Acme Tech · aggregates only</div><h1 className="serif" style={{ fontSize: 40, margin: "6px 0 18px" }}>What poor mental health <em style={{ color: "#F6B3A6" }}>costs</em>, and what you get back</h1>
    <div className="grid2">
      <section className="panel"><div className="k">Your inputs</div>
        {In({ k: "employees", l: "Employees" })}{In({ k: "ctc", l: "Average annual cost to company (₹)" })}{In({ k: "attrition", l: "Annual attrition", s: "%" })}{In({ k: "replace", l: "Cost to replace one employee", s: "months of salary" })}
        <details><summary style={{ cursor: "pointer", fontWeight: 600, margin: "6px 0 10px" }}>Assumptions (editable)</summary>
          {In({ k: "affected", l: "Employees affected by poor mental health", s: "%" })}{In({ k: "absent", l: "Extra days absent per affected employee", s: "days/yr" })}{In({ k: "presentee", l: "Productivity lost while at work (affected)", s: "%" })}{In({ k: "attributable", l: "Share of attrition linked to mental health", s: "%" })}{In({ k: "effect", l: "Reduction with MindSukh", s: "% of that cost" })}{In({ k: "price", l: "MindSukh price per employee per year (₹)" })}</details>
        <p style={{ fontSize: 13, color: "var(--muted)" }}>Method: absenteeism, lost productivity and attrition, the same three cost lines as the Deloitte India estimate. Every assumption is shown and editable.</p></section>
      <section className="panel ink"><div className="k">Estimated yearly impact</div>
        <div style={{ display: "grid", gap: 10, marginTop: 10 }}>{[["Current cost of poor mental health", inr(cost)], ["· absenteeism", inr(absenteeism)], ["· lost productivity", inr(presenteeism)], ["· attrition", inr(attrition)], ["MindSukh cost", inr(mind)], ["Avoided absenteeism, productivity loss and attrition", inr(avoided)]].map(([l, x]) => <div key={l} style={{ display: "flex", justifyContent: "space-between", borderBottom: "1px solid rgba(251,246,240,.15)", paddingBottom: 8, opacity: l.startsWith("·") ? 0.75 : 1 }}><span>{l}</span><b>{x}</b></div>)}</div>
        <div className="serif" style={{ fontSize: 64, marginTop: 14 }}>{mind ? (avoided / mind).toFixed(1) : "–"}×</div><div>estimated return on sample inputs</div>
        <div style={{ display: "flex", gap: 8, alignItems: "flex-end", height: 120, marginTop: 16 }}><div style={{ flex: 1, background: "rgba(251,246,240,.35)", height: `${Math.min(100, 100 * mind / Math.max(mind, avoided))}%`, borderRadius: 8 }} /><div style={{ flex: 1, background: "var(--peach)", height: `${Math.min(100, 100 * avoided / Math.max(mind, avoided))}%`, borderRadius: 8 }} /></div>
        <div style={{ display: "flex", gap: 8, fontSize: 13 }}><span style={{ flex: 1 }}>MindSukh cost · 1.0×</span><span style={{ flex: 1 }}>Avoided cost · {mind ? (avoided / mind).toFixed(1) : "–"}×</span></div>
        <button className="btn s" style={{ marginTop: 14 }} onClick={() => print()}>Download for finance (PDF)</button></section>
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
  const tone = (n: number) => (n >= 2 ? "#F6B3A6" : n === 1 ? "#F4C4A1" : "#CFE6D4");
  const english = v.language === "en";
  return <div className="panel" style={{ borderLeft: "3px solid var(--peach)" }}>
    <div className="k">Voice research signal · Kintsugi DAM · clinicians only</div>
    <div style={{ display: "grid", gap: 6, margin: "8px 0" }}>
      <div><b style={{ color: tone(v.depression) }}>Depression:</b> {dep}</div>
      <div><b style={{ color: tone(v.anxiety) }}>Anxiety:</b> {anx}</div>
    </div>
    <div style={{ fontSize: 13, color: "var(--muted)", lineHeight: 1.45 }}>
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
    <div style={{ fontSize: 12, color: "var(--muted)", marginTop: 6 }}>↑ = higher PHQ-9 / GAD-7 range from voice. A research signal for your judgement, not a diagnosis; English-trained, unvalidated for Hindi and Hinglish.</div>
  </>;
}


const when = (x?: number) => (x ? new Date(x * 1000).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "");
const MOODC: Record<string, string> = { calm: "Calm", okay: "Okay", low: "Low", stressed: "Stressed", good: "Good", great: "Great" };
const SLEEPC: Record<string, string> = { under5: "<5 h", "5-6": "5–6 h", "6-7": "6–7 h", "7-8": "7–8 h", "8plus": "8+ h", over8: "8+ h" };

/** Caseload: every employee who has talked to Nia, most recent first. */
export function People() {
  const [d, err] = useEvery(() => api("/api/console/people"), 15000);
  return <div className="desk"><Banner who="Care" on="People" /><main className="dmain">
    <div className="k">Your caseload</div><h1 className="serif" style={{ fontSize: 40, margin: "6px 0 18px" }}>Everyone, <em>over time.</em></h1>
    {err && <div className="err">{err}</div>}
    <section className="panel"><table className="t"><tbody>
      <tr><td><b>Person</b></td><td><b>Last talked</b></td><td><b>Episodes</b></td><td><b>Crisis</b></td><td><b>Open</b></td></tr>
      {(d?.people || []).map((p: any) => <tr key={p.uid}><td><Link to={`/console/person/${p.uid}`}><b>{p.name}</b></Link></td><td>{when(p.lastAt)}</td><td>{p.episodes}</td><td style={{ color: p.crisis ? "#F6B3A6" : undefined }}>{p.crisis}</td><td>{p.open}</td></tr>)}
      {d && !d.people?.length && <tr><td>No conversations yet.</td></tr>}
    </tbody></table></section></main></div>;
}

/** One person's persistent record for their counsellor: episodes, conversations, check-ins, safety backstop hits,
 *  voice signals, plan and Nia's running summary. Counsellors only; never HR, never the employee. */
export function Person() {
  const { uid = "" } = useParams(); const [d, err] = useEvery(() => api(`/api/console/person/${uid}`), 60000, [uid]);
  const [sum, setSum] = useState<any>(null); const [busy, setBusy] = useState(false);
  const summarise = async () => { setBusy(true); try { setSum(await api(`/api/console/person/${uid}/summary`, {})); } finally { setBusy(false); } };
  if (!d) return <div className="desk"><Banner who="Care" on="People" /><main className="dmain">{err ? <div className="err">{err}</div> : "Loading…"}</main></div>;
  const c = d.counts, p = d.person, s = sum || d.summary;
  const Stat = ({ n, l, red }: { n: any; l: string; red?: boolean }) => <div className="panel" style={{ padding: "16px 18px" }}><div className="k">{l}</div><div className="big" style={{ fontSize: 48, color: red ? "#F6B3A6" : undefined }}>{n}</div></div>;
  const SL: Record<string, number> = { under5: 4.5, "5-6": 5.5, "6-7": 6.5, "7-8": 7.5, "8plus": 8.5, over8: 8.5 };
  const rows = [...(d.checkins || [])].reverse(); const X = (i: number) => 30 + (i * 600) / Math.max(1, rows.length - 1);
  const line = (f: (r: any) => number | null) => rows.map((r: any, i: number) => { const v = f(r); return v == null ? "" : `${X(i)},${140 - v * 12}`; }).filter(Boolean).join(" ");
  return <div className="desk"><Banner who="Care" on="People" /><main className="dmain">
    <div className="k">Person record · counsellors only · <Link to={`/console/plan/${uid}`}>Edit care plan ›</Link></div>
    <h1 className="serif" style={{ fontSize: 40, margin: "6px 0 6px" }}>{p.name}</h1>
    <div style={{ color: "var(--muted)", marginBottom: 16 }}>{p.company} · with MindSukh since {when(p.since).split(",")[0]} · talks in {{ en: "English", hi: "Hindi", mixed: "Hindi + English" }[p.language as "en"] || "—"}{p.focusAreas?.length ? ` · focus: ${p.focusAreas.join(", ")}` : ""}</div>
    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(130px,1fr))", gap: 10, marginBottom: 14 }}>
      <Stat n={c.episodesTotal} l="Episodes (a person was paged)" /><Stat n={c.episodes.crisis} l="Crisis episodes" red={c.episodes.crisis > 0} />
      <Stat n={c.leftDuringCrisis} l="Left during a crisis" red={c.leftDuringCrisis > 0} /><Stat n={c.conversations.call} l="Nia calls" />
      <Stat n={c.conversations.chat} l="Nia chats" /><Stat n={c.checkins} l="Check-ins (30 days)" />
      <Stat n={c.keywordHits} l="Keyword backstop hits" red={c.keywordHits > 0} /><Stat n={c.bookings} l="Sessions booked" />
    </div>
    <section className="panel ink" style={{ marginBottom: 14 }}><div className="k" style={{ color: "#F4C4A1" }}>Start where you left off · Nia's running summary{s?.at ? ` · ${when(s.at)}` : ""}</div>
      <p className="serif" style={{ fontSize: 19, lineHeight: 1.4, margin: "8px 0" }}>{s?.text || "No summary yet. Nia can write one from everything below."}</p>
      <button className="btn s" disabled={busy} onClick={summarise}>{busy ? "Writing…" : s ? "Refresh summary" : "Summarise with Nia"}</button></section>
    {rows.length > 1 && <section className="panel" style={{ marginBottom: 14 }}><div className="row" style={{ justifyContent: "space-between" }}><div className="k">Check-ins · last 30 days</div><span className="small muted"><b style={{ color: "#CFE6D4" }}>━</b> Sleep (h) &nbsp; <b style={{ color: "#F4C4A1" }}>╍</b> Stress tapped (1–10)</span></div>
      <svg viewBox="0 0 660 160" style={{ width: "100%", height: "auto", marginTop: 8 }} role="img" aria-label="Sleep and stress from their check-ins over the last 30 days">
        {[20, 80, 140].map((y) => <line key={y} x1="30" x2="630" y1={y} y2={y} stroke="rgba(255,255,255,.12)" />)}
        <polyline points={line((r) => SL[r.sleep] ?? null)} fill="none" stroke="#CFE6D4" strokeWidth="3" strokeLinejoin="round" />
        <polyline points={line((r) => (typeof r.stress === "number" ? r.stress : null))} fill="none" stroke="#F4C4A1" strokeWidth="2.5" strokeDasharray="6 5" strokeLinejoin="round" />
        <text x="30" y="158" fill="rgba(251,246,240,.7)" fontSize="11">{rows[0]?.day}</text><text x="630" y="158" textAnchor="end" fill="rgba(251,246,240,.7)" fontSize="11">{rows[rows.length - 1]?.day}</text></svg></section>}
    <div className="grid2">
      <section style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <div className="panel"><div className="k">Episodes</div><table className="t"><tbody>
          {d.episodes.map((e: any) => <tr key={e.id}><td>{when(e.createdAt)}</td><td><Link to={`/console/alert/${e.id}`}><b style={{ color: e.route === "crisis" || e.route === "medical" ? "#F6B3A6" : undefined }}>{(ROUTE[e.route] || ROUTE.support)[0]}</b></Link><div style={{ fontSize: 13, color: "var(--muted)" }}>{e.reason}{e.left ? " · left during the call" : ""}</div></td><td>{e.notesApproved ? "Notes in record" : e.status}</td></tr>)}
          {!d.episodes.length && <tr><td>No episodes.</td></tr>}</tbody></table></div>
        <div className="panel"><div className="k">Safety backstop · what triggered it</div>
          {d.phrases.length > 0 && <div style={{ display: "flex", gap: 6, flexWrap: "wrap", margin: "8px 0" }}>{d.phrases.map(([ph, n]: [string, number]) => <span key={ph} className="pill">“{ph}” × {n}</span>)}</div>}
          <table className="t"><tbody>{d.safety.map((e: any) => <tr key={e.id}><td>{when(e.at)}</td><td><b>{e.route}</b> · {e.by === "phrase" ? "keyword" : e.by === "model+phrase" ? "keyword + Gemini" : e.by}<div style={{ fontSize: 13, color: "var(--muted)" }}>“{e.quote}”{e.phrase ? ` · matched “${e.phrase}”` : ""}</div></td><td>{MODE[e.mode] || e.mode}</td></tr>)}
            {!d.safety.length && <tr><td>No safety flags.</td></tr>}</tbody></table></div>
        {d.voice && <VoiceResearch v={d.voice} />}
        <Heard d={d} />
        <TwoWeek runs={d.twoWeek} />
      </section>
      <section style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        {d.measures?.length > 0 && <div className="panel"><div className="k">Questionnaires · PHQ-9 and GAD-7 every two weeks</div><table className="t"><tbody>
          <tr><td><b>Date</b></td><td><b>PHQ-9</b></td><td><b>GAD-7</b></td><td><b>Question 9</b></td></tr>
          {d.measures.map((m: any) => <tr key={m.id}><td>{when(m.at).split(",")[0]}{m.split ? <div className="small muted">split · voice {m.voiceAnswers || 0} · tap {m.tapAnswers || 0}{m.imputed?.length ? ` · ${m.imputed.length} estimated` : ""}</div> : null}</td><td><b>{m.phqTotal}</b> · {m.phqBand}</td><td><b>{m.gadTotal}</b> · {m.gadBand}</td><td style={{ color: m.phq9?.[8] ? "#F6B3A6" : undefined }}>{["Not at all", "Several days", "Half the days +", "Nearly every day"][m.phq9?.[8] ?? 0]}{m.route ? ` · ${m.route} alert` : ""}</td></tr>)}</tbody></table>
          <div className="small muted" style={{ marginTop: 6 }}>Self-report. Not shown to the person as a score. Hindi wording is a draft pending clinical sign-off.</div></div>}
        {d.cbt?.length > 0 && <div className="panel"><div className="k">Exercises with Nia</div>{d.cbt.slice(0, 8).map((x: any) => <div key={x.id} className="line" style={{ borderTop: "1px solid var(--line)" }}>
          {x.kind === "thought" ? <>Thought record · “{x.thought}” → {x.balanced || "…"} <span className="muted">· {x.feeling} {x.before}{x.after != null ? ` → ${x.after}` : ""}</span></>
            : x.kind === "activity" ? <>Activity · {x.activity} <span className="muted">· {x.done == null ? x.when : x.done ? `done${x.felt ? `, ${x.felt}` : ""}` : "didn't happen"}</span></>
            : <>Parked worry · {x.worry}</>}</div>)}</div>}
        <div className="panel"><div className="k">Check-ins · last 30 days</div><table className="t"><tbody>
          <tr><td><b>Day</b></td><td><b>Mood</b></td><td><b>Stress</b></td><td><b>Sleep</b></td><td><b>Goal</b></td></tr>
          {d.checkins.map((x: any) => <tr key={x.day}><td>{x.day}</td><td>{MOODC[x.mood] || "—"}</td><td>{x.stress ?? "—"}</td><td>{SLEEPC[x.sleep] || "—"}</td><td>{x.goalDone || "—"}</td></tr>)}
          {!d.checkins.length && <tr><td>No check-ins yet.</td></tr>}</tbody></table></div>
        <div className="panel"><div className="k">Conversations</div><table className="t"><tbody>
          {d.conversations.map((x: any) => <tr key={x.id}><td>{when(x.startedAt)}</td><td>{MODE[x.mode] || (x.mode === "chat" ? "Nia chat" : x.mode)}</td><td style={{ color: x.route === "crisis" || x.route === "medical" ? "#F6B3A6" : undefined }}>{x.route}{x.routeReason ? ` · ${x.routeReason}` : ""}</td></tr>)}</tbody></table></div>
        {d.tones.length > 0 && <div className="panel"><div className="k">How they've sounded · Gemini tone reads</div><table className="t"><tbody>
          {d.tones.map((t: any, i: number) => <tr key={i}><td>{when(t.at)}</td><td>{t.tone}</td><td>energy {t.energy} · pace {t.pace}</td></tr>)}</tbody></table></div>}
        <div className="panel"><div className="k">What they've told Nia</div>{Object.entries(p.answers || {}).map(([k, v]) => <p key={k} style={{ margin: "6px 0" }}><b>{k}</b> {String(v)}</p>)}
          {d.plan?.goals?.length > 0 && <><div className="k" style={{ marginTop: 10 }}>Care plan goals</div>{d.plan.goals.map((g: any, i: number) => <p key={i} style={{ margin: "4px 0" }}>{g.title} <span style={{ color: "var(--muted)", fontSize: 13 }}>· {g.source || "plan"}</span></p>)}</>}</div>
      </section>
    </div></main></div>;
}


/** C7 · Early signs: reach out before it becomes a crisis. Draft rules, awaiting clinical sign-off. */
export function EarlySigns() {
  const [d, err] = useEvery(() => api("/api/console/signs"), 60000); const [done, setDone] = useState<Record<string, string>>({});
  const act = async (uid: string, a: string) => { await api(`/api/console/signs/${uid}/${a}`, {}); setDone((x) => ({ ...x, [uid]: a })); };
  const people = (d?.people || []) as any[]; const signs = people.filter((p) => p.signs?.length); const better = people.filter((p) => !p.signs?.length && p.improving);
  const said: Record<string, string> = { ask: "Nia's card is on their Home screen", offer: "Earlier slot offered on their Home screen", watch: "Watching", asked: "Nia's card is on their Home screen", offered: "Earlier slot offered", };
  return <div className="desk"><Banner who="Care" on="Early signs" /><main className="dmain">
    <div className="row wrap" style={{ justifyContent: "space-between", alignItems: "flex-end" }}><div><div className="eyebrow" style={{ color: "var(--peach)", letterSpacing: ".01em", textTransform: "none", fontSize: 14 }}>Early signs · from check-ins, calls and voice</div>
      <h1 className="serif" style={{ margin: "6px 0 0" }}>Reach out <em>before</em> it becomes a crisis.</h1></div><span className="pill">Rules: draft, needs clinical sign-off</span></div>
    {err && <div className="err" style={{ marginTop: 12 }}>{err}</div>}
    <div className="grid2" style={{ marginTop: 24, alignItems: "flex-start" }}>
      <section style={{ flex: "2 1 560px" }}><div className="k" style={{ marginBottom: 10 }}>Signs this week</div>
        {signs.map((p) => { const st = done[p.uid] || p.status; return <div key={p.uid} className="panel al"><span className="tag warn">{p.signs.length} sign{p.signs.length > 1 ? "s" : ""}</span>
          <div style={{ flex: "1 1 300px" }}><Link to={`/console/person/${p.uid}`}><b>{p.name}</b></Link><div className="small muted" style={{ marginTop: 4 }}>{p.signs.map((s: any) => s.text).join(" · ")}</div>{said[st] && <div className="small" style={{ marginTop: 6, color: "#CFE6D4" }}>{said[st]}</div>}</div>
          <button className="btn p" style={{ minHeight: 44 }} onClick={() => act(p.uid, "ask")}>Ask Nia to check in</button><button className="btn s" style={{ minHeight: 44 }} onClick={() => act(p.uid, "offer")}>Offer an earlier slot</button><button className="btn s" style={{ minHeight: 44 }} onClick={() => act(p.uid, "watch")}>Watch</button></div>; })}
        {d && !signs.length && <div className="panel">No early signs right now. This list updates every morning from check-ins, calls and (for people who opted in) voice research.</div>}
        {better.length > 0 && <><div className="k" style={{ margin: "22px 0 10px" }}>Getting better</div>{better.map((p) => <div key={p.uid} className="panel al"><span className="tag ok">Improving</span><div style={{ flex: "1 1 300px" }}><b>{p.name}</b> · <span className="muted">{p.improving}</span></div><Link className="btn s" style={{ minHeight: 44 }} to="/console/outcomes">Suggest stepping down</Link></div>)}</>}
      </section>
      <aside style={{ flex: "1 1 300px", display: "flex", flexDirection: "column", gap: 14 }}>
        <div className="panel ink"><div className="k">What counts as a sign</div>{(d?.rules || []).map((r: string, i: number) => <div key={r} className="fx"><span className="dot">{i + 1}</span>{r}</div>)}
          <p className="small" style={{ opacity: 0.8, margin: "10px 0 0" }}>A sign never alarms the person. The first step is always gentle: Nia's card on their Home screen, or you.</p></div>
        <div className="panel"><div className="k">This week</div><table className="t"><tbody><tr><td>Reached out early</td><td><b>{d?.week?.reached ?? "–"}</b></td></tr><tr><td>Nia or an earlier slot offered</td><td><b>{d?.week?.accepted ?? "–"}</b></td></tr></tbody></table></div>
      </aside></div></main></div>;
}

/** C8 · Outcomes: stepped care and closing the loop after every episode. */
export function Outcomes() {
  const [d, err] = useEvery(() => api("/api/console/outcomes"), 60000); const [msg, setMsg] = useState<Record<string, string>>({});
  const suggest = async (s: any, kind: string) => { await api(`/api/console/support/${s.uid}`, { kind, to: s.to, text: s.text }); setMsg((m) => ({ ...m, [s.uid]: kind === "keep" ? "Kept as is" : "Suggested to them. They choose in the app." })); };
  const step = async (fid: string, k: string) => { await api(`/api/console/followup/${fid}/${k}`, {}); };
  const TAGS: Record<string, string> = { done: "ok", due: "warn", overdue: "bad", later: "" };
  return <div className="desk"><Banner who="Care" on="Outcomes" /><main className="dmain">
    <div className="eyebrow" style={{ color: "var(--peach)", letterSpacing: ".01em", textTransform: "none", fontSize: 14 }}>Outcomes · stepped care · closing the loop</div>
    <h1 className="serif" style={{ margin: "6px 0 20px" }}>The right amount of care, <em>no more, no less.</em></h1>
    {err && <div className="err">{err}</div>}
    <div className="stats">{(d?.levels || []).map((l: any) => <div key={l.id} className="panel"><div className="k">{l.label}</div><div className="big">{l.n}</div></div>)}
      <div className="panel"><div className="k">Follow-ups open</div><div className="big" style={{ color: d?.followupsDue ? "#F6B3A6" : undefined }}>{d?.followupsDue ?? "–"}</div></div></div>
    <div className="grid2" style={{ marginTop: 20, alignItems: "flex-start" }}>
      <section><div className="k" style={{ marginBottom: 10 }}>Suggested changes · you decide</div>
        {(d?.suggestions || []).map((s: any) => <div key={s.uid} className="panel al"><span className={"tag " + (s.kind === "down" ? "ok" : s.kind === "up" ? "warn" : "")}>{s.kind === "down" ? "Step down" : s.kind === "up" ? "Step up" : "Keep"}</span>
          <div style={{ flex: "1 1 240px" }}><Link to={`/console/person/${s.uid}`}><b>{s.name}</b></Link> · {s.kind === "down" ? "fortnightly sessions" : "psychiatrist review"}<div className="small muted" style={{ marginTop: 4 }}>{s.text}</div>{(msg[s.uid] || (s.status && s.status !== "new")) && <div className="small" style={{ marginTop: 6, color: "#CFE6D4" }}>{msg[s.uid] || { offered: "Waiting for their answer", accepted: "They agreed", kept: "They chose to keep things as they are" }[s.status as "offered"]}</div>}</div>
          {!s.status && !msg[s.uid] && <><button className="btn p" style={{ minHeight: 44 }} onClick={() => suggest(s, s.kind)}>{s.kind === "down" ? "Suggest to them" : "Refer for review"}</button><button className="btn s" style={{ minHeight: 44 }} onClick={() => suggest(s, "keep")}>Keep</button></>}</div>)}
        {d && !d.suggestions?.length && <div className="panel">No changes to suggest. People appear here after four good weeks (step down) or when things aren't shifting (step up).</div>}</section>
      <section><div className="k" style={{ marginBottom: 10 }}>Closing the loop · after every crisis or medical episode</div>
        {(d?.followups || []).map((f: any) => <div key={f.id} className={"panel al" + (f.state.steps.some((s: any) => s.status === "overdue") ? " red" : "")}>
          <div style={{ flex: "1 1 180px" }}><b>{f.name}</b> · <span className="muted">{f.route} {when(f.closedAt).split(",")[0]}</span>{f.answer && <div className="small" style={{ marginTop: 4, color: f.answer === "worse" ? "#F6B3A6" : "#CFE6D4" }}>Said they feel {f.answer}</div>}</div>
          {f.state.steps.map((s: any) => <button key={s.id} className={"tag " + TAGS[s.status]} style={{ border: "none", cursor: s.status === "done" ? "default" : "pointer" }} disabled={s.status === "done"} title={s.status === "done" ? "Done" : "Mark done"} onClick={() => step(f.id, s.id)}>{s.label}{s.status === "done" ? " ✓" : s.status === "overdue" ? " · overdue" : s.dueLabel ? ` · ${s.dueLabel}` : ""}</button>)}</div>)}
        {d && !d.followups?.length && <div className="panel">No open follow-ups.</div>}
        <div className="panel ink small" style={{ lineHeight: 1.55 }}><div className="k" style={{ marginBottom: 6 }}>Rule</div>Every crisis or medical episode gets a 24-hour check-in, a counsellor call and a day-7 plan review. A follow-up stays open until all three are done; "worse" at the check-in pages a counsellor straight away.</div></section>
    </div></main></div>;
}

/** H4 · Patterns, not people: weekly stress by team, groups of 10+ only, with things HR can change. */
export function Patterns() {
  const [d, err] = useEvery(() => api("/api/hr/patterns"), 300000);
  const w: (number | null)[] = d?.weeks || []; const vals = w.filter((x): x is number => x != null); const mx = Math.max(10, ...vals);
  const pts = w.map((v, i) => (v == null ? null : [30 + (i * 600) / Math.max(1, w.length - 1), 140 - (v / mx) * 120] as [number, number])).filter(Boolean) as [number, number][];
  return <div className="desk"><Banner who="HR" on="Patterns" /><main className="dmain">
    <div className="panel row" style={{ padding: "10px 16px", fontSize: 13, background: "rgba(244,196,161,.12)" }}><Ic.lock />Aggregates only. Groups under 10 people are hidden. Crisis details never appear here.</div>
    <div className="eyebrow" style={{ color: "var(--peach)", letterSpacing: ".01em", textTransform: "none", fontSize: 14, marginTop: 22 }}>Workplace patterns · {d?.team || "your teams"} · last 6 months{d?.sample ? " · sample data" : ""}</div>
    <h1 className="serif" style={{ margin: "6px 0 20px" }}>Some stress is <em>the calendar's fault.</em></h1>
    {err && <div className="err">{err}</div>}
    <div className="stats">{(d?.stats || []).map(([k, v, s]: string[]) => <div key={k} className="panel"><div className="k">{k}</div><div className="big">{v}</div><div className="small" style={{ color: "#CFE6D4", marginTop: 6 }}>{s}</div></div>)}</div>
    <div className="grid2" style={{ marginTop: 16, alignItems: "stretch" }}>
      <section className="panel" style={{ flex: "2 1 600px" }}><div className="k">{d?.team || "Team"} · average stress by week{d?.people ? ` · ${d.people} people` : ""}</div>
        {pts.length > 1 ? <svg viewBox="0 0 660 160" style={{ width: "100%", height: "auto", marginTop: 10 }} role="img" aria-label={d?.peaks || "Weekly stress"}>
          {[20, 80, 140].map((y) => <line key={y} x1="30" x2="630" y1={y} y2={y} stroke="rgba(255,255,255,.12)" />)}
          {pts.map(([x, y], i) => (w.filter((v) => v != null)[i] as number) >= (vals.slice().sort((a, b) => a - b)[Math.floor(vals.length / 2)] * 1.5) ? <rect key={i} x={x - 9} y="16" width="18" height="128" fill="rgba(224,122,104,.16)" /> : null)}
          <polyline points={pts.map((p) => p.join(",")).join(" ")} fill="none" stroke="#CFE6D4" strokeWidth="3" strokeLinejoin="round" /></svg> : <p className="muted">Not enough team data yet. Teams appear once 10 or more people check in each week.</p>}
        {d?.peaks && <p style={{ margin: "8px 0 0" }}>{d.peaks}</p>}</section>
      <aside className="panel ink" style={{ flex: "1 1 320px" }}><div className="k">Things HR can change</div>{(d?.levers || []).map((l: string, i: number) => <div key={l} className="fx"><span className="dot">{i + 1}</span>{l}</div>)}
        <p className="small" style={{ opacity: 0.8, margin: "10px 0 0" }}>From team aggregates only. Ask the HR agent on Overview to plan any of these, then watch the effect in Business impact.</p></aside>
    </div></main></div>;
}


const PHQ_ITEMS = ["Interest", "Low mood", "Sleep", "Energy", "Appetite", "Self-worth", "Concentration", "Slowed / restless", "Death or self-harm"];
const GAD_ITEMS = ["Nervous", "Can't stop worrying", "Worry about many things", "Trouble relaxing", "Restless", "Irritable", "Afraid"];
/** What Nia heard: Gemini's reading of PHQ-9 / GAD-7 symptoms from the person's own words, beside voice and questionnaire. */
function Heard({ d }: { d: any }) {
  const h = d.heard?.[0]; const m = d.measures?.[0]; const v = d.voice;
  if (!h && !m && !v) return null;
  const items = (xs: any[], names: string[]) => xs.map((x, i) => x.score >= 0 && <tr key={names[i]}><td>{names[i]}</td><td><b>{x.score}</b></td><td className="small muted">{x.evidence ? `“${x.evidence}”` : ""}</td></tr>);
  return <div className="panel"><div className="k">What Nia heard · voice · questionnaire</div>
    <table className="t" style={{ marginTop: 8 }}><tbody>
      <tr><td><b>Source</b></td><td><b>Depression</b></td><td><b>Anxiety</b></td></tr>
      {h && <tr><td>Words · {MODE[h.mode] || h.mode} {when(h.at).split(",")[0]}</td><td>{h.phqHeard} from {h.phqItems} of 9 symptoms</td><td>{h.gadHeard} from {h.gadItems} of 7</td></tr>}
      {v && <tr><td>Voice · Kintsugi DAM</td><td>{band(v.depression)}</td><td>{band(v.anxiety)}</td></tr>}
      {m && <tr><td>Questionnaire · {when(m.at).split(",")[0]}</td><td>PHQ-9 {m.phqTotal} · {m.phqBand}</td><td>GAD-7 {m.gadTotal} · {m.gadBand}</td></tr>}</tbody></table>
    {h && <details style={{ marginTop: 10 }}><summary style={{ cursor: "pointer" }} className="small">Symptoms Nia heard, with their words</summary><table className="t"><tbody>{items(h.phq9, PHQ_ITEMS)}{items(h.gad7, GAD_ITEMS)}</tbody></table></details>}
    <div className="small muted" style={{ marginTop: 8 }}>Words and voice are research signals for your judgement, never a diagnosis, and never shown to the person.</div></div>;
}

const RUN_STATUS: Record<string, string> = { screen: "short screen in progress", full: "in progress", done: "short screen only", scored: "scored", incomplete: "not finished in 4 days" };
/** The two-week check inside the daily check-in: every answer, how it was given, the person's words, Gemini's "why"
 *  and the DAM voice reading from the same days. The score is only what the person chose or confirmed. */
function TwoWeek({ runs }: { runs?: any[] }) {
  const r = runs?.[0]; if (!r) return null;
  const s = r.screen; const m = r.measure; const voice = r.answers.filter((a: any) => a.via === "voice").length;
  const how = (a: any) => <span className="pill" style={a.via === "voice" ? { background: "rgba(143,179,154,.22)", color: "#CFE6D4" } : { background: "rgba(255,255,255,.1)" }}>{a.via === "voice" ? "Voice ✓" : "Tap"}</span>;
  return <div className="panel"><div className="k">Two-week check · {when(r.startedAt).split(",")[0]} · {RUN_STATUS[r.status] || r.status}{r.days > 1 ? ` · split over ${r.days} check-ins` : ""}</div>
    <div className="row wrap" style={{ gap: 8, marginTop: 10 }}>
      {s && <span className="pill" style={{ background: s.positive ? "rgba(244,196,161,.18)" : "rgba(143,179,154,.22)" }}>PHQ-2 {s.phq2} · GAD-2 {s.gad2} · {s.positive ? "positive" : "negative"}</span>}
      {m && <span className="pill">PHQ-9 {m.phqTotal} · {m.phqBand}</span>}{m && <span className="pill">GAD-7 {m.gadTotal} · {m.gadBand}</span>}
      <span className="pill">voice {voice} · tap {r.answers.length - voice}</span>
      {r.paused && <span className="pill" style={{ background: "rgba(224,122,104,.22)", color: "#F6B3A6" }}>Paused · question 9 · {r.route} alert</span>}
      {m?.imputed?.length > 0 && <span className="pill">{m.imputed.length} answer estimated from the rest</span>}</div>
    <table className="t" style={{ marginTop: 10 }}><tbody><tr><td><b>Question · last 2 weeks</b></td><td><b>Answer</b></td><td><b>How</b></td><td><b>What they said · why</b></td></tr>
      {r.answers.map((a: any) => <tr key={a.id}><td>{a.q}</td><td><b>{a.answer}</b></td><td>{how(a)}</td><td className="small">{a.said ? <span className="muted">“{a.said}”</span> : null}{a.why ? <div>{a.why}</div> : null}{a.disagree ? <div style={{ color: "#F4C4A1", fontWeight: 600 }}>⚑ Answer and words disagree</div> : null}</td></tr>)}</tbody></table>
    {r.dam && <div className="small" style={{ marginTop: 10 }}>Voice while answering · Kintsugi DAM: depression {band(r.dam.depression)}, anxiety {band(r.dam.anxiety)} · {r.dam.clips} clip{r.dam.clips > 1 ? "s" : ""}</div>}
    <div className="small muted" style={{ marginTop: 8 }}>The score uses only what the person chose or confirmed. Gemini's notes and the voice reading are context for you, never a diagnosis, and never change the score.</div></div>;
}

/** Research tab: how many paired samples MindSukh has for its own model, and how voice and words agree with the questionnaires. */
export function Research() {
  const [d, err] = useEvery(() => api("/api/console/research"), 60000);
  const pct = (x?: number | null) => (x == null ? "–" : `${Math.round(x * 100)}%`);
  const Row = ({ label, b }: { label: string; b: any }) => <tr><td>{label}</td>{["voiceDepression", "voiceAnxiety", "wordsDepression"].map((k) => <td key={k}>{b?.[k]?.n ? <>{pct(b[k].sensitivity)} / {pct(b[k].specificity)} <span className="muted small">· n {b[k].n}</span></> : <span className="muted">–</span>}</td>)}</tr>;
  return <div className="desk"><Banner who="Care" on="Research" /><main className="dmain">
    <div className="eyebrow" style={{ color: "var(--peach)", letterSpacing: ".01em", textTransform: "none", fontSize: 14 }}>Research · MindSukh's own voice + words model</div>
    <h1 className="serif" style={{ margin: "6px 0 20px" }}>Building it <em>honestly</em>, one consented clip at a time.</h1>
    {err && <div className="err">{err}</div>}
    <div className="stats">{[["Paired samples", d?.pairs, `target ${d?.target?.pairs ?? 3000}`], ["People in pairs", d?.people, `target ${d?.target?.people ?? 1000}`], ["Clips kept", d?.clips, `${d?.keepingClips ?? 0} people opted in`], ["Questionnaires", d?.questionnaires, "PHQ-9 + GAD-7"]].map(([k, v, s]) =>
      <div key={k as string} className="panel"><div className="k">{k}</div><div className="big">{v ?? "–"}</div><div className="small" style={{ color: "#CFE6D4", marginTop: 6 }}>{s}</div></div>)}</div>
    <section className="panel" style={{ marginTop: 16 }}><div className="k">Agreement with the questionnaire at the clinical cut-off (PHQ-9 ≥ 10, GAD-7 ≥ 10) · sensitivity / specificity</div>
      <table className="t" style={{ marginTop: 8 }}><tbody><tr><td><b>Group</b></td><td><b>Voice · depression</b></td><td><b>Voice · anxiety</b></td><td><b>Words · depression</b></td></tr>
        <Row label="Everyone" b={d?.overall} />
        {Object.entries(d?.groups || {}).flatMap(([g, vals]: [string, any]) => Object.entries(vals).map(([v, b]) => <Row key={g + v} label={`${{ language: "Language", gender: "Gender", ageBand: "Age" }[g as "language"]} · ${v}`} b={b} />))}
      </tbody></table>
      <p className="small muted" style={{ marginTop: 10 }}>A clip and a questionnaire are paired when they're within 3 days of each other. Small groups swing a lot: read nothing into n under 30. Raw pairs go to BigQuery (voice_pairs) every night for training.</p></section>
  </main></div>;
}
