"""Map raster work for the web client: province ids, true area, borders, relief, water and rivers.

All arrays are [row, column] with row 0 at the top (north). Own rendering from the map's height, terrain, tree and river
rasters; nothing of the game's art is copied."""

from __future__ import annotations

import io
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image

# ---------------------------------------------------------------------------------------------------- projection
# Braun stereographic cylindrical: x = R*lon, y = 2R*tan(lat/2).
EQUATOR_ROW = 1297.22114         # pixel row (index of the row, so its centre is at 1297.72 in edge coordinates)
PX_PER_DEGREE = 15.637686       # rows per degree at the equator
X_PER_DEGREE, X_ZERO = 15.665, 2635.7
EARTH_RADIUS_KM = 6371.0088
EQUATOR_PX_KM2 = (np.pi / 180 * EARTH_RADIUS_KM / PX_PER_DEGREE) ** 2       # 50.56 km2

SEA_LEVEL = 95                  # height value of the water surface


def lat_of_row(row):
    return np.degrees(2 * np.arctan((EQUATOR_ROW - np.asarray(row, float)) / PX_PER_DEGREE * np.pi / 180 / 2))


def row_of_lat(lat):
    return EQUATOR_ROW - 2 * np.tan(np.radians(np.asarray(lat, float)) / 2) * 180 / np.pi * PX_PER_DEGREE


def lon_of_col(col):
    return (((np.asarray(col, float) - X_ZERO) / X_PER_DEGREE) + 180) % 360 - 180


def km2_of_row(rows):
    """True area of one pixel in each row 0..rows-1."""
    phi = np.radians(lat_of_row(np.arange(rows)))
    return EQUATOR_PX_KM2 * np.cos(phi) * np.cos(phi / 2) ** 2


# --------------------------------------------------------------------------------------------------- reading

MAX_PIXELS = 40_000_000         # MEIOU's map has 13 million


def bitmap(raw: bytes) -> np.ndarray:
    """Pixels of a BMP. Nothing else is accepted: Pillow goes by the content, and would run Ghostscript on PostScript."""
    im = Image.open(io.BytesIO(raw), formats=("BMP",))
    if im.width * im.height > MAX_PIXELS:
        raise ValueError("a map image is too large")
    return np.array(im)


def province_ids(provinces_bmp: bytes, definition_csv: bytes) -> np.ndarray:
    """uint16 province id per pixel; 0 = colour without a definition."""
    rgb = bitmap(provinces_bmp).astype(np.uint32)
    lut = np.zeros(1 << 24, np.uint16)
    for line in definition_csv.decode("latin-1").splitlines():
        f = line.split(";")
        if len(f) > 3 and f[0].strip().isdigit() and f[1].strip().isdigit():
            lut[int(f[1]) << 16 | int(f[2]) << 8 | int(f[3])] = int(f[0])
    return lut[rgb[..., 0] << 16 | rgb[..., 1] << 8 | rgb[..., 2]]


# --------------------------------------------------------------------------------------------------- geometry

