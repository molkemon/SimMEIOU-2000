# Static data and map files

Made by `simlab/static_data.py` (payload, build, cache), `simlab/static_map.py` (rasters) and `simlab/pdxsource.py`
(reading a git ref or a folder, with the vanilla game as fallback). Needs Python 3, numpy and Pillow (with WebP).

```python
from simlab.static_data import ensure, MAP_FILES
folder = ensure(repo, ref)          # Path of data/static/<commit sha>/ ; builds it when missing (thread and process safe)
folder = ensure("/path/to/src")     # a plain source folder: data/static/tree-<content hash>/
```
Command line: `python3 -m simlab.static_data [--repo R --ref X | --tree DIR] [--force]`.
Tests: `python3 -m unittest tests.test_static`.

Cost: about 20-25 s for a ref with a new map, about 3 s for a ref whose map files were seen before (images are stored once
per content in `data/static/_assets/` and hard-linked), about 0.1 s when built. A finished folder is rebuilt when the
code of the three modules changed (`manifest.json` holds a hash of it), so files may change under the same sha: give them
an ETag or `?v=<manifest version>` instead of caching them forever.

## Files of data/static/<sha>/

| file | size | content |
|---|---|---|
| `static.json` (+ `.gz`) | 3.0 MB (0.57 MB) | the `GET /api/static` payload |
| `provinces.png` | 0.85 MB | RGB, lossless: province id = R*65536 + G*256 + B; 0 = none |
| `bg_dark.webp`, `bg_light.webp` | 0.8 / 1.0 MB | finished background: land tint, relief, sea depth, rivers |
| `relief.webp` | 0.5 MB | grey hillshade; 128 = flat and all water, brighter = lit, darker = shadow. Multiply data colours with `value / 128` |
| `borders.png` | 0.5 MB | line coverage 0 / 128 / 255 on both sides of a border, land against land only. R = province, G = area, B = region |
| `borders2.png` | 0.5 MB | R = country (start owner; owned against unowned too), G = trade node, B = coast (land against sea or lake) |
| `rivers.json` (+ `.gz`) | 0.5 MB (0.1 MB) | rivers as smoothed lines, for crisp drawing at high zoom |
| `manifest.json` | | code version, sha, build time, file sizes |

`MAP_FILES` = {file name: mime type} of the map files. The contract names only `GET /map/provinces.png`; serve the others the same
way (`GET /map/<file>?ref=`).

`rivers.json`: `{"scale": 0.1, "width": {"3": 0.7, ...}, "lines": [[class, x, y, dx, dy, dx, dy, ...], ...]}`: whole
numbers in 1/10 map pixel, first point absolute, then steps. `width` = suggested line width of a class in map pixels.

All images are 5632x2304 (the map wraps around at the left and right edge) with row 0 in the north.

## Coordinates
- `x`, `y`: map pixels, continuous, origin at the top left corner of the image (the centre of the first pixel is 0.5, 0.5).
  The game's own coordinates (`Coord_X`, `Coord_Y`, positions.txt) count y from the bottom: `y = 2304 - Coord_Y`.
- The map is a Braun stereographic cylindrical projection. With `row = y - 0.5`, `col = x - 0.5`:
  `lat = 2*atan((1297.22114 - row) / 15.637686 * pi/180 / 2)`, `lon = (col - 2635.7) / 15.665` (wrap to -180..180).
- True area of a pixel: `50.562 km2 * cos(lat) * cos(lat/2)^2`. For all 4556 provinces that have it, `km2 / 50.562` cut to a whole
  number is exactly the `Land_PSize` of the projection fix (`00-Province_Setup.txt`); tested.

## static.json
`{version, sha, start: "1356.12.31", map: {width, height, equator_row, px_per_degree, x_per_degree, x_zero,
equator_px_km2}, provinces, countries, groups}`

**provinces** (5090, sorted by id; ids kept for the random new world only are left out). Contract fields:
`id name area region superregion continent trade_node terrain owner culture religion sea wasteland x y lat lon km2`;
additionally:
- `lake` (bool; `sea` is false for lakes), `climate` (tropical, arid, arctic, temperate), `winter`, `monsoon` (mild, normal, severe or null),
  `capital` (town name in the history file), `px` (pixels), `bbox` [x0, y0, x1, y1] for zooming to it
- `area`, `region`, ... `culture`, `religion` are script keys (into `groups`), `owner` a tag, `null` where there is none
  (unsettled land, wasteland, water).
- `x, y` is the centre of area, moved to the nearest own pixel where that lies outside the province.
- Provinces across the map's edge have x and bbox values that continue below 0.
- Ids without pixels (3845, 4405, 4415 today) stay in the list with `px: 0` and `x, y, lat, lon, bbox: null`.
- 5154 "Adventure" (owner AAA) is a one pixel dummy province in the top row; leave it out of statistics.

**countries** (all 1119 tags in the order of `common/country_tags`): `tag name color capital` + `adj` (adjective),
`provinces` (number owned at the start; 0 = not on the map), `km2`, `label`. The position in this list is NOT claimed to be the
engine's country index: join by tag.

**groups**: `{kind: {key: group}}`, kinds `area region superregion continent trade_node terrain climate culture
culture_group religion religion_group`. Group = `{name, color, sea (only water), km2 (land), members: [ids]}` + `group`
(culture, religion: their group), `location` (trade node), `label` (the first five kinds). Every province is in at most
one group of a kind. Colours are the script's for trade nodes, terrain and religions, and a steady own one for the others.
Where two groups of a kind have the same name in game ("America"), the key is added in brackets.
`groups.industry` = `{id: {name}}` is no group of provinces: it names the numbers in the keys `Prod_S0` ... `Prod_S15` (MEIOU's texts `Disp_Prod0_<id>`, else the script comment).

**label** `{x, y, angle, w, h}`: where a name fits: centre, angle in degrees clockwise and size of the largest connected
part, from its principal axis (a rectangle of the same spread). Curved or hollow shapes can have it off their own land.

## Where the values come from
- Names: `PROVn`, tag and group keys in the localisation (vanilla, over it the mod's `replace/`, over it the mod's own files),
  then the history file name, then definition.csv. No dynamic (per culture) province names.
- Owner, culture, religion: history files at `START_DATE` (dated blocks up to it applied).
- Terrain: `terrain_override` in terrain.txt. 46 settled provinces have none; for these it is the most common ground in
  terrain.bmp/trees.bmp by the engine's documented rule. **Approximate**, not checked against the game.
- Continent: the helper lists `new_world`, `island_check_provinces`, `antarctica` are ignored. An area in two regions
  belongs to the first.

## Drawing it in WebGL
`static_demo.html` is a tested WebGL2 page (Chromium): put it next to the files of a sha folder and serve that folder. What matters:
- Load `provinces.png` with `createImageBitmap(blob, {colorSpaceConversion: "none", premultiplyAlpha: "none"})`, NEAREST, no
  mipmaps, and read it with `texelFetch`. All other images: LINEAR with mipmaps.
- Smooth borders at any zoom without any vector data: weigh the 4x4 ids around a point with a cubic B-spline; the id with the
  largest sum is the province, and (largest - second) / 1.33 is about the distance to the border in map pixels (it stops at 0.75).
  The same vote over a lookup table province -> group gives country, area or region borders that lie exactly on the fill.
- Below zoom 1 use the mipmapped `borders*.png` for lines and four samples for the fill, otherwise small provinces flicker.
