import * as THREE from 'three';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

export type PyramidPhase = 'idle' | 'ready' | 'analyzing' | 'complete' | 'error';

export interface PyramidTierSpec {
  num: string;
  en: string;
  vi: string;
  short: string;
  color: string;
  text: string;
  darkColor: string;
  darkEdge: string;
  darkText: string;
}

export interface PyramidSceneState {
  phase: PyramidPhase;
  locale: 'en' | 'vi';
  activeIndex: number | null;
  hoveredIndex: number | null;
  exploded: boolean;
  separationFactor?: number;
  paused: boolean;
  detailOpen: boolean;
  reducedMotion: boolean;
  variant: 'hero' | 'login' | 'analysis';
}

export interface PyramidSceneCallbacks {
  onHover: (idx: number | null) => void;
  onSelect: (idx: number) => void;
  onWebGLError: () => void;
}

interface TierBuild {
  group: THREE.Group;
  bodyMesh: THREE.Mesh;
  bodyMat: THREE.MeshPhysicalMaterial;
  collarMat: THREE.MeshStandardMaterial;
  ribMat: THREE.MeshStandardMaterial;
  seamMat: THREE.MeshBasicMaterial;
  edgeMat: THREE.LineBasicMaterial;
  plaques: Array<{ mesh: THREE.Mesh; mat: THREE.MeshBasicMaterial; angle: number }>;
  baseY: number;
  rt: number;
  rb: number;
  h: number;
  texEn: THREE.CanvasTexture;
  texVi: THREE.CanvasTexture;
  texDarkEn: THREE.CanvasTexture;
  texDarkVi: THREE.CanvasTexture;
}

/**
 * Generates a tileable procedural silicon-archaeology circuit pattern used for
 * subtle bump/roughness/emissive detail across the hexagonal tier facets.
 */
function makeCircuitDetailTextures() {
  const size = 512;
  const bumpCanvas = document.createElement('canvas');
  bumpCanvas.width = size;
  bumpCanvas.height = size;
  const bCtx = bumpCanvas.getContext('2d');

  const emitCanvas = document.createElement('canvas');
  emitCanvas.width = size;
  emitCanvas.height = size;
  const eCtx = emitCanvas.getContext('2d');

  if (bCtx && eCtx) {
    bCtx.fillStyle = '#7c7c7c';
    bCtx.fillRect(0, 0, size, size);

    eCtx.fillStyle = '#000000';
    eCtx.fillRect(0, 0, size, size);

    // Subtle stratified horizontal geological/data striations
    for (let y = 0; y < size; y += 16) {
      const bright = y % 64 === 0 ? '#a8a8a8' : '#8b8b8b';
      bCtx.fillStyle = bright;
      bCtx.fillRect(0, y, size, y % 64 === 0 ? 2 : 1);
    }

    // Crisp etched PCB trace paths + micro-via pads
    const tracks = [
      [24, 72, 148, 72, 184, 108, 312, 108],
      [64, 176, 172, 176, 210, 138, 420, 138],
      [44, 268, 190, 268, 224, 302, 464, 302],
      [92, 376, 240, 376, 278, 338, 444, 338],
      [32, 448, 160, 448, 204, 404, 386, 404],
      [290, 56, 356, 56, 396, 96, 490, 96],
      [260, 224, 344, 224, 378, 258, 488, 258],
    ];

    bCtx.lineCap = 'round';
    bCtx.lineJoin = 'round';
    eCtx.lineCap = 'round';
    eCtx.lineJoin = 'round';

    for (let i = 0; i < tracks.length; i++) {
      const t = tracks[i];
      bCtx.strokeStyle = '#525252';
      bCtx.lineWidth = 3;
      bCtx.beginPath();
      bCtx.moveTo(t[0], t[1]);
      for (let p = 2; p < t.length; p += 2) bCtx.lineTo(t[p], t[p + 1]);
      bCtx.stroke();

      eCtx.strokeStyle = i % 2 === 0 ? '#9ef7d4' : '#4ade80';
      eCtx.lineWidth = 2;
      eCtx.beginPath();
      eCtx.moveTo(t[0], t[1]);
      for (let p = 2; p < t.length; p += 2) eCtx.lineTo(t[p], t[p + 1]);
      eCtx.stroke();

      // Terminal nodes / vias
      for (const endIdx of [0, t.length - 2]) {
        const vx = t[endIdx];
        const vy = t[endIdx + 1];
        bCtx.fillStyle = '#cfcfcf';
        bCtx.beginPath();
        bCtx.arc(vx, vy, 4.5, 0, Math.PI * 2);
        bCtx.fill();

        eCtx.fillStyle = '#d1fae5';
        eCtx.beginPath();
        eCtx.arc(vx, vy, 3.5, 0, Math.PI * 2);
        eCtx.fill();
      }
    }
  }

  const bumpMap = new THREE.CanvasTexture(bumpCanvas);
  bumpMap.wrapS = THREE.RepeatWrapping;
  bumpMap.wrapT = THREE.RepeatWrapping;
  bumpMap.repeat.set(3, 1);

  const emissiveMap = new THREE.CanvasTexture(emitCanvas);
  emissiveMap.wrapS = THREE.RepeatWrapping;
  emissiveMap.wrapT = THREE.RepeatWrapping;
  emissiveMap.repeat.set(3, 1);
  emissiveMap.colorSpace = THREE.SRGBColorSpace;

  return { bumpMap, emissiveMap };
}

/**
 * Generates an architectural glass-trimmed plaque texture for each tier face.
 */
