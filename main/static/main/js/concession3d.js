/*
 * ClassicCinema - the 3D concession counter of the snacks step (Three.js).
 *
 * A new way to show the same order: the menu, prices and photos come from the database (counter-data), and
 * every change goes through the normal snacks requests (window.snacksSend in snacks.js). The session order is
 * the only truth: the tray shows what the server says is in the order ("snacks:changed" -> reconcile()).
 *
 * Adel, the cashier, is the rigged character of main/static/main/models/cashier.glb (loaded with the counter; a
 * stand-in built from simple shapes is used only if the model cannot be loaded). For every item added he walks to the right station (popcorn machine, drinks fountain, hot food warmer,
 * sweets shelf), prepares it, walks back and puts it on your tray, one item at a time.
 */
import * as THREE from "three";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { MeshoptDecoder } from "three/addons/libs/meshopt_decoder.module.js";

// ------------------------------------------------------------------ colours of the ClassicCinema brand
const WINE = 0x5c1020;
const WINE_DARK = 0x2a0710;
const GOLD = 0xd9a441;
const CREAM = 0xf3e6c4;

// ------------------------------------------------------------------ easing + a tiny tween engine
const ease = {
  linear: (t) => t,
  inOut: (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2),
  out: (t) => 1 - Math.pow(1 - t, 3),
  in: (t) => t * t * t,
  back: (t) => 1 + 2.2 * Math.pow(t - 1, 3) + 1.2 * Math.pow(t - 1, 2),
};
const lerp = (a, b, t) => a + (b - a) * t;
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const angleTo = (from, to) => {
  let d = (to - from) % (Math.PI * 2);
  if (d > Math.PI) d -= Math.PI * 2;
  if (d < -Math.PI) d += Math.PI * 2;
  return from + d;
};

class Tweens {
  constructor() { this.list = []; this.speed = 1; }
  add(ms, fn, easing = ease.inOut) {
    return new Promise((resolve) => {
      this.list.push({ t: 0, ms: Math.max(1, ms), fn, easing, resolve });
    });
  }
  wait(ms) { return this.add(ms, () => {}, ease.linear); }
  loop(fn) {
    // runs fn(dt) every frame until the returned function is called
    const entry = { fn };
    (this.loops ||= new Set()).add(entry);
    return () => this.loops.delete(entry);
  }
  update(dtMs) {
    if (this.loops) for (const entry of this.loops) entry.fn(dtMs * this.speed);
    const done = [];
    for (const tw of this.list) {
      tw.t += dtMs * this.speed;
      const k = clamp(tw.t / tw.ms, 0, 1);
      tw.fn(tw.easing(k), k);
      if (k >= 1) done.push(tw);
    }
    if (done.length) {
      this.list = this.list.filter((tw) => !done.includes(tw));
      done.forEach((tw) => tw.resolve());
    }
  }
}

// ------------------------------------------------------------------ canvas textures (signs, labels, wood...)
function canvasTexture(w, h, draw, { repeat = null, srgb = true } = {}) {
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  draw(canvas.getContext("2d"), w, h);
  const tex = new THREE.CanvasTexture(canvas);
  if (srgb) tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 4;
  if (repeat) {
    tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
    tex.repeat.set(repeat[0], repeat[1]);
  }
  return tex;
}

function seeded(seed) {
  let s = seed % 2147483647 || 1;
  return () => (s = (s * 16807) % 2147483647) / 2147483647;
}

const FONT = '"Thmanyah Sans", "Segoe UI", system-ui, sans-serif';
const DISPLAY = '"Bebas Neue", "Oswald", Impact, "Arial Narrow", sans-serif';

function woodTexture(base = "#3a1f14", line = "#2a150d") {
  return canvasTexture(512, 512, (g, w, h) => {
    g.fillStyle = base;
    g.fillRect(0, 0, w, h);
    const r = seeded(7);
    for (let i = 0; i < 70; i++) {
      g.strokeStyle = i % 3 ? line : "rgba(255,210,160,0.05)";
      g.lineWidth = 1 + r() * 3;
      g.beginPath();
      const y = r() * h;
      g.moveTo(0, y);
      for (let x = 0; x <= w; x += 32) g.lineTo(x, y + Math.sin(x / 60 + i) * 6);
      g.stroke();
    }
  }, { repeat: [2, 1] });
}

function marbleTexture() {
  return canvasTexture(512, 256, (g, w, h) => {
    const grad = g.createLinearGradient(0, 0, w, h);
    grad.addColorStop(0, "#1b1416");
    grad.addColorStop(1, "#120d0f");
    g.fillStyle = grad;
    g.fillRect(0, 0, w, h);
    const r = seeded(11);
    for (let i = 0; i < 26; i++) {
      g.strokeStyle = `rgba(217,164,65,${0.05 + r() * 0.12})`;
      g.lineWidth = 0.6 + r() * 1.6;
      g.beginPath();
      let x = r() * w;
      let y = r() * h;
      g.moveTo(x, y);
      for (let k = 0; k < 8; k++) {
        x += (r() - 0.3) * 90;
        y += (r() - 0.5) * 50;
        g.lineTo(x, y);
      }
      g.stroke();
    }
  });
}

function floorTexture() {
  return canvasTexture(512, 512, (g, w, h) => {
    const n = 4;
    const s = w / n;
    for (let i = 0; i < n; i++) {
      for (let j = 0; j < n; j++) {
        g.fillStyle = (i + j) % 2 ? "#17100f" : "#1f1615";
        g.fillRect(i * s, j * s, s, s);
        g.strokeStyle = "rgba(217,164,65,0.10)";
        g.strokeRect(i * s + 1, j * s + 1, s - 2, s - 2);
      }
    }
  }, { repeat: [5, 6] });
}

function logoTexture(text = "ClassicCinema", { w = 1024, h = 220, color = "#e9b54e", glow = true, bg = null } = {}) {
  return canvasTexture(w, h, (g) => {
    if (bg) {
      g.fillStyle = bg;
      g.fillRect(0, 0, w, h);
    }
    g.font = `700 ${Math.round(h * 0.62)}px ${DISPLAY}`;
    g.textAlign = "center";
    g.textBaseline = "middle";
    if (glow) {
      g.shadowColor = color;
      g.shadowBlur = h * 0.18;
    }
    g.fillStyle = color;
    g.fillText(text, w / 2, h / 2 + h * 0.04);
  });
}

// ------------------------------------------------------------------ materials (shared)
const MAT = {};
function materials() {
  if (MAT.ready) return MAT;
  const std = (color, rough = 0.6, metal = 0, extra = {}) => new THREE.MeshStandardMaterial({ color, roughness: rough, metalness: metal, ...extra });
  Object.assign(MAT, {
    ready: true,
    wood: std(0xffffff, 0.55, 0, { map: woodTexture() }),
    woodDark: std(0xffffff, 0.6, 0, { map: woodTexture("#24120c", "#170a06") }),
    marble: std(0xffffff, 0.22, 0.05, { map: marbleTexture() }),
    gold: std(GOLD, 0.28, 1.0),
    goldGlow: std(GOLD, 0.35, 0.6, { emissive: 0x7a4a0c, emissiveIntensity: 0.8 }),
    wine: std(WINE, 0.55, 0.05),
    wineDark: std(WINE_DARK, 0.7, 0.02),
    black: std(0x0e0c0d, 0.45, 0.2),
    steel: std(0xb9bcc2, 0.28, 0.9),
    darkSteel: std(0x2d2f34, 0.35, 0.85),
    glass: new THREE.MeshStandardMaterial({ color: 0xdfe8ef, roughness: 0.05, metalness: 0.1, transparent: true, opacity: 0.16, depthWrite: false }),
    white: std(0xf4efe6, 0.6),
    paper: std(0xf6f1e7, 0.85),
    red: std(0xb3162b, 0.55),
    wall: std(0x1a0f12, 0.9),
    ceiling: std(0x0c0809, 0.95),
  });
  return MAT;
}

function box(w, h, d, mat, r = 0.01) {
  const geo = r > 0 ? new RoundedBoxGeometry(w, h, d, 2, Math.min(r, w / 2, h / 2, d / 2)) : new THREE.BoxGeometry(w, h, d);
  const mesh = new THREE.Mesh(geo, mat);
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  return mesh;
}

function cyl(rt, rb, h, mat, seg = 24, open = false) {
  const mesh = new THREE.Mesh(new THREE.CylinderGeometry(rt, rb, h, seg, 1, open), mat);
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  return mesh;
}

function at(obj, x, y, z) {
  obj.position.set(x, y, z);
  return obj;
}

// ------------------------------------------------------------------ the products (one 3D model per menu item)
// The model is chosen from the item's English name (its "code"), so a new item still gets a fitting model.
// The origin of each product is the middle of its bottom, so it stands on the tray.
const SIZE_SCALE = { S: 0.86, M: 1, L: 1.14, "": 1 };

function flavourColor(code) {
  if (code.includes("caramel")) return 0xd38b2c;
  if (code.includes("cheese")) return 0xf0a12a;
  if (code.includes("sweet") || code.includes("kettle")) return 0xead39c;
  return CREAM;
}

function drinkColor(code) {
  if (code.includes("berry mix") || code.includes("red & blue")) return [0xc81d3a, 0x2c6fe0];
  if (code.includes("blueberry")) return [0x5a3d9a];
  if (code.includes("red berry")) return [0xd02a3c];
  if (code.includes("lime")) return [0x8ee04a];
  if (code.includes("orange")) return [0xff8a1c];
  if (code.includes("tea")) return [0x9b5a1e];
  if (code.includes("dew")) return [0xc6e32a];
  return [0x2a1208];
}

let cupLabel = null;
let bucketLabel = null;
function labels() {
  if (!cupLabel) {
    cupLabel = canvasTexture(256, 256, (g, w, h) => {
      g.fillStyle = "#f4efe6";
      g.fillRect(0, 0, w, h);
      g.fillStyle = "#5c1020";
      g.fillRect(0, h * 0.32, w, h * 0.36);
      g.fillStyle = "#d9a441";
      g.fillRect(0, h * 0.3, w, 6);
      g.fillRect(0, h * 0.68 - 6, w, 6);
      g.font = `700 46px ${DISPLAY}`;
      g.textAlign = "center";
      g.textBaseline = "middle";
      g.fillStyle = "#f4d58a";
      g.fillText("ClassicCinema", w / 2, h / 2 + 2);
    });
    bucketLabel = canvasTexture(512, 256, (g, w, h) => {
      for (let i = 0; i < 16; i++) {
        g.fillStyle = i % 2 ? "#f6f1e7" : "#b3162b";
        g.fillRect((i * w) / 16, 0, w / 16 + 1, h);
      }
      g.fillStyle = "#5c1020";
      g.fillRect(0, h * 0.62, w, h * 0.22);
      g.fillStyle = "#d9a441";
      g.fillRect(0, h * 0.62, w, 5);
      g.fillRect(0, h * 0.84 - 5, w, 5);
      g.font = `700 40px ${DISPLAY}`;
      g.textAlign = "center";
      g.textBaseline = "middle";
      g.fillStyle = "#f4d58a";
      g.fillText("ClassicCinema  ·  ClassicCinema", w / 2, h * 0.73 + 2);
    });
  }
  return { cupLabel, bucketLabel };
}

function paperBoat(w = 0.2, d = 0.11) {
  const g = new THREE.Group();
  const base = box(w, 0.012, d, materials().paper, 0.004);
  base.position.y = 0.006;
  g.add(base);
  const sideMat = new THREE.MeshStandardMaterial({ color: 0xb3162b, roughness: 0.7 });
  for (const [x, z, sw, sd] of [[0, d / 2, w, 0.006], [0, -d / 2, w, 0.006], [w / 2, 0, 0.006, d], [-w / 2, 0, 0.006, d]]) {
    g.add(at(box(sw, 0.035, sd, sideMat, 0.002), x, 0.02, z));
  }
  return g;
}

function makePopcorn(code) {
  const { bucketLabel } = labels();
  const g = new THREE.Group();
  const sideMat = new THREE.MeshStandardMaterial({ map: bucketLabel, roughness: 0.65, side: THREE.DoubleSide });
  const bucket = cyl(0.078, 0.056, 0.2, sideMat, 32, true);
  bucket.position.y = 0.1;
  g.add(bucket);
  g.add(at(cyl(0.056, 0.056, 0.006, materials().white, 24), 0, 0.003, 0));
  g.add(at(new THREE.Mesh(new THREE.TorusGeometry(0.078, 0.004, 6, 32), materials().gold), 0, 0.2, 0)).children[2].rotation.x = Math.PI / 2;
  // the popcorn: small lumps in a dome above the rim, shown little by little while it is filled
  const n = 90;
  const kernel = new THREE.IcosahedronGeometry(0.0125, 0);
  const mat = new THREE.MeshStandardMaterial({ color: flavourColor(code), roughness: 0.85 });
  const pop = new THREE.InstancedMesh(kernel, mat, n);
  pop.castShadow = true;
  const r = seeded(code.length * 31 + 7);
  const m = new THREE.Matrix4();
  const q = new THREE.Quaternion();
  const s = new THREE.Vector3();
  for (let i = 0; i < n; i++) {
    const k = i / n;
    const y = 0.12 + k * 0.13;
    const maxR = y < 0.2 ? 0.05 + (y - 0.12) * 0.32 : Math.max(0.01, 0.076 * Math.sqrt(Math.max(0, 1 - Math.pow((y - 0.2) / 0.075, 2))));
    const a = r() * Math.PI * 2;
    const rr = Math.sqrt(r()) * maxR;
    q.setFromEuler(new THREE.Euler(r() * 3, r() * 3, r() * 3));
    const sc = 0.8 + r() * 0.7;
    s.set(sc, sc * (0.8 + r() * 0.3), sc);
    m.compose(new THREE.Vector3(Math.cos(a) * rr, y, Math.sin(a) * rr), q, s);
    pop.setMatrixAt(i, m);
  }
  pop.count = n;
  g.add(pop);
  g.userData.fill = (t) => { pop.count = Math.round(n * clamp(t, 0, 1)); };
  g.userData.height = 0.27;
  return g;
}

