/*
 * ClassicCinema - the 3D cinema hall (Three.js).
 *
 * Builds the hall of the showtime (Standard / IMAX / Suites) from the same seat layout as the seat map:
 * stadium rows, seats, walls with lights, and the big screen. The camera sits in a seat at eye height,
 * flies smoothly from seat to seat, and you can drag to look around.
 *
 * The trailer: a YouTube player (iframe) is placed exactly on the screen with CSS3DRenderer, under the
 * WebGL canvas. The screen in WebGL is then drawn as a "hole" (transparent), so the real video shows through
 * it in 3D, with sound, and the seats in front of you still cover it.
 */
import * as THREE from "three";
import { CSS3DRenderer, CSS3DObject } from "three/addons/renderers/CSS3DRenderer.js";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";

// ------------------------------------------------------------------ the look of each experience (meters)
// screenW is the width of the screen, screenAspect its shape (2.39 = wide "scope" screen).
// screenCurve (IMAX only) is the radius of the curve: the sides of the screen come toward the seats.
// wallGap is the space between the last seat of a row and the side wall (IMAX: one seat).
// Texts: gettext() / interpolate() from Django's JavaScript catalog (/jsi18n/, loaded in base.html)
const CONFIGS = {
  standard: {
    seatW: 0.74, rowDepth: 1.75, rise: 0.56, firstRowZ: 6.4, aisleW: 1.25, pairGap: 0, screenW: 18, screenAspect: 2.39, screenBottom: 2.0,
    roomPad: 2.2, roomH: 11.5, yawFactor: 0.5,
    wall: 0x0a0e18, panel: 0x18223a, ceiling: 0x06080e, riser: 0x141922, carpet: ["#262a33", "#383d48", "#1d2027"],
    accent: 0x3d7bff, accent2: 0x8ab8ff, seat: 0x1e2638, premium: 0x3a2b22, frame: 0x101420, tray: 0x5a3e28,
    drape: 0x3d0c15, stepLight: 0x6aa6ff, houseLight: 0xa9c1ff,
  },
  imax: {
    seatW: 0.9, rowDepth: 1.45, rise: 0.64, firstRowZ: 6.0, aisleW: 1.6, pairGap: 0, screenW: 30, screenAspect: 2.1, screenCurve: 42, screenMargin: 2.0, wallGap: 0.9, screenBottom: 1.0,
    roomPad: 3.0, roomH: 17.5, yawFactor: 0.55,
    wall: 0x0b0d12, panel: 0x1a1d25, ceiling: 0x05070b, riser: 0x181b22, carpet: ["#3d3f46", "#50535b", "#30323a"],
    accent: 0x6ec8ff, accent2: 0xd6f0ff, seat: 0x23262f, premium: 0x23262f, frame: 0x0f1115, tray: 0x2b2e36,
    drape: 0x09090b, stepLight: 0xdff4ff, houseLight: 0xd2e7ff,
  },
  suites: {
    seatW: 1.0, rowDepth: 2.35, rise: 0.6, firstRowZ: 5.4, aisleW: 1.6, pairGap: 0.42, screenW: 13, screenAspect: 2.39, screenBottom: 1.8,
    roomPad: 2.0, roomH: 8.6, yawFactor: 0.45,
    wall: 0x100b0a, panel: 0x3b2417, ceiling: 0x0a0706, riser: 0x221814, carpet: ["#2a1f21", "#3a2b2e", "#211819"],
    accent: 0xffb469, accent2: 0xffd7a3, seat: 0x5a1a26, premium: 0x5a1a26, frame: 0x2a1d17, tray: 0x6b4a30,
    drape: 0x2e1410, stepLight: 0xffc98a, houseLight: 0xffcf9a,
  },
};

const SELECTED = new THREE.Color(0xe6a93e);
const SOLD = new THREE.Color(0x1c1517);
const HOVER = new THREE.Color(0xffffff);
const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);

// ------------------------------------------------------------------ small textures drawn on a canvas
function canvasTexture(width, height, draw, repeat) {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  draw(canvas.getContext("2d"), width, height);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 4;
  if (repeat) {
    texture.wrapS = texture.wrapT = THREE.RepeatWrapping;
    texture.repeat.set(repeat[0], repeat[1]);
  }
  return texture;
}

function carpetTexture(colors, repeat) {
  return canvasTexture(256, 256, (g, w, h) => {
    g.fillStyle = colors[0];
    g.fillRect(0, 0, w, h);
    for (let i = 0; i < 5200; i++) {
      g.fillStyle = colors[1 + (i % 2)];
      g.globalAlpha = 0.25 + Math.random() * 0.5;
      g.fillRect(Math.random() * w, Math.random() * h, 1 + Math.random() * 2, 1 + Math.random() * 2);
    }
    g.globalAlpha = 1;
  }, repeat);
}

function panelTexture(base, repeat) {
  // Acoustic wall panels: vertical fabric panels with thin dark grooves
  const c = new THREE.Color(base);
  return canvasTexture(256, 256, (g, w, h) => {
    g.fillStyle = `#${c.getHexString()}`;
    g.fillRect(0, 0, w, h);
    for (let i = 0; i < 2600; i++) {
      g.fillStyle = Math.random() > 0.5 ? "rgba(255,255,255,0.025)" : "rgba(0,0,0,0.06)";
      g.fillRect(Math.random() * w, Math.random() * h, 1, 2);
    }
    g.fillStyle = "rgba(0,0,0,0.55)";
    g.fillRect(0, 0, 3, h);
    const light = c.clone().offsetHSL(0, 0, 0.04);
    g.fillStyle = `#${light.getHexString()}`;
    g.fillRect(3, 0, 2, h);
  }, repeat);
}

function quiltTexture() {
  // Diamond quilting with stitches (used as a bump map on the leather)
  return canvasTexture(256, 256, (g, w, h) => {
    g.fillStyle = "#808080";
    g.fillRect(0, 0, w, h);
    const n = 4;
    for (let i = 0; i <= n; i++) {
      for (let j = 0; j <= n; j++) {
        const cx = (i + (j % 2) * 0.5) * (w / n), cy = j * (h / n);
        const grad = g.createRadialGradient(cx, cy, 2, cx, cy, w / n * 0.62);
        grad.addColorStop(0, "#c8c8c8");
        grad.addColorStop(1, "#6a6a6a");
        g.fillStyle = grad;
        g.beginPath();
        g.moveTo(cx, cy - h / n * 0.5); g.lineTo(cx + w / n * 0.5, cy); g.lineTo(cx, cy + h / n * 0.5); g.lineTo(cx - w / n * 0.5, cy);
        g.closePath();
        g.fill();
      }
    }
    g.strokeStyle = "#3a3a3a";
    g.lineWidth = 3;
    for (let k = -n; k <= 2 * n; k++) {
      g.beginPath(); g.moveTo(k * (w / n), 0); g.lineTo(k * (w / n) + w, h); g.stroke();
      g.beginPath(); g.moveTo(k * (w / n), 0); g.lineTo(k * (w / n) - w, h); g.stroke();
    }
  }, [1, 1]);
}

function grainTexture() {
  // Fine leather / fabric grain (bump map)
  return canvasTexture(128, 128, (g, w, h) => {
    g.fillStyle = "#808080";
    g.fillRect(0, 0, w, h);
    for (let i = 0; i < 3000; i++) {
      const v = 100 + Math.random() * 60;
      g.fillStyle = `rgb(${v},${v},${v})`;
      g.fillRect(Math.random() * w, Math.random() * h, 1.5, 1.5);
    }
  }, [3, 3]);
}

function fabricTexture(base, repeat) {
  const c = new THREE.Color(base);
  return canvasTexture(256, 256, (g, w, h) => {
    g.fillStyle = `#${c.getHexString()}`;
    g.fillRect(0, 0, w, h);
    for (let i = 0; i < 9000; i++) {
      g.fillStyle = Math.random() > 0.5 ? "rgba(255,255,255,0.035)" : "rgba(0,0,0,0.08)";
      g.fillRect(Math.random() * w, Math.random() * h, 1, 1 + Math.random() * 2);
    }
  }, repeat);
}

