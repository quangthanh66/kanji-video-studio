import * as THREE from 'three';

/**
 * Reusable Style 3 Stylized 3D Character (Overcooked / Memoji-Pro Soft Vinyl Aesthetic)
 * Full hierarchical skeletal rig:
 *   root -> torsoRig -> { headRig (eyes, brows, mouth, hair), armL (shoulder->elbow->hand), armR }
 *        -> { legL, legR }
 */
export function createStyle3Character({
  outfitColor = 0xf59e0b,
  accentColor = 0xfef3c7,
  pantsColor = 0x1e293b,
  hairColor = 0x291d18,
  skinColor = 0xffdfc4,
  isClerk = false,
  hasCap = false,
  hasBackpack = false,
} = {}) {
  const root = new THREE.Group();

  const skin = new THREE.MeshStandardMaterial({ color: skinColor, roughness: 0.44 });
  const topMat = new THREE.MeshStandardMaterial({ color: outfitColor, roughness: 0.50 });
  const accMat = new THREE.MeshStandardMaterial({ color: accentColor, roughness: 0.52 });
  const pantsMat = new THREE.MeshStandardMaterial({ color: pantsColor, roughness: 0.58 });
  const hairMat = new THREE.MeshStandardMaterial({ color: hairColor, roughness: 0.40 });
  const whiteMat = new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.35 });
  const eyeMat = new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.08 });
  const blushMat = new THREE.MeshStandardMaterial({ color: 0xff8fa3, roughness: 0.72 });

  // 1. Legs + Chunky Sneakers (grounded cleanly at y = 0)
  const legL = new THREE.Group(); legL.position.set(-0.115, 0.44, 0); root.add(legL);
  const legR = new THREE.Group(); legR.position.set(0.115, 0.44, 0); root.add(legR);
  for (const lg of [legL, legR]) {
    const legMesh = new THREE.Mesh(new THREE.CapsuleGeometry(0.072, 0.24, 12, 18), pantsMat);
    legMesh.position.y = -0.18; legMesh.castShadow = true; lg.add(legMesh);
    const shoe = new THREE.Mesh(new THREE.CapsuleGeometry(0.076, 0.10, 12, 16), whiteMat);
    shoe.rotation.x = Math.PI / 2; shoe.position.set(0, -0.365, 0.04); shoe.castShadow = true; lg.add(shoe);
    const sole = new THREE.Mesh(new THREE.BoxGeometry(0.145, 0.03, 0.24), topMat);
    sole.position.set(0, -0.425, 0.04); lg.add(sole);
  }

  // 2. Smooth Sculpted Hoodie / Uniform Torso (LatheGeometry)
  const torsoRig = new THREE.Group();
  torsoRig.position.y = 0.40;
  root.add(torsoRig);

  const tPts = [
    new THREE.Vector2(0.0, 0.0),
    new THREE.Vector2(0.23, 0.02),
    new THREE.Vector2(0.26, 0.14),
    new THREE.Vector2(0.24, 0.44),
    new THREE.Vector2(0.22, 0.56),
    new THREE.Vector2(0.12, 0.62),
    new THREE.Vector2(0.0, 0.63),
  ];
  const torsoMesh = new THREE.Mesh(new THREE.LatheGeometry(tPts, 36), topMat);
  torsoMesh.scale.set(1.06, 1.0, 0.82);
  torsoMesh.castShadow = true;
  torsoRig.add(torsoMesh);

  const hem = new THREE.Mesh(new THREE.TorusGeometry(0.235, 0.032, 12, 32), accMat);
  hem.rotation.x = Math.PI / 2; hem.scale.set(1.06, 0.82, 1.0); hem.position.y = 0.04;
  torsoRig.add(hem);

  if (isClerk) {
    const apron = new THREE.Mesh(new THREE.CylinderGeometry(0.235, 0.265, 0.42, 24, 1, false, -0.85, 1.7), whiteMat);
    apron.scale.set(1.06, 1.0, 0.85); apron.position.set(0, 0.26, 0.015);
    torsoRig.add(apron);
    const badge = new THREE.Mesh(new THREE.BoxGeometry(0.095, 0.055, 0.02), new THREE.MeshStandardMaterial({ color: 0xfbbf24, roughness: 0.3 }));
    badge.position.set(-0.09, 0.44, 0.21);
    torsoRig.add(badge);
  } else {
    const hood = new THREE.Mesh(new THREE.TorusGeometry(0.165, 0.052, 14, 28), topMat);
    hood.rotation.x = Math.PI / 2 + 0.18; hood.position.set(0, 0.59, -0.02);
    torsoRig.add(hood);
    const pocket = new THREE.Mesh(new THREE.BoxGeometry(0.26, 0.14, 0.05), accMat);
    pocket.position.set(0, 0.16, 0.205);
    torsoRig.add(pocket);
    for (const sx of [-0.055, 0.055]) {
      const str = new THREE.Mesh(new THREE.CapsuleGeometry(0.011, 0.15, 6, 10), accMat);
      str.position.set(sx, 0.45, 0.205);
      torsoRig.add(str);
    }
  }

  if (hasBackpack) {
    const pack = new THREE.Mesh(new THREE.BoxGeometry(0.32, 0.38, 0.16), new THREE.MeshStandardMaterial({ color: 0xea580c, roughness: 0.45 }));
    pack.position.set(0, 0.32, -0.25);
    pack.castShadow = true;
    torsoRig.add(pack);
  }

  // 3. Connected Hierarchical Arms (Shoulder -> Upper -> Elbow -> Forearm -> Cuff -> Hand+Thumb)
  function makeArm(side) {
    const shoulder = new THREE.Group();
    shoulder.position.set(side * 0.245, 0.51, 0.0);

    const shCap = new THREE.Mesh(new THREE.SphereGeometry(0.078, 18, 14), topMat);
    shCap.castShadow = true;
    shoulder.add(shCap);

    const upper = new THREE.Mesh(new THREE.CapsuleGeometry(0.064, 0.14, 12, 18), topMat);
    upper.position.y = -0.10; upper.castShadow = true;
    shoulder.add(upper);

    const elbow = new THREE.Group();
    elbow.position.y = -0.20;
    shoulder.add(elbow);

    elbow.add(new THREE.Mesh(new THREE.SphereGeometry(0.062, 16, 12), topMat));

    const fore = new THREE.Mesh(new THREE.CapsuleGeometry(0.056, 0.13, 12, 18), topMat);
    fore.position.y = -0.095; fore.castShadow = true;
    elbow.add(fore);

    const cuff = new THREE.Mesh(new THREE.TorusGeometry(0.056, 0.018, 10, 20), accMat);
    cuff.rotation.x = Math.PI / 2; cuff.position.y = -0.175;
    elbow.add(cuff);

    const hand = new THREE.Group();
    hand.position.y = -0.225;
    const palm = new THREE.Mesh(new THREE.SphereGeometry(0.064, 18, 14), skin);
    palm.scale.set(0.95, 1.08, 0.85); palm.castShadow = true;
    hand.add(palm);
    const thumb = new THREE.Mesh(new THREE.CapsuleGeometry(0.020, 0.032, 8, 10), skin);
    thumb.position.set(-side * 0.052, 0.01, 0.025);
    thumb.rotation.z = side * 0.65;
    hand.add(thumb);
    elbow.add(hand);

    return { shoulder, elbow, hand };
  }
  const armL = makeArm(-1);
  const armR = makeArm(1);
  torsoRig.add(armL.shoulder, armR.shoulder);

  // 4. Head + Neck + Hair + Expressive Face
  const headRig = new THREE.Group();
  headRig.position.set(0, 0.65, 0.01);
  torsoRig.add(headRig);

  const neck = new THREE.Mesh(new THREE.CylinderGeometry(0.075, 0.088, 0.12, 18), skin);
  neck.position.y = 0.02;
  headRig.add(neck);

  const head = new THREE.Mesh(new THREE.SphereGeometry(0.32, 36, 28), skin);
  head.scale.set(0.98, 1.04, 0.95); head.position.y = 0.28; head.castShadow = true;
  headRig.add(head);

  for (const sx of [-0.31, 0.31]) {
    const ear = new THREE.Mesh(new THREE.SphereGeometry(0.066, 14, 12), skin);
    ear.position.set(sx, 0.26, 0);
    headRig.add(ear);
  }

  const hairBack = new THREE.Mesh(new THREE.SphereGeometry(0.345, 32, 24, 0, Math.PI * 2, 0, Math.PI * 0.56), hairMat);
  hairBack.position.set(0, 0.32, -0.03); hairBack.rotation.x = -0.22; hairBack.castShadow = true;
  headRig.add(hairBack);
  if (!hasCap) {
    const wave = new THREE.Mesh(new THREE.SphereGeometry(0.23, 24, 18), hairMat);
    wave.scale.set(1.35, 0.52, 0.92); wave.position.set(0.04, 0.55, 0.11); wave.rotation.z = -0.18;
    headRig.add(wave);
  } else {
    const capTop = new THREE.Mesh(new THREE.SphereGeometry(0.362, 28, 20, 0, Math.PI * 2, 0, Math.PI * 0.44), topMat);
    capTop.position.set(0, 0.35, -0.01); capTop.rotation.x = -0.14; capTop.castShadow = true;
    headRig.add(capTop);
    const capBtn = new THREE.Mesh(new THREE.SphereGeometry(0.036, 12, 10), accMat);
    capBtn.position.set(0, 0.71, -0.04);
    headRig.add(capBtn);
    const brim = new THREE.Mesh(new THREE.CylinderGeometry(0.34, 0.35, 0.032, 28, 1, false, -0.82, 1.64), topMat);
    brim.position.set(0, 0.43, 0.15); brim.rotation.x = 0.08;
    headRig.add(brim);
  }

  const nose = new THREE.Mesh(new THREE.SphereGeometry(0.030, 12, 10), new THREE.MeshStandardMaterial({ color: 0xf4bfa0, roughness: 0.5 }));
  nose.position.set(0, 0.25, 0.31);
  headRig.add(nose);

  const eyes = [];
  const brows = [];
  for (const sx of [-0.105, 0.105]) {
    const eg = new THREE.Group();
    eg.position.set(sx, 0.30, 0.29);
    const eye = new THREE.Mesh(new THREE.SphereGeometry(0.039, 16, 14), eyeMat);
    eye.scale.set(0.9, 1.15, 0.55);
    eg.add(eye);
    const gl = new THREE.Mesh(new THREE.SphereGeometry(0.013, 8, 8), whiteMat);
    gl.position.set(-0.011, 0.015, 0.02);
    eg.add(gl);
    headRig.add(eg);
    eyes.push(eg);

    const br = new THREE.Mesh(new THREE.CapsuleGeometry(0.015, 0.068, 6, 10), hairMat);
    br.rotation.z = Math.PI / 2 + (sx < 0 ? 0.10 : -0.10);
    br.position.set(sx, 0.39, 0.28);
    headRig.add(br);
    brows.push(br);

    const blush = new THREE.Mesh(new THREE.SphereGeometry(0.042, 10, 8), blushMat);
    blush.scale.set(1.2, 0.6, 0.25);
    blush.position.set(sx * 1.6, 0.23, 0.27);
    headRig.add(blush);
  }

  const mouthSmile = new THREE.Mesh(new THREE.TorusGeometry(0.052, 0.013, 10, 18, Math.PI), new THREE.MeshStandardMaterial({ color: 0xa8433e }));
  mouthSmile.rotation.z = Math.PI;
  mouthSmile.position.set(0, 0.165, 0.295);
  headRig.add(mouthSmile);

  const mouthOpen = new THREE.Mesh(new THREE.SphereGeometry(0.042, 14, 12), new THREE.MeshStandardMaterial({ color: 0xb94a48 }));
  mouthOpen.scale.set(1.1, 0.9, 0.45);
  mouthOpen.position.set(0, 0.16, 0.295);
  mouthOpen.visible = false;
  headRig.add(mouthOpen);

  function setMood(mood, blink = false) {
    eyes.forEach((e) => { e.scale.y = blink ? 0.12 : (mood === 'surprised' ? 1.25 : 1.0); });
    if (mood === 'awkward' || mood === 'surprised') {
      brows[0].rotation.z = Math.PI / 2 + 0.30;
      brows[1].rotation.z = Math.PI / 2 - 0.30;
      mouthSmile.visible = false;
      mouthOpen.visible = true;
      mouthOpen.scale.set(0.75, 0.95, 0.45);
    } else if (mood === 'talk') {
      brows[0].rotation.z = Math.PI / 2 + 0.08;
      brows[1].rotation.z = Math.PI / 2 - 0.08;
      mouthSmile.visible = false;
      mouthOpen.visible = true;
      mouthOpen.scale.set(1.2, 0.85, 0.45);
    } else {
      brows[0].rotation.z = Math.PI / 2 + 0.10;
      brows[1].rotation.z = Math.PI / 2 - 0.10;
      mouthSmile.visible = true;
      mouthOpen.visible = false;
    }
  }

  return { root, torsoRig, headRig, armL, armR, legL, legR, setMood };
}