function makeCup(code) {
  const { cupLabel } = labels();
  const M = materials();
  const g = new THREE.Group();
  if (code.includes("water")) {
    const bottle = cyl(0.03, 0.03, 0.17, new THREE.MeshStandardMaterial({ color: 0x9fd2ff, roughness: 0.08, transparent: true, opacity: 0.55 }), 20);
    bottle.position.y = 0.085;
    g.add(bottle);
    g.add(at(cyl(0.031, 0.031, 0.05, new THREE.MeshStandardMaterial({ color: 0x2b7bd6, roughness: 0.5 }), 20), 0, 0.09, 0));
    g.add(at(cyl(0.018, 0.03, 0.03, bottle.material, 20), 0, 0.185, 0));
    g.add(at(cyl(0.012, 0.012, 0.016, new THREE.MeshStandardMaterial({ color: 0x1d4fa3 }), 14), 0, 0.207, 0));
    g.userData.fill = () => {};
    g.userData.height = 0.22;
    g.userData.bottle = true;
    return g;
  }
  const body = cyl(0.052, 0.04, 0.165, new THREE.MeshStandardMaterial({ map: cupLabel, roughness: 0.55 }), 32);
  body.position.y = 0.0825;
  g.add(body);
  const colors = drinkColor(code);
  const slush = code.includes("slush") || code.includes("smoothie") || code.includes("cooler");
  const lid = new THREE.Group();
  lid.position.y = 0.165;
  if (slush) {
    const dome = new THREE.Mesh(new THREE.SphereGeometry(0.053, 24, 12, 0, Math.PI * 2, 0, Math.PI / 2), M.glass);
    lid.add(dome);
    colors.forEach((c, i) => {
      const scoop = new THREE.Mesh(new THREE.SphereGeometry(0.046 - i * 0.004, 20, 10, 0, Math.PI * 2, 0, Math.PI / 2),
        new THREE.MeshStandardMaterial({ color: c, roughness: 0.35 }));
      scoop.position.y = i * 0.012 - 0.004;
      scoop.scale.y = 0.75 - i * 0.12;
      lid.add(scoop);
    });
  } else {
    lid.add(at(cyl(0.055, 0.055, 0.01, new THREE.MeshStandardMaterial({ color: 0xf8f5ef, roughness: 0.4 }), 32), 0, 0.004, 0));
  }
  const straw = cyl(0.0045, 0.0045, 0.14, new THREE.MeshStandardMaterial({ color: colors[0], roughness: 0.4 }), 10);
  straw.position.set(0.012, slush ? 0.085 : 0.06, 0);
  straw.rotation.z = -0.12;
  lid.add(straw);
  g.add(lid);
  g.userData.fill = (t) => {
    lid.visible = t >= 0.98;
  };
  g.userData.height = 0.25;
  g.userData.liquid = colors[0];
  return g;
}

function makeSnack(code) {
  const M = materials();
  const g = new THREE.Group();
  if (code.includes("nacho")) {
    g.add(paperBoat(0.21, 0.13));
    const chip = new THREE.CircleGeometry(0.03, 3);
    const chipMat = new THREE.MeshStandardMaterial({ color: 0xf1c04b, roughness: 0.75, side: THREE.DoubleSide });
    const r = seeded(code.length + 3);
    for (let i = 0; i < 22; i++) {
      const c = new THREE.Mesh(chip, chipMat);
      c.position.set((r() - 0.5) * 0.16, 0.02 + r() * 0.03, (r() - 0.5) * 0.09);
      c.rotation.set(-Math.PI / 2 + (r() - 0.5) * 1.2, r() * 3, (r() - 0.5) * 0.8);
      c.castShadow = true;
      g.add(c);
    }
    g.add(at(cyl(0.025, 0.022, 0.03, M.paper, 16), 0.07, 0.027, 0.02));
    g.add(at(cyl(0.022, 0.022, 0.004, new THREE.MeshStandardMaterial({ color: 0xf2a91a, roughness: 0.3 }), 16), 0.07, 0.04, 0.02));
    if (code.includes("jalape")) {
      const pep = new THREE.MeshStandardMaterial({ color: 0x3f9a2c, roughness: 0.5 });
      for (let i = 0; i < 7; i++) g.add(at(new THREE.Mesh(new THREE.TorusGeometry(0.008, 0.003, 6, 12), pep), (r() - 0.5) * 0.12, 0.055, (r() - 0.5) * 0.07));
    }
    g.userData.height = 0.07;
  } else if (code.includes("hot dog")) {
    g.add(paperBoat(0.2, 0.08));
    const bun = new THREE.Mesh(new THREE.CapsuleGeometry(0.03, 0.12, 6, 14), new THREE.MeshStandardMaterial({ color: 0xd39a55, roughness: 0.8 }));
    bun.rotation.z = Math.PI / 2;
    bun.scale.set(1, 1, 0.75);
    bun.position.y = 0.035;
    bun.castShadow = true;
    g.add(bun);
    const sausage = new THREE.Mesh(new THREE.CapsuleGeometry(0.016, 0.15, 6, 12), new THREE.MeshStandardMaterial({ color: 0x8a2f1c, roughness: 0.45 }));
    sausage.rotation.z = Math.PI / 2;
    sausage.position.y = 0.058;
    g.add(sausage);
    const pts = [];
    for (let i = 0; i <= 24; i++) pts.push(new THREE.Vector3(-0.075 + (i / 24) * 0.15, 0.075, Math.sin(i * 1.3) * 0.01));
    g.add(new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 48, 0.0035, 6), new THREE.MeshStandardMaterial({ color: 0xf1c21b, roughness: 0.35 })));
    if (code.includes("loaded")) {
      const cheese = box(0.15, 0.004, 0.03, new THREE.MeshStandardMaterial({ color: 0xf5a623, roughness: 0.3 }), 0.002);
      cheese.position.y = 0.071;
      g.add(cheese);
    }
    g.userData.height = 0.09;
  } else if (code.includes("fries")) {
    const carton = cyl(0.05, 0.036, 0.1, new THREE.MeshStandardMaterial({ color: 0xb3162b, roughness: 0.6 }), 4);
    carton.rotation.y = Math.PI / 4;
    carton.position.y = 0.05;
    g.add(carton);
    const fry = new THREE.BoxGeometry(0.008, 0.09, 0.008);
    const fryMat = new THREE.MeshStandardMaterial({ color: 0xf3c34f, roughness: 0.7 });
    const r = seeded(5);
    for (let i = 0; i < 26; i++) {
      const f = new THREE.Mesh(fry, fryMat);
      f.position.set((r() - 0.5) * 0.06, 0.1 + r() * 0.03, (r() - 0.5) * 0.06);
      f.rotation.set((r() - 0.5) * 0.4, 0, (r() - 0.5) * 0.4);
      f.castShadow = true;
      g.add(f);
    }
    g.userData.height = 0.16;
  } else if (code.includes("nugget")) {
    g.add(at(box(0.15, 0.05, 0.1, new THREE.MeshStandardMaterial({ color: 0xf6f1e7, roughness: 0.8 }), 0.006), 0, 0.025, 0));
    const lid = box(0.15, 0.004, 0.1, new THREE.MeshStandardMaterial({ color: 0xb3162b, roughness: 0.7 }), 0.002);
    lid.position.set(0, 0.07, -0.07);
    lid.rotation.x = -1.2;
    g.add(lid);
    const nugMat = new THREE.MeshStandardMaterial({ color: 0xc98a36, roughness: 0.9 });
    const r = seeded(9);
    for (let i = 0; i < 8; i++) {
      const n = new THREE.Mesh(new THREE.DodecahedronGeometry(0.017, 0), nugMat);
      n.scale.set(1.2, 0.7, 1);
      n.position.set(-0.05 + (i % 4) * 0.033, 0.055, i < 4 ? -0.02 : 0.02);
      n.rotation.y = r() * 3;
      g.add(n);
    }
    g.userData.height = 0.08;
  } else {
    g.add(at(cyl(0.07, 0.07, 0.004, M.paper, 24), 0, 0.002, 0));
    const pretzel = new THREE.Mesh(new THREE.TorusKnotGeometry(0.038, 0.011, 64, 8, 2, 3), new THREE.MeshStandardMaterial({ color: 0x9c5a1f, roughness: 0.55 }));
    pretzel.rotation.x = Math.PI / 2;
    pretzel.scale.set(1, 1, 0.45);
    pretzel.position.y = 0.022;
    pretzel.castShadow = true;
    g.add(pretzel);
    g.userData.height = 0.05;
  }
  g.userData.fill = () => {};
  return g;
}

function makeSweet(code) {
  const M = materials();
  const g = new THREE.Group();
  const r = seeded(code.length * 13 + 1);
  if (code.includes("sundae") || code.includes("sorbet")) {
    g.add(at(cyl(0.045, 0.032, 0.06, M.paper, 24), 0, 0.03, 0));
    const scoop = new THREE.Mesh(new THREE.SphereGeometry(0.042, 20, 14), new THREE.MeshStandardMaterial({ color: code.includes("sorbet") ? 0xe0436b : 0xf7efe0, roughness: 0.65 }));
    scoop.position.y = 0.075;
    scoop.scale.y = 0.85;
    scoop.castShadow = true;
    g.add(scoop);
    if (code.includes("sundae")) {
      const sauce = new THREE.Mesh(new THREE.SphereGeometry(0.0435, 20, 8, 0, Math.PI * 2, 0, 1.0), new THREE.MeshStandardMaterial({ color: 0x3b1c0e, roughness: 0.25 }));
      sauce.position.y = 0.075;
      sauce.scale.y = 0.85;
      g.add(sauce);
      const wafer = box(0.012, 0.07, 0.03, new THREE.MeshStandardMaterial({ color: 0xd9a75a, roughness: 0.8 }), 0.003);
      wafer.position.set(0.018, 0.12, 0);
      wafer.rotation.z = -0.3;
      g.add(wafer);
    }
    g.userData.height = 0.14;
  } else if (code.includes("churro")) {
    g.add(at(cyl(0.04, 0.03, 0.08, new THREE.MeshStandardMaterial({ color: 0xb3162b, roughness: 0.6 }), 20), 0, 0.04, 0));
    const stick = new THREE.CylinderGeometry(0.009, 0.009, 0.16, 8);
    const churroMat = new THREE.MeshStandardMaterial({ color: 0xc7862f, roughness: 0.8 });
    for (let i = 0; i < 4; i++) {
      const c = new THREE.Mesh(stick, churroMat);
      c.position.set(Math.cos(i * 1.6) * 0.016, 0.11, Math.sin(i * 1.6) * 0.016);
      c.rotation.set((r() - 0.5) * 0.3, 0, (r() - 0.5) * 0.3);
      c.castShadow = true;
      g.add(c);
    }
    g.add(at(cyl(0.022, 0.02, 0.028, new THREE.MeshStandardMaterial({ color: 0x3b1c0e, roughness: 0.3 }), 16), 0.065, 0.014, 0.01));
    g.userData.height = 0.19;
  } else if (code.includes("gumm") || code.includes("m&m")) {
    // a see-through bag with colourful candies
    const bag = box(0.11, 0.15, 0.035, new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.1, transparent: true, opacity: 0.35 }), 0.012);
    bag.position.y = 0.075;
    g.add(bag);
    g.add(at(box(0.11, 0.025, 0.036, new THREE.MeshStandardMaterial({ color: code.includes("gumm") ? 0xe23c6b : 0x4a2a8a, roughness: 0.5 }), 0.004), 0, 0.14, 0));
    const candy = code.includes("gumm") ? new THREE.CapsuleGeometry(0.007, 0.006, 3, 6) : new THREE.SphereGeometry(0.008, 8, 6);
    const colors = [0xe23c3c, 0xf5c21b, 0x2fb34a, 0x2a74e0, 0xff7a1c, 0x8a3fd1];
    for (let i = 0; i < 26; i++) {
      const c = new THREE.Mesh(candy, new THREE.MeshStandardMaterial({ color: colors[i % colors.length], roughness: 0.35 }));
      c.position.set((r() - 0.5) * 0.085, 0.015 + r() * 0.1, (r() - 0.5) * 0.02);
      if (code.includes("m&m")) c.scale.y = 0.55;
      g.add(c);
    }
    g.userData.height = 0.16;
  } else {
    // a chocolate bar in a plain ClassicCinema wrapper (no real brand on it)
    const colors = code.includes("kit") ? 0xb3162b : 0x6b3a1e;
    const bar = box(0.15, 0.022, 0.05, new THREE.MeshStandardMaterial({ color: colors, roughness: 0.4, metalness: 0.15 }), 0.008);
    bar.position.y = 0.011;
    g.add(bar);
    const band = box(0.06, 0.023, 0.051, M.gold, 0.006);
    band.position.y = 0.011;
    g.add(band);
    g.userData.height = 0.03;
  }
  g.userData.fill = () => {};
  return g;
}