function makeTierPlaqueTexture(
  num: string,
  label: string,
  fgColor: string,
  darkMode: boolean,
  aspectRatio: number
): THREE.CanvasTexture {
  const h = 192;
  const w = Math.max(460, Math.round(h * aspectRatio));
  const canvas = document.createElement('canvas');
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext('2d');

  if (ctx) {
    ctx.clearRect(0, 0, w, h);

    // Subtle inset metallic bracket corners for telemetry authenticity
    const padX = Math.round(w * 0.08);
    const padY = 26;
    const boxW = w - padX * 2;
    const boxH = h - padY * 2;

    ctx.fillStyle = darkMode ? 'rgba(4, 20, 14, 0.42)' : 'rgba(255, 255, 255, 0.22)';
    ctx.beginPath();
    ctx.roundRect(padX, padY, boxW, boxH, 16);
    ctx.fill();

    ctx.strokeStyle = darkMode ? 'rgba(110, 231, 183, 0.34)' : 'rgba(4, 120, 87, 0.22)';
    ctx.lineWidth = 2;
    ctx.stroke();

    // Accent corner ticks
    const tick = 14;
    ctx.strokeStyle = darkMode ? '#6EE7B7' : fgColor;
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(padX, padY + tick);
    ctx.lineTo(padX, padY);
    ctx.lineTo(padX + tick, padY);
    ctx.moveTo(w - padX - tick, padY);
    ctx.lineTo(w - padX, padY);
    ctx.lineTo(w - padX, padY + tick);
    ctx.moveTo(padX, h - padY - tick);
    ctx.lineTo(padX, h - padY);
    ctx.lineTo(padX + tick, h - padY);
    ctx.moveTo(w - padX - tick, h - padY);
    ctx.lineTo(w - padX, h - padY);
    ctx.lineTo(w - padX, h - padY - tick);
    ctx.stroke();

    // Small mono index badge on top/left
    const fontFamily = '"Inter", "Segoe UI", Arial, sans-serif';
    const monoFont = '"JetBrains Mono", "Consolas", monospace';
    ctx.textBaseline = 'middle';
    ctx.textAlign = 'center';

    ctx.font = `700 22px ${monoFont}`;
    ctx.fillStyle = darkMode ? '#6EE7B7' : fgColor;
    ctx.globalAlpha = darkMode ? 0.92 : 0.82;
    ctx.fillText(`STRATUM ${num}`, w / 2, padY + 34);

    // Main title sized cleanly to fit inside the recessed plate
    ctx.globalAlpha = 1;
    let size = label.length > 14 ? 44 : 50;
    const maxW = boxW - 44;
    ctx.font = `800 ${size}px ${fontFamily}`;
    while (ctx.measureText(label).width > maxW && size > 24) {
      size -= 2;
      ctx.font = `800 ${size}px ${fontFamily}`;
    }

    ctx.shadowColor = darkMode ? 'rgba(0, 0, 0, 0.82)' : 'rgba(255, 255, 255, 0.55)';
    ctx.shadowBlur = darkMode ? 12 : 4;
    ctx.fillStyle = fgColor;
    ctx.fillText(label, w / 2, h / 2 + 18);
  }

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 8;
  return tex;
}

/**
 * Generates a precision calibrated degree dial texture for the architectural turntable plinth.
 */
function makeDialTexture(darkMode: boolean): THREE.CanvasTexture {
  const size = 1024;
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d');

  if (ctx) {
    const c = size / 2;
    ctx.clearRect(0, 0, size, size);

    const accent = darkMode ? 'rgba(52, 211, 153, 0.65)' : 'rgba(5, 150, 105, 0.55)';
    const subtle = darkMode ? 'rgba(110, 231, 183, 0.22)' : 'rgba(5, 150, 105, 0.18)';
    const amber = darkMode ? 'rgba(251, 191, 36, 0.72)' : 'rgba(180, 83, 9, 0.55)';

    // Concentric calibration rings
    for (const [radius, color, width] of [
      [c * 0.94, accent, 3],
      [c * 0.85, subtle, 2],
      [c * 0.71, accent, 2],
      [c * 0.54, subtle, 1.5],
    ] as const) {
      ctx.strokeStyle = color;
      ctx.lineWidth = width;
      ctx.beginPath();
      ctx.arc(c, c, radius, 0, Math.PI * 2);
      ctx.stroke();
    }

    // 72 precision ticks around the perimeter
    for (let i = 0; i < 72; i++) {
      const ang = (i / 72) * Math.PI * 2;
      const major = i % 6 === 0;
      const rIn = major ? c * 0.86 : c * 0.90;
      const rOut = c * 0.94;
      ctx.strokeStyle = major ? (i % 18 === 0 ? amber : accent) : subtle;
      ctx.lineWidth = major ? 3.5 : 1.5;
      ctx.beginPath();
      ctx.moveTo(c + Math.cos(ang) * rIn, c + Math.sin(ang) * rIn);
      ctx.lineTo(c + Math.cos(ang) * rOut, c + Math.sin(ang) * rOut);
      ctx.stroke();
    }

    // 4 dashed crosshairs
    ctx.save();
    ctx.setLineDash([10, 14]);
    ctx.strokeStyle = subtle;
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(c - c * 0.85, c);
    ctx.lineTo(c + c * 0.85, c);
    ctx.moveTo(c, c - c * 0.85);
    ctx.lineTo(c, c + c * 0.85);
    ctx.stroke();
    ctx.restore();
  }

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 8;
  return tex;
}

function makeScanCurtainTexture(): THREE.CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = 16;
  canvas.height = 128;
  const ctx = canvas.getContext('2d');
  if (ctx) {
    const grad = ctx.createLinearGradient(0, 0, 0, 128);
    grad.addColorStop(0.0, 'rgba(110, 231, 183, 0)');
    grad.addColorStop(0.45, 'rgba(52, 211, 153, 0.25)');
    grad.addColorStop(0.50, 'rgba(209, 250, 229, 0.95)');
    grad.addColorStop(0.55, 'rgba(16, 185, 129, 0.28)');
    grad.addColorStop(1.0, 'rgba(16, 185, 129, 0)');
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, 16, 128);
  }
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function makeSoftParticleTexture(): THREE.CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = 64;
  canvas.height = 64;
  const ctx = canvas.getContext('2d');
  if (ctx) {
    const grad = ctx.createRadialGradient(32, 32, 0, 32, 32, 32);
    grad.addColorStop(0.0, 'rgba(255, 255, 255, 1)');
    grad.addColorStop(0.28, 'rgba(167, 243, 208, 0.88)');
    grad.addColorStop(0.62, 'rgba(16, 185, 129, 0.28)');
    grad.addColorStop(1.0, 'rgba(16, 185, 129, 0)');
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, 64, 64);
  }
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function makeRadialAuraTexture(): THREE.CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = 512;
  canvas.height = 512;
  const ctx = canvas.getContext('2d');
  if (ctx) {
    const grad = ctx.createRadialGradient(256, 256, 12, 256, 256, 256);
    grad.addColorStop(0.0, 'rgba(52, 211, 153, 0.42)');
    grad.addColorStop(0.35, 'rgba(16, 185, 129, 0.16)');
    grad.addColorStop(0.7, 'rgba(5, 150, 105, 0.04)');
    grad.addColorStop(1.0, 'rgba(5, 150, 105, 0)');
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, 512, 512);
  }
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

