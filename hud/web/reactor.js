// Alfred HUD MK II: the 3D reactor at the centre, and the hologram of a STAAD frame.
// app.js drives them: Reactor.set({amp, color, fps}) each time Alfred's state changes.
{
// 3D reactor core: metal housing, copper coils, glowing ring and core, with bloom.
const cv=document.getElementById('reactor'),W=680,H=680;
const R=new THREE.WebGLRenderer({canvas:cv,antialias:true});R.setPixelRatio(Math.min(2,devicePixelRatio));R.setSize(W,H,false);
R.outputEncoding=THREE.sRGBEncoding;R.toneMapping=THREE.ACESFilmicToneMapping;R.toneMappingExposure=.75;R.setClearColor(0x050f17);
const sc=new THREE.Scene();
sc.environment=new THREE.PMREMGenerator(R).fromScene(new THREE.RoomEnvironment(),.04).texture;
const cam=new THREE.PerspectiveCamera(28,1,1,200);cam.position.set(0,0,54);
const G=new THREE.Group();sc.add(G);
const tex=(w,h,draw)=>{const c=document.createElement('canvas');c.width=w;c.height=h;draw(c.getContext('2d'),w,h);const t=new THREE.CanvasTexture(c);t.anisotropy=8;return t};
// copper winding: fine turns across the coil, slightly uneven
const copper=tex(256,256,(x,w,h)=>{for(let i=0;i<h;i+=4){const v=95+Math.random()*40;x.fillStyle=`rgb(${v},${v*.55|0},${v*.34|0})`;x.fillRect(0,i,w,3);x.fillStyle='#140904';x.fillRect(0,i+3,w,1)}});
const copperBump=tex(256,256,(x,w,h)=>{for(let i=0;i<h;i+=4){const g=x.createLinearGradient(0,i,0,i+4);g.addColorStop(0,'#000');g.addColorStop(.5,'#fff');g.addColorStop(1,'#000');x.fillStyle=g;x.fillRect(0,i,w,4)}});
const hex=tex(256,256,(x,w,h)=>{x.fillStyle='#bff8ff';x.fillRect(0,0,w,h);x.strokeStyle='#5fd6e2';x.lineWidth=2;const r=9;for(let y=0;y<h+r;y+=r*1.5)for(let k=0;k<w+r;k+=r*1.732){const cx=k+((y/(r*1.5))%2?r*.866:0);x.beginPath();for(let a=0;a<6;a++){const t=Math.PI/3*a+Math.PI/6;x.lineTo(cx+Math.cos(t)*r,y+Math.sin(t)*r)}x.closePath();x.stroke()}});
const metal=(c,ro=.35)=>new THREE.MeshStandardMaterial({color:c,metalness:.9,roughness:ro,envMapIntensity:.35});
const glow=c=>new THREE.MeshBasicMaterial({color:c,toneMapped:false});
const cyl=(r1,r2,d,seg=96)=>{const g=new THREE.CylinderGeometry(r1,r2,d,seg);g.rotateX(Math.PI/2);return g};
const ringMesh=(rIn,rOut,d,mat)=>{const sh=new THREE.Shape();sh.absarc(0,0,rOut,0,Math.PI*2);const ho=new THREE.Path();ho.absarc(0,0,rIn,0,Math.PI*2,true);sh.holes.push(ho);
 const g=new THREE.ExtrudeGeometry(sh,{depth:d,bevelEnabled:true,bevelThickness:.12,bevelSize:.1,bevelSegments:3,curveSegments:96});return new THREE.Mesh(g,mat)};
const add=(m,z=0)=>{m.position.z=z;G.add(m);return m};
// back plate and outer light ring
add(new THREE.Mesh(cyl(10.6,10.6,1.2),metal(0x1b2830,.5)),-1.2);
const ringCol=new THREE.Color('#bff6ff');
const ringHot=add(new THREE.Mesh(new THREE.TorusGeometry(8.75,.95,24,160),glow(ringCol)),-.2);
const ringHalo=add(new THREE.Mesh(new THREE.TorusGeometry(8.75,1.35,16,160),new THREE.MeshBasicMaterial({color:0x2fd8e6,transparent:true,opacity:.18,toneMapped:false})),-.4);
// ten copper coils with dark end caps
const coilMat=new THREE.MeshStandardMaterial({map:copper,bumpMap:copperBump,bumpScale:.06,metalness:.75,roughness:.45,envMapIntensity:.3});
const capMat=metal(0x2a2f33,.45);
for(let i=0;i<10;i++){const a=(i+.5)*Math.PI/5,g=new THREE.Group();
 const body=new THREE.Mesh(new THREE.BoxGeometry(2.9,2.45,1.7,1,1,1),coilMat);body.position.z=.55;g.add(body);
 for(const s of[-1,1]){const cap=new THREE.Mesh(new THREE.BoxGeometry(.25,2.6,1.85),capMat);cap.position.set(s*1.55,0,.55);g.add(cap)}
 g.position.set(Math.cos(a)*8.75,Math.sin(a)*8.75,0);g.rotation.z=a;G.add(g)}
// inner housing with a ring of glowing slots
add(ringMesh(5.2,7.55,1.1,metal(0x22323c,.42)),-.2);
add(ringMesh(7.35,7.75,1.4,metal(0x3a4a54,.3)),-.2);
const slots=new THREE.Group();G.add(slots);slots.position.z=1.15;
const slotMat=glow(new THREE.Color('#8ff3ff'));
for(let i=0;i<36;i++){const a=i*Math.PI*2/36,m=new THREE.Mesh(new THREE.BoxGeometry(1.05,.5,.1),slotMat);m.position.set(Math.cos(a)*6.35,Math.sin(a)*6.35,0);m.rotation.z=a;slots.add(m)}
for(let i=0;i<36;i++){const a=(i+.5)*Math.PI*2/36,m=new THREE.Mesh(new THREE.BoxGeometry(1.25,.22,.35),metal(0x4a5a64,.3));m.position.set(Math.cos(a)*6.35,Math.sin(a)*6.35,.05);m.rotation.z=a;slots.add(m)}
// inner disc and ridges
add(new THREE.Mesh(cyl(5.2,5.2,.6),metal(0x14212a,.5)),-.3);
add(new THREE.Mesh(new THREE.TorusGeometry(4.75,.16,12,120),metal(0x7d8f99,.25)),.15);
add(new THREE.Mesh(new THREE.TorusGeometry(3.9,.1,12,120),glow(new THREE.Color('#3fd8e0'))),.1);
// three struts with bolts
for(const deg of[90,210,330]){const a=deg*Math.PI/180,g=new THREE.Group();
 const arm=new THREE.Mesh(new THREE.BoxGeometry(3.4,1.25,.9),metal(0x3c4c56,.32));arm.position.set(3.4,0,.35);g.add(arm);
 const lip=new THREE.Mesh(new THREE.BoxGeometry(3.4,.18,.95),metal(0x9aaab4,.2));for(const s of[-1,1]){const l=lip.clone();l.position.set(3.4,s*.62,.38);g.add(l)}
 const bolt=new THREE.Mesh(new THREE.CylinderGeometry(.42,.42,.4,24).rotateX(Math.PI/2),metal(0xa7b6bf,.25));bolt.position.set(4.35,0,.95);g.add(bolt);
 const nut=new THREE.Mesh(new THREE.CylinderGeometry(.22,.22,.45,6).rotateX(Math.PI/2),metal(0x1c262c,.4));nut.position.set(4.35,0,1.05);g.add(nut);
 g.rotation.z=a;G.add(g)}
// core: steel collar, white-hot ring, hex lens
add(new THREE.Mesh(cyl(2.55,2.75,1.3),metal(0x56666f,.25)),.4);
const coreRing=add(new THREE.Mesh(new THREE.TorusGeometry(2.0,.26,24,96),glow(new THREE.Color('#ffffff'))),1.1);
const lensMat=new THREE.MeshBasicMaterial({map:hex,toneMapped:false,color:new THREE.Color('#d6fbff')});
const lens=add(new THREE.Mesh(cyl(1.68,1.68,.2,64),lensMat),1.05);
// light from the core and ring onto the metal
const coreLight=new THREE.PointLight(0x8ff3ff,1.2,30,2);coreLight.position.z=4;sc.add(coreLight);
const ringLight=new THREE.PointLight(0x6fe8f2,.9,40,2);ringLight.position.z=6;sc.add(ringLight);
sc.add(new THREE.AmbientLight(0x406070,.35));
// bloom
const comp=new THREE.EffectComposer(R);comp.setPixelRatio(Math.min(2,devicePixelRatio));comp.setSize(W,H);
comp.addPass(new THREE.RenderPass(sc,cam));
const bloom=new THREE.UnrealBloomPass(new THREE.Vector2(W,H),.8,.45,.82);comp.addPass(bloom);
// motion: slow sway shows the depth; the core breathes with Alfred's voice
const tint=new THREE.Color(),white=new THREE.Color('#ffffff');let t=0,lv=0;
const still=matchMedia('(prefers-reduced-motion: reduce)').matches;
const want={amp:.05,color:'#3fd8e0',fps:10};let last=0;
// quality (config.json "quality", experimental): pixel_ratio = render sharpness (screen = 1,
// default min(2, screen)); bloom_scale = glow resolution (1 = full). Leave it out to roll back.
const quality=({pixel_ratio,bloom_scale=1}={})=>{const pr=pixel_ratio??Math.min(2,devicePixelRatio);
 R.setPixelRatio(pr);R.setSize(W,H,false);comp.setPixelRatio(pr);comp.setSize(W,H);bloom.setSize(W*pr*bloom_scale,H*pr*bloom_scale)};
window.Reactor={set:o=>Object.assign(want,o),quality};
const loop=now=>{requestAnimationFrame(loop);
 if(!want.fps||now-last<1000/want.fps-1)return;  // throttled on standby, stopped while the wallpaper is covered
 const dt=Math.min((now-last)/1000,.25);last=now;t+=still?0:dt;
 lv+=(want.amp*(.65+.35*Math.sin(t*9)*Math.sin(t*3.3))-lv)*Math.min(1,dt*9);
 tint.set(want.color);
 G.rotation.x=Math.sin(t*.35)*.16;G.rotation.y=Math.cos(t*.27)*.2;
 slots.rotation.z=-t*.08;
 ringHot.material.color.copy(white).lerp(tint,.35);ringHalo.material.color.copy(tint);
 slotMat.color.copy(tint).lerp(white,.35).multiplyScalar(1+lv*.8);
 lensMat.color.copy(tint).lerp(white,.25).multiplyScalar(.55+lv*.35);
 coreRing.scale.setScalar(1+lv*.05);coreLight.intensity=.8+lv*1.6;coreLight.color.copy(tint);
 bloom.strength=.7+lv*.5;
 comp.render()};
requestAnimationFrame(loop);
}

