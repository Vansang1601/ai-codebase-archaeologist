'use client';

import { useEffect, useRef, useState } from 'react';
import * as THREE from 'three';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

export type PyramidPhase = 'idle' | 'ready' | 'analyzing' | 'complete' | 'error';

const layers = [
  { num: '01', en: 'UI / Frontend', vi: 'Giao diện người dùng', short: 'UI', color: '#ECFDF5', text: '#064E3B' },
  { num: '02', en: 'API Gateway', vi: 'Cổng API', short: 'API', color: '#A7F3D0', text: '#064E3B' },
  { num: '03', en: 'Backend Logic', vi: 'Logic Backend', short: 'BACKEND', color: '#10B981', text: '#FFFFFF' },
  { num: '04', en: 'Database & ORM', vi: 'Cơ sở dữ liệu & ORM', short: 'DATABASE / ORM', color: '#059669', text: '#FFFFFF' },
  { num: '05', en: 'Configuration', vi: 'Cấu hình & môi trường', short: 'CONFIG', color: '#34D399', text: '#052E1E' },
  { num: '06', en: 'Testing & CI', vi: 'Kiểm thử & CI', short: 'TESTING / CI', color: '#0F291E', text: '#ECFDF5' },
] as const;

// Hình chóp cụt vuông có cạnh vát nhẹ; 6 tầng ghép thành một kim tự tháp thống nhất.
function tierGeometry(bottomRadius: number, topRadius: number, height: number) {
  const bevel = Math.min(0.025, height * 0.06);
  const rings = [
    [0, Math.max(0.001, bottomRadius - bevel)],
    [bevel, bottomRadius],
    [height - bevel, Math.max(0.001, topRadius + bevel)],
    [height, Math.max(0.001, topRadius)],
  ];
  const vertices: THREE.Vector3[][] = rings.map(([y, r]) => [
    new THREE.Vector3(-r, y, r),
    new THREE.Vector3(r, y, r),
    new THREE.Vector3(r, y, -r),
    new THREE.Vector3(-r, y, -r),
  ]);
  const pos: number[] = [];
  const uvs: number[] = [];
  const tri = (a: THREE.Vector3, b: THREE.Vector3, c: THREE.Vector3, ua: [number, number], ub: [number, number], uc: [number, number]) => {
    pos.push(a.x, a.y, a.z, b.x, b.y, b.z, c.x, c.y, c.z);
    uvs.push(ua[0], ua[1], ub[0], ub[1], uc[0], uc[1]);
  };
  for (let k = 0; k < 3; k++) {
    for (let j = 0; j < 4; j++) {
      const n = (j + 1) % 4;
      const a = vertices[k][j];
      const b = vertices[k][n];
      const c = vertices[k + 1][n];
      const d = vertices[k + 1][j];
      const v0 = k / 3;
      const v1 = (k + 1) / 3;
      tri(a, b, c, [0, v0], [1, v0], [1, v1]);
      tri(a, c, d, [0, v0], [1, v1], [0, v1]);
    }
  }
  const lo = vertices[0];
  const hi = vertices[3];
  tri(lo[0], lo[2], lo[1], [0, 0], [1, 1], [1, 0]);
  tri(lo[0], lo[3], lo[2], [0, 0], [0, 1], [1, 1]);
  tri(hi[0], hi[1], hi[2], [0, 0], [1, 0], [1, 1]);
  tri(hi[0], hi[2], hi[3], [0, 0], [1, 1], [0, 1]);

  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  geometry.setAttribute('uv', new THREE.Float32BufferAttribute(uvs, 2));
  geometry.computeVertexNormals();
  return geometry;
}

