// Repairs the arm skinning of the auto-rigged cashier export (used by optimize_cashier.mjs).
import { Document } from "@gltf-transform/core";

const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const len = (a) => Math.hypot(a[0], a[1], a[2]);
function closest(p, a, b) {          // closest point of segment ab to p -> [distance, point]
  const ab = sub(b, a);
  const t = Math.max(0, Math.min(1, dot(sub(p, a), ab) / (dot(ab, ab) || 1)));
  const q = [a[0] + ab[0] * t, a[1] + ab[1] * t, a[2] + ab[2] * t];
  return [len(sub(p, q)), q];
}

export function repairArms(doc, opts = {}) {
  const tex = opts.baseColor;    // {data, width, height, channels}: the colour of a point, to colour the caps
  const root = doc.getRoot();
  const skin = root.listSkins()[0];
  const jointNodes = skin.listJoints();
  const names = jointNodes.map((j) => j.getName());
  const J = (n) => names.indexOf(n);
  const P = (n) => jointNodes[J(n)].getWorldTranslation();
  const ext = (a, b, k) => { const pa = P(a), pb = P(b); return [pb[0] + (pb[0] - pa[0]) * k, pb[1] + (pb[1] - pa[1]) * k, pb[2] + (pb[2] - pa[2]) * k]; };
  const side = { L: "Left", R: "Right" };
  // the bone segments: [from, to, bone index, radius of the limb there]
  const armSegs = { L: [], R: [] };
  for (const [s, S] of Object.entries(side)) {
    const seg = (a, b, bone, r, pb) => armSegs[s].push({ a: P(a), b: pb || P(b), bone: J(bone), r });
    // the radii: the sleeve and the hand around the bones of this rig (measured on the points the rig gives the arm)
    seg(`${S}Arm`, `${S}ForeArm`, `${S}Arm`, 0.14);
    seg(`${S}ForeArm`, `${S}Hand`, `${S}ForeArm`, 0.125);
    for (const f of ["Thumb", "Index", "Middle", "Ring", "Pinky"]) {
      seg(`${S}Hand`, `${S}Hand${f}1`, `${S}Hand`, 0.105);
      seg(`${S}Hand${f}1`, `${S}Hand${f}2`, `${S}Hand${f}1`, 0.06);
      seg(`${S}Hand${f}2`, `${S}Hand${f}3`, `${S}Hand${f}2`, 0.05);
      seg(`${S}Hand${f}3`, null, `${S}Hand${f}3`, 0.05, ext(`${S}Hand${f}2`, `${S}Hand${f}3`, 1.0));
    }
  }
  const bodySegs = [];
  const bseg = (a, b, bone) => bodySegs.push({ a: P(a), b: P(b), bone: J(bone) });
  bseg("Hips", "Spine", "Hips"); bseg("Spine", "Spine1", "Spine"); bseg("Spine1", "Spine2", "Spine1"); bseg("Spine2", "Neck", "Spine2");
  for (const S of Object.values(side)) {
    bseg("Hips", `${S}UpLeg`, "Hips"); bseg(`${S}UpLeg`, `${S}Leg`, `${S}UpLeg`); bseg(`${S}Leg`, `${S}Foot`, `${S}Leg`); bseg(`${S}Foot`, `${S}ToeBase`, `${S}Foot`);
  }
  const armGroup = names.map((n) => (/^Left(Arm|ForeArm|Hand)/.test(n) ? "L" : /^Right(Arm|ForeArm|Hand)/.test(n) ? "R" : "B"));
  const yTop = Math.min(P("LeftArm")[1], P("RightArm")[1]) - (opts.armpit ?? 0.05);    // the armpit
  const ySplit = yTop - 0.05;
  const band = 0.1;
  console.log("armpit at", yTop.toFixed(3), "split below", ySplit.toFixed(3));

  const nj = names.length;
  const capMaterials = new Map();
  const capMaterial = (mat) => {
    if (!capMaterials.has(mat)) capMaterials.set(mat, mat.clone().setName(`${mat.getName()}_cap`).setNormalTexture(null));
    return capMaterials.get(mat);
  };
  for (const mesh of root.listMeshes()) for (const prim of mesh.listPrimitives().slice(0, 1)) {
    const pos = prim.getAttribute("POSITION");
    const nor = prim.getAttribute("NORMAL");
    const uvs = prim.getAttribute("TEXCOORD_0");
    const n = pos.getCount();
    const sets = [];
    for (let k = 0; prim.getAttribute(`JOINTS_${k}`); k++) sets.push([prim.getAttribute(`JOINTS_${k}`), prim.getAttribute(`WEIGHTS_${k}`)]);
    // the original weights (dense)
    const W = new Float32Array(n * nj);
    const tj = [0, 0, 0, 0], tw = [0, 0, 0, 0];
    for (let i = 0; i < n; i++) for (const [ja, wa] of sets) {
      ja.getElement(i, tj); wa.getElement(i, tw);
      for (let c = 0; c < 4; c++) if (tw[c] > 0) W[i * nj + tj[c]] += tw[c];
    }
    // the same point can be several vertices (UV seams): work on welded points
    const keyMap = new Map(); const wid = new Int32Array(n); const reps = [];
    const p = [0, 0, 0];
    for (let i = 0; i < n; i++) {
      pos.getElement(i, p);
      const key = `${Math.round(p[0] * 1e5)},${Math.round(p[1] * 1e5)},${Math.round(p[2] * 1e5)}`;
      let id = keyMap.get(key);
      if (id === undefined) { id = reps.length; keyMap.set(key, id); reps.push(i); }
      wid[i] = id;
    }
    const m = reps.length;
    const idx = prim.getIndices();
    const T = idx.getCount() / 3;
    const tri = new Uint32Array(idx.getCount());
    for (let i = 0; i < tri.length; i++) tri[i] = idx.getScalar(i);
    // welded neighbours (CSR)
    const deg = new Uint32Array(m + 1);
    for (let t = 0; t < T; t++) for (let c = 0; c < 3; c++) deg[wid[tri[3 * t + c]]] += 2;
    const start = new Uint32Array(m + 1);
    for (let i = 0; i < m; i++) start[i + 1] = start[i] + deg[i];
    const fill = start.slice(0, m);
    const nb = new Uint32Array(start[m]);
    for (let t = 0; t < T; t++) for (let c = 0; c < 3; c++) {
      const a = wid[tri[3 * t + c]], b = wid[tri[3 * t + (c + 1) % 3]], d = wid[tri[3 * t + (c + 2) % 3]];
      nb[fill[a]++] = b; nb[fill[a]++] = d;
    }
    // 1. which points are arm and which are body (below the armpit, near an arm)
    const label = new Int8Array(m).fill(-1);    // -1 untouched, 0 body, 1 left arm, 2 right arm
    const nv = [0, 0, 0];
    const geoArm = new Int16Array(m).fill(-1), geoBody = new Int16Array(m).fill(-1);
    const nearArm = new Float32Array(m).fill(99);
    const facing = new Float32Array(m).fill(1);     // how much the surface faces away from the arm's bone
    let zone = 0;
    for (let w = 0; w < m; w++) {
      const i = reps[w];
      pos.getElement(i, p);
      if (p[1] >= yTop) continue;
      nor.getElement(i, nv);
      let best = null;
      for (const s of ["L", "R"]) for (const sg of armSegs[s]) {
        const [d, q] = closest(p, sg.a, sg.b);
        if (!best || d / sg.r < best.k) best = { k: d / sg.r, d, q, sg, s };
      }
      let bb = null;
      for (const sg of bodySegs) { const [d, q] = closest(p, sg.a, sg.b); if (!bb || d < bb.d) bb = { d, q, sg }; }
      geoBody[w] = bb.sg.bone;
      geoArm[w] = best.sg.bone;
      nearArm[w] = best.k;
      // what the rig says: the group with most of the weight
      const g = [0, 0, 0];
      for (let j = 0; j < nj; j++) { const v = W[i * nj + j]; if (v) g[armGroup[j] === "B" ? 0 : armGroup[j] === "L" ? 1 : 2] += v; }
      let rig = 0; for (let l = 1; l < 3; l++) if (g[l] > g[rig]) rig = l;
      if (best.k > 1.6) { label[w] = 0; continue; }
      zone++;
      const va = sub(p, best.q), vb = sub(p, bb.q);
      const da = best.d > 1e-6 ? dot(va, nv) / best.d : 1;
      const db = bb.d > 1e-6 ? dot(vb, nv) / bb.d : 1;
      const armSide = best.s === "L" ? 1 : 2;
      facing[w] = da;
      let l = rig;
      if (l !== 0 && (best.k > 1.15 || (da < -0.3 && db > 0.3))) l = 0;          // far from the arm, or the body facing it
      else if (l === 0 && best.k < 0.85 && da > 0.2 && db < -0.1) l = armSide;   // the inside of the arm, given to the body
      label[w] = l;
    }
    // smooth the labels (majority of the neighbours, a few passes)
    for (let pass = 0; pass < 4; pass++) {
      const next = label.slice();
      for (let w = 0; w < m; w++) {
        if (label[w] < 0) continue;
        const c = [0, 0, 0];
        for (let k = start[w]; k < start[w + 1]; k++) { const l = label[nb[k]]; if (l >= 0) c[l]++; }
        const total = c[0] + c[1] + c[2];
        const mine = c[label[w]];
        let top = 0; for (let l = 1; l < 3; l++) if (c[l] > c[top]) top = l;
        if (total && mine * 2 < total && c[top] * 2 > total) next[w] = top;
      }
      label.set(next);
    }
    // small islands (a scrap of sleeve left on the body, a patch of trousers taken by the hand) join the part around them
    for (let round = 0; round < 3; round++) {
      const comp = new Int32Array(m).fill(-1);
      const sizes = [];
      const stack = [];
      for (let w = 0; w < m; w++) {
        if (label[w] < 0 || comp[w] >= 0) continue;
        const id = sizes.length; let size = 0;
        comp[w] = id; stack.push(w);
        while (stack.length) {
          const x = stack.pop(); size++;
          for (let k = start[x]; k < start[x + 1]; k++) { const o = nb[k]; if (comp[o] < 0 && label[o] === label[w]) { comp[o] = id; stack.push(o); } }
        }
        sizes.push(size);
      }
      let changed = 0;
      const votes = new Map();
      for (let w = 0; w < m; w++) {
        if (comp[w] < 0 || sizes[comp[w]] >= (opts.island ?? 2500)) continue;
        for (let k = start[w]; k < start[w + 1]; k++) {
          const o = nb[k];
          if (comp[o] === comp[w] || label[o] < 0) continue;
          const v = votes.get(comp[w]) || [0, 0, 0]; v[label[o]]++; votes.set(comp[w], v);
        }
      }
      for (let w = 0; w < m; w++) {
        const v = comp[w] >= 0 && votes.get(comp[w]);
        if (!v) continue;
        let top = 0; for (let l = 1; l < 3; l++) if (v[l] > v[top]) top = l;
        if (top !== label[w]) { label[w] = top; changed++; }
      }
      if (!changed) break;
    }
    // 2. the weights of each label: only the bones of its own part (or the nearest bone if it had almost none)
    const weightsFor = (w, l) => {
      const i = reps[w];
      const out = new Float32Array(nj);
      let sum = 0;
      for (let j = 0; j < nj; j++) {
        const g = armGroup[j];
        const ok = l === 0 ? g === "B" : g === (l === 1 ? "L" : "R");
        if (ok) { out[j] = W[i * nj + j]; sum += out[j]; }
      }
      if (sum < 0.5) {
        out.fill(0);
        let bone = l === 0 ? geoBody[w] : geoArm[w];
        if (l !== 0 && armGroup[bone] !== (l === 1 ? "L" : "R")) bone = J(l === 1 ? "LeftForeArm" : "RightForeArm");
        out[bone] = 1;
        return out;
      }
      for (let j = 0; j < nj; j++) out[j] /= sum;
      return out;
    };
    const clean = new Map();     // welded point -> cleaned weights of its label
    for (let w = 0; w < m; w++) if (label[w] >= 0) clean.set(w, weightsFor(w, label[w]));
    // soften the new weights inside each part (no mixing across the cut)
    for (let pass = 0; pass < 3; pass++) {
      const next = new Map();
      for (const [w, v] of clean) {
        const acc = v.slice(); let cnt = 1;
        for (let k = start[w]; k < start[w + 1]; k++) {
          const o = nb[k];
          if (label[o] !== label[w]) continue;
          const ov = clean.get(o); if (!ov) continue;
          for (let j = 0; j < nj; j++) acc[j] += ov[j] * 0.5;
          cnt += 0.5;
        }
        for (let j = 0; j < nj; j++) acc[j] /= cnt;
        next.set(w, acc);
      }
      for (const [w, v] of next) clean.set(w, v);
    }
    // near the armpit the new weights blend into the original ones
    const finalW = (w, l, vec) => {
      const i = reps[w];
      pos.getElement(i, p);
      const t = Math.max(0, Math.min(1, (p[1] - (yTop - band)) / band));
      if (t <= 0) return vec;
      const out = new Float32Array(nj);
      for (let j = 0; j < nj; j++) out[j] = vec[j] * (1 - t) + W[i * nj + j] * t;
      return out;
    };
    // the colour of a point in the base colour texture
    const uvq = [0, 0];
    const colourAt = (i) => {
      uvs.getElement(i, uvq);
      const x = Math.min(tex.width - 1, Math.max(0, Math.floor((uvq[0] - Math.floor(uvq[0])) * tex.width)));
      const y = Math.min(tex.height - 1, Math.max(0, Math.floor((uvq[1] - Math.floor(uvq[1])) * tex.height)));
      const o = (y * tex.width + x) * tex.channels;
      return [tex.data[o], tex.data[o + 1], tex.data[o + 2]];
    };
    // the faces that joined a sleeve to the hip carry the sleeve's colour: below the belt they are not trousers.
    // They are taken away (the opening is closed below, in the colour of the trousers).
    const bridge = new Uint8Array(m);
    let trouserColour = null, sleeveColour = null;
    if (tex) {
      const median = (list) => [0, 1, 2].map((ch) => { const v = list.map((c) => c[ch]).sort((a, b) => a - b); return v[v.length >> 1]; });
      const sleeve = [], trousers = [];
      for (let w = 0; w < m; w += 7) {
        pos.getElement(reps[w], p);
        if (label[w] > 0 && p[1] > 0.75 && p[1] < 1.0 && nearArm[w] < 1) sleeve.push(colourAt(reps[w]));
        else if (label[w] === 0 && p[1] > 0.3 && p[1] < 0.75 && nearArm[w] > 1.6) trousers.push(colourAt(reps[w]));
      }
      const cs = median(sleeve), ct = median(trousers);
      trouserColour = ct;
      sleeveColour = cs;
      const yBelt = opts.belt ?? 0.84;
      let count = 0;
      for (let w = 0; w < m; w++) {
        if (label[w] !== 0 || nearArm[w] > 1.6) continue;
        pos.getElement(reps[w], p);
        if (p[1] >= yBelt) continue;
        const c = colourAt(reps[w]);
        const ds = Math.hypot(c[0] - cs[0], c[1] - cs[1], c[2] - cs[2]), dt = Math.hypot(c[0] - ct[0], c[1] - ct[1], c[2] - ct[2]);
        if (ds < dt * 0.7) { bridge[w] = 1; count++; }
      }
      console.log("sleeve colour", cs.join(","), "trousers", ct.join(","), "- sleeve-coloured points on the hips:", count);
    }
    // on the arm's side the joining faces are a thin sheet off the sleeve or the hand: far from the bone and not
    // facing out of the arm. They are taken away too.
    let fins = 0;
    for (let w = 0; w < m; w++) {
      if (label[w] <= 0 || nearArm[w] < 0.7 || facing[w] > 0.35) continue;
      pos.getElement(reps[w], p);
      if (p[1] >= ySplit) continue;
      bridge[w] = 1; fins++;
    }
    console.log("sheet points off the arms:", fins);

    // 3. split the surface where an arm was fused to the body: each part gets its own copy of the shared points
    const triLabel = new Int8Array(T);
    for (let t = 0; t < T; t++) {
      const c = [0, 0, 0]; let any = false;
      for (let k = 0; k < 3; k++) { const l = label[wid[tri[3 * t + k]]]; if (l >= 0) { c[l]++; any = true; } }
      if (!any) { triLabel[t] = -1; continue; }
      let top = 0; for (let l = 1; l < 3; l++) if (c[l] > c[top]) top = l;
      triLabel[t] = top;
      if (bridge[wid[tri[3 * t]]] && bridge[wid[tri[3 * t + 1]]] && bridge[wid[tri[3 * t + 2]]]) triLabel[t] = -2;
    }
    let dropped = 0; for (let t = 0; t < T; t++) if (triLabel[t] === -2) dropped++;
    console.log("bridge faces taken away:", dropped);
    const copies = new Map();    // `${vertex}:${label}` -> new vertex index
    const extra = [];             // [source vertex, label]
    let cut = 0;
    const splitPoints = new Set();
    for (let t = 0; t < T; t++) {
      const tl = triLabel[t];
      if (tl < 0) continue;
      for (let k = 0; k < 3; k++) {
        const v = tri[3 * t + k];
        const w = wid[v];
        if (label[w] < 0 || label[w] === tl) continue;
        pos.getElement(v, p);
        if (p[1] >= ySplit) continue;           // near the armpit the two parts stay joined
        const key = `${v}:${tl}`;
        let nvx = copies.get(key);
        if (nvx === undefined) { nvx = n + extra.length; copies.set(key, nvx); extra.push([v, tl]); splitPoints.add(w); }
        tri[3 * t + k] = nvx;
        cut++;
      }
    }
    // 4. close the openings the split leaves (where a hand or a forearm was joined to the body): a small cap of the
    //    colour of the surface around it
    const N0 = n + extra.length;
    const edges = new Map();
    for (let t = 0; t < T; t++) {
      const tl = triLabel[t];
      if (tl < 0) continue;
      for (let k = 0; k < 3; k++) {
        const a = tri[3 * t + k], b = tri[3 * t + (k + 1) % 3];
        const A = a < n ? wid[a] : wid[extra[a - n][0]], B = b < n ? wid[b] : wid[extra[b - n][0]];
        const key = `${tl}:${Math.min(A, B)}:${Math.max(A, B)}`;
        const e = edges.get(key);
        if (e) e.count++; else edges.set(key, { count: 1, tl, A, B, a, b });
      }
    }
    const nextEdge = new Map();   // `${label}:${from point}` -> edge (as it runs in its triangle)
    for (const e of edges.values()) {
      if (e.count !== 1 || !(splitPoints.has(e.A) || splitPoints.has(e.B) || bridge[e.A] || bridge[e.B])) continue;
      nextEdge.set(`${e.tl}:${e.A}`, e);
    }
    const capTris = [];
    const capRanges = [];
    const capVerts = [];         // [source vertex, uv source vertex, centre points or null]
    const used = new Set();
    let caps = 0;
    for (const [k0, e0] of nextEdge) {
      if (used.has(k0)) continue;
      const loop = [];
      let k = k0, e = e0;
      while (e && !used.has(k)) { used.add(k); loop.push(e); k = `${e.tl}:${e.B}`; e = nextEdge.get(k); }
      if (loop.length < 3) continue;
      // the centre, and one point of the loop that gives the cap its colour (the one nearest the centre)
      const c = [0, 0, 0], q = [0, 0, 0];
      for (const l of loop) { pos.getElement(l.a < n ? l.a : extra[l.a - n][0], q); c[0] += q[0]; c[1] += q[1]; c[2] += q[2]; }
      c[0] /= loop.length; c[1] /= loop.length; c[2] /= loop.length;
      // the colour: the most typical colour of the surface around the opening (two rings of points around it)
      const onLoop = new Set(loop.map((l) => l.A));
      // (rings of points around the opening, until there are enough of them)
      const ring = new Set();
      const seen = new Set(onLoop);
      let front = [...onLoop];
      for (let r = 0; r < 12 && front.length && ring.size < 60; r++) {
        const nextFront = [];
        for (const A of front) for (let kk = start[A]; kk < start[A + 1]; kk++) {
          const o = nb[kk];
          if (seen.has(o) || label[o] !== loop[0].tl) continue;
          seen.add(o); nextFront.push(o);
          if (r >= 1 && !splitPoints.has(o) && !bridge[o]) ring.add(o);
        }
        front = nextFront;
      }
      let uvFrom = loop[0].a;
      if (tex && ring.size) {
        const colour = (w) => colourAt(reps[w]);
        let cols = [...ring].map((w) => [w, colour(w)]);
        // below the belt the body is the trousers: only the points of trouser colour count
        if (loop[0].tl === 0 && c[1] < (opts.belt ?? 0.84) && trouserColour) {
          const d = (x, y) => Math.hypot(x[0] - y[0], x[1] - y[1], x[2] - y[2]);
          const only = cols.filter(([, col]) => d(col, trouserColour) < d(col, sleeveColour));
          if (only.length) cols = only;
        }
        const median = [0, 1, 2].map((ch) => { const v = cols.map((x) => x[1][ch]).sort((a, b) => a - b); return v[v.length >> 1]; });
        let bd = Infinity, bw = -1;
        for (const [w, col] of cols) { const d = Math.hypot(col[0] - median[0], col[1] - median[1], col[2] - median[2]); if (d < bd) { bd = d; bw = w; } }
        uvFrom = reps[bw];
      }
      const capOf = new Map();
      const capVertex = (v) => {
        if (!capOf.has(v)) { capOf.set(v, N0 + capVerts.length); capVerts.push([v, uvFrom, null]); }
        return capOf.get(v);
      };
      const centre = N0 + capVerts.length;
      capVerts.push([loop[0].a, uvFrom, { c, loop }]);
      const t0 = capTris.length;
      for (const l of loop) capTris.push(capVertex(l.b), capVertex(l.a), centre);
      capRanges.push([t0, capTris.length]);
      caps++;
    }
    console.log("openings closed:", caps);

    // 5. write the vertices back: 4 strongest bones each
    const N = n + extra.length + capVerts.length;
    const attrs = prim.listSemantics().filter((s) => !/^(JOINTS|WEIGHTS)_/.test(s));
    for (const sem of attrs) {
      const acc = prim.getAttribute(sem);
      const size = acc.getElementSize();
      const src = acc.getArray();
      const out = new src.constructor(N * size);
      out.set(src.subarray(0, n * size));
      extra.forEach(([v], e) => { for (let c = 0; c < size; c++) out[(n + e) * size + c] = src[v * size + c]; });
      const srcOf = (v) => (v < n ? v : extra[v - n][0]);
      capVerts.forEach(([v, uvFrom, centre], e) => {
        const o = (N0 + e) * size;
        const from = sem.startsWith("TEXCOORD") ? srcOf(uvFrom) : srcOf(v);
        for (let c = 0; c < size; c++) out[o + c] = src[from * size + c];
        if (centre && sem === "POSITION") for (let c = 0; c < 3; c++) out[o + c] = centre.c[c];
      });
      acc.setArray(out);
    }
    // the caps. UVs: spread over a few texels around their colour (a texture lookup with no spread at all leaves
    // the normal map without a direction to follow)
    {
      const uv = prim.getAttribute("TEXCOORD_0").getArray();
      const positions = prim.getAttribute("POSITION").getArray();
      capVerts.forEach(([, uvFrom, centre]) => { if (centre) centre.uv0 = [uv[uvFrom * 2], uv[uvFrom * 2 + 1]]; });
      for (const [t0, t1] of capRanges) {
        const centreV = capTris[t0 + 2];
        const info = capVerts[centreV - N0][2];
        const c0 = positions.subarray(centreV * 3, centreV * 3 + 3);
        const a = positions.subarray(capTris[t0] * 3, capTris[t0] * 3 + 3);
        const e1 = sub(a, c0); const l1 = len(e1) || 1; for (let k = 0; k < 3; k++) e1[k] /= l1;
        const fn = [0, 0, 0];
        for (let t = t0; t < t1; t += 3) {
          const pa = positions.subarray(capTris[t] * 3, capTris[t] * 3 + 3), pb = positions.subarray(capTris[t + 1] * 3, capTris[t + 1] * 3 + 3);
          const u = sub(pa, c0), w2 = sub(pb, c0);
          fn[0] += u[1] * w2[2] - u[2] * w2[1]; fn[1] += u[2] * w2[0] - u[0] * w2[2]; fn[2] += u[0] * w2[1] - u[1] * w2[0];
        }
        { const l = len(fn) || 1; for (let k = 0; k < 3; k++) fn[k] /= l; }
        const e2 = [fn[1] * e1[2] - fn[2] * e1[1], fn[2] * e1[0] - fn[0] * e1[2], fn[0] * e1[1] - fn[1] * e1[0]];
        const scale = 6 / (tex ? tex.width : 2048) / 0.15;     // ~6 texels over 15 cm: the cloth of the texture, not one flat colour
        for (let t = t0; t < t1; t++) {
          const v = capTris[t];
          const d = sub(positions.subarray(v * 3, v * 3 + 3), c0);
          uv[v * 2] = info.uv0[0] + dot(d, e1) * scale;
          uv[v * 2 + 1] = info.uv0[1] + dot(d, e2) * scale;
        }
      }
    }
    const joints = new Uint8Array(N * 4);
    const weights = new Float32Array(N * 4);
    const put = (i, vec) => {
      const top = [];
      for (let j = 0; j < nj; j++) if (vec[j] > 1e-4) top.push([j, vec[j]]);
      top.sort((a, b) => b[1] - a[1]);
      const sel = top.slice(0, 4);
      const s = sel.reduce((a, x) => a + x[1], 0) || 1;
      sel.forEach(([j, wv], c) => { joints[i * 4 + c] = j; weights[i * 4 + c] = wv / s; });
    };
    for (let i = 0; i < n; i++) {
      const w = wid[i];
      if (label[w] >= 0) put(i, finalW(w, label[w], clean.get(w)));
      else put(i, W.subarray(i * nj, (i + 1) * nj));
    }
    extra.forEach(([v, l], e) => {
      const w = wid[v];
      let vec = weightsFor(w, l);
      put(n + e, finalW(w, l, vec));
    });
    const weightOf = (v) => {        // the weights already written for a vertex (or its copy)
      const out = new Float32Array(nj);
      for (let c = 0; c < 4; c++) out[joints[v * 4 + c]] += weights[v * 4 + c];
      return out;
    };
    capVerts.forEach(([v, , centre], e) => {
      if (!centre) { put(N0 + e, weightOf(v)); return; }
      const acc = new Float32Array(nj);
      for (const l of centre.loop) { const wv = weightOf(l.a); for (let j = 0; j < nj; j++) acc[j] += wv[j]; }
      put(N0 + e, acc);
    });
    // the caps face outwards: their normals come from their own triangles
    if (capTris.length) {
      const normals = prim.getAttribute("NORMAL").getArray();
      const positions = prim.getAttribute("POSITION").getArray();
      // one normal per cap (its average direction): an even shade, like the cloth around it
      for (const [t0, t1] of capRanges) {
        const fn = [0, 0, 0];
        for (let t = t0; t < t1; t += 3) {
          const [a, b, c] = [capTris[t], capTris[t + 1], capTris[t + 2]];
          const pa = positions.subarray(a * 3, a * 3 + 3), pb = positions.subarray(b * 3, b * 3 + 3), pc = positions.subarray(c * 3, c * 3 + 3);
          const u = sub(pb, pa), w2 = sub(pc, pa);
          fn[0] += u[1] * w2[2] - u[2] * w2[1]; fn[1] += u[2] * w2[0] - u[0] * w2[2]; fn[2] += u[0] * w2[1] - u[1] * w2[0];
        }
        const l = len(fn) || 1;
        for (let t = t0; t < t1; t++) { const v = capTris[t]; for (let k = 0; k < 3; k++) normals[v * 3 + k] = fn[k] / l; }
      }
    }
    sets[0][0].setArray(joints);
    sets[0][1].setArray(weights);
    for (let k = 1; k < sets.length; k++) { prim.setAttribute(`JOINTS_${k}`, null); prim.setAttribute(`WEIGHTS_${k}`, null); }
    const kept = [];
    for (let t = 0; t < T; t++) if (triLabel[t] !== -2) kept.push(tri[3 * t], tri[3 * t + 1], tri[3 * t + 2]);
    idx.setArray(Uint32Array.from(kept));
    // the caps are their own small primitive: the same material without the normal map (a cap has no cloth
    // relief of its own, and the map's tangents would follow each of its triangles)
    if (capTris.length) {
      const capPrim = doc.createPrimitive().setMaterial(capMaterial(prim.getMaterial()));
      const buffer = root.listBuffers()[0];
      for (const sem of prim.listSemantics()) {
        const acc = prim.getAttribute(sem);
        const size = acc.getElementSize();
        const all = acc.getArray();
        capPrim.setAttribute(sem, doc.createAccessor().setType(acc.getType()).setBuffer(buffer)
          .setNormalized(acc.getNormalized()).setArray(all.slice(N0 * size, N * size)));
        acc.setArray(all.slice(0, N0 * size));
      }
      capPrim.setIndices(doc.createAccessor().setType("SCALAR").setBuffer(buffer).setArray(Uint32Array.from(capTris, (v) => v - N0)));
      mesh.addPrimitive(capPrim);
    }
    const counts = [0, 0, 0]; for (let w = 0; w < m; w++) if (label[w] >= 0) counts[label[w]]++;
    console.log(mesh.getName(), "near the arms:", zone, "points; body/left/right:", counts.join("/"), "; split points:", extra.length);
  }
}
