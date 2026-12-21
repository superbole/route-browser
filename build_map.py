"""Write ~/.route-browser/routes.html from the fetch.py cache.

One self-contained page: every cached ride and run drawn faintly (runs start unticked) on an OSM map, an A-to-B search (rides
that passed within a radius of A and later of B), and filters (dates, ride type, home loops).

    python build_map.py              # build the page
    python build_map.py --self-test  # route library, stretch finder and A-to-B matcher on made-up tracks (needs node)

The page embeds your tracks, so it stays on your computer: never publish or upload it.
The matcher lives in MATCHER_JS below; the self-test runs that same string under node.
"""
import argparse
import base64
import datetime as dt
import gzip
import html
import json
import math
import subprocess
import sys
from pathlib import Path

import loops

HOME = Path.home() / ".route-browser"  # outside every checkout, beside the cache (as in fetch.py)
CACHE, OUT, STATUS, ROADS = HOME / "cache", HOME / "routes.html", HOME / "fetch_status.json", HOME / "roads.json"
BROKEN_M_KM = 80  # up+down metres per km (125-m steps) above which a ride's heights are dropped
LEAFLET = "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4"


def encode(r):
    """Cache record -> compact page record. lat/lon/t/d are delta-coded ints (lat/lon in 1e-5 deg)."""
    tr = r["track"]
    lat = [round(x * 1e5) for x in tr["lat"]]
    lon = [round(x * 1e5) for x in tr["lon"]]
    d, acc = [], 0.0  # fill missing distance from geometry
    for k, v in enumerate(tr["d"]):
        if v is None:
            if k:
                p, q = math.radians(tr["lat"][k - 1]), math.radians(tr["lat"][k])
                acc += 6371000 * math.hypot(q - p, math.radians(tr["lon"][k] - tr["lon"][k - 1]) * math.cos(p))
            v = round(acc)
        acc = v
        d.append(v)
    delta = lambda xs: [b - a for a, b in zip([0] + xs, xs)]  # noqa: E731
    out = {"id": r["activityId"], "n": r["activityName"], "s": r["startTimeLocal"], "y": r["type"],
           "km": round((r["distance"] or d[-1]) / 1000, 1), "mv": round(r["movingDuration"] or r["duration"] or 0),
           "hr": r.get("averageHR"), "w": r.get("avgPower"),
           "la": delta(lat), "lo": delta(lon), "t": delta(tr["t"]), "d": delta(d)}
    for k in ("hr", "pw"):
        if any(v is not None for v in tr[k]):
            out["s" + k] = tr[k]
    alt = tr.get("alt") or []
    if any(v is not None for v in alt):  # whole metres, gaps held at the last height: +9% page; the page smooths over 125 m
        last, el = next(v for v in alt if v is not None), []
        for v in alt:
            last = last if v is None else v
            el.append(round(last))
        pts, nxt = [], 0  # heights every 125 m: real rides climb up to ~40 m/km in total, broken ones drift 80+ (B7)
        for e, x in zip(el, d):
            if x >= nxt:
                pts.append(e)
                nxt = x + 125
        if sum(abs(b - a) for a, b in zip(pts, pts[1:])) / max(d[-1] / 1000, 0.1) <= BROKEN_M_KM:
            out["al"] = delta(el)
    return out