function makeEtchedLabelTexture(num: string, text: string, fgHex: string): THREE.CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = 1024;
  canvas.height = 256;
  const ctx = canvas.getContext('2d');
  if (ctx) {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    const isLightText = fgHex.toUpperCase().startsWith('#F') || fgHex.toUpperCase() === '#FFFFFF';

    // Đường kẻ kỹ thuật mảnh tinh tế hai bên chữ
    ctx.strokeStyle = isLightText ? 'rgba(244, 250, 245, 0.28)' : 'rgba(22, 41, 30, 0.22)';
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(72, 128);
    ctx.lineTo(132, 128);
    ctx.moveTo(canvas.width - 132, 128);
    ctx.lineTo(canvas.width - 72, 128);
    ctx.stroke();

    // Chữ kỹ thuật sắc nét (không bị bóp méo theo UV hình thang)
    const label = text.length <= 4 ? `${num} · ${text}` : text;
    const fontSize = text.length > 11 ? 68 : text.length > 7 ? 78 : 88;
    ctx.fillStyle = fgHex;
    ctx.font = `600 ${fontSize}px Inter, "Segoe UI", system-ui, sans-serif`;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.shadowColor = isLightText ? 'rgba(10, 24, 16, 0.45)' : 'rgba(255, 255, 255, 0.35)';
    ctx.shadowBlur = 8;
    ctx.shadowOffsetY = 2;
    ctx.fillText(label, canvas.width / 2, canvas.height / 2 + 2);
  }
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 8;
  tex.needsUpdate = true;
  return tex;
}

