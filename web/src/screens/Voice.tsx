import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useNia, type Handoff } from "../lib/live";
import { startCall, type Role } from "../lib/rtc";
import { api, me } from "../lib/api";
import { Phone, Orb, Top, Ic, A } from "../ui";

function Lines({ lines }: { lines: { role: string; text: string }[] }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => { ref.current?.scrollTo({ top: 1e6 }); }, [lines]);
  return <div ref={ref} style={{ display: "flex", flexDirection: "column", gap: 8, overflow: "auto", maxHeight: 260, padding: "0 2px" }} aria-live="polite">
    {lines.slice(-6).map((l, i) => <div key={i} className={"bub " + l.role}><span className="w">{l.role === "nia" ? "NIA" : "YOU"}</span>{l.text}</div>)}
  </div>;
}

function TypeBox({ onSend }: { onSend: (t: string) => void }) {
  const [t, setT] = useState("");
  return <form className="row" onSubmit={(e) => { e.preventDefault(); if (t.trim()) { onSend(t.trim()); setT(""); } }}>
    <input className="field" aria-label="Type to Nia" placeholder="Type instead…" value={t} onChange={(e) => setT(e.target.value)} />
    <button className="icb" aria-label="Send" style={{ background: "var(--btn)", color: "var(--forest)" }}><Ic.send /></button></form>;
}

/** Crisis and medical screens: safety mode (KB M00). Help first, no motion. In a crisis the person is never asked to
 *  call anyone: Nia stays, a counsellor joins, and the counsellor brings in the crisis support team. */
