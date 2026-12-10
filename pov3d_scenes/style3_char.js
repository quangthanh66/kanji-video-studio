import * as THREE from 'three';

/**
 * Reusable Style 3 Stylized 3D Character (Soft-Vinyl Toy-Diorama Aesthetic)
 * Approved Anatomy & Parts Catalog (total height ~1.56m, grounded cleanly at y = 0):
 *   - Pelvis bridge + 2-segment articulated legs (hip -> knee -> sneaker)
 *   - Sculpted torso + collar + diverse outfits ('hoodie' | 'clerk' | 'chef' | 'salaryman' | 'casual')
 *   - Connected arms (shoulder -> upper -> elbow -> forearm -> cuff -> wrist -> 4-finger+thumb hand)
 *   - 8 Male/Female hairstyles:
 *       Male:   'm_parted' | 'm_fluffy' | 'm_round' | 'm_slick'
 *       Female: 'f_bob'    | 'f_bun'    | 'f_ponytail' | 'f_long'
 *   - 6 Seamless Hats/Caps (via hatStyle or hairStyle):
 *       'cap_clerk' | 'cap_baseball' | 'beanie' | 'bucket' | 'beret' | 'chef_hat'
 *
 * Coordinate convention: character faces +Z.
 *   +X = character's anatomical LEFT  (side = +1, armR in scene)
 *   -X = character's anatomical RIGHT (side = -1, armL in scene)
 */
