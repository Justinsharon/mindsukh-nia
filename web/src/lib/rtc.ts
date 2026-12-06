import { api } from "./api";
/** 1:1 audio between counsellor and employee. Signalling goes through the server (no direct Firestore access). */
const ICE = { iceServers: [{ urls: "stun:stun.l.google.com:19302" }] };

export async function startCall(alertId: string, side: "counsellor" | "employee", onRemote: (s: MediaStream) => void): Promise<() => void> {
  const pc = new RTCPeerConnection(ICE);
  const local = await navigator.mediaDevices.getUserMedia({ audio: true });
  local.getTracks().forEach((t) => pc.addTrack(t, local));
  pc.ontrack = (e) => onRemote(e.streams[0]);
  const mine = side === "counsellor" ? "cand_c" : "cand_e";
  const theirs = side === "counsellor" ? "cand_e" : "cand_c";
  pc.onicecandidate = (e) => { if (e.candidate) api(`/api/rtc/${alertId}/${mine}`, e.candidate.toJSON()).catch(() => {}); };
  let used = 0, stopped = false;
  if (side === "counsellor") {
    const offer = await pc.createOffer(); await pc.setLocalDescription(offer);
    await api(`/api/rtc/${alertId}/offer`, { type: offer.type, sdp: offer.sdp });
  }
  const poll = async () => {
    while (!stopped) {
      const d: any = await api(`/api/rtc/${alertId}`).catch(() => ({}));
      if (side === "employee" && d.offer && !pc.remoteDescription) {
        await pc.setRemoteDescription(d.offer);
        const ans = await pc.createAnswer(); await pc.setLocalDescription(ans);
        await api(`/api/rtc/${alertId}/answer`, { type: ans.type, sdp: ans.sdp });
      }
      if (side === "counsellor" && d.answer && !pc.remoteDescription) await pc.setRemoteDescription(d.answer);
      if (pc.remoteDescription) for (const c of (d[theirs] || []).slice(used)) { await pc.addIceCandidate(c).catch(() => {}); used++; }
      await new Promise((r) => setTimeout(r, 1200));
    }
  };
  poll();
  return () => { stopped = true; local.getTracks().forEach((t) => t.stop()); pc.close(); };
}