function makeProduct(category, code, size = "") {
  let g;
  if (category === "popcorn") g = makePopcorn(code);
  else if (category === "drinks") g = makeCup(code);
  else if (category === "snacks") g = makeSnack(code);
  else g = makeSweet(code);
  const s = SIZE_SCALE[size] || 1;
  g.scale.setScalar(s);
  g.userData.height = (g.userData.height || 0.1) * s;
  g.traverse((o) => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
  return g;
}

// ------------------------------------------------------------------ Adel, the cashier (an original character)
const POSE_REST = {
  lean: 0.02, twist: 0, headYaw: 0, headPitch: 0.04, headRoll: 0,
  lShX: 0.06, lShZ: 0.12, lEl: -0.22, rShX: 0.06, rShZ: -0.12, rEl: -0.22,
  lLeg: 0, rLeg: 0, lKnee: 0, rKnee: 0,
};
const POSE_CARRY = { lShX: -0.95, lShZ: -0.24, lEl: -0.72, rShX: -0.95, rShZ: 0.24, rEl: -0.72 };
const POSE_PLACE = { lean: 0.38, headPitch: 0.3, lShX: -1.12, lShZ: -0.18, lEl: -0.32, rShX: -1.12, rShZ: 0.18, rEl: -0.32 };
const POSE_REACH = { rShX: -1.28, rShZ: 0.05, rEl: -0.25, lean: 0.12, headPitch: 0.12 };
const POSE_REACH_LOW = { rShX: -0.95, rShZ: 0.05, rEl: -0.15, lean: 0.3, headPitch: 0.35 };

class Cashier {
  constructor(tweens, name, { skipBuild = false } = {}) {
    this.tweens = tweens;
    this.root = new THREE.Group();
    this.pose = { ...POSE_REST };
    this.walkPhase = 0;
    this.walking = 0;          // 0..1 blend of the walk cycle
    this.carrying = false;
    this.talk = 0;             // > 0 while he speaks (ms)
    this.blinkIn = 2000;
    this.lookTarget = null;    // a world point the head turns to (or null)
    if (!skipBuild) this.build(name);
  }

  // lets go of a product: it stays where it is in the room
  release(product, scene) { scene.attach(product); }

  // a facial expression (the simple cashier has no face controls)
  expression() {}

  build(name) {
    const skin = new THREE.MeshStandardMaterial({ color: 0x8a5a3c, roughness: 0.62 });
    const skinDark = new THREE.MeshStandardMaterial({ color: 0x6e4530, roughness: 0.7 });
    const hair = new THREE.MeshStandardMaterial({ color: 0x17110e, roughness: 0.85 });
    const shirt = new THREE.MeshStandardMaterial({ color: 0x6a1424, roughness: 0.62 });
    const trim = new THREE.MeshStandardMaterial({ color: GOLD, roughness: 0.35, metalness: 0.7 });
    const apron = new THREE.MeshStandardMaterial({ color: 0x141214, roughness: 0.75 });
    const trousers = new THREE.MeshStandardMaterial({ color: 0x1c1c21, roughness: 0.8 });
    const shoe = new THREE.MeshStandardMaterial({ color: 0x0b0b0c, roughness: 0.35, metalness: 0.2 });
    const add = (parent, mesh, x = 0, y = 0, z = 0) => {
      mesh.position.set(x, y, z);
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      parent.add(mesh);
      return mesh;
    };

    const hips = new THREE.Group();
    hips.position.y = 0.95;
    this.root.add(hips);
    this.hips = hips;
    add(hips, new THREE.Mesh(new RoundedBoxGeometry(0.34, 0.16, 0.2, 3, 0.06), trousers), 0, 0.02, 0);

    // legs: hip -> knee -> foot
    const leg = (side) => {
      const hip = new THREE.Group();
      hip.position.set(side * 0.095, 0, 0);
      hips.add(hip);
      add(hip, new THREE.Mesh(new THREE.CapsuleGeometry(0.068, 0.32, 6, 14), trousers), 0, -0.22, 0);
      const knee = new THREE.Group();
      knee.position.y = -0.45;
      hip.add(knee);
      add(knee, new THREE.Mesh(new THREE.CapsuleGeometry(0.058, 0.33, 6, 14), trousers), 0, -0.22, 0);
      const foot = add(knee, new THREE.Mesh(new RoundedBoxGeometry(0.1, 0.07, 0.25, 3, 0.03), shoe), 0, -0.455, 0.045);
      foot.scale.y = 0.95;
      return { hip, knee };
    };
    this.legL = leg(1);
    this.legR = leg(-1);

    // body: spine -> chest -> shoulders, neck -> head
    const spine = new THREE.Group();
    spine.position.y = 0.06;
    hips.add(spine);
    this.spine = spine;
    const torso = add(spine, new THREE.Mesh(new THREE.CylinderGeometry(0.17, 0.15, 0.5, 24), shirt), 0, 0.26, 0);
    torso.scale.set(1.05, 1, 0.62);
    const chest = add(spine, new THREE.Mesh(new THREE.SphereGeometry(0.2, 24, 16), shirt), 0, 0.47, 0);
    chest.scale.set(1.1, 0.42, 0.6);
    // the apron (black, waist down) and the gold trims of the ClassicCinema uniform
    const apronMesh = add(spine, new THREE.Mesh(new RoundedBoxGeometry(0.34, 0.5, 0.02, 2, 0.008), apron), 0, -0.07, 0.1);
    apronMesh.rotation.x = -0.04;
    add(spine, new THREE.Mesh(new RoundedBoxGeometry(0.34, 0.022, 0.02, 2, 0.008), trim), 0, 0.17, 0.1);
    add(spine, new THREE.Mesh(new RoundedBoxGeometry(0.008, 0.06, 0.008, 2, 0.003), trim), 0.07, 0.33, 0.104);   // a pen in the pocket
    const collar = add(spine, new THREE.Mesh(new THREE.TorusGeometry(0.062, 0.014, 8, 24), trim), 0, 0.545, 0.0);
    collar.rotation.x = Math.PI / 2;
    // the name badge
    const badgeTex = canvasTexture(256, 96, (g, w, h) => {
      g.fillStyle = "#d9a441";
      g.fillRect(0, 0, w, h);
      g.fillStyle = "#2a0710";
      g.font = `700 52px ${FONT}`;
      g.textAlign = "center";
      g.textBaseline = "middle";
      g.fillText(name, w / 2, h / 2 + 3);
    });
    add(spine, new THREE.Mesh(new THREE.PlaneGeometry(0.08, 0.03), new THREE.MeshStandardMaterial({ map: badgeTex, roughness: 0.3, metalness: 0.4 })), -0.075, 0.37, 0.108);

    const arm = (side) => {
      const shoulder = new THREE.Group();
      shoulder.position.set(side * 0.205, 0.47, 0);
      spine.add(shoulder);
      add(shoulder, new THREE.Mesh(new THREE.SphereGeometry(0.056, 16, 12), shirt), 0, -0.01, 0);
      add(shoulder, new THREE.Mesh(new THREE.CapsuleGeometry(0.046, 0.15, 6, 12), shirt), 0, -0.12, 0);
      add(shoulder, new THREE.Mesh(new THREE.TorusGeometry(0.046, 0.007, 6, 18), trim), 0, -0.19, 0).rotation.x = Math.PI / 2;
      const elbow = new THREE.Group();
      elbow.position.y = -0.27;
      shoulder.add(elbow);
      add(elbow, new THREE.Mesh(new THREE.CapsuleGeometry(0.036, 0.19, 6, 12), skin), 0, -0.12, 0);
      const hand = new THREE.Group();
      hand.position.y = -0.27;
      elbow.add(hand);
      const palm = add(hand, new THREE.Mesh(new RoundedBoxGeometry(0.052, 0.085, 0.03, 3, 0.014), skin), 0, -0.025, 0.004);
      palm.rotation.x = 0.1;
      add(hand, new THREE.Mesh(new THREE.CapsuleGeometry(0.012, 0.03, 4, 8), skin), side * -0.035, -0.02, 0.018).rotation.z = side * 0.5;
      const anchor = new THREE.Group();
      anchor.position.set(0, -0.07, 0.03);
      hand.add(anchor);
      return { shoulder, elbow, hand, anchor };
    };
    this.armL = arm(1);
    this.armR = arm(-1);

    const neck = new THREE.Group();
    neck.position.y = 0.57;
    spine.add(neck);
    add(neck, new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.058, 0.09, 16), skin), 0, 0.03, 0);
    const head = new THREE.Group();
    head.position.y = 0.075;
    neck.add(head);
    this.head = head;
    const skull = add(head, new THREE.Mesh(new THREE.SphereGeometry(0.105, 32, 24), skin), 0, 0.105, 0);
    skull.scale.set(0.92, 1.12, 1.0);
    add(head, new THREE.Mesh(new THREE.SphereGeometry(0.085, 24, 16), skin), 0, 0.045, 0.02).scale.set(0.95, 0.85, 0.95);  // jaw
    // hair: short and neat, and a trimmed beard
    const hairCap = add(head, new THREE.Mesh(new THREE.SphereGeometry(0.106, 32, 16, 0, Math.PI * 2, 0, 1.2), hair), 0, 0.118, -0.008);
    hairCap.scale.set(0.97, 1.08, 1.03);
    hairCap.rotation.x = -0.55;
    const beard = add(head, new THREE.Mesh(new THREE.SphereGeometry(0.089, 28, 16, Math.PI * 0.12, Math.PI * 0.76, Math.PI * 0.42, Math.PI * 0.4), hair), 0, 0.06, 0.004);
    beard.scale.set(0.98, 1.05, 1.05);
    beard.rotation.y = Math.PI;
    beard.rotation.y = 0;
    const mustache = add(head, new THREE.Mesh(new RoundedBoxGeometry(0.05, 0.011, 0.012, 2, 0.005), hair), 0, 0.058, 0.086);
    mustache.rotation.x = 0.1;
    add(head, new THREE.Mesh(new THREE.SphereGeometry(0.024, 12, 10), skinDark), 0.098, 0.1, 0.0).scale.set(0.5, 1, 0.8);   // ears
    add(head, new THREE.Mesh(new THREE.SphereGeometry(0.024, 12, 10), skinDark), -0.098, 0.1, 0.0).scale.set(0.5, 1, 0.8);
    const nose = add(head, new THREE.Mesh(new THREE.SphereGeometry(0.018, 14, 10), skin), 0, 0.085, 0.1);
    nose.scale.set(0.9, 1.1, 1.0);
    // eyes (with lids that blink) and eyebrows
    const white = new THREE.MeshStandardMaterial({ color: 0xf2ece4, roughness: 0.25 });
    const iris = new THREE.MeshStandardMaterial({ color: 0x2b1a10, roughness: 0.15 });
    this.lids = [];
    this.eyes = [];
    for (const side of [1, -1]) {
      const eye = new THREE.Group();
      eye.position.set(side * 0.036, 0.118, 0.085);
      head.add(eye);
      eye.add(new THREE.Mesh(new THREE.SphereGeometry(0.0145, 14, 10), white));
      const pupil = new THREE.Mesh(new THREE.SphereGeometry(0.0078, 12, 8), iris);
      pupil.position.z = 0.009;
      eye.add(pupil);
      this.eyes.push(pupil);
      const lid = new THREE.Mesh(new THREE.SphereGeometry(0.0158, 14, 10, 0, Math.PI * 2, 0, Math.PI / 2), skin);
      lid.position.set(0, 0.0, 0.001);
      lid.rotation.x = -1.35;
      eye.add(lid);
      this.lids.push(lid);
      const brow = add(head, new THREE.Mesh(new RoundedBoxGeometry(0.038, 0.008, 0.01, 2, 0.003), hair), side * 0.037, 0.142, 0.092);
      brow.rotation.z = side * -0.12;
    }
    const mouth = add(head, new THREE.Mesh(new RoundedBoxGeometry(0.036, 0.009, 0.01, 2, 0.004), new THREE.MeshStandardMaterial({ color: 0x3a1512, roughness: 0.5 })), 0, 0.042, 0.088);
    this.mouth = mouth;
    this.carryAnchor = new THREE.Group();
    this.carryAnchor.position.set(0, 0.25, 0.42);
    spine.add(this.carryAnchor);
  }

  // ---- pose helpers
  poseTo(target, ms = 450, easing = ease.inOut) {
    const from = { ...this.pose };
    const to = { ...this.pose, ...target };
    return this.tweens.add(ms, (k) => {
      for (const key of Object.keys(to)) this.pose[key] = lerp(from[key], to[key], k);
    }, easing);
  }

  rest(extra = {}, ms = 500) {
    const base = this.carrying ? { ...POSE_REST, ...POSE_CARRY } : POSE_REST;
    return this.poseTo({ ...base, ...extra }, ms);
  }

  async turnTo(yaw, ms = null) {
    const from = this.root.rotation.y;
    const to = angleTo(from, yaw);
    const time = ms ?? 220 + Math.abs(to - from) * 260;
    this.stepping = true;
    await this.tweens.add(time, (k) => { this.root.rotation.y = lerp(from, to, k); });
    this.stepping = false;
    this.root.rotation.y = to;
  }

  async walkTo(x, z, speed = 1.25) {
    const from = this.root.position.clone();
    const dx = x - from.x;
    const dz = z - from.z;
    const dist = Math.hypot(dx, dz);
    if (dist < 0.02) return;
    await this.turnTo(Math.atan2(dx, dz));
    const blend = this.tweens.add(260, (k) => { this.walking = k; });
    const time = (dist / speed) * 1000;
    await this.tweens.add(time, (k) => {
      this.root.position.set(lerp(from.x, x, k), 0, lerp(from.z, z, k));
    }, (t) => (t < 0.12 ? (t * t) / 0.24 : t > 0.88 ? 1 - ((1 - t) * (1 - t)) / 0.24 : t - 0.06) / 0.88);
    await blend;
    await this.tweens.add(260, (k) => { this.walking = 1 - k; });
  }

  async nod() {
    const p = this.pose.headPitch;
    await this.tweens.add(220, (k) => { this.pose.headPitch = p + 0.22 * k; });
    await this.tweens.add(260, (k) => { this.pose.headPitch = p + 0.22 * (1 - k); });
  }

  async gesture() {
    // a small open-hand "of course" gesture with the right hand while nodding
    const keep = { rShX: this.pose.rShX, rShZ: this.pose.rShZ, rEl: this.pose.rEl };
    await Promise.all([this.poseTo({ rShX: -0.55, rShZ: 0.12, rEl: -1.15 }, 320), this.nod()]);
    await this.poseTo(keep, 380);
  }

  speak(ms) { this.talk = Math.max(this.talk, ms); }

  get busyHands() { return false; }

  holdIn(product, anchor, ms = 380) {
    anchor.attach(product);
    const p = product.position.clone();
    const q = product.quaternion.clone();
    const id = new THREE.Quaternion();
    return this.tweens.add(ms, (k) => {
      product.position.lerpVectors(p, new THREE.Vector3(0, 0, 0), k);
      product.quaternion.slerpQuaternions(q, id, k);
    });
  }

  update(dt, time) {
    const P = this.pose;
    // walk cycle: legs, knees and a little bob; the arms swing unless they carry something
    if (this.walking > 0.001 || this.stepping) this.walkPhase += dt * 0.0105;
    const w = this.stepping ? Math.max(this.walking, 0.35) : this.walking;
    const sw = Math.sin(this.walkPhase);
    const legL = P.lLeg + sw * 0.42 * w;
    const legR = P.rLeg - sw * 0.42 * w;
    const kneeL = P.lKnee + Math.max(0, Math.sin(this.walkPhase - 1.2)) * 0.65 * w;
    const kneeR = P.rKnee + Math.max(0, Math.sin(this.walkPhase + Math.PI - 1.2)) * 0.65 * w;
    const armSwing = this.carrying ? 0 : sw * 0.32 * w;
    this.legL.hip.rotation.x = -legL;
    this.legR.hip.rotation.x = -legR;
    this.legL.knee.rotation.x = kneeL;
    this.legR.knee.rotation.x = kneeR;
    this.hips.position.y = 0.95 - Math.abs(Math.cos(this.walkPhase)) * 0.022 * w;
    this.hips.rotation.y = sw * 0.06 * w;

    // breathing and a slow idle sway
    const breath = Math.sin(time * 0.0016);
    this.spine.rotation.x = P.lean + breath * 0.012;
    this.spine.rotation.y = P.twist + Math.sin(time * 0.0004) * 0.02 - sw * 0.05 * w;
    this.spine.scale.set(1 + breath * 0.006, 1, 1 + breath * 0.01);

    this.armL.shoulder.rotation.set(P.lShX + armSwing, 0, P.lShZ);
    this.armR.shoulder.rotation.set(P.rShX - armSwing, 0, P.rShZ);
    this.armL.elbow.rotation.x = P.lEl - (this.carrying ? 0 : Math.max(0, -sw) * 0.25 * w);
    this.armR.elbow.rotation.x = P.rEl - (this.carrying ? 0 : Math.max(0, sw) * 0.25 * w);

    // the head: the pose, plus looking at a point (the customer, a product...) and small natural movements
    let yaw = P.headYaw + Math.sin(time * 0.00071) * 0.035;
    let pitch = P.headPitch + Math.sin(time * 0.0011) * 0.02;
    if (this.lookTarget) {
      const headPos = new THREE.Vector3();
      this.head.getWorldPosition(headPos);
      const d = this.lookTarget.clone().sub(headPos);
      const facing = this.root.rotation.y + this.spine.rotation.y;
      const want = Math.atan2(d.x, d.z) - facing;
      yaw += clamp(angleTo(0, want), -0.9, 0.9) * 0.85;
      pitch += clamp(-Math.atan2(d.y, Math.hypot(d.x, d.z)), -0.5, 0.5) * 0.6 - P.lean * 0.6;
    }
    this.head.rotation.set(pitch, yaw, P.headRoll + Math.sin(time * 0.0009) * 0.015);

    // eyes look a little toward the target, blink every few seconds
    this.blinkIn -= dt;
    let lid = -1.35;
    if (this.blinkIn < 0) {
      const t = -this.blinkIn / 160;
      lid = lerp(-1.35, 0.05, t < 0.5 ? t * 2 : 2 - t * 2);
      if (t >= 1) this.blinkIn = 1800 + Math.random() * 3200;
    }
    this.lids.forEach((l) => { l.rotation.x = lid; });

    // speaking: the mouth opens and closes
    if (this.talk > 0) {
      this.talk -= dt;
      const open = Math.max(0, Math.sin(time * 0.028) * 0.6 + Math.sin(time * 0.017) * 0.4);
      this.mouth.scale.set(1 - open * 0.15, 1 + open * 2.6, 1);
    } else {
      this.mouth.scale.set(1, 1, 1);
    }
  }
}