class Geometry:
    """Per province: pixel count, area, position and shape moments; plus which provinces touch."""

    def __init__(self, ids: np.ndarray, n: int):
        h, w = self.shape = ids.shape
        flat = ids.ravel()
        rows = np.repeat(np.arange(h, dtype=np.float64), w)
        cols = np.tile(np.arange(w, dtype=np.float64), h)
        self.px = np.bincount(flat, minlength=n)
        self.km2 = np.bincount(flat, np.repeat(km2_of_row(h), w), n)

        # rows and columns a province touches: the bounding box, and whether it crosses the map's left/right edge
        row_hit = np.zeros((n, h), bool)
        row_hit[flat, rows.astype(np.int32)] = True
        col_hit = np.zeros((n, w), bool)
        col_hit[flat, cols.astype(np.int32)] = True
        self.wraps = col_hit[:, 0] & col_hit[:, -1] & (col_hit.sum(1) < w * 0.75)
        shifted = self.wraps[flat] & (cols > w / 2)
        cols[shifted] -= w

        present = np.maximum(self.px, 1)
        self.cx = np.bincount(flat, cols, n) / present
        self.cy = np.bincount(flat, rows, n) / present
        dx, dy = cols - self.cx[flat], rows - self.cy[flat]
        self.sxx = np.bincount(flat, dx * dx, n) + self.px / 12
        self.syy = np.bincount(flat, dy * dy, n) + self.px / 12
        self.sxy = np.bincount(flat, dx * dy, n)

        self.x, self.y = self.cx.copy(), self.cy.copy()
        self._into_province(ids, dx * dx + dy * dy, cols, rows)
        self.bbox = np.zeros((n, 4), np.int32)
        for p in np.flatnonzero(self.px):
            r, c = np.flatnonzero(row_hit[p]), np.flatnonzero(col_hit[p])
            if self.wraps[p]:
                right = c[c > w / 2]
                c = np.array([right[0] - w, c[c <= w / 2][-1]])
            self.bbox[p] = c[0], r[0], c[-1] + 1, r[-1] + 1
        self.neighbours = self._neighbours(ids, n)

    def _into_province(self, ids, dist, cols, rows):
        """A centroid outside its own (concave) province moves to the province's nearest pixel."""
        h, w = ids.shape
        at = ids[np.clip(np.round(self.cy).astype(int), 0, h - 1), np.round(self.cx).astype(int) % w]
        off = np.flatnonzero((at != np.arange(len(at))) & (self.px > 0))
        is_off = np.zeros(len(at), bool)
        is_off[off] = True
        where = np.flatnonzero(is_off[ids.ravel()])
        p = ids.ravel()[where]
        order = np.lexsort((dist[where], p))
        firsts = order[np.r_[True, p[order][1:] != p[order][:-1]]] if len(order) else order
        self.x[p[firsts]], self.y[p[firsts]] = cols[where[firsts]], rows[where[firsts]]

    @staticmethod
    def _neighbours(ids, n):
        pairs = []
        for a, b in ((ids, np.roll(ids, -1, 1)), (ids[:-1], ids[1:])):
            d = a != b
            lo, hi = np.minimum(a[d], b[d]).astype(np.int64), np.maximum(a[d], b[d]).astype(np.int64)
            pairs.append(lo * n + hi)
        key, count = np.unique(np.concatenate(pairs), return_counts=True)
        return key // n, key % n, count         # id, id, shared border in pixel edges

    def label(self, members) -> dict | None:
        """Where a name fits on a group of provinces: centre, angle (degrees, clockwise) and size of its largest
        connected part, from the shape's principal axis."""
        members = [m for m in members if self.px[m]]
        if not members:
            return None
        inside = np.zeros(len(self.px), bool)
        inside[members] = True
        a, b, _ = self.neighbours
        keep = inside[a] & inside[b]
        root = {m: m for m in members}

        def find(i):
            while root[i] != i:
                root[i] = root[root[i]]
                i = root[i]
            return i
        for i, j in zip(a[keep].tolist(), b[keep].tolist()):
            root[find(i)] = find(j)
        parts: dict[int, list[int]] = {}
        for m in members:
            parts.setdefault(find(m), []).append(m)
        part = np.array(max(parts.values(), key=lambda p: self.px[p].sum()))
        w = self.shape[1]
        px, x = self.px[part].astype(float), self.cx[part].copy()
        if x.max() - x.min() > w / 2:           # the part lies on both edges of the map
            x[x > w / 2] -= w
        mx, my = np.average(x, weights=px), np.average(self.cy[part], weights=px)
        dx, dy, total = x - mx, self.cy[part] - my, px.sum()
        sxx = (self.sxx[part].sum() + (px * dx * dx).sum()) / total
        syy = (self.syy[part].sum() + (px * dy * dy).sum()) / total
        sxy = (self.sxy[part].sum() + (px * dx * dy).sum()) / total
        angle = 0.5 * np.arctan2(2 * sxy, sxx - syy)
        spread = np.hypot((sxx - syy) / 2, sxy)
        major, minor = np.sqrt((sxx + syy) / 2 + spread), np.sqrt(max((sxx + syy) / 2 - spread, 0.01))
        return {"x": round(mx + 0.5, 1), "y": round(my + 0.5, 1), "angle": round(float(np.degrees(angle)), 1),
                "w": round(float(major * np.sqrt(12)), 1), "h": round(float(minor * np.sqrt(12)), 1)}


# ---------------------------------------------------------------------------------------------------- filters

