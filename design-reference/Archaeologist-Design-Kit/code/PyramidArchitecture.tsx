'use client';
import { useEffect, useRef, useState } from 'react';
import * as THREE from 'three';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

export type PyramidPhase = 'idle' | 'ready' | 'analyzing' | 'complete' | 'error';
const layers = [
  { en: 'UI / Frontend', vi: 'Giao diện người dùng', color: '#DCE7C7' },
  { en: 'API Gateway', vi: 'Cổng API', color: '#B5D4AD' },
  { en: 'Backend Logic', vi: 'Logic Backend', color: '#679779' },
  { en: 'Database & ORM', vi: 'Cơ sở dữ liệu & ORM', color: '#C8C4A0' },
  { en: 'Configuration', vi: 'Cấu hình & môi trường', color: '#A1BD8A' },
  { en: 'Testing & CI', vi: 'Kiểm thử & CI', color: '#47765B' },
] as const;

// Closed square frustum, with narrow bevel bands. Six meshes share one pyramid slope.
function tierGeometry(bottomRadius: number, topRadius: number, height: number) {
  const bevel = Math.min(.025, height * .06);
  const rings = [
    [0, Math.max(.001, bottomRadius - bevel)],
    [bevel, bottomRadius],
    [height - bevel, Math.max(.001, topRadius + bevel)],
    [height, Math.max(.001, topRadius)],
  ];
  const vertices: THREE.Vector3[][] = rings.map(([y, r]) => [
    new THREE.Vector3(-r, y, r), new THREE.Vector3(r, y, r),
    new THREE.Vector3(r, y, -r), new THREE.Vector3(-r, y, -r),
  ]);
  const pos: number[] = [];
  const tri = (a: THREE.Vector3, b: THREE.Vector3, c: THREE.Vector3) => {
    for (const v of [a,b,c]) pos.push(v.x,v.y,v.z);
  };
  for (let k=0;k<3;k++) for (let j=0;j<4;j++) {
    const n=(j+1)%4, a=vertices[k][j], b=vertices[k][n], c=vertices[k+1][n], d=vertices[k+1][j];
    tri(a,b,c); tri(a,c,d);
  }
  const lo=vertices[0], hi=vertices[3];
  tri(lo[0],lo[2],lo[1]); tri(lo[0],lo[3],lo[2]);
  tri(hi[0],hi[1],hi[2]); tri(hi[0],hi[2],hi[3]);
  const geometry=new THREE.BufferGeometry();
  geometry.setAttribute('position',new THREE.Float32BufferAttribute(pos,3));
  geometry.computeVertexNormals(); return geometry;
}