// ------------------------------------------------------------------ the cashier from the rigged model (cashier.glb)
// The same moves as the simple cashier (the poses above), applied to the bones of the rigged character:
// each limb is aimed at the direction the pose asks for, the spine and the head turn, and the fingers close on
// what he holds. The model has no face shapes: while he talks his head moves with the words instead.
// The rig is a standard humanoid skeleton (Hips, Spine, Spine1, Spine2, Neck, Head, LeftArm, LeftForeArm,
// LeftHand, LeftHandIndex1..., LeftUpLeg, LeftLeg, LeftFoot and the Right... bones), standing with the arms down.
const V_DOWN = new THREE.Vector3(0, -1, 0);
const COUNTER_HANDS = 1.15;      // the lowest his palms go in front of him (the counters are about 1.1 m high)

class RealCashier extends Cashier {
  constructor(tweens, name, gltf) {
    super(tweens, name, { skipBuild: true });
    const model = gltf.scene;
    model.scale.setScalar(0.947);                 // 1.90 m in the file -> about 1.80 m behind the counter
    this.root.add(model);
    this.model = model;
    model.traverse((o) => {
      if (!o.isMesh) return;
      o.castShadow = true;
      o.receiveShadow = true;
      o.frustumCulled = false;                    // skinned: the bounds of the rest pose are not where he is
    });
    this.bones = {};
    model.traverse((o) => { if (o.isBone) this.bones[o.name] = o; });
    const b = (n) => this.bones[n] || this.bones[`mixamorig${n}`] || this.bones[`mixamorig:${n}`];
    this.rig = {
      root: b("Hips"), sp1: b("Spine"), sp2: b("Spine1"), sp3: b("Spine2"), neck: b("Neck"), head: b("Head"),
      armL: b("LeftArm"), foreL: b("LeftForeArm"), handL: b("LeftHand"),
      armR: b("RightArm"), foreR: b("RightForeArm"), handR: b("RightHand"),
      thighL: b("LeftUpLeg"), legL: b("LeftLeg"), footL: b("LeftFoot"),
      thighR: b("RightUpLeg"), legR: b("RightLeg"), footR: b("RightFoot"),
    };
    for (const [k, v] of Object.entries(this.rig)) if (!v) throw new Error(`cashier.glb: no bone for ${k}`);
    const sides = { l: "Left", r: "Right" };
    this.fingers = { l: [], r: [] };
    for (const [side, S] of Object.entries(sides)) {
      for (const f of ["Index", "Middle", "Ring", "Pinky"]) for (let i = 1; i <= 3; i++) {
        const bone = b(`${S}Hand${f}${i}`);
        if (bone) this.fingers[side].push(bone);
      }
      this.fingers[side + "Thumb"] = [1, 2, 3].map((i) => b(`${S}HandThumb${i}`)).filter(Boolean);
    }

    // the rest pose: each bone's rotation, and its rotation in the model's space
    this.root.updateMatrixWorld(true);
    const rootInv = new THREE.Quaternion();
    this.restPose = new Map();
    model.traverse((o) => {
      if (!o.isBone) return;
      const world = o.getWorldQuaternion(new THREE.Quaternion());
      this.restPose.set(o, { local: o.quaternion.clone(), model: rootInv.clone().multiply(world) });
    });
    const pos = (bone) => bone.getWorldPosition(new THREE.Vector3());
    const dir = (a, c) => pos(c).sub(pos(a)).normalize();
    const R = this.rig;
    this.restDir = {
      armL: dir(R.armL, R.foreL), armR: dir(R.armR, R.foreR),
      thighL: dir(R.thighL, R.legL), legL: dir(R.legL, R.footL), thighR: dir(R.thighR, R.legR), legR: dir(R.legR, R.footR),
    };
    // the hands, from the finger bones: which way the fingers point, where the palm faces, and the axes the
    // fingers and the thumb turn around to close on what he holds
    this.hands = {};
    for (const [side, S] of Object.entries(sides)) {
      const hand = R[`hand${side.toUpperCase()}`];
      const index = b(`${S}HandIndex1`);
      const middle = b(`${S}HandMiddle1`) || index;
      const pinky = b(`${S}HandPinky1`) || b(`${S}HandRing1`);
      const thumb = this.fingers[side + "Thumb"];
      const along = middle ? dir(hand, middle) : dir(R[`fore${side.toUpperCase()}`], hand);
      const across = index && pinky ? pos(index).sub(pos(pinky)) : new THREE.Vector3(0, 0, 1);
      const palmDir = side === "l" ? along.clone().cross(across) : across.clone().cross(along);
      palmDir.normalize();
      const curlAxis = along.clone().cross(palmDir).normalize();   // a positive turn brings the fingertips to the palm
      let thumbSign = 1;
      if (thumb.length > 1) {
        const t = pos(thumb[1]).sub(pos(thumb[0]));
        thumbSign = Math.sign(along.clone().cross(t).dot(palmDir)) || 1;
      }
      // the palm: between the wrist and the knuckles, a little in front of the skin
      const palmPoint = middle ? pos(hand).lerp(pos(middle), 0.6) : pos(hand);
      palmPoint.add(palmDir.clone().multiplyScalar(0.03));
      const anchor = new THREE.Object3D();
      hand.add(anchor);
      anchor.position.copy(hand.worldToLocal(palmPoint));
      anchor.userData.side = side;
      this.hands[side] = { curlAxis, along, thumbSign, anchor };
    }
    // the arms, for reaching: each pose puts the palms exactly where it puts the simple cashier's palms (the poses
    // were made for that body), and this model's arms reach those points by bending the elbow (two-bone IK)
    this.reach = {};
    // his shoulders are lower than the simple cashier's (1.48 m): the points of the poses come down as much
    const clavicles = [b("LeftShoulder"), b("RightShoulder")].filter(Boolean);
    const shoulderY = clavicles.length ? clavicles.reduce((y, c) => y + pos(c).y, 0) / clavicles.length + 0.05 : 1.48;
    this.shoulderDrop = clamp(shoulderY - 1.48, -0.25, 0.1);
    for (const side of ["L", "R"]) {
      const shoulder = pos(R[`arm${side}`]), elbow = pos(R[`fore${side}`]);
      const palm = this.hands[side.toLowerCase()].anchor.getWorldPosition(new THREE.Vector3());
      const parent = R[`arm${side}`].parent;
      this.reach[side] = {
        a: shoulder.distanceTo(elbow), b: elbow.distanceTo(palm), restLower: palm.clone().sub(elbow).normalize(),
        parentRest: this.restPose.get(parent)?.model || new THREE.Quaternion(),
      };
    }
    this.armL = { anchor: this.hands.l.anchor };
    this.armR = { anchor: this.hands.r.anchor };
    this.carryAnchor = { carry: true };
    this.head = R.head;
    this.held = null;           // {product, anchor, blend}
    this.grip = { l: 0, r: 0 };
  }

  get busyHands() { return Boolean(this.held); }

  // ---- bones: a rotation in the model's space, applied around the bone (rest * rest^-1 * d * rest)
  turnBone(bone, q) {
    const r = this.restPose.get(bone);
    const local = r.model.clone().invert().multiply(q).multiply(r.model);
    bone.quaternion.copy(r.local).multiply(local);
  }

  aimLimb(upper, lower, restUpper, restLower, dUpper, dLower) {
    const qUpper = new THREE.Quaternion().setFromUnitVectors(restUpper, dUpper);
    const qLowerTotal = new THREE.Quaternion().setFromUnitVectors(restLower, dLower);
    const qLower = qUpper.clone().invert().multiply(qLowerTotal);
    this.turnBone(upper, qUpper);
    this.turnBone(lower, qLower);
  }

  // ---- holding things: the product follows the palm (or both palms) and stays upright
  holdIn(product, anchor, ms = 380) {
    if (product.parent !== this.root.parent && this.root.parent) this.root.parent.attach(product);
    const from = product.position.clone();
    const q0 = product.quaternion.clone();
    this.held = { product, anchor, k: 0 };
    const held = this.held;
    if (anchor.carry) this.grip.l = this.grip.r = 1;
    else this.grip[anchor.userData.side] = 1;
    held.from = from;
    held.q0 = q0;
    return this.tweens.add(ms, (k) => { held.k = k; });
  }

  release(product, scene) {
    if (this.held && this.held.product === product) this.held = null;
    this.grip.l = this.grip.r = 0;
    if (product.parent !== scene) scene.attach(product);
  }

  holdPoint(anchor) {
    if (anchor.carry) {
      const a = this.armL.anchor.getWorldPosition(new THREE.Vector3());
      const c = this.armR.anchor.getWorldPosition(new THREE.Vector3());
      return a.add(c).multiplyScalar(0.5).add(new THREE.Vector3(0, -0.06, 0));
    }
    return anchor.getWorldPosition(new THREE.Vector3()).add(new THREE.Vector3(0, -0.05, 0));
  }

  update(dt, time) {
    const P = this.pose;
    const R = this.rig;
    // the walk cycle and the idle movements (as for the simple cashier)
    if (this.walking > 0.001 || this.stepping) this.walkPhase += dt * 0.0105;
    const w = this.stepping ? Math.max(this.walking, 0.35) : this.walking;
    const sw = Math.sin(this.walkPhase);
    const legL = P.lLeg + sw * 0.4 * w;
    const legR = P.rLeg - sw * 0.4 * w;
    const kneeL = P.lKnee + Math.max(0, Math.sin(this.walkPhase - 1.2)) * 0.7 * w;
    const kneeR = P.rKnee + Math.max(0, Math.sin(this.walkPhase + Math.PI - 1.2)) * 0.7 * w;
    const holding = Boolean(this.held && this.held.anchor.carry) || this.carrying;
    const armSwing = holding ? 0 : sw * 0.3 * w;
    const breath = Math.sin(time * 0.0016);

    // hips: a little bob and turn while walking
    this.model.position.y = -Math.abs(Math.cos(this.walkPhase)) * 0.022 * w;
    this.turnBone(R.root, new THREE.Quaternion().setFromEuler(new THREE.Euler(0, sw * 0.06 * w, 0)));

    // spine: the lean and twist of the pose, spread over the three spine bones, plus breathing
    const lean = P.lean + breath * 0.01;
    const twist = P.twist + Math.sin(time * 0.0004) * 0.02 - sw * 0.05 * w;
    const sp = new THREE.Quaternion().setFromEuler(new THREE.Euler(lean / 3, twist / 3, 0));
    this.turnBone(R.sp1, sp);
    this.turnBone(R.sp2, sp);
    this.turnBone(R.sp3, sp);

    // arms: aim them where the pose says (same angles as the simple cashier)
    const limb = (shX, shZ, el, from = V_DOWN, fromLower = V_DOWN) => {
      const q = new THREE.Quaternion().setFromEuler(new THREE.Euler(shX, 0, shZ));
      const upper = from.clone().applyQuaternion(q);
      const lower = fromLower.clone().applyQuaternion(q.clone().multiply(new THREE.Quaternion().setFromEuler(new THREE.Euler(el, 0, 0))));
      return [upper, lower];
    };
    const elL = P.lEl - (holding ? 0 : Math.max(0, -sw) * 0.25 * w);
    const elR = P.rEl - (holding ? 0 : Math.max(0, sw) * 0.25 * w);
    this.root.updateMatrixWorld(true);
    const rootQInv = this.root.quaternion.clone().invert();
    const spineQ = new THREE.Quaternion().setFromEuler(new THREE.Euler(lean, twist, 0));
    for (const [side, shX, shZ, el] of [["L", P.lShX + armSwing, P.lShZ, elL], ["R", P.rShX - armSwing, P.rShZ, elR]]) {
      const { a, b, restLower, parentRest } = this.reach[side];
      // the simple cashier's shoulder, elbow and palm for this pose (in the cashier's own space)
      const qArm = new THREE.Quaternion().setFromEuler(new THREE.Euler(shX, 0, shZ));
      const qEl = new THREE.Quaternion().setFromEuler(new THREE.Euler(el, 0, 0));
      const sh = new THREE.Vector3(side === "L" ? 0.205 : -0.205, 0.47, 0);
      const elbowS = sh.clone().add(new THREE.Vector3(0, -0.27, 0).applyQuaternion(qArm));
      const palmS = elbowS.clone().add(new THREE.Vector3(0, -0.34, 0.03).applyQuaternion(qArm.clone().multiply(qEl)));
      const toRoot = (v) => v.applyQuaternion(spineQ).add(new THREE.Vector3(0, 1.01 + this.shoulderDrop, 0));
      const target = toRoot(palmS);
      const bendTo = toRoot(elbowS).sub(toRoot(sh.clone()));
      // there is always a counter in front of him: his hands stay above it
      const k = clamp((target.z - 0.35) / 0.15, 0, 1);
      target.y = Math.max(target.y, lerp(target.y, COUNTER_HANDS, k));
      // from this arm's shoulder, in the arm's rest frame (the spine has turned it)
      const shoulder = this.root.worldToLocal(R[`arm${side}`].getWorldPosition(new THREE.Vector3()));
      const parentNow = rootQInv.clone().multiply(R[`arm${side}`].parent.getWorldQuaternion(new THREE.Quaternion()));
      const toRest = parentRest.clone().multiply(parentNow.invert());
      const vPose = target.sub(shoulder).applyQuaternion(toRest);
      // hanging and swinging arms keep his own arm (the pose's angles, his lengths); a raised arm goes to the point
      const [uDir, lDir] = limb(shX, shZ, el);
      const vOwn = uDir.clone().multiplyScalar(a).add(lDir.multiplyScalar(b));
      const s = clamp((-shX - 0.25) / 0.5, 0, 1);
      const v = vOwn.lerp(vPose, s);
      const d = clamp(v.length(), Math.abs(a - b) + 0.01, a + b - 0.01);
      const t = v.normalize();
      const u = uDir.lerp(bendTo.applyQuaternion(toRest).normalize(), s).normalize();
      let pole = u.clone().sub(t.clone().multiplyScalar(u.dot(t)));      // the side the elbow goes (as in the pose)
      if (pole.lengthSq() < 1e-6) pole = new THREE.Vector3(0, 0, -1).sub(t.clone().multiplyScalar(-t.z));
      pole.normalize();
      const angle = Math.acos(clamp((a * a + d * d - b * b) / (2 * a * d), -1, 1));
      const upper = t.clone().multiplyScalar(Math.cos(angle)).add(pole.multiplyScalar(Math.sin(angle)));
      const lower = t.clone().multiplyScalar(d).sub(upper.clone().multiplyScalar(a)).normalize();
      this.aimLimb(R[`arm${side}`], R[`fore${side}`], this.restDir[`arm${side}`], restLower, upper, lower);
    }
    // legs: the swing of the walk, from his own stance (so he keeps the way he stands)
    const [tL, sL] = limb(-legL, 0, kneeL, this.restDir.thighL, this.restDir.legL);
    const [tR, sR] = limb(-legR, 0, kneeR, this.restDir.thighR, this.restDir.legR);
    this.aimLimb(R.thighL, R.legL, this.restDir.thighL, this.restDir.legL, tL, sL);
    this.aimLimb(R.thighR, R.legR, this.restDir.thighR, this.restDir.legR, tR, sR);
    // the feet stay flat: undo the leg's tilt
    for (const [foot, leg] of [[R.footL, legL - kneeL], [R.footR, legR - kneeR]]) {
      this.turnBone(foot, new THREE.Quaternion().setFromEuler(new THREE.Euler(-leg * 0.6, 0, 0)));
    }

    // fingers: relaxed when the hand is empty, closing a little on what it holds (his hands are sculpted already
    // half closed, the fingers in one piece: a small turn keeps their shape)
    for (const side of ["l", "r"]) {
      const target = this.grip[side];
      this[`g_${side}`] = lerp(this[`g_${side}`] || 0, target, Math.min(1, dt / 120));
      const g = this[`g_${side}`];
      const hand = this.hands[side];
      const curl = new THREE.Quaternion().setFromAxisAngle(hand.curlAxis, g * 0.14);
      for (const bone of this.fingers[side]) this.turnBone(bone, curl);
      const thumb = new THREE.Quaternion().setFromAxisAngle(hand.along, hand.thumbSign * g * 0.12);
      for (const bone of this.fingers[side + "Thumb"]) this.turnBone(bone, thumb);
    }

    // the head looks at the target (the customer, a station, the product...)
    let yaw = P.headYaw + Math.sin(time * 0.00071) * 0.035;
    let pitch = P.headPitch + Math.sin(time * 0.0011) * 0.02;
    if (this.lookTarget) {
      this.root.updateMatrixWorld(true);
      const headPos = R.head.getWorldPosition(new THREE.Vector3());
      const d = this.lookTarget.clone().sub(headPos);
      const facing = this.root.rotation.y + twist;
      const want = angleTo(0, Math.atan2(d.x, d.z) - facing);
      const up = -Math.atan2(d.y, Math.hypot(d.x, d.z));
      yaw += clamp(want, -0.9, 0.9) * 0.8;
      pitch += clamp(up, -0.5, 0.5) * 0.6 - lean * 0.6;
    }
    // speaking: small nods and turns of the head that follow the words
    let roll = P.headRoll + Math.sin(time * 0.0009) * 0.015;
    if (this.talk > 0) {
      this.talk -= dt;
      const fade = Math.min(1, this.talk / 300);
      pitch += (Math.sin(time * 0.011) * 0.022 + Math.sin(time * 0.0067) * 0.014) * fade;
      yaw += Math.sin(time * 0.0043) * 0.02 * fade;
      roll += Math.sin(time * 0.0051) * 0.012 * fade;
    }
    this.turnBone(R.neck, new THREE.Quaternion().setFromEuler(new THREE.Euler(pitch * 0.35, yaw * 0.4, roll * 0.4)));
    this.turnBone(R.head, new THREE.Quaternion().setFromEuler(new THREE.Euler(pitch * 0.65, yaw * 0.6, roll * 0.6)));

    // what he holds follows his hands and stays upright
    if (this.held) {
      const h = this.held;
      this.root.updateMatrixWorld(true);
      const point = this.holdPoint(h.anchor);
      const upright = new THREE.Quaternion().setFromEuler(new THREE.Euler(0, this.root.rotation.y, 0));
      h.product.position.lerpVectors(h.from, point, h.k);
      h.product.quaternion.slerpQuaternions(h.q0, upright, h.k);
    }
  }
}

