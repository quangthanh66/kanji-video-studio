import * as THREE from 'three';

/**
 * Reusable Style 3 Stylized 3D Character (Soft-Vinyl Toy-Diorama Aesthetic)
 * Audited anatomical rig & proportions (total height ~1.56m, grounded cleanly at y = 0):
 *   root -> pelvis -> { legL (hip->knee->shoe), legR (hip->knee->shoe) }
 *        -> torsoRig -> {
 *             headRig (neck, head, ears, hair/cap, glasses, eyes, brows, mouth),
 *             armL (shoulder->upper->elbow->forearm->cuff->wrist->hand+thumb),
 *             armR (shoulder->upper->elbow->forearm->cuff->wrist->hand+thumb)
 *           }
 *
 * Coordinate convention: character faces +Z.
 *   +X = character's anatomical LEFT
 *   -X = character's anatomical RIGHT
 */
export function createStyle3Character({
  outfitColor = 0xf59e0b,
  accentColor = 0xfef3c7,
  pantsColor = 0x1e293b,
  hairColor = 0x291d18,
  skinColor = 0xffdfc4,
  outfitStyle = null,   // 'hoodie' | 'clerk' | 'chef' | 'salaryman' | 'casual'
  hairStyle = null,     // 'wave' | 'bob' | 'bun' | 'spiky' | 'cap'
  isClerk = false,      // backwards-compatible flag
  hasCap = false,       // backwards-compatible flag
  hasBackpack = false,
  hasGlasses = false,
  shoeColor = 0xffffff,
} = {}) {
  const style = outfitStyle || (isClerk ? 'clerk' : 'hoodie');
  const hair = hairStyle || (hasCap ? 'cap' : 'wave');

  const root = new THREE.Group();

  // Balanced soft-vinyl PBR materials (smooth satin, never harsh plastic)
  const skin = new THREE.MeshStandardMaterial({ color: skinColor, roughness: 0.42, metalness: 0.02 });
  const topMat = new THREE.MeshStandardMaterial({ color: outfitColor, roughness: 0.48, metalness: 0.02 });
  const accMat = new THREE.MeshStandardMaterial({ color: accentColor, roughness: 0.50, metalness: 0.02 });
  const pantsMat = new THREE.MeshStandardMaterial({ color: pantsColor, roughness: 0.56, metalness: 0.02 });
  const hairMat = new THREE.MeshStandardMaterial({ color: hairColor, roughness: 0.38, metalness: 0.04 });
  const whiteMat = new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.36 });
  const shoeMat = new THREE.MeshStandardMaterial({ color: shoeColor, roughness: 0.38 });
  const eyeMat = new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.08, metalness: 0.05 });
  const blushMat = new THREE.MeshStandardMaterial({ color: 0xff8fa3, roughness: 0.72 });
  const darkMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.42 });

  // ------------------------------------------------------------------
  // 1. Pelvis Bridge + 2-Segment Articulated Legs (grounded at y = 0)
  // ------------------------------------------------------------------
  const pelvis = new THREE.Mesh(new THREE.SphereGeometry(0.215, 24, 16), pantsMat);
  pelvis.scale.set(1.06, 0.62, 0.84);
  pelvis.position.set(0, 0.43, 0);
  pelvis.castShadow = true;
  root.add(pelvis);

  function makeLeg(side) {
    const hip = new THREE.Group();
    hip.position.set(side * 0.112, 0.44, 0);

    const upper = new THREE.Mesh(new THREE.CapsuleGeometry(0.072, 0.11, 10, 16), pantsMat);
    upper.position.y = -0.095;
    upper.castShadow = true;
    hip.add(upper);

    const knee = new THREE.Group();
    knee.position.y = -0.185;
    hip.add(knee);

    const kneeCap = new THREE.Mesh(new THREE.SphereGeometry(0.068, 14, 12), pantsMat);
    knee.add(kneeCap);

    const lower = new THREE.Mesh(new THREE.CapsuleGeometry(0.066, 0.11, 10, 16), pantsMat);
    lower.position.y = -0.088;
    lower.castShadow = true;
    knee.add(lower);

    // Chunky rounded sneaker grounded exactly at y = 0
    const shoeGroup = new THREE.Group();
    shoeGroup.position.set(0, -0.185, 0.028);
    const shoe = new THREE.Mesh(new THREE.CapsuleGeometry(0.068, 0.10, 12, 16), shoeMat);
    shoe.rotation.x = Math.PI / 2;
    shoe.scale.set(1.0, 1.0, 0.88);
    shoe.castShadow = true;
    shoeGroup.add(shoe);
    const sole = new THREE.Mesh(new THREE.BoxGeometry(0.138, 0.028, 0.235), topMat);
    sole.position.set(0, -0.056, 0.0);
    sole.castShadow = true;
    shoeGroup.add(sole);
    knee.add(shoeGroup);

    return { hip, knee };
  }
  const legL = makeLeg(-1);
  const legR = makeLeg(1);
  root.add(legL.hip, legR.hip);

  // ------------------------------------------------------------------
  // 2. Smooth Sculpted Torso (LatheGeometry + collar + outfit details)
  // ------------------------------------------------------------------
  const torsoRig = new THREE.Group();
  torsoRig.position.y = 0.42;
  root.add(torsoRig);

  const tPts = [
    new THREE.Vector2(0.0, 0.0),
    new THREE.Vector2(0.22, 0.02),
    new THREE.Vector2(0.25, 0.14),
    new THREE.Vector2(0.235, 0.42),
    new THREE.Vector2(0.215, 0.55),
    new THREE.Vector2(0.115, 0.61),
    new THREE.Vector2(0.0, 0.62),
  ];
  const torsoMesh = new THREE.Mesh(new THREE.LatheGeometry(tPts, 36), topMat);
  torsoMesh.scale.set(1.06, 1.0, 0.82);
  torsoMesh.castShadow = true;
  torsoRig.add(torsoMesh);

  // Clean bottom hem & neck collar ring
  const hem = new THREE.Mesh(new THREE.TorusGeometry(0.228, 0.030, 12, 32), accMat);
  hem.rotation.x = Math.PI / 2; hem.scale.set(1.06, 0.82, 1.0); hem.position.y = 0.04;
  torsoRig.add(hem);

  const collar = new THREE.Mesh(new THREE.TorusGeometry(0.112, 0.028, 12, 24), accMat);
  collar.rotation.x = Math.PI / 2; collar.position.set(0, 0.60, 0.005);
  torsoRig.add(collar);

  if (style === 'clerk') {
    const apron = new THREE.Mesh(
      new THREE.CylinderGeometry(0.230, 0.258, 0.42, 24, 1, false, -0.85, 1.7),
      whiteMat
    );
    apron.scale.set(1.06, 1.0, 0.85); apron.position.set(0, 0.26, 0.015);
    torsoRig.add(apron);
    const badge = new THREE.Mesh(
      new THREE.BoxGeometry(0.092, 0.052, 0.02),
      new THREE.MeshStandardMaterial({ color: 0xfbbf24, roughness: 0.3 })
    );
    badge.position.set(-0.088, 0.44, 0.205);
    torsoRig.add(badge);
  } else if (style === 'chef') {
    const apron = new THREE.Mesh(
      new THREE.CylinderGeometry(0.232, 0.258, 0.44, 24, 1, false, -0.9, 1.8),
      darkMat
    );
    apron.scale.set(1.06, 1.0, 0.85); apron.position.set(0, 0.25, 0.015);
    torsoRig.add(apron);
    const headband = new THREE.Mesh(new THREE.TorusGeometry(0.12, 0.025, 10, 20), whiteMat);
    headband.rotation.x = Math.PI / 2; headband.position.set(0, 0.59, 0.0);
    torsoRig.add(headband);
  } else if (style === 'salaryman') {
    // Crisp white shirt V + tie on jacket
    const shirtV = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.22, 0.05), whiteMat);
    shirtV.position.set(0, 0.48, 0.175);
    torsoRig.add(shirtV);
    const tie = new THREE.Mesh(new THREE.CapsuleGeometry(0.022, 0.22, 8, 10), accMat);
    tie.position.set(0, 0.41, 0.205);
    torsoRig.add(tie);
  } else if (style === 'hoodie') {
    const hood = new THREE.Mesh(new THREE.TorusGeometry(0.160, 0.048, 14, 28), topMat);
    hood.rotation.x = Math.PI / 2 + 0.18; hood.position.set(0, 0.585, -0.02);
    torsoRig.add(hood);
    const pocket = new THREE.Mesh(new THREE.BoxGeometry(0.25, 0.135, 0.048), accMat);
    pocket.position.set(0, 0.16, 0.20);
    torsoRig.add(pocket);
    for (const sx of [-0.052, 0.052]) {
      const str = new THREE.Mesh(new THREE.CapsuleGeometry(0.010, 0.14, 6, 10), accMat);
      str.position.set(sx, 0.44, 0.20);
      torsoRig.add(str);
    }
  }

  if (hasBackpack) {
    const pack = new THREE.Mesh(
      new THREE.BoxGeometry(0.30, 0.36, 0.15),
      new THREE.MeshStandardMaterial({ color: 0xea580c, roughness: 0.46 })
    );
    pack.position.set(0, 0.31, -0.24);
    pack.castShadow = true;
    torsoRig.add(pack);
    // Straps wrapping over shoulders
    for (const sx of [-0.14, 0.14]) {
      const strap = new THREE.Mesh(new THREE.TorusGeometry(0.16, 0.018, 8, 20, Math.PI), darkMat);
      strap.rotation.y = Math.PI / 2;
      strap.position.set(sx, 0.45, -0.02);
      torsoRig.add(strap);
    }
  }

  // ------------------------------------------------------------------
  // 3. Connected Hierarchical Arms
  //    Shoulder -> UpperArm -> Elbow -> Forearm -> Cuff -> Wrist -> Hand+Thumb
  // ------------------------------------------------------------------
  function makeArm(side) {
    const shoulder = new THREE.Group();
    shoulder.position.set(side * 0.242, 0.505, 0.0);

    const shCap = new THREE.Mesh(new THREE.SphereGeometry(0.076, 18, 14), topMat);
    shCap.castShadow = true;
    shoulder.add(shCap);

    const upper = new THREE.Mesh(new THREE.CapsuleGeometry(0.062, 0.135, 12, 18), topMat);
    upper.position.y = -0.098; upper.castShadow = true;
    shoulder.add(upper);

    const elbow = new THREE.Group();
    elbow.position.y = -0.195;
    shoulder.add(elbow);

    const elbowJoint = new THREE.Mesh(new THREE.SphereGeometry(0.060, 16, 12), topMat);
    elbow.add(elbowJoint);

    const fore = new THREE.Mesh(new THREE.CapsuleGeometry(0.055, 0.125, 12, 18), topMat);
    fore.position.y = -0.092; fore.castShadow = true;
    elbow.add(fore);

    const cuff = new THREE.Mesh(new THREE.TorusGeometry(0.055, 0.017, 10, 20), accMat);
    cuff.rotation.x = Math.PI / 2; cuff.position.y = -0.172;
    elbow.add(cuff);

    // Solid wrist connector so the hand NEVER floats detached from the cuff
    const wrist = new THREE.Mesh(new THREE.CylinderGeometry(0.036, 0.040, 0.055, 14), skin);
    wrist.position.y = -0.195;
    elbow.add(wrist);

    const hand = new THREE.Group();
    hand.position.y = -0.228;
    const palm = new THREE.Mesh(new THREE.SphereGeometry(0.060, 18, 14), skin);
    palm.scale.set(0.95, 1.06, 0.78); palm.castShadow = true;
    hand.add(palm);
    // Smooth finger-mitten tip so hand silhouette reads clearly when waving/pointing
    const fingers = new THREE.Mesh(new THREE.CapsuleGeometry(0.038, 0.032, 10, 14), skin);
    fingers.position.set(0, -0.036, 0.004);
    fingers.scale.set(1.15, 0.9, 0.72);
    hand.add(fingers);
    // Anatomical palm-forward hand: thumb sits on +side when hanging down,
    // so when the arm bends upward to wave (rotation.z), the thumb points INWARD toward the face!
    const thumb = new THREE.Mesh(new THREE.CapsuleGeometry(0.019, 0.032, 8, 10), skin);
    thumb.position.set(side * 0.050, -0.008, 0.022);
    thumb.rotation.z = -side * 0.58;
    hand.add(thumb);
    elbow.add(hand);

    return { shoulder, elbow, hand };
  }
  const armL = makeArm(-1);
  const armR = makeArm(1);
  torsoRig.add(armL.shoulder, armR.shoulder);

  // ------------------------------------------------------------------
  // 4. Head + Neck + Diverse Hairstyles / Cap + Expressive Face
  // ------------------------------------------------------------------
  const headRig = new THREE.Group();
  headRig.position.set(0, 0.635, 0.01);
  torsoRig.add(headRig);

  const neck = new THREE.Mesh(new THREE.CylinderGeometry(0.072, 0.084, 0.13, 18), skin);
  neck.position.y = 0.025;
  headRig.add(neck);

  const head = new THREE.Mesh(new THREE.SphereGeometry(0.315, 36, 28), skin);
  head.scale.set(0.98, 1.03, 0.95); head.position.y = 0.285; head.castShadow = true;
  headRig.add(head);

  for (const sx of [-0.305, 0.305]) {
    const ear = new THREE.Mesh(new THREE.SphereGeometry(0.062, 14, 12), skin);
    ear.position.set(sx, 0.265, 0);
    headRig.add(ear);
  }

  if (hair === 'cap') {
    // Neat hair tucked cleanly UNDER the cap (back + subtle side fringes below rim)
    const underHair = new THREE.Mesh(
      new THREE.SphereGeometry(0.332, 32, 24, 0, Math.PI * 2, 0, Math.PI * 0.56),
      hairMat
    );
    underHair.position.set(0, 0.295, -0.045); underHair.rotation.x = -0.34;
    headRig.add(underHair);

    // Unified seamless cap: full crown + solid headband + attached visor brim (zero hair gap!)
    const capGroup = new THREE.Group();
    capGroup.position.set(0, 0.405, -0.005);
    capGroup.rotation.x = -0.10;

    const capCrown = new THREE.Mesh(
      new THREE.SphereGeometry(0.352, 32, 20, 0, Math.PI * 2, 0, Math.PI * 0.50),
      topMat
    );
    capCrown.castShadow = true;
    capGroup.add(capCrown);

    // Solid rim band joining crown and brim cleanly all the way around
    const capBand = new THREE.Mesh(
      new THREE.CylinderGeometry(0.351, 0.354, 0.068, 32),
      topMat
    );
    capBand.position.y = 0.022;
    capGroup.add(capBand);

    const capStripe = new THREE.Mesh(
      new THREE.TorusGeometry(0.354, 0.012, 10, 32),
      accMat
    );
    capStripe.rotation.x = Math.PI / 2;
    capStripe.position.y = 0.048;
    capGroup.add(capStripe);

    const capBtn = new THREE.Mesh(new THREE.SphereGeometry(0.034, 12, 10), accMat);
    capBtn.position.set(0, 0.358, 0);
    capGroup.add(capBtn);

    // Visor brim attached directly to the front of capBand (same Y!)
    const brim = new THREE.Mesh(
      new THREE.CylinderGeometry(0.345, 0.355, 0.032, 28, 1, false, -0.78, 1.56),
      topMat
    );
    brim.position.set(0, 0.005, 0.145);
    brim.rotation.x = 0.08;
    brim.castShadow = true;
    capGroup.add(brim);

    headRig.add(capGroup);
  } else {
    // Hair base dome for non-cap styles
    const hairBack = new THREE.Mesh(
      new THREE.SphereGeometry(0.338, 32, 24, 0, Math.PI * 2, 0, Math.PI * 0.56),
      hairMat
    );
    hairBack.position.set(0, 0.325, -0.028); hairBack.rotation.x = -0.20; hairBack.castShadow = true;
    headRig.add(hairBack);

    if (hair === 'bun') {
      const bun = new THREE.Mesh(new THREE.SphereGeometry(0.135, 20, 16), hairMat);
      bun.position.set(0, 0.64, -0.16); bun.castShadow = true;
      headRig.add(bun);
      const bangs = new THREE.Mesh(new THREE.SphereGeometry(0.20, 20, 16), hairMat);
      bangs.scale.set(1.38, 0.42, 0.85); bangs.position.set(0, 0.53, 0.12);
      headRig.add(bangs);
    } else if (hair === 'bob') {
      const bobL = new THREE.Mesh(new THREE.CapsuleGeometry(0.095, 0.22, 10, 14), hairMat);
      bobL.position.set(-0.27, 0.23, -0.04); bobL.rotation.z = 0.08; headRig.add(bobL);
      const bobR = new THREE.Mesh(new THREE.CapsuleGeometry(0.095, 0.22, 10, 14), hairMat);
      bobR.position.set(0.27, 0.23, -0.04); bobR.rotation.z = -0.08; headRig.add(bobR);
      const bangs = new THREE.Mesh(new THREE.SphereGeometry(0.21, 20, 16), hairMat);
      bangs.scale.set(1.36, 0.44, 0.88); bangs.position.set(0, 0.54, 0.11);
      headRig.add(bangs);
    } else if (hair === 'spiky') {
      // Soft fluffy parted puffs (Memoji / Nintendo style — NO sharp cones!)
      const puffs = [
        [-0.14, 0.54, 0.10, 0.145, 1.15, 0.85, 0.95],
        [0.02,  0.58, 0.11, 0.165, 1.20, 0.82, 0.95],
        [0.16,  0.53, 0.08, 0.140, 1.10, 0.85, 0.95],
        [-0.04, 0.57, -0.06, 0.180, 1.35, 0.78, 1.05],
      ];
      for (const [x, y, z, r, sx, sy, sz] of puffs) {
        const pf = new THREE.Mesh(new THREE.SphereGeometry(r, 20, 16), hairMat);
        pf.position.set(x, y, z);
        pf.scale.set(sx, sy, sz);
        pf.castShadow = true;
        headRig.add(pf);
      }
    } else if (hair === 'round') {
      // Clean smooth rounded fringe
      const bangs = new THREE.Mesh(new THREE.SphereGeometry(0.21, 24, 18), hairMat);
      bangs.scale.set(1.36, 0.46, 0.88); bangs.position.set(0, 0.54, 0.11);
      headRig.add(bangs);
    } else {
      // Default soft stylized wave
      const wave = new THREE.Mesh(new THREE.SphereGeometry(0.225, 24, 18), hairMat);
      wave.scale.set(1.34, 0.50, 0.90); wave.position.set(0.04, 0.55, 0.11); wave.rotation.z = -0.18;
      headRig.add(wave);
    }
  }

  const nose = new THREE.Mesh(
    new THREE.SphereGeometry(0.028, 12, 10),
    new THREE.MeshStandardMaterial({ color: 0xf4bfa0, roughness: 0.48 })
  );
  nose.position.set(0, 0.255, 0.305);
  headRig.add(nose);

  const eyes = [];
  const brows = [];
  for (const sx of [-0.102, 0.102]) {
    const eg = new THREE.Group();
    eg.position.set(sx, 0.302, 0.286);
    const eye = new THREE.Mesh(new THREE.SphereGeometry(0.038, 16, 14), eyeMat);
    eye.scale.set(0.9, 1.15, 0.55);
    eg.add(eye);
    const gl = new THREE.Mesh(new THREE.SphereGeometry(0.013, 8, 8), whiteMat);
    gl.position.set(-0.011, 0.015, 0.02);
    eg.add(gl);
    headRig.add(eg);
    eyes.push(eg);

    const br = new THREE.Mesh(new THREE.CapsuleGeometry(0.012, 0.068, 6, 10), hairMat);
    br.rotation.z = Math.PI / 2;
    br.position.set(sx, 0.382, 0.278);
    headRig.add(br);
    brows.push(br);

    const bl = new THREE.Mesh(new THREE.SphereGeometry(0.044, 12, 10), blushMat);
    bl.scale.set(1.3, 0.55, 0.3);
    bl.position.set(sx * 1.55, 0.238, 0.264);
    headRig.add(bl);
  }

  if (hasGlasses) {
    const gMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.25, metalness: 0.4 });
    for (const sx of [-0.102, 0.102]) {
      const rim = new THREE.Mesh(new THREE.TorusGeometry(0.068, 0.010, 10, 22), gMat);
      rim.position.set(sx, 0.302, 0.312);
      headRig.add(rim);
    }
    const bridge = new THREE.Mesh(new THREE.BoxGeometry(0.068, 0.014, 0.014), gMat);
    bridge.position.set(0, 0.306, 0.315);
    headRig.add(bridge);
  }

  // Expressive mouths
  const mSmile = new THREE.Mesh(
    new THREE.TorusGeometry(0.056, 0.014, 10, 22, Math.PI),
    new THREE.MeshStandardMaterial({ color: 0xd94646, roughness: 0.4 })
  );
  mSmile.rotation.z = Math.PI;
  mSmile.position.set(0, 0.196, 0.286);
  headRig.add(mSmile);

  const mOpen = new THREE.Mesh(
    new THREE.SphereGeometry(0.046, 16, 12),
    new THREE.MeshStandardMaterial({ color: 0xc22b3a, roughness: 0.4 })
  );
  mOpen.scale.set(1.1, 0.8, 0.4);
  mOpen.position.set(0, 0.186, 0.288);
  mOpen.visible = false;
  headRig.add(mOpen);

  const mFlat = new THREE.Mesh(
    new THREE.CapsuleGeometry(0.012, 0.088, 6, 10),
    new THREE.MeshStandardMaterial({ color: 0x7c2d12, roughness: 0.4 })
  );
  mFlat.rotation.z = Math.PI / 2;
  mFlat.position.set(0, 0.186, 0.292);
  mFlat.visible = false;
  headRig.add(mFlat);

  function setMood(mood, blink = false) {
    mSmile.visible = mood === 'smile';
    mOpen.visible = mood === 'surprised' || mood === 'talk';
    mFlat.visible = mood === 'awkward';
    eyes.forEach(e => { e.scale.y = blink ? 0.14 : (mood === 'surprised' ? 1.25 : 1.0); });
    if (mood === 'awkward') {
      brows[0].rotation.z = Math.PI / 2 + 0.22;
      brows[1].rotation.z = Math.PI / 2 - 0.22;
      brows[0].position.y = 0.376; brows[1].position.y = 0.376;
    } else if (mood === 'surprised') {
      brows[0].rotation.z = Math.PI / 2; brows[1].rotation.z = Math.PI / 2;
      brows[0].position.y = 0.415; brows[1].position.y = 0.415;
    } else {
      brows[0].rotation.z = Math.PI / 2; brows[1].rotation.z = Math.PI / 2;
      brows[0].position.y = 0.382; brows[1].position.y = 0.382;
    }
  }

  return { root, torsoRig, headRig, armL, armR, legL, legR, setMood };
}
