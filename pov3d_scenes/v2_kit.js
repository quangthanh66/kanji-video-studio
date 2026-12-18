/**
 * v2_kit.js — shared helpers for Format V2 scenes (Ep09+).
 * Scene files own their layout + renderAt(t) (real seconds); this module
 * gives the stage, textures, materials, POV hand, food props and NPC poses.
 */
import * as THREE from 'three';

export const JP_FONT = '"Yu Gothic", "YuGothic", "Meiryo", "Noto Sans CJK JP", sans-serif';
export const EN_FONT = '"Segoe UI", Arial, sans-serif';

export function createStage({ bg = 0xefe3c8, fog = [16, 34], exposure = 1.02, fov = 57, hemi = [0xfff3dc, 0xb59a72, 1.35] } = {}) {
  const W = window.innerWidth || 1080, H = window.innerHeight || 1920;
  const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
  renderer.setSize(W, H, false);
  renderer.setPixelRatio(1);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = exposure;
  document.body.appendChild(renderer.domElement);
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(bg);
  scene.fog = new THREE.Fog(bg, fog[0], fog[1]);
  const camera = new THREE.PerspectiveCamera(fov, W / H, 0.05, 60);
  scene.add(camera);
  scene.add(new THREE.HemisphereLight(hemi[0], hemi[1], hemi[2]));
  const maxAniso = renderer.capabilities.getMaxAnisotropy();
  const theme = new URLSearchParams(window.location.search).get('theme') || 'japan_logic';

  let seed = 11;
  const rnd = () => (seed = (seed * 9301 + 49297) % 233280) / 233280;
  function canvas(w, h) { const c = document.createElement('canvas'); c.width = w; c.height = h; return [c, c.getContext('2d')]; }
  function tex(c, rx, ry) {
    const t = new THREE.CanvasTexture(c);
    t.anisotropy = maxAniso;
    t.colorSpace = THREE.SRGBColorSpace;
    if (rx) { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(rx, ry || rx); }
    return t;
  }
  const M = (o) => new THREE.MeshStandardMaterial(Object.assign({ roughness: 0.85 }, o));
  function box(w, h, d, mat, x, y, z, shadow = true, parent = scene) {
    const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat);
    m.position.set(x, y, z);
    m.castShadow = shadow; m.receiveShadow = true;
    parent.add(m);
    return m;
  }
  function plane(w, h, mat, x, y, z, rx = 0, ry = 0, parent = scene) {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), mat);
    m.position.set(x, y, z); m.rotation.set(rx, ry, 0); m.receiveShadow = true;
    parent.add(m);
    return m;
  }
  function woodTex(base, dark, rep) {
    const [c, x] = canvas(512, 512);
    x.fillStyle = base; x.fillRect(0, 0, 512, 512);
    for (let i = 0; i < 8; i++) { x.fillStyle = 'rgba(0,0,0,0.10)'; x.fillRect(0, i * 64, 512, 2); }
    x.strokeStyle = dark; x.lineWidth = 1.5;
    for (let i = 0; i < 40; i++) {
      const y = rnd() * 512; x.beginPath(); x.moveTo(0, y);
      for (let k = 0; k <= 8; k++) x.lineTo(k * 64, y + Math.sin(k + i) * 4);
      x.stroke();
    }
    return tex(c, rep, rep);
  }
  function tileTex(a, b, n, rep) {
    const [c, x] = canvas(512, 512);
    const s = 512 / n;
    for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) { x.fillStyle = (i + j) % 2 ? a : b; x.fillRect(i * s, j * s, s, s); }
    x.strokeStyle = 'rgba(0,0,0,0.12)'; x.lineWidth = 2;
    for (let i = 0; i <= n; i++) { x.beginPath(); x.moveTo(i * s, 0); x.lineTo(i * s, 512); x.stroke(); x.beginPath(); x.moveTo(0, i * s); x.lineTo(512, i * s); x.stroke(); }
    return tex(c, rep, rep);
  }
  function plasterTex(col = '#e9dcc0') {
    const [c, x] = canvas(256, 256);
    x.fillStyle = col; x.fillRect(0, 0, 256, 256);
    for (let i = 0; i < 1400; i++) { x.fillStyle = `rgba(120,100,70,${rnd() * 0.08})`; x.fillRect(rnd() * 256, rnd() * 256, 2, 2); }
    return tex(c, 4, 2);
  }
  // Generic sign face: draw(ctx, w, h) paints it; returns {norm, glow} textures
  function signPair(w, h, draw) {
    const make = (glow) => {
      const [c, x] = canvas(w, h);
      x.fillStyle = glow ? '#ffd84a' : '#4a3020'; x.fillRect(0, 0, w, h);
      x.fillStyle = '#f8f1e0'; x.beginPath(); x.roundRect(24, 24, w - 48, h - 48, 16); x.fill();
      if (glow) { x.strokeStyle = '#ffffff'; x.lineWidth = 10; x.beginPath(); x.roundRect(38, 38, w - 76, h - 76, 12); x.stroke(); }
      x.textAlign = 'center'; x.textBaseline = 'middle';
      draw(x, w, h);
      return tex(c);
    };
    return { norm: make(false), glow: make(true) };
  }
  function signMaterial(pair) {
    return new THREE.MeshStandardMaterial({ map: pair.norm, emissive: 0xffffff, emissiveMap: pair.norm, emissiveIntensity: 0.18, roughness: 0.8 });
  }
  function setGlow(mat, pair, on, t) {
    const p = on ? 0.5 + 0.5 * Math.sin(t * 6.0) : 0;
    mat.map = on ? pair.glow : pair.norm; mat.emissiveMap = mat.map;
    mat.emissiveIntensity = on ? 0.35 + 0.35 * p : 0.18;
  }
  return { THREE, renderer, scene, camera, theme, rnd, canvas, tex, M, box, plane, woodTex, tileTex, plasterTex, signPair, signMaterial, setGlow };
}