function woodTexture(base) {
  const c = new THREE.Color(base);
  return canvasTexture(64, 512, (g, w, h) => {
    g.fillStyle = `#${c.getHexString()}`;
    g.fillRect(0, 0, w, h);
    for (let i = 0; i < 60; i++) {
      g.strokeStyle = Math.random() > 0.5 ? "rgba(255,220,180,0.06)" : "rgba(0,0,0,0.12)";
      g.lineWidth = 1 + Math.random() * 2;
      g.beginPath();
      const x = Math.random() * w;
      g.moveTo(x, 0);
      g.bezierCurveTo(x + 6, h * 0.3, x - 6, h * 0.6, x + 3, h);
      g.stroke();
    }
  });
}

function shadowTexture() {
  return canvasTexture(128, 128, (g, w, h) => {
    const grad = g.createRadialGradient(w / 2, h / 2, 4, w / 2, h / 2, w / 2);
    grad.addColorStop(0, "rgba(0,0,0,0.85)");
    grad.addColorStop(0.55, "rgba(0,0,0,0.45)");
    grad.addColorStop(1, "rgba(0,0,0,0)");
    g.fillStyle = grad;
    g.fillRect(0, 0, w, h);
  });
}

function fanTexture() {
  // The soft fan of light from a wall sconce (bright at the bottom, fading up)
  return canvasTexture(128, 256, (g, w, h) => {
    const grad = g.createRadialGradient(w / 2, h, 2, w / 2, h, h);
    grad.addColorStop(0, "rgba(255,255,255,0.95)");
    grad.addColorStop(0.3, "rgba(255,255,255,0.35)");
    grad.addColorStop(1, "rgba(255,255,255,0)");
    g.fillStyle = grad;
    g.beginPath();
    g.moveTo(w / 2 - 6, h); g.lineTo(0, 0); g.lineTo(w, 0); g.lineTo(w / 2 + 6, h);
    g.closePath();
    g.fill();
  });
}

function glowTexture() {
  return canvasTexture(128, 128, (g, w, h) => {
    const grad = g.createRadialGradient(w / 2, h / 2, 0, w / 2, h / 2, w / 2);
    grad.addColorStop(0, "rgba(255,255,255,1)");
    grad.addColorStop(0.25, "rgba(255,255,255,0.45)");
    grad.addColorStop(1, "rgba(255,255,255,0)");
    g.fillStyle = grad;
    g.fillRect(0, 0, w, h);
  });
}

function textTexture(text, color, bg) {
  return canvasTexture(256, 96, (g, w, h) => {
    g.fillStyle = bg;
    g.fillRect(0, 0, w, h);
    g.fillStyle = color;
    g.font = "bold 60px Figtree, Arial, sans-serif";
    g.textAlign = "center";
    g.textBaseline = "middle";
    g.fillText(text, w / 2, h / 2 + 4);
  });
}

function loadImage(url) {
  return new Promise((resolve) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => resolve(null);
    img.src = url;
  });
}

// ------------------------------------------------------------------ seat models (local space: the seat faces -z)
function part(geometry, x, y, z, rx = 0) {
  geometry.rotateX(rx);
  geometry.translate(x, y, z);
  return geometry.index ? geometry.toNonIndexed() : geometry;
}

function rbox(w, h, d, r = 0.05, segments = 2) {
  // a box with rounded edges (fewer segments = fewer triangles = faster on phones)
  return new RoundedBoxGeometry(w, h, d, segments, Math.min(r, w / 2.2, h / 2.2, d / 2.2));
}

function cupHolder(x, y, z) {
  const ring = new THREE.TorusGeometry(0.043, 0.009, 8, 22);
  ring.rotateX(Math.PI / 2);
  ring.translate(x, y, z);
  return ring.toNonIndexed();
}

function reclinerParts(w, big = false) {
  // A modern leather recliner: quilted back and headrest, cushion, closed leg rest, wide shared armrests with cup holders
  const s = big ? 1.06 : 1;
  const iw = w - 0.13;
  const upholstery = mergeGeometries([
    part(rbox(iw, 0.17, 0.6 * s, 0.07), 0, 0.47 * s, -0.04),                    // seat cushion
    part(rbox(iw * 0.98, 0.34 * s, 0.1, 0.045), 0, 0.25 * s, -0.36 * s, 0.14),   // closed leg rest
    part(rbox(iw, 0.66 * s, 0.2, 0.09), 0, 0.9 * s, 0.3 * s, -0.2),              // backrest (quilted)
    part(rbox(iw * 0.82, 0.2, 0.15, 0.07), 0, 1.27 * s, 0.38 * s, -0.25),        // headrest pillow
  ]);
  const frame = mergeGeometries([
    part(rbox(iw + 0.02, 0.32 * s, 0.64 * s, 0.04, 1), 0, 0.24 * s, 0.0),           // seat body
    part(rbox(w * 0.98, 0.06, 0.72 * s, 0.02, 1), 0, 0.03, 0.02),                   // plinth on the floor
    part(rbox(iw + 0.06, 1.05 * s, 0.07, 0.035, 1), 0, 0.84 * s, 0.43 * s, -0.2),   // the shell behind the backrest
    part(rbox(0.12, 0.6 * s, 0.7 * s, 0.05, 1), -w / 2, 0.33 * s, 0.01),            // armrests (shared with the next seat)
    part(rbox(0.12, 0.6 * s, 0.7 * s, 0.05, 1), w / 2, 0.33 * s, 0.01),
    part(rbox(0.145, 0.07, 0.74 * s, 0.03, 1), -w / 2, 0.66 * s, 0.0),              // soft arm pads
    part(rbox(0.145, 0.07, 0.74 * s, 0.03, 1), w / 2, 0.66 * s, 0.0),
  ]);
  const metal = mergeGeometries([cupHolder(-w / 2, 0.697 * s, -0.25 * s), cupHolder(w / 2, 0.697 * s, -0.25 * s)]);
  return { upholstery, frame, metal };
}

function trayParts(w) {
  // A wooden swivel tray on the right armrest (Premium rows and Suites)
  return mergeGeometries([
    part(rbox(0.36, 0.024, 0.27, 0.011), w / 2 - 0.08, 0.76, -0.46),
    part(rbox(0.035, 0.08, 0.035, 0.01), w / 2, 0.72, -0.4),
  ]);
}

function suiteParts(w) {
  // A wide lounge sofa seat with a tall back and thick arms
  const iw = w - 0.17;
  const upholstery = mergeGeometries([
    part(rbox(iw, 0.21, 0.74, 0.09), 0, 0.5, -0.06),
    part(rbox(iw * 0.98, 0.4, 0.11, 0.05), 0, 0.27, -0.45, 0.12),
    part(rbox(iw, 0.74, 0.25, 0.11), 0, 0.98, 0.35, -0.17),
    part(rbox(iw * 0.6, 0.23, 0.16, 0.08), 0, 1.4, 0.44, -0.22),
  ]);
  const frame = mergeGeometries([
    part(rbox(iw + 0.02, 0.36, 0.76, 0.04, 1), 0, 0.26, 0.0),
    part(rbox(w * 0.98, 0.06, 0.8, 0.02, 1), 0, 0.03, 0.02),
    part(rbox(iw + 0.06, 1.2, 0.08, 0.04, 1), 0, 0.9, 0.5, -0.17),
    part(rbox(0.16, 0.64, 0.82, 0.06, 1), -w / 2, 0.35, 0.02),
    part(rbox(0.16, 0.64, 0.82, 0.06, 1), w / 2, 0.35, 0.02),
    part(rbox(0.18, 0.08, 0.84, 0.035, 1), -w / 2, 0.68, 0.02),
    part(rbox(0.18, 0.08, 0.84, 0.035, 1), w / 2, 0.68, 0.02),
  ]);
  const metal = mergeGeometries([cupHolder(-w / 2, 0.722, -0.28), cupHolder(w / 2, 0.722, -0.28)]);
  return { upholstery, frame, metal };
}

