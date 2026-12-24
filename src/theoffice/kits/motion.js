/* Motion kit — animation for a product drawn on a canvas, provided by the office (kits/motion.js, installed with install_kit).
   No dependencies; a global `Motion`. Everything advances by a clock you drive: call Motion.tick(dtMs) ONCE per frame from your
   frame loop; under a stepped check (window.__step) call it from the step instead of the loop, never from both.

   CLOCK      Motion.tick(dtMs) -> advances everything by dtMs (0 advances nothing; at most 1000 per tick; the world runs at timeScale during slowmo).
              Motion.now (world ms), Motion.timeScale, Motion.state() -> {now, tweens, sprites, particles, sequences:[{phase, progress, done}], shaking, flashing, timeScale, missing:[urls that failed]}
   TWEEN      Motion.tween(target, {x: 100, alpha: 0}, ms, ease, done) -> animates numbers in place (a newer tween on a property replaces the older);
              ease: 'linear' | 'in' | 'out' (default) | 'inOut' | 'back' | 'bounce'; ms 0 is instant. Motion.cancel(target) stops its tweens.
   ATLAS      Motion.loadAtlas(pngUrl, framesJson?) -> Promise<{image, frames:{name:{x,y,w,h}}, names:[...]}>: the art station's sheet with the JSON beside it
              ({"frames":[{"name","x","y","w","h"}]}); under file:// (no fetch) pass the JSON's object or array as the second argument.
   SPRITE     new Motion.Sprite(atlas, ['f00','f01'], fps, loop) -> a frame sequence (names is an array; all frames when omitted). sprite.draw(ctx, x, y, scale, flip)
              draws CENTRED on (x, y) with the shake offset already applied; sprite.play(names, fps, loop) restarts; sprite.ended, sprite.index, sprite.frame; sprite.dispose() when it is gone.
   PARALLAX   new Motion.Parallax([{image, speed, y, scale, repeat}]) -> layers that scroll at different speeds (far layers slower): parallax.scroll(dx);
              parallax.draw(ctx, w, h) tiles each image horizontally at an integer width and applies the shake offset; fill your background first, shake uncovers the edges.
   PARTICLES  Motion.particles.burst(x, y, preset, opts) -> preset: explosion | debris | shockwave | trail | spark | smoke | thrust;
              opts: {n, direction (radians; thrust/trail want one), spread (0..1), speed:[min,max], life:[min,max], colors:[...]}. Motion.particles.draw(ctx); Motion.particles.count.
   JUICE      Motion.shake(ms, amplitude) and Motion.flash(ms, color) run in real time; kit draws apply the shake themselves, so do NOT translate by Motion.offset for
              kit-drawn things (only for your own drawing). Motion.drawFlash(ctx, w, h) draws the flash; Motion.slowmo(factor, ms) slows the world (tweens, sprites,
              particles, sequences) by factor for ms real milliseconds.
   SEQUENCE   new Motion.Sequence({phases: [...], loop, onEnd}) -> plates in timed phases; it starts at once (seq.start() restarts). A phase:
              {name, plate: Image or url, ms, from: {scale, x, y}, to: {scale, x, y}, ease, fade (ms of crossfade from the previous plate), overlays: [{text or
              value: (progress, phaseMs, phase) => string, x, y, font, color}], onEnter(phase)}. scale 1 is the plate's own pixels, the default covers the canvas,
              zoom is anchored at the centre and x/y shift from it. seq.draw(ctx, w, h); seq.phase, seq.progress (0..1), seq.done; seq.dispose() when it is gone.
*/
(function (root) {
  'use strict';
  const EASE = {
    linear: t => t, in: t => t * t, out: t => 1 - (1 - t) * (1 - t), inOut: t => (t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2),
    back: t => { const c = 1.70158; return 1 + (c + 1) * Math.pow(t - 1, 3) + c * Math.pow(t - 1, 2); },
    bounce: t => { const n = 7.5625, d = 2.75; if (t < 1 / d) return n * t * t; if (t < 2 / d) return n * (t -= 1.5 / d) * t + 0.75; if (t < 2.5 / d) return n * (t -= 2.25 / d) * t + 0.9375; return n * (t -= 2.625 / d) * t + 0.984375; }
  };
  const tweens = [], sequences = [], sprites = [], missing = [];
  let timeScale = 1, slowLeft = 0, now = 0, wall = 0, shakeLeft = 0, shakeDur = 1, shakeAmp = 0, flashLeft = 0, flashMs = 1, flashColor = '#fff';
  const Motion = { offset: { x: 0, y: 0 }, flashAlpha: 0, get timeScale() { return timeScale; }, get now() { return now; }, get wall() { return wall; } };
  const num = (v, fallback) => { const n = Number(v); return Number.isFinite(n) ? n : fallback; };

  // ---- clock: real time for juice and slowmo, world time (scaled) for everything that moves ------------------------------------
  Motion.tick = function (dtMs) {
    const real = Math.max(0, Math.min(1000, dtMs === undefined ? 16.667 : num(dtMs, 16.667)));
    wall += real;
    if (slowLeft > 0) { slowLeft -= real; if (slowLeft <= 0) { slowLeft = 0; timeScale = 1; } }
    const dt = real * timeScale;
    now += dt;
    for (let i = tweens.length - 1; i >= 0; i--) {
      const tw = tweens[i]; tw.t = tw.ms > 0 ? Math.min(1, tw.t + dt / tw.ms) : 1; const e = EASE[tw.ease] || EASE.out, k = e(tw.t);
      for (const p in tw.to) tw.target[p] = tw.from[p] + (tw.to[p] - tw.from[p]) * k;
      if (tw.t >= 1) { tweens.splice(i, 1); if (tw.done) tw.done(tw.target); }
    }
    for (const s of sprites) s._advance(dt);
    for (const q of sequences) q._advance(dt);
    particles._advance(dt);
    if (shakeLeft > 0) { shakeLeft = Math.max(0, shakeLeft - real); const a = shakeAmp * shakeLeft / shakeDur; Motion.offset.x = (Math.random() * 2 - 1) * a; Motion.offset.y = (Math.random() * 2 - 1) * a; }
    else { Motion.offset.x = 0; Motion.offset.y = 0; }
    if (flashLeft > 0) { flashLeft = Math.max(0, flashLeft - real); Motion.flashAlpha = flashLeft / flashMs; } else Motion.flashAlpha = 0;
    return dt;
  };
  Motion.shake = function (ms, amplitude) { shakeDur = Math.max(1, num(ms, 300) || 300); shakeLeft = shakeDur; shakeAmp = amplitude == null ? 8 : num(amplitude, 8); };
  Motion.flash = function (ms, color) { flashMs = Math.max(1, num(ms, 120) || 120); flashLeft = flashMs; flashColor = color || '#fff'; };
  Motion.drawFlash = function (ctx, w, h) { if (Motion.flashAlpha > 0) { ctx.save(); ctx.globalAlpha = Motion.flashAlpha; ctx.fillStyle = flashColor; ctx.fillRect(0, 0, w, h); ctx.restore(); } };
  Motion.slowmo = function (factor, ms) { timeScale = Math.max(0.05, Math.min(1, factor == null ? 0.25 : num(factor, 0.25))); slowLeft = Math.max(1, num(ms, 800) || 800); };

  // ---- tween -------------------------------------------------------------------------------------------------------------
  Motion.tween = function (target, props, ms, ease, done) {
    const to = {}; for (const p in props) { const v = num(props[p], NaN); if (Number.isFinite(v)) to[p] = v; }
    for (let i = tweens.length - 1; i >= 0; i--) { const tw = tweens[i]; if (tw.target !== target) continue; for (const p in to) delete tw.to[p]; if (!Object.keys(tw.to).length) tweens.splice(i, 1); }   // a newer tween on a property replaces the older
    const from = {}; for (const p in to) from[p] = num(target[p], 0);
    const tw = { target, from, to, ms: Math.max(0, num(ms, 300)), ease: ease || 'out', t: 0, done };
    if (tw.ms === 0) { for (const p in to) target[p] = to[p]; if (done) done(target); return tw; }
    tweens.push(tw); return tw;
  };
  Motion.cancel = function (target) { for (let i = tweens.length - 1; i >= 0; i--) if (tweens[i].target === target) tweens.splice(i, 1); };

  // ---- atlas and sprite ------------------------------------------------------------------------------------------------
  const framesOf = json => { const frames = {}; const list = json && json.frames ? json.frames : json; for (const f of Array.isArray(list) ? list : Object.values(list || {})) if (f && f.name) frames[f.name] = { x: f.x, y: f.y, w: f.w, h: f.h }; return frames; };
  Motion.loadAtlas = function (pngUrl, framesJson) {
    const image = new Promise((ok, no) => { const im = new Image(); im.onload = () => ok(im); im.onerror = () => { missing.push(pngUrl); no(new Error('atlas image not found: ' + pngUrl)); }; im.src = pngUrl; });
    const jsonUrl = pngUrl.replace(/\.png$/i, '.json');
    const json = framesJson ? Promise.resolve(framesJson) : (typeof fetch === 'function' ? fetch(jsonUrl).then(r => r.ok ? r.json() : Promise.reject(new Error('atlas json not found: ' + jsonUrl))) : Promise.reject(new Error('no fetch: pass the atlas JSON as the second argument')));
    return Promise.all([image, json]).then(([im, j]) => { const frames = framesOf(j); return { image: im, frames, names: Object.keys(frames) }; });
  };
  class Sprite {
    constructor(atlas, names, fps, loop) { this.atlas = atlas; this.play(names, fps || 10, loop); sprites.push(this); }
    play(names, fps, loop) { this.names = Array.isArray(names) && names.length ? names : (typeof names === 'string' ? [names] : this.atlas.names.slice()); this.fps = Math.max(0.1, num(fps, this.fps || 10)); this.loop = loop !== false; this.index = 0; this.acc = 0; this.ended = false; return this; }
    _advance(dt) {
      if (this.ended || this.names.length < 2) return;
      this.acc += dt; const step = 1000 / this.fps;
      while (this.acc >= step) { this.acc -= step; this.index++; if (this.index >= this.names.length) { if (this.loop) this.index = 0; else { this.index = this.names.length - 1; this.ended = true; break; } } }
    }
    get frame() { return this.atlas.frames[this.names[this.index]]; }
    draw(ctx, x, y, scale, flip) {
      const f = this.frame; if (!f) return; const s = scale || 1;
      ctx.save(); ctx.imageSmoothingEnabled = false; ctx.translate(Math.round(x + Motion.offset.x), Math.round(y + Motion.offset.y));
      if (flip) ctx.scale(-1, 1);
      ctx.drawImage(this.atlas.image, f.x, f.y, f.w, f.h, Math.round(-f.w * s / 2), Math.round(-f.h * s / 2), Math.round(f.w * s), Math.round(f.h * s)); ctx.restore();
    }
    dispose() { const i = sprites.indexOf(this); if (i >= 0) sprites.splice(i, 1); }
  }
  Motion.Sprite = Sprite;

  // ---- parallax -----------------------------------------------------------------------------------------------------------
  class Parallax {
    constructor(layers) { this.layers = (layers || []).map(l => Object.assign({ speed: 1, x: 0, y: 0, repeat: true, scale: 1 }, l)); }
    scroll(dx) { for (const l of this.layers) l.x -= dx * l.speed; }
    draw(ctx, w, h) {
      for (const l of this.layers) {
        const im = l.image; if (!im || !im.width) continue; const lw = Math.max(1, Math.round(im.width * l.scale)), lh = Math.round(im.height * l.scale);
        const ox = Math.round(Motion.offset.x * l.speed), oy = Math.round(Motion.offset.y * l.speed);
        if (!l.repeat) { ctx.drawImage(im, Math.round(l.x) + ox, Math.round(l.y) + oy, lw, lh); continue; }
        let x = ((Math.round(l.x) % lw) + lw) % lw - lw;
        for (; x < w + lw; x += lw) ctx.drawImage(im, x + ox, Math.round(l.y) + oy, lw, lh);   // integer widths: no seams, no overlaps
      }
    }
  }
  Motion.Parallax = Parallax;

  // ---- particles ----------------------------------------------------------------------------------------------------------
  const PRESETS = {
    explosion: { n: 40, speed: [60, 260], life: [300, 700], size: [2, 6], colors: ['#fff3b0', '#ffb347', '#ff6a2a', '#8a2b12'], gravity: 40, fade: true, shrink: true },
    debris: { n: 18, speed: [80, 220], life: [500, 1100], size: [2, 4], colors: ['#9aa', '#667', '#ccd'], gravity: 220, fade: false, shrink: false, spin: true },
    shockwave: { n: 1, speed: [0, 0], life: [350, 350], size: [8, 8], colors: ['#ffffff'], ring: true, grow: 220 },
    trail: { n: 2, speed: [10, 40], life: [200, 400], size: [2, 4], colors: ['#8fd3ff', '#4a9be0'], gravity: 0, fade: true, shrink: true, spread: 0.4, direction: Math.PI },
    spark: { n: 10, speed: [120, 320], life: [120, 260], size: [1, 2], colors: ['#fff', '#ffe28a'], gravity: 0, fade: true, shrink: false },
    smoke: { n: 8, speed: [10, 40], life: [800, 1600], size: [6, 14], colors: ['rgba(200,200,210,0.5)', 'rgba(120,120,130,0.4)'], gravity: -30, fade: true, grow: 30 },
    thrust: { n: 6, speed: [160, 320], life: [150, 320], size: [3, 7], colors: ['#fff6c8', '#ffb347', '#ff6a2a'], gravity: 0, fade: true, shrink: true, spread: 0.25, direction: Math.PI / 2 }
  };
  const particles = { list: [],
    burst(x, y, preset, opts) {
      if (!PRESETS[preset]) throw new Error('Motion.particles.burst: preset is one of ' + Object.keys(PRESETS).join(', '));
      const p = Object.assign({}, PRESETS[preset], opts || {}); const dir = p.direction == null ? null : num(p.direction, 0), spread = p.spread == null ? Math.PI : num(p.spread, 1) * Math.PI;
      const colors = Array.isArray(p.colors) && p.colors.length ? p.colors : PRESETS[preset].colors;
      for (let i = 0; i < num(p.n, 1); i++) {
        const a = dir == null ? Math.random() * Math.PI * 2 : dir + (Math.random() * 2 - 1) * spread, v = p.speed[0] + Math.random() * (p.speed[1] - p.speed[0]);
        const life = p.life[0] + Math.random() * (p.life[1] - p.life[0]);
        this.list.push({ x, y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, life, age: 0, size: p.size[0] + Math.random() * (p.size[1] - p.size[0]), color: colors[i % colors.length], g: p.gravity || 0, fade: p.fade, shrink: p.shrink, ring: p.ring, grow: p.grow || 0, spin: p.spin ? Math.random() * 6 : 0 });
      }
      if (this.list.length > 1500) this.list.splice(0, this.list.length - 1500);
    },
    _advance(dt) { const s = dt / 1000; for (let i = this.list.length - 1; i >= 0; i--) { const q = this.list[i]; q.age += dt; if (q.age >= q.life) { this.list.splice(i, 1); continue; } q.vy += q.g * s; q.x += q.vx * s; q.y += q.vy * s; } },
    draw(ctx) {
      for (const q of this.list) {
        const k = q.age / q.life, size = (q.shrink ? q.size * (1 - k) : q.size) + q.grow * k;
        ctx.save(); ctx.globalAlpha = q.fade ? 1 - k : 1; ctx.translate(q.x + Motion.offset.x, q.y + Motion.offset.y);
        if (q.ring) { ctx.strokeStyle = q.color; ctx.lineWidth = Math.max(1, 4 * (1 - k)); ctx.beginPath(); ctx.arc(0, 0, size, 0, Math.PI * 2); ctx.stroke(); }
        else { if (q.spin) ctx.rotate(q.spin * k); ctx.fillStyle = q.color; ctx.fillRect(-size / 2, -size / 2, size, size); }
        ctx.restore();
      }
    },
    clear() { this.list.length = 0; },
    get count() { return this.list.length; }
  };
  Motion.particles = particles;

  // ---- sequence: plates in timed phases, the animated scene of a still -------------------------------------------------------
  class Sequence {
    constructor(spec) {
      this.spec = spec || {}; this.phases = (this.spec.phases || []).map(p => Object.assign({ ms: 1000, from: {}, to: {}, ease: 'inOut', fade: 300, overlays: [] }, p));
      this.index = 0; this.t = 0; this.done = this.phases.length === 0; this._images = {}; this.started = false;
      for (const p of this.phases) if (typeof p.plate === 'string' && typeof Image !== 'undefined') { const im = new Image(); im.onerror = () => missing.push(p.plate); im.src = p.plate; this._images[p.plate] = im; }
      sequences.push(this);
      if (this.spec.autostart !== false) this.start();
    }
    get phase() { return this.phases[this.index] || null; }
    get progress() { const p = this.phase; return p ? Math.min(1, this.t / p.ms) : 1; }
    start() { this.index = 0; this.t = 0; this.done = this.phases.length === 0; this.started = true; const p = this.phase; if (p && p.onEnter) p.onEnter(p); return this; }
    _advance(dt) {
      if (!this.started || this.done) return; this.t += dt;
      while (!this.done && this.t >= this.phase.ms) {   // several short phases may pass in one long tick
        this.t -= this.phase.ms; this.index++;
        if (this.index >= this.phases.length) { if (this.spec.loop) this.index = 0; else { this.index = this.phases.length - 1; this.done = true; this.t = this.phase.ms; if (this.spec.onEnd) this.spec.onEnd(); return; } }
        const q = this.phase; if (q && q.onEnter) q.onEnter(q);
      }
    }
    _image(p) { return typeof p.plate === 'string' ? this._images[p.plate] : p.plate; }
    _drawPhase(ctx, w, h, p, k, alpha) {
      const im = this._image(p); if (!im || !im.width) return; const e = EASE[p.ease] || EASE.inOut, u = e(k);
      const pick = (a, b, d) => { const A = a == null ? d : num(a, d), B = b == null ? A : num(b, A); return A + (B - A) * u; };
      const cover = Math.max(w / im.width, h / im.height);
      const scale = pick(p.from.scale, p.to.scale, cover), x = pick(p.from.x, p.to.x, 0), y = pick(p.from.y, p.to.y, 0);
      const dw = im.width * scale, dh = im.height * scale;
      ctx.save(); ctx.globalAlpha = alpha; ctx.drawImage(im, (w - dw) / 2 + x + Motion.offset.x, (h - dh) / 2 + y + Motion.offset.y, dw, dh); ctx.restore();   // zoom anchored at the centre
    }
    draw(ctx, w, h) {
      const p = this.phase; if (!p) return; const k = this.progress;
      const prev = this.index > 0 ? this.phases[this.index - 1] : null, fadeIn = p.fade > 0 ? Math.min(1, this.t / p.fade) : 1;
      if (prev && fadeIn < 1) this._drawPhase(ctx, w, h, prev, 1, 1);
      this._drawPhase(ctx, w, h, p, k, fadeIn);
      for (const o of p.overlays) {
        const text = typeof o.value === 'function' ? o.value(k, this.t, p) : (o.text || ''); if (!text) continue;
        ctx.save(); ctx.font = o.font || 'bold 20px system-ui, sans-serif'; ctx.fillStyle = o.color || '#fff'; ctx.textBaseline = 'top';
        if (o.shadow !== false) { ctx.shadowColor = 'rgba(0,0,0,0.8)'; ctx.shadowBlur = 6; }
        ctx.fillText(String(text), o.x == null ? 24 : o.x, o.y == null ? 24 : o.y); ctx.restore();
      }
    }
    dispose() { const i = sequences.indexOf(this); if (i >= 0) sequences.splice(i, 1); }
  }
  Motion.Sequence = Sequence;
  Motion.ease = EASE;

  // ---- what moves now, for the product's __state and the check's eye --------------------------------------------------------
  Motion.state = function () {
    return { now: Math.round(now), tweens: tweens.length, sprites: sprites.filter(s => !s.ended && s.names.length > 1).length, particles: particles.list.length,
      sequences: sequences.map(q => ({ phase: q.phase ? (q.phase.name || q.index) : null, progress: Math.round(q.progress * 100) / 100, done: q.done })),
      shaking: shakeLeft > 0, flashing: Motion.flashAlpha > 0, timeScale, missing: missing.slice(0, 8) };
  };
  Motion.version = '1.1';
  root.Motion = Motion;
  if (typeof module !== 'undefined' && module.exports) module.exports = Motion;
})(typeof window !== 'undefined' ? window : globalThis);
