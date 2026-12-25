"""Static data of a MEIOU source tree: the /static payload (provinces, countries, groups) and the map images.

    python3 -m simlab.static_data --repo <checkout> --ref origin/v3.0-ProjectionFix     # -> data/static/<sha>/
    python3 -m simlab.static_data --tree /path/to/src                                   # -> data/static/tree-<hash>/

Formats: server/STATIC.md."""

from __future__ import annotations

import argparse
import colorsys
import gzip
import json
import os
import re
import shutil
import tempfile
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from . import static_map as M
from .files import locked, replace
from .pdxsource import (DEFAULT_VANILLA, Source, at_date, clean, color, date, digest, first, ints, parse, tree_of,
                        words)

VERSION = digest(*((Path(__file__).parent / f).read_bytes() for f in ("static_data.py", "static_map.py", "pdxsource.py")))
MAP_VERSION = digest(Path(M.__file__).read_bytes())     # images are rebuilt when the code that draws them changed
DATA = Path(__file__).resolve().parents[2] / "data" / "static"
START = (1356, 12, 31)
GROUP_KINDS = ("area", "region", "superregion", "continent", "trade_node", "terrain", "climate", "culture",
               "culture_group", "religion", "religion_group")
HELPER_CONTINENTS = {"island_check_provinces", "new_world", "antarctica"}
CLIMATES = ("tropical", "arid", "arctic")
MAP_FILES = {"provinces.png": "image/png", "borders.png": "image/png", "borders2.png": "image/png",
             "relief.webp": "image/webp", "bg_dark.webp": "image/webp", "bg_light.webp": "image/webp",
             "rivers.json": "application/json"}


# -------------------------------------------------------------------------------------------------- script data

