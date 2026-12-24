// Every station is a pure function of u in [0, 1), so each one loops and can be recorded frame by frame.
import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';
import { TextGeometry } from 'three/addons/geometries/TextGeometry.js';

const TAU = Math.PI * 2, V = (x, y, z) => new THREE.Vector3(x, y, z), C = h => new THREE.Color(h);
const clamp = x => Math.min(1, Math.max(0, x)), mix = THREE.MathUtils.lerp;
export const ease = (u, a, b) => { const x = clamp((u - a) / (b - a)); return x * x * x * (x * (6 * x - 15) + 10); };
const hash = (i, k = 0) => { const x = Math.sin(i * 127.1 + k * 311.7) * 43758.5453; return x - Math.floor(x); };
const COPPER = C(0xd2603a), SILVER = C(0xd5dae2), AMBER = C(0xffa63d), DARK = C(0x2a2220);
export const FLOOR = -2.9;
const pct = x => (100 * x).toFixed(1) + '%';

const metal = (c, o = {}) => new THREE.MeshPhysicalMaterial({ color: c, metalness: 1, roughness: 0.24, clearcoat: 0.6, clearcoatRoughness: 0.2, ...o });
const copper = o => metal(0xc8562f, o), silver = o => metal(0xc9ced8, o), onyx = o => metal(0x15110f, { metalness: 0.6, roughness: 0.3, ...o });
const glass = (o = {}) => new THREE.MeshPhysicalMaterial({ color: 0xffffff, roughness: 0.03, transmission: 1, thickness: 0.5, ior: 1.45, dispersion: 3, attenuationColor: C(0xffd9b8), attenuationDistance: 6, ...o });
const flame = (o = {}) => new THREE.MeshStandardMaterial({ color: 0x3a1c05, emissive: AMBER, emissiveIntensity: 2.2, ...o });
const mesh = (g, m, at) => { const x = new THREE.Mesh(g, m); if (at) x.position.copy(at); x.castShadow = x.receiveShadow = true; return x; };
const ring = (r, w, m, seg = 180) => mesh(new THREE.TorusGeometry(r, w, 16, seg), m);

function many(count, geometry, material) {
  const it = new THREE.InstancedMesh(geometry, material, count), o = new THREE.Object3D();
  it.frustumCulled = false; it.castShadow = true;
  for (let i = 0; i < count; i++) it.setColorAt(i, SILVER);
  it.put = (i, p, s = 1, c, r) => { o.position.copy(p); o.scale.setScalar(Math.max(s, 1e-4)); o.rotation.set(r?.x || 0, r?.y || 0, r?.z || 0); o.updateMatrix(); it.setMatrixAt(i, o.matrix); if (c) it.setColorAt(i, c); };
  it.done = () => { it.instanceMatrix.needsUpdate = true; it.instanceColor.needsUpdate = true; };
  return it;
}
let font;
export const useFont = f => { font = f; };
function solid(text, size, material, at) {
  const g = new TextGeometry(text, { font, size, depth: size * 0.16, curveSegments: 8, bevelEnabled: true, bevelThickness: size * 0.025, bevelSize: size * 0.018, bevelSegments: 3 });
  g.computeBoundingBox(); g.translate(-(g.boundingBox.max.x + g.boundingBox.min.x) / 2, 0, 0);
  return mesh(g, material, at);
}
const plinth = (w, d, top, at) => mesh(new RoundedBoxGeometry(w, top - FLOOR, d, 3, 0.05), onyx({ clearcoat: 1, roughness: 0.22 }), V(at, (top + FLOOR) / 2, 0));
function stand(g, x, y, m) { const post = mesh(new THREE.CylinderGeometry(0.055, 0.075, y - FLOOR, 32), m, V(x, (y + FLOOR) / 2, -0.12)), foot = mesh(new THREE.CylinderGeometry(0.5, 0.62, 0.12, 64), m, V(x, FLOOR + 0.06, -0.12)); g.add(post, foot); }
function gear(teeth, r, material, depth = 0.09) {
  const s = new THREE.Shape(), n = teeth * 4;
  for (let i = 0; i <= n; i++) { const a = i / n * TAU, q = i % 4 < 2 ? r : r * 0.89; s[i ? 'lineTo' : 'moveTo'](Math.cos(a) * q, Math.sin(a) * q); }
  for (let k = 0; k < 5; k++) { const h = new THREE.Path(), a = k / 5 * TAU; h.absarc(Math.cos(a) * r * 0.52, Math.sin(a) * r * 0.52, r * 0.21, 0, TAU, true); s.holes.push(h); }
  return mesh(new THREE.ExtrudeGeometry(s, { depth, bevelEnabled: true, bevelSize: 0.012, bevelThickness: 0.012, bevelSegments: 2 }), material);
}

