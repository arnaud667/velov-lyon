// Moteur d'itinéraire multimodal TCL + Vélo'v (modèle à fréquences, Dijkstra)
(function (root) {
  function Router(data) {
    const S = data.stops, V = data.vel, P = data.pats;
    this.S = S; this.V = V; this.P = P; this.lines = data.lines;
    this.NS = S.length; this.NV = V.length;
    this.O = this.NS + this.NV; this.D = this.O + 1; this.R0 = this.O + 2;
    this.off = []; let n = 0;
    for (const p of P) { this.off.push(n); n += p.s.length; }
    this.N = this.R0 + n;
    this.ridePat = new Int32Array(n); this.rideIdx = new Int32Array(n);
    P.forEach((p, pi) => p.s.forEach((_, k) => { this.ridePat[this.off[pi] + k] = pi; this.rideIdx[this.off[pi] + k] = k; }));
    this.byStop = S.map(() => []);
    P.forEach((p, pi) => p.s.forEach((s, k) => { if (k < p.s.length - 1) this.byStop[s].push([pi, k]); }));
    this.C = 400; this.gS = new Map(); this.gV = new Map();
    S.forEach((s, i) => this._add(this.gS, s[1], s[2], i));
    V.forEach((v, j) => this._add(this.gV, v[2], v[3], j));
  }
  Router.prototype._add = function (g, x, y, i) {
    const k = Math.floor(x / this.C) + ':' + Math.floor(y / this.C);
    (g.get(k) || g.set(k, []).get(k)).push(i);
  };
  Router.prototype.near = function (g, x, y, r, X, Y) {
    const out = [], c0 = Math.floor((x - r) / this.C), c1 = Math.floor((x + r) / this.C);
    const d0 = Math.floor((y - r) / this.C), d1 = Math.floor((y + r) / this.C);
    for (let cx = c0; cx <= c1; cx++) for (let cy = d0; cy <= d1; cy++) {
      const a = g.get(cx + ':' + cy); if (!a) continue;
      for (const i of a) { const d = Math.hypot(X(i) - x, Y(i) - y); if (d <= r) out.push([i, d]); }
    }
    return out;
  };
  Router.prototype.xy = function (u) {
    if (u < this.NS) return [this.S[u][1], this.S[u][2]];
    if (u < this.O) { const v = this.V[u - this.NS]; return [v[2], v[3]]; }
    if (u === this.O) return this.o; if (u === this.D) return this.d;
    const pi = this.ridePat[u - this.R0], k = this.rideIdx[u - this.R0], s = this.S[this.P[pi].s[k]];
    return [s[1], s[2]];
  };
  // opts: {transit, bike, walkSpeed (km/h), bikeSpeed, transferPen (min), useAvail, maxWalk (m)}
  Router.prototype.route = function (o, d, opts) {
    this.o = o; this.d = d;
    const S = this.S, V = this.V, P = this.P, NS = this.NS, O = this.O, D = this.D, R0 = this.R0;
    const wm = opts.walkSpeed * 1000 / 60 / 1.25, bm = opts.bikeSpeed * 1000 / 60, road = opts.road;
    const maxWalk = opts.maxWalk || 1200, tW = 400;
    const dist = new Float64Array(this.N).fill(Infinity), prev = new Int32Array(this.N).fill(-1), kind = new Uint8Array(this.N);
    const heap = []; // [cost, node]
    const push = (c, u) => { heap.push([c, u]); let i = heap.length - 1; while (i > 0) { const p = (i - 1) >> 1; if (heap[p][0] <= heap[i][0]) break; [heap[p], heap[i]] = [heap[i], heap[p]]; i = p; } };
    const pop = () => { const t = heap[0], l = heap.pop(); if (heap.length) { heap[0] = l; let i = 0; for (;;) { let a = 2 * i + 1, b = a + 1, m = i; if (a < heap.length && heap[a][0] < heap[m][0]) m = a; if (b < heap.length && heap[b][0] < heap[m][0]) m = b; if (m === i) break; [heap[m], heap[i]] = [heap[i], heap[m]]; i = m; } } return t; };
    const relax = (u, v, c, k) => { const nc = dist[u] + c; if (nc < dist[v] - 1e-9) { dist[v] = nc; prev[v] = u; kind[v] = k; push(nc, v); } };
    // marche : distance à vol d'oiseau x1,25 + 8 m par mètre de montée (si l'altitude est connue)
    const zOf = road && road.zg ? (x, y) => road.z(x, y) : null;
    const walkMin = (x, y, X, Y, d) => (zOf ? d + 8 * Math.max(0, zOf(X, Y) - zOf(x, y)) : d) / wm;
    const sx = i => S[i][1], sy = i => S[i][2], vx = j => V[j][2], vy = j => V[j][3];
    const canTake = j => !opts.useAvail || V[j][4] > 0, canDock = j => !opts.useAvail || V[j][5] > 0;
    // K: 1 walk, 2 board, 3 ride, 4 alight, 5 bike
    dist[O] = 0; push(0, O);
    while (heap.length) {
      const [c, u] = pop(); if (c > dist[u]) continue; if (u === D) break;
      const [x, y] = this.xy(u);
      const lastWalk = kind[u] === 1;
      if (u >= R0) {
        const r = u - R0, pi = this.ridePat[r], k = this.rideIdx[r], p = P[pi];
        if (k < p.s.length - 1) relax(u, u + 1, p.t[k], 3);
        if (k > 0) relax(u, p.s[k], 0, 4);
        continue;
      }
      const isO = u === O, isV = u >= NS && u < O;
      // walk to destination
      const dd = Math.hypot(this.d[0] - x, this.d[1] - y);
      if (dd <= (isO ? 1e9 : maxWalk)) relax(u, D, walkMin(x, y, this.d[0], this.d[1], dd), 1);
      if (!lastWalk || isO) {
        const r = isO ? maxWalk : tW;
        if (opts.transit) for (const [i, dm] of this.near(this.gS, x, y, r, sx, sy)) if (i !== u) relax(u, i, walkMin(x, y, S[i][1], S[i][2], dm) + (isO ? 0 : 0.5), 1);
        if (opts.bike) for (const [j, dm] of this.near(this.gV, x, y, isO ? maxWalk : tW, vx, vy)) if (NS + j !== u) relax(u, NS + j, walkMin(x, y, V[j][2], V[j][3], dm), 1);
      }
      if (u < NS && opts.transit) {
        for (const [pi, k] of this.byStop[u]) relax(u, R0 + this.off[pi] + k, P[pi].h / 2 + opts.transferPen, 2);
      }
      if (isV && kind[u] !== 5 && canTake(u - NS)) {
        for (let j = 0; j < V.length; j++) {
          if (j === u - NS || !canDock(j)) continue;
          const dl = Math.hypot(V[j][2] - x, V[j][3] - y); if (dl < 300 || dl > opts.maxBike) continue;
          const dm = (road && road.bikeDist(u - NS, j)) || dl * 1.3; if (dm > opts.maxBike * 1.3) continue;
          relax(u, NS + j, 1.5 + dm / bm, 5);
        }
      }
    }
    if (!isFinite(dist[D])) return null;
    const path = []; for (let u = D; u !== -1; u = prev[u]) path.push(u); path.reverse();
    return this.legs(path, dist, kind, wm);
  };
  Router.prototype.name = function (u) {
    if (u === this.O) return 'Départ'; if (u === this.D) return 'Arrivée';
    if (u < this.NS) return this.S[u][0];
    if (u < this.O) return 'Station Vélo\'v ' + this.V[u - this.NS][0];
    return this.S[this.P[this.ridePat[u - this.R0]].s[this.rideIdx[u - this.R0]]][0];
  };
  Router.prototype.legs = function (path, dist, kind, wm) {
    const legs = [];
    for (let i = 1; i < path.length; i++) {
      const u = path[i - 1], v = path[i], k = kind[v], dt = dist[v] - dist[u];
      const last = legs[legs.length - 1];
      if (k === 1) {
        const dm = Math.hypot(this.xy(v)[0] - this.xy(u)[0], this.xy(v)[1] - this.xy(u)[1]) * 1.25;
        if (last && last.t === 'walk') { last.to = v; last.min += dt; last.m += dm; last.pts.push(this.xy(v)); }
        else legs.push({ t: 'walk', from: u, to: v, min: dt, m: dm, pts: [this.xy(u), this.xy(v)] });
      } else if (k === 2) {
        const pi = this.ridePat[v - this.R0], p = this.P[pi];
        legs.push({ t: 'ride', line: p.k, dir: p.d, from: u, to: u, wait: p.h / 2, min: 0, stops: 0, pts: [this.xy(u)], hw: p.h });
      } else if (k === 3) { last.min += dt; last.stops++; last.pts.push(this.xy(v)); }
      else if (k === 4) { last.to = v; }
      else if (k === 5) {
        const dm = Math.hypot(this.xy(v)[0] - this.xy(u)[0], this.xy(v)[1] - this.xy(u)[1]) * 1.3;
        legs.push({ t: 'bike', from: u, to: v, min: dt, m: dm, pts: [this.xy(u), this.xy(v)] });
      }
    }
    const out = legs.filter(l => !(l.t === 'walk' && l.min < 0.05));
    const total = out.reduce((a, l) => a + l.min + (l.wait || 0), 0);
    return { total, cost: dist[this.D], legs: out };
  };
  root.Router = Router;
})(typeof window !== 'undefined' ? window : globalThis);
