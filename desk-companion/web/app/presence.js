/* Local anonymous face comparison. Descriptors live only in this camera session. */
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

  class FaceTracker {
    constructor() { this.reset(); }
    reset() { this.people = new Map(); this.nextId = 0; }
    update(features, now) {
      for (const [id, person] of this.people) if (now - person.seen > 300000) this.people.delete(id);
      const ids = [];
      let uncertain = false;
      for (const raw of features.slice(0, 4)) {
        if (!Array.isArray(raw) || raw.length !== 128 || !raw.every(Number.isFinite)) { uncertain = true; continue; }
        const norm = Math.hypot(...raw);
        if (norm < 0.001) { uncertain = true; continue; }
        const vector = raw.map(value => value / norm);
        let bestId, bestScore = -1;
        for (const [id, person] of this.people) {
          const score = Math.max(...person.samples.map(sample => sample.reduce((sum, value, i) => sum + value * vector[i], 0)));
          if (score > bestScore) { bestScore = score; bestId = id; }
        }
        if (bestScore >= 0.363) {
          // Avoid matching two detections to the same visitor within one frame.
          if (ids.includes(bestId)) { uncertain = true; continue; }
          const person = this.people.get(bestId);
          person.seen = now;
          if (bestScore >= 0.6) {
            // Retain an anchor and two recent high-confidence views.
            if (person.samples.length === 3) person.samples.splice(1, 1);
            person.samples.push(vector);
          }
          ids.push(bestId);
        } else if (bestScore > 0.32) {
          // Borderline comparisons should not announce a new person.
          uncertain = true;
        } else {
          if (this.people.size >= 16) {
            const oldest = [...this.people].filter(([id]) => !ids.includes(id)).sort((a,b) => a[1].seen-b[1].seen)[0];
            if (!oldest) { uncertain = true; continue; }
            this.people.delete(oldest[0]);
          }
          const id = ++this.nextId;
          this.people.set(id, {samples:[vector], seen:now});
          ids.push(id);
        }
      }
      return {ids, uncertain};
    }
  }

  class VisitorGreetings {
    constructor() { this.tracker = new FaceTracker(); this.lastGreeting = -Infinity; this.reset(); }
    reset() { this.tracker.reset(); this.gates = new Map(); }
    interrupt() {
      for (const gate of this.gates.values()) { gate.hits = 0; gate.absentSince = null; }
    }
    observe(features, present, now, idle) {
      const {ids, uncertain} = this.tracker.update(features, now);
      for (const id of this.gates.keys()) if (!this.tracker.people.has(id)) this.gates.delete(id);
      for (const id of ids) if (!this.gates.has(id)) this.gates.set(id, new PresenceGate());
      let greeting = false;
      for (const [id, gate] of this.gates) {
        if (!ids.includes(id) && (uncertain || (present && !ids.length))) {
          gate.hits = 0; gate.absentSince = null;
          continue;
        }
        const ready = idle && !greeting && now - this.lastGreeting >= 8000;
        if (gate.observe(ids.includes(id), now, ready)) {
          greeting = true;
          this.lastGreeting = now;
        }
      }
      return greeting;
    }
  }

  class PresenceCamera {
    constructor({button, label, video, canvas, isBusy, greet, activate}) {
      Object.assign(this, {button, label, video, canvas, isBusy, greet, activate});
      this.gate = new VisitorGreetings();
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
          const features = Array.isArray(result.faces) ? result.faces : [];
          this.label.textContent = result.present ? (features.length ? `Camera on · ${features.length === 1 ? 'face detected' : features.length + ' faces detected'}` : 'Camera on · look toward the camera') : 'Camera on · looking for a face';
          if (this.gate.observe(features, result.present === true, performance.now(), !this.isBusy())) await this.greet(() => session === this.session);
        } else {
          this.gate.interrupt();
        }
      } catch (_) {
        if (session !== this.session) return;
        // A failed lookup must never count as a confirmed absence.
        this.gate.interrupt();
        this.label.textContent = 'Camera on · cannot reach face detector, retrying';
      }
      if (this.running && session === this.session) this.timer = setTimeout(() => void this.poll(session), 1000);
    }
  }
  window.VidurPresence = {PresenceGate, FaceTracker, VisitorGreetings, PresenceCamera};
})();
