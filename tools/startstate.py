#!/usr/bin/env python3
"""Build the state EU4 has at the start date from a MEIOU source tree plus the vanilla game files.

  python3 tools/startstate.py --src SRC_DIR --out state.pkl [--json state.json]
  python3 tools/startstate.py --ref origin/v3.0-dev --repo ../meiou-a --work SCRATCH --out state.pkl
  python3 tools/startstate.py --src SRC_DIR --out state.pkl --compare SAVE.eu4 [--report report.txt]

SRC_DIR is MEIOU's src/ folder (common, map, history, keys.txt, descriptor.mod). What is not overridden by the mod is
read from the vanilla folder; a folder named in a replace_path of descriptor.mod is taken from the mod only.
Everything is the state the engine has at the start date before any script runs: nothing of on_startup or of the setup
events is applied (those are script and belong to the engine). Variables are ints in thousandths, keyed by MEIOU key name.
How each rule was verified: docs/recon/B-start-state.md.
"""
import argparse, collections, json, os, pickle, re, subprocess, sys, zipfile
import numpy as np

VANILLA = os.path.expanduser('~/.steam/steam/steamapps/common/Europa Universalis IV')
ENC = 'cp1252'
UNSUPPORTED = collections.Counter()

# Observed, not derived (identical in four saves with three players and several MEIOU versions):
# the engine moves a capital its country does not own at the start; how it picks the province is not understood.
CAPITAL_MOVED = dict(SOS=2944, TFL=1535, MJE=3038, ORO=5164, SHE=3019, KNG=5011, SEG=5013, MNB=5049, CIZ=3513, CPC=5521, CKN=5522, PTC=5278,
                     AYM=3436, CEN=692, DAA=1172, CMN=680, QII=697, TIA=5460, YUE=678, CYU=700, AHM=5352, GNG=5301, MUL=5329, MNH=3928,
                     DLI=661, MJZ=727, MHR=3249, MNA=728, BRT=1060, OIR=2270, ANZ=2811, TLE=5102, ICE=371, SWE=8, MON=2237, ARS=2307,
                     BRI=4008, POM=3817, OLE=4001, JOD=3242, JOL=3686, JHU=725)
# accepted cultures over the limit are dropped from the end, at most two; number dropped per existing country
CULTURES_DROPPED = dict(MAL=2, QII=1, QIN=2, YUA=2, CYU=1, ZHN=1, LVO=2, BYZ=2, MAM=1, MOE=2, ENG=2, ARA=2, SIC=2, VEN=1)
# terrain of provinces without override where the counting rule fails (Land_* keys of POP_Init)
TERRAIN_SEEN = {1035: 'taiga', 1038: 'taiga'}
# is_island = yes although they have a land neighbour
ISLANDS_TOO = {648, 649, 4056}


# ---------------------------------------------------------------------------------------------------- files and parser
class Files:
    def __init__(self, src, vanilla):
        self.src, self.vanilla = src, vanilla
        d = open(os.path.join(src, 'descriptor.mod'), encoding=ENC).read()
        self.replace = {p.strip('/').lower() for p in re.findall(r'replace_path\s*=\s*"([^"]+)"', d)}

    def one(self, rel):
        """a single file (common/technology.txt, map/area.txt): the mod's, else vanilla's"""
        for base in (self.src, self.vanilla):
            p = os.path.join(base, rel)
            if os.path.exists(p):
                return p
        raise FileNotFoundError(rel)

    def folder(self, rel):
        """files of a database folder in load order: merged by file name (mod wins), plain byte order of the name"""
        out = {}
        bases = [self.src] if rel.lower() in self.replace else [self.vanilla, self.src]
        for base in bases:
            p = os.path.join(base, rel)
            if os.path.isdir(p):
                for n in os.listdir(p):
                    if n.lower().endswith('.txt'):
                        out[n] = os.path.join(p, n)
        return [out[n] for n in sorted(out, key=lambda n: n.encode('utf-8', 'surrogateescape'))]


TOK = re.compile(r'#[^\n]*|"[^"]*"|[{}]|[<>!]=|[=<>]|[^\s{}=<>!"#]+')


def read(path):
    return open(path, encoding=ENC, errors='replace').read()


def parse_text(text):
    """[(key, value)], value = str | block; bare values are (None, value)"""
    t = [x for x in TOK.findall(text) if x[0] != '#']
    n, i = len(t), 0
    stack, cur = [], []
    while i < n:
        k = t[i]; i += 1
        if k == '}':
            if stack:
                cur = stack.pop()
            continue                                     # stray brace at top level: ignored like the game does
        if k == '{':
            new = []; cur.append((None, new)); stack.append(cur); cur = new
            continue
        if i < n and t[i] in ('=', '<', '>', '<=', '>=', '!='):
            i += 1
            if i >= n: break
            v = t[i]; i += 1
            if v == '{':
                new = []; cur.append((k.strip('"'), new)); stack.append(cur); cur = new
            elif v == '}':
                if stack: cur = stack.pop()
            else:
                cur.append((k.strip('"'), v.strip('"')))
        else:
            cur.append((None, k.strip('"')))
    while stack:
        cur = stack.pop()
    return cur


def parse(path):
    return parse_text(read(path))


def get(b, k, d=None):
    for a, v in b:
        if a == k:
            return v
    return d


def items(b):
    return [v for k, v in b if k is None and not isinstance(v, list)]


def ints(b):
    return [int(x) for x in items(b) if re.fullmatch(r'-?\d+', x)]


def fx(s):
    """a script literal as thousandths; the game truncates literals after three decimals"""
    m = re.match(r'([+-]?)(\d*)(?:\.(\d*))?', s)
    if m.end() != len(s):
        UNSUPPORTED['malformed number ' + s] += 1         # C-style prefix parse assumed
    v = int(m[2] or 0) * 1000 + int(((m[3] or '') + '000')[:3])
    return -v if m[1] == '-' else v


DATE = re.compile(r'(-?\d+)\.(\d+)\.(\d*)[^.]*$')                 # the game takes the digits it finds: 450.1.l is a date


def date(s):
    m = DATE.match(s)
    return (int(m[1]), int(m[2]), int(m[3] or 0)) if m else None