// One astronomical dial. `score` between 0.5 and 1 sets the hand, `rows` are the beads on the rim.
function orloj(m, m2) {
  const g = new THREE.Group(), R = 1.72;
  const back = mesh(new THREE.CylinderGeometry(R * 1.02, R * 1.06, 0.16, 120), onyx({ clearcoat: 1 })); back.rotation.x = Math.PI / 2; back.position.z = -0.2; g.add(back);
  for (const [r, w, z] of [[R, 0.055, 0], [R * 0.84, 0.016, 0], [R * 0.36, 0.022, 0.02]]) { const t = ring(r, w, m()); t.position.z = z; g.add(t); }
  const ecliptic = new THREE.Group(), zodiac = ring(R * 0.5, 0.035, m2()); zodiac.position.y = R * 0.24; ecliptic.add(zodiac);
  for (let i = 0; i < 12; i++) { const a = i / 12 * TAU, b = mesh(new THREE.SphereGeometry(0.035, 16, 12), m2(), V(Math.cos(a) * R * 0.5, R * 0.24 + Math.sin(a) * R * 0.5, 0.03)); ecliptic.add(b); }
  ecliptic.position.z = 0.06; g.add(ecliptic);
  const ticks = many(51, new THREE.BoxGeometry(0.016, 0.11, 0.02), m());
  for (let i = 0; i <= 50; i++) { const a = angle(0.5 + i / 100); ticks.put(i, V(Math.cos(a) * R * 0.91, Math.sin(a) * R * 0.91, 0), i % 10 ? 0.7 : 1.35, m().color, { z: a - Math.PI / 2 }); }
  ticks.done(); g.add(ticks);
  const wheels = [[26, 0.62, -0.5, -0.42, 1], [17, 0.41, 0.42, -0.72, -26 / 17], [13, 0.31, -0.95, 0.42, -2]].map(([n, r, x, y, s]) => { const w = gear(n, r, n === 17 ? m2() : m()); w.position.set(x, y, -0.1); w.userData.s = s; g.add(w); return w; });
  const hand = new THREE.Group(), shaft = mesh(new RoundedBoxGeometry(0.05, R * 0.9, 0.04, 3, 0.015), m2(), V(0, R * 0.42, 0)), sun = mesh(new THREE.SphereGeometry(0.12, 32, 20), flame({ emissiveIntensity: 1.2 }), V(0, R * 0.72, 0.02));
  hand.add(shaft, sun); hand.position.z = 0.17; g.add(hand, mesh(new THREE.SphereGeometry(0.1, 32, 20), m(), V(0, 0, 0.17)));
  const lens = mesh(new THREE.SphereGeometry(R * 0.98, 64, 24, 0, TAU, 0, 0.42), glass({ thickness: 0.12, ior: 1.2, dispersion: 6 })); lens.rotation.x = Math.PI / 2; lens.position.z = -R * 0.98 * Math.cos(0.42) + 0.24; lens.scale.set(2.35, 1, 2.35); lens.castShadow = false; g.add(lens);
  const bell = mesh(bellShape(0.42), m(), V(0, R + 0.18, 0)), glow = mesh(new THREE.SphereGeometry(0.085, 24, 16), flame(), V(0, R + 0.2, 0)); g.add(bell, glow);
  const rows = many(80, new THREE.SphereGeometry(0.052, 20, 14), metal(0xffffff, { roughness: 0.18 })); g.add(rows);
  return { g, R, set(u, score, strike, order) {
    wheels.forEach(w => { w.rotation.z = u * TAU * w.userData.s; }); ecliptic.rotation.z = -u * TAU;
    hand.rotation.z = angle(score) - Math.PI / 2; bell.rotation.z = Math.sin(strike * TAU * 2) * 0.32 * (1 - strike); glow.material.emissiveIntensity = 0.6 + 5 * (1 - strike) ** 2; sun.material.emissiveIntensity = 0.9 + 2 * (1 - strike) ** 2;
    for (let i = 0; i < 80; i++) { const [k, c] = order(i), a = k / 80 * TAU + Math.PI / 2; rows.put(i, V(Math.cos(a) * R * 1.13, Math.sin(a) * R * 1.13, 0.02), 1, c); } rows.done();
  } };
}
const angle = s => Math.PI * (1.25 - 1.5 * (s - 0.5) / 0.5);
function bellShape(h) {
  const p = [[0, 1], [0.1, 0.99], [0.2, 0.93], [0.27, 0.8], [0.31, 0.6], [0.36, 0.35], [0.45, 0.14], [0.56, 0.02], [0.58, 0], [0.53, 0], [0.4, 0.14], [0.3, 0.36], [0.25, 0.6], [0.2, 0.8], [0, 0.9]];
  return new THREE.LatheGeometry(p.map(([r, y]) => new THREE.Vector2(r * h, y * h)), 48);
}
const halves = i => (i % 2 ? SILVER : COPPER);

