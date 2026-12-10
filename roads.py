"""Write ~/.route-browser/roads.json: roads within 30 km of home you have never ridden, with terrain heights, for Roads alike.

    python roads.py   # then python build_map.py; run again now and then for new roads

Downloads once, into ~/.route-browser: the OpenStreetMap roads in a box 30 km round home (one Overpass query: osm.json)
and the Copernicus GLO-30 terrain tiles covering it (public, no login: dem/). Delete osm.json to fetch the roads again.
Home is the most common start point, as on the page. Your rides never leave this computer; only the box does.
"""
import collections
import json
import math
import urllib.parse
import urllib.request

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

import build_map
import loops

HOME = build_map.HOME
OSM, DEM, OUT = HOME / "osm.json", HOME / "dem", HOME / "roads.json"
KINDS = "trunk|primary|secondary|tertiary|unclassified|residential"  # never motorway: no bikes
RADIUS, STEP = 30000, 25  # metres; STEP as in the page's profile()
TURN = 30  # degrees off straight that still continues the same road through a junction
NEAR_RIDE, CROSSING, MIN_RUN = 25, 150, 300  # ridden = within ~25 m of a ride; a ridden run up to 150 m is a crossing, kept


def home(recs):
    cells = collections.defaultdict(list)
    for r in recs:
        cells[(round(r["track"]["lat"][0] * 500), round(r["track"]["lon"][0] * 500))].append(r)
    rs = max(cells.values(), key=len)
    return sum(r["track"]["lat"][0] for r in rs) / len(rs), sum(r["track"]["lon"][0] for r in rs) / len(rs)


def fetch_osm(box):
    if not OSM.exists():
        s, w, n, e = box
        b = f"({s:.4f},{w:.4f},{n:.4f},{e:.4f})"
        q = (f'[out:json][timeout:300];way["highway"~"^({KINDS})$"]{b};out geom;'
             f'(node["highway"~"^(traffic_signals|stop|give_way)$"]{b};node["railway"="level_crossing"]{b};);out;')
        req = urllib.request.Request("https://overpass-api.de/api/interpreter", urllib.parse.urlencode({"data": q}).encode(),
                                     headers={"User-Agent": "route-browser"})
        with urllib.request.urlopen(req, timeout=600) as f:
            OSM.write_bytes(f.read())
    return json.loads(OSM.read_text(encoding="utf-8"))["elements"]


def load_dem(box):
    """{(lat, lon) floor: (heights, west, north, deg per pixel x, y)}, downloading tiles not yet on disk."""
    DEM.mkdir(parents=True, exist_ok=True)
    tiles = {}
    for la in range(math.floor(box[0]), math.floor(box[2]) + 1):
        for lo in range(math.floor(box[1]), math.floor(box[3]) + 1):
            s = f"Copernicus_DSM_COG_10_{'N' if la >= 0 else 'S'}{abs(la):02d}_00_{'E' if lo >= 0 else 'W'}{abs(lo):03d}_00_DEM"
            f = DEM / (s + ".tif")
            if not f.exists():
                urllib.request.urlretrieve(f"https://copernicus-dem-30m.s3.amazonaws.com/{s}/{s}.tif", f)
            im = Image.open(f)
            tp, sc = im.tag_v2[33922], im.tag_v2[33550]  # GeoTIFF tie point (pixel corner) and pixel size
            tiles[(la, lo)] = (np.array(im, dtype=np.float64), tp[3], tp[4], sc[0], sc[1])
    return tiles


def heights(tiles, lat, lon):
    """Bilinear between pixel centres; NaN off the tiles."""
    out = np.full(len(lat), np.nan)
    for (la, lo), (a, x0, y0, sx, sy) in tiles.items():
        m = (np.floor(lat) == la) & (np.floor(lon) == lo)
        if m.any():
            c, r = (lon[m] - x0) / sx - .5, (y0 - lat[m]) / sy - .5
            c0, r0 = np.clip(np.floor(c).astype(int), 0, a.shape[1] - 2), np.clip(np.floor(r).astype(int), 0, a.shape[0] - 2)
            fc, fr = c - c0, r - r0
            out[m] = (a[r0, c0] * (1 - fc) * (1 - fr) + a[r0, c0 + 1] * fc * (1 - fr)
                      + a[r0 + 1, c0] * (1 - fc) * fr + a[r0 + 1, c0 + 1] * fc * fr)
    return out