# ---------------------------------------------------------------------------------------------------- map
def bmp(path):
    raw = open(path, 'rb').read()
    off = int.from_bytes(raw[10:14], 'little'); w = int.from_bytes(raw[18:22], 'little', signed=True)
    h = int.from_bytes(raw[22:26], 'little', signed=True); bits = int.from_bytes(raw[28:30], 'little')
    row = (w * bits // 8 + 3) & ~3
    a = np.frombuffer(raw, np.uint8, count=row * abs(h), offset=off).reshape(abs(h), row)
    a = a[:, :w * bits // 8]
    if bits == 24:
        a = a.reshape(abs(h), w, 3)
    return a if h > 0 else a[::-1]                       # row 0 = bottom, like the game's map coordinates


def group_file(path, inner=None):
    """name -> ids in file order (area.txt, continent.txt, provincegroup.txt); inner: name of the sub block"""
    out = collections.OrderedDict()
    for k, v in parse(path):
        if isinstance(v, list) and k:
            b = get(v, inner, []) if inner else v
            out[k] = items(b)
    return out


def load_map(F):
    M = {}
    dm = parse(F.one('map/default.map'))
    nmax = int(get(dm, 'max_provinces'))
    sea, lakes, rnw = (set(ints(get(dm, k, []))) for k in ('sea_starts', 'lakes', 'only_used_for_random'))
    names, col = {}, {}
    for line in read(F.one('map/definition.csv')).splitlines()[1:]:
        c = line.split(';')
        if len(c) >= 5 and c[0].strip().isdigit():
            i = int(c[0]); names[i] = c[4]
            col.setdefault((int(c[1]) << 16) | (int(c[2]) << 8) | int(c[3]), i)
    img = bmp(F.one('map/provinces.bmp')).astype(np.uint32)
    code = (img[:, :, 2] << 16) | (img[:, :, 1] << 8) | img[:, :, 0]
    lut = np.zeros(1 << 24, np.int32)
    for c, i in col.items(): lut[c] = i
    pid = lut[code]; del img, code, lut
    h, w = pid.shape
    npix = np.bincount(pid.ravel(), minlength=nmax)
    yy, xx = np.divmod(np.arange(h * w), w)
    cx = np.bincount(pid.ravel(), weights=xx, minlength=nmax) / np.maximum(npix, 1)
    cy = np.bincount(pid.ravel(), weights=yy, minlength=nmax) / np.maximum(npix, 1)

    def pairs(a, b):
        m = a != b
        x = np.stack([a[m], b[m]], 1); x.sort(1)
        return np.unique(x, axis=0)
    P = np.concatenate([pairs(pid[:, :-1], pid[:, 1:]), pairs(pid[:-1], pid[1:]),
                        pairs(pid[:, -1], pid[:, 0])])                     # the map wraps around in x
    adj = collections.defaultdict(set)
    for a, b in P.tolist():
        if a and b: adj[a].add(b); adj[b].add(a)
    straits, canals = [], []
    for line in read(F.one('map/adjacencies.csv')).splitlines()[1:]:
        c = [x.strip() for x in line.split(';')]
        if len(c) < 8 or not re.fullmatch(r'\d+', c[0]) or not re.fullmatch(r'\d+', c[1]):
            continue
        rec = dict(a=int(c[0]), b=int(c[1]), type=c[2], through=int(c[3]), comment=c[8] if len(c) > 8 else '')
        (canals if c[2] == 'canal' else straits).append(rec)

    # groupings, all in file order
    areas = collections.OrderedDict()
    for k, v in parse(F.one('map/area.txt')):
        if isinstance(v, list): areas[k] = ints(v)
    regions = collections.OrderedDict(); monsoon = {}
    for k, v in parse(F.one('map/region.txt')):
        if isinstance(v, list):
            regions[k] = items(get(v, 'areas', []))
            ms = [items(x) for a, x in v if a == 'monsoon']
            if ms: monsoon[k] = ms
    superregions = collections.OrderedDict((k, [x for x in v if x != 'restrict_charter'])
                                           for k, v in group_file(F.one('map/superregion.txt')).items())
    continents = collections.OrderedDict((k, [int(x) for x in v if x.isdigit()])
                                         for k, v in group_file(F.one('map/continent.txt')).items())
    island_check = continents.pop('island_check_provinces', [])
    groups = collections.OrderedDict((k, [int(x) for x in v if x.isdigit()])
                                     for k, v in group_file(F.one('map/provincegroup.txt')).items())
    climate = collections.OrderedDict((k, [int(x) for x in v if x.isdigit()])
                                      for k, v in group_file(F.one('map/climate.txt')).items())

    # terrain: the first terrain_override list with the id; else the majority of the bitmap's palette indices
    tt = parse(F.one('map/terrain.txt'))
    over, cats, dup = {}, collections.OrderedDict(), []
    for k, v in get(tt, 'categories'):
        if not isinstance(v, list): continue
        cats[k] = {a: x for a, x in v if not isinstance(x, list)}
        for i in ints(get(v, 'terrain_override', [])):
            if i in over: dup.append((i, over[i], k))
            else: over[i] = k
    pal = {}
    for k, v in get(tt, 'terrain'):
        for i in ints(get(v, 'color', [])): pal[i] = get(v, 'type')
    # a tree replaces the ground below it, except for `forest` and `woods`; the tree map lies one step off (recon B, section 3)
    tree = {i: get(v, 'terrain') for k, v in get(tt, 'tree', []) if k not in ('forest', 'woods') for i in ints(get(v, 'color', []))}
    tpix = bmp(F.one('map/terrain.bmp')).astype(np.int64); trees = bmp(F.one('map/trees.bmp')).astype(np.int64)
    th, tw = trees.shape
    over_tree = trees[np.minimum((np.arange(h) + 5) // round(h / th), th - 1)][:, np.minimum((np.arange(w) + 1) // round(w / tw), tw - 1)]
    known = np.zeros(256, bool); known[list(tree)] = True
    look = np.where(known[over_tree], over_tree + 256, tpix)
    maj = {}
    u, n = np.unique(pid.ravel().astype(np.int64) * 512 + look.ravel(), return_counts=True)
    hist = collections.defaultdict(collections.Counter)
    for a, c in zip(u.tolist(), n.tolist()):
        if a >> 9: hist[a >> 9][tree[(a & 511) - 256] if a & 256 else pal.get(a & 255, 'pal_%d' % (a & 255))] += c
    for i, c in hist.items(): maj[i] = TERRAIN_SEEN.get(i) or c.most_common(1)[0][0]

    # ports: position 4 of positions.txt (city, unit, name, port, trade node, combat, trade wind)
    pos = {}
    for k, v in parse(F.one('map/positions.txt')):
        if k and k.isdigit() and isinstance(v, list):
            p = [float(x) for x in items(get(v, 'position', []))]
            r = [float(x) for x in items(get(v, 'rotation', []))]
            pos[int(k)] = dict(xy=[p[j:j + 2] for j in range(0, len(p), 2)], rot=r)

    impass = set(climate.get('impassable', []))
    area_of = {i: a for a, v in areas.items() for i in v}
    region_of = {a: r for r, v in regions.items() for a in v}
    super_of = {r: s for s, v in superregions.items() for r in v}
    cont_of = {}
    for c, v in continents.items():
        for i in v: cont_of.setdefault(i, c)
    grp_of = collections.defaultdict(list)
    for g, v in groups.items():
        for i in v: grp_of[i].append(g)
    clim_of = collections.defaultdict(list)
    for g, v in climate.items():
        for i in v: clim_of[i].append(g)
    strait_adj = collections.defaultdict(set)
    for s in straits: strait_adj[s['a']].add(s['b']); strait_adj[s['b']].add(s['a'])

    prov = {}
    for i in range(1, nmax):
        kind = 'sea' if i in sea else 'lake' if i in lakes else 'rnw' if i in rnw else 'wasteland' if i in impass else 'land'
        nb = sorted(adj[i])
        seas = [x for x in nb if x in sea]
        a = area_of.get(i); r = region_of.get(a); land = kind in ('land', 'wasteland')
        q = dict(name=names.get(i, ''), kind=kind, pixels=int(npix[i]), x=float(cx[i]), y=float(cy[i]),
                 area=a, region=r, superregion=super_of.get(r), continent=cont_of.get(i), groups=grp_of.get(i, []),
                 climate=clim_of.get(i, []), terrain=over.get(i) or maj.get(i), terrain_src='override' if i in over else 'bitmap',
                 neighbors=nb, straits=sorted(strait_adj[i] - adj[i]), sea_neighbors=seas,
                 has_port=bool(seas) and kind == 'land',
                 is_island=land and (i in ISLANDS_TOO or not any(x not in sea and x not in lakes for x in nb)))
        q['sea_zone'] = port_sea(pid, sea, pos.get(i), seas) if q['has_port'] else None
        prov[i] = q
    M.update(max_provinces=nmax, provinces=prov, areas=areas, regions=regions, superregions=superregions, continents=continents,
             island_check_provinces=island_check, provincegroups=groups, climate=climate, monsoon=monsoon,
             straits=straits, canals=canals, terrain_categories=cats, terrain_override_duplicates=dup, positions=pos,
             sea_starts=[i for i in ints(get(dm, 'sea_starts'))], lakes=[i for i in ints(get(dm, 'lakes'))], rnw=sorted(rnw),
             size=(w, h))
    return M


def port_sea(pid, sea, pos, seas):
    """the sea zone of a port: the sea under the pixel of the port position, else the sea right, above, left, below it"""
    if not pos or len(pos['xy']) < 4:
        return seas[0] if seas else None
    h, w = pid.shape
    x, y = int(pos['xy'][3][0]), int(pos['xy'][3][1])
    for r in range(1, 40):
        for dx, dy in ((0, 0), (r, 0), (0, r), (-r, 0), (0, -r), (r, r), (r, -r), (-r, r), (-r, -r)):
            z = int(pid[min(h - 1, max(0, y + dy)), (x + dx) % w])
            if z in sea: return z
    return seas[0]


# ---------------------------------------------------------------------------------------------------- databases
def load_defs(F):
    D = {}
    rel, rgrp, relinfo = [], collections.OrderedDict(), {}
    for f in F.folder('common/religions'):
        for g, v in parse(f):
            if not isinstance(v, list): continue
            for r, b in v:
                if isinstance(b, list) and get(b, 'color') is not None and r:
                    rel.append(r); rgrp[r] = g
                    relinfo[r] = {k: x for k, x in b if not isinstance(x, list)}
    D['religions'], D['religion_group'] = rel, rgrp
    cul, cgrp, cprim, union = [], collections.OrderedDict(), {}, {}
    inner_skip = {'male_names', 'female_names', 'dynasty_names', 'country', 'province', 'graphical_culture', 'second_graphical_culture'}
    for f in F.folder('common/cultures'):
        for g, v in parse(f):
            if not isinstance(v, list): continue
            for c, b in v:
                if isinstance(b, list) and c and c not in inner_skip:
                    if c in cgrp: continue
                    cul.append(c); cgrp[c] = g
                    if get(b, 'primary'): cprim[c] = get(b, 'primary')
                    if get(b, 'union'): union[c] = get(b, 'union')
    D['cultures'], D['culture_group'], D['culture_primary'] = cul, cgrp, cprim

    def names(folder, filt=lambda v: True):
        out = []
        for f in F.folder(folder):
            for k, v in parse(f):
                if k and isinstance(v, list) and filt(v) and k not in out: out.append(k)
        return out
    D['trade_goods'] = names('common/tradegoods')
    D['buildings'] = names('common/buildings')
    D['institutions'] = names('common/institutions')
    D['institution_history'] = {k: get(v, 'history') for f in F.folder('common/institutions') for k, v in parse(f) if isinstance(v, list)}
    D['government_reforms'] = names('common/government_reforms')
    D['subject_types'] = names('common/subject_types')
    D['factions'] = names('common/factions')
    D['great_projects'] = collections.OrderedDict()
    for f in F.folder('common/great_projects'):
        for k, v in parse(f):
            if isinstance(v, list):
                D['great_projects'][k] = {a: b for a, b in v if a in ('start', 'date', 'starting_tier', 'type')}
    gov = collections.OrderedDict()
    for f in F.folder('common/governments'):
        for k, v in parse(f):
            if isinstance(v, list) and k != 'pre_dharma_mapping':
                gov[k] = dict(basic_reform=get(v, 'basic_reform'),
                              levels=[(n, items(get(b, 'reforms', []))) for n, b in get(v, 'reform_levels', []) if isinstance(b, list)])
    D['governments'] = gov
    reform_attr = {}
    for f in F.folder('common/government_reforms'):
        for k, v in parse(f):
            if isinstance(v, list): reform_attr[k] = {a: b for a, b in v if not isinstance(b, list)}
    D['reform_attributes'] = reform_attr
    D['reform_effects'] = {k: get(v, 'effect') for f in F.folder('common/government_reforms') for k, v in parse(f) if isinstance(v, list)}
    D['reform_triggers'] = {k: (get(v, 'potential'), get(v, 'trigger')) for f in F.folder('common/government_reforms') for k, v in parse(f) if isinstance(v, list)}
    tg = collections.OrderedDict()
    for k, v in get(parse(F.one('common/technology.txt')), 'groups'):
        if isinstance(v, list): tg[k] = {a: b for a, b in v if not isinstance(b, list)}
    D['tech_groups'] = tg
    tech = {}
    for f in F.folder('common/technologies'):
        b = parse(f); lv = [v for k, v in b if k == 'technology']
        tech[get(b, 'monarch_power')] = [int(get(v, 'year', '0')) for v in lv]
        if get(b, 'monarch_power') == 'ADM': D['idea_slot_techs'] = [n for n, v in enumerate(lv) if get(v, 'allowed_idea_groups')]
    D['tech_years'] = tech
    nodes = collections.OrderedDict()
    for f in F.folder('common/tradenodes'):
        for k, v in parse(f):
            if isinstance(v, list):
                n = nodes.setdefault(k, dict(location=None, members=[], outgoing=[], inland=False, end=False))
                if get(v, 'location'): n['location'] = int(get(v, 'location'))
                n['members'] += ints(get(v, 'members', []))
                n['outgoing'] += [get(x, 'name') for a, x in v if a == 'outgoing']
                n['inland'] = get(v, 'inland') == 'yes'; n['end'] = get(v, 'end') == 'yes'
    D['trade_nodes'] = nodes
    for key, folder in (('colonial_regions', 'common/colonial_regions'), ('trade_companies', 'common/trade_companies')):
        out = collections.OrderedDict()
        for f in F.folder(folder):
            for k, v in parse(f):
                if isinstance(v, list): out[k] = ints(get(v, 'provinces', []))
        D[key] = out
    ideas = collections.OrderedDict()
    for f in F.folder('common/ideas'):
        for k, v in parse(f):
            if isinstance(v, list):
                ideas[k] = dict(category=get(v, 'category'), free=get(v, 'free') == 'yes', trigger=get(v, 'trigger'), ai_will_do=get(v, 'ai_will_do'),
                                ideas=[a for a, b in v if isinstance(b, list) and a not in
                                       ('start', 'bonus', 'trigger', 'ai_will_do', 'potential')])
    D['idea_groups'] = ideas
    return D


# ---------------------------------------------------------------------------------------------------- history
def flatten(block, start):
    """entries of a history file in the order the game applies them: undated ones, then the date blocks up to start"""
    out = [(None, k, v) for k, v in block if not (k and DATE.match(k) and isinstance(v, list))]
    dated = [(date(k), n, v) for n, (k, v) in enumerate(block) if k and DATE.match(k) and isinstance(v, list)]
    for d, n, v in sorted(dated, key=lambda x: (x[0], x[1])):
        if d <= start:
            out += [(d, k, x) for k, x in v]
    return out


def modifier_entry(v):
    if not isinstance(v, list):
        return dict(name=v, duration=-1)
    return dict(name=get(v, 'name'), duration=int(float(get(v, 'duration', '-1'))), hidden=get(v, 'hidden') == 'yes')


NUM = ('base_tax', 'base_production', 'base_manpower', 'unrest', 'native_size', 'native_ferocity', 'native_hostileness',
       'extra_cost', 'citysize', 'center_of_trade', 'add_nationalism', 'set_local_autonomy')
NATIONALISM = dict(MIN=-30000, MAX=30000)            # defines, set by build()
SETTER = ('owner', 'controller', 'culture', 'religion', 'trade_goods', 'capital', 'hre', 'is_city', 'tribal_owner')


def load_provinces(F, D, start):
    files = collections.defaultdict(list)
    for f in F.folder('history/provinces'):
        m = re.match(r'\d+', os.path.basename(f))
        if m: files[int(m[0])].append(f)
    buildings = set(D['buildings'])
    globals_ = collections.OrderedDict()
    out = {}
    for pid, fs in files.items():
        p = dict(owner=None, controller=None, culture=None, religion=None, trade_goods=None, capital=None, hre=False, is_city=False,
                 cores=[], territorial_cores=[], claims=[], permanent_claims=[], buildings=[], flags=[], vars=collections.OrderedDict(),
                 modifiers=[], triggered_modifiers=[], discovered_by=[], base_tax=0, base_production=0, base_manpower=0, effects=[])
        p['owner_history'] = []
        for f in fs:
            for d, k, v in flatten(parse(f), start):
                if k in NUM:
                    p[k] = fx(v)
                    if k == 'add_nationalism': p[k] = min(NATIONALISM['MAX'], max(NATIONALISM['MIN'], p[k]))
                elif k == 'owner':                       # a new owner takes the control too
                    v = None if v == '---' else v
                    p['owner'] = p['controller'] = v; p['owner_history'].append((d or (0, 0, 0), v))
                elif k == 'controller': p[k] = None if v == '---' else v
                elif k in ('hre', 'is_city'): p[k] = v == 'yes'
                elif k in SETTER: p[k] = v
                elif k == 'add_core':
                    if v not in p['cores']: p['cores'].append(v)
                elif k == 'remove_core':
                    if v in p['cores']: p['cores'].remove(v)
                elif k == 'add_territorial_core': p['territorial_cores'].append(v); p['cores'].append(v) if v not in p['cores'] else None
                elif k == 'add_claim': p['claims'].append(v)
                elif k == 'add_permanent_claim': p['permanent_claims'].append(v)
                elif k == 'discovered_by': p['discovered_by'].append(v)
                elif k == 'set_province_flag':
                    if v not in p['flags']: p['flags'].append(v)
                elif k == 'clr_province_flag':
                    if v in p['flags']: p['flags'].remove(v)
                elif k == 'set_key':
                    if get(v, 'value') is None: p['effects'].append((d, k, v))
                    else: p['vars'][get(v, 'lhs')] = fx(get(v, 'value'))
                elif k in ('add_permanent_province_modifier', 'add_province_modifier'):
                    m = modifier_entry(v); m['permanent'] = k == 'add_permanent_province_modifier'
                    if m['name'] not in [x['name'] for x in p['modifiers']]: p['modifiers'].append(m)
                elif k == 'add_province_triggered_modifier': p['triggered_modifiers'].append(v)
                elif k in ('rename_capital', 'change_province_name'): p[k] = v
                elif k == 'save_global_event_target_as': globals_[v] = pid
                elif k in ('revolt',): p['revolt'] = {a: b for a, b in v} if isinstance(v, list) else None
                elif k in buildings:
                    if v == 'yes' and k not in p['buildings']: p['buildings'].append(k)
                    elif v != 'yes' and k in p['buildings']: p['buildings'].remove(k)
                elif k is None: UNSUPPORTED['province bare token'] += 1
                else:
                    p['effects'].append((d, k, v)); UNSUPPORTED['province ' + k] += 1
        out[pid] = p
    return out, globals_


# values of a country before its history file; seen on the 399 countries of the save that do not exist. Stability starts at 0:
# Modi_Birth of the POP_Init files shows it for 695 of 698 countries; the +1 of a played save comes from "Play" (POP_StartUp.019)
START_SCALARS = dict(stability=0, treasury=50000, legitimacy=100000, republican_tradition=100000, devotion=100000, horde_unity=100000,
                     corruption=0, war_exhaustion=0, prestige=5000, meritocracy=0, army_tradition=0, navy_tradition=0, piety=0)
SCALAR_ADD = {'add_stability': ('stability', -3000, 3000), 'add_corruption': ('corruption', 0, 100000), 'add_prestige': ('prestige', -100000, 100000),
              'add_legitimacy': ('legitimacy', 0, 100000), 'add_war_exhaustion': ('war_exhaustion', 0, 20000),
              'add_horde_unity': ('horde_unity', 0, 100000), 'add_army_tradition': ('army_tradition', 0, 100000),
              'add_navy_tradition': ('navy_tradition', 0, 100000), 'add_piety': ('piety', -1000, 1000), 'add_treasury': ('treasury', -10**9, 10**9)}


def add_reform(D, c, r):
    """the reform's `effect` runs when the country already has another reform of the same level or one of a later level of its government"""
    gv = D['governments'].get(c['government'])
    level = {x: n for n, (_l, rs) in enumerate(gv['levels']) for x in rs} if gv else {}
    at, held = level.get(r, -1), None
    later = [x for x in c['reforms'] if level.get(x, -1) >= at]
    for x in c['reforms']:
        if level.get(x, -1) == at: held = x
    c['reforms'].append(r)
    if at < 0 or not later or held == r: return
    for k, v in D['reform_effects'].get(r) or []:
        for a, b in (v if k == 'hidden_effect' else [(k, v)]):
            if a == 'set_key' and get(b, 'value') is not None: c['vars'][get(b, 'lhs')] = fx(get(b, 'value'))
            else: UNSUPPORTED[f'effect of {r} in a history file: {a}'] += 1


def load_countries(F, D, start):
    tags = collections.OrderedDict((('---', None), ('REB', None), ('PIR', None), ('NAT', None)))
    for f in F.folder('common/country_tags'):
        for k, v in parse(f):
            if k and not isinstance(v, list): tags[k] = v
    hist = {}
    for f in F.folder('history/countries'):
        hist.setdefault(os.path.basename(f)[:3], []).append(f)
    globals_ = collections.OrderedDict()
    out = collections.OrderedDict()
    for i, (t, cf) in enumerate(tags.items()):
        c = dict(index=i, government=None, reforms=[], government_rank=None, tech_group=None, unit_type=None, primary_culture=None,
                 religion=None, capital=None, accepted_cultures=[], flags=[], modifiers=[], vars=collections.OrderedDict(), absolutism=0,
                 mercantilism=None, monarch=None, heir=None, queen=None, historical_friends=[], historical_rivals=[], leaders=[], effects=[],
                 historical_idea_groups=[], scalars=dict(START_SCALARS), techs=[0, 0, 0])
        if cf:
            c['historical_idea_groups'] = items(get(parse(F.one('common/' + cf)), 'historical_idea_groups', []))
        for f in hist.get(t, []):
            for d, k, v in flatten(parse(f), start):
                if k in ('government', 'primary_culture', 'religion', 'unit_type', 'national_focus', 'religious_school', 'secondary_religion'): c[k] = v
                elif k == 'technology_group': c['tech_group'] = v
                elif k in ('government_rank', 'capital', 'set_capital', 'fixed_capital'): c[k.replace('set_', '')] = int(v)
                elif k == 'mercantilism': c[k] = fx(v)
                elif k == 'add_government_reform':
                    add_reform(D, c, v)
                elif k == 'add_absolutism': c['absolutism'] = min(100000, max(0, c['absolutism'] + fx(v)))
                elif k in ('add_adm_tech', 'add_dip_tech', 'add_mil_tech'):
                    c['techs'][('adm', 'dip', 'mil').index(k[4:7])] += int(v)
                elif k in SCALAR_ADD:
                    n, lo, hi = SCALAR_ADD[k]; c['scalars'][n] = min(hi, max(lo, c['scalars'][n] + fx(v)))
                elif re.match(r'Stab_(Add|Subtract)\d$', k or '') and v == 'yes':
                    c['scalars']['stability'] = min(3000, max(-3000, c['scalars']['stability'] + (1 if 'Add' in k else -1) * int(k[-1]) * 1000))
                elif k == 'add_accepted_culture': c['accepted_cultures'] += [v] if v not in c['accepted_cultures'] else []
                elif k == 'remove_accepted_culture': c['accepted_cultures'] = [x for x in c['accepted_cultures'] if x != v]
                elif k == 'set_country_flag': c['flags'].append(v) if v not in c['flags'] else None
                elif k == 'clr_country_flag': c['flags'] = [x for x in c['flags'] if x != v]
                elif k == 'set_key' and get(v, 'value') is not None: c['vars'][get(v, 'lhs')] = fx(get(v, 'value'))
                elif k in ('add_country_modifier', 'add_ruler_modifier'): c['modifiers'].append(modifier_entry(v))
                elif k == 'remove_country_modifier': c['modifiers'] = [m for m in c['modifiers'] if m['name'] != v]
                elif k == 'decision': pass                               # its effect runs with the first scripts
                elif k == 'historical_friend': c['historical_friends'].append(v)
                elif k == 'historical_rival': c['historical_rivals'].append(v)
                elif k == 'elector': c['elector'] = v == 'yes'
                elif k in ('monarch', 'heir', 'queen'):
                    if isinstance(v, list):
                        r = {a.lower(): b for a, b in v if a and not isinstance(b, list)}
                        r['date'] = d; r['personalities'] = []
                        c[k] = r
                        if k == 'monarch': c['heir'] = c['queen'] = None
                        c['last_character'] = k
                elif k in ('add_ruler_personality', 'add_heir_personality', 'add_queen_personality'):
                    who = {'add_ruler_personality': 'monarch', 'add_heir_personality': 'heir', 'add_queen_personality': 'queen'}[k]
                    if c[who]: c[who]['personalities'].append(v if not isinstance(v, list) else get(v, 'personality'))
                elif k == 'clear_scripted_personalities':
                    if c['monarch']: c['monarch']['personalities'] = []
                elif k == 'leader': c['leaders'].append({a: b for a, b in v if not isinstance(b, list)})
                elif k == 'save_global_event_target_as': globals_[v] = t
                elif k == 'historical_neutral': pass
                elif k is None: UNSUPPORTED['country bare token'] += 1
                else:
                    c['effects'].append((d, k, v)); UNSUPPORTED['country ' + k] += 1
        out[t] = c
    return out, globals_


def load_relations(F, start):
    rel, emperor, celestial = [], [], []
    for f in F.folder('history/diplomacy'):
        for k, v in parse(f):
            if k and DATE.match(k):
                for a, b in v:
                    if a == 'emperor': emperor.append((date(k), b))
                    elif a == 'celestial_emperor': celestial.append((date(k), b))
                    else: UNSUPPORTED['diplomacy dated ' + str(a)] += 1
            elif isinstance(v, list) and k:
                s, e = date(get(v, 'start_date', '1.1.1')), date(get(v, 'end_date', '9999.1.1'))
                if s <= start < e:
                    rel.append(dict(kind=k, first=get(v, 'first'), second=get(v, 'second'), subject_type=get(v, 'subject_type'),
                                    start=s, end=e, file=os.path.basename(f), members=items(v) or None))
    wars = []
    for f in F.folder('history/wars'):
        b = parse(f); att, dfn, begun = [], [], None
        for d, v in sorted(((date(k), v) for k, v in b if k and DATE.match(k)), key=lambda x: x[0]):
            if d > start: break
            for a, x in v:
                if a == 'add_attacker': att.append(x); begun = begun or d
                elif a == 'add_defender': dfn.append(x); begun = begun or d
                elif a == 'rem_attacker' and x in att: att.remove(x)
                elif a == 'rem_defender' and x in dfn: dfn.remove(x)
        wars.append(dict(name=get(b, 'name'), attackers=att, defenders=dfn, active=bool(att and dfn), file=os.path.basename(f),
                         last_change=begun))
    last = lambda x: sorted((e for e in x if e[0] <= start), key=lambda e: e[0])[-1][1] if any(e[0] <= start for e in x) else None
    return dict(relations=rel, wars=wars, emperor=last(emperor), celestial_emperor=last(celestial))


def replay_owners(P):
    """country -> owned provinces in the engine's order (every_owned_province): first the undated owners of all provinces in
    id order, then province by province its dated owners; a gained province goes to the end of the new owner's list"""
    ev = sorted((d != (0, 0, 0), i, n, o) for i, p in P.items() for n, (d, o) in enumerate(p['owner_history']))
    lists, cur = collections.defaultdict(list), {}
    for d, i, n, o in ev:
        if cur.get(i) == o: continue
        if cur.get(i): lists[cur[i]].remove(i)
        cur[i] = o
        if o: lists[o].append(i)
    return lists


class Triggers:
    """country triggers used by the national idea groups; unknown ones count as false and are listed"""
    def __init__(self, S, F):
        self.S, self.unknown = S, collections.Counter()
        self.scripted = {k: v for f in F.folder('common/scripted_triggers') for k, v in parse(f) if isinstance(v, list)}

    def all(self, b, t): return all(self.one(k, v, t) for k, v in b if k)

    def one(self, k, v, t):
        S, c = self.S, self.S['countries'][t]; D = S['defs']
        if k == 'AND': return self.all(v, t)
        if k == 'OR': return any(self.one(a, b, t) for a, b in v if a)
        if k == 'NOT': return not any(self.one(a, b, t) for a, b in v if a)       # NOT = none of them
        if k == 'always': return v == 'yes'
        if k == 'tag': return t == v
        if k == 'primary_culture': return c['primary_culture'] == v
        if k == 'culture_group': return D['culture_group'].get(c['primary_culture']) == v
        if k == 'religion': return c['religion'] == v
        if k == 'religion_group': return D['religion_group'].get(c['religion']) == v
        if k == 'government': return c['government'] == v
        if k == 'technology_group': return c['tech_group'] == v
        if k == 'government_rank': return (c['government_rank'] or 1) >= int(v)
        if k == 'has_country_flag': return v in c['flags']
        if k == 'has_reform': return v in c['reform_stack']
        if k == 'has_government_attribute': return v in c['government_attributes']
        if k in ('is_nomad', 'is_tribal'): return c[k] == (v == 'yes')
        if k == 'exists': return S['countries'].get(v, c)['exists'] if v not in ('yes', 'no') else c['exists'] == (v == 'yes')
        if k in ('is_colonial_nation', 'is_client_nation', 'is_former_colonial_nation', 'is_revolutionary'): return v == 'no'
        if k == 'is_subject': return bool(c['overlord']) == (v == 'yes')
        if k == 'has_idea_group': return v in [g for g, _ in c.get('ideas', [])]
        if k == 'num_of_ports': return sum(S['map']['provinces'][i]['has_port'] for i in c['owned']) >= int(v)
        if k == 'num_of_cities': return len(c['owned']) >= int(v)
        if k in ('adm_tech', 'dip_tech', 'mil_tech'): return c[k] >= int(v)
        if k == 'is_subject_of_type': return c['subject_type'] == v
        if k == 'capital_scope':
            q = S['map']['provinces'].get(c['capital'])
            return bool(q) and all(q.get(a) == b if a in ('continent', 'region', 'area', 'superregion', 'colonial_region') else self.miss(a) for a, b in v)
        if k in self.scripted and v in ('yes', 'no'): return self.all(self.scripted[k], t) == (v == 'yes')
        return self.miss(k)

    def decide(self, b, t, op='&', scope=None):
        """True / False / None (cannot be decided here); & all, | any, ! none. scope = province of a capital_scope"""
        r = op != '|'
        for k, v in b:
            if not k or k == 'tooltip': continue
            if k in ('AND', 'custom_trigger_tooltip', 'hidden_trigger'): x = self.decide(v, t, '&', scope)
            elif k in ('OR', 'NOT'): x = self.decide(v, t, '|' if k == 'OR' else '!', scope)
            elif k == 'capital_scope' and scope is None: x = self.decide(v, t, '&', self.S['countries'][t]['capital'])
            elif scope is not None: x = self.province(k, v, scope)
            else:
                old = self.unknown.copy(); x = self.one(k, v, t)
                if self.unknown != old: self.unknown, x = old, None
            if op == '!' and x is not None: x = not x
            if op == '|':
                if x: return True
                if x is None: r = None
            else:
                if x is False: return False
                if x is None: r = None
        return r

    def province(self, k, v, i):
        S = self.S; p, q = S['provinces'].get(i), S['map']['provinces'].get(i)
        if not p: return None
        if k == 'always': return v == 'yes'
        if k in ('area', 'region', 'superregion', 'continent'): return q[k] == v
        if k == 'province_group': return v in q['groups']
        if k == 'check_key' and get(v, 'value'): return p['vars'].get(get(v, 'lhs'), 0) >= fx(get(v, 'value'))
        return None

    def weight(self, b, t):
        if not b: return 1.0
        w = float(get(b, 'factor', '1'))
        for k, v in b:
            if k == 'modifier' and self.all([x for x in v if x[0] != 'factor'], t): w *= float(get(v, 'factor', '1'))
        return w

    def miss(self, k): self.unknown[k] += 1; return False


class ProvinceTriggers:
    """province triggers of the institutions' history blocks"""
    def __init__(self, S): self.S, self.unknown = S, collections.Counter()

    def all(self, b, i): return all(self.one(k, v, i) for k, v in b if k)

    def one(self, k, v, i):
        S = self.S; p, q = S['provinces'][i], S['map']['provinces'][i]
        if k == 'AND': return self.all(v, i)
        if k == 'OR': return any(self.one(a, b, i) for a, b in v if a)
        if k == 'NOT': return not any(self.one(a, b, i) for a, b in v if a)
        if k == 'always': return v == 'yes'
        if k == 'is_year': return S['start_date'][0] >= int(v)
        if k in ('area', 'region', 'superregion', 'continent'): return q[k] == v
        if k == 'province_id': return i == int(v)
        if k == 'owned_by': return p['owner'] == v
        if k == 'culture': return p['culture'] == v
        if k == 'culture_group': return S['defs']['culture_group'].get(p['culture']) == v
        if k == 'religion': return p['religion'] == v
        if k == 'religion_group': return S['defs']['religion_group'].get(p['religion']) == v
        if k == 'has_port': return q['has_port'] == (v == 'yes')
        # the blocks are evaluated before the history sets any variable: 27 capitals with Prov_TRPow >= 12 have Legalism in the sim
        if k == 'check_key' and get(v, 'value'): return 0 >= fx(get(v, 'value'))
        self.unknown[k] += 1; return False


def problems(S, F):
    """names used by the history that the mod does not define (the game drops them)"""
    D = S['defs']; bad = collections.Counter()
    mods = {k for f in F.folder('common/event_modifiers') + F.folder('common/static_modifiers') for k, v in parse(f) if isinstance(v, list)}
    keys = {l.split(':', 1)[0].strip() for l in read(os.path.join(F.src, 'keys.txt')).splitlines() if ':' in l}
    for p in S['provinces'].values():
        for m in p['modifiers']:
            if m['name'] not in mods: bad['undefined modifier ' + str(m['name'])] += 1
        for k in p['vars']:
            if k not in keys: bad['undefined key ' + k] += 1
        for k, db in (('culture', D['culture_group']), ('religion', D['religion_group']), ('trade_goods', D['trade_goods'])):
            if p[k] and p[k] not in db and p[k] != 'unknown': bad['undefined %s %s' % (k, p[k])] += 1
        for t in p['cores'] + [p['owner'], p['controller']]:
            if t and t not in S['countries']: bad['undefined tag ' + t] += 1
    for c in S['countries'].values():
        for m in c['modifiers']:
            if m['name'] not in mods: bad['undefined modifier ' + str(m['name'])] += 1
        for r in c['reforms']:
            if r not in D['reform_attributes']: bad['undefined reform ' + r] += 1
    return dict(bad)


def derive(S, F):
    """what the engine derives from the history before any script runs"""
    C, P, D, M = S['countries'], S['provinces'], S['defs'], S['map']
    lists = replay_owners(P)
    for t, c in C.items():
        c.update(owned=lists.get(t, []), core_of=[], controlled=[], subjects=[], overlord=None, subject_type=None, allies=[], at_war=False)
        c['exists'] = bool(c['owned'])
    for c in C.values(): c['history_cultures'] = len(c['accepted_cultures'])
    for i in sorted(P):
        p = P[i]
        p['is_city'] = p['owner'] is not None
        if p['controller'] in C: C[p['controller']]['controlled'].append(i)
        for t in p['cores']:
            if t in C: C[t]['core_of'].append(i)
        if p['owner'] and p['controller'] == 'REB': p['occupied_by_rebels'] = True
    for t, c in C.items():
        h = c['capital']; c['history_capital'] = h; c['capital_rule'] = 'history'
        if not c['capital'] or P.get(h, {}).get('owner') == t and t not in CAPITAL_MOVED: continue
        m = CAPITAL_MOVED.get(t)
        if m and (not c['exists'] or P.get(m, {}).get('owner') == t): c['capital'], c['capital_rule'] = m, 'observed'
        elif c['exists'] and P.get(h, {}).get('owner') != t:
            dev = lambda i: sum(P[i][k] for k in ('base_tax', 'base_production', 'base_manpower'))
            c['capital'] = max(c['owned'], key=lambda i: (P[i]['culture'] == c['primary_culture'], dev(i), -i)); c['capital_rule'] = 'GUESS'
    order = {t: n for n, t in enumerate(C)}
    for r in S['relations']['relations']:
        a, b = r['first'], r['second']
        if a not in C or b not in C or not C[a]['exists'] or not C[b]['exists']: continue
        if r['kind'] in ('dependency', 'vassal', 'union', 'march'):
            C[a]['subjects'].append(b); C[b]['overlord'] = a
            C[b]['subject_type'] = r['subject_type'] or {'vassal': 'vassal', 'union': 'personal_union', 'march': 'march'}.get(r['kind'])
        elif r['kind'] == 'alliance': C[a]['allies'].append(b); C[b]['allies'].append(a)
    for w in S['relations']['wars']:
        for k in ('attackers', 'defenders'): w[k] = [t for t in w[k] if t in C and C[t]['exists']]
        w['active'] = bool(w['attackers'] and w['defenders'])
        if w['active']:
            for t in w['attackers'] + w['defenders']: C[t]['at_war'] = True
    # autonomy of a new game: cores, culture, religion group; a value of the history replaces it
    emperor = S['relations'].get('emperor')
    for t, c in C.items():
        for i in c['owned']:
            p = P[i]
            if p.get('set_local_autonomy'): continue
            core, group = t in p['cores'], D['culture_group'].get(p['culture'])
            empire = ((c['government_rank'] or 0) >= 6 or t == emperor) and group and group == D['culture_group'].get(c['primary_culture'])
            faith = D['religion_group'].get(p['religion'])
            p['set_local_autonomy'] = (2000 * (len(p['cores']) - core) + (0 if core else 30000)
                                       + (0 if p['culture'] == c['primary_culture'] else 5000 if p['culture'] in c['accepted_cultures'] or empire else 10000)
                                       + (0 if faith and faith == D['religion_group'].get(c['religion']) else 10000))
    TT = Triggers(S, F)
    for t, c in C.items():
        c['subjects'].sort(key=order.get)                                        # every_subject_country: country order
        g = D['tech_groups'].get(c['tech_group'])
        lvl = int(g.get('start_level', 0)) if g else 0
        c['adm_tech'], c['dip_tech'], c['mil_tech'] = (lvl + x for x in c['techs'])
        if t in CULTURES_DROPPED and c['exists']: c['accepted_cultures'] = c['accepted_cultures'][:len(c['accepted_cultures']) - CULTURES_DROPPED[t]]
        # reform stack: the basic reform, one reform per level (the last one added wins), then reforms of no level
        gv = D['governments'].get(c['government']); c['reform_stack'] = []
        if gv:
            level = {r: n for n, (l, rs) in enumerate(gv['levels']) for r in rs}
            slot, extra = [''] * len(gv['levels']), []
            for r in c['reforms']:
                if r in level: slot[level[r]] = r
                elif r not in extra: extra.append(r)
            c['reform_stack'] = [gv['basic_reform']] + slot + extra
        def attributes():
            att = {a for r in c['reform_stack'] for a, v in D['reform_attributes'].get(r, {}).items() if v == 'yes'}
            c['government_attributes'] = sorted(att); c['is_nomad'] = 'nomad' in att; c['is_tribal'] = c['government'] == 'tribal'
            return att
        att = attributes(); c['lost_reforms'] = []
        # the game takes away a reform whose potential or trigger does not hold (Identity1 and 2 of settled
        # tribes: NM_Ratio of the capital; Horde_Monarchy of CHU; as in the save)
        for n, r in enumerate(c['reform_stack']):
            if n and r and c['exists'] and any(b and TT.decide(b, t) is False for b in D['reform_triggers'].get(r, ())):
                c['lost_reforms'].append(r); c['reform_stack'][n] = ''; att = attributes()
        sc = c['scalars']                                                        # only the one its government uses exists
        if 'nomad' in att or 'monarchy' not in att: sc['legitimacy'] = 0
        if 'nomad' not in att: sc['horde_unity'] = 0
        if 'republic' not in att: sc['republican_tradition'] = 0
        if 'has_devotion' not in att: sc['devotion'] = 0
    T = Triggers(S, F)
    groups = [(k, v) for k, v in D['idea_groups'].items() if v['free'] and k != 'default_ideas']
    for t, c in C.items():
        if not c['government']: c['ideas'] = []; continue
        nat = next((k for k, v in groups if v['trigger'] is not None and T.all(v['trigger'], t)), 'default_ideas')
        n = sum(1 for lv in D['idea_slot_techs'] if lv <= c['adm_tech'])
        # the AI fills its slots from the historical groups: the first one that is allowed (trigger, ai_will_do not 0) and of a
        # category it does not have yet; if there is none, the first one left
        left, own = [g for g in dict.fromkeys(c['historical_idea_groups']) if g in D['idea_groups']], []
        while left and len(own) < n:
            c['ideas'] = [(g, 7) for g in own]
            IG = D['idea_groups']; cat = {IG[g]['category'] for g in own}
            ok = [g for g in left if (IG[g]['trigger'] is None or T.all(IG[g]['trigger'], t)) and T.weight(IG[g]['ai_will_do'], t)]
            pick = next((g for g in ok if IG[g]['category'] not in cat), None) or left[0]
            own.append(pick); left.remove(pick)
        # ideas: 7 at tech 6, 11 at tech 8, all 14 from 11 on (observed; 2 per tech level in between assumed)
        total = max(0, 2 * c['adm_tech'] - 5); full = len(D['idea_groups'][nat]['ideas']) if nat in D['idea_groups'] else 0
        c['ideas'] = [(nat, full if total >= 7 else 0)]
        for g in own: c['ideas'].append((g, min(7, total))); total -= min(7, total)
    for t, c in C.items():                                                       # +2 for each accepted culture of the history
        if c['government']: c['scalars']['prestige'] = min(100000, c['scalars']['prestige'] + 2000 * c['history_cultures'])
    PT = ProvinceTriggers(S)
    for i, p in P.items():
        p['institutions'] = [n for n, b in D['institution_history'].items() if b and M['provinces'][i]['kind'] == 'land' and PT.all(b, i)]
    # a country has embraced what is present in provinces with a tenth of its development (719 of 719 countries)
    dev = lambda i: P[i]['base_tax'] + P[i]['base_production'] + P[i]['base_manpower']
    for c in C.values():
        total = sum(map(dev, c['owned']))
        c['embraced'] = [n for n in D['institutions'] if any(n in P[i]['institutions'] for i in c['owned']) and 10 * sum(dev(i) for i in c['owned'] if n in P[i]['institutions']) >= total]
    S['unknown_triggers'] = dict(T.unknown); S['unknown_province_triggers'] = dict(PT.unknown)
    S['problems'] = problems(S, F)
    node = {}
    for n, v in D['trade_nodes'].items():
        for i in v['members']: node.setdefault(i, n)
    cr = {i: k for k, v in D['colonial_regions'].items() for i in v}; tc = {i: k for k, v in D['trade_companies'].items() for i in v}
    for i, q in M['provinces'].items(): q['trade_node'], q['colonial_region'], q['trade_company_region'] = node.get(i), cr.get(i), tc.get(i)


def build(src, vanilla=VANILLA, start=None):
    F = Files(src, vanilla)
    if start is None:
        m = None
        for f in [F.one('common/defines.lua')] + [os.path.join(b, 'common/defines', n) for b in (vanilla, src)
                                                  for n in sorted(os.listdir(os.path.join(b, 'common/defines'))) if n.endswith('.lua')]:
            m = re.findall(r'^\s*(?:NDefines\.NGame\.)?START_DATE\s*=\s*"([\d.]+)"', read(f), re.M) or m
        start = date(m[-1])
    for f in [F.one('common/defines.lua')] + [os.path.join(b, 'common/defines', n) for b in (vanilla, src) if os.path.isdir(os.path.join(b, 'common/defines'))
                                              for n in sorted(os.listdir(os.path.join(b, 'common/defines'))) if n.endswith('.lua')]:
        for k, v in re.findall(r'^\s*(?:NDefines\.\w+\.)?(MIN|MAX)_NATIONALISM\s*=\s*(-?\d+)', read(f), re.M): NATIONALISM[k] = int(v) * 1000
    S = dict(start_date=start, map=load_map(F), defs=load_defs(F))
    S['provinces'], g1 = load_provinces(F, S['defs'], start)
    S['countries'], g2 = load_countries(F, S['defs'], start)
    S['relations'] = load_relations(F, start)
    S['global_event_targets'] = dict(provinces=dict(g1), countries=dict(g2))
    derive(S, F)
    S['unsupported'] = dict(UNSUPPORTED)
    return S


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--src'); ap.add_argument('--ref'); ap.add_argument('--repo'); ap.add_argument('--work')
    ap.add_argument('--vanilla', default=VANILLA); ap.add_argument('--out', required=True); ap.add_argument('--json')
    ap.add_argument('--compare'); ap.add_argument('--report')
    a = ap.parse_args()
    if a.ref:
        dst = os.path.join(a.work, re.sub(r'\W+', '_', a.ref)); a.src = os.path.join(dst, 'MEIOUandTaxes1/src')
        if not os.path.isdir(a.src):
            os.makedirs(dst, exist_ok=True); r = 'MEIOUandTaxes1/src/'
            g = subprocess.Popen(['git', '-C', a.repo, 'archive', a.ref] + [r + x for x in ('common', 'map', 'history', 'keys.txt', 'descriptor.mod')],
                                 stdout=subprocess.PIPE)
            subprocess.check_call(['tar', 'x', '-C', dst], stdin=g.stdout)
            if g.wait(): raise SystemExit('git archive failed')
    S = build(a.src, a.vanilla)
    with open(a.out, 'wb') as f: pickle.dump(S, f)
    if a.json:
        with open(a.json, 'w') as f: json.dump(S, f, default=str)
    print('provinces', len(S['provinces']), 'countries', len(S['countries']), 'existing', sum(c['exists'] for c in S['countries'].values()))
    print('not interpreted (kept in effects):', S['unsupported'])
    print('undefined names:', S['problems'])
    print('capitals not from the history:', {t: (c['history_capital'], c['capital'], c['capital_rule']) for t, c in S['countries'].items()
                                             if c['exists'] and c['capital_rule'] != 'history'})
    if a.compare:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from startstate_compare import compare
        compare(S, a.src, a.compare, a.report)


if __name__ == '__main__':
    main()
