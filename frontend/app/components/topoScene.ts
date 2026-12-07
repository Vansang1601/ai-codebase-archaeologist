import * as THREE from "three";

const N = 110, W = 3, SC = 1.5;
const hash = (i: number, j: number) => { const s = Math.sin(i * 127.1 + j * 311.7) * 43758.5453; return s - Math.floor(s); };
const vnoise = (x: number, y: number) => {
  const i = Math.floor(x), j = Math.floor(y), fx = x - i, fy = y - j;
  const u = fx * fx * (3 - 2 * fx), v = fy * fy * (3 - 2 * fy);
  const a = hash(i, j), b = hash(i + 1, j), c = hash(i, j + 1), d = hash(i + 1, j + 1);
  return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v;
};
const fbm = (x: number, y: number) => { let s = 0, a = 0.5; for (let o = 0; o < 4; o++) { s += a * vnoise(x, y); x *= 2.03; y *= 2.03; a *= 0.5; } return s; };
const smooth = (a: number, b: number, x: number) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };
const terrain = (x: number, z: number) => {
  const peak = Math.exp(-(x * x * 2.6 + z * z * 3.4));
  const ridge = 0.55 * Math.exp(-((x - 0.28) ** 2 * 6 + (z + 0.12) ** 2 * 10));
  return (peak + ridge) * (0.45 + 0.85 * fbm(x * 2.4 + 5, z * 2.4 + 9)) * smooth(1, 0.7, Math.max(Math.abs(x), Math.abs(z)));
};
const world = (g: number) => (g / (N - 1) * 2 - 1) * W;