// ------------------------------------------------------------------ two clocks, one fed real labels and one fed dust
export function orlojes({ evidence }) {
  const g = new THREE.Group(), d = evidence.demo.leaky, a = orloj(copper, silver), b = orloj(silver, copper), tags = [];
  a.g.position.set(-2.12, 0.35, 0); b.g.position.set(2.12, 0.35, 0); stand(g, -2.12, -1.4, copper()); stand(g, 2.12, -1.4, silver()); a.g.rotation.y = 0.16; b.g.rotation.y = -0.16; g.add(a.g, b.g);
  const swaps = Array.from({ length: 80 }, (_, i) => i).sort((x, y) => hash(x, 9) - hash(y, 9)), n = 8;
  tags.push({ text: 'real labels', at: V(-2.12, -3.0, 1.5), show: () => 1, cls: 'copper' }, { text: 'shuffled labels', at: V(2.12, -3.0, 1.5), show: () => 1 });
  tags.push({ text: d.real.toFixed(2), at: V(-2.12, -0.92, 0.6), show: () => 1, cls: 'big plate' }, { text: () => d.shams[b.k].toFixed(2), at: V(2.12, -0.92, 0.6), show: () => 1, cls: 'big plate' });
  return { group: g, tags, look: [0, 0, 12.6], update(u) {
    const k = Math.min(n - 1, Math.floor(u * n)), f = u * n - k, prev = d.shams[(k + n - 1) % n]; b.k = k;
    a.set(u, d.real, f, i => [i, i < 40 ? COPPER : SILVER]);
    b.set(-u, mix(prev, d.shams[k], ease(f, 0, 0.3)), f, i => [i, hash(i, 40 + (f > 0.12 ? k : (k + n - 1) % n)) < 0.5 ? COPPER : SILVER]);
  } };
}

