// Réseau de rues du Grand Lyon : itinéraires réels à vélo et à pied
// Le graphe connaît les sens uniques (pour les vélos), les escaliers et le dénivelé
// de chaque tronçon. Le coût est une « distance équivalente » en mètres de plat :
//   vélo : 1 m de montée = 20 m de plat, 1 m de descente fait gagner 4 m (au plus 30 % du tronçon)
//   pied : 1 m de montée = 8 m de plat (règle de Naismith)
// Ces constantes doivent rester identiques à scripts/prep2.py (matrice entre stations).
(function (root) {
  // types : 0 rue, 1 piste / voie verte, 2 raccord, 3 rue avec aménagement cyclable, 4 rue piétonne, 5 escalier
  const PREF = { bike: [1.0, 0.8, 1.0, 0.85, 1.6, Infinity], walk: [1, 1, 1, 1, 1, 1] };
  const UP = { bike: 20, walk: 8 }, DN = { bike: 4, walk: 0 }, DNMAX = 0.3;
  const eqLen = (mode, L, up, dn) => L + UP[mode] * up - Math.min(DN[mode] * dn, DNMAX * L);
  function Road(r) {
    this.names = r.names; this.vnode = r.vnode;
    const bin = atob(r.mat), u8 = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
    this.mat = new Uint16Array(u8.buffer);
    if (r.zg) { const zb = atob(r.zg.z), z8 = new Uint8Array(zb.length); for (let i = 0; i < zb.length; i++) z8[i] = zb.charCodeAt(i); this.zg = { ...r.zg, z: new Int16Array(z8.buffer) }; }
    this.nx = r.nx; this.ny = r.ny; const N = r.nx.length; this.N = N;
    this.E = r.e.map(e => {
      const p = [r.nx[e[0]], r.ny[e[0]]].concat(e[4], [r.nx[e[1]], r.ny[e[1]]]);
      return { a: e[0], b: e[1], L: e[2], k: e[3], p, n: e[5], o: e[6] || 0, u: e[7] || 0, d: e[8] || 0 };
    });
    this.adj = Array.from({ length: N }, () => []);
    this.E.forEach((e, i) => { this.adj[e.a].push(i); this.adj[e.b].push(i); });
    this.C = 150; this.g = new Map();
    this.E.forEach((e, i) => {
      for (let s = 0; s + 3 < e.p.length; s += 2) {
        const x0 = Math.min(e.p[s], e.p[s + 2]), x1 = Math.max(e.p[s], e.p[s + 2]), y0 = Math.min(e.p[s + 1], e.p[s + 3]), y1 = Math.max(e.p[s + 1], e.p[s + 3]);
        for (let cx = Math.floor(x0 / this.C); cx <= Math.floor(x1 / this.C); cx++) for (let cy = Math.floor(y0 / this.C); cy <= Math.floor(y1 / this.C); cy++) {
          const k = cx + ':' + cy; let a = this.g.get(k); if (!a) this.g.set(k, a = []); a.push(i * 4096 + s / 2);
        }
      }
    });
  }
  // altitude (m) d'un point, interpolée dans la grille de 100 m
  Road.prototype.z = function (x, y) {
    const g = this.zg; if (!g) return 0;
    const fx = Math.max(0, Math.min(g.nx - 1.001, (x - g.x0) / g.c)), fy = Math.max(0, Math.min(g.ny - 1.001, (y - g.y0) / g.c));
    const i = Math.floor(fx), j = Math.floor(fy), u = fx - i, v = fy - j, Z = g.z, n = g.nx;
    return ((Z[j * n + i] * (1 - u) + Z[j * n + i + 1] * u) * (1 - v) + (Z[(j + 1) * n + i] * (1 - u) + Z[(j + 1) * n + i + 1] * u) * v) / 10;
  };
  Road.prototype.bikeDist = function (j, k) { const v = this.mat[j * this.vnode.length + k]; return v === 65535 ? null : v * 10; };
  Road.prototype.snap = function (x, y) {
    let best = null;
    for (let r = 0; r <= 3 && !best; r++) {
      const c0 = Math.floor(x / this.C), d0 = Math.floor(y / this.C);
      for (let cx = c0 - r; cx <= c0 + r; cx++) for (let cy = d0 - r; cy <= d0 + r; cy++) {
        const a = this.g.get(cx + ':' + cy); if (!a) continue;
        for (const code of a) {
          const ei = Math.floor(code / 4096), s = (code % 4096) * 2, p = this.E[ei].p;
          const ax = p[s], ay = p[s + 1], dx = p[s + 2] - ax, dy = p[s + 3] - ay, l2 = dx * dx + dy * dy;
          const t = l2 ? Math.max(0, Math.min(1, ((x - ax) * dx + (y - ay) * dy) / l2)) : 0;
          const px = ax + t * dx, py = ay + t * dy, d = Math.hypot(x - px, y - py);
          if (!best || d < best.d) best = { e: ei, s, px, py, d };
        }
      }
    }
    if (!best || best.d > 600) return null;
    const p = this.E[best.e].p; let da = 0;
    for (let s = 0; s < best.s; s += 2) da += Math.hypot(p[s + 2] - p[s], p[s + 3] - p[s + 1]);
    da += Math.hypot(best.px - p[best.s], best.py - p[best.s + 1]);
    const tot = this.lenOf(p);
    const k = this.E[best.e].L / (tot || 1);
    best.da = da * k; best.db = Math.max(0, (tot - da) * k);
    best.toA = [[best.px, best.py]]; for (let s = best.s; s >= 0; s -= 2) best.toA.push([p[s], p[s + 1]]);
    best.toB = [[best.px, best.py]]; for (let s = best.s + 2; s < p.length; s += 2) best.toB.push([p[s], p[s + 1]]);
    return best;
  };
  Road.prototype.lenOf = function (p) { let L = 0; for (let s = 0; s + 3 < p.length; s += 2) L += Math.hypot(p[s + 2] - p[s], p[s + 3] - p[s + 1]); return L; };
  // coût, distance équivalente et montée pour parcourir la fraction f d'un tronçon, de a vers b (fwd) ou l'inverse
  Road.prototype.cost = function (e, fwd, mode, f) {
    const L = e.L * f, up = (fwd ? e.u : e.d) * f, dn = (fwd ? e.d : e.u) * f;
    let pref = PREF[mode][e.k];
    if (mode === 'bike' && ((e.o === 1 && !fwd) || (e.o === 2 && fwd))) pref = Infinity; // sens interdit
    if (pref === Infinity && f < 1) pref = 3; // bout de tronçon au départ ou à l'arrivée : on pousse le vélo
    const q = eqLen(mode, L, up, dn);
    return { c: pref === Infinity ? Infinity : q * pref, q, up, L };
  };
  Road.prototype.route = function (from, to, mode) {
    const A = this.snap(from[0], from[1]), B = this.snap(to[0], to[1]);
    if (!A || !B) return null;
    const E = this.E, N = this.N;
    if (A.e === B.e) {
      const e = E[A.e], p = e.p;
      const pts = [[A.px, A.py]]; if (A.s <= B.s) for (let s = A.s + 2; s <= B.s; s += 2) pts.push([p[s], p[s + 1]]); else for (let s = A.s; s > B.s; s -= 2) pts.push([p[s], p[s + 1]]);
      pts.push([B.px, B.py]);
      const m = Math.abs(A.da - B.da), x = this.cost(e, B.da >= A.da, mode, Math.min(1, m / (e.L || 1)));
      if (isFinite(x.c) || mode === 'walk') return { m: m + A.d + B.d, q: x.q + A.d + B.d, up: x.up, pts: [from].concat(pts, [to]), names: [[e.n, m]] };
    }
    const cost = new Float64Array(N).fill(Infinity), len = new Float64Array(N), eq = new Float64Array(N), up = new Float64Array(N), prev = new Int32Array(N).fill(-1);
    const heap = []; const push = (c, u) => { heap.push([c, u]); let i = heap.length - 1; while (i > 0) { const q = (i - 1) >> 1; if (heap[q][0] <= heap[i][0]) break; [heap[q], heap[i]] = [heap[i], heap[q]]; i = q; } };
    const pop = () => { const t = heap[0], l = heap.pop(); if (heap.length) { heap[0] = l; let i = 0; for (;;) { const a = 2 * i + 1, b = a + 1; let m = i; if (a < heap.length && heap[a][0] < heap[m][0]) m = a; if (b < heap.length && heap[b][0] < heap[m][0]) m = b; if (m === i) break; [heap[m], heap[i]] = [heap[i], heap[m]]; i = m; } } return t; };
    const ea = E[A.e], eb = E[B.e];
    // départ : du point projeté vers chaque bout du tronçon
    const sa = this.cost(ea, false, mode, A.da / (ea.L || 1)), sb = this.cost(ea, true, mode, A.db / (ea.L || 1));
    const seed = (u, x, m) => { if (x.c < cost[u]) { cost[u] = x.c; len[u] = m; eq[u] = x.q; up[u] = x.up; push(x.c, u); } };
    seed(ea.a, sa, A.da); seed(ea.b, sb, A.db);
    // arrivée : depuis chaque bout du tronçon d'arrivée vers le point projeté
    const ta = this.cost(eb, true, mode, B.da / (eb.L || 1)), tb = this.cost(eb, false, mode, B.db / (eb.L || 1));
    let best = Infinity, end = -1;
    while (heap.length) {
      const [c, u] = pop(); if (c > cost[u]) continue; if (c >= best) break;
      if (u === eb.a && c + ta.c < best) { best = c + ta.c; end = u; }
      if (u === eb.b && c + tb.c < best) { best = c + tb.c; end = u; }
      for (const ei of this.adj[u]) {
        const e = E[ei], fwd = e.a === u, v = fwd ? e.b : e.a, x = this.cost(e, fwd, mode, 1), nc = c + x.c;
        if (nc < cost[v]) { cost[v] = nc; len[v] = len[u] + e.L; eq[v] = eq[u] + x.q; up[v] = up[u] + x.up; prev[v] = ei; push(nc, v); }
      }
    }
    if (end < 0) return null;
    const chain = []; let u = end;
    while (prev[u] !== -1) { const e = E[prev[u]]; chain.push([prev[u], u]); u = e.a === u ? e.b : e.a; }
    chain.reverse();
    const pts = [from, [A.px, A.py]].concat((u === ea.a ? A.toA : A.toB).slice(1));
    const names = [[ea.n, u === ea.a ? A.da : A.db]];
    for (const [ei, to] of chain) {
      const e = E[ei], p = e.p, fwd = e.b === to;
      if (fwd) for (let s = 2; s < p.length; s += 2) pts.push([p[s], p[s + 1]]); else for (let s = p.length - 4; s >= 0; s -= 2) pts.push([p[s], p[s + 1]]);
      names.push([e.n, e.L]);
    }
    const tail = (end === eb.a ? B.toA : B.toB).slice().reverse(); pts.push(...tail.slice(1), to);
    names.push([eb.n, end === eb.a ? B.da : B.db]);
    const t = end === eb.a ? ta : tb;
    return { m: len[end] + (end === eb.a ? B.da : B.db) + A.d + B.d, q: eq[end] + t.q + A.d + B.d, up: up[end] + t.up, pts, names };
  };
  // grandes rues empruntées, dans l'ordre
  Road.prototype.streets = function (names, min) {
    const out = [];
    for (const [n, l] of names) { const s = this.names[n]; if (!s) continue; const last = out[out.length - 1]; if (last && last[0] === s) last[1] += l; else out.push([s, l]); }
    const m = new Map(); for (const [s, l] of out) m.set(s, (m.get(s) || 0) + l);
    const seen = new Set(); return out.filter(([s]) => m.get(s) >= min && !seen.has(s) && seen.add(s)).map(([s]) => s);
  };
  root.Road = Road;
})(typeof window !== 'undefined' ? window : globalThis);