export default function PyramidArchitecture({phase='idle', locale='en', activeLayer}: {
  phase?: PyramidPhase; locale?: 'en'|'vi'; activeLayer?: number;
}) {
  const host=useRef<HTMLDivElement>(null);
  const [manual,setManual]=useState<boolean|null>(null);
  const [selected,setSelected]=useState(0);
  const [paused,setPaused]=useState(false);
  const [failed,setFailed]=useState(false);
  const live=useRef({phase,manual,selected,paused,activeLayer});
  useEffect(()=>{live.current={phase,manual,selected,paused,activeLayer}},[phase,manual,selected,paused,activeLayer]);
  useEffect(()=>{setManual(null)},[phase]);
  useEffect(()=>{
    const el=host.current; if(!el) return;
    let renderer:THREE.WebGLRenderer;
    try { renderer=new THREE.WebGLRenderer({alpha:true,antialias:true}); }
    catch {setFailed(true);return;}
    renderer.setPixelRatio(Math.min(window.devicePixelRatio||1,1.5));
    renderer.setClearColor(0x000000,0);
    renderer.toneMapping=THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure=1.1;
    renderer.shadowMap.enabled=true; renderer.shadowMap.type=THREE.PCFSoftShadowMap;
    const scene=new THREE.Scene();
    const camera=new THREE.PerspectiveCamera(36,1,.1,100);
    const pmrem=new THREE.PMREMGenerator(renderer);
    const room=new RoomEnvironment();
    const env=pmrem.fromScene(room,.04); scene.environment=env.texture;
    room.dispose(); pmrem.dispose();
    scene.add(new THREE.HemisphereLight(0xfff9ee,0x799077,1.25));
    const key=new THREE.DirectionalLight(0xfff1d9,2.8);
    key.position.set(-5,8,5); key.castShadow=true;key.shadow.mapSize.set(1024,1024);
    key.shadow.camera.left=-5;key.shadow.camera.right=5;key.shadow.camera.top=7;key.shadow.camera.bottom=-5;
    key.shadow.normalBias=.02;scene.add(key);
    const fill=new THREE.DirectionalLight(0xe0f0d7,1.8);fill.position.set(5,4,-4);scene.add(fill);
    const stand=new THREE.Mesh(new THREE.BoxGeometry(4.45,.22,4.45),new THREE.MeshStandardMaterial({color:'#DAD4C4',roughness:.68}));
    stand.position.y=-.14;stand.receiveShadow=true;scene.add(stand);
    const ground=new THREE.Mesh(new THREE.PlaneGeometry(40,40),new THREE.ShadowMaterial({opacity:.16}));
    ground.rotation.x=-Math.PI/2;ground.position.y=-.26;ground.receiveShadow=true;scene.add(ground);
    const model=new THREE.Group();scene.add(model);
    const step=.63, radius=2.03;
    const meshes=layers.map((l,index)=>{
      const k=5-index;
      const r0=radius*(1-k/6),r1=radius*(1-(k+1)/6);
      const geometry=tierGeometry(r0,r1,step-.012);
      const material=new THREE.MeshPhysicalMaterial({color:l.color,metalness:0,roughness:.18,transmission:.42,thickness:.45,ior:1.47,clearcoat:1,clearcoatRoughness:.1,attenuationColor:l.color,attenuationDistance:3,envMapIntensity:1.35});
      const mesh=new THREE.Mesh(geometry,material);mesh.position.y=k*step;mesh.castShadow=true;mesh.receiveShadow=true;mesh.userData.layer=index;model.add(mesh);
      return mesh;
    });
    const canvas=renderer.domElement;canvas.tabIndex=0;canvas.setAttribute('aria-label','Interactive 3D architecture pyramid');el.appendChild(canvas);
    let yaw=.32, separation=0, dragging=false,lastX=0,startX=0,lastY=0,frame=0,last=0,aspect=1;
    const motion=window.matchMedia('(prefers-reduced-motion: reduce)');
    const ray=new THREE.Raycaster();
    const resize=()=>{const w=el.clientWidth,h=el.clientHeight;if(!w||!h)return;aspect=w/h;camera.aspect=aspect;camera.updateProjectionMatrix();renderer.setSize(w,h,false);};
    const ro=new ResizeObserver(resize);ro.observe(el);resize();
    const down=(e:PointerEvent)=>{dragging=true;startX=lastX=e.clientX;lastY=e.clientY;canvas.setPointerCapture(e.pointerId)};
    const move=(e:PointerEvent)=>{if(!dragging)return;yaw+=(e.clientX-lastX)*.011;lastX=e.clientX};
    const up=(e:PointerEvent)=>{if(dragging&&Math.hypot(e.clientX-startX,e.clientY-lastY)<5){const r=canvas.getBoundingClientRect();ray.setFromCamera(new THREE.Vector2((e.clientX-r.left)/r.width*2-1,-(e.clientY-r.top)/r.height*2+1),camera);const hits=ray.intersectObjects(meshes);if(hits.length)setSelected(hits[0].object.userData.layer as number)}dragging=false};
    const cancel=()=>{dragging=false};
    const keydown=(e:KeyboardEvent)=>{if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();yaw+=e.key==='ArrowLeft'?-.15:.15}};
    canvas.addEventListener('pointerdown',down);canvas.addEventListener('pointermove',move);canvas.addEventListener('pointerup',up);canvas.addEventListener('pointercancel',cancel);canvas.addEventListener('lostpointercapture',cancel);canvas.addEventListener('keydown',keydown);
    let visible=true; const observer=new IntersectionObserver(entries=>{visible=entries[0]?.isIntersecting??true});observer.observe(el);
    const animate=(now:number)=>{
      frame=requestAnimationFrame(animate);const dt=Math.min(.05,(now-last)/1000||.016);last=now;if(!visible||document.hidden)return;
      const s=live.current;const target=s.phase==='analyzing'?1:s.manual!==null?(s.manual?1:0):s.phase==='ready'?.2:s.phase==='complete'?1:0;
      separation=motion.matches?target:THREE.MathUtils.damp(separation,target,5,dt);
      if(!motion.matches&&!s.paused&&!dragging)yaw+=dt*(s.phase==='analyzing'?.45:.22);
      model.rotation.y=yaw;
      meshes.forEach((m,i)=>{const k=5-i;m.position.y=k*(step+.42*separation);const active=s.activeLayer??s.selected;m.material.emissive.set(layers[i].color);m.material.emissiveIntensity=i===active?.11:0;});
      const center=1.75+separation*1.03;
      const distance=(10.8+separation*2.5)*Math.max(1,.95/aspect);
      camera.position.set(0,center+distance*.19,distance);camera.lookAt(0,center,0);
      renderer.render(scene,camera);
    };frame=requestAnimationFrame(animate);
    return()=>{cancelAnimationFrame(frame);ro.disconnect();observer.disconnect();canvas.removeEventListener('pointerdown',down);canvas.removeEventListener('pointermove',move);canvas.removeEventListener('pointerup',up);canvas.removeEventListener('pointercancel',cancel);canvas.removeEventListener('lostpointercapture',cancel);canvas.removeEventListener('keydown',keydown);scene.traverse(o=>{if(o instanceof THREE.Mesh){o.geometry.dispose();const materials=Array.isArray(o.material)?o.material:[o.material];materials.forEach(m=>m.dispose())}});env.dispose();renderer.dispose();canvas.remove();};
  },[]);
  const vi=locale==='vi'; const shown=activeLayer!==undefined&&activeLayer>=0&&activeLayer<6?activeLayer:selected;
  const expanded=phase==='analyzing'||(manual!==null?manual:phase==='complete');
  return <section className="arc-pyramid" aria-label={vi?'Mô hình kiến trúc minh họa':'Illustrative architecture model'}>
    <div ref={host} className="arc-pyramid-viewport">{failed&&<div className="arc-pyramid-fallback">{vi?'Thiết bị không hỗ trợ WebGL. Xem sáu tầng bên dưới.':'WebGL unavailable. Explore the six layers below.'}</div>}</div>
    <div className="arc-pyramid-controls"><strong>{String(shown+1).padStart(2,'0')} / {layers[shown][vi?'vi':'en']}</strong><div style={{display:'flex',gap:8}}><button type="button" onClick={()=>setPaused(p=>!p)} aria-pressed={paused} disabled={failed}>{paused?(vi?'Xoay tiếp':'Resume'):(vi?'Tạm dừng':'Pause')}</button><button type="button" onClick={()=>setManual(!expanded)} disabled={phase==='analyzing'||failed} aria-pressed={expanded}>{expanded?(vi?'Ghép tầng':'Assemble'):(vi?'Tách tầng':'Explode')}</button></div></div>
    <div className="arc-pyramid-layers">{layers.map((l,i)=><button type="button" key={l.en} onClick={()=>setSelected(i)} aria-pressed={shown===i}>{l[vi?'vi':'en']}</button>)}</div>
    <small>{vi?'Kiến trúc minh họa — không phải kết quả phân tích repository.':'Illustrative architecture — not repository analysis results.'}</small>
  </section>;
}
