/**
 * Liquid Glass UI 2.0 — Snell's Law Optical Refraction + Droplet Spring Physics (Zero Dependency)
 * - Snell's Law Convex Squircle bevel (IOR 1.50, 0% dispersion)
 * - 4-Gate Performance Governor (toBlob async encode, scroll pause, offscreen IO, quality auto-drop)
 * - iOS 26 Droplet Press Physics (swell + anisotropic drag stretch + jelly wobble release)
 * - Mobile Components: Draggable Lens Segmented, Liquid Toggle Switch, Two-Detent Portal Bottom Sheet
 */

/* ============================================================================
 * 1. Closed-Form Analytical Damped Harmonic Springs
 * ============================================================================ */
const _activeSprings = new Set();
let _springRaf = 0;
let _springLast = 0;

export function springFrom(response, dampingFraction) {
  const w = (2 * Math.PI) / response;
  return { k: w * w, c: 2 * dampingFraction * w };
}

export const SPRINGS = {
  press: springFrom(0.22, 0.86),
  release: springFrom(0.42, 0.50),
  follow: springFrom(0.20, 0.82),
  snap: springFrom(0.36, 0.72),
  sheet: springFrom(0.38, 0.82),
};

export function rubberband(offset, dimension, constant = 0.55) {
  const sign = Math.sign(offset);
  const x = Math.abs(offset);
  return sign * (1 - 1 / ((x * constant) / dimension + 1)) * dimension;
}

function _stepSpring(s, dt) {
  const x = s.value - s.target;
  const v = s.velocity;
  const half = s.c / 2;
  const disc = half * half - s.k;
  if (Math.abs(disc) < 1e-6) {
    const dec = Math.exp(-half * dt);
    const b = v + half * x;
    s.value = s.target + dec * (x + b * dt);
    s.velocity = dec * (v - half * b * dt);
  } else if (disc > 0) {
    const root = Math.sqrt(disc);
    const r1 = -half + root;
    const r2 = -half - root;
    const a = (v - r2 * x) / (r1 - r2);
    const b = x - a;
    const e1 = Math.exp(r1 * dt);
    const e2 = Math.exp(r2 * dt);
    s.value = s.target + a * e1 + b * e2;
    s.velocity = a * r1 * e1 + b * r2 * e2;
  } else {
    const w = Math.sqrt(-disc);
    const dec = Math.exp(-half * dt);
    const cos = Math.cos(w * dt);
    const sin = Math.sin(w * dt);
    s.value = s.target + dec * (x * cos + ((v + half * x) / w) * sin);
    s.velocity = dec * (v * cos - ((half * v + s.k * x) / w) * sin);
  }
}

function _springLoop(now) {
  _springRaf = 0;
  const dt = Math.min(0.064, Math.max(0, (now - _springLast) / 1000));
  _springLast = now;
  for (const s of [..._activeSprings]) {
    _stepSpring(s, dt);
    if (Math.abs(s.value - s.target) < 1e-4 && Math.abs(s.velocity) < 1e-3) {
      s.value = s.target;
      s.velocity = 0;
      _activeSprings.delete(s);
    }
    s.onUpdate(s.value, s.velocity);
  }
  if (_activeSprings.size && !_springRaf) {
    _springRaf = requestAnimationFrame(_springLoop);
  }
}

export function createSpring(initial, cfg, onUpdate) {
  const s = { value: initial, target: initial, velocity: 0, k: cfg.k, c: cfg.c, onUpdate };
  const wake = () => {
    if (!_springRaf) {
      _springLast = performance.now();
      _springRaf = requestAnimationFrame(_springLoop);
    }
  };
  return {
    get value() { return s.value; },
    set(target, instant = false) {
      s.target = target;
      if (instant || (typeof document !== 'undefined' && document.hidden)) {
        s.value = target;
        s.velocity = 0;
        _activeSprings.delete(s);
        onUpdate(s.value, 0);
        return;
      }
      _activeSprings.add(s);
      wake();
    },
    tune(next) { s.k = next.k; s.c = next.c; },
    impulse(vel) { s.velocity += vel; _activeSprings.add(s); wake(); },
    stop() { _activeSprings.delete(s); },
  };
}