class World:
    """What the script says about provinces, countries and groups."""

    def __init__(self, src: Source):
        self.src = src
        self.loc = src.localisation()
        dm = parse(src.read("map/default.map"))
        self.max_provinces = int(first(dm, "max_provinces"))        # ids are 1 .. max_provinces - 1
        if not 0 < self.max_provinces <= 1 << 16:
            raise ValueError("max_provinces is out of range")
        self.sea = set(ints(first(dm, "sea_starts", [])))
        self.lakes = set(ints(first(dm, "lakes", [])))
        self.random_only = set(ints(first(dm, "only_used_for_random", [])))
        self.tree_index = set(ints(first(dm, "tree", [])))
        self.start = self._start_date()
        self.groups: dict[str, dict[str, dict]] = {k: {} for k in GROUP_KINDS}
        self._geography()
        self._terrain()
        self._climate()
        self._people()
        self._countries()
        self._provinces()

    def text(self, *keys, default=None):
        for k in keys:
            if k and self.loc.get(k):
                return clean(self.loc[k], self.loc)
        return default

    def _start_date(self):
        try:
            m = re.search(rb'START_DATE\s*=\s*"([\d.]+)"', self.src.read("common/defines.lua"))
            return date(m[1].decode()) or START
        except (FileNotFoundError, TypeError):
            return START

    def _geography(self):
        g = self.groups
        areas = [(k, ints(b)) for k, b in parse(self.src.read("map/area.txt")) if k and isinstance(b, list)]
        for k, members in areas:
            g["area"][k] = {"name": self.text(k, k + "_name"), "members": members}
        members_of = dict(areas)
        parent: dict[str, str] = {}
        for k, b in parse(self.src.read("map/region.txt")):
            names = words(first(b, "areas", []))
            if not names:
                continue
            for a in names:
                parent.setdefault(a, k)             # an area listed in two regions belongs to the first
            g["region"][k] = {"name": self.text(k + "_name", k),
                              "members": [p for a in names if parent[a] == k for p in members_of.get(a, [])]}
        for k, b in parse(self.src.read("map/superregion.txt")):
            regions = [r for r in words(b) if r in g["region"]]
            if regions:
                g["superregion"][k] = {"name": self.text(k + "_name", k),
                                       "members": [p for r in regions for p in g["region"][r]["members"]]}
        for k, b in parse(self.src.read("map/continent.txt")):
            if k not in HELPER_CONTINENTS and ints(b):
                g["continent"][k] = {"name": self.text(k), "members": ints(b)}
        for _, raw in self.src.folder("common/tradenodes"):
            for k, b in parse(raw):
                g["trade_node"][k] = {"name": self.text(k), "color": color(first(b, "color", [])),
                                      "location": int(first(b, "location", 0)), "members": ints(first(b, "members", []))}

    def _terrain(self):
        t = parse(self.src.read("map/terrain.txt"))
        self.terrain_override: dict[int, str] = {}
        self.water_terrain = set()
        for k, b in first(t, "categories", []):
            self.groups["terrain"][k] = {"name": self.text(k), "color": color(first(b, "color", [])), "members": []}
            if first(b, "is_water") == "yes":
                self.water_terrain.add(k)
            for p in ints(first(b, "terrain_override", [])):
                self.terrain_override.setdefault(p, k)
        self.terrain_types = {i: first(b, "type") for _, b in first(t, "terrain", []) for i in ints(first(b, "color", []))}
        self.tree_types = {i: first(b, "terrain") for _, b in first(t, "tree", []) for i in ints(first(b, "color", []))}

    def _climate(self):
        c = {k: set(ints(b)) for k, b in parse(self.src.read("map/climate.txt")) if isinstance(b, list)}
        self.impassable = c.get("impassable", set())
        self.climate = {p: k for k in CLIMATES for p in c.get(k, ())}
        self.winter = {p: k.split("_")[0] for k in ("mild_winter", "normal_winter", "severe_winter") for p in c.get(k, ())}
        self.monsoon = {p: k.split("_")[0] for k in ("mild_monsoon", "normal_monsoon", "severe_monsoon")
                        for p in c.get(k, ())}
        for k in (*CLIMATES, "temperate"):
            self.groups["climate"][k] = {"name": self.text(k, default=k.title()), "members": []}

    def _people(self):
        not_cultures = {"male_names", "female_names", "dynasty_names", "country", "province"}
        for _, raw in self.src.folder("common/cultures"):
            for group, b in parse(raw):
                if group and isinstance(b, list):
                    self.groups["culture_group"][group] = {"name": self.text(group), "members": []}
                    for k, v in b:
                        if k and isinstance(v, list) and k not in not_cultures:
                            self.groups["culture"][k] = {"name": self.text(k), "group": group, "members": []}
        for _, raw in self.src.folder("common/religions"):
            for group, b in parse(raw):
                if group and isinstance(b, list):
                    self.groups["religion_group"][group] = {"name": self.text(group), "members": []}
                    for k, v in b:
                        if k and isinstance(v, list) and first(v, "color") is not None:
                            self.groups["religion"][k] = {"name": self.text(k), "color": color(first(v, "color")),
                                                          "group": group, "members": []}

    def _countries(self):
        self.countries: dict[str, dict] = {}
        colors = {p.lower(): raw for p, raw in self.src.folder("common/countries")}
        history = {p.rsplit("/", 1)[1][:3]: raw for p, raw in self.src.folder("history/countries")}
        for _, raw in self.src.folder("common/country_tags"):
            for tag, path in parse(raw):
                if tag and isinstance(path, str) and tag not in self.countries:
                    file = parse(colors.get(f"common/{path}".lower(), b""))
                    hist = at_date(parse(history[tag]), self.start) if tag in history else {}
                    cap = hist.get("capital", "")
                    self.countries[tag] = {"tag": tag, "name": self.text(tag, default=tag),
                                           "adj": self.text(tag + "_ADJ"),
                                           "color": color(first(file, "color", [])) or "#808080",
                                           "capital": int(cap) if cap.isdigit() else None}

    def _provinces(self):
        self.definition_name = {}
        for line in self.src.read("map/definition.csv").decode("latin-1").splitlines():
            f = line.split(";")
            if len(f) > 4 and f[0].strip().isdigit():
                self.definition_name[int(f[0])] = f[4].strip()
        self.history: dict[int, dict] = {}
        self.file_name: dict[int, str] = {}
        for path, raw in self.src.folder("history/provinces"):
            m = re.match(r"(\d+)\s*-?\s*(.*)\.txt$", path.rsplit("/", 1)[1])
            if m:
                self.history.setdefault(int(m[1]), {}).update(at_date(parse(raw), self.start))
                self.file_name[int(m[1])] = m[2]

    def province_name(self, p):
        return self.text(f"PROV{p}", default=self.file_name.get(p) or self.definition_name.get(p) or f"Province {p}")