// Holograms: a teal wireframe that turns slowly over a glowing ring. holoScene draws any group;
// holoFrame builds a STAAD frame, holoModel a beam or footing from the drawing's dimensions (mm).
// Each returns a function that stops it.
const holoScene=(box,g)=>{
 const R=new THREE.WebGLRenderer({antialias:true,alpha:true});R.setPixelRatio(Math.min(2,devicePixelRatio));box.append(R.domElement);
 const sc=new THREE.Scene(),cam=new THREE.PerspectiveCamera(32,1,.01,1000);sc.add(g);
 const bb=new THREE.Box3().setFromObject(g),c=bb.getCenter(new THREE.Vector3()),r=bb.getBoundingSphere(new THREE.Sphere()).radius||1;
 g.position.sub(c);const pivot=new THREE.Group();sc.remove(g);pivot.add(g);sc.add(pivot);
 const ring=new THREE.RingGeometry(r*1.05,r*1.06,128);ring.rotateX(-Math.PI/2);
 const floor=new THREE.Mesh(ring,new THREE.MeshBasicMaterial({color:0x3fd8e0,transparent:true,opacity:.45,side:THREE.DoubleSide}));
 floor.position.y=bb.min.y-c.y;pivot.add(floor);
 cam.position.set(r*1.6,r*.9,r*2.2);cam.lookAt(0,0,0);
 const size=()=>{const w=box.clientWidth||1,h=box.clientHeight||1;R.setSize(w,h);cam.aspect=w/h;cam.updateProjectionMatrix()};
 size();const ro=new ResizeObserver(size);ro.observe(box);
 let on=true,a=0;const loop=()=>{if(!on)return;a+=.004;pivot.rotation.y=a;R.render(sc,cam);requestAnimationFrame(loop)};loop();
 return()=>{on=false;ro.disconnect();R.dispose();R.domElement.remove()};
};
const TEAL=0x3fd8e0,BAR=0x9ff6ff;
const edgeBox=(g,w,h,d,x,y,z,op=.9,fill=.06)=>{const geo=new THREE.BoxGeometry(w,h,d);
 const e=new THREE.LineSegments(new THREE.EdgesGeometry(geo),new THREE.LineBasicMaterial({color:TEAL,transparent:true,opacity:op}));
 const m=new THREE.Mesh(geo,new THREE.MeshBasicMaterial({color:TEAL,transparent:true,opacity:fill,depthWrite:false}));
 for(const o of[e,m]){o.position.set(x,y,z);g.add(o)}};