// ------------------------------------------------------------------ forty shams of the leaky script, forty of the repaired one
export function bells({ evidence }) {
  const g = new THREE.Group(), tags = [], rows = [['leaky', 1.62], ['fixed', -1.12]].map(([name, y]) => {
    const d = evidence.demo[name], it = many(40, bellShape(0.44), metal(0xffffff, { roughness: 0.25, side: THREE.DoubleSide })), lit = many(40, new THREE.SphereGeometry(0.075, 20, 14), new THREE.MeshBasicMaterial({ color: 0xffffff, toneMapped: false }));
    const spots = Array.from({ length: 40 }, (_, i) => V((i % 10 - 4.5) * 0.8, y - Math.floor(i / 10) * 0.52, 0.3));
    g.add(it, lit);
    for (let r = 0; r < 4; r++) { const bar = mesh(new THREE.CylinderGeometry(0.018, 0.018, 8.1, 16), onyx({ roughness: 0.2 }), V(0, y + 0.41 - r * 0.52, 0.3)); bar.rotation.z = Math.PI / 2; g.add(bar); }
    tags.push({ text: `${d.findings} of ${d.runs}`, at: V(3.2, y + 0.82, 0.4), show: () => 1, cls: 'big amber' }, { text: name === 'leaky' ? 'features chosen on all rows' : 'features chosen inside each fold', at: V(-2.3, y + 0.78, 0.4), show: () => 1, cls: name === 'leaky' ? 'copper' : '' });
    return { d, it, lit, spots, base: name === 'leaky' ? COPPER : SILVER };
  }), c = C(0), tint = C(0);
  return { group: g, tags, look: [0, 0.05, 13.4], update(u) {
    for (const { d, it, lit, spots, base } of rows) {
      for (let i = 0; i < 40; i++) {
        const t = clamp((u - 0.04 - i / 40 * 0.62) / 0.16), hit = d.shams[i] >= 0.7, out = 1 - ease(u, 0.92, 0.99), swing = t > 0 && t < 1 ? Math.sin(t * TAU * 2.5) * 0.42 * (1 - t) : 0;
        it.put(i, spots[i], 0.9, hit && base === SILVER ? tint.copy(SILVER).lerp(AMBER, ease(t, 0, 0.3) * out) : base, { z: swing });
        c.copy(DARK).lerp(AMBER, hit && t > 0 ? out : 0).multiplyScalar(hit && t > 0 ? 1 + 2.4 * (1 - t) * out : 0.6); lit.put(i, V(spots[i].x + swing * 0.12, spots[i].y - 0.03, spots[i].z), 1, c);
      }
      it.done(); lit.done();
    }
  } };
}

// ------------------------------------------------------------------ six flawed analyses beside their repairs
export const SHORT = innerWidth > 820
  ? ['selecting features\non all rows', 'best of\n20 tests', 'testing until\nsignificant', 'oversampling\nbefore the split', 'encoding on\nall rows', 'readings taken\nfor patients']
  : ['selecting\nfeatures on\nall rows', 'best of\n20 tests\n ', 'testing\nuntil\nsignificant', 'oversampling\nbefore\nthe split', 'encoding\non all\nrows', 'readings\ntaken for\npatients'];