export default function PyramidArchitecture({
  phase = 'idle',
  locale = 'en',
  activeLayer,
  variant = 'hero',
  progress,
  elapsedText,
  etaText,
  stageText,
  currentFile,
}: {
  phase?: PyramidPhase;
  locale?: 'en' | 'vi';
  activeLayer?: number;
  variant?: 'hero' | 'login' | 'analysis';
  progress?: number;
  elapsedText?: string;
  etaText?: string;
  stageText?: string;
  currentFile?: string | null;
}) {
  const host = useRef<HTMLDivElement>(null);
  const [manual, setManual] = useState<boolean | null>(null);
  const [selected, setSelected] = useState(0);
  const [paused, setPaused] = useState(false);
  const [failed, setFailed] = useState(false);
  const live = useRef({ phase, manual, selected, paused, activeLayer, variant });

  useEffect(() => {
    live.current = { phase, manual, selected, paused, activeLayer, variant };
  }, [phase, manual, selected, paused, activeLayer, variant]);

  useEffect(() => {
    setManual(null);
  }, [phase]);

  useEffect(() => {
    const el = host.current;
    if (!el) return;

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true });
    } catch {
      setFailed(true);
      return;
    }

    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.25));
    renderer.setClearColor(0x000000, 0);
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.08;
    renderer.shadowMap.enabled = false;

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(36, 1, 0.1, 100);
    const pmrem = new THREE.PMREMGenerator(renderer);
    const room = new RoomEnvironment();
    const env = pmrem.fromScene(room, 0.04);
    scene.environment = env.texture;
    room.dispose();
    pmrem.dispose();

    scene.add(new THREE.HemisphereLight(0xf4fff9, 0x0f291e, 1.35));
    const key = new THREE.DirectionalLight(0xffffff, 2.9);
    key.position.set(-5, 8, 5);
    key.castShadow = true;
    key.shadow.mapSize.set(1024, 1024);
    key.shadow.camera.left = -5;
    key.shadow.camera.right = 5;
    key.shadow.camera.top = 7;
    key.shadow.camera.bottom = -5;
    key.shadow.normalBias = 0.02;
    scene.add(key);

    const fill = new THREE.DirectionalLight(0x34d399, 2.0);
    fill.position.set(5, 4, -4);
    scene.add(fill);

    // Đế đa tầng kiến trúc Obsidian / Ceramic Ngọc lục bảo thích ứng Light / Dark mode
    const isDark = () => document.documentElement.classList.contains('dark');
    const standMat = new THREE.MeshPhysicalMaterial({
      color: isDark() ? '#0A100D' : '#E3EFE9',
      roughness: 0.35,
      metalness: 0.25,
      clearcoat: 0.5,
    });
    const plinthLowerGeom = new THREE.BoxGeometry(4.75, 0.14, 4.75);
    const plinthLower = new THREE.Mesh(plinthLowerGeom, standMat);
    plinthLower.position.y = -0.22;
    plinthLower.receiveShadow = true;
    const standEdgeMat = new THREE.LineBasicMaterial({
      color: isDark() ? '#10B981' : '#059669',
      transparent: true,
      opacity: 0.72,
    });
    plinthLower.add(new THREE.LineSegments(new THREE.EdgesGeometry(plinthLowerGeom), standEdgeMat));
    scene.add(plinthLower);

    const plinthUpperGeom = new THREE.BoxGeometry(4.15, 0.12, 4.15);
    const plinthUpperMat = new THREE.MeshPhysicalMaterial({
      color: isDark() ? '#121D18' : '#F2F9F5',
      roughness: 0.28,
      metalness: 0.3,
      clearcoat: 0.6,
    });
    const plinthUpper = new THREE.Mesh(plinthUpperGeom, plinthUpperMat);
    plinthUpper.position.y = -0.09;
    plinthUpper.receiveShadow = true;
    plinthUpper.add(new THREE.LineSegments(new THREE.EdgesGeometry(plinthUpperGeom), standEdgeMat));
    scene.add(plinthUpper);

    // Vòng khắc tọa độ kép trên mặt bệ
    const dialOuterGeom = new THREE.RingGeometry(2.12, 2.15, 72);
    const dialMat = new THREE.MeshBasicMaterial({
      color: isDark() ? '#34D399' : '#059669',
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.45,
    });
    const dialOuter = new THREE.Mesh(dialOuterGeom, dialMat);
    dialOuter.rotation.x = -Math.PI / 2;
    dialOuter.position.y = -0.025;
    scene.add(dialOuter);

    const dialInner = new THREE.Mesh(new THREE.RingGeometry(1.76, 1.775, 64), dialMat);
    dialInner.rotation.x = -Math.PI / 2;
    dialInner.position.y = -0.024;
    scene.add(dialInner);

    const themeObs = new MutationObserver(() => {
      const dark = isDark();
      standMat.color.set(dark ? '#0A100D' : '#E3EFE9');
      plinthUpperMat.color.set(dark ? '#121D18' : '#F2F9F5');
      standEdgeMat.color.set(dark ? '#10B981' : '#059669');
      dialMat.color.set(dark ? '#34D399' : '#059669');
    });
    themeObs.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] });

    // Bóng đổ tiếp xúc mềm (vẽ sẵn trên canvas để đạt 60fps mà không cần render shadowMap mỗi frame)
    const shadowCanvas = document.createElement('canvas');
    shadowCanvas.width = 128;
    shadowCanvas.height = 128;
    const sctx = shadowCanvas.getContext('2d');
    if (sctx) {
      const grad = sctx.createRadialGradient(64, 64, 14, 64, 64, 62);
      grad.addColorStop(0, 'rgba(0, 0, 0, 0.28)');
      grad.addColorStop(0.6, 'rgba(0, 0, 0, 0.1)');
      grad.addColorStop(1, 'rgba(0, 0, 0, 0)');
      sctx.fillStyle = grad;
      sctx.fillRect(0, 0, 128, 128);
    }
    const shadowTex = new THREE.CanvasTexture(shadowCanvas);
    const ground = new THREE.Mesh(
      new THREE.PlaneGeometry(7.5, 7.5),
      new THREE.MeshBasicMaterial({ map: shadowTex, transparent: true, depthWrite: false }),
    );
    ground.rotation.x = -Math.PI / 2;
    ground.position.y = -0.3;
    scene.add(ground);

    const model = new THREE.Group();
    scene.add(model);

    // Trục lõi pha lê Ngọc lục bảo trung tâm (tối ưu không dùng multi-pass transmission)
    const spineGeom = new THREE.CylinderGeometry(0.11, 0.34, 3.6, 4);
    spineGeom.rotateY(Math.PI / 4);
    const spineMat = new THREE.MeshPhysicalMaterial({
      color: '#6EE7B7',
      emissive: '#059669',
      emissiveIntensity: 0.32,
      metalness: 0.22,
      roughness: 0.14,
      transparent: true,
      opacity: 0.84,
    });
    const spine = new THREE.Mesh(spineGeom, spineMat);
    spine.position.y = 1.85;
    spine.add(
      new THREE.LineSegments(
        new THREE.EdgesGeometry(spineGeom, 20),
        new THREE.LineBasicMaterial({ color: '#ECFDF5', transparent: true, opacity: 0.55 }),
      ),
    );
    model.add(spine);

    // Cặp vòng con quay Emerald & 4 hạt tinh thể quỹ đạo phát sáng quanh tầng đang phân tích
    const scanRingMat = new THREE.MeshBasicMaterial({
      color: '#A7F3D0',
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0,
    });
    const scanRingOuterMat = new THREE.MeshBasicMaterial({
      color: '#34D399',
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0,
    });
    const scanRing = new THREE.Mesh(new THREE.RingGeometry(1.12, 1.18, 64), scanRingMat);
    scanRing.rotation.x = -Math.PI / 2;
    model.add(scanRing);

    const scanHalo = new THREE.Mesh(new THREE.RingGeometry(1.25, 1.28, 48), scanRingOuterMat);
    scanHalo.rotation.x = -Math.PI / 2 + 0.14;
    model.add(scanHalo);

    const orbitGroup = new THREE.Group();
    const nodeGeom = new THREE.OctahedronGeometry(0.068, 0);
    const nodeMat = new THREE.MeshBasicMaterial({ color: '#ECFDF5', transparent: true, opacity: 0 });
    for (let n = 0; n < 4; n++) {
      const node = new THREE.Mesh(nodeGeom, nodeMat);
      const ang = (n * Math.PI) / 2;
      node.position.set(Math.cos(ang) * 1.28, 0, Math.sin(ang) * 1.28);
      orbitGroup.add(node);
    }
    model.add(orbitGroup);

    const step = 0.63;
    const radius = 2.03;

    const textures: THREE.Texture[] = [shadowTex];
    const tierEdgeMats: THREE.LineBasicMaterial[] = [];
    const meshes = layers.map((l, index) => {
      const k = 5 - index;
      const r0 = radius * (1 - k / 6);
      const r1 = radius * (1 - (k + 1) / 6);
      const tierH = step - 0.012;
      const geometry = tierGeometry(r0, r1, tierH);
      const material = new THREE.MeshPhysicalMaterial({
        color: l.color,
        metalness: 0.1,
        roughness: 0.14,
        transparent: true,
        opacity: 0.88,
        clearcoat: 0.85,
        clearcoatRoughness: 0.08,
        envMapIntensity: 1.35,
      });
      const mesh = new THREE.Mesh(geometry, material);
      mesh.position.y = k * step;
      mesh.userData.layer = index;

      // Viền cạnh kim loại/kính sáng rõ theo từng trạng thái
      const edgeMat = new THREE.LineBasicMaterial({ color: '#A7F3D0', transparent: true, opacity: 0.48 });
      tierEdgeMats.push(edgeMat);
      const edges = new THREE.LineSegments(new THREE.EdgesGeometry(geometry, 25), edgeMat);
      edges.userData.layer = index;
      mesh.add(edges);

      const collar = new THREE.LineSegments(
        new THREE.EdgesGeometry(new THREE.BoxGeometry(r0 * 1.98, 0.018, r0 * 1.98)),
        edgeMat,
      );
      collar.position.y = 0.01;
      collar.userData.layer = index;
      mesh.add(collar);

      // Nhãn khắc kính phẳng theo góc nghiêng thực tế của tầng (không biến dạng UV)
      const tex = makeEtchedLabelTexture(l.num, l.short, l.text);
      textures.push(tex);
      const slope = Math.atan2(r0 - r1, tierH);
      const midR = (r0 + r1) / 2;
      const plateW = Math.min(midR * 1.62, 2.55);
      const plateH = plateW * 0.25;
      const labelMat = new THREE.MeshBasicMaterial({
        map: tex,
        transparent: true,
        depthWrite: false,
        polygonOffset: true,
        polygonOffsetFactor: -1,
      });
      const labelGeom = new THREE.PlaneGeometry(plateW, plateH);
      const frontLabel = new THREE.Mesh(labelGeom, labelMat);
      frontLabel.position.set(0, tierH * 0.5, midR + 0.016);
      frontLabel.rotation.x = -slope;
      frontLabel.userData.layer = index;
      mesh.add(frontLabel);

      const backLabel = new THREE.Mesh(labelGeom, labelMat);
      backLabel.position.set(0, tierH * 0.5, -(midR + 0.016));
      backLabel.rotation.y = Math.PI;
      backLabel.rotation.x = slope;
      backLabel.userData.layer = index;
      mesh.add(backLabel);

      model.add(mesh);
      return mesh;
    });

    const canvas = renderer.domElement;
    canvas.tabIndex = 0;
    canvas.setAttribute('aria-label', 'Interactive 3D architecture pyramid');
    el.appendChild(canvas);

    let yaw = 0.32;
    let pitch = 0;
    let separation = 0;
    let hovered: number | null = null;
    let dragging = false;
    let lastX = 0;
    let startX = 0;
    let startY = 0;
    let lastY = 0;
    let frame = 0;
    let last = 0;
    let aspect = 1;

    const motion = window.matchMedia('(prefers-reduced-motion: reduce)');
    const ray = new THREE.Raycaster();
    canvas.style.cursor = 'grab';

    const pickLayer = (clientX: number, clientY: number): number | null => {
      const r = canvas.getBoundingClientRect();
      if (!r.width || !r.height) return null;
      ray.setFromCamera(
        new THREE.Vector2(
          ((clientX - r.left) / r.width) * 2 - 1,
          -((clientY - r.top) / r.height) * 2 + 1,
        ),
        camera,
      );
      const hits = ray.intersectObjects(meshes, false);
      const idx = hits[0]?.object?.userData?.layer;
      return typeof idx === 'number' && idx >= 0 && idx < layers.length ? idx : null;
    };

    const resize = () => {
      const w = el.clientWidth;
      const h = el.clientHeight;
      if (!w || !h) return;
      aspect = w / h;
      camera.aspect = aspect;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h, false);
    };
    const ro = new ResizeObserver(resize);
    ro.observe(el);
    resize();

    const down = (e: PointerEvent) => {
      dragging = true;
      startX = lastX = e.clientX;
      startY = lastY = e.clientY;
      canvas.style.cursor = 'grabbing';
      canvas.setPointerCapture(e.pointerId);
    };
    let lastHoverAt = 0;
    const move = (e: PointerEvent) => {
      if (dragging) {
        yaw += (e.clientX - lastX) * 0.011;
        pitch = THREE.MathUtils.clamp(pitch + (e.clientY - lastY) * 0.005, -0.22, 0.35);
        lastX = e.clientX;
        lastY = e.clientY;
        return;
      }
      const ts = performance.now();
      if (ts - lastHoverAt < 90) return;
      lastHoverAt = ts;
      hovered = pickLayer(e.clientX, e.clientY);
      canvas.style.cursor = hovered !== null ? 'pointer' : 'grab';
    };
    const up = (e: PointerEvent) => {
      if (dragging && Math.hypot(e.clientX - startX, e.clientY - startY) < 6) {
        const hit = pickLayer(e.clientX, e.clientY);
        if (hit !== null) setSelected(hit);
      }
      dragging = false;
      canvas.style.cursor = hovered !== null ? 'pointer' : 'grab';
    };
    const cancel = () => {
      dragging = false;
      hovered = null;
      canvas.style.cursor = 'grab';
    };
    const keydown = (e: KeyboardEvent) => {
      if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
        e.preventDefault();
        yaw += e.key === 'ArrowLeft' ? -0.15 : 0.15;
      }
    };

    canvas.addEventListener('pointerdown', down);
    canvas.addEventListener('pointermove', move);
    canvas.addEventListener('pointerup', up);
    canvas.addEventListener('pointercancel', cancel);
    canvas.addEventListener('lostpointercapture', cancel);
    canvas.addEventListener('keydown', keydown);

    let visible = true;
    const observer = new IntersectionObserver((entries) => {
      visible = entries[0]?.isIntersecting ?? true;
    });
    observer.observe(el);

    const animate = (now: number) => {
      frame = requestAnimationFrame(animate);
      const dt = Math.min(0.05, (now - last) / 1000 || 0.016);
      last = now;
      if (!visible || document.hidden) return;

      const s = live.current;
      // idle: ghép nguyên khối (0); ready (URL hợp lệ): tách nhẹ (0.22); analyzing/complete: tách rõ theo trục Y (1)
      const target =
        s.phase === 'analyzing'
          ? 1
          : s.manual !== null
            ? s.manual
              ? 1
              : 0
            : s.phase === 'ready'
              ? 0.22
              : s.phase === 'complete'
                ? 1
                : 0;

      separation = motion.matches ? target : THREE.MathUtils.damp(separation, target, 5, dt);
      if (!motion.matches && !s.paused && !dragging) {
        yaw += dt * (s.phase === 'analyzing' ? 0.45 : 0.22);
      }
      model.rotation.y = yaw;

      spine.scale.y = 1 + separation * 0.52;
      spine.position.y = 1.78 * spine.scale.y;

      const active = Math.min(layers.length - 1, Math.max(0, s.activeLayer ?? s.selected));
      const isAnalyzing = s.phase === 'analyzing';
      const isComplete = s.phase === 'complete';

      // Vòng con quay kép Sapphire & 4 hạt tinh thể quỹ đạo bám theo tầng đang sáng
      const activeK = 5 - active;
      const activeY = activeK * (step + 0.42 * separation) + step * 0.48;
      const tierRadius = radius * (1 - (activeK + 0.5) / 6) * 1.44 + 0.32;
      scanRing.position.y = THREE.MathUtils.damp(scanRing.position.y, activeY, 8, dt);
      scanHalo.position.y = scanRing.position.y;
      orbitGroup.position.y = scanRing.position.y;
      orbitGroup.rotation.y = now * 0.0014;
      scanHalo.rotation.z = -now * 0.001;

      const targetScale = isAnalyzing ? tierRadius : isComplete ? 1.15 : 0.85;
      const sVal = THREE.MathUtils.damp(scanRing.scale.x, targetScale, 8, dt);
      scanRing.scale.setScalar(sVal);
      scanHalo.scale.setScalar(sVal);
      orbitGroup.scale.setScalar(sVal);

      scanRingMat.opacity = isAnalyzing ? 0.65 + 0.25 * Math.sin(now * 0.006) : isComplete ? 0.32 : 0;
      scanRingOuterMat.opacity = isAnalyzing ? 0.48 + 0.2 * Math.cos(now * 0.005) : 0;
      nodeMat.opacity = isAnalyzing ? 0.92 : 0;

      meshes.forEach((m, i) => {
        const k = 5 - i;
        m.position.y = k * (step + 0.42 * separation);
        const edgeMat = tierEdgeMats[i];
        if (isAnalyzing) {
          if (i === active) {
            m.material.emissive.set('#34D399');
            m.material.emissiveIntensity = 0.68 + 0.28 * Math.sin(now * 0.0065);
            if (edgeMat) {
              edgeMat.color.set('#ECFDF5');
              edgeMat.opacity = 0.98;
            }
          } else if (i < active) {
            m.material.emissive.set('#10B981');
            m.material.emissiveIntensity = 0.32;
            if (edgeMat) {
              edgeMat.color.set('#A7F3D0');
              edgeMat.opacity = 0.78;
            }
          } else {
            m.material.emissive.set(layers[i].color);
            m.material.emissiveIntensity = 0.02;
            if (edgeMat) {
              edgeMat.color.set('#6B7280');
              edgeMat.opacity = 0.28;
            }
          }
        } else if (isComplete) {
          m.material.emissive.set('#34D399');
          m.material.emissiveIntensity = 0.36;
          if (edgeMat) {
            edgeMat.color.set('#A7F3D0');
            edgeMat.opacity = 0.88;
          }
        } else {
          m.material.emissive.set(layers[i].color);
          m.material.emissiveIntensity = i === active ? 0.28 : i === hovered ? 0.16 : 0.04;
          if (edgeMat) {
            edgeMat.color.set(i === active ? '#ECFDF5' : '#A7F3D0');
            edgeMat.opacity = i === active ? 0.92 : 0.45;
          }
        }
      });

      const center = 1.75 + separation * 1.03;
      const distance = (10.8 + separation * 2.5) * Math.max(1, 0.95 / aspect);
      camera.position.set(0, center + distance * (0.19 + pitch * 0.45), distance);
      camera.lookAt(0, center, 0);
      renderer.render(scene, camera);
    };
    frame = requestAnimationFrame(animate);

    return () => {
      cancelAnimationFrame(frame);
      ro.disconnect();
      observer.disconnect();
      themeObs.disconnect();
      canvas.removeEventListener('pointerdown', down);
      canvas.removeEventListener('pointermove', move);
      canvas.removeEventListener('pointerup', up);
      canvas.removeEventListener('pointercancel', cancel);
      canvas.removeEventListener('lostpointercapture', cancel);
      canvas.removeEventListener('keydown', keydown);
      scene.traverse((o) => {
        if (o instanceof THREE.Mesh || o instanceof THREE.LineSegments) {
          o.geometry.dispose();
          const materials = Array.isArray(o.material) ? o.material : [o.material];
          materials.forEach((m) => m.dispose());
        }
      });
      textures.forEach((t) => t.dispose());
      env.dispose();
      renderer.dispose();
      canvas.remove();
    };
  }, []);

  const vi = locale === 'vi';
  const shown = activeLayer !== undefined && activeLayer >= 0 && activeLayer < 6 ? activeLayer : selected;
  const expanded = phase === 'analyzing' || (manual !== null ? manual : phase === 'complete');

  return (
    <section
      className={`arc-pyramid${variant === 'login' ? ' arc-pyramid--login' : variant === 'analysis' ? ' arc-pyramid--analysis' : ''}`}
      aria-label={vi ? 'Mô hình kiến trúc minh họa' : 'Illustrative architecture model'}
    >
      <div ref={host} className="arc-pyramid-viewport">
        {failed && (
          <div className="arc-pyramid-fallback">
            {vi ? 'Thiết bị không hỗ trợ WebGL. Xem sáu tầng bên dưới.' : 'WebGL unavailable. Explore the six layers below.'}
          </div>
        )}
        {variant === 'analysis' && (
          <div className="arc-analysis-hud">
            <div className="arc-hud-pill">
              <span className="arc-hud-dot" aria-hidden="true" />
              <span>
                {vi ? `Tầng ${String(shown + 1).padStart(2, '0')}/06` : `Layer ${String(shown + 1).padStart(2, '0')}/06`}
                {stageText ? ` · ${stageText}` : ''}
              </span>
            </div>
            {(elapsedText || etaText || typeof progress === 'number') && (
              <div className="arc-hud-timers">
                {elapsedText && (
                  <span>{vi ? 'Đã chạy' : 'Elapsed'}: <strong>{elapsedText}</strong></span>
                )}
                {etaText && (
                  <span>{vi ? 'Ước tính' : 'Est.'}: <strong>{etaText}</strong></span>
                )}
                {typeof progress === 'number' && (
                  <span><strong>{progress}%</strong></span>
                )}
              </div>
            )}
            {currentFile && (
              <div className="arc-hud-file" title={currentFile}>
                {currentFile}
              </div>
            )}
          </div>
        )}
      </div>
      <div className="arc-pyramid-controls">
        <strong>
          {String(shown + 1).padStart(2, '0')} / {layers[shown][vi ? 'vi' : 'en']}
        </strong>
        <div style={{ display: 'flex', gap: 8 }}>
          <button type="button" onClick={() => setPaused((p) => !p)} aria-pressed={paused} disabled={failed}>
            {paused ? (vi ? 'Xoay tiếp' : 'Resume') : vi ? 'Tạm dừng' : 'Pause'}
          </button>
          <button
            type="button"
            onClick={() => setManual(!expanded)}
            disabled={phase === 'analyzing' || failed}
            aria-pressed={expanded}
          >
            {expanded ? (vi ? 'Ghép tầng' : 'Assemble') : vi ? 'Tách tầng' : 'Explode'}
          </button>
        </div>
      </div>
      {variant === 'hero' && (
        <div className="arc-pyramid-layers">
          {layers.map((l, i) => (
            <button type="button" key={l.en} onClick={() => setSelected(i)} aria-pressed={shown === i}>
              {l[vi ? 'vi' : 'en']}
            </button>
          ))}
        </div>
      )}
      <small className="muted">
        {variant === 'login'
          ? (vi
            ? 'Kéo để xoay hoặc nhấn trực tiếp vào từng tầng kính để xem kiến trúc.'
            : 'Drag to orbit or click any glass tier to inspect the architecture.')
          : variant === 'analysis'
            ? (vi
              ? 'Tầng sáng nhấp nháy biểu thị bước hệ thống đang bóc tách theo thời gian thực.'
              : 'Illuminated layer tracks the active backend extraction stage in real time.')
            : (vi
              ? 'Kiến trúc minh họa — không phải kết quả phân tích repository.'
              : 'Illustrative architecture — not repository analysis results.')}
      </small>
    </section>
  );
}
