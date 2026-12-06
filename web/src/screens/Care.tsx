import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, config, logout, me, type Me } from "../lib/api";
import { Phone, Top, Dock, Ic, A, COVERS } from "../ui";

const TAG: Record<string, [string, string]> = { counsellor: ["PRIYA", "rgba(143,179,154,.28)"], you: ["YOU", "rgba(251,246,240,.16)"], nia: ["NIA", "rgba(244,196,161,.24)"] };
const tagFor = (g: any) => (g.source === "counsellor" ? [(g.by || "Priya").split(" ")[0].toUpperCase(), TAG.counsellor[1]] : TAG[g.source] || TAG.you);
const qs = () => new URLSearchParams(location.search);

function Avatar({ i, size = 52 }: { i: string; size?: number }) {
  return <div className="av serif" style={{ width: size, height: size, fontSize: size * 0.38, background: "var(--forest)", color: "var(--peach)", border: "1px solid rgba(255,255,255,.2)", fontStyle: "italic" }}>{i}</div>;
}

function SessionCard({ b, label, onCancel }: { b: any; label?: string; onCancel?: () => void }) {
  return <div className="glass">
    {label && <div className="eyebrow" style={{ marginBottom: 10 }}>{label}</div>}
    <div className="row"><Avatar i={b.initials || "PM"} /><div className="grow"><div className="serif" style={{ fontSize: 22 }}>{b.counsellor}</div><div className="small muted">{b.title} · {b.years} yrs</div></div></div>
    <div className="row small" style={{ justifyContent: "space-between", padding: "12px 0 8px", borderTop: "1px solid var(--line)", marginTop: 12 }}><span className="muted">When</span><b>{b.when}</b></div>
    <div className="row small" style={{ justifyContent: "space-between", paddingTop: 8, borderTop: "1px solid var(--line)" }}><span className="muted">Mode</span><b>Video · {b.mins || 50} min</b></div>
    {onCancel && <button className="link small" style={{ marginTop: 10 }} onClick={onCancel}>Cancel this session</button>}
  </div>;
}