MATCHER_JS = r"""
function decode(r) {  // undo the delta coding from build_map.encode
  const cum = (xs, s) => { let a = 0; return xs.map(x => (a += x) * s); };
  r.lat = cum(r.la, 1e-5); r.lon = cum(r.lo, 1e-5); r.tt = cum(r.t, 1); r.dd = cum(r.d, 1);
  if (r.al) r.ele = cum(r.al, 1);
  return r;
}
function dist(la1, lo1, la2, lo2) {  // metres, equirectangular: fine at these scales
  const x = (lo2 - lo1) * Math.cos((la1 + la2) * Math.PI / 360) * 111320, y = (la2 - la1) * 110540;
  return Math.hypot(x, y);
}
function passes(r, P, rad) {  // index of the closest point in each separate pass through the circle
  const out = []; let best = -1, bestD = Infinity;
  for (let k = 0; k < r.lat.length; k++) {
    const m = dist(r.lat[k], r.lon[k], P[0], P[1]);
    if (m <= rad) { if (m < bestD) { best = k; bestD = m; } }
    else if (best >= 0) { out.push(best); best = -1; bestD = Infinity; }
  }
  if (best >= 0) out.push(best);
  return out;
}
function matchDir(r, A, B, rad) {  // first B pass that has an A pass before it, with the latest such A
  const pa = passes(r, A, rad), pb = passes(r, B, rad);
  for (const j of pb) {
    const before = pa.filter(i => i < j);
    if (before.length) return {i: before[before.length - 1], j};
  }
  return null;
}
function matchAB(r, A, B, rad, either) {
  const m = matchDir(r, A, B, rad);
  if (m || !either) return m;
  const b = matchDir(r, B, A, rad);
  return b && {i: b.i, j: b.j, rev: true};
}
function via(r, i, j, P, rad) {  // did the matched stretch i..j pass within rad of P
  if (P) for (let k = i; k <= j; k++) if (dist(r.lat[k], r.lon[k], P[0], P[1]) <= rad) return true;
  return false;
}
function wayOf(r, m, C, D, rad) {  // which way an A-to-B match went: by C, by D, both or neither; the other direction apart
  const c = via(r, m.i, m.j, C, rad), d = via(r, m.i, m.j, D, rad);
  return (m.rev ? '↩ ' : '') + (c && d ? 'C and D' : c ? 'C' : d ? 'D' : 'Other');
}
const median = xs => { const v = xs.filter(x => x != null).sort((a, b) => a - b), n = v.length;
  return n ? (n % 2 ? v[n >> 1] : (v[n / 2 - 1] + v[n / 2]) / 2) : null; };
function wayStats(xs) {  // one row per way, fastest median moving time first; medians, so one odd ride does not move it
  const by = new Map(); xs.forEach(x => by.set(x.g, [...(by.get(x.g) || []), x]));
  return [...by].map(([g, v]) => { const md = k => median(v.map(x => x[k]));
    return {g, n: v.length, mov: md('mov'), best: Math.min(...v.map(x => x.mov)), el: md('el'), m: md('m'), kmh: md('kmh'), w: md('w'), hr: md('hr')};
  }).sort((a, b) => a.mov - b.mov);
}
function segStats(r, i, j) {  // time-weighted averages; gaps over 30 s count as stops
  let mov = 0, hw = 0, ht = 0, pw = 0, pt = 0;
  for (let k = i + 1; k <= j; k++) {
    const dt = r.tt[k] - r.tt[k - 1];
    if (dt > 30) continue;
    mov += dt;
    if (r.shr && r.shr[k] != null) { hw += r.shr[k] * dt; ht += dt; }
    if (r.spw && r.spw[k] != null) { pw += r.spw[k] * dt; pt += dt; }
  }
  return {el: r.tt[j] - r.tt[i], mov, m: r.dd[j] - r.dd[i],
          hr: ht ? Math.round(hw / ht) : null, w: pt ? Math.round(pw / pt) : null};
}
function stretches(r, x, lvl, share, minS, maxS = Infinity) {  // no-stop runs on route x's medoid r (loops.py writes x.sh)
  const sh = x.sh[lvl], n = sh.length, out = [];
  const mov = (i, j) => { let s = 0; for (let k = i + 1; k <= j; k++) { const dt = r.tt[k] - r.tt[k - 1]; if (dt <= 30) s += dt; } return s; };
  const push = (i, j) => {
    const s = mov(i, j), a = x.alt[i], b = x.alt[j], m = r.dd[j] - r.dd[i];
    if (s >= minS && s <= maxS) out.push({i, j, s, km: +(r.dd[i] / 1000).toFixed(1), len: +(m / 1000).toFixed(1), long: s >= 1200, at: mov(0, i),
                             g: a != null && b != null && m > 0 ? +((b - a) / m * 100).toFixed(1) : null});
  };
  let st = null;
  for (let k = 0; k < n; k++) {
    const stop = k === 0 || k === n - 1 || sh[k] >= share;
    if (!stop && st === null) st = k;
    else if (stop && st !== null) { push(st, k - 1); st = null; }
  }
  const total = mov(0, n - 1), last = out[out.length - 1];
  out.warm = out.length ? out[0].at : null; out.home = last ? total - last.at - last.s : null;
  return out;
}
// route builder: your rides as a road graph. A node is a ~50 m cell AND a direction of travel (rides within 30 degrees of
// each other share it) AND a line on the ground (within SIDE m to the left or right); an edge joins two nodes a ride went between, costing your mean moving time over every ride that did.
// So a leg can join pieces of different rides, but turns only where a ride turned: a bridge over a road you also rode, or
// the other carriageway, shares the cell but not the direction, so it is never a junction.
// ponytail: two roads going the same way under SIDE m apart (a cycle lane, a slip road's start) still join; GPS cannot tell them apart
const SIDE = 10;
const ckey = (a, b) => (a + 4e5) * 2e6 + b + 8e5;  // cell indexes at 1/2000 degree, packed into one number
const turn = (a, b) => Math.abs(((a - b) % 360 + 540) % 360 - 180);  // degrees between two headings
function heads(r) {  // direction of travel at each point, from about 20 m back to 20 m ahead
  const n = r.lat.length, h = new Float64Array(n);
  for (let k = 0, i = 0, j = 0; k < n; k++) {
    while (r.dd[k] - r.dd[i + 1] >= 20) i++;
    j = Math.max(j, k); while (j < n - 1 && r.dd[j] - r.dd[k] < 20) j++;
    h[k] = Math.atan2((r.lon[j] - r.lon[i]) * Math.cos(r.lat[k] * Math.PI / 180), r.lat[j] - r.lat[i]) * 180 / Math.PI;
  }
  return h;
}
const flip = r => { const T = r.tt[r.tt.length - 1], D = r.dd[r.dd.length - 1];  // the same ride, ridden backwards
  return {lat: [...r.lat].reverse(), lon: [...r.lon].reverse(), tt: r.tt.map(t => T - t).reverse(), dd: r.dd.map(d => D - d).reverse()}; };
function graph(rides, either) {
  const id = new Map(), la = [], lo = [], hd = [], a0 = [], o0 = [], cnt = [], adj = [];
  // an edge: total moving time, rides, metres, and the first ride's own points i..j, which is what gets drawn
  const add = (u, v, s, m, r, i, j) => { const e = adj[u].get(v); if (e) { e[0] += s; e[1]++; } else adj[u].set(v, [s, 1, m, r, i, j]); };
  const node = (key, h, a, o) => { let c = id.get(key), best = -1, near = SIDE; if (!c) id.set(key, c = []);
    for (const u of c) if (turn(hd[u], h) <= 30) { const t = hd[u] * Math.PI / 180;  // metres to the side of the line u was first ridden on
      const off = Math.abs((o - o0[u]) * Math.cos(a * Math.PI / 180) * 111320 * Math.cos(t) - (a - a0[u]) * 110540 * Math.sin(t));
      if (off <= near) { near = off; best = u; } }
    if (best >= 0) return best;
    const u = la.length; c.push(u); la.push(0); lo.push(0); hd.push(h); a0.push(a); o0.push(o); cnt.push(0); adj.push(new Map()); return u; };
  for (const r of either ? rides.flatMap(r => [r, flip(r)]) : rides) {
    const h = heads(r);
    let prev = -1, pk = -1, u = -1, s0 = 0, m0 = 0, k0 = 0, mv = 0;
    for (let k = 0; k < r.lat.length; k++) {
      if (k) { const dt = r.tt[k] - r.tt[k - 1], m = dist(r.lat[k - 1], r.lon[k - 1], r.lat[k], r.lon[k]); if (dt <= 30) mv += dt;  // moving time: gaps over 30 s are stops
        if (m > 500 || dt > 30 && m > 60) prev = pk = -1; }  // a GPS jump, or moved on with the watch paused: no edge across it (it would cost no time)
      const key = ckey(Math.round(r.lat[k] * 2000), Math.round(r.lon[k] * 2000));
      if (key !== pk) {  // entered a new cell: the edge costs the time and distance since entering the last one
        u = node(key, h[k], r.lat[k], r.lon[k]); pk = key;
        if (prev >= 0 && prev !== u) add(prev, u, mv - s0, r.dd[k] - m0, r, k0, k);
        prev = u; s0 = mv; m0 = r.dd[k]; k0 = k;
      }
      la[u] += r.lat[k]; lo[u] += r.lon[k]; cnt[u]++;
    }
  }
  for (let u = 0; u < la.length; u++) { la[u] /= cnt[u]; lo[u] /= cnt[u]; }
  return {id, la, lo, adj};
}
function snap(G, P, rad) {  // the nodes within 25 m of the nearest one to P (any direction), nearest first; [] if none within rad
  const a = Math.round(P[0] * 2000), b = Math.round(P[1] * 2000);
  const wa = Math.ceil(rad / 55), wb = Math.ceil(rad / (55 * Math.cos(P[0] * Math.PI / 180))), near = [];
  for (let i = a - wa; i <= a + wa; i++) for (let j = b - wb; j <= b + wb; j++)
    for (const u of G.id.get(ckey(i, j)) || []) { const d = dist(P[0], P[1], G.la[u], G.lo[u]); if (d <= rad) near.push([d, u]); }
  near.sort((x, y) => x[0] - y[0]);
  return near.filter(x => x[0] <= near[0][0] + 25).map(x => x[1]);
}
function fastest(G, S, T, pen) {  // Dijkstra on mean moving time from any of S to any of T; pen makes used edges dearer
  const n = G.la.length, d = new Float64Array(n).fill(Infinity), from = new Int32Array(n).fill(-1), h = [], goal = new Set(T);
  const swap = (i, j) => { const x = h[i]; h[i] = h[j]; h[j] = x; };
  const push = (c, u) => { h.push([c, u]);
    for (let i = h.length - 1; i;) { const p = (i - 1) >> 1; if (h[p][0] <= h[i][0]) break; swap(p, i); i = p; } };
  const pop = () => { const top = h[0], last = h.pop();
    if (h.length) { h[0] = last;
      for (let i = 0;;) { const l = 2 * i + 1, r = l + 1; let m = i;
        if (l < h.length && h[l][0] < h[m][0]) m = l; if (r < h.length && h[r][0] < h[m][0]) m = r;
        if (m === i) break; swap(m, i); i = m; } }
    return top; };
  for (const s of S) { d[s] = 0; push(0, s); }
  let t = -1;
  while (h.length) {
    const [c, u] = pop();
    if (c > d[u]) continue;
    if (goal.has(u)) { t = u; break; }
    for (const [v, e] of G.adj[u]) { const w = c + e[0] / e[1] * (pen.get(u * n + v) || 1);
      if (w < d[v]) { d[v] = w; from[v] = u; push(w, v); } }
  }
  if (t < 0) return null;
  const p = [t]; while (from[p[p.length - 1]] >= 0) p.push(from[p[p.length - 1]]);
  return p.reverse();
}
function ways(G, S, T, n) {  // the fastest way, then up to n-1 others: re-run with used edges 1.5x dearer, keep what differs
  const N = G.la.length, pen = new Map(), out = [];
  for (let k = 0; k < 2 * n && out.length < n; k++) {
    const p = fastest(G, S, T, pen);
    if (!p) break;
    let mov = 0, m = 0;
    const at = u => [G.la[u], G.lo[u]], ll = [at(p[0])], ts = [0];  // ts: seconds at each point. Drawn along the rides' own points, not from cell to cell
    for (let i = 1; i < p.length; i++) { const e = G.adj[p[i - 1]].get(p[i]), key = p[i - 1] * N + p[i];
      for (let q = e[4] + 1; q <= e[5]; q++) { ll.push([e[3].lat[q], e[3].lon[q]]); ts.push(mov + e[0] / e[1] * (q - e[4]) / (e[5] - e[4])); }
      mov += e[0] / e[1]; m += e[2]; pen.set(key, (pen.get(key) || 1) * 1.5); }
    if (out.length && mov > 1.5 * out[0].mov) continue;  // ponytail: half as slow again is a detour, not a choice
    if (out.every(o => { let c = 0; p.forEach(u => c += o.set.has(u)); return c / p.length < .7; }))
      out.push({mov, m, set: new Set(p), ll: [...ll, at(p[p.length - 1])], ts: [...ts, mov]});
  }
  return out;
}
// a built route as a Garmin course: its points with whole seconds (at your average times, for the Virtual Partner) and metres.
// No heights (Garmin Connect adds its own on import): each piece comes from another ride, and two rides' altimeters can be far apart (p90 of the step where pieces join: 95 m)
function courseOf(opts) {
  const P = []; let t0 = 0, d = 0;
  for (const o of opts) { o.ll.forEach(([la, lo], i) => { const q = P[P.length - 1], s = q ? dist(q.la, q.lo, la, lo) : 0;
      if (q && s < 1) return;
      d += s; P.push({la, lo, d, t: Math.max(Math.round(t0 + o.ts[i]), q ? q.t + 1 : 0)}); }); t0 += o.mov; }
  return P;
}
function tcxCourse(name, P, at) {  // at: ms since 1970, the made-up start
  const e = P[P.length - 1], pos = (n, p) => `<${n}><LatitudeDegrees>${p.la.toFixed(6)}</LatitudeDegrees><LongitudeDegrees>${p.lo.toFixed(6)}</LongitudeDegrees></${n}>`;
  return '<?xml version="1.0" encoding="UTF-8"?>\n<TrainingCenterDatabase xmlns="http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2"><Courses><Course>' +
    `<Name>${name.replace(/[<>&]/g, c => `&#${c.charCodeAt(0)};`)}</Name><Lap><TotalTimeSeconds>${e.t}</TotalTimeSeconds><DistanceMeters>${e.d.toFixed(1)}</DistanceMeters>` +
    pos('BeginPosition', P[0]) + pos('EndPosition', e) + '<Intensity>Active</Intensity></Lap><Track>' +
    P.map(p => `<Trackpoint><Time>${new Date(at + p.t * 1000).toISOString()}</Time>${pos('Position', p)}<DistanceMeters>${p.d.toFixed(1)}</DistanceMeters></Trackpoint>`).join('\n') +
    '</Track></Course></Courses></TrainingCenterDatabase>';
}
function fitCourse(name, P, at) {  // developer.garmin.com/fit/file-types/course: file id, course, lap, timer start, records, timer stop
  const out = [], put = (v, n) => { for (let k = 0; k < n; k++) out.push(v >> 8 * k & 255); };  // little-endian
  const crc = b => b.reduce((c, x) => { c ^= x; for (let k = 0; k < 8; k++) c = c & 1 ? c >> 1 ^ 0xA001 : c >> 1; return c; }, 0);
  const ENUM = [1, 0], U16 = [2, 0x84], U32 = [4, 0x86], S32 = [4, 0x85], U32Z = [4, 0x8C], text = [...new TextEncoder().encode(name), 0];
  const def = (loc, global, fs) => { out.push(0x40 | loc, 0, 0); put(global, 2); out.push(fs.length); fs.forEach(([n, [size, type]]) => out.push(n, size, type));
    return (...v) => { out.push(loc); fs.forEach(([, [size]], k) => Array.isArray(v[k]) ? out.push(...v[k]) : put(v[k], size)); }; };
  const t = Math.round(at / 1000) - 631065600, semi = x => Math.round(x * 2 ** 31 / 180), e = P[P.length - 1];  // FIT counts from 1989-12-31
  def(0, 0, [[0, ENUM], [1, U16], [2, U16], [4, U32], [3, U32Z]])(6, 255, 0, t, t);
  def(1, 31, [[5, [text.length, 7]], [4, ENUM]])(text, 2);
  def(2, 19, [[253, U32], [2, U32], [7, U32], [8, U32], [3, S32], [4, S32], [5, S32], [6, S32], [9, U32]])(
    t + e.t, t, e.t * 1000, e.t * 1000, semi(P[0].la), semi(P[0].lo), semi(e.la), semi(e.lo), Math.round(e.d * 100));
  const event = def(3, 21, [[253, U32], [0, ENUM], [1, ENUM]]);
  event(t, 0, 0);
  const rec = def(4, 20, [[253, U32], [0, S32], [1, S32], [5, U32]]);
  P.forEach(p => rec(t + p.t, semi(p.la), semi(p.lo), Math.round(p.d * 100)));
  event(t + e.t, 0, 9);
  const data = out.splice(0); out.push(14, 0x10); put(2132, 2); put(data.length, 4); out.push(46, 70, 73, 84); put(crc(out), 2);  // '.FIT'
  const all = out.concat(data), c = crc(all);
  return Uint8Array.from([...all, c & 255, c >> 8]);
}
function linkLegs(pts, loop, old, calc) {  // the legs joining pts in order (and back to the first in a loop); a leg whose ends did not change is kept
  const n = pts.length;
  return Array.from({length: n < 2 ? 0 : loop ? n : n - 1}, (_, k) => { const a = pts[k], b = pts[(k + 1) % n];
    return old.find(g => g.a === a && g.b === b) || {a, b, opts: calc(a, b), pick: 0}; });
}
// roads like this one: a stretch's height profile (every 25 m, smoothed over 125 m, its own mean taken off so only the shape
// counts) slid along every ride, both ways round, scored by the root-mean-square height difference in metres.
// Tolerances (fractions): tol.s and tol.e let the first and second half be that much steeper or gentler (each half's
// gradient scaled by the factor that fits best, within the limit); tol.l tries the stretch that much longer or shorter,
// same gradients, in 10% steps. ponytail: each length step is a full pass (±30% = 7 passes); an FFT would make it cheap
const STEP = 25;
function profile(r) {  // smoothed height every STEP m of distance, the track point nearest each sample, and the turning so
  if (r.pf !== undefined) return r.pf;  // far (T); cached on the ride
  const N = r.dd.length;
  if (!r.ele || N < 2) return r.pf = null;
  const n = Math.floor(r.dd[N - 1] / STEP) + 1, ix = new Int32Array(n), raw = [0, 1, 2].map(() => new Float64Array(n));
  for (let s = 0, k = 0; s < n; s++) {
    const m = s * STEP; while (k < N - 2 && r.dd[k + 1] <= m) k++;
    const span = r.dd[k + 1] - r.dd[k], f = span > 0 ? Math.min(1, Math.max(0, (m - r.dd[k]) / span)) : 0;
    [r.ele, r.lat, r.lon].forEach((v, c) => raw[c][s] = v[k] + (v[k + 1] - v[k]) * f); ix[s] = f < .5 ? k : k + 1;
  }
  const [a, la, lo] = raw.map(v => { const o = new Float64Array(n);  // each smoothed over 125 m: GPS wobble is not a bend
    for (let s = 0; s < n; s++) { let t = 0, c = 0;
      for (let q = Math.max(0, s - 2); q <= Math.min(n - 1, s + 2); q++) { t += v[q]; c++; } o[s] = t / c; } return o; });
  const T = new Float64Array(n), cs = Math.cos(la[0] * Math.PI / 180), hd = s => Math.atan2((lo[s + 1] - lo[s]) * cs, la[s + 1] - la[s]);
  for (let s = 1; s < n - 1; s++) { const d = Math.abs(hd(s) - hd(s - 1)) * 180 / Math.PI;  // T[s]: degrees turned, either way, up to s
    T[s] = T[s - 1] + Math.min(d, 360 - d); }
  if (n > 1) T[n - 1] = T[n - 2];
  return r.pf = {a, ix, T};
}
const bends = (P, s, W) => (P.T[s + W - 2] - P.T[s]) / ((W - 1) * STEP / 1000);  // degrees of turning per km over samples s..s+W-1
// fit2 runs once per window (millions a search), so it allocates nothing: (a, b) come back in FX, FY, the value as its result
let FX = 0, FY = 0;
const cl = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
function fit2(dA, dB, AA, AB, BB, a0, a1, b0, b1) {  // the (a, b) in the box minimising |c - aA - bB|^2, and its -2c.(aA+bB) + |aA+bB|^2
  const f = (a, b) => a * (a * AA - 2 * dA) + b * (b * BB - 2 * dB) + 2 * a * b * AB, det = AA * BB - AB * AB;
  if (a0 === a1 && b0 === b1) { FX = a0; FY = b0; return f(a0, b0); }  // no tolerances: nothing to fit
  if (det > 1e-9) { const a = (dA * BB - dB * AB) / det, b = (dB * AA - dA * AB) / det;
    if (a >= a0 && a <= a1 && b >= b0 && b <= b1) { FX = a; FY = b; return f(a, b); } }
  let v = Infinity;  // else the best lies on an edge of the box; the first of equals wins, as before
  const at = (a, b) => { const w = f(a, b); if (w < v) { v = w; FX = a; FY = b; } };
  at(a0, cl((dB - a0 * AB) / (BB || 1e-9), b0, b1)); at(a1, cl((dB - a1 * AB) / (BB || 1e-9), b0, b1));
  at(cl((dA - b0 * AB) / (AA || 1e-9), a0, a1), b0); at(cl((dA - b1 * AB) / (AA || 1e-9), a0, a1), b1);
  return v;
}
function alike(rides, ref, i, j, top = 25, tol = {}) {  // places shaped like ref's i..j, best first; each ride offers its 3 best windows a way and length
  const R = profile(ref), s0 = Math.round(ref.dd[i] / STEP), W0 = Math.round((ref.dd[j] - ref.dd[i]) / STEP) + 1;
  if (!R || W0 < 4 || s0 + W0 > R.a.length) return null;
  const fw = Array.from(R.a.subarray(s0, s0 + W0)), mu = fw.reduce((x, y) => x + y) / W0;
  for (let t = 0; t < W0; t++) fw[t] -= mu;
  const Q0 = fw.reduce((x, y) => x + y * y, 0), ts = tol.s || 0, te = tol.e || 0, tl = tol.l || 0, ns = Math.round(tl / .1), hits = [];
  // tol.b: turning per km within that fraction of yours, give or take 20 deg/km (GPS wobble on a straight road reads ~10)
  const rb = bends(R, s0, W0), blo = tol.b ? rb * (1 - tol.b) - 20 : -Infinity, bhi = tol.b ? rb * (1 + tol.b) + 20 : Infinity;
  for (let z = -ns; z <= ns; z++) {
    const sc = 1 + z * .1, W = Math.round((W0 - 1) * sc) + 1;
    if (W < 4) continue;
    const q = new Float64Array(W), A = new Float64Array(W), B = new Float64Array(W), h = (W - 1) >> 1;
    for (let t = 0; t < W; t++) {  // the stretch sc times as long, same gradients: its height at t / sc, times sc
      const x = s0 + Math.min(W0 - 1, t / sc), f = Math.floor(x), g = x - f;
      q[t] = sc * (g ? R.a[f] + (R.a[f + 1] - R.a[f]) * g : R.a[f]);
    }
    for (let t = 0; t < W; t++) { A[t] = q[Math.min(t, h)] - q[0]; B[t] = t > h ? q[t] - q[h] : 0; }  // A + B = q - q[0]
    const mA = A.reduce((x, y) => x + y) / W, mB = B.reduce((x, y) => x + y) / W;
    let AA = 0, AB = 0, BB = 0;
    for (let t = 0; t < W; t++) { A[t] -= mA; B[t] -= mB; AA += A[t] * A[t]; AB += A[t] * B[t]; BB += B[t] * B[t]; }
    for (const r of rides) {
      const P = profile(r); if (!P || P.a.length < W) continue;
      const a = P.a, n = a.length - W + 1, S = new Float64Array(a.length + 1), S2 = new Float64Array(a.length + 1);
      for (let k = 0; k < a.length; k++) { S[k + 1] = S[k] + a[k]; S2[k + 1] = S2[k] + a[k] * a[k]; }
      for (const rev of [false, true]) {  // rev: this ride went the other way, so read the shape backwards
        const e = new Float64Array(n), fa = new Float64Array(n), fb = new Float64Array(n);
        for (let s = 0; s < n; s++) {
          const bd = bends(P, s, W); if (bd < blo || bd > bhi) { e[s] = Infinity; continue; }
          let dA = 0, dB = 0;
          for (let t = 0; t < W; t++) { const u = rev ? W - 1 - t : t; dA += a[s + t] * A[u]; dB += a[s + t] * B[u]; }
          const m = (S[s + W] - S[s]) / W;  // sum((a - m - aA - bB)^2) = sum(a^2) - W m^2 + fit2's part, as A and B sum to 0
          const v = fit2(dA, dB, AA, AB, BB, 1 - ts, 1 + ts, 1 - te, 1 + te), x = FX, y = FY, nn = x * x * AA + 2 * x * y * AB + y * y * BB;
          // the miss in metres at your stretch's size: a shrunk or flattened shape has smaller heights, so it would miss by
          // less and win just for being small
          e[s] = Math.sqrt(Math.max(0, S2[s + W] - S2[s] - W * m * m + v) / W * (Q0 / W0) / Math.max(nn / W, 1e-9));
          fa[s] = x; fb[s] = y;
        }
        for (let b = 0; b < 3; b++) {
          let best = -1; for (let s = 0; s < n; s++) if (e[s] < Infinity && (best < 0 || e[s] < e[best])) best = s;
          if (best < 0) break;
          const p = P.ix[best], q = P.ix[best + W - 1];
          hits.push({r, s: best, W, e: e[best], rev, k1: rev ? q : p, k2: rev ? p : q,  // k1 = where the shape starts
                     sc, fa: fa[best], fb: fb[best], bd: bends(P, best, W)});
          for (let s = Math.max(0, best - W + 1); s < Math.min(n, best + W); s++) e[s] = Infinity;
        }
      }
    }
  }
  hits.sort((x, y) => x.e - y.e);
  // one row per place: a window whose middle lies on a listed place's road is that place (shifted along it, or ridden the
  // other way), and one whose either end lies on the marked stretch is the marked road itself or a piece of it
  const out = [], near = Math.max(150, W0 * STEP / 10);
  const along = (r, p, q) => { const o = []; for (let k = Math.min(p, q); k <= Math.max(p, q); k++) o.push([r.lat[k], r.lon[k]]); return o; };
  const box = pts => {  // pts' bounding box padded by near, so a point outside it is near none of them without a dist each
    let a = Infinity, b = -Infinity, c = Infinity, d = -Infinity;
    for (const p of pts) { a = Math.min(a, p[0]); b = Math.max(b, p[0]); c = Math.min(c, p[1]); d = Math.max(d, p[1]); }
    const y = near * 1.001 / 110540, x = near * 1.001 / 111320 / Math.cos(Math.min(89, Math.max(Math.abs(a - y), Math.abs(b + y))) * Math.PI / 180);
    return [a - y, b + y, c - x, d + x]; };
  const on = (pts, bx, la, lo) => la >= bx[0] && la <= bx[1] && lo >= bx[2] && lo <= bx[3] && pts.some(p => dist(la, lo, p[0], p[1]) < near);
  const refPts = along(ref, i, j), refBx = box(refPts);
  out.ref = fw; out.bend = rb;
  for (const h of hits) {
    const r = h.r, mid = Math.round((h.k1 + h.k2) / 2);
    if (on(refPts, refBx, r.lat[h.k1], r.lon[h.k1]) || on(refPts, refBx, r.lat[h.k2], r.lon[h.k2])) continue;
    const lo = Math.min(h.k1, h.k2), hi = Math.max(h.k1, h.k2);  // only for a hit kept; a road never ridden (roads.py) has
    const stop = () => { if (r.ctl) return r.ctl.filter(k => k >= lo && k <= hi).length;  // no stops: count its lights and signs
      const st = segStats(r, lo, hi); return st.el - st.mov > 0; };
    const g = out.find(g => on(g.pts, g.bx, r.lat[mid], r.lon[mid]));
    if (g) { if (!g.ids.has(r.id)) { g.ids.add(r.id); g.stops += stop(); g.fwd = g.fwd || !h.rev; } }
    else if (out.length < top) { const pts = along(r, h.k1, h.k2);
      out.push({...h, a: [r.lat[h.k1], r.lon[h.k1]], pts, bx: box(pts), ids: new Set([r.id]), stops: +stop(), fwd: !h.rev}); }
  }
  return out;
}
const shapeOf = g => { const x = Array.from(profile(g.r).a.subarray(g.s, g.s + g.W)); if (g.rev) x.reverse();
  const mu = x.reduce((p, q) => p + q) / x.length; return x.map(v => v - mu); };  // a place's heights, the way the shape runs
function shapeRide(txt) {  // '400 -5, 600 0, 200 3': pieces of metres and gradient %, as a made-up reference ride for alike()
  const ps = [...txt.matchAll(/(\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)/g)].map(m => [+m[1], +m[2]]), m = ps.reduce((a, p) => a + p[0], 0);
  if (m < 100) return null;
  const hAt = x => { let h = 0; for (const [len, g] of ps) { const u = Math.min(x, len); h += u * g / 100; x -= u; } return h; };
  const dd = Array.from({length: Math.round(m / STEP) + 1}, (_, k) => Math.min(k * STEP, m)), nan = dd.map(() => NaN);
  // no position: it is nobody's own stretch, and its bendiness is NaN, which no bends limit rules out
  return {r: {id: 'shape', n: 'your shape', s: '', dd, ele: dd.map(hAt), lat: nan, lon: nan, tt: dd.map(() => 0)}, i: 0, j: dd.length - 1, m};
}
"""

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Ride routes</title>
<link rel="stylesheet" href="LEAFLET/leaflet.min.css">
<script src="LEAFLET/leaflet.min.js"></script>
<style>
:root { --bg:#fff; --fg:#1d1d1f; --mute:#6e6e73; --line:#e3e3e8; --acc:#d9480f; --hl:#1c7ed6; }
@media (prefers-color-scheme: dark) { :root { --bg:#1c1c1e; --fg:#f2f2f7; --mute:#a1a1a6; --line:#3a3a3c; } }
* { box-sizing: border-box; }
html, body { margin:0; height:100%; background:var(--bg); color:var(--fg); font:14px/1.4 system-ui, sans-serif; }
#wrap { display:flex; height:100%; }
#map { flex:1; }
#side { width:500px; overflow:auto; padding:12px 16px; border-left:1px solid var(--line); }
h2 { font-size:15px; margin:14px 0 6px; } h3 { font-size:13px; margin:12px 0 4px; }
#tabs { display:flex; flex-wrap:wrap; gap:4px; margin:16px 0 8px; border-bottom:1px solid var(--line); }
#tabs button { border-bottom:0; border-radius:6px 6px 0 0; margin-bottom:-1px; }
#tabs button.on { border-color:var(--acc); border-bottom:1px solid var(--bg); font-weight:600; }
.row { display:flex; gap:8px; align-items:center; flex-wrap:wrap; margin:4px 0; }
.mute { color:var(--mute); font-size:12px; }
button { font:inherit; padding:3px 9px; border:1px solid var(--line); border-radius:6px; background:var(--bg); color:var(--fg); cursor:pointer; }
button.on { border-color:var(--acc); color:var(--acc); }
#bpts { display:flex; flex-wrap:wrap; gap:4px; } #bpts:not(:empty) { margin:6px 0; }
#bpts span { border:1px solid var(--line); border-radius:12px; padding:1px 4px 1px 10px; cursor:grab; user-select:none; }
#bpts span.over { border-color:var(--acc); } #bpts button { border:0; padding:0 5px; background:none; }
input[type=date], input[type=number], select { font:inherit; background:var(--bg); color:var(--fg); border:1px solid var(--line); border-radius:4px; }
table { width:100%; border-collapse:collapse; font-size:12.5px; }
th { text-align:left; cursor:pointer; border-bottom:1px solid var(--line); padding:3px 4px; white-space:nowrap; user-select:none; }
td { padding:3px 4px; border-bottom:1px solid var(--line); white-space:nowrap; }
tr.res { cursor:pointer; } tr.res:hover, tr.sel { background:rgba(28,126,214,.12); }
details.help { background:rgba(28,126,214,.07); border-radius:6px; padding:4px 8px; margin:6px 0; font-size:12.5px; }
details.help summary { cursor:pointer; color:var(--hl); font-weight:600; }
details.help ol, details.help ul { margin:4px 0; padding-left:20px; } details.help li { margin:2px 0; }
th[title] { text-decoration:underline dotted var(--mute); text-underline-offset:3px; }
td.n { max-width:120px; overflow:hidden; text-overflow:ellipsis; }
.leaflet-container { background:#ddd; }
@media (max-width: 760px) { #wrap { flex-direction:column; } #map { flex:none; height:55vh; } #side { width:auto; border:0; } }
</style></head><body>
<div id="loading" style="position:fixed;inset:0;display:grid;place-items:center;background:var(--bg);z-index:9999">Unpacking your rides…</div>
<div id="wrap"><div id="map"></div><div id="side">
  __BANNER__<div class="mute">__UPDATED__</div>
  <div class="row"><span class="mute" id="count"></span> <button id="zoom">Zoom to shown rides</button></div>
  <h2>Filters</h2>
  <div class="row">From <input type="date" id="from"> to <input type="date" id="to"> <button id="allyears" title="Show rides from every year, not only the last 12 months">All years</button></div>
  <div class="row" id="types"></div>
  <div class="row"><label><input type="checkbox" id="home"> Only rides that started and ended at home</label></div>
  <div id="tabs"><button data-t="routes">Routes you repeat</button><button data-t="places">Repeat places</button>
    <button data-t="spots">New spots</button><button data-t="ab">A to B</button><button data-t="build">Route builder</button></div>
  <div id="routebox"><div class="mute">Rides grouped by route (same start, same finish, mostly the same roads). Click one to see it alone:
    <span style="color:#2f9e44">green</span> (two shades, so neighbours stand apart) = stretches with no stops at your usual pace;
    <span style="color:#e03131">red</span> = climbs that suit repeats. ★ = 20 min+, long enough for a 20-min rep.</div>
  <div id="stopsliders"><div class="row">A stop is slowing under <input type="range" id="slow" min="50" max="80" step="10" value="70"> <span id="slowv"></span> of usual speed</div>
  <div class="row">on at least <input type="range" id="share" min="10" max="60" step="5" value="25"> <span id="sharev"></span> of the rides there</div>
  <div class="row">Shortest stretch <input type="range" id="minlen" min="1" max="60" step="1" value="8"> <span id="minv"></span>
    longest <input type="number" id="maxlen" min="1" step="5" placeholder="any" style="width:64px"> min</div>
  <div class="mute">Less strict: speed slider left (only real slowdowns count), rides slider right (only spots where you often slow count).</div>
  <div class="row">Show <select id="rkind"><option value="">loops and one way</option><option value="loop">loops only</option>
    <option value="one">one way only</option></select> moving <input type="number" id="rmin" min="0" step="5" placeholder="any" style="width:64px">
    to <input type="number" id="rmax" min="0" step="5" placeholder="any" style="width:64px"> min ride</div></div>
  <details class="help"><summary>ⓘ How to use Routes you repeat</summary><ol>
    <li>Click a route to show only its rides, drawn on its most typical ride. Click it again to show all.</li>
    <li>Under the table, its no-stop stretches (green) and climbs (red) are listed with where they start. Click one to light it up in orange; its box hides or shows it.</li>
    <li>Find a 1-hour loop: pick <i>loops only</i> and moving 50 to 70 min, then sort by a column.</li>
  </ol>The sliders decide what a stop is: a place where enough of your rides slowed below the speed set.
    A red light that catches you 1 time in 4 breaks a stretch at the default 25%; one coffee stop does not.</details>
  <table id="routes"></table>
  <div id="rdetail"></div></div>
  <div id="placebox"><div class="mute">Roads where a ride with power had 3+ hard efforts on the same stretch (or 2 of 5 min+),
    in 2+ rides. Click one to see its sessions; reps are <span style="color:#ae3ec9">magenta</span> one way and
    <span style="color:#1098ad">teal</span> the other.</div>
  <details class="help"><summary>ⓘ How to use Repeat places</summary><ol>
    <li>Click a place to list every session you did there and show those rides.</li>
    <li>Click a session to draw its reps on the map.</li>
  </ol>Only rides with power are searched. <i>Usually</i> is your typical rep, <i>Between</i> the easy time between reps.</details>
  <table id="places"></table>
  <div id="pdetail"></div></div>
  <div id="spotbox"><div class="mute">Places on roads you already ride where you could do intervals but never have:
    stretches with no stops, and climbs.</div>
  <details class="help"><summary>ⓘ How to use New spots</summary><ol>
    <li><b>Set your rep length.</b> Shortest stretch and longest (min) below are how long one rep lasts at your usual pace.
      For 2-min reps try shortest 2, longest 5. Climbs follow the same limits.</li>
    <li><b>Sort the list.</b> Click a column heading; click again to flip it. <i>From home</i> puts the nearest first, <i>Lasts</i> the longest.</li>
    <li><b>Click a row</b> to see that stretch in orange on the map. Click it again to let go.</li>
    <li><b>Check it.</b> With a row picked, <i>Each ride on this stretch</i> lists your past times, W and bpm there.
      <i>Test N min at X km/h</i> draws a blue rep of that length; slide it to pick where to start. Red text means the stretch is too short.</li>
  </ol>
  <b>List empty or too short?</b> Lower the shortest stretch, blank the longest, move the speed slider left or the rides slider right
  (fewer slowdowns count as stops), or widen the dates and ride types at the top. Hover a column heading to see what it means.
  <br><b>Roads you have never ridden?</b> They are not here: open <i>A to B</i>, tick <i>Only roads never ridden</i> at the bottom and type a shape.</details>
  <div id="spotsliders"></div>
  <div class="row">Only stretches of at least <input type="number" id="minkm" min="0" step="1" placeholder="any" style="width:64px"> km</div>
  <div id="sdetail" style="display:none"><div class="row"><button id="spotab">Each ride on this stretch (time, W, bpm)</button></div>
    <div class="row">Test <input type="number" id="tmin" value="30" min="1" style="width:56px"> min at
      <input type="number" id="tkmh" value="40" min="1" style="width:56px"> km/h, starting <input type="range" id="toff" min="0" max="100" value="0"></div>
    <div class="mute" id="tinfo"></div></div>
  <table id="spots"></table></div>
  <div id="abbox"><div class="mute">Click the map to drop A, then B; drag them to adjust. Lists every ride that passed A, then B.
    To compare two ways of getting there, also drop C on one way and D on the other: the rides are then split by which they passed.</div><div class="row">
    <button id="homeA" title="Put A at home: the spot most of your rides start from">Start from home</button>
    <button id="setA">Move A</button><button id="setB">Move B</button><button id="setC">Move C</button><button id="setD">Move D</button><button id="swap" title="Make the start the end and the end the start, to see the rides that went the other way">Swap A and B</button><button id="clear">Clear</button>
    <label><input type="checkbox" id="either"> Either direction</label>
  </div>
  <details class="help"><summary>ⓘ How to use A to B</summary><ol>
    <li>Click the map for A, or <i>Start from home</i> to put it there, then click for B. Every ride that passed A and then B is listed, with its time between them.</li>
    <li>Click a row to see that ride and its A-to-B part in orange.</li>
    <li><i>Swap A and B</i> shows the rides that went the other way. <i>Either direction</i> lists both ways together. With only A down, Swap makes it B: <i>Start from home</i>, then Swap, to look at rides back home.</li>
    <li>Two ways to the same place? Click once more for C on one way, and again for D on the other. The rides are split by which way they took, and the table above compares them.</li>
    <li>With a ride picked, <i>Find roads shaped like this stretch</i> looks for other roads with the same hills and flats. Or type a shape, like <i>1500 6</i> for a 1.5 km climb at 6%.</li>
    <li>To search roads you have never ridden, tick <i>Only roads never ridden</i> before you click Find. Either way works: a picked ride or a typed shape.</li>
  </ol>The radius is how close a ride must pass to a point. Make it bigger if rides you expect are missing, or click <i>All years</i> at the top.</details>
  <div class="row">Radius <input type="range" id="rad" min="30" max="500" step="10" value="100"> <span id="radv">100 m</span></div>
  <div id="summary" class="mute"></div>
  <table id="ways"></table>
  <div id="likebox"><div class="row"><button id="like" disabled title="Its hills and flats over the same length, anywhere you have ridden, either way round. Pick a ride in the list first">Find roads shaped like this stretch</button></div>
    <div class="row" id="unrow" style="display:none"><label title="Roads within 30 km of home that no ride has been on, with heights from terrain data (python roads.py)">
      <input type="checkbox" id="unridden"> Only roads never ridden</label></div>
    <div class="row">or type a shape <input id="shape" placeholder="400 -5, 600 0, 200 3" style="width:150px"> <button id="likeshape">Find</button></div>
    <div class="row mute">Each piece is metres then gradient %: <i>1500 6</i> is a 1.5 km climb at 6%, <i>400 -5, 600 0, 200 3</i> a dip sprint.
      Widen the limits below to search a range: ±20% steepness and ±30% length on <i>1500 6</i> finds 1 to 2 km climbs at about 5 to 7%.</div>
    <div class="row mute">Allow: first half steeper or gentler by <input type="range" id="tols" min="0" max="50" step="10" value="20"> <span id="tolsv"></span></div>
    <div class="row mute">longer or shorter by <input type="range" id="toll" min="0" max="30" step="10" value="0"> <span id="tollv"></span> (each 10% is another pass: slower)</div>
    <div class="row mute">second half steeper or gentler by <input type="range" id="tole" min="0" max="50" step="10" value="20"> <span id="tolev"></span></div>
    <div class="row mute">bends per km different by <input type="range" id="tolb" min="0" max="100" step="10" value="50"> <span id="tolbv"></span> (far left: any road, straight or winding)</div></div>
  <div id="likeres"></div>
  <table id="res"></table></div>
  <div id="buildbox"><div class="mute">Click the map to drop point 1, then 2, 3 and so on; each snaps to the nearest road you have
    ridden. Drag a point to move it, click it to remove it, drag the route line to pull it through another road. Each leg takes the fastest way along roads you have ridden, joining pieces of different rides, timed
    at your average moving time on each piece; up to two other ways are listed if they are not much slower. Click a way to use it;
    hover to see it in orange.</div>
  <details class="help"><summary>ⓘ How to use Route builder</summary><ol>
    <li>Click the map for point 1, or <i>Start from home</i> to put it there, then 2, 3 and so on. A red point found no road you have ridden near it.</li>
    <li>Drag a point to move it. Click a point to remove it. Drag the route line, or click it, to put a new point in there.</li>
    <li>To change the order, drag a number in the list under the buttons onto the place it should take (or pick it with Tab and use the arrow keys). Its × removes the point.</li>
    <li><i>Back to start</i> makes it a loop: the way home from the last point. Points you click after that go in before the way home. Click it again to undo the loop.</li>
    <li><i>Undo</i> (or Ctrl+Z) takes back the last change, <i>Clear</i> included. <i>Reverse</i> plans it the other way round.</li>
    <li>Each leg shows the fastest way and up to two others. Click a way to use it.</li>
    <li>To ride it on a Garmin: <i>For Garmin Connect (TCX)</i>, then on Garmin Connect's website Training &amp; Planning, Courses, Import that file and send it to your device. Or plug the device in and copy the <i>For USB (FIT)</i> file into the NewFiles folder in its Garmin folder.</li>
    <li>Roads only count the way you rode them. Tick <i>Use roads both ways</i> if that blocks a route.</li>
  </ol>The dates and ride types at the top choose the roads: click <i>All years</i> to use every road you have ridden, untick mountain biking to plan on the road only.</details>
  <div class="row"><button id="bhome" title="Put point 1 at home, before any points already on the map">Start from home</button><button id="bback" disabled title="Make it a loop that ends at point 1; click again to undo the loop">Back to start</button><button id="brev" disabled title="The same points the other way round">Reverse</button><button id="bundo" disabled title="Take back the last change (Ctrl+Z)">Undo</button><button id="bclear">Clear</button>
    <label title="A road you have ridden only one way counts for the other way too, at the same time"><input type="checkbox" id="beither"> Use roads both ways</label></div>
  <div id="bpts"></div><div id="btotal"></div>
  <div class="row" id="bsave" style="display:none">Garmin course <input id="bname" maxlength="15" placeholder="Name" style="width:110px">
    <button id="btcx" title="For Garmin Connect on the web: Training &amp; Planning, Courses, Import. Then send it to your device">For Garmin Connect (TCX)</button>
    <button id="bfit" title="Plug the device in and copy the file into the NewFiles folder in its Garmin folder">For USB (FIT)</button></div><div id="blegs"></div></div>
</div></div>
<script>const DATA = "__DATA__";</script>
<script>
(async () => {  // the data is gzipped JSON in base64, unpacked by the browser's own DecompressionStream (a quarter of the size)
const raw = atob(DATA), bytes = new Uint8Array(raw.length);
for (let k = 0; k < raw.length; k++) bytes[k] = raw.charCodeAt(k);
const D = await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).json();
const RIDES = D.rides, ROUTES = D.routes, PLACES = D.places, ROADS = D.roads || [];
document.getElementById('loading').remove();
__MATCHER__
const $ = id => document.getElementById(id);
// ticks and sliders are remembered in this browser (per viewer, never shared); the page works without it
const KEEP = ['home', 'either', 'slow', 'share', 'minlen', 'maxlen', 'minkm', 'rad', 'rkind', 'rmin', 'rmax', 'beither', 'tmin', 'tkmh', 'shape', 'unridden'];
const kept = (() => { try { return JSON.parse(localStorage.getItem('route-browser-ui') || '{}'); } catch (e) { return {}; } })();
const BOX = {routes: 'routebox', places: 'placebox', spots: 'spotbox', ab: 'abbox', build: 'buildbox'};
let tab = BOX[kept.tab] ? kept.tab : 'routes';
KEEP.forEach(id => { if (id in kept) { const e = $(id); if (e.type === 'checkbox') e.checked = kept[id]; else e.value = kept[id]; } });
function keep() {
  const o = Object.fromEntries(KEEP.map(id => { const e = $(id); return [id, e.type === 'checkbox' ? e.checked : e.value]; }));
  o.types = [...$('types').querySelectorAll('input')].filter(i => i.checked).map(i => i.value); o.tab = tab; o.base = base;
  try { localStorage.setItem('route-browser-ui', JSON.stringify(o)); } catch (e) {}
}
document.addEventListener('change', keep);
RIDES.forEach(decode); ROADS.forEach(decode);
if (ROADS.length) $('unrow').style.display = '';
const map = L.map('map', {preferCanvas: true});
// Esri: a double-clicked routes.html sends no Referer, and OSM's own tiles then get blocked; CARTO wants a key
const esri = (name, by) => L.tileLayer(`https://server.arcgisonline.com/ArcGIS/rest/services/${name}/MapServer/tile/{z}/{y}/{x}`,
  {maxZoom: 19, attribution: 'Tiles &copy; Esri, ' + by});
const BASES = {Map: esri('World_Street_Map', 'HERE, Garmin, &copy; OpenStreetMap contributors'),
               Aerial: esri('World_Imagery', 'Maxar, Earthstar Geographics, and the GIS User Community')};
let base = BASES[kept.base] ? kept.base : 'Map';
BASES[base].addTo(map); L.control.layers(BASES, null, {collapsed: false}).addTo(map);
map.on('baselayerchange', e => { base = e.name; keep(); });
const fmtT = s => { s = Math.round(s); const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), x = s % 60;
  return h ? `${h}:${String(m).padStart(2,'0')}:${String(x).padStart(2,'0')}` : `${m}:${String(x).padStart(2,'0')}`; };
const link = r => `https://connect.garmin.com/modern/activity/${r.id}`;
const go = (r, text) => `<a class="go" href="${link(r)}" target="_blank" rel="noopener" title="Open in Garmin Connect">${text}</a>`;
document.addEventListener('click', e => { if (e.target.closest('a.go')) e.stopPropagation(); }, true);  // open the ride, not the row
// smoothFactor and plain joins: a quarter less to draw, and no difference to see on a 2 px line
const FAINT = {color: '#7048e8', weight: 2, opacity: 0.35, smoothFactor: 2, lineJoin: 'bevel', lineCap: 'butt'}, HOVER = {color: '#7048e8', weight: 4, opacity: 0.9};

// home = the most common start point (~200 m grid), computed here and never written anywhere
const cells = {};
RIDES.forEach(r => { const k = Math.round(r.lat[0] * 500) + ',' + Math.round(r.lon[0] * 500); (cells[k] = cells[k] || []).push(r); });
const homeRides = Object.values(cells).sort((a, b) => b.length - a.length)[0] || [];
const HOME = homeRides.length ? [homeRides.reduce((s, r) => s + r.lat[0], 0) / homeRides.length,
                                 homeRides.reduce((s, r) => s + r.lon[0], 0) / homeRides.length] : null;
RIDES.forEach(r => { const e = r.lat.length - 1;
  r.homeLoop = !!HOME && dist(r.lat[0], r.lon[0], HOME[0], HOME[1]) < 400 && dist(r.lat[e], r.lon[e], HOME[0], HOME[1]) < 400; });

RIDES.forEach(r => {
  const segs = [[]];  // a watch left recording across a flight jumps continents: split there, no line across the map
  const mx = Math.cos(r.lat[0] * Math.PI / 180) * 111320;
  r.lat.forEach((la, k) => { const lo = r.lon[k]; if (k && dist(r.lat[k - 1], r.lon[k - 1], la, lo) > 20000) segs.push([]);
    segs[segs.length - 1].push({x: lo * mx, y: la * 110540, ll: [la, lo]}); });
  // drawn without the points that lie within 5 m of the line (a sixth is left): every zoom redraws every ride, 2 s with all of them
  r.line = L.polyline(segs.map(g => L.LineUtil.simplify(g, 5).map(p => p.ll)), FAINT)
    .bindTooltip(`${r.n} · ${r.s.slice(0, 10)}`, {sticky: true})
    .bindPopup(`<b>${r.n}</b><br>${r.s.slice(0, 16)} · ${r.y.replace(/_/g, ' ')}<br>${r.km} km · ${fmtT(r.mv)} moving` +
               `${r.w ? ' · ' + Math.round(r.w) + ' W' : ''}${r.hr ? ' · ' + Math.round(r.hr) + ' bpm' : ''}` +
               `<br><a href="${link(r)}" target="_blank" rel="noopener">Open in Garmin Connect</a>`)
    .on('click', e => { if (drop(e.latlng)) map.closePopup(); })  // the popup swallows the click, so the map never sees it
    .on('mouseover', e => { if (r !== sel) e.target.setStyle(HOVER); })
    .on('mouseout', e => { if (r !== sel) e.target.setStyle(FAINT); });
});
// open on the part of your rides within 30 km of home: points, not whole rides, because a few rides start at
// home and end on another continent (the watch kept recording across a trip)
const near = [];
if (HOME) RIDES.forEach(r => { for (let k = 0; k < r.lat.length; k += 5)
  if (dist(r.lat[k], r.lon[k], HOME[0], HOME[1]) < 30000) near.push([r.lat[k], r.lon[k]]); });
if (near.length) map.fitBounds(L.latLngBounds(near));
else if (RIDES.length) map.fitBounds(L.featureGroup(RIDES.map(r => r.line)).getBounds());
else map.setView([0, 0], 2);

// filters
const types = [...new Set(RIDES.map(r => r.y))].sort();
const typeOn = t => kept.types ? kept.types.includes(t) : !t.includes('running');  // a new type not seen before shows unless it is running
$('types').innerHTML = types.map(t => `<label><input type="checkbox" value="${t}"${typeOn(t) ? ' checked' : ''}> ${t.replace(/_/g, ' ')}</label>`).join(' ');
const dates = RIDES.map(r => r.s.slice(0, 10)).sort();
const last = dates[dates.length - 1] || '', yearAgo = last && new Date(last);  // opens on the 12 months up to the latest ride
if (last) yearAgo.setUTCFullYear(yearAgo.getUTCFullYear() - 1);
$('from').value = last && yearAgo.toISOString().slice(0, 10); $('to').value = last;
$('allyears').onclick = () => { $('from').value = dates[0] || ''; $('to').value = last; refilter(); };
function visible(all) {  // all: ignore the picked route or place
  const on = new Set([...$('types').querySelectorAll('input:checked')].map(i => i.value));
  const f = $('from').value, t = $('to').value, h = $('home').checked;
  const pick = selRoute || selPlace || selSpot?.x, only = !all && pick && new Set(pick.ids);
  return RIDES.filter(r => on.has(r.y) && (!f || r.s.slice(0, 10) >= f) && (!t || r.s.slice(0, 10) <= t) && (!h || r.homeLoop) &&
                           (!only || only.has(r.id)));
}

// routes you repeat (loops.py): click one to see only its rides, its stretches and its climbs
let selRoute = null, routeLayer = null, parts = [], hot = null;
const byId = Object.fromEntries(RIDES.map(r => [r.id, r]));
const rname = x => `${x.loop ? 'Loop' : 'One way'} ${Math.round(x.km)} km ${x.dir}`;
const min = s => Math.round(s / 60) + ' min';
const GREENS = ['#2b8a3e', '#94d82d'], RED = '#e03131', HOT = '#f76707';  // alternate so neighbours stand apart
const pstyle = p => ({color: p.c, weight: 7, opacity: .95});
function recompute() {
  const lvl = +$('slow').value, share = +$('share').value, minS = +$('minlen').value * 60, maxS = $('maxlen').value === '' ? Infinity : $('maxlen').value * 60;
  $('slowv').textContent = lvl + '%'; $('sharev').textContent = share + '%'; $('minv').textContent = $('minlen').value + ' min';
  ROUTES.forEach(x => { x.stretches = stretches(byId[x.med], x, lvl, share, minS, maxS); x.warm = x.stretches.warm; x.home = x.stretches.home; });
}
recompute();
['slow', 'share', 'minlen', 'maxlen', 'minkm'].forEach(id => $(id).oninput = () => { recompute(); if (selRoute) pickRoute(selRoute, true); else { renderRoutes(); renderSpots(); } });
// routes table: click a heading to sort; the kind and moving-time filters narrow it (e.g. a 1-hour loop: loops, 50 to 70)
let rSort = 'n', rDir = -1;
const RCOLS = [['name', 'Route', x => rname(x)], ['n', 'Rides', x => x.ids.length], ['km', 'km', x => x.km], ['mv', 'Moving', x => x.mv],
               ['up', 'Climb', x => x.up], ['start', 'Usually', x => x.start], ['ns', 'Stretches', x => x.stretches.length]];
['rkind', 'rmin', 'rmax'].forEach(id => $(id).oninput = () => { renderRoutes(); renderSpots(); keep(); });
const routeOk = (x, ids) => { if (!x.ids.some(i => ids.has(i))) return false; const kind = $('rkind').value, lo = $('rmin').value, hi = $('rmax').value;
  return (!kind || x.loop === (kind === 'loop')) && (lo === '' || x.mv >= lo * 60) && (hi === '' || x.mv <= hi * 60); };
function renderRoutes() {
  if (tab !== 'routes') return;
  const ids = new Set(visible(true).map(r => r.id)), rows = ROUTES.filter(x => routeOk(x, ids))
    .sort((a, b) => { const x = RCOLS.find(c => c[0] === rSort)[2](a), y = RCOLS.find(c => c[0] === rSort)[2](b);
      return (x < y ? -1 : x > y ? 1 : 0) * rDir; });
  $('routes').innerHTML = '<tr>' + RCOLS.map(([k, l]) => `<th data-k="${k}">${l}${k === rSort ? (rDir > 0 ? ' ▲' : ' ▼') : ''}</th>`).join('') + '</tr>' +
    (rows.length ? '' : '<tr><td colspan="7" class="mute">No route matches. Widen the moving time or show both kinds.</td></tr>') +
    rows.map(x => `<tr class="res${x === selRoute ? ' sel' : ''}" data-k="${ROUTES.indexOf(x)}"><td>${rname(x)}</td><td>${x.ids.length}</td>` +
      `<td>${x.km}</td><td>${fmtT(x.mv)}</td><td>${x.up} m</td><td>${x.days.map(d => d[0]).join(' ')} ${x.start}</td>` +
      `<td>${x.stretches.length}${x.stretches.some(s => s.long) ? ' (' + x.stretches.filter(s => s.long).length + ' of 20 min+)' : ''}</td></tr>`).join('');
  $('routes').querySelectorAll('th').forEach(th => th.onclick = () => {
    const k = th.dataset.k; rDir = k === rSort ? -rDir : (k === 'name' || k === 'start' ? 1 : -1); rSort = k; renderRoutes(); });
  $('routes').querySelectorAll('tr.res').forEach(tr => tr.onclick = () => pickRoute(ROUTES[+tr.dataset.k]));
  const x = selRoute;
  const box = p => `<td><input type="checkbox" data-p="${parts.indexOf(p)}"${p.on ? ' checked' : ''} title="Show on the map"></td>`;
  const sw = p => `<span style="display:inline-block;width:10px;height:10px;border-radius:2px;background:${p === hot ? HOT : p.c}"></span>`;
  const st = parts.filter(p => p.kind === 's'), cl = parts.filter(p => p.kind === 'c');
  $('rdetail').innerHTML = !x ? '' : `<p><b>${rname(x)}</b>, ridden ${x.ids.length} times. Typical ride: ${x.km} km, ${fmtT(x.mv)} moving, ` +
    `${fmtT(x.el)} elapsed, ${x.up} m climbing. Drawn on your ${go(byId[x.med], byId[x.med].s.slice(0, 10) + ' ride')}, the most typical one. ` +
    `<button id="unroute">Show all rides</button></p>` +
    (st.length ? `<p>Warm-up to the first stretch: ${min(x.warm)}. Last stretch to the finish: ${min(x.home)}. Click a row to light it up in orange.</p>` +
      '<table><tr><th></th><th>Stretch starts</th><th>Lasts</th><th>km</th><th>Gradient</th></tr>' +
      st.map(p => `<tr class="res${p === hot ? ' sel' : ''}" data-p="${parts.indexOf(p)}">${box(p)}<td>${sw(p)} km ${p.d.km} (${min(p.d.at)} in)</td>` +
        `<td>${min(p.d.s)}${p.d.long ? ' ★' : ''}</td><td>${p.d.len}</td><td>${p.d.g ?? ''}%</td></tr>`).join('') + '</table>'
      : `<p>No stretch of ${$('minlen').value} min+ without stops.</p>`) +
    (cl.length ? '<table><tr><th></th><th>Climb starts</th><th>Lasts</th><th>km</th><th>Gain</th><th>Gradient</th></tr>' +
      cl.map(p => `<tr class="res${p === hot ? ' sel' : ''}" data-p="${parts.indexOf(p)}">${box(p)}<td>${sw(p)} km ${p.d.km} (${min(p.d.at)} in)</td>` +
        `<td>${fmtT(p.d.s)}</td><td>${p.d.len}</td><td>${p.d.gain} m</td><td>${p.d.g}%</td></tr>`).join('') + '</table>' : '');
  if (!x) return;
  $('unroute').onclick = () => pickRoute(null);
  $('rdetail').querySelectorAll('input[data-p]').forEach(cb => cb.onclick = e => {
    e.stopPropagation(); const p = parts[+cb.dataset.p]; p.on = cb.checked;
    if (p.on) routeLayer.addLayer(p.line); else { routeLayer.removeLayer(p.line); if (p === hot) hot = null; }
    renderRoutes(); });
  $('rdetail').querySelectorAll('tr[data-p]').forEach(tr => tr.onclick = () => light(parts[+tr.dataset.p]));
}
const part = (r, p) => { const ll = []; for (let k = p.i; k <= p.j; k++) ll.push([r.lat[k], r.lon[k]]); return ll; };
function light(p) {  // one stretch or climb in orange; click it again to put it back
  if (hot) hot.line.setStyle(pstyle(hot));
  hot = p === hot ? null : p;
  if (hot) {
    if (!hot.on) { hot.on = true; routeLayer.addLayer(hot.line); }
    hot.line.setStyle({color: HOT, weight: 10, opacity: 1}).bringToFront();
    map.fitBounds(hot.line.getBounds(), {maxZoom: 16});
  }
  renderRoutes();
}
function pickRoute(x, keepView) {
  if (x && selPlace) pickPlace(null);
  selRoute = x; hot = null; parts = [];
  if (routeLayer) { routeLayer.remove(); routeLayer = null; }
  if (x) {
    const r = byId[x.med];
    parts = [...x.stretches.map((d, k) => ({kind: 's', d, c: GREENS[k % 2]})), ...x.climbs.map(d => ({kind: 'c', d, c: RED}))];
    parts.forEach(p => { p.on = true;
      p.line = L.polyline(part(r, p.d), pstyle(p)).on('click', () => light(p)).bindTooltip(p.kind === 's'
        ? `No stops: ${min(p.d.s)}, ${p.d.len} km, ${p.d.g ?? '?'}%, from km ${p.d.km}`
        : `Climb: ${fmtT(p.d.s)}, ${p.d.len} km, +${p.d.gain} m at ${p.d.g}%, from km ${p.d.km}`, {sticky: true}); });
    routeLayer = L.featureGroup([L.polyline(part(r, {i: 0, j: r.lat.length - 1}), {color: '#1c7ed6', weight: 4, opacity: .8}),
                                 ...parts.map(p => p.line)]).addTo(map);
    if (!keepView) map.fitBounds(routeLayer.getBounds());
  }
  update();
}

// places you do repeats (loops.places): click one for its sessions, a session to draw its reps
let selPlace = null, selSess = null, placeLayer = null;
const REPCOL = ['#ae3ec9', '#1098ad'];
function renderPlaces() {
  if (tab !== 'places') return;
  $('places').innerHTML = !PLACES.length ? '<tr><td class="mute">None found yet: it needs rides with power.</td></tr>' :
    '<tr><th>Place</th><th>Times</th><th>Usually</th><th>Both ways</th><th>Last</th></tr>' +
    PLACES.map((p, k) => `<tr class="res${p === selPlace ? ' sel' : ''}" data-k="${k}"><td>${p.name}</td><td>${p.sess.length}</td>` +
      `<td>${p.nreps} x ${p.repmin} min</td><td>${p.both} of ${p.sess.length}</td><td>${p.sess[0].s}</td></tr>`).join('');
  $('places').querySelectorAll('tr.res').forEach(tr => tr.onclick = () => pickPlace(PLACES[+tr.dataset.k]));
  const p = selPlace;
  $('pdetail').innerHTML = !p ? '' : `<p><b>${p.name}</b>: repeats in ${p.sess.length} rides. Click a session to draw its reps. ` +
    `<button id="unplace">Show all rides</button></p><table><tr><th>Date</th><th>Ride</th><th>Reps</th><th>W</th><th>Style</th><th>Between</th></tr>` +
    p.sess.map((x, k) => `<tr class="res${x === selSess ? ' sel' : ''}" data-k="${k}"><td>${x.s}</td><td class="n" title="${x.n}">${go(x, x.n)}</td>` +
      `<td>${x.reps.length} x ${Math.round(x.reps.reduce((a, r) => a + r.s, 0) / x.reps.length / 60 * 10) / 10} min</td>` +
      `<td>${Math.round(x.reps.reduce((a, r) => a + r.w, 0) / x.reps.length)}</td><td>${x.both ? 'both ways' : 'one way'}</td>` +
      `<td>${x.rec != null ? min(x.rec) : ''}</td></tr>`).join('') + '</table>';
  if (!p) return;
  $('unplace').onclick = () => pickPlace(null);
  $('pdetail').querySelectorAll('tr.res').forEach(tr => tr.onclick = () => drawSess(p.sess[+tr.dataset.k]));
}
function drawSess(x) {
  selSess = x;
  if (placeLayer) placeLayer.remove();
  const r = byId[x.id], d0 = x.reps[0].dir;
  placeLayer = L.featureGroup([L.polyline(part(r, {i: 0, j: r.lat.length - 1}), {color: '#1c7ed6', weight: 3, opacity: .7}),
    ...x.reps.map((p, k) => L.polyline(part(r, p), {color: REPCOL[p.dir === d0 ? 0 : 1], weight: 7, opacity: .9})
      .bindTooltip(`Rep ${k + 1}: ${fmtT(p.s)}, ${p.w} W, heading ${p.dir}`, {sticky: true}))]).addTo(map);
  map.fitBounds(L.featureGroup(placeLayer.getLayers().slice(1)).getBounds(), {maxZoom: 16});
  renderPlaces();
}
function pickPlace(p) {
  if (p && selRoute) pickRoute(null);
  selPlace = p; selSess = null;
  if (placeLayer) { placeLayer.remove(); placeLayer = null; }
  update();
  if (p) drawSess(p.sess[0]);
}

// possible new spots: route stretches and climbs that no repeat place covers (~50 m cells, as in loops.py)
const ck = (la, lo) => Math.round(la * 2000) + ',' + Math.round(lo * 2000);
const usedCells = new Set();
PLACES.forEach(p => p.sess.forEach(x => { const r = byId[x.id];
  x.reps.forEach(q => { for (let k = q.i; k <= q.j; k++) usedCells.add(ck(r.lat[k], r.lon[k])); }); }));
let SPOTS = [], selSpot = null, spotLine = null;
const brg = (r, d) => (Math.atan2((r.lon[d.j] - r.lon[d.i]) * Math.cos(r.lat[d.i] * Math.PI / 180), r.lat[d.j] - r.lat[d.i]) * 180 / Math.PI + 360) % 360;
const share = (a, b) => { let n = 0; a.forEach(q => n += b.has(q)); return n / Math.min(a.size, b.size); };
function findSpots() {  // the length filter covers climbs here too: this list is for picking a place to ride
  const all = [], minS = +$('minlen').value * 60, maxS = $('maxlen').value === '' ? Infinity : $('maxlen').value * 60;
  const ids = new Set(visible(true).map(r => r.id)), minKm = +$('minkm').value;  // blank is 0: any length
  ROUTES.filter(x => routeOk(x, ids)).forEach(x => { const r = byId[x.med];
    [...x.stretches.map(d => ({x, r, d, kind: 'No stops'})), ...x.climbs.filter(d => d.s >= minS && d.s <= maxS).map(d => ({x, r, d, kind: 'Climb'}))].forEach(c => {
      c.cells = new Set(); for (let k = c.d.i; k <= c.d.j; k++) c.cells.add(ck(r.lat[k], r.lon[k]));
      let u = 0; c.cells.forEach(q => u += usedCells.has(q));
      if (c.d.len >= minKm && u / c.cells.size < .2) {
        c.b = brg(r, c.d); c.home = HOME ? dist(HOME[0], HOME[1], r.lat[c.d.i], r.lon[c.d.i]) : null; all.push(c); } }); });
  all.sort((a, b) => b.d.s - a.d.s);
  SPOTS = [];
  for (const c of all) {  // the same road on several routes is one spot; seen the other way round, it is "both ways"
    const o = SPOTS.find(o => o.kind === c.kind && share(c.cells, o.cells) >= .5);
    if (!o) SPOTS.push(c); else if (Math.abs((c.b - o.b + 540) % 360 - 180) > 120) o.both = true;
  }
  if (selSpot) {  // finding them again makes new rows: keep the pick if the same stretch is still listed
    const same = SPOTS.find(o => o.x === selSpot.x && o.kind === selSpot.kind && o.d.i === selSpot.d.i);
    if (same) selSpot = same; else pickSpot(null);
  }
}
let spKey = 's', spDir = -1;  // click a heading to sort, e.g. From home to find the nearest place for short reps
const SCOLS = [['on', 'On', c => rname(c.x), 'The route the stretch is on'], ['mv', 'Ride', c => c.x.mv, "The whole route's moving time"],
               ['at', 'Starts', c => c.d.km, 'How far into the ride the stretch starts'], ['kind', 'Kind', c => c.kind, 'No stops: flat or rolling with no stops. Climb: uphill'],
               ['s', 'Lasts', c => c.d.s, 'How long it takes at your usual pace'], ['len', 'km', c => c.d.len], ['g', 'Grad.', c => c.d.g, 'Average gradient'],
               ['home', 'From home', c => c.home, 'Straight-line distance from home to its start'],
               ['both', 'Both ways', c => !!c.both, 'Also stop-free the other way, so you can ride back and forth']];
function renderSpots() {
  if (tab !== 'spots') return;
  findSpots();
  const f = SCOLS.find(c => c[0] === spKey)[2];
  const rows = [...SPOTS].sort((a, b) => { const x = f(a), y = f(b); return (x == null) - (y == null) || (x < y ? -1 : x > y ? 1 : 0) * spDir; });
  $('spots').innerHTML = !SPOTS.length ? '<tr><td class="mute">None at these settings.</td></tr>' :
    '<tr>' + SCOLS.map(([k, l, , t]) => `<th data-k="${k}"${t ? ` title="${t}"` : ''}>${l}${k === spKey ? (spDir > 0 ? ' ▲' : ' ▼') : ''}</th>`).join('') + '</tr>' +
    rows.slice(0, 30).map(c => `<tr class="res${c === selSpot ? ' sel' : ''}" data-k="${SPOTS.indexOf(c)}"><td>${rname(c.x)}</td><td>${fmtT(c.x.mv)}</td><td>km ${c.d.km}</td>` +
      `<td>${c.kind}</td><td>${min(c.d.s)}</td><td>${c.d.len}</td><td>${c.d.g ?? ''}%</td>` +
      `<td>${c.home != null ? (c.home / 1000).toFixed(1) + ' km' : ''}</td><td>${c.both ? '✓' : ''}</td></tr>`).join('');
  $('spots').querySelectorAll('th').forEach(th => th.onclick = () => { const k = th.dataset.k;
    spDir = k === spKey ? -spDir : (['on', 'kind', 'home'].includes(k) ? 1 : -1); spKey = k; renderSpots(); });
  $('spots').querySelectorAll('tr.res').forEach(tr => tr.onclick = () => pickSpot(SPOTS[+tr.dataset.k]));
}
let winLine = null;
function drawWin() {  // a test of N min at a speed you pick, slid along the picked stretch: where to start, where it ends
  if (winLine) { winLine.remove(); winLine = null; }
  if (!selSpot) return;
  const {r, d} = selSpot, a = r.dd[d.i], b = r.dd[d.j], want = $('tmin').value * 60 * $('tkmh').value / 3.6;
  const s = a + Math.max(0, b - a - want) * $('toff').value / 100, e = Math.min(s + want, b), ll = [];
  for (let k = d.i; k <= d.j; k++) if (r.dd[k] >= s && r.dd[k] <= e) ll.push([r.lat[k], r.lon[k]]);
  if (ll.length > 1) winLine = L.polyline(ll, {color: '#1c7ed6', weight: 6, opacity: 1}).addTo(map);
  $('tinfo').innerHTML = `Blue: start at km ${(s / 1000).toFixed(1)}, finish at km ${(e / 1000).toFixed(1)} of the ride (${((e - s) / 1000).toFixed(1)} km).` +
    (want > b - a ? ` <span style="color:#c92a2a">The stretch is ${((want - (b - a)) / 1000).toFixed(1)} km too short.</span>` : '');
}
['tmin', 'tkmh', 'toff'].forEach(id => $(id).oninput = drawWin);
function pickSpot(c) {
  if (spotLine) { spotLine.remove(); spotLine = null; }
  selSpot = c === selSpot ? null : c;
  if (selSpot) {
    spotLine = L.polyline(part(selSpot.r, selSpot.d), {color: HOT, weight: 10, opacity: 1})
      .bindTooltip(`${selSpot.kind}: ${min(selSpot.d.s)}, ${selSpot.d.len} km, ${selSpot.d.g ?? '?'}%`, {sticky: true}).addTo(map);
    map.fitBounds(spotLine.getBounds(), {maxZoom: 15});
  }
  update(); if (spotLine) spotLine.bringToFront();
  $('sdetail').style.display = selSpot ? '' : 'none'; $('toff').value = 0; drawWin();
  if (selSpot) $('spotab').onclick = () => {  // A to B already lists every ride between two points: put A and B on the stretch's ends
    const {r, d} = selSpot; setTab('ab');
    place('A', L.latLng(r.lat[d.i], r.lon[d.i])); place('B', L.latLng(r.lat[d.j], r.lon[d.j])); update();
  };
}

// A-to-B
let A = null, B = null, PC = null, PD = null, active = null, sel = null, selX = null, segLine = null, results = [], shown = [], sortKey = 's', sortDir = -1;
$('zoom').onclick = () => { if (shown.length) map.fitBounds(L.featureGroup(shown.map(r => r.line)).getBounds()); };
const mk = (lbl, col) => L.marker([0, 0], {draggable: true, icon: L.divIcon({className: '', iconSize: [24, 24], iconAnchor: [12, 12],
  html: `<div style="width:24px;height:24px;border-radius:50%;background:${col};color:#fff;font-weight:700;text-align:center;line-height:24px;border:2px solid #fff">${lbl}</div>`})});
const ABCD = ['A', 'B', 'C', 'D'], pt = {};
[['A', '#2b8a3e'], ['B', '#c92a2a'], ['C', '#7048e8'], ['D', '#0c8599']].forEach(([w, col]) =>
  pt[w] = {m: mk(w, col), c: L.circle([0, 0], {radius: +$('rad').value, color: col, weight: 1, fillOpacity: .08})});
$('radv').textContent = $('rad').value + ' m';
function place(which, ll) {
  const p = pt[which], v = [ll.lat, ll.lng]; p.m.setLatLng(ll).addTo(map); p.c.setLatLng(ll).addTo(map);
  if (which === 'A') A = v; else if (which === 'B') B = v; else if (which === 'C') PC = v; else PD = v;
}
ABCD.forEach(w => pt[w].m.on('drag', e => { pt[w].c.setLatLng(e.latlng); }).on('dragend', e => { place(w, e.target.getLatLng()); update(); }));
const showActive = () => ABCD.forEach(w => $('set' + w).className = active === w ? 'on' : '');
function drop(ll) {  // a click on the map or a ride, in the A to B or builder tab, drops a point; true when it did
  if (tab === 'build') { if (!bent) insPt(pts.length, ll); return true; }
  if (tab !== 'ab') return false;
  const w = active || (!A ? 'A' : !B ? 'B' : !PC ? 'C' : !PD ? 'D' : null);
  if (!w) return false;
  place(w, ll); active = null; showActive(); update();
  return true;
}
map.on('click', e => drop(e.latlng));
ABCD.forEach(w => $('set' + w).onclick = () => { active = active === w ? null : w; showActive(); });
if (!HOME) $('homeA').style.display = $('bhome').style.display = 'none';
$('homeA').onclick = () => { place('A', L.latLng(HOME)); active = null; showActive(); update(); };
$('swap').onclick = () => { const a = A, b = B; A = B = null; ['A', 'B'].forEach(w => { pt[w].m.remove(); pt[w].c.remove(); });
  if (b) place('A', L.latLng(b)); if (a) place('B', L.latLng(a)); active = null; showActive(); select(null); update(); };
$('clear').onclick = () => { A = B = PC = PD = null; ABCD.forEach(w => { pt[w].m.remove(); pt[w].c.remove(); }); update(); };
$('rad').oninput = () => { $('radv').textContent = $('rad').value + ' m'; ABCD.forEach(w => pt[w].c.setRadius(+$('rad').value)); };
$('rad').onchange = update;
$('either').onchange = update;
['from', 'to', 'home'].forEach(id => $(id).onchange = refilter);
$('types').onchange = refilter;
// roads shaped like the picked ride's A-to-B stretch (alike() above): the same hills and flats over the same length
let likes = null, likeKey = 'e', likeDir = 1, likeSel = null, likeX = null;  // likeX: the stretch or typed shape searched for
const likeLayer = L.featureGroup().addTo(map);
const LCOLS = [['e', 'Fit', 'Average height difference in metres: lower is closer'], ['diff', 'Differs', 'How it departs from yours'],
               ['gr', 'Gradient', 'Its own average gradient, first half then second half (sorts by the whole place)'],
               ['home', 'From home', 'Straight-line distance from home to its start'], ['n', 'Rides', 'Rides found on it (at least)'],
               ['stops', 'Stopped', 'Rides that stopped on it; for roads never ridden, its lights and signs'], ['date', 'Best ride']];
function clearLikes() { likes = likeSel = null; likeLayer.clearLayers(); $('likeres').innerHTML = ''; }
function runLike(x) {
  const tol = {s: $('tols').value / 100, l: $('toll').value / 100, e: $('tole').value / 100, b: $('tolb').value / 100};
  const un = ROADS.length && $('unridden').checked;
  likeX = x; $('likeres').innerHTML = `<p class="mute">Searching every ${un ? 'road never ridden' : 'shown ride'}…</p>`;
  setTimeout(() => { likes = alike(un ? ROADS : visible(), x.r, x.i, x.j, 25, tol); renderLikes(x, tol, un); }, 30);  // let the message paint first
}
$('like').onclick = () => runLike(selX);
$('likeshape').onclick = () => { const x = shapeRide($('shape').value);
  if (x) runLike(x); else { clearLikes(); $('likeres').innerHTML = '<p class="mute">Type at least 100 m, as metres then gradient %: 1500 6</p>'; } };
$('shape').onkeydown = e => { if (e.key === 'Enter') $('likeshape').click(); };
['tols', 'toll', 'tole', 'tolb'].forEach(id => { const show = () => $(id + 'v').textContent = id === 'tolb' && $(id).value == 0 ? 'any' : '±' + $(id).value + '%';
  show(); $(id).oninput = show; $(id).onchange = () => { if (likes) runLike(likeX); }; });  // a new limit searches again
$('unridden').onchange = () => { if (likes) runLike(likeX); };
const pct = (lbl, f) => Math.abs(f - 1) < .05 ? '' : `${lbl} ${f > 1 ? '+' : '−'}${Math.round(Math.abs(f - 1) * 100)}%`;
const halves = y => { const n = y.length - 1, h = n >> 1, x = n >= 8 ? 2 : 0;  // halves as alike() splits them; x skips the
  const g = (a, b) => (y[b] - y[a]) / ((b - a) * STEP) * 100;  // ends the 125 m smoothing flattens (a typed 6% read 5.8)
  return {gr: g(x, n - x), grt: `${g(x, h).toFixed(1)} then ${g(h, n - x).toFixed(1)}%`}; };
const esc = s => String(s).replace(/[<>&"]/g, c => `&#${c.charCodeAt(0)};`);  // OpenStreetMap names are other people's text
function renderLikes(x, tol, un) {
  if (!likes) { $('likeres').innerHTML = '<p class="mute">This ride recorded no heights, or the stretch is under 100 m: pick another ride.</p>'; return; }
  const rf = likes.ref, relief = Math.round(Math.max(...rf) - Math.min(...rf)), typed = isNaN(likes.bend), yours = typed ? 'Your shape' : 'Your stretch';
  likes.forEach((g, k) => Object.assign(g, halves(shapeOf(g)), {rank: k + 1, n: [...g.ids].filter(i => !String(i).startsWith('osm-')).length,
    date: g.r.s, home: HOME ? dist(HOME[0], HOME[1], g.a[0], g.a[1]) : null,
    label: g.r.ctl ? esc([g.r.n, g.r.mx && g.r.mx + ' km/h', g.r.sf].filter(Boolean).join(' · ')) : `${g.fwd ? '' : '↩ '}${g.r.s.slice(0, 10)} ${g.r.n}`,
    diff: [pct('length', g.sc), pct('1st half', g.fa), pct('2nd half', g.fb),
           typed || Math.abs(g.bd - likes.bend) < 20 ? '' : pct('bends', g.bd / Math.max(likes.bend, 1))].filter(Boolean).join(', ')}));
  $('likeres').innerHTML = `<p class="mute">Places ${km(x.m)} km long${tol.l ? ` (±${Math.round(tol.l * 100)}%)` : ''} with the closest shape first, from the rides the filters show.
    ${yours} is ${relief} m from lowest to highest, ${halves(rf).grt} (Gradient shows each place's own: the limits above let it differ). Fit: the average height difference in metres once lined up, so a fit
    well under that is the same shape. ${typed ? 'A typed shape has no bends, so the bends limit is not used.' : `Your stretch turns
    ${Math.round(likes.bend)}° per km (a straight road reads about 10, a winding one 300 or more).`} Differs: how much longer, steeper
    in each half, or bendier it is than yours (within the limits above).
    ${typed ? '' : 'Your own stretch, and roads overlapping it, are left out. '}Click a heading to sort. Rides: how many rides it was found on; Stopped: how many of those
    stopped on it. ↩: you have only ridden it the other way. Some older devices recorded heights badly: if the list looks
    random, pick a recent ride.${un ? ` Only roads never ridden were searched, with heights from terrain data (about as close
    as two rides of one road): Rides says never, Stopped counts the traffic lights, stop and yield signs and level crossings
    on it, and the last column is the road's name, speed limit and surface where mapped.` : ''}</p><div id="likeplot"></div>` +
    (likes.length ? '<table id="liketab"></table>' : '<p class="mute">No other place with this shape on the shown rides.</p>');
  renderLikeTab();
}
function renderLikeTab() {  // click a heading to sort, like the A-to-B table; # stays the rank by fit
  const t = $('liketab'); if (!t) return;
  const rows = [...likes].sort((a, b) => { const x = a[likeKey], y = b[likeKey];
    return (x == null) - (y == null) || (x < y ? -1 : x > y ? 1 : 0) * likeDir; });
  t.innerHTML = '<tr><th>#</th>' + LCOLS.map(([k, l, tip]) => `<th data-k="${k}"${tip ? ` title="${tip}"` : ''}>${l}${k === likeKey ? (likeDir > 0 ? ' ▲' : ' ▼') : ''}</th>`).join('') + '</tr>' +
    rows.map(g => `<tr class="res${g === likeSel ? ' sel' : ''}" data-k="${g.rank - 1}"><td>${g.rank}</td><td>${g.e.toFixed(1)}</td>` +
      `<td>${g.diff}</td><td>${g.grt}</td><td>${g.home != null ? km(g.home) + ' km' : ''}</td><td>${g.n || 'never'}</td><td>${g.stops}</td>` +
      `<td class="n" title="${g.r.ctl ? g.label : g.r.n}">${g.r.ctl ? g.label : go(g.r, g.label)}</td></tr>`).join('');
  t.querySelectorAll('th[data-k]').forEach(th => th.onclick = () => { const k = th.dataset.k;
    likeDir = k === likeKey ? -likeDir : (k === 'e' || k === 'home' ? 1 : -1); likeKey = k; renderLikeTab(); });
  t.querySelectorAll('tr.res').forEach(tr => tr.onclick = () => { likeSel = likes[+tr.dataset.k]; renderLikeTab(); showLike(likeSel); });
}
function showLike(g) {
  likeLayer.clearLayers();
  const ll = []; for (let k = Math.min(g.k1, g.k2); k <= Math.max(g.k1, g.k2); k++) ll.push([g.r.lat[k], g.r.lon[k]]);
  likeLayer.addLayer(L.polyline(ll, {color: HOT, weight: 8, opacity: 1}));
  likeLayer.addLayer(L.circleMarker(g.a, {radius: 7, color: '#fff', weight: 2, fillColor: '#2b8a3e', fillOpacity: 1})
    .bindTooltip('Start here: the shape runs from this end'));
  map.fitBounds(likeLayer.getBounds(), {maxZoom: 16});
  const y = shapeOf(g), all = [...y, ...likes.ref], lo = Math.min(...all), hi = Math.max(...all), w = 300, h = 90;
  const span = Math.max(y.length, likes.ref.length) - 1;  // one distance scale, so a longer place draws longer
  const line = (v, c) => `<polyline fill="none" stroke="${c}" stroke-width="2" points="${v.map((z, t) =>
    `${(t / span * w).toFixed(1)},${(h - 4 - (z - lo) / (hi - lo || 1) * (h - 8)).toFixed(1)}`).join(' ')}"/>`;
  $('likeplot').innerHTML = `<svg viewBox="0 0 ${w} ${h}" style="width:100%;margin-top:6px" role="img" aria-label="Height profiles">` +
    line(likes.ref, '#868e96') + line(y, HOT) + `</svg><div class="mute">Grey: your stretch. Orange: this place, from the green dot.
    ${Math.round(hi - lo)} m from lowest to highest.</div>`;
}
function refilter() { update(); renderRoutes(); renderSpots(); calcAll(); }  // the builder's roads come from the filtered rides

// route builder: click points in order; each leg is routed over the road graph of the shown rides (graph() above)
let pts = [], legs = [], loop = false, G = null, peek = null, past = [], gen = 0, bent = false;  // gen: which road graph pts and legs belong to
const bLayer = L.featureGroup().addTo(map), LEGCOL = ['#1c7ed6', '#f76707'], SNAP = 300;
const graphNow = () => G || (G = graph(visible(), $('beither').checked));  // built on first use, again after a filter change
const snapPt = ll => { const u = snap(graphNow(), ll, SNAP); return {u, ll: u.length ? [G.la[u[0]], G.lo[u[0]]] : ll}; };
function relink() { if (pts.length < 2) loop = false;
  legs = linkLegs(pts, loop, legs, (a, b) => a.u.length && b.u.length ? ways(graphNow(), a.u, b.u, 3) : []); renderBuild(); }
function edit(f) {  // every change goes through here, so Undo can take it back
  past.push({pts: [...pts], legs: legs.map(g => ({...g})), loop, gen}); if (past.length > 100) past.shift(); f(); relink(); }
const resnap = () => { pts = pts.map(p => snapPt(p.ll)); legs = []; };
function calcAll() { G = null; gen++; resnap(); relink(); }
function undo() { const p = past.pop(); if (!p) return; ({pts, legs, loop} = p); if (p.gen !== gen) resnap(); relink(); }
const insPt = (k, ll) => edit(() => pts.splice(k, 0, snapPt([ll.lat, ll.lng])));
let held = null;  // the point being dragged in the list
const movePt = (from, to) => edit(() => pts.splice(to, 0, pts.splice(from, 1)[0]));  // it takes place to; the others shift along
const hush = () => { bent = true; setTimeout(() => bent = false, 50); };  // the click that ends a drag is not a new point
function bend(k, e) {  // press on leg k's line and drag: a new point where you let go. A press without a drag is left to click
  if (e.originalEvent.button) return;
  map.dragging.disable();
  let m = null;
  const move = v => { if (!m && v.containerPoint.distanceTo(e.containerPoint) < 5) return;
    (m = m || L.marker(v.latlng, {interactive: false, icon: mk('+', '#1c7ed6').options.icon}).addTo(map)).setLatLng(v.latlng); };
  map.on('mousemove', move);
  document.addEventListener('mouseup', v => { map.off('mousemove', move); map.dragging.enable();
    if (!m) return;
    m.remove(); hush(); if (map.getContainer().contains(v.target)) insPt(k + 1, map.mouseEventToLatLng(v)); }, {once: true});  // let go off the map: nothing
}
$('bhome').onclick = () => { const p = snapPt(HOME); if (pts.length && pts[0].ll + '' === p.ll + '') return;  // already starts there
  edit(() => pts.unshift(p)); };
$('bback').onclick = () => edit(() => loop = !loop);
$('brev').onclick = () => edit(() => { pts.reverse(); if (loop) pts.unshift(pts.pop()); });  // a loop keeps its start
$('bundo').onclick = undo;
$('bclear').onclick = () => { if (pts.length) edit(() => pts = []); };
document.addEventListener('keydown', e => { if (tab === 'build' && (e.ctrlKey || e.metaKey) && !e.shiftKey && e.key.toLowerCase() === 'z' &&
  !e.target.matches('input:not([type=checkbox])')) { e.preventDefault(); undo(); } });
$('beither').onchange = calcAll;
const saveCourse = (ext, make) => { const P = courseOf(legs.map(g => g.opts[g.pick])), a = document.createElement('a');
  const name = $('bname').value.trim() || `Route ${km(P[P.length - 1].d)} km`;
  a.href = URL.createObjectURL(new Blob([make(name, P, Date.now())])); a.download = name + ext;
  a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 10000); };
$('btcx').onclick = () => saveCourse('.tcx', tcxCourse);
$('bfit').onclick = () => saveCourse('.fit', fitCourse);
const km = m => (m / 1000).toFixed(1);
function renderBuild() {
  if (peek) { peek.remove(); peek = null; }
  bLayer.clearLayers();
  $('bback').disabled = $('brev').disabled = pts.length < 2; $('bundo').disabled = !past.length; $('bback').className = loop ? 'on' : '';
  const to = k => (k + 1) % pts.length + 1;  // the number of the point leg k ends at: 1 on a loop's way home
  pts.forEach((p, k) => bLayer.addLayer(mk(String(k + 1), !p.u.length ? '#c92a2a' : '#495057').setLatLng(p.ll)
    .bindTooltip(`Point ${k + 1}: drag to move, click to remove`, {offset: [12, 0]})
    .on('click', () => { if (!bent) edit(() => pts.splice(k, 1)); })
    .on('dragend', e => { const ll = e.target.getLatLng(); edit(() => pts[k] = snapPt([ll.lat, ll.lng])); hush(); })));
  legs.forEach((g, k) => { const o = g.opts[g.pick];
    if (o) bLayer.addLayer(L.polyline(o.ll, {color: LEGCOL[k % 2], weight: 6, opacity: .9, interactive: false}))
      .addLayer(L.polyline(o.ll, {weight: 18, opacity: 0})  // unseen and wider, so the line is easy to grab
      .bindTooltip(`${k + 1} to ${to(k)}: ${km(o.m)} km, ${fmtT(o.mov)} moving<br>Drag to go another way`, {sticky: true})
      .on('mousedown', e => bend(k, e)).on('click', e => { L.DomEvent.stop(e); if (!bent) insPt(k + 1, e.latlng); })); });
  $('bpts').innerHTML = pts.map((p, k) => `<span draggable="true" tabindex="0" title="Drag onto another number to change the order">${k + 1} <button title="Remove point ${k + 1}">×</button></span>`).join('');
  [...$('bpts').children].forEach((c, k) => {
    c.querySelector('button').onclick = () => edit(() => pts.splice(k, 1));
    c.onkeydown = e => { const j = k + ({ArrowLeft: -1, ArrowRight: 1}[e.key] || 0);
      if (e.target === c && j !== k && pts[j]) { e.preventDefault(); movePt(k, j); $('bpts').children[j].focus(); } };
    c.ondragstart = e => { held = k; e.dataTransfer.setData('text/plain', k + 1); };  // Firefox drags nothing without data
    c.ondragend = () => held = null;
    c.ondragover = e => { if (held !== null) { e.preventDefault(); c.className = 'over'; } };
    c.ondragleave = () => c.className = '';
    c.ondrop = e => { e.preventDefault(); if (held !== null && held !== k) movePt(held, k); else c.className = ''; held = null; }; });
  const ok = legs.filter(g => g.opts.length), sum = f => ok.reduce((s, g) => s + f(g.opts[g.pick]), 0), miss = legs.length - ok.length;
  $('btotal').innerHTML = !legs.length ? (pts.length ? '<p class="mute">Now drop point 2.</p>' : '') :
    `<p><b>${km(sum(o => o.m))} km, ${fmtT(sum(o => o.mov))} moving</b>` +
    (miss ? ` <span style="color:#c92a2a">(${miss} leg${miss > 1 ? 's' : ''} with no way left out)</span>` : '') + '</p>';
  $('bsave').style.display = legs.length && !miss ? '' : 'none';
  $('blegs').innerHTML = legs.map((g, k) => `<h3>${k + 1} to ${to(k)}${to(k) === 1 ? ' (back to start)' : ''}</h3>` + (g.opts.length
    ? '<table><tr><th>Way</th><th>km</th><th>Moving</th><th>Slower by</th></tr>' +
      g.opts.map((o, w) => `<tr class="res${w === g.pick ? ' sel' : ''}" data-k="${k}" data-w="${w}"><td>${w + 1}</td><td>${km(o.m)}</td>` +
        `<td>${fmtT(o.mov)}</td><td>${w ? fmtT(o.mov - g.opts[0].mov) : 'fastest'}</td></tr>`).join('') + '</table>'
    : `<p class="mute">${[k, to(k) - 1].filter(i => !pts[i].u.length).map(i => `Point ${i + 1} (red) is not within ${SNAP} m of a road you have ridden. `).join('') ||
      `No way from ${k + 1} to ${to(k)} along roads you have ridden, turning only where a ride turned${$('beither').checked ? '' :
        ' and going the way you rode them (tick Use roads both ways)'}. `}` +
      'Move a point, or check the filters.</p>')).join('');
  $('blegs').querySelectorAll('tr.res').forEach(tr => { const g = legs[+tr.dataset.k], w = +tr.dataset.w, o = g.opts[w];
    tr.onclick = () => edit(() => g.pick = w);
    tr.onmouseenter = () => { peek = L.polyline(o.ll, {color: HOT, weight: 9, opacity: 1}).addTo(map); };
    tr.onmouseleave = () => { if (peek) { peek.remove(); peek = null; } }; });
}

// tabs: leaving one puts the map back to all rides (the builder keeps its route: it narrows nothing)
function setTab(t) {
  if (tab === 'routes' && selRoute) pickRoute(null);
  if (tab === 'places' && selPlace) pickPlace(null);
  if (tab === 'spots' && selSpot) pickSpot(selSpot);
  if (tab === 'ab' && (A || B || PC || PD)) $('clear').onclick();
  tab = t; keep();
  if (t === 'spots') $('spotsliders').append($('stopsliders')); else $('routes').before($('stopsliders'));  // one set of sliders and route filters, shown on both tabs
  Object.entries(BOX).forEach(([k, id]) => $(id).style.display = k === t ? '' : 'none');
  $('tabs').querySelectorAll('button').forEach(b => b.className = b.dataset.t === t ? 'on' : '');
  renderRoutes(); renderPlaces(); renderSpots();
}
$('tabs').querySelectorAll('button').forEach(b => b.onclick = () => setTab(b.dataset.t));
setTab(tab);

const COLS = [['s', 'Date'], ['n', 'Ride'], ['el', 'Elapsed'], ['mov', 'Moving'], ['m', 'km'], ['kmh', 'km/h'], ['w', 'W'], ['hr', 'bpm']];
function update() {
  let vis = visible();
  results = [];
  if (A && B) {
    const rad = +$('rad').value, either = $('either').checked;
    for (const r of vis) {
      const m = matchAB(r, A, B, rad, either);
      if (m) { const s = segStats(r, m.i, m.j);
        results.push({r, ...m, ...s, s: r.s, n: r.n, kmh: s.mov ? s.m / s.mov * 3.6 : 0, g: PC || PD ? wayOf(r, m, PC, PD, rad) : null}); }
    }
    vis = results.map(x => x.r);  // a search narrows the map to its matches too
    $('summary').textContent = `${results.length} ride${results.length === 1 ? '' : 's'} went ${either ? 'between A and B' : 'from A to B'}. Clear to see all rides again.`;
  } else $('summary').textContent = A ? 'Now drop B.' : B ? 'Now drop A.' : '';
  const vset = new Set(vis);
  RIDES.forEach(r => { if (vset.has(r)) r.line.addTo(map); else r.line.remove(); });
  shown = vis;
  $('count').textContent = `${vis.length} of ${RIDES.length} rides shown`;
  if (sel && !results.some(x => x.r === sel)) select(null);
  if (routeLayer) routeLayer.bringToFront();
  bLayer.bringToFront();
  render(); renderRoutes(); renderPlaces(); renderSpots();
}
function render() {
  const split = results.some(x => x.g), cols = split ? [...COLS.slice(0, 2), ['g', 'Way'], ...COLS.slice(2)] : COLS;
  const ws = split ? wayStats(results) : [];
  $('ways').innerHTML = !ws.length ? '' : '<tr><th>Way</th><th>Rides</th><th title="Median">Moving</th><th>Slower</th><th>Best</th>' +
    '<th title="Median: moving plus stops">Elapsed</th><th>km</th><th>km/h</th><th>W</th><th>bpm</th></tr>' +
    ws.map((w, k) => `<tr><td><b>${w.g}</b></td><td>${w.n}</td><td>${fmtT(w.mov)}</td><td>${k ? '+' + fmtT(w.mov - ws[0].mov) : ''}</td>` +
      `<td>${fmtT(w.best)}</td><td>${fmtT(w.el)}</td><td>${km(w.m)}</td><td>${w.kmh.toFixed(1)}</td>` +
      `<td>${w.w != null ? Math.round(w.w) : ''}</td><td>${w.hr != null ? Math.round(w.hr) : ''}</td></tr>`).join('') +
    `<caption class="mute" style="caption-side:bottom;text-align:left;padding-top:3px">Middle values (medians) of each way's rides. Few rides,
      or different wind and effort, move these more than the way does: check Rides and W. ↩: ridden B to A.</caption>`;
  const rows = [...results].sort((a, b) => { const x = a[sortKey], y = b[sortKey];
    return (x == null) - (y == null) || (x < y ? -1 : x > y ? 1 : 0) * sortDir; });
  $('res').innerHTML = !results.length ? '' :
    '<tr>' + cols.map(([k, l]) => `<th data-k="${k}">${l}${k === sortKey ? (sortDir > 0 ? ' ▲' : ' ▼') : ''}</th>`).join('') + '</tr>' +
    rows.map((x, k) => `<tr class="res${x.r === sel ? ' sel' : ''}" data-k="${k}"><td>${x.s.slice(0, 10)}</td>` +
      `<td class="n" title="${x.n}">${x.rev ? '↩ ' : ''}${go(x.r, x.n)}</td>${split ? `<td>${x.g}</td>` : ''}<td>${fmtT(x.el)}</td><td>${fmtT(x.mov)}</td><td>${(x.m / 1000).toFixed(1)}</td>` +
      `<td>${x.kmh.toFixed(1)}</td><td>${x.w ?? ''}</td><td>${x.hr ?? ''}</td></tr>`).join('');
  $('res').querySelectorAll('th').forEach(th => th.onclick = () => {
    const k = th.dataset.k; sortDir = k === sortKey ? -sortDir : (k === 'n' ? 1 : -1); sortKey = k; render(); });
  $('res').querySelectorAll('tr.res').forEach(tr => tr.onclick = () => select(rows[+tr.dataset.k]));
}
function select(x) {
  if (sel) sel.line.setStyle(FAINT);
  if (segLine) { segLine.remove(); segLine = null; }
  sel = x ? x.r : null; selX = x;
  clearLikes(); $('like').disabled = !x;
  if (x) {
    sel.line.setStyle({color: '#1c7ed6', weight: 4, opacity: 0.9}).bringToFront();
    const ll = []; for (let k = x.i; k <= x.j; k++) ll.push([sel.lat[k], sel.lon[k]]);
    segLine = L.polyline(ll, {color: '#d9480f', weight: 6, opacity: 0.95}).addTo(map);
    map.fitBounds(L.featureGroup([sel.line]).getBounds(), {maxZoom: 15});
  }
  render();
}
update();
})();
</script></body></html>
"""


def banner(st, now):
    """The last fetch's outcome for the top of the page: red only when the user has to act (the key), or after 3 days without Garmin."""
    if st.get("ok", True):
        return ""
    since, msg = st.get("since", st["when"]), html.escape(st["msg"].rstrip("."))
    if not st.get("key") and (now - dt.datetime.strptime(since, "%Y-%m-%d %H:%M")).days < 3:
        return (f'<div class="mute" title="{msg}">Garmin did not answer on {html.escape(st["when"])}, so the newest rides may be missing. '
                'The next refresh tries again; nothing to do.</div>')
    return ('<div style="background:#c92a2a;color:#fff;padding:6px 9px;border-radius:6px;margin-bottom:6px">'
            f'No new rides from Garmin since {html.escape(since)}: {msg}.</div>')


def build():
    recs = [json.loads(p.read_text()) for p in sorted(CACHE.glob("*.json"))]
    rides = sorted((encode(r) for r in recs if r["track"]["lat"]), key=lambda r: r["s"])
    rts = [x for x in loops.routes(recs) if x["far"] >= 1]  # under 1 km out = trainer or a circuit
    pls = loops.places(recs)
    st = json.loads(STATUS.read_text()) if STATUS.exists() else {}
    roads = json.loads(ROADS.read_text(encoding="utf-8")) if ROADS.exists() else []  # roads.py: roads never ridden
    latest = max((r["s"][:10] for r in rides), default="none")
    updated = f"Updated {dt.datetime.now():%Y-%m-%d %H:%M}. Latest ride {latest}."
    page = (PAGE.replace("LEAFLET", LEAFLET).replace("__MATCHER__", MATCHER_JS)
            .replace("__BANNER__", banner(st, dt.datetime.now())).replace("__UPDATED__", updated)
            .replace("__DATA__", base64.b64encode(gzip.compress(json.dumps(
                {"rides": rides, "routes": rts, "places": pls, "roads": roads}, separators=(",", ":")).encode(), 9, mtime=0)).decode()))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(page, encoding="utf-8")
    print(f"{len(rides)} rides ({len(recs) - len(rides)} without GPS skipped), {len(rts)} routes, {len(pls)} repeat places, "
          f"{len(roads)} roads never ridden -> {OUT} "
          f"({OUT.stat().st_size / 1e6:.1f} MB)")


def check_course(made):
    """The route builder's Garmin courses, read back by fetch.py's own TCX and FIT readers (fitdecode checks the CRCs)."""
    import io
    import fitdecode
    import fetch
    pts, tcx, fit = made[0], made[1].encode(), base64.b64decode(made[2])
    raw = [(round(p["la"], 5), round(p["lo"], 5), p["t"]) for p in pts]
    for kind, got in (("TCX", fetch.parse_tcx(tcx)), ("FIT", fetch.parse_fit(fit))):
        want = [(a, b, c) for a, b, c in raw if any(g[2] == c for g in got)]
        assert len(got) > len(pts) * .9 and all(abs(g[0] - w[0]) < 2e-5 and abs(g[1] - w[1]) < 2e-5 and g[2] == w[2] for g, w in zip(got, want)), \
            f"{kind} points come back where and when they were: {len(got)} of {len(pts)}"
        assert abs(got[-1][3] - pts[-1]["d"]) <= 1, f"{kind} distance: {got[-1][3]} against {pts[-1]['d']}"
    with fitdecode.FitReader(io.BytesIO(fit), check_crc=fitdecode.CrcCheck.RAISE, error_handling=fitdecode.ErrorHandling.RAISE) as fr:
        ms = [m for m in fr if isinstance(m, fitdecode.FitDataMessage)]
    assert [m.name for m in ms if m.name != "record"] == ["file_id", "course", "lap", "event", "event"] and ms[-1].name == "event", "Garmin's message order"
    assert ms[0].get_value("type") == "course" and ms[1].get_value("name") == "A <b> & é" and ms[1].get_value("sport") == "cycling", "type, name, sport"
    assert ms[3].get_value("event_type") == "start" and ms[-1].get_value("event_type") == "stop_disable_all", "timer start and stop"
    print("Garmin course OK: 8 assertions")


def self_test():
    """Synthetic tracks along a meridian: A at 0.000 lat, B at 0.010 (about 1.1 km apart)."""
    def ride(rid, lats, lon=0.0, step=10, alt=None):
        n = len(lats)
        return encode({"activityId": rid, "activityName": rid, "startTimeLocal": "2026-01-01 08:00:00",
                       "type": "cycling", "distance": None, "movingDuration": n * step, "duration": None,
                       "track": {"lat": lats, "lon": lon if isinstance(lon, list) else [lon] * n, "t": [k * step for k in range(n)],
                                 "d": [None] * n, "alt": alt or [None] * n, "hr": [140] * n, "pw": [200] * n}})
    up = [k / 1000 for k in range(-3, 14)]           # passes A then B
    fixture = [ride("ab", up), ride("ba", up[::-1]), ride("miss", up, lon=0.01),  # 'miss' runs ~1.1 km east
               ride("loop", up + up[::-1] + up)]                                  # A, B, A, B: shortest A->B wins
    # route builder: no single ride goes from (0, 0) to (0.01, 0.01). 'n' goes north and 'e' east (10 s a point), straight
    # across each other at (0.01, 0); 't' turned there from n onto e. 'slow' goes east, then north (14 s a point); 'far' goes
    # 5 km round (over 1.5x as slow: a detour, not listed). 'up' and 'down' are the two carriageways of a road 49 m apart;
    # 'side' is another road going the same way as 'up', 30 m east of it and in the same cells.
    # 'paused' moves 111 m in every 40 s gap: the watch was off, so nobody knows the road between.
    k11, k13 = [k / 1000 for k in range(11)], [k / 1000 for k in range(-2, 11)]
    roads = [ride("n", [k / 1000 for k in range(13)]), ride("e", [0.01] * 13, k13),
             ride("t", [0.008, 0.009, 0.01, 0.01, 0.01], [0, 0, 0, 0.001, 0.002]),
             ride("up", k11, 0.02978), ride("down", k11[::-1], 0.03022), ride("side", k11, 0.03005), ride("paused", k11, 0.05, 40),
             ride("slow", [0.0] * 11 + k11[1:], k11 + [0.01] * 10, 14),
             ride("far", [-k / 1000 for k in range(11)] + [-0.01] * 20 + [-0.01 + k / 1000 for k in range(1, 21)] + [0.01] * 10,
                  [0.0] * 11 + [k / 1000 for k in range(1, 21)] + [0.02] * 20 + [0.02 - k / 1000 for k in range(1, 11)])]
    # roads alike: a dip sprint (20 m down, flat, 5 m up) on 'ref', the same shape 300 m higher on 'same', on 'back' ridden
    # the other way (it heads south, so the dip begins at its far end, lat 0.004), a steady climb on 'hill', and 'flat0' with no heights
    dip = lambda x: -20 * x / .4 if x < .4 else -20 if x < .8 else -20 + 5 * (x - .8) / .2  # noqa: E731
    shape = [dip(k / 60) for k in range(61)]
    line = lambda k0, n: [(k0 + k) * 0.0002 for k in range(n)]  # noqa: E731
    alike_rides = [ride("ref", line(0, 100), 0.2, 4, [1000.0] * 20 + [1000 + v for v in shape] + [1005.0] * 19),
                   ride("same", line(0, 150), 0.25, 4, [1300.0] * 40 + [1300 + v for v in shape] + [1305.0] * 49),
                   ride("same2", line(-10, 160), 0.25, 4, [1300.0] * 50 + [1300 + v for v in shape] + [1305.0] * 49),
                   ride("back", line(0, 100)[::-1], 0.3, 4, ([1000.0] * 20 + [1000 + v for v in shape] + [1005.0] * 19)[::-1]),
                   ride("hill", line(0, 100), 0.35, 4, [1000.0 + k for k in range(100)]),
                   ride("flat0", line(0, 100), 0.4, 4),
                   # the dip 20% longer at the same gradients (so 20% deeper), and with its first half 30% steeper
                   ride("long", line(0, 113), 0.45, 4, [1000.0] * 20 + [1000 + 1.2 * dip(k / 72) for k in range(73)] + [1006.0] * 20),
                   ride("steep", line(0, 100), 0.5, 4, [1000.0] * 20 + [1000 + (1.3 * dip(k / 60) if k <= 30 else dip(k / 60) - 6)
                                                                        for k in range(61)] + [999.0] * 19)]
    # the dip on a road zigzagging 40 degrees either side of north every 5 points (each point still 22 m along the road)
    zz = [1 if (k // 5) % 2 else -1 for k in range(100)]
    zlat = [sum(0.0002 * math.cos(math.radians(40)) for _ in range(k)) for k in range(100)]
    zlon = [0.55 + sum(0.0002 * math.sin(math.radians(40)) * zz[q] for q in range(k)) for k in range(100)]
    alike_rides.append(ride("wiggle", zlat, zlon, 4, [1000.0] * 20 + [1000 + v for v in shape] + [1005.0] * 19))
    # a road never ridden (roads.py): the dip again, no times, traffic lights at points 30 and 50 on it and 90 past it
    import roads as rd
    alike_rides.append(rd.record(7, line(0, 100), [0.65] * 100, [1000.0] * 20 + [1000 + v for v in shape] + [1005.0] * 19,
                                 {"name": "Dip <Rd>", "maxspeed": "60"}, [30, 50, 90]))
    way = lambda i, ns, pts: {"id": i, "nodes": ns, "tags": {}, "geometry": [{"lat": a, "lon": b} for a, b in pts]}  # noqa: E731
    north, on, east = way(1, [1, 2, 3], [(0, 0), (.001, 0), (.002, 0)]), way(2, [3, 4], [(.002, 0), (.004, 0)]), way(3, [3, 5], [(.002, 0), (.002, .002)])
    assert sorted(len(p) for p, _ in rd.chains([north, on, east])) == [2, 4], "a road carries straight on through a side street"
    assert sorted(len(p) for p, _ in rd.chains([north, east])) == [2, 3], "but never turns a corner"
    assert rd.pieces([False] * 20 + [True] * 4 + [False] * 20 + [True] * 10 + [False] * 5) == [(0, 44)], \
        "a 100 m ridden crossing stays in; a 250 m ridden stretch cuts it, and the 125 m left after is too short"
    print("roads never ridden OK: 3 assertions")
    now, down = dt.datetime(2026, 1, 5, 21, 5), {"ok": False, "when": "2026-01-05 21:00", "since": "2026-01-04 21:00", "msg": "504"}
    red = lambda **k: "#c92a2a" in banner({**down, **k}, now)  # noqa: E731
    assert banner({"ok": True}, now) == "" and banner({}, now) == "", "a fetch that worked says nothing"
    assert not red() and "did not answer" in banner(down, now), "Garmin down for a day is a quiet note"
    assert red(since="2026-01-02 21:00") and red(key=True), "3 days down, or a refused key, is a red banner"
    print("fetch banner OK: 3 assertions")
    assert "al" in ride("good", line(0, 100), 0.6, 4, [1000.0 + k for k in range(100)]), "a steady 45 m/km climb keeps its heights"
    assert "al" not in ride("drift", line(0, 100), 0.6, 4, [1000.0 + 4 * k for k in range(100)]), "a ride drifting 180 m/km loses them"
    js = MATCHER_JS + """
const R = %s.map(decode), A = [0, 0], B = [0.01, 0], by = id => R.find(r => r.id === id);
const assert = (c, m) => { if (!c) { console.error('FAIL: ' + m); process.exit(1); } };
const ab = matchAB(by('ab'), A, B, 100, false);
assert(ab && ab.i === 3 && ab.j === 13, 'A then B matches at the closest points ' + JSON.stringify(ab));
const s = segStats(by('ab'), ab.i, ab.j);
assert(s.el === 100 && Math.abs(s.m - 1112) < 5 && s.hr === 140 && s.w === 200, 'segment stats ' + JSON.stringify(s));
assert(matchAB(by('ba'), A, B, 100, false) === null, 'B then A does not match one-way');
const rev = matchAB(by('ba'), A, B, 100, true);
assert(rev && rev.rev, 'B then A matches with either direction');
assert(matchAB(by('miss'), A, B, 100, true) === null, 'a track that misses A never matches');
const lp = matchAB(by('loop'), A, B, 100, false);
assert(lp && lp.i === 3 && lp.j === 13, 'first A->B pass on a repeated loop ' + JSON.stringify(lp));
assert(matchAB(by('miss'), A, B, 1200, false) !== null, 'radius is honoured');
const Cv = [0.005, 0], Dv = [0.005, 0.01];  // C on the 'ab' road, D on the 'miss' road 1.1 km east
assert(wayOf(by('ab'), ab, Cv, Dv, 100) === 'C', 'a ride through C goes the C way');
assert(wayOf(by('ab'), ab, [-0.003, 0], null, 100) === 'Other', 'passing C before A does not count: only the A-to-B stretch');
assert(wayOf(by('ba'), rev, null, Cv, 100) === '↩ D', 'the other direction is its own way');
const WS = wayStats([{g: 'C', mov: 300, el: 400, m: 1000, kmh: 12, w: 200, hr: null}, {g: 'C', mov: 100, el: 120, m: 1000, kmh: 36, w: null, hr: null},
                     {g: 'C', mov: 110, el: 130, m: 1000, kmh: 33, w: 220, hr: null}, {g: 'D', mov: 90, el: 200, m: 900, kmh: 36, w: 250, hr: 150}]);
assert(WS.length === 2 && WS[0].g === 'D' && WS[1].n === 3 && WS[1].mov === 110 && WS[1].best === 100 && WS[1].w === 210 && WS[1].hr === null,
       'per way: fastest median first, medians skip missing W ' + JSON.stringify(WS));
console.log('matcher OK: 11 assertions');
const RD = %s.map(decode), G = graph(RD, false), P1 = snap(G, [0.0002, 0.0001], 300), P2 = snap(G, [0.01, 0.0098], 300);
assert(snap(G, [0.005, 0.005], 300).length === 0, 'nothing ridden within 300 m of the middle');
const W = ways(G, P1, P2, 3), sum = W.map(w => [w.mov, Math.round(w.m)]);
assert(W.length === 2 && W[0].mov === 200 && Math.abs(W[0].m - 2220) < 20 && W[0].ll.some(p => p[0] > 0.0099 && p[1] < 0.0001) && W[1].mov === 280,
       'north then east (three rides joined), then east then north; the 5 km detour is left out ' + JSON.stringify(sum));
assert(ways(G, P2, P1, 3).length === 0, 'roads ridden one way are not routed the other way');
const GE = graph(RD, true);
assert(ways(GE, snap(GE, [0.01, 0.0098], 300), snap(GE, [0.0002, 0.0001], 300), 3)[0].mov === 200, 'unless roads count both ways');
const GB = graph(RD.filter(r => r.id !== 't'), false), WB = ways(GB, snap(GB, [0.0002, 0.0001], 300), snap(GB, [0.01, 0.0098], 300), 3);
assert(WB.length === 1 && WB[0].mov === 280, 'a crossing nobody turned at is a bridge, not a junction ' + JSON.stringify(WB.map(w => w.mov)));
const UP = snap(G, [0.001, 0.02978], 300);
assert(ways(G, UP, snap(G, [0.005, 0.03022], 300), 3).length === 0, 'no U-turn onto the other carriageway');
const ON = ways(G, UP, snap(G, [0.005, 0.02978], 300), 3)[0];
assert(ON.mov === 40, 'but on along the same one');
assert(ON.ll.every(p => Math.abs(p[1] - 0.02978) < 1e-6), 'drawn on the road ridden, not between it and the one beside it');
assert(ways(G, UP, snap(G, [0.005, 0.03008], 300), 3).length === 0, 'no hop onto a road beside it going the same way');
assert(ways(G, snap(G, [0.001, 0.05], 300), snap(G, [0.005, 0.05], 300), 3).length === 0, 'no way across a stretch moved with the watch paused');
let calcs = 0; const calc = () => { calcs++; return []; }, [a1, a2, a3, a4] = [1, 2, 3, 4].map(n => ({n})), ends = L => L.map(g => g.a.n + '' + g.b.n).join();
const L3 = linkLegs([a1, a2, a3], true, [], calc), L4 = linkLegs([a1, a2, a3, a4], true, L3, calc);
assert(ends(L3) === '12,23,31' && ends(L4) === '12,23,34,41', 'a point added to a loop goes in before the way back ' + ends(L4));
assert(calcs === 5 && L4[0] === L3[0], 'and only the two legs it touches are worked out again');
assert(ends(linkLegs([a1, a3, a4], true, L4, calc)) === '13,34,41' && calcs === 6, 'taking a point out joins the points either side of it');
assert(ends(linkLegs([a1, a2], true, [], calc)) === '12,21' && !linkLegs([a1], true, [], calc).length, 'two points make an out and back, one makes nothing');
console.log('route builder OK: 14 assertions');
const CP = courseOf([W[0], {...W[0], ll: [...W[0].ll].reverse()}]), CAT = Date.UTC(2026, 0, 5, 6);
assert(CP.every((p, k) => !k || p.t > CP[k - 1].t && p.d > CP[k - 1].d) && Math.abs(CP[CP.length - 1].t - 400) < 9, 'a course only ever goes forward ' + CP[CP.length - 1].t);
console.log('COURSE ' + JSON.stringify([CP, tcxCourse('A <b> & é', CP, CAT), Buffer.from(fitCourse('A <b> & é', CP, CAT)).toString('base64')]));
const LK = %s.map(decode), lk = id => LK.find(r => r.id === id);
const res = alike(LK, lk('ref'), 20, 80), at = id => res.findIndex(g => g.r.id === id);
assert(at('ref') < 0 && res.length, 'the marked stretch is left out of its own results ' + JSON.stringify(res.map(g => [g.r.id, g.e])));
assert(at('same') >= 0 && res[at('same')].e < 1 && res[at('same')].fwd, 'the same shape elsewhere, 300 m higher, is close');
assert(at('back') >= 0 && res[at('back')].e < 1 && !res[at('back')].fwd, 'and ridden the other way it is found, marked as the other way');
assert(Math.abs(res[at('back')].a[0] - 0.004) < .001, 'its start is the end the shape runs from, not where the ride began ' + res[at('back')].a);
const atSame = res.filter(g => Math.abs(g.a[1] - 0.25) < .001);
assert(atSame.length === 1 && atSame[0].ids.size === 2, 'two rides of one road make one row ' + JSON.stringify(atSame.map(g => [g.r.id, g.ids.size])));
assert(res.filter(g => g.r.id === 'hill').every(g => g.e > 3), 'a steady climb is a poor fit');
assert(alike(LK, lk('flat0'), 20, 80) === null, 'a ride with no heights cannot be a reference');
const fitOf = (rs, id) => Math.min(...rs.filter(g => g.r.id === id).map(g => g.e)), one = (rs, id) => rs.find(g => g.r.id === id);
assert(fitOf(res, 'long') > 1.5 && fitOf(res, 'steep') > 1.5, 'with no tolerance a longer or steeper dip is a poor fit ' + [fitOf(res, 'long'), fitOf(res, 'steep')]);
const rl = alike(LK, lk('ref'), 20, 80, 25, {l: .2}), rs = alike(LK, lk('ref'), 20, 80, 25, {s: .3, e: .3});
assert(fitOf(rl, 'long') < 1 && Math.abs(one(rl, 'long').sc - 1.2) < .01, 'a 20%% length tolerance finds the longer dip ' + JSON.stringify(one(rl, 'long')?.e));
assert(fitOf(rs, 'steep') < 1 && Math.abs(one(rs, 'steep').fa - 1.3) < .1 && Math.abs(one(rs, 'steep').fb - 1) < .1,
       'a 30%% steepness tolerance finds the steeper start, and says so ' + JSON.stringify([one(rs, 'steep')?.e, one(rs, 'steep')?.fa, one(rs, 'steep')?.fb]));
assert(fitOf(rs, 'same') < 1 && Math.abs(one(rs, 'same').fa - 1) < .05, 'the same shape still fits as itself');
const rb = alike(LK, lk('ref'), 20, 80, 25, {b: .5});
assert(fitOf(res, 'wiggle') < 1 && one(res, 'wiggle').bd > 200, 'a winding road with the same hills matches when bends are not checked ' + one(res, 'wiggle')?.bd);
assert(!one(rb, 'wiggle') && fitOf(rb, 'same') < 1 && res.bend < 20, 'but not when they are; the straight one still does ' + res.bend);
// the fixture's dip typed in: 61 points 22 m apart, 20 m down over the first 24 gaps, flat for 24, 5 m up over the last 12
const SH = shapeRide('530 -3.77, 530 0, 265 1.89'), rt = alike(LK, SH.r, SH.i, SH.j);
assert(fitOf(rt, 'same') < 1 && fitOf(rt, 'back') < 1, 'a typed dip finds the dip, both ways ' + JSON.stringify(rt.slice(0, 3).map(g => [g.r.id, g.e])));
assert(rt.some(g => g.r.id === 'ref') && rt.filter(g => g.r.id === 'hill').every(g => g.e > 3), 'it has no own stretch to leave out, and the climb fits badly');
assert(shapeRide('50 3') === null && shapeRide('1500 6').r.ele[60] === 90, 'under 100 m is refused; 1500 6 climbs 90 m');
const osm = res.find(g => g.r.id === 'osm-7');
assert(osm && osm.e < 1 && osm.stops === 2, 'a road never ridden is found, its lights on the stretch counted ' + JSON.stringify(osm && [osm.e, osm.stops]));
console.log('roads alike OK: 17 assertions');
""" % (json.dumps(fixture), json.dumps(roads), json.dumps(alike_rides))
    # the route library: two rides of one road with a stop at the same place both times, plus another road
    def rec(rid, lon, stop_at=None):
        lat, t, now = [k * 0.0002 for k in range(500)], [], 0  # 11 km north at 20 km/h
        for k in range(500):
            now += 64 if k == stop_at else 4
            t.append(now)
        return {"activityId": rid, "activityName": rid, "startTimeLocal": "2026-01-05 06:00:00", "type": "road_biking",
                "distance": 11000.0, "movingDuration": 2000, "duration": 2060, "elevationGain": 0,
                "track": {"lat": lat, "lon": [lon] * 500, "t": t, "d": [None] * 500, "alt": [1000.0] * 500,
                          "hr": [None] * 500, "pw": [200] * 500}}
    recs = [rec("a", 0.0, 250), rec("b", 0.0, 250), rec("c", 0.05)]
    rts = loops.routes(recs)
    assert len(rts) == 1 and sorted(rts[0]["ids"]) == ["a", "b"], "two rides of one road make one route; c is apart"
    sh = rts[0]["sh"][70]
    assert max(sh[:240]) == 0 and max(sh[240:260]) == 100 and max(sh[262:]) == 0, f"only the shared stop is marked: {sh[240:262]}"
    def reps_ride(rid):
        lat, lon, pw = [0.0] * 200, [-0.04 + k * 0.0002 for k in range(200)], [150] * 200  # warm-up east
        for _ in range(3):
            up = [k * 0.0002 for k in range(110)]
            lat += up + up[::-1]; lon += [0.0] * 220; pw += [300] * 110 + [150] * 110      # rep north, easy back
        lat += [0.0] * 200; lon += [-k * 0.0002 for k in range(200)]; pw += [150] * 200
        n = len(lat)
        return {"activityId": rid, "activityName": rid, "startTimeLocal": "2026-01-06 06:00:00", "type": "road_biking",
                "distance": None, "movingDuration": n * 4, "duration": n * 4, "elevationGain": 0,
                "track": {"lat": lat, "lon": lon, "t": [k * 4 for k in range(n)], "d": [None] * n, "alt": [1000.0] * n,
                          "hr": [None] * n, "pw": pw}}
    pls = loops.places([reps_ride("r1"), reps_ride("r2"), rec("flat", 0.0)])
    assert len(pls) == 1 and sorted(pls[0]["ids"]) == ["r1", "r2"], f"two sessions on one road make one place: {pls}"
    assert pls[0]["nreps"] == 3 and pls[0]["both"] == 0, f"3 reps, all heading north: {pls[0]}"
    assert all(380 <= x["rec"] <= 500 for x in pls[0]["sess"]), f"~7 min easy between reps: {pls[0]['sess']}"
    print("route library OK: 5 assertions")
    js += """
const X = %s, M = decode(%s);
const st = stretches(M, X, 70, 25, 480);
assert(st.length === 2 && st[0].j < 250 && st[1].i > 250, 'the shared stop splits the road in two ' + JSON.stringify(st));
assert(st.every(x => x.s >= 960 && x.s <= 1000), 'each half is ~16 min moving ' + JSON.stringify(st));
assert(stretches(M, X, 70, 101, 480).length === 1, 'a stop no ride reaches the threshold for does not split');
assert(stretches(M, X, 70, 25, 1200).length === 0, 'the shortest-stretch slider drops short ones');
console.log('stretch finder OK: 4 assertions');
""" % (json.dumps(rts[0]), json.dumps(encode(next(r for r in recs if r["activityId"] == rts[0]["med"]))))
    try:
        res = subprocess.run(["node", "-"], input=js, encoding="utf-8", capture_output=True)  # utf-8: cp1252 hung on a non-ASCII test message
    except FileNotFoundError:
        sys.exit("self-test needs node on PATH (the matcher is the page's own JavaScript)")
    print("\n".join(x for x in res.stdout.strip().splitlines() if not x.startswith("COURSE ")))  # both: a failure after some tests passed is on stderr
    print(res.stderr.strip())
    if not res.returncode:
        check_course(json.loads(next(x for x in res.stdout.splitlines() if x.startswith("COURSE "))[7:]))
    sys.exit(res.returncode)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true")
    self_test() if ap.parse_args().self_test else build()