def chains(ways):
    """OSM ways (out geom) -> [(points, tags)]: split at junctions, then joined through each junction to the edge that
    carries straightest on (under TURN degrees off straight, the same name first), so a road is one piece across its
    side streets but a venue never turns a corner."""
    use = collections.Counter(n for w in ways for n in w["nodes"])
    edges = []  # (points, tags, metres)
    for w in ways:
        ns, g, a = w["nodes"], [(p["lat"], p["lon"]) for p in w["geometry"]], 0
        for k in range(1, len(ns)):
            if use[ns[k]] > 1 or k == len(ns) - 1:
                pts = g[a:k + 1]
                edges.append((pts, w.get("tags", {}), sum(loops.dist(*p, *q) for p, q in zip(pts, pts[1:])), ns[a], ns[k]))
                a = k

    def head(e, side):  # direction leaving the junction along edge e, from a point about 25 m along it
        pts = edges[e][0] if side == 0 else edges[e][0][::-1]
        p, acc = pts[0], 0.0
        for a, q in zip(pts, pts[1:]):
            acc += loops.dist(*a, *q)
            if acc >= 25:
                break
        return math.atan2((q[1] - p[1]) * math.cos(math.radians(p[0])), q[0] - p[0])

    at = collections.defaultdict(list)
    for e, x in enumerate(edges):
        at[x[3]].append((e, 0))
        at[x[4]].append((e, 1))
    link = {}
    for es in at.values():
        cand = []
        for x in range(len(es)):
            for y in range(x + 1, len(es)):
                (e1, s1), (e2, s2) = es[x], es[y]
                if e1 == e2:
                    continue
                d = abs(head(e1, s1) - head(e2, s2)) % (2 * math.pi)
                off = math.degrees(math.pi - min(d, 2 * math.pi - d))  # 0 = straight on
                if off < TURN:
                    n1, n2 = edges[e1][1].get("name"), edges[e2][1].get("name")
                    cand.append((n1 != n2, off, es[x], es[y]))
        for _, _, a, b in sorted(cand):
            if a not in link and b not in link:
                link[a], link[b] = b, a
    seen, out = set(), []

    def walk(e, side):  # enter edge e at its `side` end and carry on through the links
        pts, used = [], []
        while e not in seen:
            seen.add(e)
            used.append(e)
            g = edges[e][0] if side == 0 else edges[e][0][::-1]
            pts += g[1:] if pts else g
            if (e, 1 - side) not in link:
                break
            e, side = link[(e, 1 - side)]
        out.append((pts, edges[max(used, key=lambda u: edges[u][2])][1]))

    for e in range(len(edges)):
        for side in (0, 1):
            if e not in seen and (e, side) not in link:
                walk(e, side)
    for e in range(len(edges)):  # what is left is closed loops
        if e not in seen:
            walk(e, 0)
    return out


def resample(pts, cs):
    la, lo = np.array(pts, dtype=np.float64).T
    d = np.r_[0, np.cumsum(np.hypot(np.diff(la) * 110540, np.diff(lo) * 111320 * cs))]
    s = np.arange(0, d[-1], STEP)
    return np.interp(s, d, la), np.interp(s, d, lo)


class Ridden:
    """Every ride densified to 10 m on a grid of NEAR_RIDE cells; a point is ridden if its cell or a neighbour is."""

    def __init__(self, recs, box, cs):
        self.s, self.w, self.dy, self.dx = box[0], box[1], NEAR_RIDE / 110540, NEAR_RIDE / (111320 * cs)
        keys = []
        for r in recs:
            tr = r["track"]
            d = np.array(loops.fill_d(tr), dtype=np.float64)
            if d[-1] <= 0:
                continue
            s = np.arange(0, d[-1], 10.0)
            la, lo = np.interp(s, d, tr["lat"]), np.interp(s, d, tr["lon"])
            m = (la >= box[0]) & (la <= box[2]) & (lo >= box[1]) & (lo <= box[3])
            if m.any():
                keys.append(np.unique(self.key(la[m], lo[m])))
        self.cells = np.unique(np.concatenate(keys)) if keys else np.zeros(0, np.int64)

    def key(self, la, lo, dy=0, dx=0):
        return (np.round((la - self.s) / self.dy).astype(np.int64) + dy) * 1_000_000 + np.round((lo - self.w) / self.dx).astype(np.int64) + dx

    def __call__(self, la, lo):
        return np.any([np.isin(self.key(la, lo, dy, dx), self.cells) for dy in (-1, 0, 1) for dx in (-1, 0, 1)], axis=0)


