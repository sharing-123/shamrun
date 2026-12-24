import * as THREE from 'three';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { FontLoader } from 'three/addons/loaders/FontLoader.js';
import { Reflector } from 'three/addons/objects/Reflector.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { BokehPass } from 'three/addons/postprocessing/BokehPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import * as build from './scenes.js';

const { ease, FLOOR } = build, $ = s => document.querySelector(s), esc = s => s.replaceAll('&', '&amp;').replaceAll('<', '&lt;');
const [evidence, font] = await Promise.all([fetch('evidence.json').then(r => r.json()), new FontLoader().loadAsync('https://cdn.jsdelivr.net/npm/three@0.170.0/examples/fonts/gentilis_regular.typeface.json')]);
await Promise.all(['400 40px "Bodoni Moda"', 'italic 400 40px "Bodoni Moda"', '400 16px "Hanken Grotesk"', '400 16px "IBM Plex Mono"'].map(f => document.fonts.load(f)));
build.useFont(font);
const capture = location.search.includes('capture'), pct = (x, d = 1) => (100 * x).toFixed(d) + '%';
const E = evidence, leaky = E.demo.leaky, fixed = E.demo.fixed, pat = E.designs.patients, need = E.runs_needed_05, sig = E.real_signal;
const pair = (a, la, b, lb) => `<div class="pair"><div><b class="copper">${a}</b><span>${la}</span></div><div><b>${b}</b><span>${lb}</span></div></div>`;

const text = innerWidth > 820 ? E.demo.text : E.demo.text.replace(/(?<=\d)  (#*)( +)(?=\d)/g, (_, b) => '  ' + '#'.repeat(b.length / 2).padEnd(21));
function typed(u) {
  const n = Math.floor(ease(u, 0.02, 0.62) * text.length * (1 - ease(u, 0.985, 1)));
  return esc(text.slice(0, n)).replace(/^\$.*$/gm, '<i>$&</i>').replace(/(\d+ of \d+ still claimed a finding)/g, '<b>$1</b>') + '<span class="caret">_</span>' + `<span style="visibility:hidden">${esc(text.slice(n))}</span>`;
}
const CHAPTERS = [
  { id: 'orlojes', seconds: 8, html: () => `<h2>Both clocks strike. One was fed <em>dust</em>.</h2><p>The script on the left scored ${pct(leaky.real, 0)} on its data. The one on the right is the same script, given shuffled labels. It scores ${pct(median(leaky.shams), 0)} at the median.</p>` },
  { id: 'bells', seconds: 7, html: () => `<h2>${leaky.findings} of ${leaky.runs} shams <em>claimed</em> a finding</h2><p>The data is noise, and an accuracy of 70% counts as a finding. The upper script picks its features before it splits the rows. Moving that one step inside the folds leaves ${fixed.findings}.</p>` },
  { id: 'columns', seconds: 7, html: () => `<h2>Six ways to find <em>nothing</em>, and the repairs</h2><p>Copper is the flawed analysis, silver the sound one. Each was run on ${E.pipelines[0].runs.toLocaleString('en')} shams, and a sound one should stay near the 5% line.</p>` },
  { id: 'platters', seconds: 7, html: () => `<h2>Shuffle the <em>wrong thing</em> and a bad analysis looks clean</h2><p>24 patients, 10 readings each, treated as 240 independent rows. Row shuffling reports ${pct(pat.permute.rate)} false findings. Shuffling patients reports ${pct(pat.cluster.rate)}. shamrun warns when a column looks like this.</p>` },
  { id: 'horn', seconds: 7, html: () => `<h2>No false finding in 20 runs still allows <em>${pct(build.limit(20))}</em></h2><p>The horn is the upper end of the 95% interval when every sham comes back clean. It takes ${need} clean runs before it narrows to 5%.</p>` },
  { id: 'signal', seconds: 7, html: () => `<h2>A real signal stands <em>apart</em></h2><p>Breast tumour measurements from ${sig.rows} patients. The best of ${sig.runs} shuffled copies reached ${pct(Math.max(...sig.shams))}. The real labels gave ${pct(sig.real)}, so p = ${sig.p}.</p>` },
  { id: 'report', seconds: 8, wide: true, html: u => `<div class="sheet"><pre>${typed(u)}</pre></div>` },
];
function median(a) { const s = [...a].sort((x, y) => x - y); return s[s.length >> 1]; }

const renderer = new THREE.WebGLRenderer({ canvas: $('#gl'), antialias: true, preserveDrawingBuffer: capture, powerPreference: 'high-performance' });
renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.12; renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(32, 1, 0.5, 160), INK = new THREE.Color(0x060403);
scene.background = INK; scene.fog = new THREE.Fog(INK, 17, 44);
scene.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture; scene.environmentIntensity = 0.5;
const key = new THREE.SpotLight(0xffd9b0, 150, 40, 0.62, 0.75, 1.9), rim = new THREE.DirectionalLight(0xaebfe0, 1.5), low = new THREE.PointLight(0xff7a35, 30, 18);
key.castShadow = true; key.shadow.mapSize.set(2048, 2048); key.shadow.radius = 7; key.shadow.bias = -0.0004; key.shadow.normalBias = 0.02; scene.add(key, key.target, rim, rim.target, low);

// Polished obsidian. A dim mirror, with a second plane that only holds the shadows.
const mirror = new Reflector(new THREE.PlaneGeometry(400, 90), { color: 0x2c2624, textureWidth: 1024, textureHeight: 1024, multisample: 4 });
mirror.rotation.x = -Math.PI / 2; mirror.position.set(80, FLOOR, 0);
mirror.material.fragmentShader = `uniform vec3 color; uniform sampler2D tDiffuse; varying vec4 vUv; varying vec3 at;
  void main(){ vec2 q = vUv.xy / vUv.w; vec3 c = vec3(0.0); for (int i = -3; i <= 3; i++) c += texture2D(tDiffuse, q + vec2(0.0006, 0.0021) * float(i)).rgb; c /= 7.0;
    float far = smoothstep(9.0, 1.0, abs(at.y)); gl_FragColor = vec4(c * color * 2.6 * far + vec3(0.0022, 0.0015, 0.0011), 1.0); }`;
mirror.material.vertexShader = 'uniform mat4 textureMatrix; varying vec4 vUv; varying vec3 at; void main(){ at = position; vUv = textureMatrix * vec4(position, 1.0); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }';
const shade = new THREE.Mesh(new THREE.PlaneGeometry(400, 90), new THREE.ShadowMaterial({ opacity: 0.72 })); shade.rotation.x = -Math.PI / 2; shade.position.set(80, FLOOR + 0.004, 0); shade.receiveShadow = true; scene.add(mirror, shade);

// The hall behind the stations, tall silver ribs with a copper course.
const GAP = 24, ribs = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.05, 0.05, 16, 12), new THREE.MeshStandardMaterial({ color: 0x8b5a42, metalness: 1, roughness: 0.35 }), 110), o3 = new THREE.Object3D();
for (let i = 0; i < 110; i++) { o3.position.set(-24 + i * 2, 4, -11 - 1.6 * Math.cos(i * 2 / GAP * Math.PI * 2)); o3.updateMatrix(); ribs.setMatrixAt(i, o3.matrix); } scene.add(ribs);
const glow = new THREE.Mesh(new THREE.PlaneGeometry(400, 34), new THREE.ShaderMaterial({ fog: false, depthWrite: false, uniforms: { x: { value: 0 } },
  vertexShader: 'varying vec3 p; void main(){ p = (modelMatrix * vec4(position, 1.0)).xyz; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
  fragmentShader: `uniform float x; varying vec3 p; float n(vec2 q){ return fract(sin(dot(q, vec2(12.9898, 78.233))) * 43758.5453); }
    void main(){ float r = length((p.xy - vec2(x, 0.6)) * vec2(0.075, 0.12)); vec3 c = vec3(0.0024, 0.0016, 0.0012) + vec3(0.070, 0.026, 0.012) * exp(-r * r * 2.2) + vec3(0.012, 0.014, 0.020) * exp(-r * r * 0.7); gl_FragColor = vec4(c + (n(gl_FragCoord.xy) - 0.5) * 0.0035, 1.0); }` }));