def auto_terrain(w: World, ids, terrain, trees, n) -> dict[int, str]:
    """Terrain of provinces without an override: the most common ground, where trees of the kinds listed in default.map
    count as their own terrain. The engine's rule as documented; approximate, only few provinces need it."""
    names = [k for k in w.groups["terrain"]]
    index = {k: i for i, k in enumerate(names)}
    lut = np.full(256, len(names), np.int64)
    for i, k in w.terrain_types.items():
        if k in index and k not in w.water_terrain and i < 256:
            lut[i] = index[k]
    kind = lut[terrain]
    tree_kind = {k: b for k, b in w.tree_types.items() if k in w.tree_index}
    tlut = np.full(256, -1, np.int64)
    for i, k in tree_kind.items():
        tlut[i] = index.get(k, -1)
    h, wd = ids.shape
    rows = (np.arange(h) * trees.shape[0] // h)[:, None]
    cols = (np.arange(wd) * trees.shape[1] // wd)[None, :]
    t = tlut[trees[rows, cols]]
    kind = np.where(t >= 0, t, kind)
    m = len(names) + 1
    count = np.bincount((ids.astype(np.int64) * m + kind).ravel(), minlength=n * m).reshape(n, m)[:, :-1]
    return {p: names[int(count[p].argmax())] for p in np.flatnonzero(count.any(1))}


# ------------------------------------------------------------------------------------------------------ payload

def pick_color(key: str) -> str:
    """A steady, muted colour for groups the script gives none."""
    v = zlib.crc32(key.encode())
    r, g, b = colorsys.hls_to_rgb((v % 360) / 360, 0.46 + (v >> 9) % 5 * 0.03, 0.34 + (v >> 13) % 5 * 0.04)
    return "#%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255))


def readable(key: str) -> str:
    return re.sub(r"_(area|region|superregion|node|group)$", "", key).replace("_", " ").title()


def payload(w: World, geo: M.Geometry, terrain_auto: dict[int, str], shape) -> dict:
    of: dict[str, dict[int, str]] = {}
    for kind in ("area", "region", "superregion", "continent", "trade_node"):
        of[kind] = {}
        for key, g in w.groups[kind].items():
            for p in g["members"]:
                of[kind].setdefault(p, key)

    provinces = []
    for p in range(1, w.max_provinces):
        px = int(geo.px[p]) if p < len(geo.px) else 0
        if not px and p in w.random_only:
            continue                                        # reserved ids that are not on this map
        sea, lake = p in w.sea, p in w.lakes
        water = sea or lake
        hist = w.history.get(p, {})
        terrain = w.terrain_override.get(p) or (("inland_ocean" if lake else "ocean") if water else terrain_auto.get(p))
        culture, religion = hist.get("culture"), hist.get("religion")
        culture = culture if culture in w.groups["culture"] else None
        religion = religion if religion in w.groups["religion"] else None
        rec = {
            "id": p, "name": w.province_name(p),
            **{k: of[k].get(p) for k in of},
            "terrain": terrain, "climate": None if water else w.climate.get(p, "temperate"),
            "winter": w.winter.get(p), "monsoon": w.monsoon.get(p),
            "owner": hist.get("owner") if hist.get("owner") in w.countries else None,
            "culture": None if water else culture, "religion": None if water else religion,
            "capital": hist.get("capital") or None,
            "sea": sea, "lake": lake, "wasteland": p in w.impassable and not water,
        }
        if px:
            rec |= {"x": round(float(geo.x[p]) + 0.5, 1), "y": round(float(geo.y[p]) + 0.5, 1),
                    "lat": round(float(M.lat_of_row(geo.y[p])), 2), "lon": round(float(M.lon_of_col(geo.x[p])), 2),
                    "km2": round(float(geo.km2[p]), 1), "px": px, "bbox": geo.bbox[p].tolist()}
        else:
            rec |= {"x": None, "y": None, "lat": None, "lon": None, "km2": 0, "px": 0, "bbox": None}
        provinces.append(rec)

    by_id = {r["id"]: r for r in provinces}
    groups = {}
    for kind in GROUP_KINDS:
        members: dict[str, list[int]] = {}
        for r in provinces:
            key = (r.get(kind) if not kind.endswith("_group") else
                   (w.groups[kind[:-6]].get(r[kind[:-6]]) or {}).get("group"))
            if key:
                members.setdefault(key, []).append(r["id"])
        out = {}
        for key, g in w.groups[kind].items():
            if key not in members:
                continue
            m = members[key]
            land = [p for p in m if not (by_id[p]["sea"] or by_id[p]["lake"])]
            out[key] = {"name": g.get("name") or readable(key), "color": g.get("color") or pick_color(key),
                        **({"group": g["group"]} if "group" in g else {}),
                        **({"location": g["location"]} if "location" in g else {}),
                        "sea": not land, "km2": round(sum(by_id[p]["km2"] for p in land)),
                        **({"label": geo.label(land or m)} if kind in of else {}), "members": m}
        names: dict[str, list[str]] = {}
        for key, g in out.items():
            names.setdefault(g["name"], []).append(key)
        for name, keys in names.items():                    # "America" twice: tell them apart
            for key in keys if len(keys) > 1 else ():
                if readable(key).lower() != name.lower():
                    out[key]["name"] = f"{name} ({readable(key)})"
        groups[kind] = out
    groups["industry"] = industries(w)

    owned: dict[str, list[int]] = {}
    for r in provinces:
        if r["owner"]:
            owned.setdefault(r["owner"], []).append(r["id"])
    countries = [{**c, "provinces": len(owned.get(t, ())), "km2": round(sum(by_id[p]["km2"] for p in owned.get(t, ()))),
                  "label": geo.label(owned.get(t, ()))} for t, c in w.countries.items()]
    h, wd = shape
    return {"version": VERSION, "sha": w.src.sha, "start": "%d.%d.%d" % w.start,
            "map": {"width": wd, "height": h, "equator_row": M.EQUATOR_ROW, "px_per_degree": M.PX_PER_DEGREE,
                    "x_per_degree": M.X_PER_DEGREE, "x_zero": M.X_ZERO, "equator_px_km2": round(M.EQUATOR_PX_KM2, 4)},
            "provinces": provinces, "countries": countries, "groups": groups}


def industries(w):
    """{id: {name}}: what the numbers in Prod_S0 ... Prod_S15 mean. MEIOU's texts for its tables, else the comment at the script of the industry"""
    out = {k[11:]: w.text(k) for k in w.loc if re.fullmatch(r"Disp_Prod0_[1-9]\d?", k)}
    out = {k: v for k, v in out.items() if v and "[" not in v}
    try:
        script = w.src.read("common/scripted_effects/SYS-Prod_Misc.txt").decode("latin-1")
    except FileNotFoundError:
        script = ""
    for n, note in re.findall(r"(?m)^\s*Prod_AddProduceHelper([1-9]\d?)\s*=\s*\{\s*#\s*([^\r\n]{1,80})", script):
        out.setdefault(n, re.split(r"\s+(?:is dead|-|not used)", note)[0].strip('" '))
    return {k: {"name": out[k]} for k in sorted(out, key=int) if out[k]}


# ------------------------------------------------------------------------------------------------------- build

def border_images(ids, provinces, n, kinds=("area", "region")):
    land = np.zeros(n, bool)
    codes = {k: np.zeros(n, np.int32) for k in ("area", "region", "owner", "trade_node")}
    seen: dict[tuple, int] = {}
    for r in provinces:
        land[r["id"]] = not (r["sea"] or r["lake"])
        for k, a in codes.items():
            a[r["id"]] = seen.setdefault((k, r[k]), len(seen) + 1)
    water = ~land
    water[0] = False
    return (np.stack([M.border(ids, np.arange(n), land), M.border(ids, codes["area"], land),
                      M.border(ids, codes["region"], land)], -1),
            np.stack([M.border(ids, codes["owner"], land), M.border(ids, codes["trade_node"], land),
                      M.coast(water[ids])], -1))


def build(src: Source, out: Path, assets: Path, log=lambda *_: None) -> Path:
    """Write all files of one tree into `out`. Images are kept once per content in `assets` and hard-linked."""
    t0 = time.time()

    def note(what):
        log(f"{time.time() - t0:6.1f} s  {what}")
    out.parent.mkdir(parents=True, exist_ok=True)
    assets.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=".build-", dir=out.parent))
    try:
        with ThreadPoolExecutor(12) as pool:
            script = pool.submit(World, src)
            raw = {f: src.read(f"map/{f}") for f in ("provinces.bmp", "definition.csv", "heightmap.bmp", "terrain.bmp",
                                                     "trees.bmp", "rivers.bmp")}
            ids = M.province_ids(raw["provinces.bmp"], raw["definition.csv"])
            height, terrain, trees, rivers = pool.map(M.bitmap, (raw[f] for f in (
                "heightmap.bmp", "terrain.bmp", "trees.bmp", "rivers.bmp")))
            for a in (height, terrain, rivers):
                if a.shape != ids.shape:
                    raise ValueError(f"map rasters differ in size: {a.shape} and {ids.shape}")
            w = script.result()
            n = max(w.max_provinces, int(ids.max()) + 1)
            note("script and rasters read")
            geo = M.Geometry(ids, n)
            data = payload(w, geo, auto_terrain(w, ids, terrain, trees, n), ids.shape)
            note("payload")

            def keep(name, key, make):
                """The asset `name` for the inputs hashed in `key`: linked from the store, made when missing."""
                stored = assets / f"{key}-{name}"
                if not stored.exists():
                    part = assets / f".{os.getpid()}-{key}-{name}"
                    part.write_bytes(make())
                    replace(part, stored)
                _link(stored, tmp / name)
                note(name)
            water_ids = np.zeros(n, bool)
            water_ids[[p for p in w.sea | w.lakes if p < n]] = True
            id_key = digest(MAP_VERSION, ids.tobytes())
            jobs = [pool.submit(keep, "provinces.png", id_key, lambda: M.png(M.id_image(ids)))]

            lines_key = digest(id_key, repr([(r["id"], r["area"], r["region"], r["owner"], r["trade_node"], r["sea"],
                                              r["lake"]) for r in data["provinces"]]))
            if not all((assets / f"{lines_key}-{f}").exists() for f in ("borders.png", "borders2.png")):
                one, two = border_images(ids, data["provinces"], n)
            else:
                one = two = None
            jobs += [pool.submit(keep, "borders.png", lines_key, lambda: M.png(one)),
                     pool.submit(keep, "borders2.png", lines_key, lambda: M.png(two))]

            water = water_ids[ids]
            lake_ids = np.zeros(n, bool)
            lake_ids[[p for p in w.lakes if p < n]] = True
            lakes = lake_ids[ids]
            bg_key = digest(MAP_VERSION, np.packbits(water).tobytes(), np.packbits(lakes).tobytes(),
                            repr(M.THEMES), repr(sorted(w.terrain_types.items())),
                            repr(sorted(w.tree_types.items())),
                            *(raw[f] for f in ("heightmap.bmp", "terrain.bmp", "trees.bmp", "rivers.bmp")))
            names = ("rivers.json", "relief.webp", "bg_dark.webp", "bg_light.webp")
            made = {}
            if not all((assets / f"{bg_key}-{f}").exists() for f in names):
                river_lines = M.trace_rivers(rivers, water)
                note("rivers traced")
                relief, images = M.render(height, terrain, trees, water, lakes, M.draw_rivers(river_lines, ids.shape),
                                          w.terrain_types, w.tree_types)
                note("background rendered")
                made = {"rivers.json": lambda: river_json(river_lines), "relief.webp": lambda: M.webp(relief, 85),
                        "bg_dark.webp": lambda: M.webp(images["dark"]), "bg_light.webp": lambda: M.webp(images["light"])}
            jobs += [pool.submit(keep, f, bg_key, made.get(f)) for f in names]
            for j in jobs:
                j.result()
        body = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
        if len(body) > 100 << 20:                           # MEIOU: 3 MB; the server reads it
            raise ValueError("too many names")
        (tmp / "static.json").write_bytes(body)
        (tmp / "static.json.gz").write_bytes(gzip.compress(body, 6, mtime=0))
        rj = (tmp / "rivers.json").read_bytes()
        (tmp / "rivers.json.gz").write_bytes(gzip.compress(rj, 6, mtime=0))
        (tmp / "manifest.json").write_text(json.dumps(
            {"version": VERSION, "sha": src.sha, "seconds": round(time.time() - t0, 1),
             "files": {p.name: p.stat().st_size for p in sorted(tmp.iterdir())}}, indent=1))
        tmp.chmod(0o755)
        if out.exists():
            old = Path(tempfile.mkdtemp(prefix=".old-", dir=out.parent))
            replace(out, old / "x")
            shutil.rmtree(old, ignore_errors=True)
        replace(tmp, out)
        for f in assets.iterdir():                          # images no folder links to any more
            if f.stat().st_nlink == 1 and time.time() - f.stat().st_ctime > 3600:
                f.unlink(missing_ok=True)
        note("done")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out


