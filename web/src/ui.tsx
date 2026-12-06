import { ReactNode } from "react";
import { Link, useNavigate } from "react-router-dom";

const P = (d: string) => (p: { s?: number }) => <svg className="i" viewBox="0 0 24 24" aria-hidden="true" style={p.s ? { width: p.s, height: p.s } : undefined} dangerouslySetInnerHTML={{ __html: d }} />;
export const Ic = {
  mic: P('<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>'),
  chat: P('<path d="M4 5h16v11H9l-5 4z"/>'), back: P('<path d="M15 18l-6-6 6-6"/>'), x: P('<path d="M6 6l12 12M18 6L6 18"/>'),
  phone: P('<path d="M5 4h3l2 5-2.5 1.5a11 11 0 0 0 6 6L15 14l5 2v3a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2z"/>'),
  play: P('<path d="M8 5l11 7-11 7z"/>'), send: P('<path d="M5 12h14M13 6l6 6-6 6"/>'), alert: P('<path d="M12 3l9 16H3z"/><path d="M12 10v4M12 17h.01"/>'),
  lock: P('<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>'), check: P('<path d="M5 12l4 4 10-10"/>'),
};
export const A = (n: string) => `/assets/${n}`;

export function Phone({ bg = "sky", children }: { bg?: "full" | "sky" | "ridge" | "safe"; children: ReactNode }) {
  return <div className="phone"><div className={"bg" + (bg === "safe" ? " safe" : "")} aria-hidden="true"><img src={A(`ph_${bg === "safe" ? "full" : bg}.webp`)} alt="" /></div>{children}</div>;
}

export function Orb({ size = 150, state = "idle", label = "Nia" }: { size?: number; state?: "idle" | "listening" | "speaking"; label?: string }) {
  return <div className="nia" style={{ width: size + 24, height: size + 24 }} role="img" aria-label={label}>
    {state === "listening" && <><span className="ring" /><span className="ring" /><span className="ring" /></>}
    {state === "speaking" && <span className="halo" />}
    <img src={A(state === "speaking" ? "orb_speak.webp" : "orb_idle.webp")} alt="" style={{ width: size, height: size }} />
  </div>;
}

export function Top({ back, title, right }: { back?: string | true; title?: ReactNode; right?: ReactNode }) {
  const nav = useNavigate();
  return <div className="top">
    {back ? <button className="icb" aria-label="Back" onClick={() => (back === true ? nav(-1) : nav(back))}><Ic.back /></button> : <Logo />}
    <div className="grow center">{title}</div>{right ?? <span style={{ width: 48 }} />}
  </div>;
}

export function Logo() {
  return <span className="row logo" style={{ gap: 8 }}><span style={{ width: 40, height: 40, borderRadius: "50%", background: "var(--forest)", border: "1px solid rgba(255,255,255,.25)", display: "grid", placeItems: "center" }}>
    <svg viewBox="0 0 24 24" width="17" height="17" aria-hidden="true"><path fill="#F4C4A1" d="M12 2c.6 4.6 2.9 7.4 10 10-7.1 2.6-9.4 5.4-10 10-.6-4.6-2.9-7.4-10-10 7.1-2.6 9.4-5.4 10-10z" /></svg></span>
    <span className="serif" style={{ fontSize: 20 }}>MindSukh</span></span>;
}

/** Bottom tab bar on phones; on laptops (≥ 960 px) the same nav becomes a left sidebar with a few extra links. */
export function Dock({ on }: { on: "home" | "plan" | "nia" | "library" | "me" | "chat" | "checkin" }) {
  const items: [string, string, string, string, boolean?][] = [["home", "/home", "Home", "Home"], ["nia", "/call", "Nia", "Talk to Nia"], ["chat", "/chat", "Chat", "Chat with Nia", true],
    ["checkin", "/checkin", "Check-in", "Daily check-in", true], ["plan", "/plan", "Plan", "Your plan"], ["library", "/library", "Library", "Library"], ["me", "/me", "Me", "Profile"]];
  return <nav className="dock" aria-label="Main"><span className="dk-only dk-logo"><Logo /></span>
    {items.map(([k, to, short, long, deskOnly]) => <Link key={k} to={to} className={(on === k ? "on" : "") + (deskOnly ? " dk-only" : "")} aria-current={on === k ? "page" : undefined}><span className="ph-only">{short}</span><span className="dk-only">{long}</span></Link>)}
    <div className="dk-only dk-help"><b>Need help now?</b><a href="tel:14416">Tele-MANAS 14416</a><a href="tel:112">Emergency 112</a></div></nav>;
}

export const MOODS: { id: string; label: string; img: string }[] = [
  { id: "calm", label: "Calm", img: "pb_calm.webp" }, { id: "okay", label: "Okay", img: "pb_okay.webp" },
  { id: "low", label: "Low", img: "pb_low.webp" }, { id: "stressed", label: "Stressed", img: "pb_stress.webp" }];
export const COVERS: Record<string, string> = { walk: "cv_walk.webp", sleep: "cv_sleep.webp", worry: "cv_worry.webp", focus: "cv_focus.webp" };