glow.position.set(80, 6, -14); scene.add(glow);
const dust = new Float32Array(2400 * 3).map((_, i) => { const h = (Math.abs(Math.sin(i * 91.7 + 3)) * 43758.5) % 1; return [h * 190 - 20, h * 11 - 3, h * 16 - 9][i % 3]; });
const motes = new THREE.Points(new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(dust, 3)), new THREE.PointsMaterial({ color: 0xffb870, size: 0.03, transparent: true, opacity: 0.55, depthWrite: false, blending: THREE.AdditiveBlending })); scene.add(motes);

const stations = CHAPTERS.map((c, i) => { const s = build[c.id]({ evidence }); s.group.position.x = i * GAP; scene.add(s.group); return s; });
const composer = new EffectComposer(renderer, new THREE.WebGLRenderTarget(4, 4, { type: THREE.HalfFloatType, samples: 4 }));
const lens = new BokehPass(scene, camera, { focus: 13, aperture: 0.0006, maxblur: 0.007 }), bloom = new UnrealBloomPass(new THREE.Vector2(1, 1), 0.24, 0.5, 1.05);
composer.addPass(new RenderPass(scene, camera)); composer.addPass(lens); composer.addPass(bloom); composer.addPass(new OutputPass());
const small = () => innerWidth <= 820, pointer = { x: 0, y: 0 };
function size() { const r = Math.min(devicePixelRatio, 2); renderer.setPixelRatio(r); composer.setPixelRatio(r); renderer.setSize(innerWidth, innerHeight, false); composer.setSize(innerWidth, innerHeight); }
addEventListener('resize', size); size();
addEventListener('pointermove', e => { pointer.x = e.clientX / innerWidth - 0.5; pointer.y = e.clientY / innerHeight - 0.5; });