export function createStyle3Character({
  outfitColor = 0xf59e0b,
  accentColor = 0xfef3c7,
  pantsColor = 0x1e293b,
  hairColor = 0x291d18,
  skinColor = 0xffdfc4,
  outfitStyle = null,   // 'hoodie' | 'clerk' | 'chef' | 'salaryman' | 'casual'
  hairStyle = null,     // 'm_parted' | 'm_fluffy' | 'm_round' | 'm_slick' | 'f_bob' | 'f_bun' | 'f_ponytail' | 'f_long' | 'cap'
  hatStyle = null,      // 'cap_clerk' | 'cap_baseball' | 'beanie' | 'bucket' | 'beret' | 'chef_hat'
  hatColor = null,
  hatAccent = null,
  isClerk = false,      // backwards-compatible flag
  hasCap = false,       // backwards-compatible flag
  hasBackpack = false,
  hasGlasses = false,
  shoeColor = 0xffffff,
  paletteMode = null,   // 'vivid' (original backup) | 'japan_logic' (matte muted warm tone)
} = {}) {
  const urlTheme = (typeof window !== 'undefined' && window.location)
    ? new URLSearchParams(window.location.search).get('theme')
    : null;
  const isJL = (paletteMode || urlTheme) === 'japan_logic';
  const style = outfitStyle || (isClerk ? 'clerk' : 'hoodie');

  // Locked Brand Rule:
  // - Female characters: ONLY 'f_bun' (#6) or 'f_long' (#8), with NO front bangs
  // - Male characters: 100% wear one of the 6 approved hats ('cap_clerk' | 'cap_baseball' | 'beanie' | 'bucket' | 'beret' | 'chef_hat')
  const hatTypes = new Set(['cap_clerk', 'cap_baseball', 'beanie', 'bucket', 'beret', 'chef_hat']);
  const femaleAlias = { f_bun: 'f_bun', bun: 'f_bun', f_long: 'f_long', long: 'f_long', f_bob: 'f_long', bob: 'f_long', f_ponytail: 'f_bun' };

  let resolvedHat = hatStyle;
  let resolvedHair = null;

  if (!resolvedHat && (hasCap || hairStyle === 'cap')) {
    resolvedHat = 'cap_clerk';
  } else if (!resolvedHat && hatTypes.has(hairStyle)) {
    resolvedHat = hairStyle;
  } else if (!resolvedHat && femaleAlias[hairStyle]) {
    resolvedHair = femaleAlias[hairStyle];
  } else if (!resolvedHat) {
    // Default male character -> always wears an approved hat (never bare male hair)
    resolvedHat = style === 'chef' ? 'chef_hat' : (style === 'clerk' ? 'cap_clerk' : 'cap_baseball');
  }

  const root = new THREE.Group();

  // Helper: softly mute saturation when in 'japan_logic' matte retro mode
  function toneColor(hex) {
    const c = new THREE.Color(hex);
    if (isJL) {
      const hsl = {};
      c.getHSL(hsl);
      c.setHSL(hsl.h, hsl.s * 0.68, Math.min(0.86, hsl.l * 0.96));
    }
    return c;
  }

  // Materials: 'japan_logic' = ultra-calm matte clay/picture-book (zero plastic glare); 'vivid' = original soft-vinyl backup
  const rBase = isJL ? 0.86 : 0.46;
  const mBase = isJL ? 0.0 : 0.02;
  const skin = new THREE.MeshStandardMaterial({ color: isJL ? 0xe4ba98 : skinColor, roughness: isJL ? 0.84 : 0.42, metalness: mBase });
  const topMat = new THREE.MeshStandardMaterial({ color: toneColor(outfitColor), roughness: rBase, metalness: mBase });
  const accMat = new THREE.MeshStandardMaterial({ color: toneColor(accentColor), roughness: rBase, metalness: mBase });
  const pantsMat = new THREE.MeshStandardMaterial({ color: toneColor(pantsColor), roughness: isJL ? 0.88 : 0.56, metalness: mBase });
  const hairMat = new THREE.MeshStandardMaterial({ color: isJL ? 0x2b221c : hairColor, roughness: isJL ? 0.86 : 0.38, metalness: isJL ? 0.0 : 0.04 });
  const whiteMat = new THREE.MeshStandardMaterial({ color: isJL ? 0xf3eee1 : 0xffffff, roughness: isJL ? 0.86 : 0.36 });
  const shoeMat = new THREE.MeshStandardMaterial({ color: isJL ? 0xf1ece0 : shoeColor, roughness: isJL ? 0.82 : 0.38 });
  const eyeMat = new THREE.MeshStandardMaterial({ color: isJL ? 0x1b2029 : 0x0f172a, roughness: isJL ? 0.25 : 0.08, metalness: mBase });
  const blushMat = new THREE.MeshStandardMaterial({ color: isJL ? 0xd8929b : 0xff8fa3, roughness: 0.88 });
  const darkMat = new THREE.MeshStandardMaterial({ color: isJL ? 0x2a313c : 0x1e293b, roughness: isJL ? 0.85 : 0.42 });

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

    knee.add(new THREE.Mesh(new THREE.SphereGeometry(0.068, 14, 12), pantsMat));

    const lower = new THREE.Mesh(new THREE.CapsuleGeometry(0.066, 0.11, 10, 16), pantsMat);
    lower.position.y = -0.088;
    lower.castShadow = true;
    knee.add(lower);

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
    for (const sx of [-0.14, 0.14]) {
      const strap = new THREE.Mesh(new THREE.TorusGeometry(0.16, 0.018, 8, 20, Math.PI), darkMat);
      strap.rotation.y = Math.PI / 2;
      strap.position.set(sx, 0.45, -0.02);
      torsoRig.add(strap);
    }
  }

  // ------------------------------------------------------------------
  // 3. Connected Hierarchical Arms + Approved 4-Finger Soft-Vinyl Hand
  //    Shoulder -> UpperArm -> Elbow -> Forearm -> Cuff -> Wrist -> Hand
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

    elbow.add(new THREE.Mesh(new THREE.SphereGeometry(0.060, 16, 12), topMat));

    const fore = new THREE.Mesh(new THREE.CapsuleGeometry(0.055, 0.125, 12, 18), topMat);
    fore.position.y = -0.092; fore.castShadow = true;
    elbow.add(fore);

    const cuff = new THREE.Mesh(new THREE.TorusGeometry(0.055, 0.017, 10, 20), accMat);
    cuff.rotation.x = Math.PI / 2; cuff.position.y = -0.172;
    elbow.add(cuff);

    const wrist = new THREE.Mesh(new THREE.CylinderGeometry(0.036, 0.040, 0.048, 14), skin);
    wrist.position.y = -0.194;
    elbow.add(wrist);

    // Approved 4-finger + anatomical thumb soft-vinyl hand
    // Natural resting orientation: palms face INWARD toward thighs (side profile from front, thumbs point forward +Z).
    // When waving forward, set arm.hand.rotation.y = 0 to open the palm toward the camera!
    const hand = new THREE.Group();
    hand.position.y = -0.214;
    hand.rotation.y = -side * (Math.PI / 2);

    const palm = new THREE.Mesh(new THREE.SphereGeometry(0.056, 22, 16), skin);
    palm.scale.set(1.06, 0.96, 0.56);
    palm.position.set(0, -0.020, 0);
    palm.castShadow = true;
    hand.add(palm);

    const fingerSpecs = [
      { x:  side * 0.036, len: 0.044, r: 0.0155, y: -0.072 }, // Index (next to thumb)
      { x:  side * 0.012, len: 0.052, r: 0.0160, y: -0.078 }, // Middle
      { x: -side * 0.013, len: 0.046, r: 0.0155, y: -0.074 }, // Ring
      { x: -side * 0.036, len: 0.034, r: 0.0140, y: -0.065 }, // Pinky
    ];
    for (const f of fingerSpecs) {
      const fg = new THREE.Mesh(new THREE.CapsuleGeometry(f.r, f.len, 10, 14), skin);
      fg.position.set(f.x, f.y, 0.002);
      fg.rotation.x = -0.06;
      fg.castShadow = true;
      hand.add(fg);
    }

    // Thumb springs from lower +side of palm and points OUTWARD & TOWARD FINGERTIPS (-Y)!
    const thumbPivot = new THREE.Group();
    thumbPivot.position.set(side * 0.046, -0.018, 0.012);
    thumbPivot.rotation.set(-0.18, 0, side * 0.62);
    const thumbMesh = new THREE.Mesh(new THREE.CapsuleGeometry(0.017, 0.038, 10, 14), skin);
    thumbMesh.position.y = -0.022;
    thumbMesh.castShadow = true;
    thumbPivot.add(thumbMesh);
    hand.add(thumbPivot);

    elbow.add(hand);

    return { shoulder, elbow, hand };
  }
  const armL = makeArm(-1);
  const armR = makeArm(1);
  torsoRig.add(armL.shoulder, armR.shoulder);

  // ------------------------------------------------------------------
  // 4. Head + Neck + Approved 8 Hairstyles / 6 Seamless Hats + Face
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
    const ear = new THREE.Mesh(new THREE.SphereGeometry(0.060, 14, 12), skin);
    ear.position.set(sx, 0.265, 0);
    headRig.add(ear);
  }

  if (resolvedHat) {
    // Neat hair tucked cleanly UNDER the hat line (zero bleed-through!)
    const underHair = new THREE.Mesh(
      new THREE.SphereGeometry(0.330, 32, 24, 0, Math.PI * 2, 0, Math.PI * 0.56),
      hairMat
    );
    underHair.position.set(0, 0.295, -0.045); underHair.rotation.x = -0.34;
    headRig.add(underHair);

    const hMat = hatColor ? new THREE.MeshStandardMaterial({ color: hatColor, roughness: 0.48 }) : topMat;
    const hAcc = hatAccent ? new THREE.MeshStandardMaterial({ color: hatAccent, roughness: 0.45 }) : accMat;
    const hat = new THREE.Group();

    if (resolvedHat === 'cap_clerk') {
      hat.position.set(0, 0.405, -0.005); hat.rotation.x = -0.10;
      const crown = new THREE.Mesh(new THREE.SphereGeometry(0.352, 32, 20, 0, Math.PI * 2, 0, Math.PI * 0.50), hMat);
      crown.castShadow = true; hat.add(crown);
      const band = new THREE.Mesh(new THREE.CylinderGeometry(0.351, 0.354, 0.068, 32), hMat);
      band.position.y = 0.022; hat.add(band);
      const stripe = new THREE.Mesh(new THREE.TorusGeometry(0.354, 0.013, 10, 32), hAcc);
      stripe.rotation.x = Math.PI / 2; stripe.position.y = 0.048; hat.add(stripe);
      const btn = new THREE.Mesh(new THREE.SphereGeometry(0.034, 12, 10), hAcc);
      btn.position.y = 0.358; hat.add(btn);
      const brim = new THREE.Mesh(new THREE.CylinderGeometry(0.345, 0.355, 0.032, 28, 1, false, -0.78, 1.56), hMat);
      brim.position.set(0, 0.005, 0.145); brim.rotation.x = 0.08; brim.castShadow = true; hat.add(brim);
    } else if (resolvedHat === 'cap_baseball') {
      hat.position.set(0, 0.41, -0.005); hat.rotation.x = -0.12;
      const crown = new THREE.Mesh(new THREE.SphereGeometry(0.352, 32, 20, 0, Math.PI * 2, 0, Math.PI * 0.50), hMat);
      crown.castShadow = true; hat.add(crown);
      const band = new THREE.Mesh(new THREE.CylinderGeometry(0.351, 0.354, 0.062, 32), hMat);
      band.position.y = 0.02; hat.add(band);
      const patch = new THREE.Mesh(new THREE.SphereGeometry(0.068, 16, 12), whiteMat);
      patch.scale.set(1.0, 1.0, 0.25); patch.position.set(0, 0.14, 0.33); hat.add(patch);
      const btn = new THREE.Mesh(new THREE.SphereGeometry(0.032, 12, 10), whiteMat);
      btn.position.y = 0.356; hat.add(btn);
      const brim = new THREE.Mesh(new THREE.CylinderGeometry(0.35, 0.36, 0.034, 28, 1, false, -0.75, 1.50), whiteMat);
      brim.position.set(0, 0.002, 0.16); brim.rotation.x = 0.10; hat.add(brim);
    } else if (resolvedHat === 'beanie') {
      hat.position.set(0, 0.40, -0.01); hat.rotation.x = -0.14;
      const dome = new THREE.Mesh(new THREE.SphereGeometry(0.352, 32, 20, 0, Math.PI * 2, 0, Math.PI * 0.52), hMat);
      dome.scale.set(1.0, 1.12, 1.0); dome.castShadow = true; hat.add(dome);
      const cuff = new THREE.Mesh(new THREE.TorusGeometry(0.345, 0.056, 14, 32), hAcc);
      cuff.rotation.x = Math.PI / 2; cuff.position.y = 0.02; hat.add(cuff);
      const pom = new THREE.Mesh(new THREE.SphereGeometry(0.088, 18, 14), hAcc);
      pom.position.set(0, 0.43, -0.02); hat.add(pom);
    } else if (resolvedHat === 'bucket') {
      hat.position.set(0, 0.415, -0.005); hat.rotation.x = -0.08;
      const crown = new THREE.Mesh(new THREE.CylinderGeometry(0.31, 0.35, 0.25, 32), hMat);
      crown.position.y = 0.14; crown.castShadow = true; hat.add(crown);
      const topCap = new THREE.Mesh(new THREE.CylinderGeometry(0.31, 0.31, 0.04, 32), hMat);
      topCap.position.y = 0.265; hat.add(topCap);
      const band = new THREE.Mesh(new THREE.CylinderGeometry(0.352, 0.355, 0.048, 32), hAcc);
      band.position.y = 0.04; hat.add(band);
      const brim = new THREE.Mesh(new THREE.CylinderGeometry(0.35, 0.47, 0.035, 32), hMat);
      brim.position.y = 0.005; hat.add(brim);
    } else if (resolvedHat === 'beret') {
      hat.position.set(0.04, 0.52, -0.02); hat.rotation.z = -0.22; hat.rotation.x = -0.10;
      const puff = new THREE.Mesh(new THREE.SphereGeometry(0.38, 32, 20), hMat);
      puff.scale.set(1.12, 0.42, 1.08); puff.castShadow = true; hat.add(puff);
      const stem = new THREE.Mesh(new THREE.CapsuleGeometry(0.018, 0.05, 8, 10), hMat);
      stem.position.set(0, 0.18, 0); stem.rotation.z = 0.25; hat.add(stem);
    } else if (resolvedHat === 'chef_hat') {
      hat.position.set(0, 0.42, -0.01); hat.rotation.x = -0.08;
      const band = new THREE.Mesh(new THREE.CylinderGeometry(0.345, 0.352, 0.16, 32), whiteMat);
      band.position.y = 0.08; hat.add(band);
      for (const [x, y, z, r] of [[0, 0.28, 0, 0.22], [-0.15, 0.25, 0.05, 0.16], [0.15, 0.25, 0.05, 0.16], [0, 0.26, -0.13, 0.17], [0, 0.24, 0.13, 0.15]]) {
        const puff = new THREE.Mesh(new THREE.SphereGeometry(r, 20, 16), whiteMat);
        puff.position.set(x, y, z); puff.castShadow = true; hat.add(puff);
      }
    }
    headRig.add(hat);
  } else {
    // Locked Female Hairstyles ONLY: #6 (f_bun) & #8 (f_long), smooth hairline with ZERO front bangs lump
    const hairBack = new THREE.Mesh(
      new THREE.SphereGeometry(0.338, 32, 24, 0, Math.PI * 2, 0, Math.PI * 0.56),
      hairMat
    );
    hairBack.position.set(0, 0.325, -0.028); hairBack.rotation.x = -0.20; hairBack.castShadow = true;
    headRig.add(hairBack);

    if (resolvedHair === 'f_bun') {
      const bun = new THREE.Mesh(new THREE.SphereGeometry(0.148, 22, 18), hairMat);
      bun.position.set(0, 0.66, -0.14); bun.castShadow = true; headRig.add(bun);
      const tie = new THREE.Mesh(new THREE.TorusGeometry(0.115, 0.022, 10, 22), accMat);
      tie.rotation.x = Math.PI / 2 + 0.35; tie.position.set(0, 0.57, -0.10); headRig.add(tie);
    } else {
      // f_long (#8) — sleek shoulder-length female hair, no front bangs
      for (const s of [-1, 1]) {
        const side = new THREE.Mesh(new THREE.CapsuleGeometry(0.11, 0.34, 12, 16), hairMat);
        side.position.set(s * 0.28, 0.15, -0.05); side.rotation.z = -s * 0.06; headRig.add(side);
      }
      const backLong = new THREE.Mesh(new THREE.CapsuleGeometry(0.26, 0.22, 12, 18), hairMat);
      backLong.scale.set(1.15, 1.0, 0.55); backLong.position.set(0, 0.12, -0.20); headRig.add(backLong);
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