/** 10 · After the call: what Nia actually did in this conversation. */
export function Summary() {
  const nav = useNavigate(); const sid = qs().get("sid") || ""; const [d, setD] = useState<any>(null); const [feel, setFeel] = useState("");
  useEffect(() => { if (sid) api(`/api/sessions/${sid}/summary`).then(setD).catch(() => setD({ actions: [], minutes: 0 })); else api("/api/bookings/next").then((r) => setD({ actions: [], upcoming: r.booking })); }, [sid]);
  const cancel = async (id: string) => { if (!confirm("Cancel this session? You can book again any time.")) return; await api(`/api/bookings/${id}/cancel`, {}).catch(() => {}); setD((x: any) => ({ ...x, booking: x.booking?.id === id ? null : x.booking, upcoming: x.upcoming?.id === id ? null : x.upcoming })); };
  const shown = d?.booking || d?.upcoming;
  const send = (v: string) => { setFeel(v); if (sid) api(`/api/sessions/${sid}/feel`, { value: v }).catch(() => {}); };
  const acts = d?.actions || [];
  return <Phone bg="sky"><Top title={<span className="pill">After your conversation{d?.minutes ? ` · ${d.minutes} min` : ""}</span>} right={<Link className="icb" to="/home" aria-label="Close"><Ic.x /></Link>} />
    <div className="scroll">
      <h1 className="serif" style={{ fontSize: 34, margin: "0 0 4px" }}>{acts.length ? <>Nia took <em>care</em> of it.</> : <>Thanks for <em>talking.</em></>}</h1>
      <div className="glass">{acts.length ? acts.map((a: any, i: number) => <div key={i} className="row" style={{ alignItems: "flex-start", padding: "8px 0" }}><span className="av" style={{ width: 26, height: 26, background: "rgba(143,179,154,.25)", color: "#BFE0C8" }}><Ic.check /></span><div className="grow"><b style={{ fontWeight: 500 }}>{a.title}</b><div className="small muted">{a.sub}</div></div></div>)
        : <p className="muted" style={{ margin: 0 }}>Nia listened. Nothing needed saving this time, and that's fine. Anything you agree next time goes straight into your plan.</p>}</div>
      {d?.booking && <SessionCard b={d.booking} label="Booked in this conversation" onCancel={() => cancel(d.booking.id)} />}
      {!d?.booking && d?.upcoming && <SessionCard b={d.upcoming} label="Already booked earlier" onCancel={() => cancel(d.upcoming.id)} />}
      <div className="glass"><div className="eyebrow">How do you feel now?</div><div className="row" style={{ marginTop: 10 }}>{["Better", "Same", "Worse"].map((x) => <button key={x} className={"chip grow" + (feel === x ? " on" : "")} aria-pressed={feel === x} onClick={() => send(x)}>{x}</button>)}</div>
        {feel === "Worse" && <p className="small" style={{ margin: "10px 0 0" }}>Thank you for saying so. <Link to="/match">Talk to a counsellor sooner</Link> or <Link to="/call">talk to Nia again</Link>.</p>}</div>
    </div>
    <div className="foot"><div className="row"><button className="btn p grow" onClick={() => nav("/plan")}>See my plan</button>{shown ? <Link className="btn s grow" to={`/match?reschedule=${shown.id}`}>Reschedule</Link> : <Link className="btn s grow" to="/match">Book a session</Link>}</div>
      <div className="row small muted"><Ic.lock />Only you and your counsellor see this. Your employer sees anonymised totals.</div></div>
  </Phone>;
}

/** 19 · Counsellor match and booking. */
export function Match() {
  const nav = useNavigate(); const re = qs().get("reschedule") || ""; const [d, setD] = useState<any>(null);
  const [pick, setPick] = useState<Record<string, string>>({}); const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  useEffect(() => { api("/api/counsellors").then((r) => { setD(r); const p: Record<string, string> = {}; r.counsellors.forEach((c: any) => { if (c.slots[1] || c.slots[0]) p[c.id] = (c.slots[1] || c.slots[0]).id; }); setPick(p); }).catch((e) => setErr(e.message)); }, []);
  const book = async (c: any) => { setBusy(true); setErr(""); try { await api("/api/bookings", { counsellorId: c.id, slotId: pick[c.id], reschedule: re }); nav("/session"); } catch (e: any) { setErr(e.message); setBusy(false); } };
  return <Phone bg="ridge"><Top back={true} title={<span className="pill">{re ? "Reschedule" : "Your counsellors"}</span>} />
    <div className="scroll tiles">
      <h1 className="serif span" style={{ fontSize: 32, margin: 0 }}>Matched to <em>you</em>, covered by your plan</h1>
      {err && <div className="err span">{err}</div>}
      {d?.counsellors.map((c: any, idx: number) => { const s = c.slots.find((x: any) => x.id === pick[c.id]);
        return <div key={c.id} className="glass" style={idx === 0 ? { borderColor: "rgba(244,196,161,.45)" } : undefined}>
          <div className="row"><Avatar i={c.initials} /><div className="grow"><div className="serif" style={{ fontSize: 21 }}>{c.name}</div><div className="small muted">{c.title} · {c.years} yrs · {c.languages.join(", ")}</div></div>
            {c.referral ? <span className="pill">On referral</span> : <span className="pill" style={idx === 0 ? { background: "rgba(143,179,154,.3)", color: "#D7EEDC" } : undefined}>{c.match}%{idx === 0 ? " match" : ""}</span>}</div>
          {idx === 0 && <p className="small muted" style={{ margin: "10px 0 0" }}>Why: {c.why}</p>}
          {!c.referral && <><div className="row" style={{ marginTop: 12, gap: 8 }}>{c.slots.map((sl: any) => <button key={sl.id} className={"chip grow" + (pick[c.id] === sl.id ? " on" : "")} style={{ minHeight: 44, fontSize: 13 }} aria-pressed={pick[c.id] === sl.id} onClick={() => setPick((p) => ({ ...p, [c.id]: sl.id }))}>{sl.short}</button>)}</div>
            {(idx === 0 || pick[c.id] !== (c.slots[1] || c.slots[0])?.id) && s && <button className="btn p" style={{ width: "100%", marginTop: 12 }} disabled={busy} onClick={() => book(c)}>{re ? "Move to" : "Book"} {s.label.replace(",", "")}</button>}</>}
          {c.referral && <p className="small muted" style={{ margin: "10px 0 0" }}>Your counsellor can refer you if a medical review would help.</p>}
        </div>; })}
      {d && <p className="small muted center span">{d.covered} sessions a year covered · {d.left} left · video or call</p>}
    </div><Dock on="plan" /></Phone>;
}

/** 20 · Your session: what you might bring up, chosen by you. */
export function Session() {
  const nav = useNavigate(); const [b, setB] = useState<any>(undefined); const [share, setShare] = useState<Record<string, boolean>>({}); const [extra, setExtra] = useState("");
  useEffect(() => { api("/api/bookings/next").then((r) => { setB(r.booking); if (r.booking) { const s: Record<string, boolean> = {}; r.booking.topics.forEach((_: string, i: number) => (s[i] = r.booking.share?.[i] ?? true)); setShare(s); setExtra(r.booking.extraTopic || ""); } }); }, []);
  const save = (s: Record<string, boolean>, e = extra) => { setShare(s); if (b) api(`/api/bookings/${b.id}/share`, { share: s, extra: e }).catch(() => {}); };
  if (b === null) return <Phone bg="sky"><Top back="/home" title={<span className="pill">Your session</span>} /><div className="mid"><div className="glass center"><h1 className="q">No session <em>booked yet</em></h1><p className="muted">Pick a counsellor and a time that suits you.</p><Link className="btn p" to="/match">See your matches</Link></div></div><Dock on="plan" /></Phone>;
  return <Phone bg="sky"><Top back="/home" title={<span className="pill">Your session</span>} />
    <div className="scroll">{b && <>
      <div className="glass center"><div style={{ display: "grid", placeItems: "center" }}><Avatar i={b.initials} size={84} /></div><div className="serif" style={{ fontSize: 26, marginTop: 10 }}>{b.counsellor}</div><div className="muted">{b.when} · video · {b.mins} min</div><span className="pill" style={{ marginTop: 10 }}>Opens 10 min before</span></div>
      <div className="glass"><div className="eyebrow">Things you might bring up</div>
        {b.topics.map((t: string, i: number) => <label key={i} className="row" style={{ padding: "10px 0", borderTop: i ? "1px solid var(--line)" : undefined, cursor: "pointer" }}><input type="checkbox" checked={!!share[i]} onChange={(e) => save({ ...share, [i]: e.target.checked })} style={{ width: 22, height: 22 }} /><span className="grow">{t}</span></label>)}
        <input className="field" style={{ marginTop: 8 }} placeholder="Something else… (add your own)" value={extra} onChange={(e) => setExtra(e.target.value)} onBlur={() => save(share, extra)} aria-label="Add your own topic" />
        <p className="small muted" style={{ margin: "10px 0 0" }}>Suggested by Nia from your calls. Untick anything you'd rather not share.</p></div>
      <div className="glass small"><b>After the session,</b> <span className="muted">{b.counsellor.split(" ")[0]} can update your care plan. You'll see every change, and you can talk to Nia about it.</span></div></>}
    </div>
    {b && <div className="foot"><button className="btn p" onClick={() => alert("The video room opens 10 minutes before your session.")}><Ic.phone />Join session</button>
      <div className="row"><button className="btn s grow" onClick={() => nav(`/match?reschedule=${b.id}`)}>Reschedule</button><button className="btn s grow" onClick={() => alert(`${b.counsellor.split(" ")[0]} will call you instead of video.`)}>Switch to call</button></div></div>}
    <Dock on="plan" /></Phone>;
}

/** 15 · Care plan. */
export function Plan() {
  const nav = useNavigate(); const [r, setR] = useState<any>(null); const [g, setG] = useState<any>(null); const [nx, setNx] = useState<any>(undefined);
  useEffect(() => { api("/api/recommend").then(setR); api("/api/goals").then(setG); api("/api/bookings/next").then((x) => setNx(x.booking)); }, []);
  const fromC = r?.plan?.goals?.find((x: any) => x.source === "counsellor");
  const play = r?.items?.[0];
  const today = new Date().toISOString().slice(0, 10);
  return <Phone bg="ridge"><Top title={<span className="pill">Your care plan</span>} right={r?.plan?.version ? <span className="pill">v{r.plan.version}{r.plan.updatedAt ? "" : " · today"}</span> : undefined} />
    <div className="scroll tiles">
      <h1 className="serif span" style={{ fontSize: 32, margin: 0 }}>{fromC ? <>{(fromC.by || "Priya").split(" ")[0]} <em>added</em> something for you</> : <>Your plan, <em>your pace</em></>}</h1>
      {fromC && <div className="glass row span" style={{ background: "rgba(30,42,36,.85)", alignItems: "flex-start" }}><Avatar i={(fromC.by || "PM").split(" ").map((x: string) => x[0]).join("")} size={44} /><div className="grow"><b>New goal from {(fromC.by || "Priya").split(" ")[0]}:</b> {fromC.title}<div className="small muted" style={{ marginTop: 4 }}>“{fromC.why}”</div></div></div>}
      <div className="glass span"><div className="eyebrow">Focus areas</div><div className="row wrap" style={{ marginTop: 8 }}>{(r?.focusAreas || []).map((a: string, i: number) => <span key={a} className="pill" style={i === 0 ? { background: "rgba(244,196,161,.22)" } : undefined}>{a}</span>)}<Link className="pill" to="/me" style={{ borderStyle: "dashed" }}>Edit</Link></div></div>
      <div className="glass span">
        {(g?.goals || []).map((x: any, i: number) => { const [t, bg] = tagFor(x); const did = x.days?.includes(today);
          return <div key={x.id} className="row" style={{ padding: "10px 0", borderTop: i ? "1px solid var(--line)" : undefined }}>
            <button className="av" aria-label={did ? `Mark ${x.title} not done today` : `Mark ${x.title} done today`} aria-pressed={did} onClick={() => api(`/api/goals/${x.id}/done`, {}).then(setG)} style={{ width: 44, height: 44, borderRadius: 12, background: did ? "rgba(143,179,154,.35)" : "rgba(251,246,240,.08)", border: "1px solid var(--line)", color: "var(--cream)" }}>{did ? <Ic.check /> : ""}</button>
            <div className="grow"><b style={{ fontWeight: 500 }}>{x.title}</b><div className="small muted">{x.done} of {x.target} this week</div></div><span className="tag" style={{ background: bg, color: "var(--cream)" }}>{t}</span></div>; })}
        {play && <div className="row" style={{ padding: "10px 0", borderTop: "1px solid var(--line)" }}><img src={A(COVERS[play.cover])} alt="" style={{ width: 44, height: 44, borderRadius: 12 }} /><div className="grow"><b style={{ fontWeight: 500 }}>{play.title}</b><div className="small muted">Audio · {play.why}</div></div><button className="btn p" style={{ minHeight: 40, padding: "0 16px" }} onClick={() => nav(`/play/${play.id}`)}>Play</button></div>}
        <Link to="/goals" className="link" style={{ display: "block", marginTop: 6 }}>See goals this week →</Link>
      </div>
      {nx !== undefined && (nx ? <Link className="glass row span" to="/session" style={{ textDecoration: "none" }}><span className="av" style={{ width: 44, height: 44, borderRadius: 12, background: "rgba(251,246,240,.1)" }}><Ic.phone /></span><div className="grow"><b style={{ fontWeight: 500 }}>Next session with {nx.counsellor.split(" ")[0]}</b><div className="small muted">{nx.when}</div></div><Ic.send /></Link>
        : <Link className="glass row span" to="/match" style={{ textDecoration: "none" }}><div className="grow"><b style={{ fontWeight: 500 }}>Talk to a counsellor</b><div className="small muted">Matched to you · covered by your plan</div></div><Ic.send /></Link>)}
      {[["/exercises", "My exercises", "Thought records, small plans and worry time"], ["/progress", "Your progress", "30 days, in your own check-ins"], ["/playbook", "What helps me", "Your playbook and rough-week plan"], ["/support", "Your support", "How much support you have, step by step"]].map(([to, t, d]) =>
        <Link key={to} className="glass row" to={to} style={{ textDecoration: "none" }}><div className="grow"><b style={{ fontWeight: 500 }}>{t}</b><div className="small muted">{d}</div></div><Ic.send /></Link>)}
    </div><Dock on="plan" /></Phone>;
}

function Ring({ done, target }: { done: number; target: number }) {
  const r = 24, c = 2 * Math.PI * r, f = Math.min(1, done / Math.max(1, target));
  return <svg width="60" height="60" viewBox="0 0 60 60" role="img" aria-label={`${done} of ${target}`}><circle cx="30" cy="30" r={r} fill="var(--forest)" stroke="rgba(251,246,240,.18)" strokeWidth="5" />
    <circle cx="30" cy="30" r={r} fill="none" stroke="var(--peach)" strokeWidth="5" strokeDasharray={`${c * f} ${c}`} strokeLinecap="round" transform="rotate(-90 30 30)" />
    <text x="30" y="35" textAnchor="middle" fill="var(--cream)" style={{ font: "700 13px var(--sans)" }}>{done}/{target}</text></svg>;
}

/** 16 · Goals and progress: quiet, no streaks. */
export function Goals() {
  const [g, setG] = useState<any>(null); useEffect(() => { api("/api/goals").then(setG); }, []);
  return <Phone bg="ridge"><Top back={true} title={<span className="pill">Goals · this week</span>} />
    <div className="scroll"><h1 className="serif" style={{ fontSize: 34, margin: 0 }}>Small steps, <em>your pace</em></h1>
      <div className="glass">{(g?.goals || []).map((x: any, i: number) => { const [t, bg] = tagFor(x);
        return <div key={x.id} className="row" style={{ padding: "10px 0", borderTop: i ? "1px solid var(--line)" : undefined }}><button aria-label={`Mark ${x.title} done today`} onClick={() => api(`/api/goals/${x.id}/done`, {}).then(setG)} style={{ background: "none", border: "none", padding: 0 }}><Ring done={x.done} target={x.target} /></button>
          <div className="grow"><div className="row" style={{ gap: 8 }}><b>{x.title}</b><span className="tag" style={{ background: bg, color: "var(--cream)" }}>{t}</span></div>
            {x.source === "nia" && x.why ? <div className="small muted">{x.why}</div> : <div className="row" style={{ gap: 4, marginTop: 6 }}>{Array.from({ length: x.target }).map((_, k) => <i key={k} style={{ width: 22, height: 5, borderRadius: 4, background: k < x.done ? "#BFE0C8" : "rgba(251,246,240,.2)" }} />)}</div>}</div></div>; })}</div>
      <div className="glass row"><img src={A("pb_okay.webp")} alt="" style={{ width: 70 }} /><div className="grow"><div className="eyebrow">Quiet milestones</div><div style={{ marginTop: 6 }}>You checked in <b>{g?.checkedIn ?? 0} days</b> this week · tried <b>{g?.tried ?? 0} different</b> exercises</div><div className="small muted">No leaderboards. Missing a day is never a failure.</div></div></div>
      <Link className="btn s" to="/call"><Ic.mic />Set a goal with Nia</Link>
    </div><Dock on="plan" /></Phone>;
}

/** 21 · Profile and privacy. */
export function Profile() {
  const nav = useNavigate(); const [u, setU] = useState<any>(null); const [r, setR] = useState<any>(null); const [edit, setEdit] = useState(false);
  const [tn, setTn] = useState(""); const [tp, setTp] = useState(""); const [msg, setMsg] = useState("");
  const [canResearch, setCanResearch] = useState(false); const [canKeep, setCanKeep] = useState(false);
  useEffect(() => { config().then((c: any) => { setCanResearch(!!c.voiceResearch); setCanKeep(!!c.keepClips); }).catch(() => {}); }, []);
  useEffect(() => { me().then((x: any) => { setU(x); setTn(x?.trustedName || ""); setTp(x?.trustedPhone || ""); }); api("/api/recommend").then(setR); }, []);
  const save = async (body: any) => { await api("/api/profile", body, "PUT"); setU((x: any) => ({ ...x, ...body, consent: body.language ? { ...x.consent, language: body.language } : x.consent })); };
  const toggle = (k: string, def = true) => { const v = !(u?.[k] ?? def); save({ [k]: v }); };
  const lang = (u as Me & { consent?: any })?.consent?.language || "mixed";
  const exportData = async () => { const d = await api("/api/me/export"); const url = URL.createObjectURL(new Blob([JSON.stringify(d, null, 2)], { type: "application/json" })); const a = document.createElement("a"); a.href = url; a.download = "mindsukh-my-data.json"; a.click(); };
  const forget = async () => { if (!confirm("Delete all your conversations with Nia? Your care plan and check-ins stay.")) return; const d = await api("/api/me/forget", {}); setMsg(`Deleted ${d.deleted} lines of conversation.`); };
  const Row = ({ label, value, onClick }: { label: string; value?: any; onClick?: () => void }) => <button className="row" onClick={onClick} style={{ width: "100%", background: "none", border: "none", borderTop: "1px solid var(--line)", color: "var(--cream)", padding: "12px 0", textAlign: "left", font: "inherit" }}><span className="grow">{label}</span><span className="muted small">{value}</span></button>;
  const Sw = ({ on }: { on: boolean }) => <span aria-hidden="true" style={{ width: 44, height: 26, borderRadius: 99, background: on ? "var(--peach)" : "rgba(251,246,240,.2)", position: "relative", display: "inline-block" }}><i style={{ position: "absolute", top: 3, left: on ? 21 : 3, width: 20, height: 20, borderRadius: 99, background: "var(--cream)" }} /></span>;
  return <Phone bg="ridge"><Top title={<span className="pill">Profile</span>} />
    <div className="scroll tiles">
      <div className="glass row span"><div className="av serif" style={{ width: 64, height: 64, fontSize: 28, background: "var(--btn)", color: "var(--forest)" }}>{u?.name?.[0]}</div><div><div className="serif" style={{ fontSize: 28 }}>{u?.name}</div><div className="small muted">{u?.company} · via company plan</div></div></div>
      <div className="glass" style={{ paddingTop: 6 }}>
        <Row label="My focus areas" value={<>{(r?.focusAreas || []).join(", ") || "Not set"} ›</>} onClick={() => nav("/plan")} />
        <Row label="My answers to Nia's questions" value={`${Object.keys(u?.answers || {}).length} answered ›`} onClick={() => nav("/onboarding")} />
        <Row label="Language" value={{ en: "English", hi: "हिंदी", mixed: "Hindi + English" }[lang as "en"]} onClick={() => save({ language: lang === "mixed" ? "en" : lang === "en" ? "hi" : "mixed" })} />
        <Row label="Nia's voice" value="Calm · female" />
        <Row label="Nia remembers past calls" value={<Sw on={u?.remember ?? true} />} onClick={() => toggle("remember")} />
        <Row label="Evening check-in reminder" value={<Sw on={u?.reminder ?? true} />} onClick={() => toggle("reminder")} />
        {canResearch && <Row label="Voice research (optional)" value={<Sw on={!!u?.consent?.voiceResearch} />} onClick={async () => { const v = !u?.consent?.voiceResearch; if (!v && !confirm("Switch off voice research? Every research result kept so far will be deleted.")) return; await api("/api/profile", { voiceResearch: v }, "PUT"); setU((x: any) => ({ ...x, consent: { ...(x?.consent || {}), voiceResearch: v } })); }} />}
        {canKeep && <Row label="Keep my voice clips for research" value={<Sw on={!!u?.consent?.keepClips} />} onClick={async () => { const v = !u?.consent?.keepClips; if (!v && !confirm("Stop keeping voice clips? Every clip kept so far will be deleted.")) return; await api("/api/profile", { keepClips: v }, "PUT"); setU((x: any) => ({ ...x, consent: { ...(x?.consent || {}), keepClips: v } })); }} />}
      </div>
      <div className="glass" style={{ paddingTop: 6 }}>
        <Row label="What MindSukh keeps" value="See and control ›" onClick={() => nav("/record")} />
        <Row label="Download my data" value="›" onClick={exportData} />
        <Row label="Delete all conversations" value="›" onClick={forget} />
        {msg && <div className="small" role="status" style={{ paddingTop: 8 }}>{msg}</div>}
        <div style={{ borderTop: "1px solid var(--line)", paddingTop: 12 }}><div className="eyebrow" style={{ color: "#F6B3A6" }}>If you need help now</div><div className="row" style={{ marginTop: 8 }}><a className="btn pine grow" href="tel:14416">Tele-MANAS 14416</a><a className="btn red grow" href="tel:112">Emergency 112</a></div></div>
        <div style={{ borderTop: "1px solid var(--line)", marginTop: 12, paddingTop: 12 }}>{!edit ? <button className="row" onClick={() => setEdit(true)} style={{ width: "100%", background: "none", border: "none", color: "var(--cream)", font: "inherit", padding: 0 }}><span className="grow" style={{ textAlign: "left" }}>Trusted contact <span className="muted small">(optional)</span><br /><span className="small muted">{u?.trustedPhone ? `${u.trustedName || "Saved"} · ${u.trustedPhone}` : "Someone who could be with you in a hard moment"}</span></span><span className="small muted">{u?.trustedPhone ? "Edit ›" : "Add ›"}</span></button>
          : <div style={{ display: "flex", flexDirection: "column", gap: 8 }}><input className="field" placeholder="Name (e.g. Ananya, sister)" value={tn} onChange={(e) => setTn(e.target.value)} aria-label="Trusted contact name" /><input className="field" type="tel" inputMode="tel" placeholder="+91 …" value={tp} onChange={(e) => setTp(e.target.value)} aria-label="Trusted contact phone" />
            <div className="row"><button className="btn p grow" onClick={async () => { await save({ trustedName: tn, trustedPhone: tp }); setEdit(false); }}>Save</button><button className="btn s" onClick={() => setEdit(false)}>Cancel</button></div>
            <span className="small muted">Only shown to you, and to your care team if you're ever in a crisis conversation.</span></div>}</div>
      </div>
      <button className="btn s span" onClick={async () => { await logout(); nav("/"); }}>Sign out</button>
    </div><Dock on="me" /></Phone>;
}