const box = $('#tags'), v = new THREE.Vector3();
const nodes = stations.map(s => s.tags.map(t => { const d = document.createElement('div'); d.className = 't ' + (t.cls || ''); box.appendChild(d); return d; }));
function tags(i, u, alpha) {
  stations.forEach((s, k) => s.tags.forEach((t, j) => {
    const n = nodes[k][j], o = k === i ? t.show(u) * alpha : 0; n.style.opacity = o; if (!o) return;
    const words = typeof t.text === 'function' ? t.text() : t.text; if (n.textContent !== words) n.textContent = words;
    v.copy(t.at).applyMatrix4(s.group.matrixWorld).project(camera); n.style.transform = `translate(${((v.x + 1) / 2 * innerWidth).toFixed(1)}px, ${((1 - v.y) / 2 * innerHeight).toFixed(1)}px) translate(-50%, -50%)`;
  }));
}
const side = i => (CHAPTERS[i].wide ? 'wide' : i % 2 ? 'right' : 'left'), SHIFT = { left: 0.205, right: -0.205, wide: 0.33 };

// s is the place along the hall, a whole number at each station. The camera pulls back and glides, with no cut.
function draw(s, clock, shiftTo, drop = 0, back = 1) {
  const last = CHAPTERS.length - 1, i = Math.min(last - 1, Math.max(0, Math.floor(s))), f = ease(s - i, 0.14, 0.86), near = Math.round(Math.min(last, Math.max(0, i + f)));
  const a = stations[i].look, b = stations[i + 1].look, w = innerWidth, h = innerHeight, far = small() ? 2.32 : Math.max(1, 1.9 / (w / h)), arc = Math.sin(f * Math.PI);
  const x = mix(a[0], b[0], f) + (i + f) * GAP, y = mix(a[1], b[1], f), z = mix(a[2], b[2], f) * far * 1.06 * back + arc * 5, c = clock(near), sway = Math.sin(c * Math.PI * 2);
  camera.aspect = w / h; camera.position.set(x + sway * 0.55 + pointer.x * 1.6 - arc * 3, y + 0.75 + arc * 1.3 - pointer.y * 0.9, z); camera.lookAt(x + arc * 3, y, 0);
  const shift = small() ? 0 : shiftTo ?? mix(SHIFT[side(i)], SHIFT[side(i + 1)], f);
  camera.setViewOffset(w, h, -shift * w, small() ? h * 0.18 : h * drop, w, h); camera.updateProjectionMatrix(); camera.updateMatrixWorld();
  key.position.set(x - 4.5, 9.5, 9); key.target.position.set(x, -0.6, 0); rim.position.set(x + 7, 5, -8); rim.target.position.set(x, 0, 0); low.position.set(x + 4, 2, 8); glow.material.uniforms.x.value = x;
  stations.forEach((t, k) => { t.group.visible = Math.abs(k - i - f) < 1.4; if (t.group.visible) { t.update(clock(k)); t.group.updateMatrixWorld(true); } });
  lens.uniforms.focus.value = camera.position.distanceTo(v.set(x, y, 0.2)); motes.position.x = sway * 0.12;
  const calm = 1 - ease(Math.min(f, 1 - f), 0, 0.05); tags(near, c, calm); composer.render(); return { near, calm };
}
const panel = $('#panel'); let shown = '';
function write(html, cls, opacity = 1) { if (html !== shown) { panel.innerHTML = html; shown = html; } panel.className = cls; panel.style.opacity = opacity; }
function show(s, clock) { const { near, calm } = draw(s, clock); document.body.className = side(near); write(CHAPTERS[near].html(clock(near)), side(near), calm); }

const N = CHAPTERS.length, frac = x => ((x % 1) + 1) % 1;
window.shot = {
  chapters: CHAPTERS.map(c => ({ id: c.id, seconds: c.seconds })),
  clip(id, u) { show(CHAPTERS.findIndex(c => c.id === id), () => u); },
  // Dwell, glide, dwell. Each station plays its middle part while the camera is with it.
  journey(t) { const k = t * N, i = Math.min(N - 1, Math.floor(k)), d = k - i, s = i + (i < N - 1 ? Math.max(0, (d - 0.62) / 0.38) : 0); show(s, n => Math.min(0.9, Math.max(0.02, 0.1 + 0.62 * (k - n + 0.12)))); },
  banner(u) { document.body.className = 'banner'; draw(0, () => u, 0, 0.17, 1.22); write('<h1>sham<em>run</em></h1><p>Run your analysis on data with nothing in it. Count how often it finds something.</p>', ''); },
};
if (!capture) {
  $('#scroll').style.height = N * 150 + 'vh';
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches; let at = 0, last = '';
  const tick = now => {
    const target = scrollY / Math.max(1, document.documentElement.scrollHeight - innerHeight) * (N - 1); at += (target - at) * (still ? 1 : 0.07);
    const sign = at.toFixed(4) + innerWidth + innerHeight; if (!still || sign !== last) show(still ? Math.round(at) : at, n => (still ? 0.7 : frac(now / 1000 / CHAPTERS[n].seconds))); last = sign; requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}
function mix(a, b, f) { return a + (b - a) * f; }
document.documentElement.classList.add('live'); window.ready = true;