export function mountPyramidScene(
  host: HTMLElement,
  tiers: readonly PyramidTierSpec[],
  readState: () => PyramidSceneState,
  callbacks: PyramidSceneCallbacks
): () => void {
  let renderer: THREE.WebGLRenderer;
  try {
    renderer = new THREE.WebGLRenderer({
      antialias: true,
      alpha: true,
      powerPreference: 'high-performance',
    });
  } catch {
    callbacks.onWebGLError();
    return () => {};
  }

  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  renderer.setPixelRatio(dpr);
  renderer.setClearColor(0x000000, 0);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.12;
  host.querySelector('canvas')?.remove();
  renderer.domElement.tabIndex = 0;
  renderer.domElement.setAttribute('aria-label', 'Interactive 3D architecture model');
  host.prepend(renderer.domElement);

  const scene = new THREE.Scene();
  const pmrem = new THREE.PMREMGenerator(renderer);
  const envTex = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  scene.environment = envTex;
  scene.environmentIntensity = 0.72;

  const camera = new THREE.PerspectiveCamera(31, 1, 0.1, 100);
  const root = new THREE.Group();
  root.rotation.y = Math.PI / 6; // Front hex flat-face directly toward viewer
  scene.add(root);

  // ── 5-Point Architectural Studio Lighting Rig ──
  const keyLight = new THREE.DirectionalLight(0xfffbeb, 1.9);
  keyLight.position.set(5.5, 8.2, 6.2);
  scene.add(keyLight);

  const rimLight = new THREE.DirectionalLight(0x34d399, 1.45);
  rimLight.position.set(-5.8, 4.4, -5.2);
  scene.add(rimLight);

  const fillLight = new THREE.DirectionalLight(0xa7f3d0, 0.8);
  fillLight.position.set(-4.2, -1.5, 4.8);
  scene.add(fillLight);

  const hemiLight = new THREE.HemisphereLight(0xd1fae5, 0x062c22, 0.72);
  scene.add(hemiLight);

  const corePointLight = new THREE.PointLight(0x10b981, 2.2, 8.5, 1.6);
  corePointLight.position.set(0, 0.1, 0);
  root.add(corePointLight);

  const scanPointLight = new THREE.PointLight(0x6ee7b7, 1.4, 5.2, 1.8);
  root.add(scanPointLight);

  // ── Shared Procedural Textures ──
  const { bumpMap, emissiveMap } = makeCircuitDetailTextures();
  const scanCurtainTex = makeScanCurtainTexture();
  const particleTex = makeSoftParticleTexture();
  const auraTex = makeRadialAuraTexture();
  const dialLightTex = makeDialTexture(false);
  const dialDarkTex = makeDialTexture(true);

  const disposables: Array<{ dispose: () => void }> = [
    envTex,
    pmrem,
    bumpMap,
    emissiveMap,
    scanCurtainTex,
    particleTex,
    auraTex,
    dialLightTex,
    dialDarkTex,
  ];
  const track = <T extends { dispose: () => void }>(item: T): T => {
    disposables.push(item);
    return item;
  };

  // ── Ground Ambient Studio Halo + Sculpted Architectural Plinth ──
  const plinthGroup = new THREE.Group();
  const baseY = -1.68;
  plinthGroup.position.y = baseY;
  root.add(plinthGroup);

  const auraPlaneGeo = track(new THREE.PlaneGeometry(7.2, 7.2));
  const auraPlaneMat = track(
    new THREE.MeshBasicMaterial({
      map: auraTex,
      transparent: true,
      opacity: 0.42,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    })
  );
  const auraMesh = new THREE.Mesh(auraPlaneGeo, auraPlaneMat);
  auraMesh.rotation.x = -Math.PI / 2;
  auraMesh.position.y = -0.13;
  plinthGroup.add(auraMesh);

  const dialPlaneGeo = track(new THREE.CircleGeometry(2.75, 64));
  const dialMat = track(
    new THREE.MeshBasicMaterial({
      map: dialDarkTex,
      transparent: true,
      opacity: 0.88,
      depthWrite: false,
    })
  );
  const dialMesh = new THREE.Mesh(dialPlaneGeo, dialMat);
  dialMesh.rotation.x = -Math.PI / 2;
  dialMesh.position.y = -0.02;
  plinthGroup.add(dialMesh);

  // 2-stepped machined pedestal discs + gold/emerald accent lip
  const lowerPlinthGeo = track(new THREE.CylinderGeometry(2.26, 2.38, 0.10, 6));
  const plinthMetalMat = track(
    new THREE.MeshStandardMaterial({
      color: 0x091612,
      metalness: 0.78,
      roughness: 0.28,
    })
  );
  const lowerPlinth = new THREE.Mesh(lowerPlinthGeo, plinthMetalMat);
  lowerPlinth.position.y = -0.08;
  plinthGroup.add(lowerPlinth);

  const brassLipGeo = track(new THREE.TorusGeometry(2.24, 0.014, 10, 64));
  const brassLipMat = track(
    new THREE.MeshStandardMaterial({
      color: 0xfbbf24,
      emissive: 0xd97706,
      emissiveIntensity: 0.32,
      metalness: 0.88,
      roughness: 0.22,
    })
  );
  const brassLip = new THREE.Mesh(brassLipGeo, brassLipMat);
  brassLip.rotation.x = Math.PI / 2;
  brassLip.position.y = -0.025;
  plinthGroup.add(brassLip);

  const upperPlinthGeo = track(new THREE.CylinderGeometry(2.04, 2.12, 0.06, 6));
  const upperPlinth = new THREE.Mesh(upperPlinthGeo, plinthMetalMat);
  upperPlinth.position.y = 0.0;
  plinthGroup.add(upperPlinth);

  // ── Central Luminous Vertical Data Conduit (Core Spine) ──
  const conduitGroup = new THREE.Group();
  root.add(conduitGroup);

  const innerConduitGeo = track(new THREE.CylinderGeometry(0.055, 0.145, 3.65, 16));
  const innerConduitMat = track(
    new THREE.MeshBasicMaterial({
      color: 0x6ee7b7,
      transparent: true,
      opacity: 0.72,
    })
  );
  const innerConduit = new THREE.Mesh(innerConduitGeo, innerConduitMat);
  innerConduit.position.y = 0.12;
  conduitGroup.add(innerConduit);

  const outerBeamGeo = track(new THREE.CylinderGeometry(0.14, 0.38, 3.8, 18, 1, true));
  const outerBeamMat = track(
    new THREE.MeshBasicMaterial({
      color: 0x10b981,
      transparent: true,
      opacity: 0.16,
      side: THREE.DoubleSide,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    })
  );
  const outerBeam = new THREE.Mesh(outerBeamGeo, outerBeamMat);
  outerBeam.position.y = 0.18;
  conduitGroup.add(outerBeam);

  // ── 6 Multi-Part Chamfered Architectural Strata Tiers ──
  const n = tiers.length;
  const tierH = 0.40;
  const tierGap = 0.085;
  const totalH = n * tierH + (n - 1) * tierGap;
  const tierBuilds: TierBuild[] = [];
  const pickMeshes: THREE.Object3D[] = [];

  for (let i = 0; i < n; i++) {
    const t = tiers[i];
    const fTop = (i + 0.44) / (n + 0.75);
    const fBot = (i + 1.12) / (n + 0.75);
    const rt = 0.34 + fTop * 1.62;
    const rb = 0.34 + fBot * 1.62;
    const y = totalH / 2 - (i * (tierH + tierGap) + tierH / 2) - 0.15;

    const group = new THREE.Group();
    group.position.y = y;
    root.add(group);

    // 1. Main beveled prism core with etched silicon/PCB bump & emissive circuit traces
    const bodyH = tierH * 0.80;
    const bodyGeo = track(new THREE.CylinderGeometry(rt * 0.99, rb * 0.99, bodyH, 6));
    const bodyMat = track(
      new THREE.MeshPhysicalMaterial({
        color: new THREE.Color(t.darkColor),
        emissive: new THREE.Color(t.darkEdge),
        emissiveMap,
        emissiveIntensity: 0.36,
        bumpMap,
        bumpScale: 0.015,
        metalness: 0.34,
        roughness: 0.2,
        clearcoat: 1.0,
        clearcoatRoughness: 0.1,
        ior: 1.52,
        reflectivity: 0.92,
      })
    );
    const bodyMesh = new THREE.Mesh(bodyGeo, bodyMat);
    bodyMesh.userData.tierIndex = i;
    group.add(bodyMesh);
    pickMeshes.push(bodyMesh);

    // 2. Machined top & bottom anodized chamfer collars
    const collarH = tierH * 0.095;
    const collarMat = track(
      new THREE.MeshStandardMaterial({
        color: 0x081c15,
        metalness: 0.82,
        roughness: 0.24,
      })
    );
    const topCollarGeo = track(new THREE.CylinderGeometry(rt * 0.91, rt * 0.992, collarH, 6));
    const topCollar = new THREE.Mesh(topCollarGeo, collarMat);
    topCollar.position.y = bodyH / 2 + collarH / 2;
    topCollar.userData.tierIndex = i;
    group.add(topCollar);
    pickMeshes.push(topCollar);

    const botCollarGeo = track(new THREE.CylinderGeometry(rb * 0.992, rb * 0.92, collarH, 6));
    const botCollar = new THREE.Mesh(botCollarGeo, collarMat);
    botCollar.position.y = -(bodyH / 2 + collarH / 2);
    botCollar.userData.tierIndex = i;
    group.add(botCollar);
    pickMeshes.push(botCollar);

    // 3. 6 corner vertical micro-pilaster ribs along hex vertices for sculptural silhouette
    const ribMat = track(
      new THREE.MeshStandardMaterial({
        color: 0x10b981,
        emissive: 0x059669,
        emissiveIntensity: 0.28,
        metalness: 0.85,
        roughness: 0.22,
      })
    );
    const rMid = (rt + rb) * 0.5;
    const ribGeo = track(new THREE.BoxGeometry(0.036, tierH * 0.92, 0.052));
    const ribSlope = Math.atan2(rb - rt, tierH);
    for (let k = 0; k < 6; k++) {
      const ang = (k * Math.PI) / 3;
      const rib = new THREE.Mesh(ribGeo, ribMat);
      rib.position.set(Math.sin(ang) * rMid * 0.995, 0, Math.cos(ang) * rMid * 0.995);
      rib.rotation.y = ang;
      rib.rotation.x = -ribSlope;
      rib.userData.tierIndex = i;
      group.add(rib);
    }

    // 4. Crisp luminous wireframe bevel + recessed seam ring underneath
    const edgesGeo = track(new THREE.EdgesGeometry(bodyGeo, 24));
    const edgeMat = track(
      new THREE.LineBasicMaterial({
        color: t.darkEdge,
        transparent: true,
        opacity: 0.62,
      })
    );
    group.add(new THREE.LineSegments(edgesGeo, edgeMat));

    const seamGeo = track(new THREE.CylinderGeometry(rb * 0.955, rb * 0.955, 0.016, 6, 1, true));
    const seamMat = track(
      new THREE.MeshBasicMaterial({
        color: t.darkEdge,
        transparent: true,
        opacity: 0.68,
        side: THREE.DoubleSide,
      })
    );
    const seamMesh = new THREE.Mesh(seamGeo, seamMat);
    seamMesh.position.y = -(bodyH / 2 + collarH + 0.01);
    group.add(seamMesh);

    // 5. Architectural identification plaques on all 6 faces (smoothly crossfaded by camera facing)
    const apothem = (rMid * Math.sqrt(3)) / 2;
    const faceWidth = rMid * 0.92;
    const faceSlope = Math.atan2((rb - rt) * (Math.sqrt(3) / 2), tierH);
    const slopeHyp = Math.hypot((rb - rt) * (Math.sqrt(3) / 2), tierH);
    const plaqueH = slopeHyp * 0.72;
    const plaqueW = faceWidth * 0.86;
    const aspect = plaqueW / plaqueH;

    const texEn = track(makeTierPlaqueTexture(t.num, t.short, t.text, false, aspect));
    const texVi = track(makeTierPlaqueTexture(t.num, t.vi.toUpperCase(), t.text, false, aspect));
    const texDarkEn = track(makeTierPlaqueTexture(t.num, t.short, t.darkText, true, aspect));
    const texDarkVi = track(makeTierPlaqueTexture(t.num, t.vi.toUpperCase(), t.darkText, true, aspect));

    const labelGeo = track(new THREE.PlaneGeometry(plaqueW, plaqueH));
    const normalOut = apothem + 0.022;
    const plaques: TierBuild['plaques'] = [];
    for (let k = 0; k < 6; k++) {
      const faceAngle = -Math.PI / 6 + (k * Math.PI) / 3;
      const mat = track(
        new THREE.MeshBasicMaterial({
          map: texDarkEn,
          transparent: true,
          opacity: k === 0 ? 1 : 0,
          depthWrite: false,
          polygonOffset: true,
          polygonOffsetFactor: -2,
        })
      );
      const mesh = new THREE.Mesh(labelGeo, mat);
      mesh.position.set(Math.sin(faceAngle) * normalOut, 0, Math.cos(faceAngle) * normalOut);
      mesh.rotation.y = faceAngle;
      mesh.rotateX(-faceSlope);
      mesh.userData.tierIndex = i;
      group.add(mesh);
      plaques.push({ mesh, mat, angle: faceAngle });
    }

    tierBuilds.push({
      group,
      bodyMesh,
      bodyMat,
      collarMat,
      ribMat,
      seamMat,
      edgeMat,
      plaques,
      baseY: y,
      rt,
      rb,
      h: tierH,
      texEn,
      texVi,
      texDarkEn,
      texDarkVi,
    });
  }

  // ── Floating Apex AI Quantum Crystal Beacon & Gimbal Compass ──
  const apexBaseY = tierBuilds[0].baseY + tierH * 0.5 + 0.62;
  const apexGroup = new THREE.Group();
  apexGroup.position.y = apexBaseY;
  root.add(apexGroup);

  const crystalGeo = track(new THREE.OctahedronGeometry(0.23, 0));
  const crystalMat = track(
    new THREE.MeshPhysicalMaterial({
      color: 0xa7f3d0,
      emissive: 0x10b981,
      emissiveIntensity: 0.85,
      metalness: 0.15,
      roughness: 0.08,
      clearcoat: 1.0,
      transmission: 0.35,
      transparent: true,
      opacity: 0.94,
    })
  );
  const crystalMesh = new THREE.Mesh(crystalGeo, crystalMat);
  apexGroup.add(crystalMesh);

  const crystalEdgeGeo = track(new THREE.EdgesGeometry(crystalGeo, 1));
  const crystalEdgeMat = track(
    new THREE.LineBasicMaterial({ color: 0xecfdf5, transparent: true, opacity: 0.85 })
  );
  crystalMesh.add(new THREE.LineSegments(crystalEdgeGeo, crystalEdgeMat));

  const gimbalMatA = track(
    new THREE.MeshStandardMaterial({
      color: 0x6ee7b7,
      emissive: 0x10b981,
      emissiveIntensity: 0.55,
      metalness: 0.9,
      roughness: 0.18,
    })
  );
  const gimbalA = new THREE.Mesh(track(new THREE.TorusGeometry(0.35, 0.013, 12, 48)), gimbalMatA);
  gimbalA.rotation.x = Math.PI / 3;
  apexGroup.add(gimbalA);

  const gimbalMatB = track(
    new THREE.MeshStandardMaterial({
      color: 0xfbbf24,
      emissive: 0xd97706,
      emissiveIntensity: 0.45,
      metalness: 0.9,
      roughness: 0.2,
    })
  );
  const gimbalB = new THREE.Mesh(track(new THREE.TorusGeometry(0.44, 0.009, 10, 64)), gimbalMatB);
  gimbalB.rotation.y = Math.PI / 4;
  gimbalB.rotation.x = -Math.PI / 5;
  apexGroup.add(gimbalB);

  // ── Dual Holographic Orbital Rings + Satellite Nodes ──
  const orbitalGroup = new THREE.Group();
  orbitalGroup.position.y = -0.15;
  root.add(orbitalGroup);

  const orbitRingMatA = track(
    new THREE.MeshBasicMaterial({
      color: 0x34d399,
      transparent: true,
      opacity: 0.42,
    })
  );
  const orbitRingA = new THREE.Mesh(track(new THREE.TorusGeometry(2.38, 0.011, 8, 128)), orbitRingMatA);
  orbitRingA.rotation.x = Math.PI / 2 + 0.22;
  orbitRingA.rotation.y = -0.16;
  orbitalGroup.add(orbitRingA);

  const satGeo = track(new THREE.OctahedronGeometry(0.055, 0));
  const satMat = track(new THREE.MeshBasicMaterial({ color: 0xfbbf24 }));
  const satA1 = new THREE.Mesh(satGeo, satMat);
  satA1.position.set(2.38, 0, 0);
  orbitRingA.add(satA1);
  const satA2 = new THREE.Mesh(satGeo, track(new THREE.MeshBasicMaterial({ color: 0xa7f3d0 })));
  satA2.position.set(-2.38, 0, 0);
  orbitRingA.add(satA2);

  const orbitRingMatB = track(
    new THREE.MeshBasicMaterial({
      color: 0x6ee7b7,
      transparent: true,
      opacity: 0.26,
    })
  );
  const orbitRingB = new THREE.Mesh(track(new THREE.TorusGeometry(2.68, 0.008, 8, 128)), orbitRingMatB);
  orbitRingB.rotation.x = Math.PI / 2 - 0.18;
  orbitRingB.rotation.y = 0.24;
  orbitalGroup.add(orbitRingB);

  // ── Active Volumetric Holographic Scanner Band ──
  const scanGroup = new THREE.Group();
  root.add(scanGroup);

  const scanRingGeo = track(new THREE.CylinderGeometry(1, 1, 0.028, 6, 1, true));
  const scanRingMat = track(
    new THREE.MeshBasicMaterial({
      color: 0x6ee7b7,
      transparent: true,
      opacity: 0.9,
      side: THREE.DoubleSide,
    })
  );
  const scanRingMesh = new THREE.Mesh(scanRingGeo, scanRingMat);
  scanGroup.add(scanRingMesh);

  const scanCurtainGeo = track(new THREE.CylinderGeometry(1.03, 1.03, 0.34, 6, 1, true));
  const scanCurtainMat = track(
    new THREE.MeshBasicMaterial({
      map: scanCurtainTex,
      transparent: true,
      opacity: 0.72,
      side: THREE.DoubleSide,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    })
  );
  const scanCurtainMesh = new THREE.Mesh(scanCurtainGeo, scanCurtainMat);
  scanGroup.add(scanCurtainMesh);

  // ── Helical Rising Micro-Data Particle Field (90 glowing motes) ──
  const particleCount = 90;
  const pPos = new Float32Array(particleCount * 3);
  const pAngles = new Float32Array(particleCount);
  const pRadii = new Float32Array(particleCount);
  const pSpeeds = new Float32Array(particleCount);

  for (let i = 0; i < particleCount; i++) {
    pAngles[i] = Math.random() * Math.PI * 2;
    pRadii[i] = 0.75 + Math.random() * 1.95;
    pSpeeds[i] = 0.28 + Math.random() * 0.42;
    const py = -1.6 + Math.random() * 3.8;
    pPos[i * 3] = Math.cos(pAngles[i]) * pRadii[i];
    pPos[i * 3 + 1] = py;
    pPos[i * 3 + 2] = Math.sin(pAngles[i]) * pRadii[i];
  }

  const pGeo = track(new THREE.BufferGeometry());
  pGeo.setAttribute('position', new THREE.BufferAttribute(pPos, 3));
  const pMat = track(
    new THREE.PointsMaterial({
      map: particleTex,
      color: 0x6ee7b7,
      size: 0.14,
      transparent: true,
      opacity: 0.72,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    })
  );
  const particlePoints = new THREE.Points(pGeo, pMat);
  root.add(particlePoints);

  // ── Camera Sizing & Responsive Viewport Fitting ──
  const fitCamera = () => {
    const w = host.clientWidth || 400;
    const h = host.clientHeight || 400;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();

    const { variant } = readState();
    const baseDist = variant === 'login' ? 8.8 : variant === 'analysis' ? 8.8 : 8.2;
    const aspectPenalty = camera.aspect < 1 ? (1 - camera.aspect) * 3.1 : 0;
    const dist = baseDist + aspectPenalty;
    camera.position.set(0, 1.45, dist);
    camera.lookAt(0, 0.08, 0);
  };
  fitCamera();
  const resizeObserver = new ResizeObserver(fitCamera);
  resizeObserver.observe(host);

  // ── Pointer Orbit + Hover Raycasting + Click-Select ──
  const raycaster = new THREE.Raycaster();
  const pointer = new THREE.Vector2();
  let pointerActive = false;
  let dragging = false;
  let dragMoved = false;
  let downX = 0;
  let downY = 0;
  let lastX = 0;
  let lastY = 0;
  let rotOffset = 0;
  let rotVel = 0;
  let tiltOffset = 0;
  let hoverParallaxX = 0;
  let hoverParallaxY = 0;

  const setPointerNDC = (ev: PointerEvent) => {
    const rect = renderer.domElement.getBoundingClientRect();
    pointer.x = ((ev.clientX - rect.left) / rect.width) * 2 - 1;
    pointer.y = -((ev.clientY - rect.top) / rect.height) * 2 + 1;
    pointerActive = true;
  };

  const pickTier = (): number | null => {
    raycaster.setFromCamera(pointer, camera);
    const hits = raycaster.intersectObjects(pickMeshes, false);
    if (!hits.length) return null;
    const idx = hits[0].object.userData.tierIndex;
    return typeof idx === 'number' ? idx : null;
  };

  const onPointerDown = (ev: PointerEvent) => {
    if (ev.button !== 0) return;
    dragging = true;
    dragMoved = false;
    downX = ev.clientX;
    downY = ev.clientY;
    lastX = ev.clientX;
    lastY = ev.clientY;
    rotVel = 0;
    renderer.domElement.setPointerCapture?.(ev.pointerId);
  };

  const onPointerMove = (ev: PointerEvent) => {
    setPointerNDC(ev);
    hoverParallaxX = pointer.x * 0.08;
    hoverParallaxY = pointer.y * 0.05;

    if (dragging) {
      const dx = ev.clientX - lastX;
      const dy = ev.clientY - lastY;
      if (Math.hypot(ev.clientX - downX, ev.clientY - downY) > 5) dragMoved = true;
      rotVel = dx * 0.0085;
      rotOffset += rotVel;
      tiltOffset = THREE.MathUtils.clamp(tiltOffset + dy * 0.0032, -0.26, 0.24);
      lastX = ev.clientX;
      lastY = ev.clientY;
      return;
    }

    const hit = pickTier();
    callbacks.onHover(hit);
    renderer.domElement.style.cursor = hit !== null ? 'pointer' : 'grab';
  };

  const onPointerUp = (ev: PointerEvent) => {
    if (dragging && !dragMoved) {
      setPointerNDC(ev);
      const hit = pickTier();
      if (hit !== null) callbacks.onSelect(hit);
    }
    dragging = false;
    renderer.domElement.releasePointerCapture?.(ev.pointerId);
  };

  const onPointerLeave = () => {
    pointerActive = false;
    hoverParallaxX = 0;
    hoverParallaxY = 0;
    if (!dragging) {
      callbacks.onHover(null);
      renderer.domElement.style.cursor = 'grab';
    }
  };

  const onKeyDown = (ev: KeyboardEvent) => {
    if (ev.key === 'ArrowLeft' || ev.key === 'ArrowRight') {
      ev.preventDefault();
      rotVel += ev.key === 'ArrowLeft' ? -0.045 : 0.045;
    }
  };

  const dom = renderer.domElement;
  dom.addEventListener('pointerdown', onPointerDown);
  dom.addEventListener('pointermove', onPointerMove);
  dom.addEventListener('pointerup', onPointerUp);
  dom.addEventListener('pointerleave', onPointerLeave);
  dom.addEventListener('keydown', onKeyDown);

  // ── Theme Sync (Live MutationObserver on html.dark) ──
  let isDark = document.documentElement.classList.contains('dark');
  let appliedLocale: 'en' | 'vi' = readState().locale;
  let appliedDark = !isDark; // force initial apply

  const syncMaterialsTheme = (darkNow: boolean, loc: 'en' | 'vi') => {
    appliedDark = darkNow;
    appliedLocale = loc;

    renderer.toneMappingExposure = darkNow ? 1.18 : 1.06;
    scene.environmentIntensity = darkNow ? 0.68 : 0.92;

    keyLight.color.setHex(darkNow ? 0xfef3c7 : 0xffffff);
    keyLight.intensity = darkNow ? 1.75 : 2.1;
    rimLight.color.setHex(darkNow ? 0x34d399 : 0x10b981);
    rimLight.intensity = darkNow ? 1.7 : 1.05;
    hemiLight.color.setHex(darkNow ? 0xd1fae5 : 0xf0fdf4);
    hemiLight.groundColor.setHex(darkNow ? 0x04150e : 0xa7f3d0);
    hemiLight.intensity = darkNow ? 0.65 : 0.95;

    plinthMetalMat.color.setHex(darkNow ? 0x081511 : 0xe6f4ed);
    plinthMetalMat.metalness = darkNow ? 0.8 : 0.35;
    plinthMetalMat.roughness = darkNow ? 0.25 : 0.32;

    brassLipMat.color.setHex(darkNow ? 0xfbbf24 : 0xd97706);
    brassLipMat.emissiveIntensity = darkNow ? 0.38 : 0.12;
    dialMat.map = darkNow ? dialDarkTex : dialLightTex;
    dialMat.opacity = darkNow ? 0.88 : 0.72;
    dialMat.needsUpdate = true;

    auraPlaneMat.opacity = darkNow ? 0.44 : 0.18;
    pMat.color.setHex(darkNow ? 0x6ee7b7 : 0x059669);
    pMat.opacity = darkNow ? 0.78 : 0.45;

    orbitRingMatA.color.setHex(darkNow ? 0x34d399 : 0x059669);
    orbitRingMatA.opacity = darkNow ? 0.46 : 0.36;
    orbitRingMatB.color.setHex(darkNow ? 0x6ee7b7 : 0x10b981);
    orbitRingMatB.opacity = darkNow ? 0.28 : 0.24;

    crystalMat.color.setHex(darkNow ? 0xa7f3d0 : 0x34d399);
    crystalMat.emissive.setHex(darkNow ? 0x10b981 : 0x059669);
    crystalMat.emissiveIntensity = darkNow ? 0.92 : 0.48;
    crystalEdgeMat.color.setHex(darkNow ? 0xecfdf5 : 0x064e3b);

    for (let i = 0; i < tierBuilds.length; i++) {
      const tb = tierBuilds[i];
      const spec = tiers[i];
      tb.bodyMat.color.set(darkNow ? spec.darkColor : spec.color);
      tb.bodyMat.emissive.set(darkNow ? spec.darkEdge : spec.color);
      tb.bodyMat.metalness = darkNow ? 0.38 : 0.14;
      tb.bodyMat.roughness = darkNow ? 0.18 : 0.22;

      tb.collarMat.color.setHex(darkNow ? 0x071a13 : 0xdbece4);
      tb.collarMat.metalness = darkNow ? 0.84 : 0.42;
      tb.ribMat.color.set(darkNow ? spec.darkEdge : '#059669');
      tb.ribMat.emissive.set(darkNow ? spec.darkEdge : '#10b981');
      tb.edgeMat.color.set(darkNow ? spec.darkEdge : '#065f46');
      tb.edgeMat.opacity = darkNow ? 0.62 : 0.35;
      tb.seamMat.color.set(darkNow ? spec.darkEdge : '#059669');

      const plaqueTex = darkNow
        ? loc === 'vi' ? tb.texDarkVi : tb.texDarkEn
        : loc === 'vi' ? tb.texVi : tb.texEn;
      for (const p of tb.plaques) {
        p.mat.map = plaqueTex;
        p.mat.needsUpdate = true;
      }
    }
  };

  syncMaterialsTheme(isDark, appliedLocale);

  const themeObserver = new MutationObserver(() => {
    isDark = document.documentElement.classList.contains('dark');
  });
  themeObserver.observe(document.documentElement, {
    attributes: true,
    attributeFilter: ['class'],
  });

  // ── 60fps Animation Loop ──
  let rafId = 0;
  let lastT = performance.now();
  let elapsed = 0;
  let autoSpin = 0;
  let paused = document.hidden;

  let pausedByScroll = false;
  const intersectionObs = new IntersectionObserver((entries) => {
    pausedByScroll = !(entries[0]?.isIntersecting ?? true);
  });
  intersectionObs.observe(host);

  const onVisibility = () => {
    paused = document.hidden;
    if (!paused) lastT = performance.now();
  };
  document.addEventListener('visibilitychange', onVisibility);

  const cReady = new THREE.Color(0x34d399);
  const cError = new THREE.Color(0xf43f5e);
  const cComplete = new THREE.Color(0x10b981);
  const cGold = new THREE.Color(0xfbbf24);

  let smoothSeparation = 0;

  const animate = (now: number) => {
    rafId = requestAnimationFrame(animate);
    if (paused || pausedByScroll) return;

    const dt = Math.min((now - lastT) / 1000, 0.05);
    lastT = now;

    const { phase, locale, activeIndex, hoveredIndex, exploded, separationFactor, paused: isPaused, detailOpen, reducedMotion } = readState();
    if (detailOpen) return;
    if (isDark !== appliedDark || locale !== appliedLocale) {
      syncMaterialsTheme(isDark, locale);
    }

    const targetSep = separationFactor ?? (exploded ? 1 : phase === 'ready' ? 0.34 : 0);
    smoothSeparation = reducedMotion ? targetSep : THREE.MathUtils.lerp(smoothSeparation, targetSep, Math.min(1, dt * 6));

    const freezeOrbit = isPaused || reducedMotion;
    const motionMult = reducedMotion ? 0.05 : 1;
    elapsed += dt * motionMult;

    // Spin & inertia
    if (!dragging) {
      if (Math.abs(rotVel) > 0.0001) {
        rotOffset += rotVel;
        rotVel *= 0.92;
      }
      if (!freezeOrbit) {
        const baseSpin = phase === 'analyzing' ? 0.34 : phase === 'ready' ? 0.16 : 0.10;
        autoSpin += dt * baseSpin;
      }
      // Subtle relax of vertical tilt if far from neutral
      tiltOffset = THREE.MathUtils.lerp(tiltOffset, 0, dt * 0.45);
    }

    root.rotation.y = Math.PI / 6 + autoSpin + rotOffset + hoverParallaxX;
    root.rotation.x = THREE.MathUtils.lerp(root.rotation.x, tiltOffset - hoverParallaxY, Math.min(1, dt * 8));

    // Rotate turntable calibration dial & orbital telemetry rings
    if (!freezeOrbit) {
      dialMesh.rotation.z -= dt * (phase === 'analyzing' ? 0.25 : 0.06);
      orbitRingA.rotation.z += dt * (phase === 'analyzing' ? 0.48 : 0.16);
      orbitRingB.rotation.z -= dt * (phase === 'analyzing' ? 0.36 : 0.11);
    }

    // Animate floating Apex AI Crystal & dual gimbal rings
    const apexFloat = reducedMotion ? 0 : Math.sin(elapsed * 2.1) * 0.055;
    const apexExplodeBoost = smoothSeparation * 0.62;
    apexGroup.position.y = THREE.MathUtils.lerp(apexGroup.position.y, apexBaseY + apexExplodeBoost + apexFloat, Math.min(1, dt * 7));
    if (!freezeOrbit) {
      crystalMesh.rotation.y += dt * (phase === 'analyzing' ? 1.8 : 0.65);
      gimbalA.rotation.z += dt * 0.95;
      gimbalB.rotation.z -= dt * 0.72;
    }

    // Core spine intensity (pops dramatically when exploded or analyzing!)
    const corePulse = 0.68 + 0.25 * Math.sin(elapsed * 3.1);
    innerConduitMat.opacity = THREE.MathUtils.lerp(
      innerConduitMat.opacity,
      phase === 'error' ? 0.35 : smoothSeparation > 0.5 ? 0.95 : phase === 'analyzing' ? 0.92 : 0.55 * corePulse,
      Math.min(1, dt * 6)
    );
    outerBeamMat.opacity = smoothSeparation > 0.5 || phase === 'analyzing' ? 0.24 : 0.12;
    corePointLight.intensity = THREE.MathUtils.lerp(
      corePointLight.intensity,
      smoothSeparation > 0.5 ? 3.8 : phase === 'analyzing' ? 3.0 : 1.85,
      Math.min(1, dt * 6)
    );
    if (phase === 'error') {
      innerConduitMat.color.lerp(cError, 0.1);
      corePointLight.color.lerp(cError, 0.1);
    } else {
      innerConduitMat.color.lerp(cReady, 0.1);
      corePointLight.color.lerp(cComplete, 0.1);
    }

    // Determine active laser scan target height & radius
    const focusIdx = activeIndex ?? hoveredIndex;
    let scanY = 0;
    let scanRadius = 1.6;
    if (phase === 'analyzing' && !reducedMotion) {
      // Smooth continuous bottom-to-top holographic wave
      const wave = ((elapsed * 0.42) % 1);
      scanY = THREE.MathUtils.lerp(tierBuilds[n - 1].baseY - 0.15, tierBuilds[0].baseY + 0.22, wave);
      scanRadius = THREE.MathUtils.lerp(2.15, 0.76, wave);
    } else if (focusIdx !== null && tierBuilds[focusIdx]) {
      scanY = tierBuilds[focusIdx].group.position.y;
      scanRadius = (tierBuilds[focusIdx].rt + tierBuilds[focusIdx].rb) * 0.54;
    } else {
      const idleWave = 0.5 + 0.5 * Math.sin(elapsed * 0.9);
      scanY = THREE.MathUtils.lerp(tierBuilds[n - 1].baseY, tierBuilds[0].baseY, idleWave);
      scanRadius = THREE.MathUtils.lerp(2.1, 0.82, idleWave);
    }

    scanGroup.position.y = THREE.MathUtils.lerp(scanGroup.position.y, scanY, Math.min(1, dt * 9));
    scanGroup.scale.setScalar(THREE.MathUtils.lerp(scanGroup.scale.x, scanRadius, Math.min(1, dt * 9)));
    scanPointLight.position.y = scanGroup.position.y;
    scanPointLight.intensity = phase === 'analyzing' ? 2.4 : focusIdx !== null ? 1.9 : 1.05;

    const targetScanColor = phase === 'error' ? cError : phase === 'complete' ? cGold : cReady;
    scanRingMat.color.lerp(targetScanColor, 0.12);
    scanCurtainMat.color.lerp(targetScanColor, 0.12);
    scanPointLight.color.lerp(targetScanColor, 0.12);

    // Update each architectural stratum tier smoothly
    for (let i = 0; i < n; i++) {
      const tb = tierBuilds[i];
      const isSelected = activeIndex === i;
      const isHovered = hoveredIndex === i;
      const isFocus = isSelected || isHovered;
      const distToScan = Math.abs(tb.group.position.y - scanGroup.position.y);
      const scanHit = Math.max(0, 1 - distToScan / 0.42);

      // Exploded strata separation reveals internal data core
      const explodeShift = smoothSeparation * (2.5 - i) * 0.22;
      const hoverLift = isSelected ? 0.065 : isHovered ? 0.04 : 0;
      const targetY = tb.baseY + explodeShift + hoverLift;
      tb.group.position.y = THREE.MathUtils.lerp(tb.group.position.y, targetY, Math.min(1, dt * 8));

      const targetScale = isSelected ? 1.045 : isHovered ? 1.028 : 1.0;
      const curScale = THREE.MathUtils.lerp(tb.group.scale.x, targetScale, Math.min(1, dt * 9));
      tb.group.scale.set(curScale, 1, curScale);

      // Dim non-selected tiers gently during focus so active stratum gleams
      const dim = activeIndex !== null && !isSelected ? 0.62 : 1.0;
      const baseEmit = isDark ? 0.34 : 0.14;
      const pulseEmit = scanHit * (isDark ? 0.72 : 0.44) + (isFocus ? 0.48 : 0);
      tb.bodyMat.emissiveIntensity = THREE.MathUtils.lerp(
        tb.bodyMat.emissiveIntensity,
        (baseEmit + pulseEmit) * dim,
        Math.min(1, dt * 10)
      );

      tb.ribMat.emissiveIntensity = (isDark ? 0.24 : 0.12) + scanHit * 0.55 + (isFocus ? 0.5 : 0);
      tb.seamMat.opacity = THREE.MathUtils.clamp((0.42 + scanHit * 0.55 + (isFocus ? 0.35 : 0)) * dim, 0.18, 1);
      tb.edgeMat.opacity = THREE.MathUtils.clamp(((isDark ? 0.54 : 0.32) + scanHit * 0.35 + (isFocus ? 0.28 : 0)) * dim, 0.16, 0.98);

      // Smoothly display only front-facing plaques toward camera
      for (const p of tb.plaques) {
        const facing = Math.cos(root.rotation.y + p.angle);
        if (facing > 0.22) {
          p.mesh.visible = true;
          p.mat.opacity = THREE.MathUtils.clamp((facing - 0.22) / 0.55, 0, 1) * (activeIndex !== null && !isSelected ? 0.72 : 1);
        } else {
          p.mesh.visible = false;
        }
      }
    }

    // Update rising helical particles
    if (!reducedMotion) {
      const posAttr = pGeo.getAttribute('position') as THREE.BufferAttribute;
      const arr = posAttr.array as Float32Array;
      const climbBoost = phase === 'analyzing' ? 2.4 : phase === 'ready' ? 1.35 : 1.0;
      for (let i = 0; i < particleCount; i++) {
        pAngles[i] += dt * 0.35 * climbBoost;
        arr[i * 3 + 1] += dt * pSpeeds[i] * climbBoost;
        if (arr[i * 3 + 1] > 2.25) arr[i * 3 + 1] = -1.62;
        const heightFrac = (arr[i * 3 + 1] + 1.62) / 3.87;
        const coneR = pRadii[i] * (1.05 - heightFrac * 0.58);
        arr[i * 3] = Math.cos(pAngles[i]) * coneR;
        arr[i * 3 + 2] = Math.sin(pAngles[i]) * coneR;
      }
      posAttr.needsUpdate = true;
    }

    // Verify raycast pick under stationary pointer during idle rotation
    if (pointerActive && !dragging && now % 120 < 20) {
      const hit = pickTier();
      callbacks.onHover(hit);
      dom.style.cursor = hit !== null ? 'pointer' : 'grab';
    }

    renderer.render(scene, camera);
  };

  rafId = requestAnimationFrame(animate);

  return () => {
    cancelAnimationFrame(rafId);
    resizeObserver.disconnect();
    intersectionObs.disconnect();
    themeObserver.disconnect();
    document.removeEventListener('visibilitychange', onVisibility);
    dom.removeEventListener('pointerdown', onPointerDown);
    dom.removeEventListener('pointermove', onPointerMove);
    dom.removeEventListener('pointerup', onPointerUp);
    dom.removeEventListener('pointerleave', onPointerLeave);
    dom.removeEventListener('keydown', onKeyDown);
    for (const d of disposables) {
      try { d.dispose(); } catch {}
    }
    renderer.dispose();
    if (dom.parentNode === host) host.removeChild(dom);
  };
}