// Dựng núi địa hình có đường đồng mức trên các tấm lớp xếp chồng, xoay vòng liên tục.
export function mountTopoScene(host: HTMLElement): () => void {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  host.appendChild(renderer.domElement);
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(32, 1, 0.1, 100);
  const group = new THREE.Group();
  scene.add(group);

  // Bản đồ độ cao
  const H = new Float32Array(N * N);
  let maxH = 0;
  for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) {
    const h = terrain(i / (N - 1) * 2 - 1, j / (N - 1) * 2 - 1);
    H[j * N + i] = h; if (h > maxH) maxH = h;
  }

  // Mặt địa hình (tô bóng sẵn vào màu đỉnh)
  const pos = new Float32Array(N * N * 3), idx: number[] = [];
  for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) pos.set([world(i), H[j * N + i] * SC, world(j)], (j * N + i) * 3);
  for (let j = 0; j < N - 1; j++) for (let i = 0; i < N - 1; i++) {
    const a = j * N + i, b = a + 1, d = a + N, c = d + 1;
    idx.push(a, d, b, b, d, c);
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  geo.setIndex(idx);
  geo.computeVertexNormals();
  const nrm = geo.getAttribute("normal"), col = new Float32Array(N * N * 3);
  const lo = new THREE.Color(0x16402d), hi = new THREE.Color(0x86c48c), tmp = new THREE.Color();
  const light = new THREE.Vector3(0.45, 0.8, 0.4).normalize();
  for (let k = 0; k < N * N; k++) {
    const sh = 0.55 + 0.45 * Math.max(0, nrm.getX(k) * light.x + nrm.getY(k) * light.y + nrm.getZ(k) * light.z);
    tmp.copy(lo).lerp(hi, H[k] / maxH).multiplyScalar(sh);
    col.set([tmp.r, tmp.g, tmp.b], k * 3);
  }
  geo.setAttribute("color", new THREE.BufferAttribute(col, 3));
  group.add(new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 })));

  // Đường đồng mức (marching squares)
  const minor: number[] = [], major: number[] = [], K = 28;
  for (let k = 1; k <= K; k++) {
    const L = (k / (K + 1)) * maxH, out = k % 5 === 0 ? major : minor;
    const seg = (p: number[], q: number[]) => { for (const r of [p, q]) out.push(world(r[0]), L * SC + 0.012, world(r[1])); };
    for (let j = 0; j < N - 1; j++) for (let i = 0; i < N - 1; i++) {
      const v = [H[j * N + i], H[j * N + i + 1], H[(j + 1) * N + i + 1], H[(j + 1) * N + i]];
      if (Math.max(...v) < L || Math.min(...v) >= L) continue;
      const c = [[i, j], [i + 1, j], [i + 1, j + 1], [i, j + 1]], hit: number[][] = [];
      for (let e = 0; e < 4; e++) {
        const a = v[e], b = v[(e + 1) % 4];
        if ((a < L) !== (b < L)) { const t = (L - a) / (b - a), A = c[e], B = c[(e + 1) % 4]; hit.push([A[0] + (B[0] - A[0]) * t, A[1] + (B[1] - A[1]) * t]); }
      }
      if (hit.length >= 2) seg(hit[0], hit[1]);
      if (hit.length === 4) seg(hit[2], hit[3]);
    }
  }
  const lines = (arr: number[], color: number, opacity: number) => {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(arr), 3));
    return new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color, transparent: true, opacity }));
  };
  group.add(lines(minor, 0xcff5b8, 0.7), lines(major, 0xf6ffdc, 1));

  // Các tấm lớp: tấm đáy của núi + hai tấm kính có lưới và điểm sáng
  const layers: THREE.Group[] = [], base = [0, -1, -1.9];
  const dots = [[-1.6, -0.8], [1.2, 1.5], [0.3, -1.9], [-0.5, 1.1], [2, -0.2], [-2.2, 1.6]];
  base.forEach((y, n) => {
    const g = new THREE.Group(), thick = n ? 0.04 : 0.14;
    const box = new THREE.BoxGeometry(W * 2, thick, W * 2);
    const fill = new THREE.Mesh(box, new THREE.MeshBasicMaterial({ color: n ? 0x1f7a5a : 0x143a29, transparent: n > 0, opacity: n ? 0.15 : 1, depthWrite: !n }));
    fill.position.y = -thick / 2;
    const edge = new THREE.LineSegments(new THREE.EdgesGeometry(box), new THREE.LineBasicMaterial({ color: 0x6ee7b7, transparent: true, opacity: n ? 0.7 : 0.9 }));
    edge.position.y = -thick / 2;
    g.add(fill, edge);
    if (n) {
      const gp: number[] = [], D = 14;
      for (let i = 0; i <= D; i++) { const s = -W + (i / D) * W * 2; gp.push(s, 0, -W, s, 0, W, -W, 0, s, W, 0, s); }
      g.add(lines(gp, 0x6ee7b7, 0.22));
      const dp = dots.filter((_, k) => k % 2 === n - 1).flatMap(([x, z]) => [x, 0.03, z]);
      const pg = new THREE.BufferGeometry();
      pg.setAttribute("position", new THREE.BufferAttribute(new Float32Array(dp), 3));
      g.add(new THREE.Points(pg, new THREE.PointsMaterial({ color: 0xffffff, size: 3 * renderer.getPixelRatio(), sizeAttenuation: false })));
    }
    g.position.y = y;
    layers.push(g); group.add(g);
  });
  for (const [x, z] of [[-W, -W], [W, -W], [W, W], [-W, W]]) {
    const g = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(x, 0, z), new THREE.Vector3(x, -1.9, z)]);
    const l = new THREE.Line(g, new THREE.LineDashedMaterial({ color: 0x6ee7b7, dashSize: 0.06, gapSize: 0.09, transparent: true, opacity: 0.55 }));
    l.computeLineDistances(); group.add(l);
  }

  // Khung hình, xoay vòng, kéo chuột để xoay tay
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  let raf = 0, last = performance.now(), yaw = 0.6, drag = false, px = 0, visible = true;
  const resize = () => {
    const w = host.clientWidth, h = host.clientHeight;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    const k = Math.max(1, 1.35 / camera.aspect);
    camera.position.set(8.9 * k, 7.9 * k, 8.9 * k);
    camera.lookAt(0, -0.6, 0);
    camera.updateProjectionMatrix();
  };
  const frame = (now: number) => {
    raf = requestAnimationFrame(frame);
    if (!visible || document.hidden) { last = now; return; }
    const dt = Math.min(0.05, (now - last) / 1000); last = now;
    if (!drag && !reduce) yaw += dt * 0.28;
    group.rotation.y = yaw;
    layers.forEach((g, k) => { g.position.y = base[k] + (reduce || !k ? 0 : Math.sin(now / 1250 + k * 1.7) * 0.05); });
    renderer.render(scene, camera);
  };
  const down = (e: PointerEvent) => { drag = true; px = e.clientX; host.setPointerCapture(e.pointerId); };
  const move = (e: PointerEvent) => { if (drag) { yaw += (e.clientX - px) * 0.01; px = e.clientX; } };
  const up = () => { drag = false; };
  host.addEventListener("pointerdown", down); host.addEventListener("pointermove", move);
  host.addEventListener("pointerup", up); host.addEventListener("pointercancel", up);
  const ro = new ResizeObserver(resize); ro.observe(host);
  const io = new IntersectionObserver(([e]) => { visible = e.isIntersecting; }); io.observe(host);
  resize(); raf = requestAnimationFrame(frame);

  return () => {
    cancelAnimationFrame(raf); ro.disconnect(); io.disconnect();
    host.removeEventListener("pointerdown", down); host.removeEventListener("pointermove", move);
    host.removeEventListener("pointerup", up); host.removeEventListener("pointercancel", up);
    scene.traverse((o) => {
      const m = o as THREE.Mesh;
      m.geometry?.dispose();
      const mat = m.material as THREE.Material | THREE.Material[] | undefined;
      (Array.isArray(mat) ? mat : mat ? [mat] : []).forEach((x) => x.dispose());
    });
    renderer.dispose(); renderer.domElement.remove();
  };
}