// ---------- easing ----------
export const clamp01 = (v) => Math.max(0, Math.min(1, v));
export const smooth = (v) => { v = clamp01(v); return v * v * (3 - 2 * v); };
export const lerp = (a, b, p) => a + (b - a) * p;
export const lerp3 = (a, b, p) => [lerp(a[0], b[0], p), lerp(a[1], b[1], p), lerp(a[2], b[2], p)];
export const seg = (t, a, b) => smooth((t - a) / (b - a));

// ---------- POV hand (camera child) ----------
export function makePovHand(st, sleeveColor = 0x4a5a6e) {
  const { THREE, M, camera } = st;
  const g = new THREE.Group();
  const skin = M({ color: 0xe4ba98, roughness: 0.84 });
  const sleeve = new THREE.Mesh(new THREE.CylinderGeometry(0.058, 0.07, 0.46, 16), M({ color: sleeveColor, roughness: 0.88 }));
  sleeve.rotation.x = Math.PI / 2; sleeve.position.set(0, -0.01, 0.26); g.add(sleeve);
  const palm = new THREE.Mesh(new THREE.SphereGeometry(0.062, 16, 14), skin); palm.scale.set(1.02, 0.62, 1.15); g.add(palm);
  for (let i = 0; i < 4; i++) {
    const f = new THREE.Mesh(new THREE.CapsuleGeometry(0.014, 0.07, 6, 10), skin);
    f.rotation.x = Math.PI / 2 + 0.75; f.position.set(-0.034 + i * 0.023, -0.03, -0.07); g.add(f);
  }
  const th = new THREE.Mesh(new THREE.CapsuleGeometry(0.015, 0.052, 6, 10), skin);
  th.rotation.set(0.35, 0.15, 0.65); th.position.set(-0.062, -0.014, -0.012); g.add(th);
  const held = new THREE.Group(); g.add(held);
  g.visible = false;
  camera.add(g);
  return { group: g, held };
}

