// Mic capture -> 16 kHz mono WAV, with simple energy-based end-of-speech detection.
// Used for Sarvam STT (when a key is set) and to keep the caller's audio for volunteer review.
const Recorder = (() => {
  let ctx, stream, src, node;
  async function ensure() {
    if (stream) return;
    stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    ctx = new (window.AudioContext || window.webkitAudioContext)();
    src = ctx.createMediaStreamSource(stream);
  }
  function encodeWav(chunks, inRate) {
    const len = chunks.reduce((n, c) => n + c.length, 0);
    const all = new Float32Array(len); let o = 0;
    for (const c of chunks) { all.set(c, o); o += c.length; }
    const ratio = inRate / 16000, outLen = Math.floor(len / ratio);
    const buf = new ArrayBuffer(44 + outLen * 2), v = new DataView(buf);
    const w = (p, s) => { for (let i = 0; i < s.length; i++) v.setUint8(p + i, s.charCodeAt(i)); };
    w(0, "RIFF"); v.setUint32(4, 36 + outLen * 2, true); w(8, "WAVE"); w(12, "fmt ");
    v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
    v.setUint32(24, 16000, true); v.setUint32(28, 32000, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
    w(36, "data"); v.setUint32(40, outLen * 2, true);
    for (let i = 0; i < outLen; i++) {
      const s = Math.max(-1, Math.min(1, all[Math.floor(i * ratio)]));
      v.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true);
    }
    return new Blob([buf], { type: "audio/wav" });
  }
  // Resolves with {blob, spoke}. Stops on: 1.1 s silence after speech, `maxMs`, no speech in `waitMs`, or stop().
  let stopFn = null;
  async function record({ vad = true, maxMs = 15000, waitMs = 8000, onLevel } = {}) {
    await ensure();
    if (ctx.state === "suspended") await ctx.resume();
    return new Promise((resolve) => {
      const chunks = []; let spoke = false, lastVoice = performance.now(); const t0 = performance.now();
      node = ctx.createScriptProcessor(4096, 1, 1);
      node.onaudioprocess = (e) => {
        const d = new Float32Array(e.inputBuffer.getChannelData(0)); chunks.push(d);
        let sum = 0; for (let i = 0; i < d.length; i += 4) sum += d[i] * d[i];
        const rms = Math.sqrt(sum / (d.length / 4)); onLevel && onLevel(rms);
        const now = performance.now();
        if (rms > 0.025) { spoke = true; lastVoice = now; }
        if (vad && ((spoke && now - lastVoice > 1100) || (!spoke && now - t0 > waitMs))) finish();
        if (now - t0 > maxMs) finish();
      };
      src.connect(node); node.connect(ctx.destination);
      let done = false;
      function finish() {
        if (done) return; done = true; stopFn = null;
        try { src.disconnect(node); node.disconnect(); } catch (_) {}
        resolve({ blob: chunks.length ? encodeWav(chunks, ctx.sampleRate) : null, spoke });
      }
      stopFn = finish;
    });
  }
  return { ensure, record, stop: () => stopFn && stopFn() };
})();
