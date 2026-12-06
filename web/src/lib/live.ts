import { useCallback, useEffect, useRef, useState } from "react";
import { token } from "./api";

export type Line = { role: "user" | "nia"; text: string; final: boolean };
export type Route = "support" | "counsellor" | "crisis" | "medical";
export type Handoff = { status: "none" | "requested" | "joined" | "timeout" | "closed"; alertId?: string; counsellor?: string; crisisTeam?: "none" | "requested" | "joined" };

const b64 = (buf: ArrayBuffer) => { const u = new Uint8Array(buf); let s = ""; for (let i = 0; i < u.length; i += 0x8000) s += String.fromCharCode.apply(null, Array.from(u.subarray(i, i + 0x8000))); return btoa(s); };
const unb64 = (s: string) => { const b = atob(s); const u = new Uint8Array(b.length); for (let i = 0; i < b.length; i++) u[i] = b.charCodeAt(i); return new Int16Array(u.buffer); };

/** Mic capture off the main thread: downsample to 16 kHz and post ~40 ms chunks (640 samples). */
const WORKLET = `class Mic16k extends AudioWorkletProcessor {
  constructor() { super(); this.ratio = sampleRate / 16000; this.pos = 0; this.buf = new Int16Array(640); this.n = 0; }
  process(inputs) {
    const ch = inputs[0] && inputs[0][0]; if (!ch) return true;
    while (this.pos < ch.length) {
      const i = Math.floor(this.pos), f = this.pos - i, a = ch[i], b = i + 1 < ch.length ? ch[i + 1] : a;
      const v = Math.max(-1, Math.min(1, a + (b - a) * f));
      this.buf[this.n++] = v < 0 ? v * 0x8000 : v * 0x7fff;
      if (this.n === this.buf.length) { this.port.postMessage(this.buf.buffer, [this.buf.buffer]); this.buf = new Int16Array(640); this.n = 0; }
      this.pos += this.ratio;
    }
    this.pos -= ch.length;
    return true;
  }
}
registerProcessor("mic16k", Mic16k);`;
let workletUrl = "";
const LEAD = 0.12; // seconds of audio buffered before Nia starts a new stretch of speech, to absorb network jitter