def river_json(lines) -> bytes:
    """Points as whole numbers in 1/10 map pixel, each line: [width class, x, y, dx, dy, dx, dy, ...]."""
    out = []
    for kind, pts in lines:
        q = [(round(x * 10), round(y * 10)) for x, y in pts]
        row = [kind, *q[0]]
        for (ax, ay), (bx, by) in zip(q, q[1:]):
            row += [bx - ax, by - ay]
        out.append(row)
    return json.dumps({"scale": 0.1, "width": M.RIVER_WIDTH, "lines": out}, separators=(",", ":")).encode()


def _link(a: Path, b: Path):
    try:
        os.link(a, b)
    except OSError:
        shutil.copyfile(a, b)


def is_built(folder: Path) -> bool:
    try:
        m = json.loads((folder / "manifest.json").read_text())
    except (OSError, ValueError):
        return False
    return m.get("version") == VERSION and all((folder / f).exists() for f in ("static.json", *MAP_FILES))


def ensure(repo, ref=None, data=DATA, vanilla=DEFAULT_VANILLA, force=False, log=lambda *_: None) -> Path:
    """The finished folder of a git ref (or, without ref, of the source folder `repo`), built when needed."""
    data = Path(data)
    src = Source(tree_of(repo, ref), vanilla)
    if src.sha:
        name = src.sha
    else:                                                   # a plain folder has no commit: identify it by its content
        files = [f for d in ("map", "common/countries", "common/country_tags", "common/cultures", "common/religions",
                             "common/tradenodes", "history/provinces", "history/countries", "localisation")
                 for f in src.mod.list(d, True)]
        name = "tree-" + digest(*(x for kv in sorted(src.mod.read_many(files).items()) for x in kv))
    out = data / name
    if force or not is_built(out):
        data.mkdir(parents=True, exist_ok=True)
        with locked(data / f".{name}.lock"):                # a second caller waits and finds the folder finished
            if force or not is_built(out):
                build(src, out, data / "_assets", log)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", help="checkout of MEIOU and Taxes, with --ref")
    ap.add_argument("--ref", default="origin/v3.0-ProjectionFix")
    ap.add_argument("--tree", help="a source folder instead of a git ref")
    ap.add_argument("--data", default=str(DATA))
    ap.add_argument("--vanilla", default=str(DEFAULT_VANILLA))
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    if not (a.tree or a.repo):
        ap.error("give --repo or --tree")
    out = ensure(a.tree or a.repo, None if a.tree else a.ref, a.data, a.vanilla, a.force, print)
    for f in sorted(out.iterdir()):
        print(f"{f.stat().st_size:>10}  {f}")


if __name__ == "__main__":
    main()
