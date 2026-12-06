import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { config, demoSignIn, emailLink, finishEmailLink, me, api, type Me } from "../lib/api";
import { Phone, Logo, Ic } from "../ui";

export function home(u: Me) { return u.role === "counsellor" ? "/console" : u.role === "hr" ? "/hr" : u.role === "crisis" ? "/crisis" : !u.consent ? "/consent" : !u.onboardingDone ? "/onboarding" : "/home"; }

export function SignIn() {
  const nav = useNavigate();
  const [email, setEmail] = useState(""); const [msg, setMsg] = useState(""); const [err, setErr] = useState(""); const [demo, setDemo] = useState(false);
  useEffect(() => { config().then((c) => setDemo(c.demo)); me().then((u) => u && nav(home(u))).catch(() => {}); }, [nav]);
  const domain = email.split("@")[1];
  const send = async () => { setErr(""); try { await emailLink(email); const c = await config(); if (c.offline) { const u = await me(); if (u) nav(home(u)); } else setMsg("Check your inbox for a sign-in link from MindSukh."); } catch (e: any) { setErr(e.message); } };
  const persona = async (p: "employee" | "counsellor" | "hr" | "crisis") => { setErr(""); try { nav(home(await demoSignIn(p))); } catch (e: any) { setErr(e.message); } };
  return <Phone bg="full">
    <div className="top"><Logo /></div>
    <div style={{ padding: "18px 22px 0" }}><div className="eyebrow">A space that listens</div>
      <h1 className="serif" style={{ fontSize: 38, lineHeight: 1.05, margin: "10px 0 0" }}>Sometimes, you just <em>need someone</em> to talk to.</h1>
      <p className="muted" style={{ lineHeight: 1.5 }}>Your company gives you MindSukh for free. Talk to Nia in Hindi, English or both, any time.</p></div>
    <div className="glass" style={{ margin: "auto 14px 10px", display: "flex", flexDirection: "column", gap: 10 }}>
      <label className="eyebrow" htmlFor="em">Your work email</label>
      <input id="em" className="field" type="email" placeholder="you@company.in" value={email} onChange={(e) => setEmail(e.target.value)} />
      {domain && <div className="small muted">Company detected from @{domain}</div>}
      <button className="btn p" onClick={send} disabled={!email.includes("@")}>Send me a sign-in link</button>
      {msg && <div className="small">{msg}</div>}{err && <div className="err">{err}</div>}
      {demo && <><div className="eyebrow center" style={{ marginTop: 6 }}>Or try the demo as</div>
        <div className="row"><button className="btn s grow" onClick={() => persona("employee")}>Rohan</button><button className="btn s grow" onClick={() => persona("counsellor")}>Counsellor</button><button className="btn s grow" onClick={() => persona("hr")}>HR</button></div>
        <button className="link" onClick={() => persona("crisis")}>Crisis support team</button></>}
    </div>
    <div className="row small muted" style={{ padding: "0 22px 20px" }}><Ic.lock />Your employer never sees what you say to Nia. Only anonymised totals.</div>
  </Phone>;
}

export function Finish() {
  const nav = useNavigate(); const [err, setErr] = useState("");
  useEffect(() => { finishEmailLink().then(async () => { const u = await me(); if (u) nav(home(u)); }).catch((e) => setErr(e.message)); }, [nav]);
  return <Phone bg="full"><div className="mid center">{err ? <div className="err">{err}</div> : <h1 className="q">Signing you in…</h1>}</div></Phone>;
}

