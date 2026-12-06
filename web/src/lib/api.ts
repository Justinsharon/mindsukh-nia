import { initializeApp, type FirebaseApp } from "firebase/app";
import { getAuth, signInAnonymously, sendSignInLinkToEmail, isSignInWithEmailLink, signInWithEmailLink, signOut, onAuthStateChanged, type Auth } from "firebase/auth";

export type Cfg = { firebase: Record<string, string>; allowedDomains: string[]; demo: boolean; offline: boolean };
export type Me = { uid: string; name: string; role: "employee" | "counsellor" | "hr" | "crisis"; company?: string; consent?: unknown; onboardingDone?: boolean; focusAreas?: string[] };

let cfg: Cfg | null = null;
let auth: Auth | null = null;

export async function config(): Promise<Cfg> {
  if (cfg) return cfg;
  cfg = await (await fetch("/api/config")).json();
  if (!cfg!.offline && cfg!.firebase.apiKey) {
    const app: FirebaseApp = initializeApp(cfg!.firebase);
    auth = getAuth(app);
    await new Promise<void>((res) => { const off = onAuthStateChanged(auth!, () => { off(); res(); }); });
  }
  return cfg!;
}

export async function token(): Promise<string | null> {
  const c = await config();
  if (c.offline) return localStorage.getItem("ms_dev") ? "dev:" + localStorage.getItem("ms_dev") : null;
  return auth?.currentUser ? auth.currentUser.getIdToken() : null;
}

export async function api<T = any>(path: string, body?: unknown, method?: string): Promise<T> {
  const t = await token();
  const r = await fetch(path, {
    method: method || (body === undefined ? "GET" : "POST"),
    headers: { "Content-Type": "application/json", ...(t ? { Authorization: "Bearer " + t } : {}) },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.detail || `Request failed (${r.status})`);
  return data as T;
}

export async function demoSignIn(persona: "employee" | "counsellor" | "hr" | "crisis"): Promise<Me> {
  const c = await config();
  if (c.offline) localStorage.setItem("ms_dev", { employee: "rohan", counsellor: "priya", hr: "anita", crisis: "crisisteam" }[persona]);
  else await signInAnonymously(auth!);
  return api<Me>("/api/me", { persona });
}

export async function emailLink(email: string): Promise<void> {
  const c = await config();
  const domain = email.split("@")[1]?.toLowerCase();
  if (!domain || !c.allowedDomains.includes(domain)) throw new Error("MindSukh isn't active for this email's company yet.");
  if (c.offline) { localStorage.setItem("ms_dev", email.split("@")[0]); return; }
  localStorage.setItem("ms_email", email);
  await sendSignInLinkToEmail(auth!, email, { url: location.origin + "/finish", handleCodeInApp: true });
}

export async function finishEmailLink(): Promise<boolean> {
  await config();
  if (!auth || !isSignInWithEmailLink(auth, location.href)) return false;
  const email = localStorage.getItem("ms_email") || prompt("Confirm your work email") || "";
  await signInWithEmailLink(auth, email, location.href);
  return true;
}

export async function me(): Promise<Me | null> {
  return (await token()) ? api<Me>("/api/me", {}) : null;
}

export async function logout(): Promise<void> {
  localStorage.removeItem("ms_dev");
  if (auth) await signOut(auth);
}