// ------------------------------------------------------------------ the hall
export class CinemaHall {
  constructor(host, data, callbacks = {}) {
    this.host = host;
    this.data = data;
    this.cb = callbacks;
    this.cfg = CONFIGS[data.hall.experience] || CONFIGS.standard;
    this.selected = new Set(data.selected || []);
    this.sold = new Set(data.layout.sold || []);
    this.hovered = -1;
    this.current = null;            // the seat the camera sits in
    this.yaw = 0; this.pitch = 0;   // looking around (relative to the screen)
    this.fov = 66;
    this.running = false;
    this.playing = false;
    this.videoOn = false;           // the trailer is really playing (the hall lights go off)
    this.muted = false;
    this.lightLevel = 1;            // 1 = all the lights on, 0 = all off while the trailer plays
    this.clock = new THREE.Clock();

    this.buildLayout();
    this.setupRenderers();
    this.buildRoom();
    this.buildSeats();
    this.buildScreen();
    this.setupControls();
    // the colour of every light, to fade them off and back on
    this.emissiveBase = this.emissives.map((m) => m.color.clone());
    this.camPos = this.overviewPose().pos.clone();
    this.camTarget = this.overviewPose().target.clone();
  }

  // ---------------------------------------------------------------- positions of every seat
  buildLayout() {
    const { rows, blocks } = this.data.layout;
    const c = this.cfg;
    const perRow = blocks.reduce((a, b) => a + b, 0);
    const pairGaps = blocks.reduce((a, b) => a + Math.max(0, Math.ceil(b / 2) - 1), 0);
    this.seatsWidth = perRow * c.seatW + (blocks.length - 1) * c.aisleW + pairGaps * c.pairGap;
    this.wallGap = c.wallGap ?? c.roomPad + 1.2;
    this.roomW = Math.max(c.screenW + (c.screenMargin ?? 5), this.seatsWidth + 2 * this.wallGap);
    this.screenH = c.screenW / c.screenAspect;
    this.screenR = c.screenCurve || 0;
    // how far the sides of a curved screen come forward (0 for a flat screen)
    this.screenSag = this.screenR ? this.screenR - Math.sqrt(this.screenR ** 2 - (c.screenW / 2) ** 2) : 0;
    this.screenCenter = new THREE.Vector3(0, c.screenBottom + this.screenH / 2, 0.06);
    this.seats = [];
    this.aisles = [];
    rows.forEach((row, r) => {
      const y = r * c.rise;
      const z = c.firstRowZ + r * c.rowDepth;
      let x0 = -this.seatsWidth / 2;
      let number = 0;
      blocks.forEach((size, b) => {
        for (let k = 0; k < size; k++) {
          number += 1;
          if (k > 0 && k % 2 === 0) x0 += c.pairGap;          // Suites: a little space between the pods
          const label = `${row}${number}`;
          const type = this.seatType(row);
          this.seats.push({ label, row, r, number, block: b, type, price: this.data.layout.prices[type],
                            x: x0 + (k + 0.5) * c.seatW, y, z, pairStart: k % 2 === 0 });
        }
        x0 += size * c.seatW;
        if (b < blocks.length - 1) {
          if (r === 0) this.aisles.push(x0 + c.aisleW / 2);
          x0 += c.aisleW;
        }
      });
    });
    const side = Math.min(0.9, (this.roomW - this.seatsWidth) / 4);      // the step lights at both ends of a row
    this.aisles.push(-this.seatsWidth / 2 - side, this.seatsWidth / 2 + side);
    this.byLabel = new Map(this.seats.map((s, i) => [s.label, i]));
    this.lastRowZ = c.firstRowZ + (rows.length - 1) * c.rowDepth;
    this.topY = (rows.length - 1) * c.rise;
    this.backZ = this.lastRowZ + c.rowDepth / 2 + 2.2;
  }

  seatType(row) {
    const e = this.data.layout.experience;
    if (e === "imax") return "imax";
    if (e === "suites") return "suite";
    return this.data.layout.premiumRows.includes(row) ? "premium" : "standard";
  }