export function Consent() {
  const nav = useNavigate(); const [lang, setLang] = useState("mixed"); const [tone, setTone] = useState(true); const [phone, setPhone] = useState("");
  const [research, setResearch] = useState(false); const [canResearch, setCanResearch] = useState(false);
  const [keep, setKeep] = useState(false); const [canKeep, setCanKeep] = useState(false); const [age, setAge] = useState(""); const [gender, setGender] = useState("");
  useEffect(() => { config().then((c: any) => { setCanResearch(!!c.voiceResearch); setCanKeep(!!c.keepClips); }).catch(() => {}); }, []);
  const items = [["Nia is an AI companion, not a doctor.", "It listens, suggests short self-help exercises and connects you to real counsellors. It never diagnoses."],
    ["Your employer sees totals only.", "Never your name, your words or your sessions. Groups under 10 people are hidden."],
    ["Your conversations stay with MindSukh.", "Transcripts help Nia remember you. If a counsellor joins, Nia takes notes for them only. You can delete everything any time."],
    ["If you may be unsafe, a person steps in.", "Our on-call counsellor joins the call and can bring in our crisis support team. You never have to make a call yourself."]];
  return <Phone bg="full">
    <div className="top"><Logo /><span className="grow" /><span className="pill">Step 1 of 3</span></div>
    <div className="scroll">
      <div className="eyebrow">Before we begin</div><h1 className="serif" style={{ fontSize: 30, margin: 0 }}>What stays <em>private</em>, and what doesn’t</h1>
      <div className="glass">{items.map(([b, t]) => <p key={b} style={{ margin: "0 0 12px", lineHeight: 1.45 }}><b>{b}</b> <span className="muted">{t}</span></p>)}</div>
      <div className="eyebrow">I’d like to talk in</div>
      <div className="row">{[["en", "English"], ["hi", "हिंदी"], ["mixed", "Both, mixed"]].map(([k, l]) => <button key={k} className={"chip grow" + (lang === k ? " on" : "")} onClick={() => setLang(k)}>{l}</button>)}</div>
      <label className="glass row" style={{ cursor: "pointer", marginTop: 12 }}><input type="checkbox" checked={tone} onChange={(e) => setTone(e.target.checked)} style={{ width: 24, height: 24 }} />
        <span className="grow small"><b>Let Nia notice how I sound.</b> <span className="muted">If a counsellor joins, they see a few plain words like “tired, speaking slowly”. Your voice recording is never saved, and it is never a score.</span></span></label>
      {canResearch && <label className="glass row" style={{ cursor: "pointer" }}><input type="checkbox" checked={research} onChange={(e) => setResearch(e.target.checked)} style={{ width: 24, height: 24 }} />
        <span className="grow small"><b>Help us research voice signals</b> <span className="muted">(optional). A research model listens to your voice in conversations with Nia (onboarding, voice check-ins and calls), in 30-second pieces. The result goes only to your MindSukh counsellor, never to you as a label and never to your employer. Your recording is not saved, and you can switch this off any time in your profile, which deletes the results.</span></span></label>}
      {canKeep && <label className="glass row" style={{ cursor: "pointer", alignItems: "flex-start" }}><input type="checkbox" checked={keep} onChange={(e) => setKeep(e.target.checked)} style={{ width: 24, height: 24 }} />
        <span className="grow small"><b>Keep my voice clips for research</b> <span className="muted">(optional, separate from everything above). Short clips of your voice from conversations with Nia are kept securely in India under a code, not your name, for up to 2 years, to build MindSukh's own Hindi and English model. Only our research team can access them. Switch it off any time in your profile and every clip is deleted.</span>
          {keep && <span className="row wrap" style={{ marginTop: 10, gap: 8 }} onClick={(e) => e.preventDefault()}>
            <select className="field" style={{ flex: 1, minWidth: 130, minHeight: 44 }} aria-label="Age band (optional)" value={age} onChange={(e) => setAge(e.target.value)}><option value="">Age band (optional)</option>{["18-24", "25-34", "35-44", "45-54", "55+"].map((a) => <option key={a}>{a}</option>)}</select>
            <select className="field" style={{ flex: 1, minWidth: 130, minHeight: 44 }} aria-label="Gender (optional)" value={gender} onChange={(e) => setGender(e.target.value)}><option value="">Gender (optional)</option>{["Woman", "Man", "Non-binary", "Prefer not to say"].map((a) => <option key={a}>{a}</option>)}</select>
            <span className="small muted" style={{ width: "100%" }}>Only used to check the model works fairly for everyone.</span></span>}</span></label>}
      <div className="glass" style={{ display: "flex", flexDirection: "column", gap: 8 }}><label className="small" htmlFor="cb"><b>Phone number for an urgent callback</b> <span className="muted">(optional)</span></label>
        <input id="cb" className="field" type="tel" inputMode="tel" autoComplete="tel" placeholder="+91 …" value={phone} onChange={(e) => setPhone(e.target.value)} />
        <span className="small muted">Only used if you're in a crisis conversation that drops, so our crisis team can call you back. Never shared with your employer.</span></div>
    </div>
    <div className="foot"><button className="btn p" onClick={async () => { await api("/api/consent", { language: lang, voiceTone: tone, phone, voiceResearch: research, keepClips: keep, ageBand: keep ? age : "", gender: keep ? gender : "" }); nav("/onboarding"); }}>I understand, continue</button></div>
  </Phone>;
}
