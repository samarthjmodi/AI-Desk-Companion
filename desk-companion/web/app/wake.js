/* Passive microphone audio stays on the local Mac; only an activated command goes to the brain. */
(() => {
  const RATE = 16000;
  const rms = samples => Math.sqrt(samples.reduce((sum, value) => sum + value * value, 0) / (samples.length || 1));
  function downsample(input, sampleRate) {
    if (sampleRate === RATE) return new Float32Array(input);
    const ratio = sampleRate / RATE;
    const output = new Float32Array(Math.round(input.length / ratio));
    for (let i = 0; i < output.length; i++) {
      const start = Math.floor(i * ratio), end = Math.min(input.length, Math.max(start + 1, Math.floor((i + 1) * ratio)));
      let sum = 0; for (let j = start; j < end; j++) sum += input[j];
      output[i] = sum / (end - start);
    }
    return output;
  }
  function join(blocks) {
    const output = new Float32Array(blocks.reduce((count, block) => count + block.samples.length, 0));
    let offset = 0;
    for (const block of blocks) { output.set(block.samples, offset); offset += block.samples.length; }
    return output;
  }
  function pcm(samples) {
    const buffer = new ArrayBuffer(samples.length * 2), view = new DataView(buffer);
    samples.forEach((value, i) => view.setInt16(i * 2, Math.round(Math.max(-1, Math.min(1, value)) * 32767), true));
    return buffer;
  }
  function wav(samples) {
    const audio = pcm(samples), buffer = new ArrayBuffer(44 + audio.byteLength), view = new DataView(buffer);
    const text = (offset, value) => [...value].forEach((letter, i) => view.setUint8(offset + i, letter.charCodeAt(0)));
    text(0, 'RIFF'); view.setUint32(4, 36 + audio.byteLength, true); text(8, 'WAVE');
    text(12, 'fmt '); view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);
    view.setUint32(24, RATE, true); view.setUint32(28, RATE * 2, true); view.setUint16(32, 2, true); view.setUint16(34, 16, true);
    text(36, 'data'); view.setUint32(40, audio.byteLength, true); new Uint8Array(buffer, 44).set(new Uint8Array(audio));
    return new Blob([buffer], {type:'audio/wav'});
  }

  class WakeListener {
    constructor({button, label, activate, isBusy, onListening, onCommand, onCancel}) {
      Object.assign(this, {button, label, activate, isBusy, onListening, onCommand, onCancel});
      this.session = 0; this.mode = 'off'; this.loadedContexts = new WeakSet(); this.clearAudio();
      button.addEventListener('click', () => { if (this.mode !== 'off') this.stop(); else void this.start(); });
      document.addEventListener('visibilitychange', () => { if (document.hidden) this.stop('Microphone off · tap Enable “Hey Shiro” to resume'); });
      window.addEventListener('pagehide', () => this.stop());
    }
    clearAudio() { this.ring = []; this.command = []; this.pending = null; this.nextCheck = 0; this.resumeAt = 0; }
    stop(message = 'Wake word off · checked on your Mac') {
      const cancel = this.mode === 'command';
      ++this.session; this.mode = 'off';
      this.controller?.abort(); clearTimeout(this.commandTimer); clearTimeout(this.waitTimer);
      this.source?.disconnect(); this.node?.disconnect(); this.silent?.disconnect();
      if (this.node) { this.node.port.onmessage = null; this.node.port.close(); }
      this.stream?.getTracks().forEach(track => track.stop()); this.stream = null;
      this.clearAudio();
      this.button.textContent = 'Enable “Hey Shiro”'; this.button.setAttribute('aria-pressed', 'false');
      this.label.textContent = message;
      if (cancel) this.onCancel();
    }
    async start() {
      if (this.isBusy()) { this.label.textContent = 'Finish the current reply, then enable “Hey Shiro”'; return; }
      const session = ++this.session; this.mode = 'starting';
      this.button.textContent = 'Cancel wake word'; this.label.textContent = 'Allow microphone access for hands-free listening';
      try {
        if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) throw new Error('Open the trusted HTTPS address.');
        const context = await this.activate();
        if (session !== this.session || document.hidden) return;
        if (!context?.audioWorklet || !window.AudioWorkletNode) throw new Error('Hands-free listening needs a browser with AudioWorklet support.');
        const stream = await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true},video:false});
        if (session !== this.session || document.hidden) { stream.getTracks().forEach(track => track.stop()); return; }
        this.stream = stream;
        for (const track of stream.getTracks()) track.addEventListener('ended', () => {
          if (session === this.session) this.stop('Microphone stopped · enable “Hey Shiro” again');
        });
        if (!this.loadedContexts.has(context)) {
          await context.audioWorklet.addModule('/app/wake-worklet.js'); this.loadedContexts.add(context);
        }
        if (session !== this.session) return;
        this.node = new window.AudioWorkletNode(context, 'shiro-microphone');
        this.source = context.createMediaStreamSource(stream); this.silent = context.createGain(); this.silent.gain.value = 0;
        this.source.connect(this.node); this.node.connect(this.silent); this.silent.connect(context.destination);
        this.node.port.onmessage = event => this.receive(downsample(event.data, context.sampleRate));
        this.mode = 'watching'; this.clearAudio();
        this.button.textContent = 'Disable “Hey Shiro”'; this.button.setAttribute('aria-pressed', 'true');
        this.label.textContent = 'Microphone on · say “Hey Shiro”';
      } catch (error) {
        if (session !== this.session) return;
        this.stop(error.name === 'NotAllowedError' ? 'Microphone denied · allow it in Safari, then enable “Hey Shiro”' : 'Wake word unavailable · ' + error.message);
      }
    }
    receive(samples) {
      const now = performance.now();
      if (this.mode === 'command') {
        const block = {samples, voiced:rms(samples) >= 0.012, time:now}; this.command.push(block);
        if (block.voiced) { this.heardCommand = true; this.lastVoice = now; }
        if ((this.heardCommand && now - this.lastVoice >= 1200) || this.command.reduce((n,b)=>n+b.samples.length,0) >= RATE * 30) void this.finishCommand();
        return;
      }
      if (this.mode !== 'watching') return;
      if (this.isBusy()) {
        this.controller?.abort(); this.pending = null; this.ring = []; this.resumeAt = now + 1000;
        return;
      }
      if (now < this.resumeAt) return;
      const block = {samples, voiced:rms(samples) >= 0.012, time:now};
      this.ring.push(block); while (this.ring.reduce((n,b)=>n+b.samples.length,0) > RATE * 3) this.ring.shift();
      if (this.pending) { this.pending.tail.push(block); return; }
      if (now < this.nextCheck || this.ring.length < 15 || this.ring.filter(b=>b.voiced).length < 2) return;
      this.nextCheck = now + 1000;
      void this.check(this.session);
    }
    async check(session) {
      const request = {snapshot:[...this.ring],tail:[]}; this.pending = request;
      const controller = new AbortController(); this.controller = controller;
      const timeout = setTimeout(() => controller.abort(), 6000);
      try {
        const response = await fetch('/api/wake', {method:'POST',headers:{'Content-Type':'application/octet-stream'},body:pcm(join(request.snapshot)),signal:controller.signal});
        if (!response.ok) throw new Error('Wake detector unavailable');
        const result = await response.json();
        if (session !== this.session || this.pending !== request || this.isBusy() || document.hidden) return;
        this.pending = null;
        if (!result.detected) { this.label.textContent = 'Microphone on · say “Hey Shiro”'; return; }
        this.mode = 'command'; this.command = [...request.snapshot,...request.tail]; this.ring = [];
        this.heardCommand = Boolean(result.has_command || request.tail.some(b=>b.voiced));
        this.lastVoice = performance.now();
        this.label.textContent = 'Heard “Hey Shiro” · listening for your instruction'; this.onListening();
        this.waitTimer = setTimeout(() => { if (this.mode === 'command' && !this.heardCommand) this.cancelCommand(); }, 8000);
        this.commandTimer = setTimeout(() => void this.finishCommand(), 30000);
      } catch (_) {
        if (session !== this.session || this.pending !== request) return;
        this.pending = null; this.ring = []; this.nextCheck = performance.now() + 2000;
        this.label.textContent = 'Microphone on · wake detector unavailable, retrying';
      } finally { clearTimeout(timeout); }
    }
    cancelCommand() {
      if (this.mode !== 'command') return;
      clearTimeout(this.commandTimer); clearTimeout(this.waitTimer);
      this.mode = 'watching'; this.clearAudio(); this.resumeAt = performance.now() + 1000;
      this.label.textContent = 'No instruction heard · say “Hey Shiro” to try again'; this.onCancel();
    }
    async finishCommand() {
      if (this.mode !== 'command') return;
      if (!this.heardCommand) { this.cancelCommand(); return; }
      const session = this.session, audio = wav(join(this.command));
      clearTimeout(this.commandTimer); clearTimeout(this.waitTimer);
      this.mode = 'processing'; this.clearAudio(); this.label.textContent = 'Microphone on · answering your instruction';
      try { await this.onCommand(audio); }
      finally {
        if (session === this.session) {
          this.mode = 'watching'; this.clearAudio(); this.resumeAt = performance.now() + 1000;
          this.label.textContent = 'Microphone on · say “Hey Shiro”';
        }
      }
    }
  }
  window.ShiroWake = {WakeListener, downsample, pcm, wav};
})();
