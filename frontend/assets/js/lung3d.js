/* Illustrative 3D lung model (Three.js). NOT reconstructed from the patient's CT - generic anatomy only.
   Three.js is loaded from assets/vendor/three.min.js if present, otherwise from a pinned CDN URL. */
(function () {
  'use strict';
  const { $ } = App;
  const SRCS = ['/assets/vendor/three.min.js', 'https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js'];
  let S = null, active = false, starting = null, raf = 0;
  const reduce = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
  const HOME = { rx: 0.08, ry: -0.5, z: 4.8 };

  function loadThree() {
    if (window.THREE) return Promise.resolve();
    return new Promise((resolve, reject) => {
      (function next(i) {
        if (i >= SRCS.length) return reject(new Error('Three.js could not be loaded.'));
        const s = document.createElement('script');
        s.src = SRCS[i]; s.onload = resolve; s.onerror = () => { s.remove(); next(i + 1); };
        document.head.appendChild(s);
      })(0);
    });
  }
  const message = (html) => { const c = $('#lung3d'); c.innerHTML = `<div class="msg"><p>${html}</p></div>`; };

  function lobe(side) {
    const g = new THREE.SphereGeometry(1, 56, 44), pos = g.attributes.position;
    for (let i = 0; i < pos.count; i++) {
      let x = pos.getX(i), y = pos.getY(i), z = pos.getZ(i);
      const t = (y + 1) / 2;                                   // 0 = base, 1 = apex
      const wx = 0.6 * (0.62 + 0.38 * (1 - t)), wz = 0.5 * (0.72 + 0.28 * (1 - t));
      const bump = 1 + 0.035 * Math.sin(5 * x + 3 * y) * Math.sin(4 * z + 2);
      if (x * side < 0) x *= 0.5;                              // flatter medial surface
      x = x * wx * bump; y = y * 1.2 * bump; z = z * wz * bump;
      if (side > 0) { x *= 0.94; y *= 0.96; }                  // second lobe slightly smaller
      pos.setXYZ(i, x + side * 0.7, y, z);
    }
    g.computeVertexNormals();
    return g;
  }
  function tube(group, mat, from, to, r0, r1) {
    const dir = to.clone().sub(from), len = dir.length();
    const m = new THREE.Mesh(new THREE.CylinderGeometry(r1, r0, len, 10), mat);
    m.position.copy(from.clone().add(to).multiplyScalar(0.5));
    m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir.normalize());
    group.add(m);
  }
  function branch(group, mat, from, dir, len, rad, depth) {
    const to = from.clone().addScaledVector(dir, len);
    tube(group, mat, from, to, rad, rad * 0.78);
    if (depth <= 0) return;
    const axis = depth % 2 ? new THREE.Vector3(0, 0, 1) : new THREE.Vector3(1, 0, 0.4).normalize();
    [-1, 1].forEach((s) => branch(group, mat, to, dir.clone().applyAxisAngle(axis, s * (0.45 + 0.08 * depth)).normalize(), len * 0.74, rad * 0.72, depth - 1));
  }

  function build() {
    const box = $('#lung3d');
    box.innerHTML = '';
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    box.appendChild(renderer.domElement);
    const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(40, 1, 0.1, 50);
    const group = new THREE.Group(); scene.add(group);

    scene.add(new THREE.AmbientLight(0x6f8fcf, 0.9));
    const key = new THREE.DirectionalLight(0xffffff, 0.95); key.position.set(2.5, 3, 4); scene.add(key);
    const rim = new THREE.PointLight(0x3aa0ff, 1.4, 20); rim.position.set(-3, 1, 2.5); scene.add(rim);
    const back = new THREE.PointLight(0x7a5cff, 0.8, 20); back.position.set(3, -1, -3); scene.add(back);

    const lungs = new THREE.Group(), airways = new THREE.Group();
    const lungMat = new THREE.MeshPhongMaterial({ color: 0x2f8bff, emissive: 0x0a2c70, specular: 0x9fd6ff, shininess: 70, transparent: true, opacity: 0.62 });
    const wireMat = new THREE.MeshBasicMaterial({ color: 0x8fdcff, wireframe: true, transparent: true, opacity: 0.11 });
    [-1, 1].forEach((side) => { const g = lobe(side); lungs.add(new THREE.Mesh(g, lungMat)); lungs.add(new THREE.Mesh(g, wireMat)); });
    const airMat = new THREE.MeshPhongMaterial({ color: 0xffa24a, emissive: 0x6b2a00, shininess: 50 });
    tube(airways, airMat, new THREE.Vector3(0, 1.75, 0), new THREE.Vector3(0, 0.95, 0), 0.075, 0.075);
    [-1, 1].forEach((side) => branch(airways, airMat, new THREE.Vector3(0, 0.95, 0), new THREE.Vector3(side * 0.6, -0.75, 0.05).normalize(), 0.55, 0.06, 3));
    group.add(lungs, airways);
    group.position.y = -0.1;

    S = { renderer, scene, camera, group, lungs, airways, cur: { ...HOME }, tgt: { ...HOME }, drag: null, box };
    group.rotation.set(S.cur.rx, S.cur.ry, 0);
    camera.position.set(0, 0.25, S.cur.z); camera.lookAt(0, 0.1, 0);

    const resize = () => {
      const w = box.clientWidth || 300, h = box.clientHeight || 260;
      renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix();
    };
    new ResizeObserver(resize).observe(box); resize();

    box.addEventListener('pointerdown', (e) => { S.drag = { x: e.clientX, y: e.clientY }; box.setPointerCapture(e.pointerId); });
    box.addEventListener('pointermove', (e) => {
      if (!S.drag) return;
      S.tgt.ry += (e.clientX - S.drag.x) * 0.01; S.tgt.rx = Math.max(-1.2, Math.min(1.2, S.tgt.rx + (e.clientY - S.drag.y) * 0.01));
      S.cur.ry = S.tgt.ry; S.cur.rx = S.tgt.rx; S.drag = { x: e.clientX, y: e.clientY };
    });
    ['pointerup', 'pointercancel'].forEach((t) => box.addEventListener(t, () => { S.drag = null; }));
    box.addEventListener('wheel', (e) => { e.preventDefault(); zoom(e.deltaY * 0.004); }, { passive: false });
    renderer.domElement.addEventListener('webglcontextlost', (e) => { e.preventDefault(); message('The 3D view lost its graphics context. Reload the page.'); S = null; });
  }
  function zoom(d) { if (S) S.tgt.z = Math.max(2.8, Math.min(8, S.tgt.z + d)); }

  function frame() {
    raf = 0;
    if (!active || !S || document.hidden) return;
    if ($('#tgSpin').checked && !S.drag) S.tgt.ry += 0.006;
    if (!S.drag) { S.cur.ry += (S.tgt.ry - S.cur.ry) * 0.12; S.cur.rx += (S.tgt.rx - S.cur.rx) * 0.12; }
    S.cur.z += (S.tgt.z - S.cur.z) * 0.12;
    S.group.rotation.set(S.cur.rx, S.cur.ry, 0);
    S.camera.position.z = S.cur.z;
    S.renderer.render(S.scene, S.camera);
    raf = requestAnimationFrame(frame);
  }
  function kick() { if (active && S && !raf) raf = requestAnimationFrame(frame); }

  async function setActive(on) {
    active = on;
    if (!on) return;
    if (!S) {
      if (!starting) starting = loadThree().then(() => { try { build(); } catch (e) { throw new Error('WebGL is not available in this browser.'); } })
        .catch((e) => { starting = null; message(`3D view unavailable: ${App.esc(e.message)}<br><span class="small">Needs an internet connection once, or place <code>three.min.js</code> (r128) in <code>frontend/assets/vendor/</code>.</span>`); });
      await starting;
    }
    kick();
  }
  document.addEventListener('visibilitychange', kick);

  // controls
  $('#tgLungs').addEventListener('change', (e) => { if (S) S.lungs.visible = e.target.checked; });
  $('#tgAirways').addEventListener('change', (e) => { if (S) S.airways.visible = e.target.checked; });
  $('#tgSpin').checked = !reduce;
  $('#l3In').addEventListener('click', () => zoom(-0.7));
  $('#l3Out').addEventListener('click', () => zoom(0.7));
  $('#l3Reset').addEventListener('click', () => { if (S) { S.tgt = { ...HOME, ry: Math.round(S.cur.ry / (2 * Math.PI)) * 2 * Math.PI + HOME.ry }; } });
  $('#l3Full').addEventListener('click', () => {
    const b = $('#lung3d');
    if (document.fullscreenElement) document.exitFullscreen();
    else if (b.requestFullscreen) b.requestFullscreen().catch(() => App.toast('Full screen is not available.', 'err'));
  });
  App.lung3d = { setActive };
})();