const bar=(g,len,dia,x,y,z,axis)=>{const geo=new THREE.CylinderGeometry(dia/2,dia/2,len,8);
 if(axis==='x')geo.rotateZ(Math.PI/2);else geo.rotateX(Math.PI/2);
 const m=new THREE.Mesh(geo,new THREE.MeshBasicMaterial({color:BAR}));m.position.set(x,y,z);g.add(m)};
const across=(width,edge,n)=>n<2?[0]:Array.from({length:n},(_,i)=>-width/2+edge+i*(width-2*edge)/(n-1));

window.holoFrame=(box,f)=>{
 const g=new THREE.Group(),pts=Object.values(f.nodes),xs=pts.map(p=>p[0]),ys=pts.map(p=>p[1]);
 const span=Math.max(Math.max(...xs)-Math.min(...xs),Math.max(...ys)-Math.min(...ys),1),depth=span*.25;
 const line=(a,b,c,o)=>g.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints([a,b]),new THREE.LineBasicMaterial({color:c,transparent:true,opacity:o})));
 const P=(n,z)=>{const[x,y]=f.nodes[n];return new THREE.Vector3(x,y,z)};
 for(const z of[-depth,0,depth])for(const[m,[a,b]]of Object.entries(f.members))  // shown two bays deep, so it reads as a building
  line(P(a,z),P(b,z),+m===f.max_moment_member&&z===0?0xffffff:TEAL,z===0?1:.35);
 for(const n of Object.keys(f.nodes))line(P(n,-depth),P(n,depth),TEAL,.25);
 return holoScene(box,g);
};