// ------------------------------------------------------------------ the room
const HOME = { x: 0, z: -0.46 };
const TRAY = { y: 1.095, z: 0.33 };
const SLOTS = [];
// the tray fills from the middle out, back row first (the middle is never behind the menu or the order panels)
for (const z of [0.24, 0.44]) for (const x of [0, -0.25, 0.25, -0.5, 0.5]) SLOTS.push(new THREE.Vector3(x, TRAY.y, z));

export class ConcessionCounter {
  constructor(root, data) {
    this.root = root;
    this.data = data;
    this.texts = { ...root.dataset };
    this.name = this.texts.tCashier || "Adel";
    this.lang = (document.documentElement.lang || "en").slice(0, 2);
    this.rtl = document.documentElement.dir === "rtl";
    this.items = new Map();
    for (const cat of data.categories) for (const item of cat.items) this.items.set(item.id, { ...item, category: cat.key });
    this.tray = [];          // [{key, mesh}] in the order they were put on the tray
    this.queue = [];         // items waiting to be prepared: [{key, item, size}]
    this.current = null;     // the item being prepared
    this.batch = 0;          // items prepared since the last "your order is ready"
    this.level = { name: "cats" };
    this.visible = false;
    this.introDone = false;
    this.voice = false;
    this.tweens = new Tweens();
    this.lastTime = performance.now();

    this.host = root.querySelector("[data-host]");
    this.menuEl = root.querySelector("[data-menu]");
    this.subtitleEl = root.querySelector("[data-subtitle]");
    this.statusEl = root.querySelector("[data-status]");
    this.readyEl = root.querySelector("[data-ready]");
    this.loadingEl = root.querySelector("[data-loading]");
    this.skipEl = root.querySelector("[data-skip]");
    this.voiceEl = root.querySelector("[data-voice]");

    this.initThree();
    this.buildRoom();
    this.buildStations();
    this.cashier = new Cashier(this.tweens, this.name);
    this.cashier.root.position.set(HOME.x, 0, HOME.z);
    this.cashier.root.visible = !this.root.dataset.model;   // the stand-in only shows if the model cannot load
    this.scene.add(this.cashier.root);
    this.customerEye = new THREE.Vector3(0, 1.68, 1.95);
    this.cashier.lookTarget = this.customerEye;

    this.modelReady = this.loadModel();

    // the order already in the session goes on the tray at once
    this.reconcile(data.lines || [], { instant: true });
    this.renderMenu();
    this.bindEvents();
  }

  t(key, values = {}) {
    let text = this.texts[key] || "";
    for (const [k, v] of Object.entries(values)) text = text.split(`{${k}}`).join(v);
    return text;
  }