/** Live voice session with Nia over /ws/nia (16 kHz mic up, 24 kHz audio down). */
export function useNia(mode: "onboarding" | "call" | "checkin", resume = "", fresh = false) {
  const [status, setStatus] = useState<"idle" | "connecting" | "listening" | "speaking" | "ended" | "error" | "mic_blocked">("idle");
  const [lines, setLines] = useState<Line[]>([]);
  const [route, setRoute] = useState<Route>("support");
  const [handoff, setHandoff] = useState<Handoff>({ status: "none" });
  const [tools, setTools] = useState<{ name: string; result?: any; args?: any }[]>([]);
  const [error, setError] = useState("");
  const [muted, setMuted] = useState(false);
  const [sid, setSid] = useState("");
  const ws = useRef<WebSocket | null>(null);
  const out = useRef<AudioContext | null>(null);
  const mic = useRef<AudioContext | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const pendingMic = useRef<Promise<MediaStream> | null>(null);
  const nextT = useRef(0);
  const sources = useRef<AudioBufferSourceNode[]>([]);
  const mutedRef = useRef(false);
  const handoffRef = useRef<Handoff>({ status: "none" });
  mutedRef.current = muted;
  handoffRef.current = handoff;

  const flush = () => { sources.current.forEach((s) => { try { s.stop(); } catch { /* */ } }); sources.current = []; if (out.current) nextT.current = out.current.currentTime; };

  const play = (pcm: Int16Array) => {
    const ctx = out.current; if (!ctx || handoffRef.current.status === "joined") return;
    const f = new Float32Array(pcm.length); for (let i = 0; i < pcm.length; i++) f[i] = pcm[i] / 32768;
    const buf = ctx.createBuffer(1, f.length, 24000); buf.getChannelData(0).set(f);
    const src = ctx.createBufferSource(); src.buffer = buf; src.connect(ctx.destination);
    // Contiguous chunks play back to back; after a gap (start of a reply, or a late packet) wait LEAD seconds first.
    const at = nextT.current > ctx.currentTime + 0.005 ? nextT.current : ctx.currentTime + LEAD;
    src.start(at); nextT.current = at + buf.duration;
    sources.current.push(src); setStatus("speaking");
    src.onended = () => { sources.current = sources.current.filter((s) => s !== src); if (!sources.current.length) setStatus((s) => (s === "speaking" ? "listening" : s)); };
  };

  const upsert = (l: Line) => setLines((prev) => {
    const last = prev[prev.length - 1];
    if (last && last.role === l.role && !last.final) return [...prev.slice(0, -1), l];
    return [...prev, l];
  });

  const stop = useCallback(() => {
    try { ws.current?.send(JSON.stringify({ type: "hangup" })); } catch { /* */ }
    ws.current?.close(); ws.current = null; flush();
    stream.current?.getTracks().forEach((t) => t.stop()); stream.current = null;
    pendingMic.current?.then((m) => m.getTracks().forEach((t) => t.stop())).catch(() => {}); pendingMic.current = null;
    mic.current?.close().catch(() => {}); mic.current = null;
    setStatus((s) => (s === "error" ? s : "ended"));
  }, []);

  const start = useCallback(async () => {
    setStatus("connecting"); setError(""); setLines([]);
    out.current = out.current && out.current.state !== "closed" ? out.current : new AudioContext({ sampleRate: 24000 });
    await out.current.resume();
    const micP = navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
    micP.catch(() => {}); pendingMic.current = micP; // asked now, in parallel with connecting, so the permission prompt doesn't land mid-greeting
    const t = await token();
    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    const sock = new WebSocket(`${proto}//${location.host}/ws/nia?mode=${mode}${resume ? `&resume=${encodeURIComponent(resume)}` : ""}${fresh ? "&fresh=1" : ""}&dev=${encodeURIComponent(`${/Mobi|Android|iPhone/i.test(navigator.userAgent) ? "mobile" : "desktop"}-${/Edg\//.test(navigator.userAgent) ? "edge" : /Chrome\//.test(navigator.userAgent) ? "chrome" : /Safari\//.test(navigator.userAgent) ? "safari" : /Firefox\//.test(navigator.userAgent) ? "firefox" : "other"}`)}&token=${encodeURIComponent(t || "")}`);
    ws.current = sock;
    sock.onmessage = (e) => {
      const m = JSON.parse(e.data);
      if (m.type === "audio") play(unb64(m.data));
      else if (m.type === "transcript") upsert({ role: m.role, text: m.text, final: m.final });
      else if (m.type === "interrupted") { flush(); setStatus("listening"); }
      else if (m.type === "route") setRoute(m.route);
      else if (m.type === "handoff") setHandoff((h) => (h.status === "joined" && m.status !== "closed" && m.status !== "joined" ? h : { ...h, status: m.status, alertId: m.alertId || h.alertId, counsellor: m.counsellor || h.counsellor }));
      else if (m.type === "crisis_team") setHandoff((h) => ({ ...h, alertId: m.alertId || h.alertId, crisisTeam: h.crisisTeam === "joined" ? "joined" : m.status }));
      else if (m.type === "session") setSid(m.sid);
      else if (m.type === "tool") setTools((x) => [...x, { name: m.name, args: m.args }]);
      else if (m.type === "tool_result") setTools((x) => [...x, { name: m.name, result: m.result, args: m.args }]);
      else if (m.type === "end_call") stop();
      else if (m.type === "error") { setError(m.message); setStatus("error"); }
    };
    sock.onclose = () => { if (ws.current === sock) { ws.current = null; setStatus((s) => (s === "ended" ? s : "ended")); } };
    sock.onopen = async () => {
      setStatus("listening");
      let s: MediaStream;
      try { s = await micP; } catch { setStatus("mic_blocked"); return; }
      stream.current = s;
      const ctx = new AudioContext(); mic.current = ctx; await ctx.resume().catch(() => {});
      const srcNode = ctx.createMediaStreamSource(s);
      const sendPcm = (buf: ArrayBuffer) => {
        if (mutedRef.current || sock.readyState !== WebSocket.OPEN || handoffRef.current.status === "joined") return;
        sock.send(JSON.stringify({ type: "audio", data: b64(buf) }));
      };
      try {
        if (!workletUrl) workletUrl = URL.createObjectURL(new Blob([WORKLET], { type: "application/javascript" }));
        await ctx.audioWorklet.addModule(workletUrl);
        const node = new AudioWorkletNode(ctx, "mic16k");
        node.port.onmessage = (ev) => sendPcm(ev.data as ArrayBuffer);
        srcNode.connect(node); // no need to reach the speakers
      } catch { // older browsers: ScriptProcessor with the same 16 kHz downsampling
        const proc = ctx.createScriptProcessor(1024, 1, 1); const ratio = ctx.sampleRate / 16000;
        srcNode.connect(proc); proc.connect(ctx.destination);
        proc.onaudioprocess = (ev) => {
          const inp = ev.inputBuffer.getChannelData(0); const n = Math.floor(inp.length / ratio); const pcm = new Int16Array(n);
          for (let i = 0; i < n; i++) { const v = Math.max(-1, Math.min(1, inp[Math.floor(i * ratio)])); pcm[i] = v < 0 ? v * 0x8000 : v * 0x7fff; }
          sendPcm(pcm.buffer);
        };
      }
    };
  }, [mode, stop, resume, fresh]);

  const say = useCallback((text: string) => { ws.current?.send(JSON.stringify({ type: "text", text })); setLines((p) => [...p, { role: "user", text, final: true }]); }, []);

  useEffect(() => () => stop(), [stop]);
  return { status, lines, route, handoff, tools, error, muted, setMuted, start, stop, say, sid };
}
