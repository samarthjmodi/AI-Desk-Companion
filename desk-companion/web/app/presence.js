/* Camera frames go only to the local Vidur Mac; no storage or identity matching. */
(() => {
  class PresenceGate {
    constructor() { this.reset(); this.lastGreeting = -Infinity; }
    reset() { this.hits = 0; this.absentSince = null; this.armed = true; }
    observe(present, now, idle) {
      if (!present) {
        this.hits = 0;
        if (this.absentSince === null) this.absentSince = now;
        if (now - this.absentSince >= 15000) this.armed = true;
        return false;
      }
      this.absentSince = null;
      this.hits++;
      if (this.hits < 2 || !this.armed || !idle || now - this.lastGreeting < 60000) return false;
      this.armed = false;
      this.lastGreeting = now;
      return true;
    }
  }

  class PresenceCamera {
    constructor({button, label, video, canvas, isBusy, greet, activate}) {
      Object.assign(this, {button, label, video, canvas, isBusy, greet, activate});
      this.gate = new PresenceGate();
      this.session = 0;
      this.running = false;
      this.starting = false;
      button.addEventListener('click', () => {
        if (this.running || this.starting) this.stop(); else void this.start();
      });
      document.addEventListener('visibilitychange', () => { if (document.hidden) this.stop('Camera paused · tap Enable camera to resume'); });
      window.addEventListener('pagehide', () => this.stop());
    }
    stop(message = 'Camera off · face detection on your Mac, no images saved') {
      this.session++;
      this.running = false;
      this.starting = false;
      clearTimeout(this.timer);
      this.controller?.abort();
      this.video.srcObject?.getTracks().forEach(track => track.stop());
      this.video.srcObject = null;
      this.canvas.width = this.canvas.height = 0;
      this.video.hidden = true;
      this.gate.reset();
      this.button.textContent = 'Enable camera';
      this.button.setAttribute('aria-pressed', 'false');
      this.label.textContent = message;
    }
    async start() {
      const session = ++this.session;
      this.starting = true;
      this.button.textContent = 'Cancel camera';
      this.label.textContent = 'Allow the front camera to enable greetings';
      try {
        if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) throw new Error('Use the trusted HTTPS address to enable the camera.');
        void this.activate().catch(() => {});
        const stream = await navigator.mediaDevices.getUserMedia({audio:false, video:{facingMode:'user', width:{ideal:320}, height:{ideal:240}, frameRate:{ideal:5,max:10}}});
        if (session !== this.session || document.hidden) { stream.getTracks().forEach(track => track.stop()); return; }
        this.video.srcObject = stream;
        this.video.hidden = false;
        for (const track of stream.getVideoTracks()) track.addEventListener('ended', () => {
          if (session === this.session) this.stop('Camera stopped · tap Enable camera to resume');
        });
        await this.video.play();
        if (session !== this.session) return;
        this.running = true;
        this.starting = false;
        this.gate.reset();
        this.button.textContent = 'Disable camera';
        this.button.setAttribute('aria-pressed', 'true');
        this.label.textContent = 'Camera on · looking for a face';
        void this.poll(session);
      } catch (error) {
        if (session !== this.session) return;
        this.stop(error.name === 'NotAllowedError' ? 'Camera denied · allow it in Safari, then try again' : 'Camera unavailable · ' + error.message);
      }
    }
    async poll(session) {
      if (!this.running || session !== this.session) return;
      try {
        if (this.video.videoWidth && this.video.videoHeight && !this.isBusy()) {
          const scale = Math.min(1, 320 / Math.max(this.video.videoWidth, this.video.videoHeight));
          this.canvas.width = Math.round(this.video.videoWidth * scale);
          this.canvas.height = Math.round(this.video.videoHeight * scale);
          this.canvas.getContext('2d').drawImage(this.video, 0, 0, this.canvas.width, this.canvas.height);
          const blob = await new Promise(resolve => this.canvas.toBlob(resolve, 'image/jpeg', 0.65));
          if (!blob) throw new Error('Camera snapshot failed');
          if (session !== this.session) return;
          this.controller = new AbortController();
          const timeout = setTimeout(() => this.controller.abort(), 5000);
          let response;
          try { response = await fetch('/api/presence', {method:'POST',body:blob,headers:{'Content-Type':'image/jpeg'},signal:this.controller.signal}); }
          finally { clearTimeout(timeout); }
          if (!response.ok) throw new Error('Local face detection unavailable');
          const result = await response.json();
          if (session !== this.session) return;
          this.label.textContent = result.present ? 'Camera on · face detected' : 'Camera on · looking for a face';
          if (this.gate.observe(result.present === true, performance.now(), !this.isBusy())) await this.greet(() => session === this.session);
        } else {
          this.gate.hits = 0; this.gate.absentSince = null;
        }
      } catch (_) {
        if (session !== this.session) return;
        // A failed lookup must never count as a confirmed absence.
        this.gate.hits = 0; this.gate.absentSince = null;
        this.label.textContent = 'Camera on · cannot reach face detector, retrying';
      }
      if (this.running && session === this.session) this.timer = setTimeout(() => void this.poll(session), 1000);
    }
  }
  window.VidurPresence = {PresenceGate, PresenceCamera};
})();