def pieces(ridden):
    """(a, b) runs of samples to keep: ridden runs longer than CROSSING cut the road, shorter ones stay; MIN_RUN or more."""
    cut, out, a, k = np.zeros(len(ridden), bool), [], 0, 0
    while k < len(ridden):
        if ridden[k]:
            j = k
            while j < len(ridden) and ridden[j]:
                j += 1
            if (j - k) * STEP > CROSSING:
                cut[k:j] = True
            k = j
        else:
            k += 1
    for k in range(len(cut) + 1):
        if k == len(cut) or cut[k]:
            if (k - a) * STEP >= MIN_RUN:
                out.append((a, k))
            a = k + 1
    return out


def record(k, la, lo, el, tags, ctl):
    """A road as the page's ride record (build_map.encode's shape): no times, heights every STEP m, and ctl, the
    samples with traffic lights, a stop or yield sign or a level crossing."""
    n = len(la)
    r = build_map.encode({"activityId": f"osm-{k}", "activityName": tags.get("name") or tags.get("ref") or "unnamed road",
                          "startTimeLocal": "", "type": "road", "distance": None, "movingDuration": 0, "duration": 0,
                          "track": {"lat": list(la), "lon": list(lo), "t": [0] * n, "d": [None] * n, "alt": [None] * n,
                                    "hr": [None] * n, "pw": [None] * n}})
    e = [round(v) for v in el]  # whole metres, as for rides
    r["al"] = [b - a for a, b in zip([0] + e, e)]
    r["ctl"] = ctl
    for src, dst in (("maxspeed", "mx"), ("surface", "sf")):
        if src in tags:
            r[dst] = tags[src]
    return r


def main():
    recs = [r for r in (json.loads(p.read_text()) for p in sorted(build_map.CACHE.glob("*.json"))) if r["track"]["lat"]]
    if not recs:
        raise SystemExit("no rides in the cache yet: run fetch.py first")
    h = home(recs)
    cs = math.cos(math.radians(h[0]))
    dla, dlo = RADIUS / 110540, RADIUS / (111320 * cs)
    box = (h[0] - dla, h[1] - dlo, h[0] + dla, h[1] + dlo)
    els = fetch_osm(box)
    ways = [x for x in els if x["type"] == "way"]
    ctl = np.array([(x["lat"], x["lon"]) for x in els if x["type"] == "node"]).reshape(-1, 2)
    tiles, ridden = load_dem(box), Ridden(recs, box, cs)
    ch = [(*resample(pts, cs), tags) for pts, tags in chains(ways)]
    all_m = sum(len(c[0]) for c in ch) * STEP
    ch = [c for c in ch if len(c[0]) * STEP >= MIN_RUN]
    rid = ridden(np.concatenate([c[0] for c in ch]), np.concatenate([c[1] for c in ch])) if ch else []  # one pass: isin sorts
    roads, k = [], 0
    for la, lo, tags in ch:
        mine, k = rid[k:k + len(la)], k + len(la)
        for a, b in pieces(mine):
            el = heights(tiles, la[a:b], lo[a:b])
            if not np.isnan(el).any():
                roads.append((la[a:b], lo[a:b], el, tags))
    xy = lambda la, lo: np.c_[la * 110540, lo * 111320 * cs]  # noqa: E731
    owner = np.concatenate([np.full(len(r[0]), k) for k, r in enumerate(roads)]) if roads else np.zeros(0, int)
    index = np.concatenate([np.arange(len(r[0])) for r in roads]) if roads else np.zeros(0, int)
    at = collections.defaultdict(list)
    if roads and len(ctl):
        d, ix = cKDTree(xy(np.concatenate([r[0] for r in roads]), np.concatenate([r[1] for r in roads]))).query(xy(*ctl.T))
        for dd, i in zip(d, ix):
            if dd <= 20:
                at[owner[i]].append(int(index[i]))
    out = [record(k, *r, sorted(set(at[k]))) for k, r in enumerate(roads)]
    OUT.write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
    km = sum(len(r[0]) for r in roads) * STEP / 1000
    print(f"{len(ways)} OSM ways, {all_m / 1000:.0f} km of road within {RADIUS // 1000} km of home; {len(roads)} pieces never ridden, "
          f"{km:.0f} km; {sum(map(len, at.values()))} traffic lights, stop or yield signs and level crossings on them -> {OUT}")


if __name__ == "__main__":
    main()
