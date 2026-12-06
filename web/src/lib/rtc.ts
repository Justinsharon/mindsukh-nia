import { api, config } from "./api";
/** Group voice call between the employee, the counsellor and the crisis team (up to 3 people).
 *  One WebRTC link per pair; signalling goes through the server. In each pair the first role makes the offer:
 *  counsellor → crisis, counsellor → employee, crisis → employee. Links wait quietly until the other person arrives. */
export type Role = "counsellor" | "crisis" | "employee";
const ORDER: Role[] = ["counsellor", "crisis", "employee"];
const STUN = [{ urls: "stun:stun.l.google.com:19302" }];
const rid = () => Math.random().toString(36).slice(2, 10);

export async function startCall(alertId: string, me: Role, onRemote: (peer: Role, live: boolean) => void): Promise<() => void> {
  const c: any = await config().catch(() => ({}));
  const ICE: RTCConfiguration = { iceServers: c.iceServers?.length ? c.iceServers : STUN }; // TURN relay, when configured, for mobile networks
  const local = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
  let stopped = false;
  const closers: (() => void)[] = [];
  for (const peer of ORDER.filter((r) => r !== me)) {
    const [a, b] = [me, peer].sort((x, y) => ORDER.indexOf(x) - ORDER.indexOf(y));
    const pair = `${a}-${b}`; const offerer = me === a;
    const el = new Audio(); el.autoplay = true;
    let pc: RTCPeerConnection | null = null; let myId = ""; let used = 0;
    const fresh = () => {
      pc?.close(); used = 0;
      const p = new RTCPeerConnection(ICE); pc = p;
      local.getTracks().forEach((t) => p.addTrack(t, local));
      p.ontrack = (e) => { el.srcObject = e.streams[0]; el.play().catch(() => {}); onRemote(peer, true); };
      p.onconnectionstatechange = () => {
        if (p.connectionState === "connected") onRemote(peer, true);
        else if (["failed", "closed"].includes(p.connectionState)) { onRemote(peer, false); if (p.connectionState === "failed" && offerer && !stopped) offer().catch(() => {}); }
        // "disconnected" is often a brief network blip that recovers by itself: don't drop the person for it
      };
      p.onicecandidate = (e) => { if (e.candidate && myId) api(`/api/rtc/${alertId}/${pair}/${offerer ? "cand_o" : "cand_a"}`, { ...e.candidate.toJSON(), id: myId }).catch(() => {}); };
      return p;
    };
    const offer = async () => {
      const p = fresh(); myId = rid();
      const o = await p.createOffer(); await p.setLocalDescription(o);
      await api(`/api/rtc/${alertId}/${pair}/offer`, { type: o.type, sdp: o.sdp, id: myId });
    };
    if (offerer) await offer();
    else { // if an old answer is sitting there (we rejoined), ask the offerer for a fresh link
      const d: any = await api(`/api/rtc/${alertId}/${pair}`).catch(() => ({}));
      if (d.answer) await api(`/api/rtc/${alertId}/${pair}/reset`, {}).catch(() => {});
    }
    const loop = async () => {
      while (!stopped) {
        const d: any = await api(`/api/rtc/${alertId}/${pair}`).catch(() => null);
        if (d) {
          if (offerer) {
            if (!d.offer || d.offer.id !== myId) await offer().catch(() => {});            // reset requested or overwritten
            else if (d.answer && d.answer.id === myId && pc && !pc.remoteDescription) await pc.setRemoteDescription({ type: d.answer.type, sdp: d.answer.sdp }).catch(() => {});
          } else if (d.offer && d.offer.id !== myId) {                                       // a new offer: answer it
            const p = fresh(); myId = d.offer.id;
            await p.setRemoteDescription({ type: d.offer.type, sdp: d.offer.sdp });
            const ans = await p.createAnswer(); await p.setLocalDescription(ans);
            await api(`/api/rtc/${alertId}/${pair}/answer`, { type: ans.type, sdp: ans.sdp, id: myId });
          }
          const theirs = (d[offerer ? "cand_a" : "cand_o"] || []).filter((c: any) => c.id === myId);
          if (pc?.remoteDescription) for (const c of theirs.slice(used)) { const { id, ...cand } = c; void id; await pc.addIceCandidate(cand).catch(() => {}); used++; }
        }
        // poll fast while connecting, then slowly once the voice link is up
        await new Promise((r) => setTimeout(r, pc && pc.connectionState === "connected" ? 2500 : 400));
      }
    };
    loop();
    closers.push(() => { pc?.close(); el.srcObject = null; });
  }
  return () => { stopped = true; closers.forEach((c) => c()); local.getTracks().forEach((t) => t.stop()); };
}