/* ============================================================================
 * 2. Performance Governor (Scroll Pause, Offscreen IO, Quality Auto-Drop)
 * ============================================================================ */
let _govStarted = false;
let _govPinned = 'auto';
let _govProbing = false;
let _govIO = null;

function _guessQuality() {
  if (typeof navigator === 'undefined') return 'high';
  if (typeof navigator.deviceMemory === 'number' && navigator.deviceMemory <= 4) return 'low';
  if (typeof navigator.hardwareConcurrency === 'number' && navigator.hardwareConcurrency <= 4) return 'low';
  return 'high';
}

function _applyQuality(level) {
  const root = document.documentElement;
  if (root.getAttribute('data-lg-quality') !== level) {
    root.setAttribute('data-lg-quality', level);
  }
}

function _probeFrames() {
  const root = document.documentElement;
  if (_govProbing || _govPinned !== 'auto' || root.getAttribute('data-lg-quality') === 'low') return;
  _govProbing = true;
  const gaps = [];
  let last = 0;
  const end = performance.now() + 2000;
  const step = (now) => {
    if (last) gaps.push(now - last);
    last = now;
    if (now < end && gaps.length < 120) {
      requestAnimationFrame(step);
      return;
    }
    _govProbing = false;
    if (gaps.length < 20 || _govPinned !== 'auto') return;
    const slowRatio = gaps.filter((g) => g > 26).length / gaps.length;
    if (slowRatio > 0.2) _applyQuality('low');
  };
  requestAnimationFrame(step);
}

function _startGovernor() {
  if (_govStarted || typeof window === 'undefined') return;
  _govStarted = true;
  _applyQuality(_govPinned === 'auto' ? _guessQuality() : _govPinned);

  let timer = 0;
  let probes = 0;
  const root = document.documentElement;
  document.addEventListener('scroll', () => {
    if (!timer) {
      root.setAttribute('data-lg-scrolling', '');
      if (probes < 2) {
        probes++;
        _probeFrames();
      }
    } else {
      clearTimeout(timer);
    }
    timer = window.setTimeout(() => {
      timer = 0;
      root.removeAttribute('data-lg-scrolling');
    }, 140);
  }, { capture: true, passive: true });

  if (typeof IntersectionObserver === 'function') {
    _govIO = new IntersectionObserver((entries) => {
      for (const e of entries) {
        if (e.isIntersecting) e.target.removeAttribute('data-lg-offscreen');
        else e.target.setAttribute('data-lg-offscreen', '');
      }
    }, { rootMargin: '25% 0px' });
  }
}

export function setGlassQuality(quality = 'auto') {
  _govPinned = quality;
  if (typeof window === 'undefined') return;
  if (!_govStarted) _startGovernor();
  _applyQuality(quality === 'auto' ? _guessQuality() : quality);
}

/* ============================================================================
 * 3. Snell's Law Optical Refraction Engine (0% Dispersion, Async toBlob)
 * ============================================================================ */
function _makeSnellLUT(ior = 1.50) {
  const N = 256;
  const lut = new Float32Array(N);
  let maxShift = 1e-4;
  for (let i = 0; i < N; i++) {
    const t = Math.max(0.002, i / (N - 1));
    const q = 1 - t;
    const base = 1 - Math.pow(q, 4);
    const height = Math.pow(base, 0.25);
    const slope = Math.pow(q, 3) / Math.max(1e-4, Math.pow(base, 0.75));
    const incident = Math.atan(slope);
    const refracted = Math.asin(Math.min(0.999, Math.sin(incident) / ior));
    const shift = Math.tan(incident - refracted) * (0.35 + 0.65 * height);
    lut[i] = shift;
    if (shift > maxShift) maxShift = shift;
  }
  for (let i = 0; i < N; i++) lut[i] /= maxShift;
  return lut;
}