// ---------- food & tableware ----------
export function makePlate(st, r = 0.12, color = 0xf7f4ee) {
  const { THREE, M } = st;
  const g = new THREE.Group();
  const p = new THREE.Mesh(new THREE.CylinderGeometry(r, r * 0.72, 0.022, 28), M({ color, roughness: 0.35 }));
  p.position.y = 0.011; p.castShadow = true; p.receiveShadow = true; g.add(p);
  const rim = new THREE.Mesh(new THREE.TorusGeometry(r * 0.93, 0.006, 6, 28), M({ color: 0x3b5b7a, roughness: 0.4 }));
  rim.rotation.x = Math.PI / 2; rim.position.y = 0.023; g.add(rim);
  return g;
}
// small food pieces: kind = karaage | shrimp | cake | roll | salad | nigiri_salmon | nigiri_tuna | nigiri_otoro
export function makeFood(st, kind) {
  const { THREE, M } = st;
  const g = new THREE.Group();
  const add = (geo, col, x, y, z, sx = 1, sy = 1, sz = 1, rx = 0, ry = 0) => {
    const m = new THREE.Mesh(geo, M({ color: col, roughness: 0.7 }));
    m.position.set(x, y, z); m.scale.set(sx, sy, sz); m.rotation.set(rx, ry, 0); m.castShadow = true; g.add(m); return m;
  };
  if (kind === 'karaage') { for (let i = 0; i < 3; i++) add(new THREE.SphereGeometry(0.03, 10, 8), 0xa8642a, (i - 1) * 0.035, 0.03, (i % 2) * 0.02, 1, 0.8, 1); }
  else if (kind === 'shrimp') { add(new THREE.CapsuleGeometry(0.018, 0.09, 6, 10), 0xd9a441, 0, 0.022, 0, 1, 1, 1, Math.PI / 2, 0.4); add(new THREE.ConeGeometry(0.02, 0.03, 8), 0xe2553a, 0.03, 0.022, 0.05, 1, 1, 1, Math.PI / 2, 0); }
  else if (kind === 'cake') { add(new THREE.CylinderGeometry(0.045, 0.045, 0.05, 3), 0xf3e2c3, 0, 0.025, 0); add(new THREE.SphereGeometry(0.014, 8, 6), 0xd23a3a, 0, 0.06, 0); }
  else if (kind === 'roll') { for (let i = 0; i < 3; i++) { add(new THREE.CylinderGeometry(0.024, 0.024, 0.03, 14), 0x1f2a22, (i - 1) * 0.052, 0.015, 0); add(new THREE.CylinderGeometry(0.019, 0.019, 0.032, 12), 0xf5f2ea, (i - 1) * 0.052, 0.016, 0); } }
  else if (kind === 'salad') { for (let i = 0; i < 6; i++) add(new THREE.SphereGeometry(0.026, 8, 6), i % 3 ? 0x6f9a3a : 0xd8443a, Math.cos(i) * 0.03, 0.025 + (i % 2) * 0.012, Math.sin(i) * 0.03, 1.2, 0.6, 1.2); }
  else if (kind.startsWith('nigiri')) {
    const top = { nigiri_salmon: 0xf08a4b, nigiri_tuna: 0xb3263a, nigiri_otoro: 0xf2a7a0 }[kind];
    for (let i = 0; i < 2; i++) {
      add(new THREE.CapsuleGeometry(0.018, 0.05, 6, 10), 0xf7f5ee, (i - 0.5) * 0.07, 0.02, 0, 1, 0.85, 1, 0, Math.PI / 2 + Math.PI / 2, 0);
      const slab = add(new THREE.BoxGeometry(0.045, 0.012, 0.085), top, (i - 0.5) * 0.07, 0.042, 0);
      if (kind === 'nigiri_salmon') { for (let k = 0; k < 3; k++) add(new THREE.BoxGeometry(0.046, 0.002, 0.004), 0xfbe3cf, (i - 0.5) * 0.07, 0.049, -0.03 + k * 0.03); }
      slab.castShadow = true;
    }
    g.children.forEach(c => { if (c.geometry.type === 'CapsuleGeometry') c.rotation.set(Math.PI / 2, 0, 0); });
  }
  return g;
}