export function columns({ evidence }) {
  const g = new THREE.Group(), tags = [], H = 3.7, base = -1.95, list = [];
  evidence.pipelines.forEach(p => {
    const x = (p.pair - 2.5) * 1.34 + (p.side ? 0.28 : -0.28), tube = mesh(new THREE.CylinderGeometry(0.245, 0.245, H, 40, 1, true), new THREE.MeshPhysicalMaterial({ color: 0xcfd8e6, transparent: true, opacity: 0.045, roughness: 0.02, clearcoat: 1, envMapIntensity: 1.1, side: THREE.FrontSide, depthWrite: false }), V(x, base + H / 2, 0)); tube.castShadow = false;
    const lip = ring(0.245, 0.014, p.side ? silver() : copper(), 60); lip.rotation.x = Math.PI / 2; lip.position.set(x, base + H, 0); g.add(lip);
    const m = p.side ? silver({ roughness: 0.3 }) : copper({ roughness: 0.22, emissive: C(0x9a2c0a), emissiveIntensity: 0.45 }), fill = mesh(new THREE.CylinderGeometry(0.185, 0.185, 1, 40), m, V(x, base, 0));
    const foot = mesh(new THREE.CylinderGeometry(0.3, 0.33, 0.12, 40), p.side ? silver() : copper(), V(x, base - 0.06, 0));
    g.add(tube, fill, foot); list.push({ fill, p, x });
    const top = base + Math.max(p.rate, 0.05) * H + 0.24;
    tags.push({ text: p.rate >= 0.995 ? '100%' : (100 * p.rate).toFixed(p.rate < 0.1 ? 1 : 0) + '%', at: V(x, Math.min(top, base + H + 0.22), 0.35), show: u => ease(u, 0.34, 0.42) * (1 - ease(u, 0.92, 0.97)), cls: 'num' + (p.side ? '' : ' copper') });
    if (!p.side) tags.push({ text: SHORT[p.pair], at: V(x + 0.28, base - 0.5, 0.75), show: () => 1, cls: 'tiny' });
  });
  const line = mesh(new THREE.BoxGeometry(8.2, 0.014, 0.014), flame({ emissiveIntensity: 1.6 }), V(0, base + 0.05 * H, 0.33)); line.castShadow = false; g.add(line);
  g.add(plinth(8.5, 1.1, base - 0.12, 0)); tags.push({ text: '5%', at: V(-4.32, base + 0.05 * H, 0.33), show: () => 1, cls: 'tiny amber' });
  return { group: g, tags, look: [0, -0.35, 14.2], update(u) {
    list.forEach(({ fill, p }) => { const h = Math.max(0.004, p.rate * H * ease(u, 0.03 + p.pair * 0.035, 0.32 + p.pair * 0.02) * (1 - ease(u, 0.93, 0.995))); fill.scale.y = h; fill.position.y = base + h / 2; });
    line.material.emissiveIntensity = 1.4 + 0.5 * Math.sin(u * TAU * 2);
  } };
}

// ------------------------------------------------------------------ 24 patients with 10 readings, shuffled by row and by patient
export function platters({ evidence }) {
  const g = new THREE.Group(), tags = [], d = evidence.designs.patients, plates = ['permute', 'cluster'].map((name, s) => {
    const p = new THREE.Group(); p.position.set(s ? 2.2 : -2.2, -0.45, 0); p.rotation.x = 0.42;
    const disc = mesh(new THREE.CylinderGeometry(2.0, 2.06, 0.12, 120), onyx({ clearcoat: 1, roughness: 0.18 })), rim = ring(2.03, 0.04, s ? silver() : copper()); rim.rotation.x = Math.PI / 2; p.add(disc, rim);
    const it = many(240, new THREE.SphereGeometry(0.075, 24, 16), metal(0xffffff, { roughness: 0.16 })); p.add(it); g.add(p);
    stand(g, s ? 2.2 : -2.2, -0.6, s ? silver() : copper()); const label = solid(pct(d[name].rate), 0.62, s ? silver({ roughness: 0.42, clearcoat: 0, emissive: C(0x59606c), emissiveIntensity: 0.3 }) : copper({ roughness: 0.42, clearcoat: 0, emissive: C(0xa8411c), emissiveIntensity: 0.35 }), V(s ? 2.2 : -2.2, 1.42, 0)); g.add(label);
    tags.push({ text: s ? 'patients shuffled whole' : 'rows shuffled one by one', at: V(s ? 2.2 : -2.2, -3.0, 1.5), show: () => 1, cls: s ? '' : 'copper' });
    return { p, it, s };
  });
  const seat = c => { const inner = c < 8, k = inner ? c : c - 8, n = inner ? 8 : 16, a = k / n * TAU + (inner ? 0.2 : 0); return V(Math.cos(a) * (inner ? 0.78 : 1.52), 0.14, Math.sin(a) * (inner ? 0.78 : 1.52)); };
  const off = j => (j ? V(Math.cos(j / 9 * TAU) * 0.165, 0, Math.sin(j / 9 * TAU) * 0.165) : V(0, 0.09, 0));
  const steps = 3, perm = (n, k) => k % steps ? Array.from({ length: n }, (_, i) => i).sort((x, y) => hash(x, 60 + k) - hash(y, 60 + k)) : Array.from({ length: n }, (_, i) => i);
  const rows = [0, 1, 2].map(k => perm(240, k)), pats = [0, 1, 2].map(k => perm(24, k)), q = V();
  const place = i => seat(Math.floor(i / 10)).add(off(i % 10)).multiplyScalar(1);
  return { group: g, tags, look: [0, -0.25, 13.0], update(u) {
    const k = Math.min(steps - 1, Math.floor(u * steps)), f = ease(u * steps - k, 0.3, 0.8);
    for (const { p, it, s } of plates) {
      p.rotation.y = Math.sin(u * TAU) * 0.25;
      for (let i = 0; i < 240; i++) {
        const at = m => { const o = m % steps; return s ? pats[o][Math.floor(i / 10)] * 10 + i % 10 : rows[o][i]; };
        q.lerpVectors(place(at(k)), place(at(k + 1)), f); q.y += Math.sin(f * Math.PI) * (s ? 0.7 : 0.35 + 0.6 * hash(i, 3));
        it.put(i, q, 1, Math.floor(i / 10) % 2 ? SILVER : COPPER);
      }
      it.done();
    }
  } };
}