function _encodeCanvasAsync(canvas) {
  return new Promise((resolve) => {
    if (typeof canvas.toBlob !== 'function' || typeof FileReader !== 'function') {
      return resolve(canvas.toDataURL('image/png'));
    }
    canvas.toBlob((blob) => {
      if (!blob) return resolve(canvas.toDataURL('image/png'));
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = () => resolve(canvas.toDataURL('image/png'));
      reader.readAsDataURL(blob);
    }, 'image/png');
  });
}

/* ============================================================================
 * 4. iOS 26 Droplet Press Physics ([data-lg-press])
 * ============================================================================ */
export function attachDropletPress(el, options = {}) {
  if (!el || el._lgPressBound) return () => {};
  el._lgPressBound = true;
  const { grow, lean = 10, stretch = 0.2 } = options;

  const v = { sx: 1, sy: 1, tx: 0, ty: 0 };
  const paint = () => {
    el.style.scale = `${v.sx} ${v.sy}`;
    el.style.translate = `${v.tx}px ${v.ty}px`;
  };
  const springs = ['sx', 'sy', 'tx', 'ty'].map((k) =>
    createSpring(k[0] === 's' ? 1 : 0, SPRINGS.release, (val) => {
      v[k] = val;
      paint();
    })
  );
  const to = (targets, cfg) => springs.forEach((s, i) => { s.tune(cfg); s.set(targets[i]); });

  let ptr = null;
  const onMove = (e) => {
    if (!ptr || e.pointerId !== ptr.id) return;
    const dx = e.clientX - ptr.x;
    const dy = e.clientY - ptr.y;
    const dist = Math.hypot(dx, dy);
    const cx = dist ? (dx / dist) ** 2 : 0;
    const cy = dist ? (dy / dist) ** 2 : 0;
    const span = Math.min(ptr.w * cx + ptr.h * cy, 64);
    const reach = rubberband(dist, span * stretch * 2, 0.55);
    const ex = (reach * cx) / ptr.w;
    const ey = (reach * cy) / ptr.h;
    const tx = Math.sign(dx) * (reach * cx * ptr.base) / 2 + rubberband(dx, lean * 0.6, 0.4);
    const ty = Math.sign(dy) * (reach * cy * ptr.base) / 2 + rubberband(dy, lean * 0.6, 0.4);
    to([ptr.base * (1 + ex - ey * 0.35), ptr.base * (1 + ey - ex * 0.35), tx, ty], SPRINGS.follow);
  };
  const onUp = (e) => {
    if (e && ptr && e.pointerId !== ptr.id) return;
    ptr = null;
    window.removeEventListener('pointermove', onMove);
    window.removeEventListener('pointerup', onUp);
    window.removeEventListener('pointercancel', onUp);
    to([1, 1, 0, 0], SPRINGS.release);
  };
  const onDown = (e) => {
    if (!e.isPrimary || e.button !== 0 || ptr) return;
    if (el.disabled || el.getAttribute('aria-disabled') === 'true') return;
    const w = el.offsetWidth || 48;
    const h = el.offsetHeight || 48;
    const natural = Math.min(0.22, Math.max(0.07, 9 / Math.sqrt(w * h)));
    const base = 1 + (grow ?? natural) * (e.pointerType === 'mouse' ? 0.75 : 1);
    ptr = { id: e.pointerId, x: e.clientX, y: e.clientY, base, w, h };
    to([base, base, 0, 0], SPRINGS.press);
    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
    window.addEventListener('pointercancel', onUp);
  };
  const noDrag = (e) => e.preventDefault();

  el.addEventListener('pointerdown', onDown);
  el.addEventListener('dragstart', noDrag);
  window.addEventListener('blur', onUp);

  return () => {
    onUp();
    springs.forEach((s) => s.stop());
    el.removeEventListener('pointerdown', onDown);
    el.removeEventListener('dragstart', noDrag);
    window.removeEventListener('blur', onUp);
    el.style.removeProperty('scale');
    el.style.removeProperty('translate');
    el._lgPressBound = false;
  };
}