def blur(a: np.ndarray, sigma: float) -> np.ndarray:
    """Gaussian blur, wrapping around the map's left and right edge."""
    a = a.astype(np.float32)
    if sigma > 5:               # large radii on a reduced image
        f = int(sigma // 2.5)
        h, w = a.shape
        pad = f * int(np.ceil(4 * sigma / f))
        wide = np.concatenate([a[:, -pad:], a, a[:, :pad]], 1)
        im = Image.fromarray(wide)
        small = np.asarray(im.resize((max(1, wide.shape[1] // f), max(1, h // f)), Image.BOX))
        small = _conv(small, sigma / f, wrap=False)
        return np.asarray(Image.fromarray(small).resize((wide.shape[1], h), Image.BICUBIC))[:, pad:-pad]
    return _conv(a, sigma, wrap=True)


def _conv(a, sigma, wrap):
    r = max(1, int(np.ceil(3 * sigma)))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2).astype(np.float32)
    k /= k.sum()
    p = np.pad(a, ((r, r), (0, 0)), "edge")
    v = sum(k[i] * p[i:i + a.shape[0]] for i in range(2 * r + 1))
    p = np.pad(v, ((0, 0), (r, r)), "wrap" if wrap else "edge")
    return sum(k[i] * p[:, i:i + a.shape[1]] for i in range(2 * r + 1))


def smooth(x, lo, hi):
    t = np.clip((x - lo) / (hi - lo), 0, 1)
    return t * t * (3 - 2 * t)


def shade(height: np.ndarray, steep: float) -> np.ndarray:
    """Hillshade from the north-west with weaker side lights; flat ground = 0, lit > 0, shadow < 0."""
    gx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * 0.5 * steep
    gy = np.gradient(height, axis=0) * steep
    norm = 1 / np.sqrt(1 + gx * gx + gy * gy)
    out = np.zeros_like(height)
    for azimuth, weight in ((315, 0.6), (270, 0.2), (360, 0.2)):
        a = np.radians(azimuth)
        lx, ly, lz = np.sin(a) * 0.7071, -np.cos(a) * 0.7071, 0.7071
        out += weight * ((-gx * lx - gy * ly + lz) * norm - lz)
    return out


# ----------------------------------------------------------------------------------------------------- rivers

RIVER_WIDTH = {3: 0.7, 4: 0.95, 6: 1.35, 9: 1.9, 10: 2.1, 11: 2.4, 14: 2.4}      # palette index -> map pixels
MAX_RIVER = 2_000_000           # river pixels; MEIOU has 158,000
RIVER_MAX = 14                  # indices up to here are river pixels (0 source, 1 inflow, 2 branch, 3.. width)


def trace_rivers(rivers: np.ndarray, water: np.ndarray) -> list[tuple[int, list[tuple[float, float]]]]:
    """River pixels as smoothed lines: [(width class, [(x, y), ...])], in continuous image coordinates."""
    h, w = rivers.shape
    ys, xs = np.nonzero(rivers <= RIVER_MAX)
    if len(ys) > MAX_RIVER:
        raise ValueError("rivers.bmp is no river map")
    cells = {(int(x), int(y)): int(c) for x, y, c in zip(xs, ys, rivers[ys, xs])}

    def around(c):
        x, y = c
        return [n for n in ((x + 1, y), (x, y + 1), (x - 1, y), (x, y - 1)) if n in cells]
    links = {c: around(c) for c in cells}
    done: set = set()
    chains = []

    def walk(a, b):
        path = [a, b]
        done.add((a, b) if a < b else (b, a))
        while len(links[path[-1]]) == 2 and path[-1] != a:
            p, q = links[path[-1]]
            nxt = q if p == path[-2] else p
            edge = (path[-1], nxt) if path[-1] < nxt else (nxt, path[-1])
            if edge in done:
                break
            done.add(edge)
            path.append(nxt)
        chains.append(path)
    for only_ends in (True, False):             # from ends and junctions first, then closed loops
        for c, ns in links.items():
            if only_ends and len(ns) == 2:
                continue
            for n in ns:
                if ((c, n) if c < n else (n, c)) not in done:
                    walk(c, n)

    lines = []
    for path in chains:
        pts = np.array(path, float) + 0.5
        for end, at in ((path[0], 0), (path[-1], len(pts))):    # reach into the sea at a mouth
            if len(links[end]) == 1:
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    x, y = end[0] + dx, end[1] + dy
                    if 0 <= y < h and water[y, x % w]:
                        pts = np.insert(pts, at, (x + 0.5, y + 0.5), 0)
                        path = [path[0], *path] if at == 0 else [*path, path[-1]]
                        break
        if len(pts) > 2:
            for _ in range(3):                  # the pixel staircase becomes a curve; the ends stay put
                pts[1:-1] = 0.25 * pts[:-2] + 0.5 * pts[1:-1] + 0.25 * pts[2:]
        kinds = [cells[c] if cells[c] >= 3 else 0 for c in path]
        known = [k for k in kinds if k] or [3]
        last = known[0]
        for i, k in enumerate(kinds):           # source/inflow/branch pixels take the width before them
            last = kinds[i] = k or last
        start = 0
        for i in range(1, len(kinds) + 1):
            if i == len(kinds) or kinds[i] != kinds[start]:
                part = pts[start:min(i, len(kinds) - 1) + 1]
                if len(part) > 1:
                    keep = [0, *range(2, len(part) - 1, 2), len(part) - 1]
                    lines.append((kinds[start], [(round(x, 2), round(y, 2)) for x, y in part[keep].tolist()]))
                start = i
    return lines


def draw_rivers(lines, shape, scale=3) -> np.ndarray:
    """Anti-aliased river coverage 0..1."""
    from PIL import ImageDraw
    h, w = shape
    im = Image.new("L", (w * scale, h * scale))
    d = ImageDraw.Draw(im)
    for kind, pts in sorted(lines, key=lambda l: l[0]):
        width = max(1, round(RIVER_WIDTH.get(kind, 0.7) * scale))
        d.line([(x * scale, y * scale) for x, y in pts], fill=255, width=width, joint="curve")
    return np.asarray(im.reduce(scale), np.float32) / 255


# ------------------------------------------------------------------------------------------------- background

# land = tint per ground cover (mixed over a base), water = shallow to deep, line = river
THEMES = {
    "dark": dict(base=(43, 48, 58), shallow=(27, 47, 66), deep=(10, 17, 28), glow=(52, 88, 112), river=(66, 108, 138),
                 peak=(98, 102, 112), light=(212, 222, 240), shadow=(6, 8, 14), cover=0.55,
                 tints=dict(forest=(34, 52, 49), jungle=(29, 53, 44), grass=(46, 53, 53), desert=(70, 63, 56),
                            cold=(57, 65, 78), marsh=(38, 56, 61), snow=(108, 118, 134))),
    "light": dict(base=(236, 231, 219), shallow=(197, 217, 226), deep=(150, 180, 199), glow=(224, 236, 240),
                  river=(112, 156, 184), peak=(214, 203, 186), light=(255, 254, 248), shadow=(92, 78, 70),
                  cover=0.75,
                  tints=dict(forest=(206, 216, 188), jungle=(194, 212, 178), grass=(229, 230, 209),
                             desert=(243, 230, 201), cold=(226, 228, 223), marsh=(208, 221, 211),
                             snow=(250, 251, 252))),
}


def cover_of(category: str) -> str:
    """Ground cover for the background tint, from the name of a terrain category."""
    for word, cover in (("jungle", "jungle"), ("forest", "forest"), ("wood", "forest"), ("marsh", "marsh"),
                        ("desert", "desert"), ("shrub", "grass"), ("alpine", "snow"), ("arctic", "snow"),
                        ("tundra", "cold"), ("taiga", "cold")):
        if word in category:
            return cover
    return "grass"


def render(height, terrain, trees, water, lakes, rivers, terrain_types: dict[int, str], tree_types: dict[int, str]):
    """(relief 0..255 with 128 = flat, {theme: rgb image})."""
    h, w = height.shape
    land = ~water
    elev = np.where(land, np.maximum(height, SEA_LEVEL), SEA_LEVEL).astype(np.float32)
    banks = blur(land, 3.0)                         # lakes lie as high as their banks, not at sea level
    elev = np.where(lakes & (banks > 0.02), blur(elev * land, 3.0) / np.maximum(banks, 0.02), elev)
    fine = blur(elev, 0.9)                          # the 8-bit steps would show as contour lines
    middle = blur(elev, 2.2)
    broad = blur(elev, 5.0)
    fine = middle + (fine - middle) * smooth(blur(np.abs(elev - broad), 4), 0.4, 1.6)       # ... in flat country
    s = shade(fine, 0.26) * 0.8 + shade(middle, 0.32) * 0.5 + shade(broad, 0.42) * 0.3
    soft_land = blur(land.astype(np.float32), 0.45)
    s *= smooth(soft_land, 0.35, 1.0)
    # equal visual strength for lowland ripples and mountain walls
    s = np.sign(s) * (1 - np.exp(-np.abs(s) * 2.3))
    relief = np.where(land, 128 + 127 * np.clip(s, -1, 1), 128)

    # ground cover fractions, softened: the rasters are blocky
    kinds = list(THEMES["dark"]["tints"])
    lut = np.full(256, kinds.index("grass"), np.uint8)
    for i, cat in terrain_types.items():
        if 0 <= i < 256:
            lut[i] = kinds.index(cover_of(cat))
    cover = lut[terrain]
    tree_lut = np.full(256, 255, np.uint8)
    for i, cat in tree_types.items():
        if 0 <= i < 256 and cover_of(cat) in ("forest", "jungle"):
            tree_lut[i] = kinds.index(cover_of(cat))
    tree = np.asarray(Image.fromarray(tree_lut[trees]).resize((w, h), Image.NEAREST))
    cover = np.where(tree < 255, tree, cover)
    landf = land.astype(np.float32)
    with ThreadPoolExecutor(8) as pool:
        covers = [pool.submit(blur, land & (cover == i), 5.0) for i in range(len(kinds))]
        weight = pool.submit(blur, landf, 5.0)
        depth = pool.submit(blur, np.where(water, np.minimum(height, SEA_LEVEL), SEA_LEVEL), 9)
        near, shore = pool.submit(blur, landf, 9), pool.submit(blur, landf, 2.2)
        weight = weight.result() + 1e-3
        fields = dict(s=s, rivers=rivers, soft_land=soft_land, high=smooth(broad, 112, 190),
                      depth=smooth(depth.result(), 94, 76), near=np.clip(near.result() * 1.6, 0, 1) ** 1.3,
                      shore=np.clip(shore.result() * 1.8, 0, 1) ** 2,
                      **{k: c.result() / weight for k, c in zip(kinds, covers)})
        images = {name: np.empty((h, w, 3), np.uint8) for name in THEMES}

        def band(job):
            name, top = job
            rows = slice(top, top + 64)
            images[name][rows] = paint(THEMES[name], top, **{k: a[rows] for k, a in fields.items()})
        list(pool.map(band, [(name, top) for name in THEMES for top in range(0, h, 64)]))
    return relief.astype(np.uint8), images


def paint(t, seed, s, rivers, soft_land, high, depth, near, shore, **cover):
    """The colours of some rows in one theme."""
    def flat(name):
        return np.broadcast_to(np.asarray(t[name], np.float32), (*s.shape, 3))

    def mix(a, name, f):
        return a + (np.asarray(t[name], np.float32) - a) * f[..., None]
    ground = sum(cover[k][..., None] * np.asarray(tint, np.float32) for k, tint in t["tints"].items())
    ground = flat("base") * (1 - t["cover"]) + ground * t["cover"]
    ground = mix(ground, "peak", high * 0.7)
    ground = mix(ground, "light", np.clip(s, 0, 1) * 0.42)
    ground = mix(ground, "shadow", np.clip(-s, 0, 1) * 0.62)
    ground = mix(ground, "river", rivers * 0.9)
    sea = mix(flat("shallow"), "deep", depth)
    sea = mix(sea, "glow", near * 0.35 + shore * 0.35)
    rgb = sea + (ground - sea) * soft_land[..., None]
    noise = np.random.default_rng(seed).random((*s.shape, 1), np.float32)       # against banding in dark gradients
    return np.clip(rgb + noise, 0, 255).astype(np.uint8)


# ---------------------------------------------------------------------------------------------------- borders

def border(ids: np.ndarray, group: np.ndarray, use: np.ndarray) -> np.ndarray:
    """Line coverage centred on the edge between two groups, half on each side: 0, 128 or 255. `use` = provinces that
    can carry a line."""
    g = group[ids]
    ok = use[ids]
    out = np.zeros(ids.shape, np.uint8)
    e = (g != np.roll(g, -1, 1)) & ok & np.roll(ok, -1, 1)
    out += e
    out += np.roll(e, 1, 1)
    e = (g[:-1] != g[1:]) & ok[:-1] & ok[1:]
    out[:-1] += e
    out[1:] += e
    return np.array([0, 128, 255, 255, 255], np.uint8)[out]


def coast(water: np.ndarray) -> np.ndarray:
    return border(water.astype(np.uint8), np.array([0, 1]), np.array([True, True]))


# --------------------------------------------------------------------------------------------------- encoding

def id_image(ids: np.ndarray) -> np.ndarray:
    return np.stack([np.zeros(ids.shape, np.uint8), (ids >> 8).astype(np.uint8), (ids & 255).astype(np.uint8)], -1)


def png(a: np.ndarray, level=9) -> bytes:
    out = io.BytesIO()
    Image.fromarray(a).save(out, "PNG", compress_level=level)
    return out.getvalue()


def webp(a: np.ndarray, quality=92) -> bytes:
    out = io.BytesIO()
    Image.fromarray(a).save(out, "WEBP", quality=quality, method=4)
    return out.getvalue()