// ------------------------------------------------------------------ the upper limit after n runs without a false finding, turned on a lathe
export const limit = n => 1 - 0.025 ** (1 / n);
export function horn({ evidence }) {
  const g = new THREE.Group(), tags = [], need = evidence.runs_needed_05, L = 8.2, N = 120, x = n => -L / 2 + (Math.log(n) - Math.log(5)) / (Math.log(N) - Math.log(5)) * L, r = n => limit(n) * 3.7;
  const pts = Array.from({ length: 140 }, (_, i) => { const n = 5 * (N / 5) ** (i / 139); return new THREE.Vector2(r(n), x(n)); });
  const body = mesh(new THREE.LatheGeometry(pts, 120), copper({ side: THREE.DoubleSide, roughness: 0.3, clearcoat: 0.3 })); body.rotation.z = -Math.PI / 2; const h = new THREE.Group(); h.add(body); g.add(h); h.position.y = -0.1;
  const marks = [[5, copper], [20, silver], [need, silver]].map(([n, m]) => { const t = ring(r(n) + 0.03, 0.035, m()); t.rotation.y = Math.PI / 2; t.position.x = x(n); h.add(t); return t; });
  [[5, 1.0, 0.9], [20, 1.0, 0], [need, 1.0, 0]].forEach(([n, , dx]) => { const at = x(n), top = r(n); tags.push({ text: pct(limit(n)), at: V(at + dx, top + 0.55, 0), show: () => 1, cls: 'big' + (n === 5 ? ' copper' : '') }, { text: `${n} runs`, at: V(at + dx * 1.0, -top - 0.62, 0), show: () => 1 }); });
  const beads = many(need, new THREE.SphereGeometry(0.05, 20, 14), metal(0xffffff, { roughness: 0.15 })); h.add(beads);
  h.rotation.y = -0.34; stand(g, 0.75, -0.62, silver()); stand(g, 3.55, -0.32, silver());
  return { group: g, tags, look: [0.1, -0.1, 13.4], update(u) {
    for (let i = 0; i < need; i++) { const t = (u * 2 + i / need) % 1, n = 5 * (N / 5) ** t, a = i * 2.39996 + u * TAU, rr = r(n) + 0.1; beads.put(i, V(x(n), Math.cos(a) * rr, Math.sin(a) * rr), Math.min(1, t * 12, (1 - t) * 12), SILVER); }
    beads.done();
  } };
}