function Safety({ route, handoff, onMute, remote }: { route: "crisis" | "medical"; handoff: Handoff; onMute: () => void; remote: Partial<Record<Role, boolean>> }) {
  const [tc, setTc] = useState<{ name?: string; phone?: string }>({});
  useEffect(() => { me().then((u: any) => setTc({ name: u?.trustedName, phone: u?.trustedPhone })).catch(() => {}); }, []);
  const joined = handoff.status === "joined";
  const counsellorIn = joined && handoff.counsellor !== "MindSukh crisis team";
  const team = handoff.crisisTeam || "none";
  if (route === "medical") return <Phone bg="safe">
    <div className="top"><span className="serif" style={{ fontSize: 20 }}>MindSukh</span><span className="grow" /><span className="pill" style={{ background: "var(--red)", border: "none" }}>Medical help needed</span></div>
    <div style={{ padding: "0 12px" }}><a className="call112" href="tel:112"><Ic.phone s={28} /><span><b style={{ fontSize: 22, display: "block" }}>Call 112</b>Ambulance and emergency services</span></a></div>
    <div className="safe-card" style={{ margin: 12, flex: 1 }}>
      <div className="eb">This needs a doctor, now</div><h1>Please call 112 or get someone to call for you.</h1>
      <p>Symptoms like these can have medical causes. I can't tell what's causing them from here, so please get checked straight away.</p>
      <div className="safe-box"><div className="safe-row"><b>1</b><span><b>Tell someone near you</b><br />Ask them to stay with you</span></div><div className="safe-row"><b>2</b><span><b>Or go to the nearest emergency department</b><br />Don't drive yourself</span></div></div>
      <div className="safe-box" style={{ padding: 12 }}><b>I'm staying on the line.</b> No breathing exercises right now. Getting medical help comes first.</div>
      <div style={{ marginTop: "auto", textAlign: "center", fontSize: 13 }}>If you've taken something, call 112 and tell them what it was.</div>
    </div></Phone>;
  const who = handoff.counsellor?.split(" ")[0] || "Priya";
  const title = counsellorIn && team === "joined" ? `${who} and our crisis support team are with you.`
    : counsellorIn && team === "requested" ? `${who} is with you. Our crisis support team is joining now.`
    : counsellorIn ? `${who} is with you.`
    : team === "joined" ? "Our crisis support team is with you."
    : team === "requested" ? "Our crisis support team is joining. Nia is staying with you."
    : "A counsellor is joining. Nia is staying with you.";
  const sub = counsellorIn || team === "joined" ? "Keep talking. Nothing you've said needs repeating, and you don't need to call anyone."
    : "Keep talking to Nia while they connect. You don't need to call anyone.";
  const row = (av: string, bg: string, fg: string, name: string, state: string, on: boolean) =>
    <div className="safe-row"><div className="av" style={{ background: bg, color: fg }}>{av}</div><div className="grow"><b>{name}</b><div className="small">{state}</div></div>{on && <b style={{ color: "var(--pine)", fontSize: 13 }}>Joined</b>}</div>;
  return <Phone bg="safe">
    <div className="top"><span className="serif" style={{ fontSize: 20 }}>MindSukh</span><span className="grow" /><span className="pill" style={{ border: "1.5px solid var(--cream)" }}>Crisis support</span></div>
    <div className="safe-card" style={{ margin: 12, flex: 1 }}>
      <div className="eb">You're not alone right now</div>
      <h1>{title}</h1>
      <p>{sub}</p>
      <div className="safe-box">
        {row("N", "#DCE6DE", "var(--forest)", "Nia", counsellorIn || team === "joined" ? "Quiet, passing notes" : "Staying with you", false)}
        {row("PM", "#F4C4A1", "var(--forest)", counsellorIn ? handoff.counsellor! : "MindSukh counsellor", counsellorIn ? (remote.counsellor ? "With you by voice" : "Connecting audio…") : "Being asked to join", counsellorIn)}
        {row("CT", "var(--pine)", "var(--cream)", "Crisis support team", team === "joined" ? (remote.crisis ? "With you by voice" : "Connecting audio…") : team === "requested" ? "Joining now" : "Your counsellor will bring them in", team === "joined")}
      </div>
      <div className="safe-box" style={{ padding: 14 }}><b>Is someone near you right now?</b> A friend, family member or neighbour who could be with you.
        {tc.phone && <a className="btn s" style={{ marginTop: 10, color: "var(--forest)", borderColor: "var(--forest)", background: "transparent" }} href={`tel:${tc.phone}`}>Call {tc.name ? tc.name.split(/[ ,(]/)[0] : "my trusted contact"}</a>}</div>
      <div className="small" style={{ color: "#3B463F" }}>We'll only show someone as joined once they're actually on the call. Nothing about this reaches your employer.</div>
      <div className="row" style={{ marginTop: "auto", justifyContent: "flex-end" }}><button className="icb" aria-label="Mute" onClick={onMute} style={{ border: "2px solid var(--pine)", color: "var(--pine)", background: "transparent" }}><Ic.mic /></button></div>
    </div></Phone>;
}

export function Call() {
  const [sp] = useSearchParams(); const nav = useNavigate();
  const mode = (sp.get("mode") as "call" | "checkin") || "call";
  const resume = sp.get("resume") || ""; const fresh = sp.get("fresh") === "1";
  const n = useNia(mode, resume, fresh);
  const [mem, setMem] = useState<string[]>([]); const asked = useRef(false);
  useEffect(() => { if (mode === "call" && !resume && !fresh) api("/api/me/memory").then((m) => setMem(m.tags || [])).catch(() => {}); }, []); // eslint-disable-line
  useEffect(() => { // "Talk to a person" from a follow-up screen: ask as soon as Nia is listening
    if (sp.get("ask") === "person" && !asked.current && n.status === "listening") { asked.current = true; n.say("Can I talk to a person, please?"); }
  }, [n.status]); // eslint-disable-line
  const [peers, setPeers] = useState<Partial<Record<Role, boolean>>>({});
  const remote = !!(peers.counsellor || peers.crisis);
  useEffect(() => { n.start(); }, []); // eslint-disable-line
  const inCall = n.handoff.status === "joined" || n.handoff.crisisTeam === "joined";
  useEffect(() => { // group voice call with the counsellor and/or crisis team once anyone has joined
    if (!inCall || !n.handoff.alertId) return;
    let stop: (() => void) | undefined;
    startCall(n.handoff.alertId, "employee", (peer, live) => setPeers((p) => ({ ...p, [peer]: live }))).then((f) => (stop = f)).catch(() => {});
    return () => stop?.();
  }, [inCall, n.handoff.alertId]);
  useEffect(() => { if (n.status === "ended") nav(mode === "checkin" ? "/tonight" : `/summary${n.sid ? `?sid=${n.sid}` : ""}`); }, [n.status]); // eslint-disable-line

  if (n.route === "crisis" || n.route === "medical") return <Safety route={n.route} handoff={n.handoff} remote={peers} onMute={() => n.setMuted(!n.muted)} />;
  const joined = n.handoff.status === "joined";
  const state = n.status === "speaking" ? "speaking" : n.status === "listening" ? "listening" : "idle";
  return <Phone bg="sky">
    <Top back="/home" title={<span className="pill">{joined ? "With a counsellor" : n.status === "connecting" ? "Connecting…" : "Live"}</span>} right={<button className="icb" aria-label="End call" onClick={n.stop}><Ic.x /></button>} />
    <div className="center"><div className="eyebrow">{joined ? "You're with a person now" : n.handoff.status === "requested" ? "Bringing in a person" : "In conversation with Nia"}</div>
      <h1 className="q" style={{ marginTop: 4 }}>{joined ? <>{n.handoff.counsellor} is <em>here</em> with you.</> : n.handoff.status === "requested" ? <>A counsellor is <em>joining</em> us.</> : <>I’m <em>listening.</em></>}</h1></div>
    <div className="mid" style={{ justifyContent: "flex-start" }}>
      <div style={{ display: "grid", placeItems: "center" }}>{joined ? <div className="av" style={{ width: 120, height: 120, fontSize: 40, background: "var(--btn)", color: "var(--pine)", fontFamily: "var(--serif)" }}>{(n.handoff.counsellor || "PM").split(" ").map((x) => x[0]).join("")}</div> : <Orb size={140} state={state} />}</div>
      {joined && <div className="glass small center">{remote ? "Connected by voice." : "Connecting audio…"} Nia has stepped back and passed her notes on.</div>}
      {n.status === "mic_blocked" && <div className="err">Microphone blocked. Allow it in your browser, or type below.</div>}
      {n.error && <div className="err">{n.error}</div>}
      <Lines lines={n.lines} />
    </div>
    <div className="foot">
      {!joined && mem.length > 0 && <div className="row wrap" style={{ gap: 8 }}><span className="pill" style={{ background: "rgba(242,180,138,.22)", borderColor: "rgba(242,180,138,.4)" }}>Nia remembers: {mem.join(" · ")}</span>
        <button className="pill" onClick={() => { n.stop(); location.replace("/call?fresh=1"); }}>Start fresh</button><Link className="pill" to="/record">What Nia keeps</Link></div>}
      {!joined && <TypeBox onSend={n.say} />}
      <div className="row"><button className="icb" aria-label={n.muted ? "Unmute" : "Mute"} onClick={() => n.setMuted(!n.muted)} style={n.muted ? { background: "var(--btn)", color: "var(--forest)" } : undefined}><Ic.mic /></button>
        <button className="btn p grow" disabled={n.handoff.status !== "none"} onClick={() => n.say("Can I talk to a person, please?")}><Ic.phone />Talk to a person</button></div>
      <div className="center small muted">In crisis? Tele-MANAS 14416 · Emergency 112</div>
    </div>
  </Phone>;
}

export function Onboarding() {
  const nav = useNavigate(); const n = useNia("onboarding"); const [typed, setTyped] = useState(false);
  const [prior, setPrior] = useState<number | null>(null); // Day-0 answers saved before this visit
  useEffect(() => { me().then((u: any) => setPrior(Object.keys(u?.answers || {}).filter((k) => /^OB-0[1-5]$/.test(k)).length)).catch(() => setPrior(0)); }, []);
  const returning = !!prior; // they've answered before: these are follow-up questions, not onboarding again
  const answered = Math.max(prior || 0, ...n.tools.filter((t) => t.name === "record_onboarding_answer" && t.result).map((t) => t.result.day0_answered || 0));
  useEffect(() => { if (n.status === "ended") nav(returning ? "/home" : "/ready"); }, [n.status]); // eslint-disable-line
  useEffect(() => { n.setMuted(typed); }, [typed]); // eslint-disable-line
  const state = n.status === "speaking" ? "speaking" : n.status === "listening" ? "listening" : "idle";
  const lastNia = [...n.lines].reverse().find((l) => l.role === "nia")?.text || "";
  const askSleep = /sleep|neend|so pa/i.test(lastNia) && answered < 3;
  const modes = <div className="row" role="group" aria-label="Answer by" style={{ gap: 0, background: "rgba(30,42,36,.5)", borderRadius: 99, padding: 3, border: "1px solid var(--line)" }}>
    {([[false, "Talk"], [true, "Type"]] as const).map(([v, l]) => <button key={l} className={"chip" + (typed === v ? " on" : "")} aria-pressed={typed === v} style={{ minHeight: 36, border: "none", padding: "0 14px", fontSize: 12, background: typed === v ? undefined : "transparent" }} onClick={() => setTyped(v)}>{l}</button>)}</div>;
  return <Phone bg="full">
    <Top back={returning ? "/home" : "/consent"} title={<span className="pill">{returning ? "Follow-up questions" : "Getting to know you"}</span>} right={modes} />
    <div className="row" style={{ justifyContent: "center", gap: 6 }} role="img" aria-label={`Question ${Math.min(answered + 1, 5)} of 5`}>{[0, 1, 2, 3, 4].map((i) => <i key={i} style={{ width: 30, height: 5, borderRadius: 5, background: i < answered ? "var(--peach)" : "rgba(251,246,240,.3)" }} />)}</div>
    {typed && n.status !== "idle" && <div className="center small muted">Question {Math.min(answered + 1, 5)} of 5 · skip any</div>}
    <div className="mid" style={{ justifyContent: "flex-start" }}>
      {n.status === "idle" ? <div className="glass center"><Orb size={130} /><h1 className="q" style={{ marginTop: 10 }}>{returning ? <>A few follow-up questions, <em>{typed ? "by typing" : "by voice"}</em></> : <>Five short questions, <em>{typed ? "by typing" : "by voice"}</em></>}</h1><p className="muted">{returning ? "Nia only asks what she doesn't know yet." : "Skip anything."} None of it is shared with your employer.</p></div>
        : <>{!typed && <div style={{ display: "grid", placeItems: "center" }}><Orb size={130} state={state} /></div>}{n.status === "mic_blocked" && <div className="err">Microphone blocked. Switch to Type above.</div>}<Lines lines={n.lines} /></>}
      {askSleep && n.status !== "idle" && <div className="glass"><div className="small">Roughly how many hours a night?</div><div style={{ display: "grid", gridTemplateColumns: "repeat(5,1fr)", gap: 6, marginTop: 8 }}>{["Under 5", "5–6", "6–7", "7–8", "8+"].map((h) => <button key={h} className="chip" style={{ fontSize: 13, padding: 0, minHeight: 48 }} onClick={() => n.say(`About ${h} hours a night.`)}>{h}</button>)}</div><div className="small muted" style={{ marginTop: 6 }}>Numbers are always a tap. Nia never asks you to rate yourself out loud.</div></div>}
      {!typed && <div className="glass row small"><img src={A(answered >= 3 ? "torus3.webp" : "torus2.webp")} alt="" style={{ width: 52 }} /><span><b>Your profile is {answered * 20}% complete</b><br /><span className="muted">The rest comes one question a day in your check-ins.</span></span></div>}
    </div>
    <div className="foot">{n.status === "idle" ? <button className="btn p" onClick={n.start}>{typed ? <><Ic.chat />Start typing with Nia</> : <><Ic.mic />Start with Nia</>}</button> : <><TypeBox onSend={n.say} /><button className="link" onClick={() => { n.stop(); nav(returning ? "/home" : "/ready"); }}>Finish later</button></>}</div>
  </Phone>;
}

export function Ready() {
  const nav = useNavigate(); const [d, setD] = useState<any>(null);
  useEffect(() => { api("/api/recommend").then(setD); }, []);
  return <Phone bg="full">
    <Top title={<span className="pill">Step 3 of 3</span>} />
    <div className="scroll"><div className="eyebrow">Your starting plan</div><h1 className="serif" style={{ fontSize: 32, margin: 0 }}>Here's where <em>we'll begin</em></h1>
      <div className="glass"><div className="eyebrow">Your focus areas</div><div className="row wrap" style={{ marginTop: 8 }}>{(d?.focusAreas?.length ? d.focusAreas : ["We'll learn as we go"]).map((a: string) => <span key={a} className="pill" style={{ background: "rgba(244,196,161,.2)" }}>{a}</span>)}</div><p className="small muted">From what you told Nia. Not a diagnosis. Change them any time.</p></div>
      <div className="glass"><div className="eyebrow">This week</div>{d?.items?.map((i: any) => <p key={i.id} style={{ margin: "10px 0 0" }}><b>{i.title}</b> · {i.mins} min<br /><span className="small muted">{i.why}</span></p>)}</div>
      <div className="glass small"><b>Tomorrow:</b> <span className="muted">a 2-minute check-in with one more question.</span></div></div>
    <div className="foot"><button className="btn p" onClick={() => nav("/home")}>Go to my home</button></div>
  </Phone>;
}
