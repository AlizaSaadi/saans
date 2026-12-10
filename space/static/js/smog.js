// Full-screen WebGL smog: ambient drift, cursor clearing, and cover/reveal page transitions.
// The smoke is domain-warped fBm noise rendered at half resolution (it's soft anyway).

const VERT = `
attribute vec2 aPos;
void main() { gl_Position = vec4(aPos, 0.0, 1.0); }
`;

const FRAG = `
precision highp float;
uniform vec2  uRes;
uniform float uTime;
uniform float uBase;     // ambient density offset
uniform float uCover;    // 0 = clear, 1 = fully covered
uniform float uDir;      // 1 = rolls in from the ground, -1 = lifts off the ground
uniform float uAspect;
uniform vec3  uTrail[16]; // cursor trail: xy in 0..1 (y up), z = strength

float hash(vec2 p) { p = fract(p * vec2(234.34, 435.345)); p += dot(p, p + 34.23); return fract(p.x * p.y); }
float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  vec2 u = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), u.x),
             mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), u.x), u.y);
}
float fbm(vec2 p) {
  float v = 0.0, a = 0.5;
  mat2 m = mat2(1.6, 1.2, -1.2, 1.6);
  for (int i = 0; i < 5; i++) { v += a * noise(p); p = m * p + vec2(3.1, 1.7); a *= 0.5; }
  return v;
}

void main() {
  vec2 uv = gl_FragCoord.xy / uRes;
  vec2 p  = vec2(uv.x * uAspect, uv.y);
  float t = uTime;
  vec2 drift = vec2(t * 0.020, t * 0.007);

  vec2 q = vec2(fbm(p * 1.7 + drift), fbm(p * 1.7 + vec2(5.2, 1.3) - drift * 0.7));
  vec2 r = vec2(fbm(p * 2.1 + 2.6 * q + vec2(1.7, 9.2) + t * 0.024),
                fbm(p * 2.1 + 2.6 * q + vec2(8.3, 2.8) - t * 0.018));
  float n = fbm(p * 1.5 + 2.2 * r + drift * 1.6);

  // Ambient haze, heavier near the ground.
  float ground = 1.0 - uv.y;
  float amb = smoothstep(0.30, 0.86, n + uBase + ground * 0.20);

  // Cursor clears the ambient haze with a soft, noisy-edged hole.
  float clear = 0.0;
  for (int i = 0; i < 16; i++) {
    vec3 tr = uTrail[i];
    if (tr.z <= 0.001) continue;
    vec2 d = (uv - tr.xy) * vec2(uAspect, 1.0);
    float rad = 0.10 + 0.07 * n;
    clear = max(clear, tr.z * (1.0 - smoothstep(rad * 0.2, rad, length(d))));
  }
  amb *= 1.0 - clear * 0.96;

  // Transition front with a ragged, billowing edge.
  float h = uDir > 0.0 ? uv.y : 1.0 - uv.y;
  float cov = smoothstep(-0.05, 0.22, uCover * 1.9 - h - (0.5 - n) * 0.8 - 0.35);

  float density = max(amb, cov);

  vec3 deep = vec3(0.070, 0.063, 0.055);
  vec3 mid  = vec3(0.40, 0.35, 0.28);
  vec3 lit  = vec3(0.86, 0.76, 0.58);
  float shade = smoothstep(0.25, 0.85, n * 0.7 + r.y * 0.5);
  vec3 col = mix(deep, mid, shade);
  col = mix(col, lit, clamp(pow(max(0.0, r.x - 0.45) * 1.9, 2.0), 0.0, 1.0));
  col += vec3(1.0, 0.52, 0.18) * ground * ground * 0.16;      // sodium street-light glow
  col = mix(col, deep * 1.4 + mid * 0.25, cov * 0.35);         // thicker smog reads darker

  float alpha = density * (0.74 + 0.26 * n);
  alpha = max(alpha, cov * 0.985);
  gl_FragColor = vec4(col * alpha, alpha);
}
`;

const ease = {
  inCubic: (x) => x * x * x,
  outCubic: (x) => 1 - Math.pow(1 - x, 3),
  inOutSine: (x) => -(Math.cos(Math.PI * x) - 1) / 2,
};

export class Smog {
  constructor(canvas, { scale = 0.5, fallback = null } = {}) {
    this.canvas = canvas;
    this.scale = scale;
    this.fallback = fallback;
    this.reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
    this.state = { base: -0.7, cover: 1, dir: 1 };
    this.tweens = new Map();
    this.trail = [];
    this.clearing = false;
    this.time = Math.random() * 100;

    const gl = canvas.getContext('webgl', { premultipliedAlpha: true, alpha: true, antialias: false, depth: false });
    this.ok = !!gl && this._init(gl);
    if (!this.ok) {
      canvas.style.display = 'none';
      if (fallback) fallback.style.opacity = '1';
    }

    this._resize = this._resize.bind(this);
    addEventListener('resize', this._resize);
    this._resize();

    addEventListener('pointermove', (e) => this._pointer(e), { passive: true });
    document.addEventListener('visibilitychange', () => { this.hidden = document.hidden; });

    this._last = performance.now();
    requestAnimationFrame((t) => this._frame(t));
  }