export function attachOpticalGlass(options = {}) {
  const cfg = {
    selector: '[data-og]',
    pressSelector: '[data-lg-press]',
    scale: 52,
    lensScale: 60,
    bezel: 36,
    bezelMaxRatio: 0.42,
    blur: 1.5,
    lensBlur: 0.6,
    saturate: 1.6,
    ior: 1.50,
    debounceMs: 80,
    ...options,
  };

  _startGovernor();

  const bindPressAll = () => {
    document.querySelectorAll(cfg.pressSelector).forEach((el) => attachDropletPress(el));
  };

  const ua = navigator.userAgent;
  const supported =
    /(Chrome|Chromium|Edg)\//.test(ua) &&
    !/Firefox|FxiOS|CriOS|EdgiOS/.test(ua) &&
    window.CSS &&
    CSS.supports('backdrop-filter', 'url(#a) blur(1px)');

  if (!supported) {
    document.documentElement.classList.add('lg-no-refract');
    bindPressAll();
    return { supported: false, refresh: bindPressAll, destroy: () => {} };
  }

  const NS = 'http://www.w3.org/2000/svg';
  let svg = document.getElementById('lg-og-defs');
  if (!svg) {
    svg = document.createElementNS(NS, 'svg');
    svg.id = 'lg-og-defs';
    svg.setAttribute('width', '0');
    svg.setAttribute('height', '0');
    svg.setAttribute('aria-hidden', 'true');
    svg.style.cssText = 'position:absolute;width:0;height:0;overflow:hidden;pointer-events:none';
    svg.appendChild(document.createElementNS(NS, 'defs'));
    document.body.prepend(svg);
  }
  const defs = svg.querySelector('defs');
  const cache = new Map();
  const SNELL_LUT = _makeSnellLUT(cfg.ior);
  let uid = 0;

  const svgEl = (tag, attrs) => {
    const el = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, String(v));
    if (tag !== 'filter') el.setAttribute('color-interpolation-filters', 'sRGB');
    return el;
  };

  const buildSnellMap = async (w, h, r, bezel) => {
    const canvas = document.createElement('canvas');
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext('2d');
    const img = ctx.createImageData(w, h);
    const d = img.data;
    const hw = w / 2;
    const hh = h / 2;
    let i = 0;
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++, i += 4) {
        const dx = x + 0.5 - hw;
        const dy = y + 0.5 - hh;
        const qx = Math.abs(dx) - (hw - r);
        const qy = Math.abs(dy) - (hh - r);
        const ax = Math.max(qx, 0);
        const ay = Math.max(qy, 0);
        const len = Math.hypot(ax, ay);
        const depth = r - len - Math.min(Math.max(qx, qy), 0);
        let nx = 0;
        let ny = 0;
        if (len > 0) {
          nx = (ax / len) * Math.sign(dx);
          ny = (ay / len) * Math.sign(dy);
        } else if (qx > qy) {
          nx = Math.sign(dx);
        } else {
          ny = Math.sign(dy);
        }
        let vx = 0;
        let vy = 0;
        if (depth < bezel) {
          const clamped = Math.max(0, depth);
          const pos = (clamped / bezel) * (SNELL_LUT.length - 1);
          const i0 = Math.floor(pos);
          const i1 = Math.min(SNELL_LUT.length - 1, i0 + 1);
          const mag = SNELL_LUT[i0] + (SNELL_LUT[i1] - SNELL_LUT[i0]) * (pos - i0);
          vx = -nx * mag;
          vy = -ny * mag;
        }
        d[i] = 128 + 127 * vx;
        d[i + 1] = 128 + 127 * vy;
        d[i + 2] = 128;
        d[i + 3] = 255;
      }
    }
    ctx.putImageData(img, 0, 0);
    return _encodeCanvasAsync(canvas);
  };

  const getFilterId = (w, h, r, bezel, blur, scale) => {
    const key = `${w}|${h}|${Math.round(r)}|${Math.round(bezel)}|${blur}|${scale}`;
    if (cache.has(key)) return cache.get(key);
    const promise = (async () => {
      const id = `lg-og-${++uid}`;
      const href = await buildSnellMap(w, h, r, bezel);
      const filter = svgEl('filter', {
        id, x: 0, y: 0, width: w, height: h,
        filterUnits: 'userSpaceOnUse',
        primitiveUnits: 'userSpaceOnUse',
        'color-interpolation-filters': 'sRGB',
      });
      const img = svgEl('feImage', { x: 0, y: 0, width: w, height: h, preserveAspectRatio: 'none', result: 'map' });
      img.setAttribute('href', href);
      filter.appendChild(img);
      filter.appendChild(svgEl('feGaussianBlur', { in: 'SourceGraphic', stdDeviation: blur, result: 'sb' }));
      filter.appendChild(svgEl('feDisplacementMap', {
        in: 'sb', in2: 'map', scale,
        xChannelSelector: 'R', yChannelSelector: 'G',
      }));
      defs.appendChild(filter);
      return id;
    })();
    cache.set(key, promise);
    return promise;
  };

  const applyNode = async (node) => {
    const w = Math.round(node.offsetWidth);
    const h = Math.round(node.offsetHeight);
    if (w < 16 || h < 16) return;
    if (node._lgOw === w && node._lgOh === h) return;
    node._lgOw = w;
    node._lgOh = h;
    const cs = getComputedStyle(node);
    const r = Math.min(parseFloat(cs.borderTopLeftRadius) || 0, w / 2, h / 2);
    const isLens = node.dataset.og === 'lens';
    const rawBezel = Number(node.dataset.bezel) || cfg.bezel;
    const bezel = Math.min(rawBezel, Math.min(w, h) * cfg.bezelMaxRatio);
    const blur = node.dataset.blur !== undefined ? Number(node.dataset.blur) : (isLens ? cfg.lensBlur : cfg.blur);
    const scale = Number(node.dataset.scale) || (isLens ? cfg.lensScale : cfg.scale);
    const fid = await getFilterId(w, h, r, bezel, blur, scale);
    const val = `url(#${fid}) saturate(${cfg.saturate})`;
    node.style.backdropFilter = val;
    node.style.webkitBackdropFilter = val;
  };

  const timers = new WeakMap();
  const ro = new ResizeObserver((entries) => {
    for (const entry of entries) {
      const el = entry.target;
      clearTimeout(timers.get(el));
      timers.set(el, setTimeout(() => applyNode(el), cfg.debounceMs));
    }
  });

  const observeAll = () => {
    document.querySelectorAll(cfg.selector).forEach((el) => {
      if (!el._lgOgObserved) {
        el._lgOgObserved = true;
        if (!el.dataset.og) el.dataset.og = 'surface';
        ro.observe(el);
        _govIO?.observe(el);
      }
      applyNode(el);
    });
    bindPressAll();
  };

  let rafId = 0;
  const scheduleObserve = () => {
    if (rafId) return;
    rafId = requestAnimationFrame(() => {
      rafId = 0;
      observeAll();
    });
  };

  const mo = new MutationObserver((mutations) => {
    for (const m of mutations) {
      for (const n of m.addedNodes) {
        if (n.nodeType !== 1) continue;
        if (
          n.matches?.(cfg.selector) || n.querySelector?.(cfg.selector) ||
          n.matches?.(cfg.pressSelector) || n.querySelector?.(cfg.pressSelector)
        ) {
          scheduleObserve();
          return;
        }
      }
    }
  });
  mo.observe(document.body, { childList: true, subtree: true });

  observeAll();
  return {
    supported: true,
    refresh: observeAll,
    applyNode,
    destroy: () => {
      mo.disconnect();
      ro.disconnect();
    },
  };
}