// ------------------------------------------------------------------ 999 shams of a data set that does hold a signal
export function signal({ evidence }) {
  const g = new THREE.Group(), d = evidence.real_signal, lo = 0.3, x = v => (v - lo) / (1 - lo) * 8.2 - 4.1, base = -2.0, w = 6 / 285, tags = [];
  const count = {}, spots = d.shams.map(v => { const b = Math.floor((v - lo) / w), j = (count[b] = (count[b] ?? -1) + 1); return V(x(lo + (b + 0.5) * w) + (j % 2 - 0.5) * 0.108, base + 0.06 + Math.floor(j / 6) * 0.108, (Math.floor(j / 2) % 3 - 1) * 0.112); });
  const it = many(d.shams.length, new THREE.SphereGeometry(0.056, 18, 12), metal(0xffffff, { roughness: 0.2 })); g.add(it);
  const rail = mesh(new RoundedBoxGeometry(8.6, 0.05, 0.86, 3, 0.02), copper(), V(0, base - 0.03, 0)); g.add(rail, plinth(8.5, 0.8, base - 0.05, 0));
  const jewel = new THREE.Group(), gem = mesh(brilliant(0.62), glass({ color: 0xffc98a, thickness: 0.9, ior: 2.1, dispersion: 9, roughness: 0.2, specularIntensity: 0.45, flatShading: true, attenuationColor: C(0xff8a2a), attenuationDistance: 2.2, emissive: C(0xb04a08), emissiveIntensity: 0.3, iridescence: 0.6, iridescenceIOR: 1.7, envMapIntensity: 1.2 })), core = mesh(new THREE.OctahedronGeometry(0.12, 0), flame({ emissiveIntensity: 2.4 }));
  gem.castShadow = false; jewel.add(gem, core); jewel.position.set(x(d.real), 0.1, 0); g.add(jewel);
  const post = mesh(new THREE.CylinderGeometry(0.05, 0.16, 1.3, 32), copper(), V(x(d.real), base + 0.64, 0)), cup = ring(0.3, 0.03, copper()); cup.rotation.x = Math.PI / 2; cup.position.set(x(d.real), -0.68, 0); g.add(post, cup);
  for (const v of [0.4, 0.5, 0.6, 0.7, 0.8, 0.9]) tags.push({ text: v.toFixed(1), at: V(x(v), base - 0.36, 0.5), show: () => 1, cls: 'tiny' });
  tags.push({ text: `real labels ${pct(d.real)}`, at: V(x(d.real) - 1.15, 1.5, 0), show: () => 1, cls: 'big amber' }, { text: '999 shuffled copies', at: V(x(0.5), 1.0, 0), show: u => ease(u, 0.5, 0.58) * (1 - ease(u, 0.9, 0.95)) });
  const p = V();
  return { group: g, tags, look: [0, -0.4, 13.0], update(u) {
    jewel.rotation.y = u * TAU / 2; jewel.position.y = 0.14 + Math.sin(u * TAU) * 0.06;
    const out = ease(u, 0.93, 0.995);
    spots.forEach((s, i) => { const t = clamp((u - 0.02 - (s.y - base) * 0.09 - hash(i, 2) * 0.14) / 0.13), y = mix(4.6 + hash(i, 4), s.y, t * t); p.set(s.x + (1 - t) * (hash(i, 6) - 0.5) * 0.5, y - out * 0.0, s.z); it.put(i, p, t > 0 ? 1 - out : 0, SILVER); }); it.done();
  } };
}
function brilliant(r) {
  const g = new THREE.LatheGeometry([[0, -0.95], [0.98, 0], [1, 0.05], [0.58, 0.42], [0, 0.42]].map(([a, b]) => new THREE.Vector2(a * r, b * r)), 12).toNonIndexed(); g.computeVertexNormals(); return g;
}

// ------------------------------------------------------------------ the printed report, with the works of one clock behind it
export function report({ evidence }) {
  const g = new THREE.Group(), a = orloj(copper, silver), d = evidence.demo.leaky; a.g.position.set(0, 0, 0); g.add(a.g); stand(g, 0, -1.75, copper());
  return { group: g, tags: [], look: [0, 0, 13], update(u) { a.set(u, d.real, (u * 6) % 1, i => [i, i < 40 ? COPPER : SILVER]); } };
}