  // ---------------------------------------------------------------- renderers: WebGL on top, CSS3D (the video) under it
  setupRenderers() {
    const { clientWidth: w, clientHeight: h } = this.host;
    this.scene = new THREE.Scene();
    this.scene.fog = new THREE.FogExp2(0x05060a, 0.012);
    this.camera = new THREE.PerspectiveCamera(this.fov, w / h, 0.05, 200);

    this.cssScene = new THREE.Scene();
    this.css = new CSS3DRenderer();
    this.css.setSize(w, h);
    this.css.domElement.className = "hall3d-css";
    this.host.appendChild(this.css.domElement);

    this.gl = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "high-performance" });
    this.gl.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.75));
    this.gl.setSize(w, h);
    this.gl.setClearColor(0x000000, 0);
    this.gl.toneMapping = THREE.ACESFilmicToneMapping;
    this.gl.toneMappingExposure = 1.15;
    this.gl.domElement.className = "hall3d-gl";
    const pmrem = new THREE.PMREMGenerator(this.gl);
    this.scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    this.scene.environmentIntensity = 0.22;
    this.host.appendChild(this.gl.domElement);

    this.onResize = () => this.resize();
    window.addEventListener("resize", this.onResize);
  }

  resize() {
    const { clientWidth: w, clientHeight: h } = this.host;
    if (!w || !h) return;
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.gl.setSize(w, h);
    this.css.setSize(w, h);
  }

  // ---------------------------------------------------------------- walls, floor, stadium rows, lights
  buildRoom() {
    const c = this.cfg;
    const W = this.roomW, H = c.roomH, D = this.backZ;
    const glow = glowTexture();
    this.glowTex = glow;
    this.emissives = [];      // the lights that go off with the house lights (LED strips, step lights)
    this.halos = [];          // the soft glow around the LED strips

    const add = (mesh) => { this.scene.add(mesh); return mesh; };
    const mat = (o) => new THREE.MeshStandardMaterial(o);

    // floor in front of the screen and the stadium platforms
    const carpet = carpetTexture(c.carpet, [W / 3, (c.firstRowZ + 1) / 3]);
    const floor = add(new THREE.Mesh(new THREE.PlaneGeometry(W, c.firstRowZ + 2), mat({ map: carpet, roughness: 1 })));
    floor.rotation.x = -Math.PI / 2;
    floor.position.set(0, 0, (c.firstRowZ + 2) / 2 - 0.5);

    const rows = this.data.layout.rows;
    const platformCarpet = carpetTexture(c.carpet, [W / 3, c.rowDepth / 3]);
    const topMat = mat({ map: platformCarpet, roughness: 1 });
    const riserMat = mat({ color: c.riser, roughness: 0.9 });
    rows.forEach((row, r) => {
      const y = r * c.rise;
      const z = c.firstRowZ + r * c.rowDepth;
      const depth = r === rows.length - 1 ? D - (z - c.rowDepth / 2) : c.rowDepth;
      const zCenter = z - c.rowDepth / 2 + depth / 2;
      if (y > 0) {
        const box = add(new THREE.Mesh(new THREE.BoxGeometry(W, y, depth), [riserMat, riserMat, topMat, riserMat, riserMat, riserMat]));
        box.position.set(0, y / 2, zCenter);
        // step lights on the edge of each row, in the aisles
        this.aisles.forEach((ax) => this.stepLight(ax, y, z - c.rowDepth / 2));
      }
      // row letter on the riser at both side aisles
      if (r > 0) {
        [-1, 1].forEach((side) => {
          const t = textTexture(row, "#d7dcea", "rgba(0,0,0,0)");
          const sign = add(new THREE.Mesh(new THREE.PlaneGeometry(0.42, 0.16), new THREE.MeshBasicMaterial({ map: t, transparent: true })));
          sign.position.set(side * (this.seatsWidth / 2 + 0.25), y - 0.12, z - c.rowDepth / 2 + 0.01);
        });
      }
    });

    // walls (dark backing; the panels are added in buildWalls) and ceiling
    const wallMat = mat({ color: c.wall, roughness: 0.95 });
    [-1, 1].forEach((side) => {
      const wall = add(new THREE.Mesh(new THREE.PlaneGeometry(D + 1, H), wallMat));
      wall.rotation.y = side * -Math.PI / 2;
      wall.position.set(side * W / 2, H / 2, D / 2 - 0.5);
    });
    const back = add(new THREE.Mesh(new THREE.PlaneGeometry(W, H), mat({ map: panelTexture(c.wall, [W / 1.2, H / 3]), roughness: 0.95 })));
    back.rotation.y = Math.PI;
    back.position.set(0, H / 2, D);
    const front = add(new THREE.Mesh(new THREE.PlaneGeometry(W, H), mat({ color: 0x030305, roughness: 1 })));
    front.position.set(0, H / 2, -0.5);
    const ceiling = add(new THREE.Mesh(new THREE.PlaneGeometry(W, D + 1), mat({ color: c.ceiling, roughness: 1 })));
    ceiling.rotation.x = Math.PI / 2;
    ceiling.position.set(0, H, D / 2 - 0.5);

    // a low stage in front of the screen
    const stage = add(new THREE.Mesh(new THREE.BoxGeometry(W, 0.45, 1.6), mat({ color: 0x0a0b0f, roughness: 0.8 })));
    stage.position.set(0, 0.225, 0.5);

    // downlights in the ceiling
    const downMat = new THREE.MeshBasicMaterial({ color: c.houseLight });
    this.downMat = downMat;
    this.downBase = new THREE.Color(c.houseLight);
    for (let z = 2; z < D - 1; z += 3.2) {
      for (let x = -W / 2 + 2; x <= W / 2 - 2; x += 3.4) {
        const d = add(new THREE.Mesh(new THREE.CircleGeometry(0.09, 16), downMat));
        d.rotation.x = Math.PI / 2;
        d.position.set(x, H - 0.01, z);
      }
    }

    // exit signs
    const exitTex = textTexture("EXIT", "#e8fff0", "#0f7a3a");
    [-1, 1].forEach((side) => {
      const sign = add(new THREE.Mesh(new THREE.PlaneGeometry(0.7, 0.26), new THREE.MeshBasicMaterial({ map: exitTex })));
      sign.rotation.y = side * -Math.PI / 2;
      sign.position.set(side * (W / 2 - 0.02), 2.6, 1.6);
    });

    // the projection booth window at the back, with its lens glow
    const booth = add(new THREE.Mesh(new THREE.PlaneGeometry(1.6, 0.7), new THREE.MeshBasicMaterial({ color: 0x0d1830 })));
    booth.rotation.y = Math.PI;
    booth.position.set(0, H - 1.6, D - 0.02);
    this.lens = add(new THREE.Sprite(new THREE.SpriteMaterial({ map: glow, color: 0xcfe0ff, blending: THREE.AdditiveBlending, depthWrite: false, opacity: 0.5 })));
    this.lens.scale.set(0.9, 0.9, 1);
    this.lens.position.set(0, H - 1.6, D - 0.05);

    this.buildWalls(W, H, D);
    this.buildDrapes(W, H);
    this.decorate(W, H, D, glow);

    // lights
    this.ambient = new THREE.AmbientLight(0xffffff, 0.5);
    this.hemi = new THREE.HemisphereLight(c.houseLight, 0x1a1a1a, 0.9);
    this.scene.add(this.ambient, this.hemi);
    this.house = [];
    for (let i = 0; i < 2; i++) {
      const p = new THREE.PointLight(c.houseLight, 70, 30, 1.3);
      p.position.set(0, H - 1.2, i ? D * 0.72 : D * 0.3);
      this.house.push(p);
      this.scene.add(p);
    }
    this.screenLight = new THREE.SpotLight(0xcad8ff, 140, D * 1.6, Math.PI / 2.6, 1, 1.2);
    this.screenLight.position.set(0, this.screenCenter.y, 1.2 + this.screenSag);
    this.screenLight.target.position.set(0, this.topY + 1, D);
    this.scene.add(this.screenLight, this.screenLight.target);
  }

  floorAt(z) {
    // the height of the floor at a distance z from the screen (the stadium rows)
    const c = this.cfg;
    const r = Math.floor((z - c.firstRowZ + c.rowDepth / 2) / c.rowDepth);
    return r < 0 ? 0 : Math.min(r, this.data.layout.rows.length - 1) * c.rise;
  }

  buildWalls(W, H, D) {
    const c = this.cfg;
    const e = this.data.layout.experience;
    const m = new THREE.Matrix4(), q = new THREE.Quaternion(), up = new THREE.Vector3(0, 1, 0);
    const rand = mulberry(11);
    if (e === "suites") {
      // vertical walnut slats over a dark wall (warm lights glow between them)
      const slat = new THREE.BoxGeometry(0.035, H - 0.9, 0.055);
      const list = [];
      [-1, 1].forEach((side) => { for (let z = 0.4; z < D - 0.2; z += 0.12) list.push([side, z]); });
      const mesh = new THREE.InstancedMesh(slat, new THREE.MeshStandardMaterial({ map: woodTexture(c.panel), roughness: 0.55, metalness: 0.05 }), list.length);
      list.forEach(([side, z], i) => {
        q.setFromAxisAngle(up, side * -Math.PI / 2);
        m.compose(new THREE.Vector3(side * (W / 2 - 0.06), (H - 0.9) / 2 + 0.45, z), q, new THREE.Vector3(1, 1, 1));
        mesh.setMatrixAt(i, m);
      });
      this.scene.add(mesh);
      return;
    }
    // acoustic fabric panels in a grid, each slightly different (like real wall panels)
    const pw = 1.25, rowsN = 3;
    const ph = (H - 1.1) / rowsN;
    const geo = new RoundedBoxGeometry(pw - 0.05, ph - 0.05, 0.08, 1, 0.02);
    const list = [];
    [-1, 1].forEach((side) => {
      for (let z = 0.2 + pw / 2; z < D - pw / 2; z += pw) {
        for (let k = 0; k < rowsN; k++) list.push([side, z, 0.75 + ph / 2 + k * ph]);
      }
    });
    const panelMat = new THREE.MeshStandardMaterial({ map: fabricTexture(c.panel, [1, 1]), roughness: 0.95, bumpMap: grainTexture(), bumpScale: 0.6 });
    const mesh = new THREE.InstancedMesh(geo, panelMat, list.length);
    const color = new THREE.Color();
    list.forEach(([side, z, y], i) => {
      q.setFromAxisAngle(up, side * -Math.PI / 2);
      m.compose(new THREE.Vector3(side * (W / 2 - 0.04), y, z), q, new THREE.Vector3(1, 1, 1));
      mesh.setMatrixAt(i, m);
      mesh.setColorAt(i, color.setScalar(0.88 + rand() * 0.24));
    });
    this.scene.add(mesh);
    // a dark wooden band (dado) along the bottom of the walls
    const dadoMat = new THREE.MeshStandardMaterial({ map: woodTexture(0x1b1512), roughness: 0.6 });
    [-1, 1].forEach((side) => {
      const dado = new THREE.Mesh(new THREE.BoxGeometry(0.06, 0.7, D), dadoMat);
      dado.position.set(side * (W / 2 - 0.03), 0.35, D / 2);
      this.scene.add(dado);
    });
    // wall sconces: a small fixture with a fan of light going up the wall
    const fan = fanTexture();
    const fixtureMat = new THREE.MeshStandardMaterial({ color: 0x2a2d35, metalness: 0.8, roughness: 0.35 });
    [-1, 1].forEach((side) => {
      for (let z = 3; z < D - 1.5; z += 4.6) {
        const y = this.floorAt(z) + 2.5;
        const fixture = new THREE.Mesh(new RoundedBoxGeometry(0.12, 0.22, 0.3, 2, 0.03), fixtureMat);
        fixture.position.set(side * (W / 2 - 0.15), y, z);
        const light = new THREE.Mesh(new THREE.PlaneGeometry(1.5, 2.6), new THREE.MeshBasicMaterial({
          map: fan, color: c.houseLight, transparent: true, opacity: 0.45, blending: THREE.AdditiveBlending, depthWrite: false }));
        light.rotation.y = side * -Math.PI / 2;
        light.position.set(side * (W / 2 - 0.13), y + 1.2, z);
        this.sconces = this.sconces || [];
        this.sconces.push(light.material);
        this.scene.add(fixture, light);
      }
    });
  }

  buildDrapes(W, H) {
    // velvet curtains on both sides of the screen, with soft folds
    const c = this.cfg;
    const width = (W - c.screenW) / 2 - 0.25;
    if (width < 0.5) return;
    const mat = new THREE.MeshStandardMaterial({ color: c.drape, roughness: 0.82, side: THREE.DoubleSide, bumpMap: grainTexture(), bumpScale: 0.4 });
    [-1, 1].forEach((side) => {
      const geo = new THREE.PlaneGeometry(width, H, Math.max(24, Math.round(width * 14)), 1);
      const pos = geo.attributes.position;
      for (let i = 0; i < pos.count; i++) pos.setZ(i, Math.sin(pos.getX(i) * 9) * 0.09 + Math.sin(pos.getX(i) * 3.1) * 0.05);
      geo.computeVertexNormals();
      const drape = new THREE.Mesh(geo, mat);
      drape.position.set(side * (c.screenW / 2 + 0.25 + width / 2), H / 2, 0.25 + this.screenSag);
      this.scene.add(drape);
    });
  }

  stepLight(x, y, z) {
    const m = new THREE.MeshBasicMaterial({ color: this.cfg.stepLight });
    this.emissives.push(m);
    const light = new THREE.Mesh(new THREE.BoxGeometry(0.5, 0.03, 0.03), m);
    light.position.set(x, y - 0.06, z + 0.005);
    this.scene.add(light);
  }

  ledStrip(p1, p2, side, color, thickness = 0.05) {
    // A thin glowing line on a side wall (from p1 to p2 in the wall's (z, y) plane), with a soft glow around it
    const W = this.roomW;
    const dz = p2[0] - p1[0], dy = p2[1] - p1[1];
    const len = Math.hypot(dz, dy);
    const angle = Math.atan2(dy, dz);
    const group = new THREE.Group();
    const m = new THREE.MeshBasicMaterial({ color });
    this.emissives.push(m);
    const bar = new THREE.Mesh(new THREE.PlaneGeometry(len, thickness), m);
    const halo = new THREE.Mesh(new THREE.PlaneGeometry(len + 0.8, 0.9), new THREE.MeshBasicMaterial({
      map: this.glowTex, color, transparent: true, opacity: 0.55, blending: THREE.AdditiveBlending, depthWrite: false }));
    halo.position.z = 0.01;
    this.halos.push(halo.material);
    group.add(halo, bar);
    group.rotation.order = "YXZ";
    group.rotation.y = side * -Math.PI / 2;
    group.rotation.z = side * -angle;
    group.position.set(side * (W / 2 - 0.12), (p1[1] + p2[1]) / 2, (p1[0] + p2[0]) / 2);
    this.scene.add(group);
  }

  decorate(W, H, D, glow) {
    const c = this.cfg;
    const e = this.data.layout.experience;
    const rand = mulberry(7);
    if (e === "standard") {
      // short slanted blue lights spread on the walls, and wall speakers
      [-1, 1].forEach((side) => {
        for (let i = 0; i < 12; i++) {
          const z = 1.5 + rand() * (D - 3), y = 4.2 + rand() * (H - 5.6), len = 0.9 + rand() * 0.8;
          this.ledStrip([z, y], [z + len, y + len * 0.28], side, i % 3 ? c.accent : c.accent2, 0.045);
        }
        for (let z = 5.3; z < D - 2; z += 4.6) {
          const sp = new THREE.Mesh(new RoundedBoxGeometry(0.32, 0.9, 0.6, 2, 0.05), new THREE.MeshStandardMaterial({ color: 0x07090e, roughness: 0.6 }));
          sp.position.set(side * (W / 2 - 0.25), H * 0.68, z);
          this.scene.add(sp);
        }
      });
      // blue light along the ceiling edges
      [-1, 1].forEach((side) => this.ledStrip([0, H - 0.25], [D, H - 0.25], side, c.accent, 0.05));
    } else if (e === "imax") {
      // three parallel light sweeps rising toward the screen, and lines along the hall
      [-1, 1].forEach((side) => {
        [0, 1, 2].forEach((i) => this.ledStrip([2 + i * 3.2, H - 1.2 - i * 0.6], [9 + i * 3.2, H * 0.32 - i * 0.6], side, i === 1 ? c.accent : c.accent2, 0.045));
        this.ledStrip([0, H - 0.3], [D, H - 0.3], side, c.accent, 0.05);
        this.ledStrip([0, 0.6], [c.firstRowZ - 0.6, 0.6], side, c.accent, 0.04);
      });
    } else {
      // suites: warm vertical light strips and soft curtains between them
      [-1, 1].forEach((side) => {
        for (let z = 1.4; z < D - 0.8; z += 1.92) this.ledStrip([z, 1.2], [z, H - 1.4], side, c.accent, 0.035);
        this.ledStrip([0, H - 0.35], [D, H - 0.35], side, c.accent2, 0.04);
      });
    }
  }

  // ---------------------------------------------------------------- seats (instanced: one draw call per part)
  buildSeats() {
    const c = this.cfg;
    const e = this.data.layout.experience;
    const parts = e === "suites" ? suiteParts(c.seatW) : reclinerParts(c.seatW, e === "imax");
    const n = this.seats.length;
    const quilt = quiltTexture();
    quilt.colorSpace = THREE.NoColorSpace;
    const grain = grainTexture();
    grain.colorSpace = THREE.NoColorSpace;
    const leather = new THREE.MeshPhysicalMaterial({
      color: 0xffffff, roughness: 0.5, metalness: 0, bumpMap: quilt, bumpScale: 2.2, clearcoat: 0.35, clearcoatRoughness: 0.4,
    });
    this.upholstery = new THREE.InstancedMesh(parts.upholstery, leather, n);
    this.frame = new THREE.InstancedMesh(parts.frame, new THREE.MeshStandardMaterial({
      color: c.frame, roughness: 0.5, bumpMap: grain, bumpScale: 0.6 }), n);
    this.metal = new THREE.InstancedMesh(parts.metal, new THREE.MeshStandardMaterial({ color: 0xc9ccd3, metalness: 1, roughness: 0.25 }), n);

    const trays = this.seats.filter((s) => s.type === "premium" || s.type === "suite");
    this.trays = trays.length ? new THREE.InstancedMesh(trayParts(c.seatW), new THREE.MeshStandardMaterial({ map: woodTexture(c.tray), roughness: 0.35, metalness: 0.05 }), trays.length) : null;

    // a soft shadow on the floor under every seat
    const shadowGeo = new THREE.PlaneGeometry(c.seatW * 1.35, e === "suites" ? 1.5 : 1.25);
    shadowGeo.rotateX(-Math.PI / 2);
    this.shadows = new THREE.InstancedMesh(shadowGeo, new THREE.MeshBasicMaterial({ map: shadowTexture(), transparent: true, depthWrite: false }), n);

    const m = new THREE.Matrix4(), q = new THREE.Quaternion(), up = new THREE.Vector3(0, 1, 0), one = new THREE.Vector3(1, 1, 1);
    let t = 0;
    this.seats.forEach((s, i) => {
      s.yaw = Math.atan2(s.x, s.z) * c.yawFactor;
      q.setFromAxisAngle(up, s.yaw);
      m.compose(new THREE.Vector3(s.x, s.y, s.z), q, one);
      this.upholstery.setMatrixAt(i, m);
      this.frame.setMatrixAt(i, m);
      this.metal.setMatrixAt(i, m);
      if (this.trays && (s.type === "premium" || s.type === "suite")) this.trays.setMatrixAt(t++, m);
      m.compose(new THREE.Vector3(s.x, s.y + 0.006, s.z + 0.05), q, one);
      this.shadows.setMatrixAt(i, m);
    });
    this.scene.add(this.shadows, this.upholstery, this.frame, this.metal);
    if (this.trays) this.scene.add(this.trays);

    if (e === "suites") this.buildPods();
    this.paintSeats();
  }

  buildPods() {
    // Private pods: a low wall between every two seats, with warm light under the seats
    const c = this.cfg;
    const panels = [];
    const ledMat = new THREE.MeshBasicMaterial({ color: c.accent });
    this.emissives.push(ledMat);
    this.seats.forEach((s) => {
      const leftEdge = s.pairStart;
      if (leftEdge) panels.push([s.x - c.seatW / 2 - 0.13, s.y, s.z]);
      if (!leftEdge) panels.push([s.x + c.seatW / 2 + 0.13, s.y, s.z]);
      if (!leftEdge) {
        const led = new THREE.Mesh(new THREE.BoxGeometry(c.seatW * 2 - 0.1, 0.03, 0.03), ledMat);
        led.position.set(s.x - c.seatW / 2, s.y + 0.04, s.z - 0.52);
        this.scene.add(led);
      }
    });
    const geo = new RoundedBoxGeometry(0.1, 1.1, 1.8, 3, 0.045);
    geo.translate(0, 0.55, 0.08);
    const mesh = new THREE.InstancedMesh(geo, new THREE.MeshStandardMaterial({ map: woodTexture(0x4a3020), roughness: 0.45, metalness: 0.05 }), panels.length);
    const m = new THREE.Matrix4();
    panels.forEach((p, i) => mesh.setMatrixAt(i, m.makeTranslation(p[0], p[1], p[2])));
    this.scene.add(mesh);
  }

  baseColor(s) {
    const c = this.cfg;
    return new THREE.Color(s.type === "premium" ? c.premium : c.seat);
  }

  paintSeats() {
    this.seats.forEach((s, i) => {
      let color = this.baseColor(s);
      if (this.sold.has(s.label)) color = SOLD.clone();
      if (this.selected.has(s.label)) color = SELECTED.clone();
      if (i === this.hovered && !this.sold.has(s.label)) color = color.clone().lerp(HOVER, 0.35);
      this.upholstery.setColorAt(i, color);
    });
    this.upholstery.instanceColor.needsUpdate = true;
  }

  setSelected(labels) {
    this.selected = new Set(labels);
    this.paintSeats();
  }

  // ---------------------------------------------------------------- the screen (pictures, or the real trailer)
  // A screen-shaped surface: flat, or bent on a circle of radius R (the sides come toward the seats).
  // width is the straight width from side to side.
  screenGeometry(width, height, R) {
    if (!R) return new THREE.PlaneGeometry(width, height);
    const half = Math.asin(width / 2 / R);
    const geo = new THREE.PlaneGeometry(2 * half * R, height, 96, 1);
    const pos = geo.attributes.position;
    for (let i = 0; i < pos.count; i++) {
      const angle = pos.getX(i) / R;
      pos.setX(i, R * Math.sin(angle));
      pos.setZ(i, R * (1 - Math.cos(angle)));
    }
    geo.computeVertexNormals();
    return geo;
  }

  buildScreen() {
    const c = this.cfg;
    const W = c.screenW, H = this.screenH, R = this.screenR;
    // black masking border and a soft glow on the wall around the screen
    const border = new THREE.Mesh(this.screenGeometry(W + 0.6, H + 0.6, R), new THREE.MeshBasicMaterial({ color: 0x000000, side: THREE.DoubleSide }));
    border.position.set(0, this.screenCenter.y, 0.02);
    this.screenGlow = new THREE.Mesh(new THREE.PlaneGeometry(W * 1.5, H * 2.1), new THREE.MeshBasicMaterial({
      map: this.glowTex, color: 0x8fb0ff, transparent: true, opacity: 0.35, blending: THREE.AdditiveBlending, depthWrite: false }));
    this.screenGlow.position.set(0, this.screenCenter.y, -0.2);
    this.scene.add(this.screenGlow, border);

    // the picture shown before the trailer (drawn on a canvas with the screen's shape)
    this.screenCanvas = document.createElement("canvas");
    this.screenCanvas.width = 1600;
    this.screenCanvas.height = Math.round(1600 / c.screenAspect);
    this.screenTex = new THREE.CanvasTexture(this.screenCanvas);
    this.screenTex.colorSpace = THREE.SRGBColorSpace;
    this.screenTex.anisotropy = 8;
    this.screenPicture = new THREE.MeshBasicMaterial({ map: this.screenTex, toneMapped: false });
    // "a hole": draws transparent pixels, so the YouTube player under the canvas shows through (seats in front still hide it)
    this.screenHole = new THREE.MeshBasicMaterial({ color: 0x000000, transparent: true, opacity: 0, blending: THREE.NoBlending });
    this.screen = new THREE.Mesh(this.screenGeometry(W, H, R), this.screenPicture);
    this.screen.position.copy(this.screenCenter);
    this.scene.add(this.screen);
    this.drawScreenPicture(0);

    // the YouTube player (16:9) as wide as the screen: the wide screen shows the middle of it (like "cover").
    // On a curved screen it stands where the sides of the screen are, so it covers the whole curve.
    this.videoBox = document.createElement("div");
    this.videoBox.className = "hall3d-video";
    this.videoBox.style.width = "1280px";
    this.videoBox.style.height = "720px";
    this.videoObject = new CSS3DObject(this.videoBox);
    this.videoObject.position.set(0, this.screenCenter.y, this.screenCenter.z + this.screenSag);
    this.videoObject.scale.setScalar(W / 1280);
    this.cssScene.add(this.videoObject);
  }

  async drawScreenPicture(index) {
    const g = this.screenCanvas.getContext("2d");
    const w = this.screenCanvas.width, h = this.screenCanvas.height;
    const movie = this.data.movie;
    const pictures = movie.gallery.length ? movie.gallery : [movie.poster];
    const img = await loadImage(pictures[index % pictures.length]);
    g.fillStyle = "#05060a";
    g.fillRect(0, 0, w, h);
    if (img) {
      const scale = Math.max(w / img.width, h / img.height);
      g.drawImage(img, (w - img.width * scale) / 2, (h - img.height * scale) / 2, img.width * scale, img.height * scale);
    }
    if (!this.playing) {
      const grad = g.createLinearGradient(0, 0, 0, h);
      grad.addColorStop(0.45, "rgba(0,0,0,0)");
      grad.addColorStop(1, "rgba(0,0,0,0.85)");
      g.fillStyle = grad;
      g.fillRect(0, 0, w, h);
      const x = this.screenR ? w * 0.12 : 80;      // on the curved screen, away from the sides
      g.fillStyle = "#ffffff";
      g.font = "900 84px 'Big Shoulders Display', Arial, sans-serif";
      g.fillText(movie.title, x, h - 92);
      g.fillStyle = "#f2c063";
      g.font = "600 30px Figtree, Arial, sans-serif";
      g.fillText(`${this.data.hall.cinema}  ·  ${this.data.hall.name}  ·  ${this.data.hall.experienceName}`, x + 2, h - 42);
    }
    this.screenTex.needsUpdate = true;
  }

  // The trailer: an uploaded video file (used first) or a YouTube link. No trailer = the movie's pictures.
  get hasTrailer() {
    return Boolean(this.data.movie.trailerFile || this.data.movie.youtubeId);
  }

  playTrailer() {
    const movie = this.data.movie;
    this.playing = true;
    clearInterval(this.slides);
    if (movie.trailerFile) {
      if (!this.video) this.createVideo(movie.trailerFile);
      this.video.muted = this.muted;
      this.screen.material = this.screenVideo;
      this.video.play().catch(() => {
        // the browser blocked sound: play muted
        this.setMuted(true);
        this.video.play().catch(() => this.trailerStopped());
      });
    } else if (movie.youtubeId) {
      if (!this.iframe) this.createYouTube(movie.youtubeId);
      else this.command("playVideo");
      this.screen.material = this.screenHole;
      this.setVideoOn(true);
    } else {
      // no trailer: a slideshow of the movie's pictures on the screen
      let i = 1;
      this.drawScreenPicture(0);
      this.slides = setInterval(() => this.drawScreenPicture(i++), 4500);
      this.setVideoOn(true);
    }
  }

  pauseTrailer() {
    this.playing = false;
    clearInterval(this.slides);
    if (this.video) this.video.pause();
    if (this.iframe) this.command("pauseVideo");
    this.setVideoOn(false);
  }

  stopTrailer() {
    this.playing = false;
    clearInterval(this.slides);
    if (this.video) {
      this.video.pause();
      this.video.removeAttribute("src");
      this.video.load();
      this.video = null;
      this.videoTex.dispose();
      this.screenVideo.dispose();
    }
    if (this.iframe) { this.iframe.remove(); this.iframe = null; }
    if (this.onPlayerMessage) { window.removeEventListener("message", this.onPlayerMessage); this.onPlayerMessage = null; }
    this.screen.material = this.screenPicture;
    this.muted = false;
    this.setVideoOn(false);
    this.drawScreenPicture(0);
  }

  // the trailer ended (or could not play): lights back on, the picture back on the screen
  trailerStopped() {
    this.playing = false;
    this.setVideoOn(false);
    if (this.cb.onTrailerEnd) this.cb.onTrailerEnd();
  }

  setVideoOn(on) {
    this.videoOn = on;
    if (this.cb.onLights) this.cb.onLights(on);
  }

  createVideo(src) {
    this.video = document.createElement("video");
    // the video is drawn as a WebGL texture: a file from the cloud (R2 / Cloudinary) needs CORS (see the README)
    this.video.crossOrigin = "anonymous";
    this.video.src = src;
    this.video.playsInline = true;
    this.video.preload = "auto";
    this.video.addEventListener("playing", () => this.setVideoOn(true));
    this.video.addEventListener("waiting", () => {});                 // buffering: keep the lights as they are
    this.video.addEventListener("pause", () => { if (!this.video.ended) this.setVideoOn(false); });
    this.video.addEventListener("ended", () => { this.video.currentTime = 0; this.trailerStopped(); });
    this.video.addEventListener("error", () => this.trailerStopped());
    // the video is drawn on the screen as a texture (so it follows the curve of an IMAX screen)
    this.videoTex = new THREE.VideoTexture(this.video);
    this.videoTex.colorSpace = THREE.SRGBColorSpace;
    this.screenVideo = new THREE.MeshBasicMaterial({ map: this.videoTex, toneMapped: false });
    this.video.addEventListener("loadedmetadata", () => this.fitCover(this.videoTex, this.video.videoWidth / this.video.videoHeight));
  }

  createYouTube(id) {
    const params = new URLSearchParams({ autoplay: "1", controls: "0", rel: "0", modestbranding: "1", playsinline: "1",
      enablejsapi: "1", iv_load_policy: "3", origin: location.origin });
    this.iframe = document.createElement("iframe");
    this.iframe.src = `https://www.youtube.com/embed/${id}?${params}`;
    this.iframe.allow = "autoplay; encrypted-media; picture-in-picture";
    this.iframe.referrerPolicy = "strict-origin-when-cross-origin";      // YouTube needs to know the page
    this.iframe.title = interpolate(gettext("%(title)s trailer"), { title: this.data.movie.title }, true);
    this.iframe.setAttribute("frameborder", "0");
    // listen to the player: playing / paused / ended (YouTube's iframe messages)
    this.onPlayerMessage = (event) => {
      if (!this.iframe || event.source !== this.iframe.contentWindow) return;
      let msg;
      try { msg = typeof event.data === "string" ? JSON.parse(event.data) : event.data; } catch { return; }
      const state = msg && msg.event === "onStateChange" ? msg.info
        : msg && msg.info && typeof msg.info.playerState === "number" ? msg.info.playerState : null;
      if (state === 1) this.setVideoOn(true);                     // playing
      else if (state === 2 && this.playing) this.setVideoOn(false);   // paused from the player
      else if (state === 0) this.trailerStopped();                // ended
    };
    window.addEventListener("message", this.onPlayerMessage);
    this.iframe.addEventListener("load", () => {
      // ask the player to send its state (try a few times, the player needs a moment to start)
      [0, 600, 1500, 3000].forEach((ms) => setTimeout(() => {
        if (!this.iframe) return;
        this.iframe.contentWindow.postMessage(JSON.stringify({ event: "listening", id: 1, channel: "widget" }), "*");
        this.command("addEventListener", ["onStateChange"]);
      }, ms));
    });
    this.videoBox.appendChild(this.iframe);
  }

  // fill the screen with the video without stretching it (the extra top/bottom or sides are cut)
  fitCover(texture, videoAspect) {
    const screenAspect = this.cfg.screenAspect;
    if (!videoAspect) return;
    if (videoAspect < screenAspect) {
      texture.repeat.set(1, videoAspect / screenAspect);
      texture.offset.set(0, (1 - texture.repeat.y) / 2);
    } else {
      texture.repeat.set(screenAspect / videoAspect, 1);
      texture.offset.set((1 - texture.repeat.x) / 2, 0);
    }
  }

  setMuted(muted) {
    this.muted = muted;
    if (this.video) this.video.muted = muted;
    this.command(muted ? "mute" : "unMute");
    if (this.cb.onMuted) this.cb.onMuted(muted);
  }

  command(func, args = []) {
    if (this.iframe && this.iframe.contentWindow) {
      this.iframe.contentWindow.postMessage(JSON.stringify({ event: "command", func, args }), "*");
    }
  }

  // ---------------------------------------------------------------- the camera: sit in a seat, overview, fly smoothly
  eyeOf(index) {
    const s = this.seats[index];
    const e = this.data.layout.experience;
    const eye = e === "suites" ? 1.2 : e === "imax" ? 1.22 : 1.18;
    // the head rests a little behind the seat centre
    const back = new THREE.Vector3(Math.sin(s.yaw) * 0.22, 0, Math.cos(s.yaw) * 0.22);
    return new THREE.Vector3(s.x, s.y + eye, s.z).add(back);
  }

  seatTarget() {
    return new THREE.Vector3(0, this.cfg.screenBottom + this.screenH * 0.4, 0);
  }

  overviewPose() {
    return {
      pos: new THREE.Vector3(this.roomW * 0.36, this.topY + this.cfg.roomH * 0.55, this.backZ - 0.8),
      target: new THREE.Vector3(-1, this.cfg.screenBottom + this.screenH * 0.25, this.cfg.firstRowZ * 0.7),
    };
  }

  sitAt(label, { instant = false } = {}) {
    const index = this.byLabel.get(label);
    if (index === undefined) return;
    this.current = index;
    this.flyTo(this.eyeOf(index), this.seatTarget(), instant ? 0 : 1.9);
  }

  overview() {
    this.current = null;
    const pose = this.overviewPose();
    this.flyTo(pose.pos, pose.target, 1.8);
  }

  flyTo(pos, target, seconds) {
    if (seconds === 0) {
      this.camPos.copy(pos); this.camTarget.copy(target); this.yaw = 0; this.pitch = 0;
      this.flight = null;
      return;
    }
    const lift = Math.min(2.5, pos.distanceTo(this.camPos) * 0.18);
    this.flight = { t: 0, seconds, fromPos: this.camPos.clone(), toPos: pos.clone(), fromTarget: this.camTarget.clone(),
                    toTarget: target.clone(), fromYaw: this.yaw, fromPitch: this.pitch, lift };
  }

  // a few numbers about the view from a seat
  seatInfo(label) {
    const index = this.byLabel.get(label);
    if (index === undefined) return null;
    const s = this.seats[index];
    const eye = this.eyeOf(index);
    const toScreen = Math.abs(eye.z - this.screenCenter.z);
    const distance = eye.distanceTo(this.screenCenter);
    const fillAngle = 2 * Math.atan((this.cfg.screenW / 2) / toScreen) * 180 / Math.PI;
    const lookUp = Math.atan2(this.screenCenter.y - eye.y, toScreen) * 180 / Math.PI;
    const sideways = Math.abs(s.x) / (this.seatsWidth / 2);
    let verdict;
    if (fillAngle > 78) verdict = gettext_noop("Very close: the screen fills your whole view");
    else if (sideways > 0.7) verdict = gettext_noop("Side view: you see the screen at an angle");
    else if (fillAngle >= 40 && sideways < 0.45) verdict = gettext_noop("Sweet spot: the best view and sound");
    else if (fillAngle < 34) verdict = gettext_noop("Far view: you see the whole screen at once");
    else verdict = gettext_noop("Great view of the whole screen");
    return {
      label: s.label, row: s.row, number: s.number, type: s.type, price: s.price, sold: this.sold.has(s.label),
      distance: Math.round(distance * 10) / 10, fillAngle: Math.round(fillAngle), lookUp: Math.round(lookUp),
      height: Math.round(s.y * 10) / 10, verdict,
    };
  }

  bestSeat() {
    // the free seat closest to the middle of the hall, about two thirds back
    const rows = this.data.layout.rows.length;
    const ideal = { r: Math.round((rows - 1) * 0.62), x: 0 };
    let best = null, bestScore = Infinity;
    this.seats.forEach((s) => {
      if (this.sold.has(s.label)) return;
      const score = Math.abs(s.r - ideal.r) * 2 + Math.abs(s.x);
      if (score < bestScore) { bestScore = score; best = s.label; }
    });
    return best || this.seats[0].label;
  }

  // ---------------------------------------------------------------- mouse / touch: drag to look around, click a seat
  setupControls() {
    const el = this.gl.domElement;
    this.raycaster = new THREE.Raycaster();
    this.pointer = new THREE.Vector2();
    let down = null;

    el.addEventListener("pointerdown", (ev) => {
      down = { x: ev.clientX, y: ev.clientY, yaw: this.yaw, pitch: this.pitch, moved: false };
      el.setPointerCapture(ev.pointerId);
    });
    el.addEventListener("pointermove", (ev) => {
      if (down) {
        const dx = ev.clientX - down.x, dy = ev.clientY - down.y;
        if (Math.abs(dx) + Math.abs(dy) > 4) down.moved = true;
        if (down.moved && !this.flight) {
          const speed = (this.fov / 66) * 0.0045;
          this.yaw = THREE.MathUtils.clamp(down.yaw + dx * speed, -1.25, 1.25);
          this.pitch = THREE.MathUtils.clamp(down.pitch + dy * speed, -0.55, 0.6);
          el.style.cursor = "grabbing";
        }
        return;
      }
      this.hover(ev);
    });
    const end = (ev) => {
      if (down && !down.moved) this.click(ev);
      down = null;
      el.style.cursor = this.hovered >= 0 ? "pointer" : "grab";
    };
    el.addEventListener("pointerup", end);
    el.addEventListener("pointercancel", () => { down = null; });
    el.addEventListener("wheel", (ev) => {
      ev.preventDefault();
      this.fov = THREE.MathUtils.clamp(this.fov + ev.deltaY * 0.03, 30, 75);
      this.camera.fov = this.fov;
      this.camera.updateProjectionMatrix();
    }, { passive: false });
    el.style.cursor = "grab";
  }

  pick(ev) {
    const rect = this.gl.domElement.getBoundingClientRect();
    this.pointer.set(((ev.clientX - rect.left) / rect.width) * 2 - 1, -((ev.clientY - rect.top) / rect.height) * 2 + 1);
    this.raycaster.setFromCamera(this.pointer, this.camera);
    const hit = this.raycaster.intersectObjects([this.upholstery, this.frame, this.metal], false)[0];
    return hit ? hit.instanceId : -1;
  }

  hover(ev) {
    const index = this.pick(ev);
    if (index !== this.hovered) {
      this.hovered = index;
      this.paintSeats();
      this.gl.domElement.style.cursor = index >= 0 ? "pointer" : "grab";
      if (this.cb.onHover) this.cb.onHover(index >= 0 ? this.seats[index].label : null);
    }
  }

  click(ev) {
    const index = this.pick(ev);
    if (index >= 0 && this.cb.onPick) {
      this.cb.onPick(this.seats[index].label);
      return;
    }
    // clicking the screen starts the trailer (in case the browser blocked it from starting by itself)
    if ((this.iframe || this.video) && this.playing && this.raycaster.intersectObject(this.screen, false).length) {
      if (this.iframe) this.command("playVideo"); else this.video.play().catch(() => {});
    }
  }

  // ---------------------------------------------------------------- the render loop
  start() {
    if (this.running) return;
    this.running = true;
    this.clock.getDelta();
    const loop = () => {
      if (!this.running) return;
      this.frame_ = requestAnimationFrame(loop);
      this.tick(Math.min(this.clock.getDelta(), 0.05));
    };
    loop();
  }

  stop() {
    this.running = false;
    cancelAnimationFrame(this.frame_);
  }

  adaptQuality(dt) {
    // on a slow device, draw fewer pixels so the movement stays smooth
    this.frames = (this.frames || 0) + 1;
    this.slowTime = (this.slowTime || 0) + dt;
    if (this.frames === 45) {
      const avg = this.slowTime / 45;
      if (avg > 0.045 && this.gl.getPixelRatio() > 1) {
        this.gl.setPixelRatio(1);
        this.resize();
      } else if (avg > 0.06) {
        this.gl.setPixelRatio(0.75);
        this.resize();
      }
    }
  }

  tick(dt) {
    this.adaptQuality(dt);
    // the flight between seats
    if (this.flight) {
      const f = this.flight;
      f.t = Math.min(1, f.t + dt / f.seconds);
      const k = ease(f.t);
      this.camPos.lerpVectors(f.fromPos, f.toPos, k);
      this.camPos.y += Math.sin(Math.PI * k) * f.lift;          // a gentle arc, up and over the rows
      this.camTarget.lerpVectors(f.fromTarget, f.toTarget, k);
      this.yaw = f.fromYaw * (1 - k);
      this.pitch = f.fromPitch * (1 - k);
      if (f.t >= 1) {
        this.flight = null;
        if (this.cb.onArrive) this.cb.onArrive(this.current !== null ? this.seats[this.current].label : null);
      }
    }

    // look direction = towards the target, turned by the drag (yaw / pitch)
    const dir = this.camTarget.clone().sub(this.camPos).normalize();
    const yawQ = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), -this.yaw);
    dir.applyQuaternion(yawQ);
    const right = new THREE.Vector3().crossVectors(dir, new THREE.Vector3(0, 1, 0)).normalize();
    dir.applyQuaternion(new THREE.Quaternion().setFromAxisAngle(right, -this.pitch));
    this.camera.position.copy(this.camPos);
    this.camera.lookAt(this.camPos.clone().add(dir));

    // all the hall lights fade off while the trailer plays, and come back when it stops (about 2 seconds)
    const goal = this.videoOn ? 0 : 1;
    this.lightLevel += (goal - this.lightLevel) * Math.min(1, dt * 1.5);
    if (Math.abs(goal - this.lightLevel) < 0.002) this.lightLevel = goal;
    const L = this.lightLevel;
    const time = this.clock.elapsedTime;
    this.ambient.intensity = 0.012 + 0.488 * L;
    this.hemi.intensity = 0.02 + 0.88 * L;
    this.scene.environmentIntensity = 0.015 + 0.205 * L;
    this.house.forEach((p) => { p.intensity = 70 * L; });
    this.downMat.color.copy(this.downBase).multiplyScalar(0.04 + 0.96 * L);
    if (this.sconces) this.sconces.forEach((mat) => { mat.opacity = 0.45 * L; });
    this.emissives.forEach((mat, i) => mat.color.copy(this.emissiveBase[i]).multiplyScalar(0.03 + 0.97 * L));
    this.halos.forEach((mat) => { mat.opacity = 0.55 * L; });
    const flicker = this.videoOn ? 0.75 + 0.25 * Math.sin(time * 7.3) * Math.sin(time * 2.1 + 1.3) : 0.55;
    this.screenLight.intensity = 140 * flicker * (this.videoOn ? 1.3 : 0.8);
    this.screenGlow.material.opacity = 0.22 + 0.18 * flicker;
    this.lens.material.opacity = 0.3 + (1 - L) * 0.6;

    this.gl.render(this.scene, this.camera);
    this.css.render(this.cssScene, this.camera);
  }

  dispose() {
    this.stop();
    this.stopTrailer();
    window.removeEventListener("resize", this.onResize);
    this.gl.dispose();
    this.host.innerHTML = "";
  }
}

// a tiny seeded random, so the wall lights are the same every time
function mulberry(a) {
  return function () {
    a |= 0; a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