/* ============================================================================
 * 5. Mobile Component Helpers (Segmented Lens, Liquid Switch, Bottom Sheet)
 * ============================================================================ */
export function attachLiquidSegmented(wrap, onSelect) {
  const lens = wrap.querySelector('.lg-seg-lens');
  const btns = [...wrap.querySelectorAll('.lg-seg-btn')];
  if (!lens || !btns.length) return;
  let current = Math.max(0, btns.findIndex((b) => b.classList.contains('is-active')));

  const scSpring = createSpring(1, SPRINGS.release, () => {
    lens.style.transform = `translate3d(${xSpring.value}px, 0, 0) scale(${scSpring.value})`;
  });
  const xSpring = createSpring(0, SPRINGS.snap, (val) => {
    lens.style.transform = `translate3d(${val}px, 0, 0) scale(${scSpring.value})`;
  });
  const slotWidth = () => (wrap.clientWidth - 8) / btns.length;

  const select = (idx) => {
    const next = Math.max(0, Math.min(btns.length - 1, idx));
    const dir = next > current ? 'right' : 'left';
    btns.forEach((b, i) => {
      b.classList.toggle('is-active', i === next);
      b.setAttribute('aria-selected', String(i === next));
    });
    const prev = current;
    current = next;
    xSpring.tune(SPRINGS.snap);
    xSpring.set(next * slotWidth());
    if (next !== prev && onSelect) onSelect(next, dir);
  };

  let drag = null;
  wrap.addEventListener('pointerdown', (e) => {
    drag = { id: e.pointerId, startX: e.clientX, rect: wrap.getBoundingClientRect(), moved: false };
    wrap.setPointerCapture(e.pointerId);
    scSpring.tune(SPRINGS.press);
    scSpring.set(1.06);
  });
  wrap.addEventListener('pointermove', (e) => {
    if (!drag || e.pointerId !== drag.id) return;
    if (Math.abs(e.clientX - drag.startX) > 4) drag.moved = true;
    if (!drag.moved) return;
    const sw = slotWidth();
    const max = sw * (btns.length - 1);
    const rel = e.clientX - drag.rect.left - 4 - sw / 2;
    const pos = rel < 0 ? rubberband(rel, 18) : rel > max ? max + rubberband(rel - max, 18) : rel;
    xSpring.tune(SPRINGS.follow);
    xSpring.set(pos);
  });
  const finish = (e) => {
    if (!drag || e.pointerId !== drag.id) return;
    const sw = slotWidth();
    const idx = Math.floor((e.clientX - drag.rect.left - 4) / sw);
    drag = null;
    scSpring.tune(SPRINGS.release);
    scSpring.set(1);
    select(idx);
  };
  wrap.addEventListener('pointerup', finish);
  wrap.addEventListener('pointercancel', finish);
  window.addEventListener('resize', () => xSpring.set(current * slotWidth(), true));
  xSpring.set(current * slotWidth(), true);
  return { select };
}