  _init(gl) {
    const compile = (type, src) => {
      const s = gl.createShader(type);
      gl.shaderSource(s, src);
      gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) { console.warn(gl.getShaderInfoLog(s)); return null; }
      return s;
    };
    const vs = compile(gl.VERTEX_SHADER, VERT);
    const fs = compile(gl.FRAGMENT_SHADER, FRAG);
    if (!vs || !fs) return false;
    const prog = gl.createProgram();
    gl.attachShader(prog, vs);
    gl.attachShader(prog, fs);
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return false;
    gl.useProgram(prog);

    const buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    const loc = gl.getAttribLocation(prog, 'aPos');
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);

    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);

    this.gl = gl;
    this.u = Object.fromEntries(
      ['uRes', 'uTime', 'uBase', 'uCover', 'uDir', 'uAspect', 'uTrail'].map((n) => [n, gl.getUniformLocation(prog, n)])
    );
    this.trailBuf = new Float32Array(16 * 3);
    return true;
  }

  _resize() {
    const w = Math.max(1, Math.round(innerWidth * this.scale));
    const h = Math.max(1, Math.round(innerHeight * this.scale));
    this.canvas.width = w;
    this.canvas.height = h;
    if (this.gl) this.gl.viewport(0, 0, w, h);
  }

  _pointer(e) {
    if (!this.clearing) return;
    const x = e.clientX / innerWidth;
    const y = 1 - e.clientY / innerHeight;
    const last = this.trail[this.trail.length - 1];
    if (last && Math.hypot((x - last.x) * innerWidth, (y - last.y) * innerHeight) < 28) {
      last.x = x; last.y = y; last.s = 1;
      return;
    }
    this.trail.push({ x, y, s: 1 });
    if (this.trail.length > 16) this.trail.shift();
  }

  setClearing(on) { this.clearing = on; }

  // Tween a state value; resolves when done.
  tween(key, to, ms, fn = ease.inOutSine) {
    const from = this.state[key];
    if (this.reduced) ms = Math.min(ms, 260);
    return new Promise((resolve) => {
      const prev = this.tweens.get(key);
      if (prev) prev.resolve();
      if (ms <= 0) { this.state[key] = to; resolve(); return; }
      this.tweens.set(key, { from, to, ms, fn, start: performance.now(), resolve });
    });
  }

  setBase(v, ms = 1200) { return this.tween('base', v, ms); }

  cover(ms = 950) {
    this.state.dir = 1;
    this.state.cover = 0;
    if (!this.ok) return this._fallbackTo(1, ms);
    return this.tween('cover', 1, ms, ease.inCubic);
  }

  reveal(ms = 1500) {
    this.state.dir = -1;
    this.state.cover = 1;
    if (!this.ok) return this._fallbackTo(0, ms);
    return this.tween('cover', 0, ms, ease.outCubic);
  }

  _fallbackTo(opacity, ms) {
    if (!this.fallback) return Promise.resolve();
    this.fallback.style.transition = `opacity ${ms}ms ease`;
    this.fallback.style.opacity = String(opacity);
    return new Promise((r) => setTimeout(r, ms));
  }

  _frame(now) {
    requestAnimationFrame((t) => this._frame(t));
    const dt = Math.min(0.05, (now - this._last) / 1000);
    this._last = now;
    if (this.hidden) return;

    for (const [key, tw] of this.tweens) {
      const k = Math.min(1, (now - tw.start) / tw.ms);
      this.state[key] = tw.from + (tw.to - tw.from) * tw.fn(k);
      if (k >= 1) { this.tweens.delete(key); tw.resolve(); }
    }
    if (!this.ok) return;

    this.time += dt * (this.reduced ? 0.15 : 1);
    for (const p of this.trail) p.s *= Math.pow(0.42, dt); // fades over ~2 s
    this.trail = this.trail.filter((p) => p.s > 0.01);

    const gl = this.gl, u = this.u, w = this.canvas.width, h = this.canvas.height;
    this.trailBuf.fill(0);
    this.trail.forEach((p, i) => { this.trailBuf[i * 3] = p.x; this.trailBuf[i * 3 + 1] = p.y; this.trailBuf[i * 3 + 2] = p.s; });

    gl.uniform2f(u.uRes, w, h);
    gl.uniform1f(u.uTime, this.time);
    gl.uniform1f(u.uBase, this.state.base);
    gl.uniform1f(u.uCover, this.state.cover);
    gl.uniform1f(u.uDir, this.state.dir);
    gl.uniform1f(u.uAspect, w / h);
    gl.uniform3fv(u.uTrail, this.trailBuf);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
}