  // ---------------------------------------------------------------- three.js setup
  initThree() {
    const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.75));
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.05;
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.host.appendChild(renderer.domElement);
    this.renderer = renderer;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x0b0607);
    scene.fog = new THREE.Fog(0x0b0607, 7, 16);
    const pmrem = new THREE.PMREMGenerator(renderer);
    scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    scene.environmentIntensity = 0.32;
    this.scene = scene;

    this.camera = new THREE.PerspectiveCamera(50, 16 / 9, 0.05, 40);
    this.camPos = new THREE.Vector3(0, 1.68, 1.95);
    this.camLook = new THREE.Vector3(0, 1.18, -1.2);
    this.camera.position.copy(this.camPos);
    this.camera.lookAt(this.camLook);
    this.mouse = { x: 0, y: 0, sx: 0, sy: 0 };

    this.resize = () => {
      const w = this.host.clientWidth || window.innerWidth;
      const h = this.host.clientHeight || window.innerHeight;
      renderer.setSize(w, h, false);
      this.camera.aspect = w / h;
      this.camera.fov = w / h < 1.2 ? 62 : 50;
      this.camera.updateProjectionMatrix();
    };
    this.resizeObserver = new ResizeObserver(this.resize);
    this.resizeObserver.observe(this.host);
    this.resize();
  }

  // ---------------------------------------------------------------- the room: floor, walls, counter, tray, lights, doors
  buildRoom() {
    const M = materials();
    const s = this.scene;

    const floor = new THREE.Mesh(new THREE.PlaneGeometry(9, 12), new THREE.MeshStandardMaterial({ map: floorTexture(), roughness: 0.28, metalness: 0.15 }));
    floor.rotation.x = -Math.PI / 2;
    floor.position.z = 0.5;
    floor.receiveShadow = true;
    s.add(floor);
    const ceiling = new THREE.Mesh(new THREE.PlaneGeometry(9, 12), M.ceiling);
    ceiling.rotation.x = Math.PI / 2;
    ceiling.position.set(0, 3.6, 0.5);
    s.add(ceiling);

    // walls: wood slats at the back, dark panels on the sides
    const back = at(box(9, 3.6, 0.12, new THREE.MeshStandardMaterial({ map: woodTexture("#2b140d", "#1b0b07"), roughness: 0.7 }), 0), 0, 1.8, -3.45);
    s.add(back);
    for (let i = -16; i <= 16; i++) s.add(at(box(0.05, 3.5, 0.06, M.woodDark, 0.01), i * 0.27, 1.8, -3.37));
    for (const x of [-3.5, 3.5]) s.add(at(box(0.12, 3.6, 12, M.wall, 0), x, 1.8, 0.5));
    // a gold line along the walls
    s.add(at(box(7, 0.03, 0.03, M.goldGlow, 0.005), 0, 0.98, -3.33));

    // posters (plain colour art, no real films) on the left wall
    const r = seeded(3);
    for (const [z, hue] of [[-1.6, 350], [0.2, 25], [2.0, 210]]) {
      const tex = canvasTexture(256, 384, (g, w, h) => {
        const grad = g.createLinearGradient(0, 0, 0, h);
        grad.addColorStop(0, `hsl(${hue},60%,28%)`);
        grad.addColorStop(1, `hsl(${hue + 30},70%,10%)`);
        g.fillStyle = grad;
        g.fillRect(0, 0, w, h);
        g.fillStyle = "rgba(255,220,150,0.85)";
        g.beginPath();
        g.arc(w / 2, h * 0.42, 58 + r() * 20, 0, Math.PI * 2);
        g.fill();
        g.font = `700 54px ${DISPLAY}`;
        g.textAlign = "center";
        g.fillStyle = "#f6e2b0";
        g.fillText("NOW SHOWING", w / 2, h * 0.82);
      });
      const frame = at(box(0.06, 1.5, 1.04, M.gold, 0.01), -3.43, 1.75, z);
      s.add(frame);
      const poster = new THREE.Mesh(new THREE.PlaneGeometry(0.96, 1.42), new THREE.MeshStandardMaterial({ map: tex, emissive: 0xffffff, emissiveMap: tex, emissiveIntensity: 0.35, roughness: 0.4 }));
      poster.rotation.y = Math.PI / 2;
      poster.position.set(-3.39, 1.75, z);
      s.add(poster);
    }

    // the front counter: dark wood, a marble top, a gold trim and the lit logo
    const counter = new THREE.Group();
    counter.add(at(box(3.0, 1.0, 0.7, M.wood, 0.03), 0, 0.5, 0.25));
    counter.add(at(box(3.12, 0.06, 0.82, M.marble, 0.02), 0, 1.03, 0.26));
    counter.add(at(box(3.0, 0.035, 0.02, M.goldGlow, 0.008), 0, 0.88, 0.61));
    counter.add(at(box(3.04, 0.08, 0.74, M.black, 0.02), 0, 0.04, 0.25));
    const logo = new THREE.Mesh(new THREE.PlaneGeometry(1.5, 0.32), new THREE.MeshBasicMaterial({ map: logoTexture(), transparent: true, toneMapped: false }));
    logo.position.set(0, 0.56, 0.605);
    counter.add(logo);
    // the till
    const till = new THREE.Group();
    till.add(at(box(0.32, 0.09, 0.26, M.black, 0.02), 0, 0.045, 0));
    const screen = at(box(0.26, 0.17, 0.02, M.black, 0.01), 0, 0.2, -0.03);
    screen.rotation.x = -0.35;
    till.add(screen);
    const glow = new THREE.Mesh(new THREE.PlaneGeometry(0.23, 0.14), new THREE.MeshBasicMaterial({ color: 0x3a1622 }));
    glow.position.set(0, 0.204, -0.018);
    glow.rotation.x = -0.35;
    till.add(glow);
    till.add(at(cyl(0.02, 0.025, 0.12, M.darkSteel, 12), 0, 0.12, -0.06));
    till.position.set(-1.15, 1.06, 0.12);
    till.rotation.y = 0.35;
    counter.add(till);
    s.add(counter);

    // the customer's tray
    const tray = new THREE.Group();
    tray.add(at(box(1.34, 0.022, 0.46, new THREE.MeshStandardMaterial({ color: 0x3d0b15, roughness: 0.4, metalness: 0.05 }), 0.02), 0, 0.011, 0));
    for (const [x, z, w, d] of [[0, 0.225, 1.34, 0.02], [0, -0.225, 1.34, 0.02], [0.66, 0, 0.02, 0.46], [-0.66, 0, 0.02, 0.46]]) {
      tray.add(at(box(w, 0.03, d, M.gold, 0.008), x, 0.02, z));
    }
    tray.position.set(0, 1.06, TRAY.z);
    tray.traverse((o) => { o.receiveShadow = true; });
    s.add(tray);

    // lights: warm pendants over the counter, a key light with soft shadows, a dim fill from the hall
    s.add(new THREE.HemisphereLight(0xffe2c0, 0x1a0a0c, 0.55));
    const key = new THREE.SpotLight(0xffd9a8, 55, 12, 0.75, 0.6, 1.6);
    key.position.set(0.6, 3.4, 1.6);
    key.target.position.set(0, 1.0, -0.4);
    key.castShadow = true;
    key.shadow.mapSize.set(1536, 1536);
    key.shadow.bias = -0.0004;
    key.shadow.radius = 5;
    s.add(key, key.target);
    this.keyLight = key;
    this.lights = [key];
    for (const x of [-0.95, 0, 0.95]) {
      const lamp = new THREE.Group();
      lamp.add(at(cyl(0.004, 0.004, 0.9, M.black, 6), 0, 0.45, 0));
      lamp.add(at(cyl(0.05, 0.16, 0.16, M.gold, 24, true), 0, 0, 0)).children[1].material = new THREE.MeshStandardMaterial({ color: GOLD, roughness: 0.3, metalness: 1, side: THREE.DoubleSide });
      lamp.add(at(new THREE.Mesh(new THREE.SphereGeometry(0.045, 16, 12), new THREE.MeshBasicMaterial({ color: 0xffe2a6, toneMapped: false })), 0, -0.04, 0));
      lamp.position.set(x, 2.55, 0.15);
      s.add(lamp);
      const bulb = new THREE.PointLight(0xffc27a, 3.2, 4.5, 1.6);
      bulb.position.set(x, 2.45, 0.15);
      s.add(bulb);
      this.lights.push(bulb);
    }
    const back1 = new THREE.PointLight(0xffb36b, 6, 6, 1.4);
    back1.position.set(0, 2.9, -2.4);
    s.add(back1);
    this.lights.push(back1);
    const fill = new THREE.DirectionalLight(0xffe6cc, 0.35);
    fill.position.set(-1, 2, 4);
    s.add(fill);
    this.lights.push(fill);
    this.lightLevels = this.lights.map((l) => l.intensity);

    // the doors from the hall (the camera comes through them at the start)
    const front = new THREE.Group();
    front.add(at(box(2.6, 3.6, 0.15, M.wall, 0), -2.2, 1.8, 3.4));
    front.add(at(box(2.6, 3.6, 0.15, M.wall, 0), 2.2, 1.8, 3.4));
    front.add(at(box(1.8, 1.2, 0.15, M.wall, 0), 0, 3.0, 3.4));
    const doorMat = new THREE.MeshStandardMaterial({ color: WINE, roughness: 0.45 });
    this.doors = [];
    for (const side of [-1, 1]) {
      const pivot = new THREE.Group();
      pivot.position.set(side * 0.9, 0, 3.4);
      const leaf = at(box(0.9, 2.4, 0.06, doorMat, 0.02), -side * 0.45, 1.2, 0);
      pivot.add(leaf);
      const window1 = new THREE.Mesh(new THREE.CircleGeometry(0.12, 24), new THREE.MeshBasicMaterial({ color: 0xffc98a }));
      window1.position.set(-side * 0.45, 1.65, -0.035);
      window1.rotation.y = Math.PI;
      pivot.add(window1);
      pivot.add(at(box(0.04, 0.5, 0.05, M.gold, 0.01), -side * 0.78, 1.1, -0.06));
      front.add(pivot);
      this.doors.push(pivot);
    }
    s.add(front);
  }

  // ---------------------------------------------------------------- the stations behind the cashier
  buildStations() {
    const M = materials();
    const s = this.scene;
    const backZ = -2.66;
    // the back counter
    s.add(at(box(4.6, 0.92, 0.62, M.woodDark, 0.03), 0, 0.46, backZ));
    s.add(at(box(4.7, 0.04, 0.66, M.marble, 0.015), 0, 0.94, backZ));
    const top = 0.96;

    // 1. the popcorn machine (red and gold, glass box with a kettle and a pile of popcorn)
    const pop = new THREE.Group();
    pop.add(at(box(0.74, 0.12, 0.5, M.red, 0.02), 0, 0.06, 0));
    pop.add(at(box(0.74, 0.06, 0.5, M.gold, 0.02), 0, 0.86, 0));
    const roof = at(box(0.78, 0.16, 0.54, M.red, 0.03), 0, 0.97, 0);
    pop.add(roof);
    const sign = new THREE.Mesh(new THREE.PlaneGeometry(0.7, 0.14), new THREE.MeshBasicMaterial({ map: logoTexture("POPCORN", { w: 512, h: 110, color: "#ffd27a" }), transparent: true, toneMapped: false }));
    sign.position.set(0, 0.97, 0.275);
    pop.add(sign);
    for (const [x, z] of [[-0.35, 0.23], [0.35, 0.23], [-0.35, -0.23], [0.35, -0.23]]) pop.add(at(box(0.03, 0.72, 0.03, M.gold, 0.008), x, 0.48, z));
    for (const [w, h, d, x, y, z] of [[0.7, 0.72, 0.01, 0, 0.48, -0.24], [0.01, 0.72, 0.46, -0.355, 0.48, 0], [0.01, 0.72, 0.46, 0.355, 0.48, 0]]) {
      const g = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), M.glass);
      g.position.set(x, y, z);
      pop.add(g);
    }
    const doorPivot = new THREE.Group();
    doorPivot.position.set(-0.35, 0.48, 0.24);
    const door = new THREE.Mesh(new THREE.BoxGeometry(0.7, 0.72, 0.01), M.glass);
    door.position.x = 0.35;
    doorPivot.add(door);
    doorPivot.add(at(box(0.02, 0.12, 0.03, M.gold, 0.006), 0.62, 0, 0.03));
    pop.add(doorPivot);
    this.popDoor = doorPivot;
    const kettle = at(cyl(0.11, 0.08, 0.12, M.steel, 24), 0.05, 0.7, 0);
    pop.add(kettle);
    this.kettle = kettle;
    pop.add(at(cyl(0.006, 0.006, 0.1, M.steel, 8), 0.05, 0.8, 0));
    // the pile of popcorn at the bottom of the machine
    const pile = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(0.014, 0), new THREE.MeshStandardMaterial({ color: CREAM, roughness: 0.85 }), 420);
    const r = seeded(21);
    const mm = new THREE.Matrix4();
    for (let i = 0; i < 420; i++) {
      const x = (r() - 0.5) * 0.64;
      const z = (r() - 0.5) * 0.4;
      const y = 0.13 + r() * 0.16 * (1 - Math.abs(x) * 1.4);
      mm.compose(new THREE.Vector3(x, y, z), new THREE.Quaternion().setFromEuler(new THREE.Euler(r() * 3, r() * 3, 0)), new THREE.Vector3(1, 0.85, 1));
      pile.setMatrixAt(i, mm);
    }
    pop.add(pile);
    const popLight = new THREE.PointLight(0xffb44a, 1.4, 1.6, 1.5);
    popLight.position.set(0, 0.6, 0);
    pop.add(popLight);
    pop.position.set(-1.35, top, backZ);
    s.add(pop);
    this.popMachine = pop;

    // empty buckets and cups waiting next to the machines
    this.bucketStack = new THREE.Vector3(-1.9, top, backZ + 0.05);
    for (let i = 0; i < 4; i++) {
      const b = makePopcorn("classic");
      b.userData.fill(0);
      b.position.set(-1.9, top + i * 0.035, backZ + 0.05);
      s.add(b);
    }
    this.cupStack = new THREE.Vector3(1.9, top, backZ + 0.05);
    for (let i = 0; i < 5; i++) {
      const c = cyl(0.052, 0.04, 0.165, new THREE.MeshStandardMaterial({ map: labels().cupLabel, roughness: 0.55 }), 24);
      c.position.set(1.9, top + 0.0825 + i * 0.03, backZ + 0.05);
      s.add(c);
    }

    // 2. the hot food warmer (snacks): glass box with a heat lamp and food on two shelves
    const warm = new THREE.Group();
    warm.add(at(box(0.72, 0.08, 0.46, M.black, 0.02), 0, 0.04, 0));
    warm.add(at(box(0.72, 0.08, 0.46, M.black, 0.02), 0, 0.62, 0));
    const lamp = new THREE.Mesh(new THREE.PlaneGeometry(0.62, 0.36), new THREE.MeshBasicMaterial({ color: 0xff7a2a, toneMapped: false, transparent: true, opacity: 0.85 }));
    lamp.rotation.x = Math.PI / 2;
    lamp.position.y = 0.575;
    warm.add(lamp);
    for (const [w, h, d, x, y, z] of [[0.7, 0.5, 0.01, 0, 0.33, -0.22], [0.01, 0.5, 0.44, -0.355, 0.33, 0], [0.01, 0.5, 0.44, 0.355, 0.33, 0]]) {
      const g = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), M.glass);
      g.position.set(x, y, z);
      warm.add(g);
    }
    warm.add(at(box(0.66, 0.01, 0.4, M.steel, 0.003), 0, 0.3, 0));
    const warmDoor = new THREE.Group();
    warmDoor.position.set(0, 0.58, 0.225);
    const wd = new THREE.Mesh(new THREE.BoxGeometry(0.7, 0.5, 0.01), M.glass);
    wd.position.y = -0.25;
    warmDoor.add(wd);
    warmDoor.add(at(box(0.3, 0.02, 0.02, M.gold, 0.006), 0, -0.48, 0.02));
    warm.add(warmDoor);
    this.warmDoor = warmDoor;
    for (const [code, x, y] of [["classic hot dog", -0.18, 0.09], ["nachos with cheese", 0.17, 0.09], ["soft pretzel", -0.16, 0.31], ["french fries", 0.17, 0.31]]) {
      const p = makeSnack(code);
      p.position.set(x, y, 0);
      warm.add(p);
    }
    const warmLight = new THREE.PointLight(0xff8a3c, 1.1, 1.2, 1.5);
    warmLight.position.set(0, 0.5, 0);
    warm.add(warmLight);
    warm.position.set(-0.45, top, backZ);
    s.add(warm);

    // 3. the sweets shelf: three shelves of colourful boxes and bags
    const shelf = new THREE.Group();
    for (let i = 0; i < 3; i++) shelf.add(at(box(0.74, 0.025, 0.38, M.woodDark, 0.006), 0, 0.02 + i * 0.3, 0));
    shelf.add(at(box(0.74, 0.92, 0.02, M.wood, 0.006), 0, 0.46, -0.18));
    for (const x of [-0.37, 0.37]) shelf.add(at(box(0.02, 0.92, 0.38, M.wood, 0.006), x, 0.46, 0));
    const colors = [0xb3162b, 0x6b3a1e, 0xf5c21b, 0x2a74e0, 0x2fb34a, 0xe23c6b, 0x8a3fd1, 0xff7a1c];
    const rr = seeded(33);
    for (let row = 0; row < 3; row++) {
      for (let i = 0; i < 6; i++) {
        const w = 0.07 + rr() * 0.03;
        const h = 0.1 + rr() * 0.1;
        const b2 = box(w, h, 0.05 + rr() * 0.04, new THREE.MeshStandardMaterial({ color: colors[Math.floor(rr() * colors.length)], roughness: 0.45 }), 0.008);
        b2.position.set(-0.3 + i * 0.12, 0.035 + row * 0.3 + h / 2, 0.02 + (rr() - 0.5) * 0.08);
        shelf.add(b2);
      }
    }
    shelf.position.set(0.45, top, backZ);
    s.add(shelf);

    // 4. the drinks fountain: steel and black, four nozzles, a lit front with bubbles
    const dr = new THREE.Group();
    dr.add(at(box(0.76, 0.9, 0.46, M.darkSteel, 0.03), 0, 0.45 + 0.24, -0.04));
    const front = new THREE.Mesh(new THREE.PlaneGeometry(0.66, 0.42), new THREE.MeshBasicMaterial({
      toneMapped: false,
      map: canvasTexture(512, 320, (g, w, h) => {
        const grad = g.createLinearGradient(0, 0, w, h);
        grad.addColorStop(0, "#5c1020");
        grad.addColorStop(1, "#1a0508");
        g.fillStyle = grad;
        g.fillRect(0, 0, w, h);
        const r3 = seeded(4);
        for (let i = 0; i < 60; i++) {
          g.fillStyle = `rgba(255,214,140,${0.08 + r3() * 0.25})`;
          g.beginPath();
          g.arc(r3() * w, r3() * h, 2 + r3() * 9, 0, Math.PI * 2);
          g.fill();
        }
        g.font = `700 96px ${DISPLAY}`;
        g.textAlign = "center";
        g.textBaseline = "middle";
        g.fillStyle = "#ffd27a";
        g.shadowColor = "#ffb347";
        g.shadowBlur = 18;
        g.fillText("ICE COLD", w / 2, h / 2);
      }),
    }));
    front.position.set(0, 0.92, 0.195);
    dr.add(front);
    this.nozzles = [];
    for (let i = 0; i < 4; i++) {
      const x = -0.27 + i * 0.18;
      dr.add(at(box(0.11, 0.08, 0.1, M.steel, 0.02), x, 0.6, 0.22));
      dr.add(at(cyl(0.012, 0.008, 0.05, M.steel, 10), x, 0.54, 0.24));
      this.nozzles.push(new THREE.Vector3(x, 0.52, 0.24));
    }
    dr.add(at(box(0.74, 0.03, 0.26, M.black, 0.01), 0, 0.015, 0.14));
    dr.add(at(box(0.7, 0.012, 0.22, M.steel, 0.004), 0, 0.034, 0.14));
    dr.position.set(1.35, top, backZ);
    s.add(dr);
    this.dispenser = dr;
    const stream = cyl(0.006, 0.006, 1, new THREE.MeshStandardMaterial({ color: 0x2a1208, roughness: 0.1, transparent: true, opacity: 0.85 }), 10);
    stream.visible = false;
    s.add(stream);
    this.stream = stream;

    // the fridge on the right wall: bottles in blue light behind glass
    const fridge = new THREE.Group();
    fridge.add(at(box(0.9, 2.0, 0.6, M.black, 0.03), 0, 1.0, 0));
    const inside = new THREE.Mesh(new THREE.PlaneGeometry(0.78, 1.7), new THREE.MeshBasicMaterial({ color: 0x8fc7ff, toneMapped: false, transparent: true, opacity: 0.25 }));
    inside.position.set(0, 1.05, 0.25);
    fridge.add(inside);
    const bottleGeo = new THREE.CylinderGeometry(0.03, 0.03, 0.2, 10);
    const bottleColors = [0x3b7bd6, 0xd02a3c, 0x8ee04a, 0xff8a1c, 0xeeeeee];
    for (let row = 0; row < 4; row++) {
      fridge.add(at(box(0.8, 0.015, 0.5, M.steel, 0.004), 0, 0.32 + row * 0.42, 0));
      for (let i = 0; i < 7; i++) {
        const b3 = new THREE.Mesh(bottleGeo, new THREE.MeshStandardMaterial({ color: bottleColors[(i + row) % 5], roughness: 0.2, emissive: bottleColors[(i + row) % 5], emissiveIntensity: 0.15 }));
        b3.position.set(-0.33 + i * 0.11, 0.43 + row * 0.42, 0.1);
        fridge.add(b3);
      }
    }
    const fglass = new THREE.Mesh(new THREE.PlaneGeometry(0.84, 1.86), M.glass);
    fglass.position.set(0, 1.03, 0.31);
    fridge.add(fglass);
    const fl = new THREE.PointLight(0x8fc7ff, 1.4, 2.2, 1.6);
    fl.position.set(0, 1.1, 0.5);
    fridge.add(fl);
    fridge.rotation.y = -Math.PI / 2;
    fridge.position.set(3.1, 0, -1.7);
    s.add(fridge);

    // the digital menu screens on the back wall: the real categories and prices from the database
    const cats = this.data.categories;
    const screens = [cats.slice(0, 2), cats.slice(2, 4)];
    screens.forEach((group, i) => {
      const tex = canvasTexture(1024, 600, (g, w, h) => {
        g.fillStyle = "#0e0608";
        g.fillRect(0, 0, w, h);
        const grad = g.createLinearGradient(0, 0, 0, h);
        grad.addColorStop(0, "rgba(92,16,32,0.55)");
        grad.addColorStop(1, "rgba(0,0,0,0)");
        g.fillStyle = grad;
        g.fillRect(0, 0, w, h);
        g.direction = this.rtl ? "rtl" : "ltr";
        group.forEach((cat, c) => {
          const x0 = 40 + c * (w / 2);
          g.font = `700 62px ${FONT}`;
          g.fillStyle = "#e9b54e";
          g.textAlign = this.rtl ? "right" : "left";
          const tx = this.rtl ? x0 + w / 2 - 80 : x0;
          g.fillText(cat.name, tx, 90);
          g.font = `400 34px ${FONT}`;
          cat.items.slice(0, 7).forEach((item, k) => {
            const y = 160 + k * 60;
            const price = item.sizes.length ? item.sizes[0].price : item.price;
            g.fillStyle = "#f3e6c4";
            g.textAlign = this.rtl ? "right" : "left";
            g.fillText(item.name.slice(0, 22), tx, y);
            g.fillStyle = "#e9b54e";
            g.textAlign = this.rtl ? "left" : "right";
            g.fillText(String(price), this.rtl ? x0 : x0 + w / 2 - 80, y);
          });
        });
      });
      const scr = new THREE.Group();
      scr.add(at(box(1.62, 0.98, 0.05, M.black, 0.02), 0, 0, 0));
      const face = new THREE.Mesh(new THREE.PlaneGeometry(1.54, 0.9), new THREE.MeshBasicMaterial({ map: tex, toneMapped: false }));
      face.position.z = 0.027;
      scr.add(face);
      scr.position.set(i ? 1.0 : -1.0, 2.2, -3.3);
      s.add(scr);
    });
    const wallSign = new THREE.Mesh(new THREE.PlaneGeometry(2.6, 0.56), new THREE.MeshBasicMaterial({ map: logoTexture(), transparent: true, toneMapped: false }));
    wallSign.position.set(0, 3.08, -3.36);
    s.add(wallSign);

    // where Adel stands at each station (facing the back wall), and where he works with his hands
    this.stations = {
      popcorn: { x: -1.35, z: -1.98, yaw: Math.PI, work: new THREE.Vector3(-1.35, 1.32, backZ + 0.18), take: this.bucketStack },
      drinks: { x: 1.35, z: -1.98, yaw: Math.PI, work: new THREE.Vector3(1.35 - 0.09, top + 0.05, backZ + 0.24), take: this.cupStack },
      snacks: { x: -0.45, z: -1.98, yaw: Math.PI, work: new THREE.Vector3(-0.45, top + 0.1, backZ + 0.02) },
      sweets: { x: 0.45, z: -1.98, yaw: Math.PI, work: new THREE.Vector3(0.45, top + 0.36, backZ + 0.05) },
    };
  }

  // ---------------------------------------------------------------- the rigged cashier model (loaded in the background)
  async loadModel() {
    const url = this.root.dataset.model;
    const badge = this.root.querySelector("[data-model-loading]");
    if (!url) return;
    if (badge) badge.hidden = false;
    try {
      const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
      const gltf = await loader.loadAsync(url);
      this.pendingCashier = new RealCashier(this.tweens, this.name, gltf);
      this.swapCashier();
    } catch (error) {
      console.warn("The cashier model could not be loaded; the simple cashier stays.", error);
      this.cashier.root.visible = true;
    } finally {
      if (badge) badge.hidden = true;
    }
  }

  swapCashier(force = false) {
    // the change happens between two orders, never while he carries something
    if (!this.pendingCashier || (this.working && !force)) return;
    const old = this.cashier;
    const real = this.pendingCashier;
    this.pendingCashier = null;
    real.root.position.copy(old.root.position);
    real.root.rotation.copy(old.root.rotation);
    real.pose = { ...old.pose };
    real.lookTarget = old.lookTarget;
    real.expression("smile");
    this.scene.remove(old.root);
    this.scene.add(real.root);
    this.cashier = real;
  }

  // ---------------------------------------------------------------- show / hide and the render loop
  show() {
    this.visible = true;
    this.root.hidden = false;
    this.resize();
    this.loadingEl.hidden = true;
    this.lastTime = performance.now();
    this.renderer.setAnimationLoop((t) => this.frame(t));
    if (!this.introDone) this.intro();
    else this.menuEl.classList.add("shown");
  }

  hide() {
    this.visible = false;
    this.renderer.setAnimationLoop(null);
    if (window.speechSynthesis) window.speechSynthesis.cancel();
  }

  atTop() {
    return this.level.name === "cats" && this.readyEl.hidden;
  }

  frame(time) {
    const dt = Math.min(64, time - this.lastTime);
    this.lastTime = time;
    this.tweens.update(dt);
    this.cashier.update(dt, time);
    // the camera: a little look-around with the mouse, and it turns a bit toward Adel when he walks away
    if (this.introDone) {
      this.mouse.sx = lerp(this.mouse.sx, this.mouse.x, 0.05);
      this.mouse.sy = lerp(this.mouse.sy, this.mouse.y, 0.05);
      const adel = this.cashier.root.position;
      const follow = clamp(adel.x * 0.06, -0.12, 0.12) * clamp((-adel.z - 0.6) / 1.2, 0, 1);
      const look = this.camLook.clone();
      look.x += this.mouse.sx * 0.35 + follow * 4;
      look.y += -this.mouse.sy * 0.22;
      this.camera.position.set(this.camPos.x + this.mouse.sx * 0.04, this.camPos.y, this.camPos.z);
      this.camera.lookAt(look);
    }
    this.renderer.render(this.scene, this.camera);
  }

  // ---------------------------------------------------------------- the walk in from the hall
  async intro() {
    this.introDone = false;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const finish = () => {
      if (this.introDone) return;
      this.introDone = true;
      this.tweens.speed = 1;
      this.skipEl.hidden = true;
      this.doors.forEach((d, i) => { d.rotation.y = (i ? -1 : 1) * 1.7; });
      this.lights.forEach((l, i) => { l.intensity = this.lightLevels[i]; });
      this.camera.position.copy(this.camPos);
      this.camera.lookAt(this.camLook);
      this.menuEl.classList.add("shown");
      this.cashier.expression("welcome");
      this.say(this.t("tWelcome"));
      this.cashier.gesture().then(() => setTimeout(() => this.cashier.expression("smile"), 1500));
    };
    if (reduced) {
      finish();
      return;
    }
    this.skipEl.hidden = false;
    this.skipEl.onclick = () => { this.tweens.speed = 40; };
    const start = new THREE.Vector3(0, 1.66, 6.4);
    const lookStart = new THREE.Vector3(0, 1.5, 0);
    this.lights.forEach((l, i) => { l.intensity = this.lightLevels[i] * 0.08; });
    this.camera.position.copy(start);
    this.camera.lookAt(lookStart);
    this.cashier.lookTarget = this.camera.position;
    await this.tweens.wait(250);
    const doors = this.tweens.add(1100, (k) => { this.doors.forEach((d, i) => { d.rotation.y = (i ? -1 : 1) * 1.7 * k; }); }, ease.out);
    const lights = this.tweens.add(1800, (k) => { this.lights.forEach((l, i) => { l.intensity = this.lightLevels[i] * lerp(0.08, 1, k); }); });
    await this.tweens.wait(450);
    await this.tweens.add(2600, (k) => {
      this.camera.position.lerpVectors(start, this.camPos, k);
      const look = lookStart.clone().lerp(this.camLook, k);
      look.y += Math.sin(k * Math.PI * 6) * 0.006 * (1 - k);       // a few soft steps
      this.camera.position.y += Math.sin(k * Math.PI * 6) * 0.012 * (1 - k);
      this.camera.lookAt(look);
    });
    await Promise.all([doors, lights]);
    this.cashier.lookTarget = this.customerEye;
    finish();
  }

  // ---------------------------------------------------------------- speech: subtitles, the mouth, and an optional voice
  say(text) {
    if (!text) return;
    const ms = clamp(text.length * 55, 1200, 3800);
    this.subtitleEl.textContent = text;
    this.subtitleEl.classList.add("on");
    clearTimeout(this.sayTimer);
    this.sayTimer = setTimeout(() => this.subtitleEl.classList.remove("on"), ms + 1800);
    this.cashier.speak(ms, text);
    if (this.voice && window.speechSynthesis) {
      window.speechSynthesis.cancel();
      const u = new SpeechSynthesisUtterance(text);
      u.lang = this.lang === "ar" ? "ar-SA" : "en-US";
      u.rate = 1.02;
      u.pitch = 0.9;
      window.speechSynthesis.speak(u);
    }
  }

  // ---------------------------------------------------------------- the floating menu (real items and prices)
  renderMenu() {
    const lv = this.level;
    const cats = this.data.categories;
    const deals = this.data.deals || [];
    const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
    let head = "";
    let rows = "";
    if (lv.name === "cats") {
      head = `<h3>${esc(this.t("tMenu"))}</h3>`;
      cats.forEach((cat, i) => {
        rows += `<button type="button" class="c3-row" data-pick="${i + 1}"><span class="c3-num">${i + 1}</span>
          <span class="c3-name">${esc(cat.name)}</span><small>${esc(this.t("tItems", { count: cat.items.length }))}</small></button>`;
      });
      if (deals.length) {
        const n = cats.length + 1;
        rows += `<button type="button" class="c3-row c3-deal" data-pick="${n}"><span class="c3-num">${n}</span>
          <span class="c3-name"><i class="bi bi-tag-fill"></i> ${esc(this.t("tDeals"))}</span><small>${esc(this.t("tItems", { count: deals.length }))}</small></button>`;
      }
    } else if (lv.name === "items") {
      const cat = cats[lv.cat];
      head = `<button type="button" class="c3-back" data-pick="0"><span class="c3-num">0</span> ${esc(this.t("tBack"))}</button><h3>${esc(cat.name)}</h3>`;
      cat.items.forEach((item, i) => {
        const price = item.sizes.length ? this.t("tFrom", { price: item.sizes[0].price }) : this.t("tSar", { price: item.price });
        rows += `<button type="button" class="c3-row c3-item" data-pick="${i + 1}"><span class="c3-num">${i + 1}</span>
          ${item.image ? `<img src="${esc(item.image)}" alt="" loading="lazy">` : ""}
          <span class="c3-name">${esc(item.name)}${item.badge ? ` <em>${esc(item.badge)}</em>` : ""}</span><small>${esc(price)}</small></button>`;
      });
    } else if (lv.name === "sizes") {
      const item = this.items.get(lv.item);
      head = `<button type="button" class="c3-back" data-pick="0"><span class="c3-num">0</span> ${esc(this.t("tBack"))}</button><h3>${esc(item.name)}</h3>`;
      if (item.image) head += `<img class="c3-hero" src="${esc(item.image)}" alt="">`;
      item.sizes.forEach((size, i) => {
        rows += `<button type="button" class="c3-row" data-pick="${i + 1}"><span class="c3-num">${i + 1}</span>
          <span class="c3-name">${esc(size.name)}</span><small>${esc(this.t("tSar", { price: size.price }))}</small></button>`;
      });
    } else if (lv.name === "deals") {
      head = `<button type="button" class="c3-back" data-pick="0"><span class="c3-num">0</span> ${esc(this.t("tBack"))}</button><h3>${esc(this.t("tDeals"))}</h3>`;
      deals.forEach((deal, i) => {
        const tag = deal.applied ? this.t("tApplied") : deal.enough_seats ? `−${deal.percent}%` : this.t("tSeats", { seats: deal.seats });
        rows += `<button type="button" class="c3-row c3-deal${deal.enough_seats ? "" : " c3-off"}" data-pick="${i + 1}"><span class="c3-num">${i + 1}</span>
          <span class="c3-name">${esc(deal.name)}<small class="c3-sub">${esc(deal.includes.join(" + "))}</small></span><small>${esc(tag)}</small></button>`;
      });
    }
    this.menuEl.innerHTML = `<div class="c3-card">${head}<div class="c3-rows">${rows}</div><p class="c3-keys"><i class="bi bi-keyboard"></i> ${esc(this.t("tKeys"))}</p></div>`;
  }

  async pick(n) {
    const lv = this.level;
    const cats = this.data.categories;
    const row = this.menuEl.querySelector(`[data-pick="${n}"]`);
    if (!row) return;
    row.classList.add("picked");
    if (n === 0) {
      this.level = lv.name === "sizes" ? { name: "items", cat: lv.cat } : { name: "cats" };
      this.cashier.lookTarget = this.customerEye;
      setTimeout(() => this.renderMenu(), 120);
      return;
    }
    if (lv.name === "cats") {
      if (n <= cats.length) {
        this.level = { name: "items", cat: n - 1 };
        const st = this.stations[cats[n - 1].key];
        if (st) this.glance(new THREE.Vector3(st.x, 1.4, -2.6));
        this.say(this.t("tCategory"));
      } else if (this.data.deals?.length) {
        this.level = { name: "deals" };
      }
      setTimeout(() => this.renderMenu(), 160);
    } else if (lv.name === "items") {
      const item = cats[lv.cat].items[n - 1];
      if (item.sizes.length) {
        this.level = { name: "sizes", cat: lv.cat, item: item.id };
        this.say(this.t("tSize"));
        setTimeout(() => this.renderMenu(), 160);
      } else {
        await this.order(item, "");
        row.classList.remove("picked");
      }
    } else if (lv.name === "sizes") {
      // the menu goes back to the list at once (the request runs in the background), so fast keys stay correct
      const item = this.items.get(lv.item);
      const size = item.sizes[n - 1];
      if (!size) return;
      this.level = { name: "items", cat: lv.cat };
      setTimeout(() => this.renderMenu(), 160);
      await this.order(item, size.code);
    } else if (lv.name === "deals") {
      await this.addDeal(this.data.deals[n - 1]);
      row.classList.remove("picked");
    }
  }

  glance(point) {
    // Adel looks at the station of the chosen category, then back at the customer
    this.cashier.lookTarget = point;
    clearTimeout(this.glanceTimer);
    this.glanceTimer = setTimeout(() => { if (!this.current) this.cashier.lookTarget = this.customerEye; }, 1400);
  }

  // ---------------------------------------------------------------- talking to the server (the same requests as the list)
  async order(item, size) {
    const fd = new FormData();
    fd.append("action", "add");
    fd.append("item", item.id);
    fd.append("quantity", "1");
    if (size) fd.append("size", size);
    try {
      await window.snacksSend(fd);
    } catch (e) {
      this.cashier.expression("sorry");
      this.say(this.t("tError"));
    }
  }

  async addDeal(deal) {
    const fd = new FormData();
    fd.append("action", "offer");
    fd.append("offer", deal.id);
    try {
      const before = this.expectedTotal();
      const data = await window.snacksSend(fd);
      const after = (data.lines || []).reduce((n, l) => n + l.quantity, 0);
      if (after > before) this.say(this.t("tDeal", { deal: deal.name }));
      else if (data.note) this.say(data.note);
    } catch (e) {
      this.say(this.t("tError"));
    }
  }

  expectedTotal() {
    return this.tray.length + this.queue.length + (this.current && !this.current.cancelled ? 1 : 0);
  }

  // ---------------------------------------------------------------- keep the tray equal to the order in the session
  reconcile(lines, { instant = false } = {}) {
    const want = new Map(lines.map((l) => [l.key, l]));
    const keys = new Set([...want.keys(), ...this.tray.map((t) => t.key), ...this.queue.map((j) => j.key)]);
    if (this.current) keys.add(this.current.key);
    let removed = 0;
    for (const key of keys) {
      const line = want.get(key);
      const target = line ? line.quantity : 0;
      const onTray = this.tray.filter((t) => t.key === key).length;
      const queued = this.queue.filter((j) => j.key === key).length;
      const working = this.current && this.current.key === key && !this.current.cancelled ? 1 : 0;
      let diff = target - (onTray + queued + working);
      if (diff > 0) {
        const item = this.items.get(line.item);
        if (!item) continue;
        for (let i = 0; i < diff; i++) {
          const job = { key, item, size: line.size };
          if (instant || i >= 4) this.putOnTray(job, false);      // big quantities: the first 4 are carried, the rest appear
          else this.queue.push(job);
        }
      } else if (diff < 0) {
        removed += -diff;
        for (let i = this.queue.length - 1; i >= 0 && diff < 0; i--) {
          if (this.queue[i].key === key) { this.queue.splice(i, 1); diff++; }
        }
        if (diff < 0 && working) { this.current.cancelled = true; diff++; }
        for (let i = this.tray.length - 1; i >= 0 && diff < 0; i--) {
          if (this.tray[i].key === key) { this.removeFromTray(i); diff++; }
        }
      }
    }
    this.layoutTray(instant);
    if (removed && !instant && this.visible) this.say(this.t("tRemoved"));
    this.updateStatus();
    if (!instant) this.work();
  }

  putOnTray(job, animate = true, mesh = null) {
    const product = mesh || makeProduct(job.item.category, job.item.code || "", job.size);
    if (!mesh) product.userData.fill(1);
    this.scene.attach(product);
    this.tray.push({ key: job.key, mesh: product });
    if (!animate) {
      product.scale.multiplyScalar(0.001);
      const full = SIZE_SCALE[job.size] || 1;
      this.tweens.add(380, (k) => product.scale.setScalar(Math.max(0.001, full * k)), ease.back);
    }
    return product;
  }

  removeFromTray(index) {
    const [entry] = this.tray.splice(index, 1);
    const mesh = entry.mesh;
    const s0 = mesh.scale.x;
    this.tweens.add(260, (k) => mesh.scale.setScalar(Math.max(0.001, s0 * (1 - k))), ease.in).then(() => this.scene.remove(mesh));
  }

  layoutTray(instant = false) {
    this.tray.forEach((entry, i) => {
      const slot = SLOTS[i];
      const mesh = entry.mesh;
      if (!slot) {
        mesh.visible = false;
        return;
      }
      mesh.visible = true;
      if (entry.placing) return;
      if (instant || mesh.position.distanceTo(slot) < 0.001) {
        mesh.position.copy(slot);
        mesh.rotation.set(0, 0, 0);
      } else {
        const from = mesh.position.clone();
        this.tweens.add(320, (k) => mesh.position.lerpVectors(from, slot, k));
      }
    });
  }

  updateStatus() {
    const busy = this.queue.length + (this.current && !this.current.cancelled ? 1 : 0);
    const hiddenItems = Math.max(0, this.tray.length - SLOTS.length);
    const parts = [];
    if (busy) parts.push(this.t("tPreparing", { name: this.name, count: busy }));
    if (hiddenItems) parts.push(this.t("tMore", { count: hiddenItems }));
    this.statusEl.hidden = !parts.length;
    this.statusEl.textContent = parts.join(" · ");
  }

  // ---------------------------------------------------------------- the work loop: one item at a time
  async work() {
    if (this.working) return;
    this.working = true;
    this.readyEl.hidden = true;
    // Adel starts once his model is there (the order itself is already saved on the server)
    await this.modelReady;
    this.swapCashier(true);
    while (this.queue.length) {
      this.current = this.queue.shift();
      this.updateStatus();
      try {
        await this.prepare(this.current);
        this.batch += 1;
      } catch (e) {
        console.error(e);
      }
      this.current = null;
      this.updateStatus();
    }
    this.working = false;
    this.swapCashier();
    if (this.batch && this.visible) {
      this.batch = 0;
      this.cashier.expression("welcome");
      this.say(this.t("tReady"));
      await this.cashier.gesture();
      setTimeout(() => this.cashier.expression("smile"), 1500);
      setTimeout(() => { if (!this.working && this.queue.length === 0) this.readyEl.hidden = false; }, 900);
    }
  }

  async prepare(job) {
    const c = this.cashier;
    const { item, size } = job;
    const station = this.stations[item.category] || this.stations.snacks;
    const sizeName = size ? (item.sizes.find((s) => s.code === size)?.name || "") : "";
    c.expression("smile");
    this.say(this.t("tOne", { item: sizeName ? `${item.name} (${sizeName})` : item.name }));
    c.lookTarget = this.customerEye;
    await c.gesture();
    c.expression("focus");

    // walk to the station
    c.lookTarget = station.work;
    await c.walkTo(station.x, station.z);
    await c.turnTo(station.yaw);

    const product = makeProduct(item.category, item.code || "", size);
    product.userData.fill(0);
    if (item.category === "popcorn") await this.makePopcorn(product, station);
    else if (item.category === "drinks") await this.pourDrink(product, station);
    else if (item.category === "snacks") await this.takeFromWarmer(product, station);
    else await this.takeSweet(product, station);

    // back to the counter, carrying it with both hands
    c.carrying = true;
    await Promise.all([c.rest({}, 420), c.holdIn(product, c.carryAnchor, 420)]);
    c.lookTarget = this.customerEye;
    c.expression("neutral");
    await c.walkTo(HOME.x, HOME.z);
    await c.turnTo(0);
    c.expression("smile");

    if (job.cancelled) {
      // the item was taken off the order while he was preparing it: he puts it away
      c.carrying = false;
      c.release(product, this.scene);
      const s0 = product.scale.x;
      await Promise.all([c.rest({}, 400), this.tweens.add(300, (k) => product.scale.setScalar(Math.max(0.001, s0 * (1 - k))))]);
      product.removeFromParent();
      return;
    }

    // put it on the tray, gently
    const entry = { key: job.key, mesh: product, placing: true };
    this.tray.push(entry);
    const slot = SLOTS[this.tray.length - 1] || SLOTS[SLOTS.length - 1];
    await c.poseTo({ ...POSE_PLACE }, 520);
    c.release(product, this.scene);
    const from = product.position.clone();
    const q0 = product.quaternion.clone();
    const id = new THREE.Quaternion();
    await this.tweens.add(520, (k) => {
      product.position.lerpVectors(from, slot, k);
      product.position.y += Math.sin(k * Math.PI) * 0.05;
      product.quaternion.slerpQuaternions(q0, id, k);
    });
    entry.placing = false;
    this.layoutTray();
    c.carrying = false;
    this.say(this.t("tHere"));
    await c.rest({}, 520);
    c.expression("neutral");
    this.updateStatus();
  }

  async makePopcorn(product, station) {
    const c = this.cashier;
    // take an empty bucket from the stack
    product.position.copy(station.take);
    this.scene.add(product);
    await c.poseTo({ ...POSE_REACH, rShX: -0.9, rShZ: -0.35, twist: 0.35 }, 420);
    await c.holdIn(product, c.armR.anchor, 320);
    // open the machine and hold the bucket under the kettle
    await Promise.all([
      c.poseTo({ ...POSE_REACH, twist: 0 }, 420),
      this.tweens.add(520, (k) => { this.popDoor.rotation.y = -1.4 * k; }),
    ]);
    const spot = new THREE.Vector3(-1.3, 1.1, -2.6);
    c.release(product, this.scene);
    const from = product.position.clone();
    await this.tweens.add(380, (k) => product.position.lerpVectors(from, spot, k));
    // the kettle tips and the popcorn falls into the bucket
    const falling = this.popcornRain(spot.clone().add(new THREE.Vector3(0, 0.3, 0)));
    await this.tweens.add(260, (k) => { this.kettle.rotation.z = -0.6 * k; });
    await this.tweens.add(1500, (k) => product.userData.fill(k), ease.linear);
    await this.tweens.add(260, (k) => { this.kettle.rotation.z = -0.6 * (1 - k); });
    falling.stop();
    await c.holdIn(product, c.armR.anchor, 320);
    await this.tweens.add(420, (k) => { this.popDoor.rotation.y = -1.4 * (1 - k); });
  }

  popcornRain(origin) {
    const n = 26;
    const mesh = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(0.012, 0), new THREE.MeshStandardMaterial({ color: CREAM, roughness: 0.85 }), n);
    mesh.frustumCulled = false;
    this.scene.add(mesh);
    const parts = Array.from({ length: n }, () => ({ t: Math.random(), x: (Math.random() - 0.5) * 0.06, z: (Math.random() - 0.5) * 0.06 }));
    const m = new THREE.Matrix4();
    let on = true;
    const stopLoop = this.tweens.loop((dt) => {
      parts.forEach((p, i) => {
        p.t += dt / 520;
        if (p.t > 1) p.t = on ? p.t - 1 : 2;
        const y = origin.y - p.t * p.t * 0.3;
        m.makeTranslation(origin.x + p.x, p.t > 1.5 ? -10 : y, origin.z + p.z);
        mesh.setMatrixAt(i, m);
      });
      mesh.instanceMatrix.needsUpdate = true;
    });
    return {
      stop: () => {
        on = false;
        setTimeout(() => { stopLoop(); this.scene.remove(mesh); }, 700);
      },
    };
  }

  async pourDrink(product, station) {
    const c = this.cashier;
    product.position.copy(station.take);
    this.scene.add(product);
    await c.poseTo({ ...POSE_REACH, rShX: -0.9, rShZ: 0.3, twist: -0.35 }, 420);
    await c.holdIn(product, c.armR.anchor, 320);
    await c.poseTo({ ...POSE_REACH_LOW, twist: 0 }, 420);
    // put the cup under a nozzle and pour
    const code = product.userData.bottle ? "" : (product.userData.liquid ?? 0x2a1208);
    if (product.userData.bottle) {
      // water: he takes a cold bottle (it was already full)
      await this.tweens.wait(300);
      return;
    }
    const nozzle = this.nozzles[1].clone().add(this.dispenser.position);
    const spot = new THREE.Vector3(nozzle.x, this.dispenser.position.y + 0.04, nozzle.z);
    c.release(product, this.scene);
    const from = product.position.clone();
    await this.tweens.add(380, (k) => product.position.lerpVectors(from, spot, k));
    const top = spot.y + 0.17 * product.scale.y;
    this.stream.material.color.setHex(code);
    this.stream.visible = true;
    this.stream.position.set(nozzle.x, (nozzle.y + top) / 2, nozzle.z);
    this.stream.scale.set(1, Math.max(0.01, nozzle.y - top), 1);
    await this.tweens.wait(1300);
    this.stream.visible = false;
    product.userData.fill(1);
    await this.tweens.wait(250);
    await c.holdIn(product, c.armR.anchor, 320);
  }

  async takeFromWarmer(product, station) {
    const c = this.cashier;
    await Promise.all([
      c.poseTo({ ...POSE_REACH, rShX: -1.1 }, 380),
      this.tweens.add(480, (k) => { this.warmDoor.rotation.x = -1.25 * k; }),
    ]);
    product.position.copy(station.work);
    product.scale.multiplyScalar(0.98);
    this.scene.add(product);
    await c.poseTo({ ...POSE_REACH_LOW }, 380);
    await c.holdIn(product, c.armR.anchor, 360);
    await Promise.all([
      c.poseTo({ ...POSE_REACH, rShX: -0.8 }, 380),
      this.tweens.add(420, (k) => { this.warmDoor.rotation.x = -1.25 * (1 - k); }),
    ]);
  }

  async takeSweet(product, station) {
    const c = this.cashier;
    await c.poseTo({ ...POSE_REACH, rShX: -1.45, headPitch: -0.05 }, 420);
    product.position.copy(station.work);
    this.scene.add(product);
    await c.holdIn(product, c.armR.anchor, 360);
    await c.poseTo({ ...POSE_REACH, rShX: -0.9 }, 300);
  }

  // ---------------------------------------------------------------- events: keys, clicks, the order changing
  bindEvents() {
    this.menuEl.addEventListener("click", (ev) => {
      const row = ev.target.closest("[data-pick]");
      if (row) this.pick(parseInt(row.dataset.pick, 10));
    });
    document.addEventListener("keydown", (ev) => {
      if (!this.visible || ev.ctrlKey || ev.metaKey || ev.altKey) return;
      if (ev.target.closest("input, textarea, select")) return;
      let n = null;
      const m = /^(Digit|Numpad)(\d)$/.exec(ev.code || "");
      if (m) n = parseInt(m[2], 10);
      else if (/^[0-9]$/.test(ev.key)) n = parseInt(ev.key, 10);
      else if (/^[\u0660-\u0669]$/.test(ev.key)) n = ev.key.charCodeAt(0) - 0x0660;     // Arabic digits
      if ((ev.key === "Escape" || ev.key === "Backspace") && !this.atTop()) n = 0;
      if (!this.introDone && n !== null) {
        this.tweens.speed = 40;
        return;
      }
      if (n === null) return;
      if (n === 0 && !this.readyEl.hidden) {
        this.readyEl.hidden = true;
        return;
      }
      ev.preventDefault();
      this.pick(n);
    });
    document.addEventListener("snacks:changed", (ev) => {
      const data = ev.detail || {};
      if (data.lines) this.reconcile(data.lines, { instant: !this.visible });
    });
    this.host.addEventListener("pointermove", (ev) => {
      const rect = this.host.getBoundingClientRect();
      this.mouse.x = ((ev.clientX - rect.left) / rect.width - 0.5) * 2;
      this.mouse.y = ((ev.clientY - rect.top) / rect.height - 0.5) * 2;
    });
    this.root.querySelector("[data-ready-close]").addEventListener("click", () => { this.readyEl.hidden = true; });
    this.voiceEl.addEventListener("click", () => {
      this.voice = !this.voice;
      this.voiceEl.setAttribute("aria-pressed", String(this.voice));
      this.voiceEl.querySelector("i").className = this.voice ? "bi bi-volume-up-fill" : "bi bi-volume-mute-fill";
      if (!this.voice && window.speechSynthesis) window.speechSynthesis.cancel();
    });
    if (!window.speechSynthesis) this.voiceEl.hidden = true;
  }
}