export function attachLiquidSwitch(btn, onChange) {
  const knob = btn.querySelector('.lg-switch-knob');
  if (!knob) return;
  const travel = 22;
  let checked = btn.getAttribute('aria-checked') === 'true';
  let sx = checked ? travel : 0;
  let sc = 1;
  const paint = () => { knob.style.transform = `translate3d(${sx}px, 0, 0) scale(${sc})`; };
  const posSpring = createSpring(sx, SPRINGS.snap, (v) => { sx = v; paint(); });
  const scSpring = createSpring(1, SPRINGS.release, (v) => { sc = v; paint(); });

  const setChecked = (next, silent = false) => {
    checked = Boolean(next);
    btn.setAttribute('aria-checked', String(checked));
    posSpring.tune(SPRINGS.snap);
    posSpring.set(checked ? travel : 0);
    if (!silent && onChange) onChange(checked);
  };

  let ptr = null;
  btn.addEventListener('pointerdown', (e) => {
    ptr = { id: e.pointerId, startX: e.clientX, baseX: checked ? travel : 0, moved: false };
    btn.setPointerCapture(e.pointerId);
    btn.setAttribute('data-lifted', '');
    scSpring.tune(SPRINGS.press);
    scSpring.set(1.26);
  });
  btn.addEventListener('pointermove', (e) => {
    if (!ptr || e.pointerId !== ptr.id) return;
    const dx = e.clientX - ptr.startX;
    if (Math.abs(dx) > 4) ptr.moved = true;
    let raw = ptr.baseX + dx;
    if (raw < 0) raw = rubberband(raw, 10);
    else if (raw > travel) raw = travel + rubberband(raw - travel, 10);
    posSpring.tune(SPRINGS.follow);
    posSpring.set(raw);
  });
  const end = (e) => {
    if (!ptr || e.pointerId !== ptr.id) return;
    const next = ptr.moved ? sx > travel / 2 : !checked;
    ptr = null;
    btn.removeAttribute('data-lifted');
    scSpring.tune(SPRINGS.release);
    scSpring.set(1);
    setChecked(next);
  };
  btn.addEventListener('pointerup', end);
  btn.addEventListener('pointercancel', end);
  paint();
  return { setChecked };
}

