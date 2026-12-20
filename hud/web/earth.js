// Earth view (core/tools/earth.py writes the state; telemetry sends it as data.earth).
// A globe from NASA's Blue Marble (vendor/earth-blue-marble.jpg, public domain): "globe" view
// tints it in the HUD's teal with a rim glow, "satellite" shows true colour with sunlight.
// Flies to the chosen place, marks earthquakes (orange, size by magnitude) and the place (teal).
// window.holoEarth(box, state) returns {update(state), stop()}.
(() => {
const TEAL = 0x3fd8e0, ORANGE = 0xff9a3d;
let texture = null;
const tex = () => texture ||= new THREE.TextureLoader().load("vendor/earth-blue-marble.jpg");

// lat/lon (degrees) -> point on a sphere of radius r (three.js: y up, texture u=0 at lon -180)
const at = (lat, lon, r) => {
  const phi = (90 - lat) * Math.PI / 180, th = (lon + 180) * Math.PI / 180;
  return new THREE.Vector3(-r * Math.sin(phi) * Math.cos(th), r * Math.cos(phi), r * Math.sin(phi) * Math.sin(th));
};

const tinted = () => new THREE.ShaderMaterial({
  uniforms: { map: { value: tex() }, tint: { value: new THREE.Color(TEAL) } },
  vertexShader: "varying vec2 vUv; varying vec3 vN; varying vec3 vV; void main(){ vUv=uv; vN=normalize(normalMatrix*normal);"
    + " vec4 p=modelViewMatrix*vec4(position,1.0); vV=normalize(-p.xyz); gl_Position=projectionMatrix*p; }",
  fragmentShader: "uniform sampler2D map; uniform vec3 tint; varying vec2 vUv; varying vec3 vN; varying vec3 vV;"
    + " void main(){ vec3 c=texture2D(map,vUv).rgb; float l=dot(c,vec3(.3,.59,.11)); float land=smoothstep(.12,.35,l);"
    + " float rim=pow(1.0-max(dot(vN,vV),0.0),2.5); vec3 col=mix(tint*.18,tint*(.55+l),land)+tint*rim*.9;"
    + " gl_FragColor=vec4(col,1.0); }",
});

window.holoEarth = (box, state) => {
  const R = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  R.setPixelRatio(Math.min(2, devicePixelRatio)); box.append(R.domElement);
  const sc = new THREE.Scene(), cam = new THREE.PerspectiveCamera(32, 1, .01, 100);
  const globe = new THREE.Group(); sc.add(globe);
  const geo = new THREE.SphereGeometry(1, 96, 64);
  const sat = new THREE.MeshPhongMaterial({ map: tex(), shininess: 6 });
  const ball = new THREE.Mesh(geo, tinted()); globe.add(ball);
  const halo = new THREE.Mesh(new THREE.SphereGeometry(1.04, 64, 32), new THREE.MeshBasicMaterial({
    color: TEAL, transparent: true, opacity: .12, side: THREE.BackSide })); sc.add(halo);
  sc.add(new THREE.AmbientLight(0xffffff, .35));
  const sun = new THREE.DirectionalLight(0xffffff, 1.1); sun.position.set(3, 1.5, 4); sc.add(sun);
  const marks = new THREE.Group(); globe.add(marks);

  let s = state, rotY = 0, rotX = 0, dist = 3.6, on = true;
  const target = () => {  // turn the globe so the place faces the camera
    const c = s.center; if (!c) return null;
    return { y: -(c.longitude + 90) * Math.PI / 180, x: c.latitude * Math.PI / 180 };
  };
  const draw = () => {
    ball.material = s.view === "satellite" ? sat : ball.material.type === "ShaderMaterial" ? ball.material : tinted();
    halo.visible = s.view !== "satellite";
    marks.clear();
    for (const q of s.quakes || []) {
      const m = new THREE.Mesh(new THREE.SphereGeometry(.0025 * Math.max(1, q.mag) ** 1.3, 12, 8),
        new THREE.MeshBasicMaterial({ color: ORANGE }));
      m.position.copy(at(q.lat, q.lon, 1.005)); marks.add(m);
    }
    if (s.center) {
      const ring = new THREE.Mesh(new THREE.RingGeometry(.018, .024, 40), new THREE.MeshBasicMaterial({ color: TEAL, side: THREE.DoubleSide }));
      const p = at(s.center.latitude, s.center.longitude, 1.006); ring.position.copy(p); ring.lookAt(p.clone().multiplyScalar(2));
      marks.add(ring);
    }
  };
  draw();
  const size = () => { const w = box.clientWidth || 1, h = box.clientHeight || 1; R.setSize(w, h); cam.aspect = w / h; cam.updateProjectionMatrix(); };
  size(); const ro = new ResizeObserver(size); ro.observe(box);
  const gate = window.frameGate(), drive = window.handDriver ? window.handDriver() : () => ({ yaw: 0, pitch: 0, zoom: 1, active: false });
  const loop = (now = 0) => {
    if (!on) return;
    requestAnimationFrame(loop);
    const fps = window.earthFps ?? 120;  // the main HUD's rate (config.json fps.active); 0 while covered
    if (!gate(now, fps)) return;
    const t = target();
    if (t) {  // the short way round, quickly
      const dy = Math.atan2(Math.sin(t.y - rotY), Math.cos(t.y - rotY));
      rotY += dy * .08; rotX += (t.x - rotX) * .08;
    }
    const hd = drive(now);
    if (!t && !hd.active) rotY += .0015;  // no place chosen and no hand on it: turn slowly
    globe.rotation.set(rotX + hd.pitch, rotY + hd.yaw, 0);
    dist += (3.6 / ((s.zoom || 1) * hd.zoom) + .2 - dist) * .05; dist = Math.max(1.25, dist);
    cam.position.set(0, 0, dist); cam.lookAt(0, 0, 0);
    R.render(sc, cam);
  };
  loop();
  return {
    update(next) { const redraw = next.at !== s.at; s = next; if (redraw) draw(); },
    stop() { on = false; ro.disconnect(); geo.dispose(); R.dispose(); R.domElement.remove(); },
  };
};
})();
