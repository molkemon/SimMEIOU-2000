"""python3 -m unittest tests.test_static   (from server/; the tests on real data need the MEIOU checkout)"""

import io
import json
import math
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simlab import pdxsource as S, static_data as D, static_map as M  # noqa: E402

REPO = Path(os.environ.get("SIMLAB_TEST_CHECKOUT") or "/nonexistent")      # a checkout of MEIOU and Taxes
REF = "origin/v3.0-ProjectionFix"


class Script(unittest.TestCase):
    def test_parse(self):
        b = S.parse('a = 1 # x = 2\n"q k" = "v # w" l={1 2 3} m = { n={ o } p=q } bare\nc { d }')
        self.assertEqual(b, [("a", "1"), ("q k", "v # w"), ("l", [(None, "1"), (None, "2"), (None, "3")]),
                             ("m", [("n", [(None, "o")]), ("p", "q")]), (None, "bare"), ("c", [(None, "d")])])

    def test_dates(self):
        b = S.parse("owner=A 1400.1.1={owner=D} 1356.1.1={owner=C} 1300.1.1={owner=B religion=x}")
        self.assertEqual(S.at_date(b, (1356, 12, 31)), {"owner": "C", "religion": "x"})

    def test_text(self):
        loc = {}
        S.read_loc('\ufeffl_english:\n A:1 "x $B$ §Yy§!"\n # C:0 "no"\n B: "b"\n'.encode(), loc)
        self.assertEqual(S.clean(loc["A"], loc), "x b y")
        self.assertNotIn("C", loc)


class Projection(unittest.TestCase):
    def test_inverse(self):
        lat = np.array([-55, 0, 45, 71.0])
        np.testing.assert_allclose(M.lat_of_row(M.row_of_lat(lat)), lat, atol=1e-9)
        self.assertAlmostEqual(float(M.lat_of_row(M.EQUATOR_ROW)), 0)

    def test_area_is_the_spheres(self):
        rows = 2304
        top, bottom = (math.radians(float(M.lat_of_row(r))) for r in (-0.5, rows - 0.5))
        band = 2 * math.pi * M.EARTH_RADIUS_KM ** 2 * (math.sin(top) - math.sin(bottom))
        self.assertAlmostEqual(float(M.km2_of_row(rows).sum()) * 360 * M.PX_PER_DEGREE / band, 1, places=5)


class Raster(unittest.TestCase):
    def setUp(self):
        ids = np.ones((40, 60), np.uint16)
        ids[10:20, 10:20] = 2
        ids[30:34, :5] = ids[30:34, 55:] = 3            # over the map's edge
        ids[22:28, 30:50] = 4                           # a ring around 1
        ids[24:26, 32:48] = 1
        self.ids = ids
        self.geo = M.Geometry(ids, 6)

    def test_geometry(self):
        g = self.geo
        self.assertEqual((g.px[2], g.x[2], g.y[2], g.bbox[2].tolist()), (100, 14.5, 14.5, [10, 10, 20, 20]))
        self.assertEqual((g.x[3], g.bbox[3].tolist()), (-0.5, [-5, 30, 5, 34]))
        self.assertEqual(self.ids[int(g.y[4]), int(g.x[4])], 4)
        self.assertEqual(g.px[5], 0)
        a, b, n = g.neighbours
        self.assertEqual({(int(x), int(y)): int(c) for x, y, c in zip(a, b, n)}[1, 2], 40)

    def test_label(self):
        lab = self.geo.label([4])
        self.assertEqual((lab["x"], lab["y"], lab["angle"]), (40, 25, 0))
        self.assertGreater(lab["w"], 2 * lab["h"])
        self.assertIsNone(self.geo.label([5]))

    def test_border(self):
        line = M.border(self.ids, np.arange(6), np.ones(6, bool))
        self.assertEqual(line[15, 8:12].tolist(), [0, 128, 128, 0])
        self.assertEqual(M.border(self.ids, np.arange(6), np.arange(6) != 2)[15].max(), 0)

    def test_id_image(self):
        ids = np.array([[1, 5657]], np.uint16)
        rgb = np.array(Image.open(io.BytesIO(M.png(M.id_image(ids)))), int)
        self.assertEqual((rgb @ [65536, 256, 1]).tolist(), ids.tolist())

    def test_blur_wraps(self):
        a = np.zeros((50, 200), np.float32)
        a[:, 0] = 1
        for sigma in (1, 8):
            b = M.blur(a, sigma)
            self.assertAlmostEqual(float(b[25].sum()), 1, delta=0.05)
            self.assertAlmostEqual(float(b[25, 198]), float(b[25, 2]), delta=0.01)

    def test_river(self):
        r = np.full((20, 20), 255, np.uint8)
        r[5, 3:12] = 3
        r[5, 3] = 0
        r[6:15, 11] = 6
        water = np.zeros((20, 20), bool)
        water[15:] = True
        lines = M.trace_rivers(r, water)
        self.assertEqual(sorted(k for k, _ in lines), [3, 6])
        ends = {p for _, pts in lines for p in (pts[0], pts[-1])}
        self.assertTrue({(3.5, 5.5), (11.5, 15.5)} <= ends)