export function attachBottomSheet(portal, options = {}) {
  const scrim = portal.querySelector('.lg-sheet-scrim');
  const panel = portal.querySelector('.lg-sheet-panel');
  const handle = portal.querySelector('.lg-sheet-handle-zone') || panel;
  if (!panel) return;
  if (portal.parentNode !== document.body) document.body.appendChild(portal);

  let open = false;
  const yFor = (d) => {
    const h = panel.offsetHeight || window.innerHeight * 0.88;
    if (d === 'closed') return h + 40;
    if (d === 'medium') return Math.round(h * 0.44);
    return 0;
  };
  const ySpring = createSpring(window.innerHeight, SPRINGS.sheet, (v) => {
    panel.style.transform = `translate3d(0, ${Math.max(0, v)}px, 0)`;
  });

  const setOpen = (state, detent = 'medium') => {
    open = state;
    portal.classList.toggle('is-open', open);
    portal.setAttribute('aria-hidden', String(!open));
    ySpring.tune(SPRINGS.sheet);
    ySpring.set(open ? yFor(detent) : yFor('closed'));
    options.onDetentChange?.(open ? detent : 'closed');
  };

  scrim?.addEventListener('click', () => setOpen(false));

  let drag = null;
  handle.addEventListener('pointerdown', (e) => {
    if (!open) return;
    drag = { id: e.pointerId, startY: e.clientY, baseY: ySpring.value, lastY: e.clientY, lastT: performance.now(), vy: 0 };
    handle.setPointerCapture(e.pointerId);
  });
  handle.addEventListener('pointermove', (e) => {
    if (!drag || e.pointerId !== drag.id) return;
    const now = performance.now();
    const dt = Math.max(1, now - drag.lastT);
    drag.vy = (e.clientY - drag.lastY) / dt;
    drag.lastY = e.clientY;
    drag.lastT = now;
    const raw = drag.baseY + (e.clientY - drag.startY);
    ySpring.set(raw < 0 ? rubberband(raw, 24) : raw, true);
  });
  const endDrag = (e) => {
    if (!drag || e.pointerId !== drag.id) return;
    const { vy } = drag;
    const y = ySpring.value;
    drag = null;
    const med = yFor('medium');
    const h = panel.offsetHeight || 600;
    if (vy > 0.65 || y > med + h * 0.22) setOpen(false);
    else if (vy < -0.5 || y < med * 0.5) setOpen(true, 'large');
    else setOpen(true, 'medium');
  };
  handle.addEventListener('pointerup', endDrag);
  handle.addEventListener('pointercancel', endDrag);
  return { open: (detent = 'medium') => setOpen(true, detent), close: () => setOpen(false) };
}