// ---------- NPC poses (style3_char rig) ----------
export function restPose(ch, blink) {
  ch.armL.shoulder.rotation.set(0, 0, -0.12); ch.armL.elbow.rotation.set(-0.18, 0, 0); ch.armL.hand.rotation.y = Math.PI / 2;
  ch.armR.shoulder.rotation.set(0, 0, 0.12); ch.armR.elbow.rotation.set(-0.18, 0, 0); ch.armR.hand.rotation.y = -Math.PI / 2;
  ch.headRig.rotation.set(0, 0, 0); ch.torsoRig.rotation.set(0, 0, 0);
  ch.setMood('smile', blink);
}
export function gaspPose(ch, t) {
  const j = Math.sin(t * 14) * 0.05;
  ch.armL.shoulder.rotation.set(-0.45, 0, -1.15 + j); ch.armL.elbow.rotation.set(0, 0, -1.0); ch.armL.hand.rotation.y = 0;
  ch.armR.shoulder.rotation.set(-0.45, 0, 1.15 - j); ch.armR.elbow.rotation.set(0, 0, 1.0); ch.armR.hand.rotation.y = 0;
  ch.torsoRig.rotation.set(-0.08, 0, 0);
  ch.setMood('surprised', false);
}
export function waveR(ch, t) {     // armR raised, palm toward camera
  ch.armR.shoulder.rotation.set(-0.35, 0, 1.2); ch.armR.elbow.rotation.set(0, 0, 0.95 + Math.sin(t * 7) * 0.2); ch.armR.hand.rotation.y = 0;
}
export function waveL(ch, t) {
  ch.armL.shoulder.rotation.set(-0.35, 0, -1.2); ch.armL.elbow.rotation.set(0, 0, -(0.95 + Math.sin(t * 7) * 0.2)); ch.armL.hand.rotation.y = 0;
}
export function pointL(ch) {        // points to the character's right side (-x when facing +z)
  ch.armL.shoulder.rotation.set(-0.35, 0, -1.35); ch.armL.elbow.rotation.set(0, 0, -0.1); ch.armL.hand.rotation.y = 0;
}
export function offerBoth(ch, amt) {   // both forearms forward (serving / presenting)
  ch.armL.shoulder.rotation.set(-0.9 * amt, 0, -0.15); ch.armL.elbow.rotation.set(-0.6 * amt, 0, 0); ch.armL.hand.rotation.y = Math.PI / 2;
  ch.armR.shoulder.rotation.set(-0.9 * amt, 0, 0.15); ch.armR.elbow.rotation.set(-0.6 * amt, 0, 0); ch.armR.hand.rotation.y = -Math.PI / 2;
}
export function bow(ch, amt) {
  ch.torsoRig.rotation.set(0.42 * amt, 0, 0);
  ch.armL.shoulder.rotation.set(0.15 * amt, 0, -0.08); ch.armR.shoulder.rotation.set(0.15 * amt, 0, 0.08);
}
export function talk(ch, t, on) { if (on) ch.setMood(Math.sin(t * 15) > 0 ? 'talk' : 'smile', false); }
export function place(ch, spot) { ch.root.position.set(spot[0], spot[1], spot[2]); ch.root.rotation.y = spot[3]; }

// ---------- Format V3: cartoon outline (inverted hull) ----------
// Adds a black back-face shell pushed out along the normals to every mesh under root,
// so Style 3 characters and key props read like a cel-shaded cartoon.
export function addOutline(root, thick = 0.008, color = 0x1a1a22) {
  const mat = new THREE.MeshBasicMaterial({ color, side: THREE.BackSide });
  mat.onBeforeCompile = (sh) => {
    sh.uniforms.uThick = { value: thick };
    sh.vertexShader = 'uniform float uThick;\n' + sh.vertexShader.replace(
      '#include <begin_vertex>', '#include <begin_vertex>\n transformed += normalize(normal) * uThick;');
  };
  const meshes = [];
  root.traverse((o) => { if (o.isMesh && !o.userData.isOutline && o.geometry && o.geometry.attributes.normal) meshes.push(o); });
  for (const m of meshes) {
    const sx = Math.abs(m.getWorldScale(new THREE.Vector3()).x) || 1;
    const om = mat.clone();
    const k = (thick / sx).toFixed(5);
    om.onBeforeCompile = (sh) => {
      sh.vertexShader = sh.vertexShader.replace('#include <begin_vertex>', `#include <begin_vertex>\n transformed += normalize(normal) * ${k};`);
    };
    om.customProgramCacheKey = () => 'outline_' + k;
    const o = new THREE.Mesh(m.geometry, om);
    o.userData.isOutline = true; o.castShadow = false; o.receiveShadow = false;
    o.renderOrder = -1;
    m.add(o);
  }
  return root;
}

// ---------- seated pose (thighs forward, shins down); lower root.y by ~0.2 ----------
export function sitPose(ch) {
  for (const L of [ch.legL, ch.legR]) { L.hip.rotation.x = -Math.PI / 2; L.knee.rotation.x = Math.PI / 2; }
}