window.holoModel=(box,m)=>{
 const g=new THREE.Group(),k=1/1000;  // mm -> m
 if(m.kind==='beam'){
  const L=(m.span+m.support)*k,b=m.b*k,D=m.D*k,c=m.cover*k,[sd,sp]=[m.stirrup[0]*k,m.stirrup[1]*k];
  edgeBox(g,L,D,b,0,0,0,.35,.05);
  for(const s of[-1,1])edgeBox(g,m.support*k,D*1.6,b*1.2,s*(L-m.support*k)/2,-D*1.3,0,.6,.04);  // supports
  for(const[[n,dia],sign]of[[m.bottom,-1],[m.top,1]]){const d=dia*k,edge=c+sd+d/2;
   for(const z of across(b,edge,n))bar(g,L-2*c,d,0,sign*(D/2-edge),z,'x')}
  for(let x=-L/2+m.support*k+.05;x<=L/2-m.support*k-.05;x+=sp){const geo=new THREE.EdgesGeometry(new THREE.BoxGeometry(.001,D-2*c,b-2*c));
   const e=new THREE.LineSegments(geo,new THREE.LineBasicMaterial({color:TEAL}));e.position.x=x;g.add(e)}
 }else if(m.kind==='footing'){
  const L=m.L*k,B=m.B*k,D=m.D*k,c=m.cover*k,[dx,sx]=m.bars_x.map(v=>v*k),[dy,sy]=m.bars_y.map(v=>v*k);
  edgeBox(g,L,D,B,0,0,0,.4,.05);
  edgeBox(g,m.col_a*k,D*2.2,m.col_b*k,0,D*1.6,0,.8,.06);  // column stub
  const nx=Math.floor((B-2*c)/sx)+1,ny=Math.floor((L-2*c)/sy)+1;
  for(const z of across(B,c,nx))bar(g,L-2*c,dx,0,-D/2+c+dx/2,z,'x');
  for(const x of across(L,c,ny))bar(g,B-2*c,dy,x,-D/2+c+dx+dy/2,0,'z');
 }
 return holoScene(box,g);
};