@unittest.skipUnless(REPO.is_dir(), "no MEIOU checkout")
class Real(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = D.ensure(REPO, REF)
        cls.data = json.loads((cls.dir / "static.json").read_text())
        cls.prov = {p["id"]: p for p in cls.data["provinces"]}

    def test_contract(self):
        want = {"id", "name", "area", "region", "superregion", "continent", "trade_node", "terrain", "owner", "culture",
                "religion", "sea", "wasteland", "x", "y", "lat", "lon", "km2"}
        self.assertTrue(all(want <= p.keys() for p in self.prov.values()))
        self.assertTrue(all({"tag", "name", "color", "capital"} <= c.keys() for c in self.data["countries"]))
        self.assertTrue(all(re.fullmatch("#[0-9a-f]{6}", c["color"]) for c in self.data["countries"]))
        for kind, groups in self.data["groups"].items():
            if kind == "industry":                          # names of numbers, no provinces
                continue
            seen = [p for g in groups.values() for p in g["members"]]
            self.assertEqual(len(seen), len(set(seen)), kind)
            if not kind.endswith("_group"):
                self.assertTrue(all(self.prov[p][kind] == k for k, g in groups.items() for p in g["members"]), kind)

    def test_known(self):
        p = self.prov[1]
        self.assertEqual((p["name"], p["owner"], p["culture"], p["religion"], p["area"]),
                         ("Uppland", "RSW", "swedish", "catholic", "svealand_area"))
        self.assertAlmostEqual(p["lat"], 59.9, delta=0.5)
        self.assertAlmostEqual(p["lon"], 17.6, delta=0.5)
        self.assertAlmostEqual(self.data["groups"]["region"]["sicily_region"]["km2"], 25700, delta=1500)

    def test_size_matches_the_mod(self):
        """Our area over 50.56 is MEIOU's own Land_PSize (provsize.py with the projection fix), for every province (it is cut to whole numbers)."""
        raw = S.GitTree(REPO, REF).read_many(["events/00-Province_Setup.txt"])["events/00-Province_Setup.txt"].decode("latin-1")
        sizes = re.findall(r"ID_Prov value =\s*(\d+) .*?Land_PSize value =\s*(\d+)", raw)
        self.assertGreater(len(sizes), 4000)
        unit = M.EQUATOR_PX_KM2
        off = [i for i, s in sizes if not -0.002 <= max(1, self.prov[int(i)]["km2"] / unit) - int(s) < 1.002]
        self.assertEqual(off, [])

    def test_images(self):
        size = (self.data["map"]["width"], self.data["map"]["height"])
        for f, mime in D.MAP_FILES.items():
            if mime.startswith("image"):
                with Image.open(self.dir / f) as im:
                    self.assertEqual(im.size, size, f)
        rgb = np.array(Image.open(self.dir / "provinces.png"), np.uint32)
        ids = rgb[..., 0] << 16 | rgb[..., 1] << 8 | rgb[..., 2]
        self.assertEqual(set(np.unique(ids).tolist()) - {0}, {i for i, p in self.prov.items() if p["px"]})
        for i in (1, 151, 1589):
            self.assertEqual(ids[int(self.prov[i]["y"]), int(self.prov[i]["x"])], i)

    def test_folder_equals_ref(self):
        """The same tree from a plain folder gives the same provinces."""
        tree = S.GitTree(REPO, REF)
        with tempfile.TemporaryDirectory() as t:
            names = [n for n in tree.files if n.startswith(("map/", "common/", "history/", "localisation/"))]
            for n, raw in tree.read_many([*names, "descriptor.mod"]).items():
                p = Path(t, "src", n)
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(raw)
            w = D.World(S.Source(S.DirTree(Path(t, "src"))))
        self.assertEqual(w.province_name(1), "Uppland")
        self.assertEqual(len(w.countries), len(self.data["countries"]))
        self.assertEqual(w.history[1]["owner"], "RSW")


if __name__ == "__main__":
    unittest.main()
