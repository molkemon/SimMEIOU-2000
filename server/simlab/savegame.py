"""Saved games of EU4. A save of a MEIOU campaign becomes a run like any other, only without courses over the iterations: the variables of all
provinces and countries at its date, and what the game keeps of the past (who owned a province when, and its faith and culture).

  saves()          the save games of this machine, the newest first
  peek()           date, country and mods of a file, from its head
  import_save()    the whole file as a result (ENGINE-PROTOCOL.md) with politics.json beside it (work.py save, a process of its own)

A save is only read. It holds the codes of the variables, not their names, so it needs keys.txt of a version of MEIOU that fits: fit()."""
import json, lzma, os, re, zipfile, zlib
from hashlib import sha256
from pathlib import Path

import numpy as np

from .setup import GAME, STEAM_ID, folders, is_dir, steam_folders

FORMAT = 2                          # raise when what import_save() writes changes: old results are made again
MOST_FILE, MOST_TEXT = 600 << 20, 1200 << 20        # MEIOU: 70 MB packed or 240 MB, 260 MB of text
HEAD, START = 200_000, 40 << 20                     # bytes that hold date and mods, and those that hold enough provinces to tell the version
NONE = np.iinfo(np.int32).min
FIELDS = ('owner', 'controller', 'culture', 'religion', 'local_autonomy')
PAST = ('owner', 'religion', 'culture')
DATE = re.compile(r'(\d{1,4})\.(\d{1,2})\.(\d{1,2})\Z')


class Unreadable(Exception):
    """says why, for the person who chose the file"""


def day(text):
    """1454.1.11 -> 14540111, a number that sorts"""
    m = DATE.match(text)
    return int(m[1]) * 10000 + int(m[2]) * 100 + int(m[3]) if m and 1 <= int(m[2]) <= 12 and 1 <= int(m[3]) <= 31 else None


# ---- the files of this machine
def places():
    """{name: folder} where EU4 keeps its saves, one per installed game. The Windows version comes first: it is the one that is used by default"""
    home, own = Path.home(), Path('Paradox Interactive') / GAME / 'save games'
    out = [('Windows (Proton)', s / f'steamapps/compatdata/{STEAM_ID}/pfx/drive_c/users/steamuser/Documents' / own) for s in steam_folders()]
    out += [('Documents', home / 'Documents' / own), ('OneDrive', home / 'OneDrive' / 'Documents' / own), ('Linux', home / '.local/share' / own),
            ('Linux (Flatpak)', home / '.var/app/com.valvesoftware.Steam/.local/share' / own)]
    seen, known = {}, set()
    for name, p in out:
        if is_dir(p) and (real := os.path.realpath(p)) not in known:
            known.add(real)
            n = sum(k.split(' #')[0] == name for k in seen)
            seen[f'{name} #{n + 1}' if n else name] = p
    return seen


def saves(where=None, most=300):
    """[{path, name, install, folder, bytes, time, auto}], the newest first, also from folders one level below; at most so many of each installed game"""
    out = []
    for install, top in (places() if where is None else where).items():
        mine = []
        for d in (top, *folders(top)):
            try:
                rows = list(os.scandir(d))
            except OSError:
                continue
            for f in rows:
                try:
                    if f.name.lower().endswith('.eu4') and f.is_file():
                        st = f.stat()
                        mine.append({'path': f.path, 'name': f.name[:-4], 'install': install, 'folder': '' if d == top else d.name, 'bytes': st.st_size, 'time': st.st_mtime, 'auto': is_auto(f.name)})
                except OSError:
                    continue
        out += sorted(mine, key=lambda s: -s['time'])[:most]
    return sorted(out, key=lambda s: -s['time'])


def is_auto(name):
    return bool(re.match(r'(old(er)?_)?autosave|.*_Backup\.eu4\Z', name, re.I))


def text_of(path, part, most=None):
    """the parts of a save: `meta` and `gamestate` of a zip, or the file itself"""
    try:
        with open(path, 'rb') as f:
            head = f.read(6)
            if head[:2] != b'PK':
                if head != b'EU4txt':
                    raise Unreadable('this is no saved game of EU4' if head != b'EU4bin' else 'this is an ironman save: EU4 writes those in a form that nobody else can read')
                return head + f.read(most or MOST_TEXT)
        with zipfile.ZipFile(path) as z:
            if z.getinfo(part).file_size > MOST_TEXT:
                raise Unreadable('this file is too large')
            with z.open(part) as f:
                data = f.read(most or MOST_TEXT)
    except (zipfile.BadZipFile, KeyError, EOFError, zlib.error, lzma.LZMAError, RuntimeError, NotImplementedError, ValueError):       # also with a password
        raise Unreadable('this file is damaged or no saved game of EU4. If the game is saving right now, try again in a moment') from None
    if data[:6] == b'EU4bin':
        raise Unreadable('this is an ironman save: EU4 writes those in a form that nobody else can read')
    return data


def peek(path):
    """{date, player, country, mods: [file name of the mod]} from the head of a save"""
    t = text_of(path, 'meta', HEAD).decode('cp1252', 'replace')
    one = lambda k: (re.search(rf'^{k}="?([^"\n]*)', t, re.M) or [None, None])[1]
    if not one('date') or day(one('date')) is None:
        raise Unreadable('this is no saved game of EU4')
    return {'date': one('date'), 'player': one('player'), 'country': one('displayed_country_name') or one('player'), 'mods': re.findall(r'filename="([^"\n]{1,300})"', t),
            'mod_names': re.findall(r'filename="[^"\n]*"\s*name="([^"\n]{1,200})"', t)}


def mod_folders(mods):
    """folders the game loaded the mods of a save from ("mod/x.mod" names a file beside `save games`)"""
    out = []
    for top in places().values():
        for m in mods:
            try:
                text = (top.parent / m).read_text(encoding='utf-8', errors='replace') if re.fullmatch(r'mod/[^/\\]+\.mod', m) else ''
            except OSError:
                continue
            if hit := re.search(r'^\s*path\s*=\s*"([^"]+)"', text, re.M):
                p = Path(hit[1].replace('\\', '/'))
                if os.name != 'nt' and (disk := re.match(r'([A-Za-z]):/', p.as_posix())):                             # a path of Windows inside of Proton
                    c = next((x for x in top.parents if x.name == 'drive_c'), None)
                    p = Path('/') / p.as_posix()[3:] if disk[1] in 'zZ' else c / p.as_posix()[3:] if c and disk[1] in 'cC' else p
                out.append(Path(os.path.realpath(p if p.is_absolute() else top.parent / p)))
    return list(dict.fromkeys(out))


def run_id(path):
    """the same save has the same address, wherever it lies"""
    h = sha256()
    with open(path, 'rb') as f:
        while b := f.read(1 << 22):
            h.update(b)
    return 'save' + h.hexdigest()[:14]


# ---- the text
def blocks(g, start, end, name):
    """(name, from, to) of the blocks that stand side by side between two places"""
    hits = [(m[1], m.end()) for m in re.compile(name).finditer(g, start, end)]
    for n, (k, a) in enumerate(hits):
        yield k, a, hits[n + 1][1] if n + 1 < len(hits) else end


def inside(g, name, a, b):
    """the text of a block two tabs deep"""
    i = g.find(b'\n\t\t' + name + b'={', a, b)
    if i < 0:
        return b''
    j = g.find(b'\n\t\t}', i, b)
    return g[i + len(name) + 5:j] if j > 0 else b''


class Table:
    """variables of many rows, one column for each code"""

    def __init__(self, n):
        self.at, self.known, self.v = {}, {}, np.full((n, 1024), np.nan)

    def add(self, row, text):
        parts = text.replace(b'=', b' ').split()
        codes, vals = tuple(parts[::2]), parts[1::2]
        at = self.known.get(codes)
        if at is None:                                                  # many provinces have the same variables
            at = self.known[codes] = np.array([self.at.setdefault(c, len(self.at)) for c in codes], dtype=np.intp)
            if len(self.at) > self.v.shape[1]:
                self.v = np.concatenate([self.v, np.full((len(self.v), max(1024, len(self.at) - self.v.shape[1])), np.nan)], 1)
        try:
            v = np.array(list(map(float, vals)))
        except ValueError:
            v = np.array([number(x) for x in vals])
        self.v[row, at] = v

    def columns(self, names):
        """{key: column} of the variables this version of MEIOU has, and how many it does not have"""
        have = {names[c]: n for c, n in ((k.decode('latin-1'), n) for k, n in self.at.items()) if c in names}
        return {k: self.v[:, n] for k, n in have.items()}, len(self.at) - len(have)


def number(b):
    try:
        return float(b)
    except ValueError:
        return np.nan


def sections(g):
    p, c = g.find(b'\nprovinces={'), g.find(b'\ncountries={')
    if not 0 < p < c:
        raise Unreadable('this save has no provinces or no countries')
    end = re.compile(rb'\n\}\n[a-z_]+=').search(g, c + 12)
    return p, c, end.start() if end else len(g)


def sample(g, most=60):
    """[(province, {code: value})] of some provinces with many variables: enough to see which version of MEIOU fits"""
    p, out = g.find(b'\nprovinces={'), []
    for k, a, b in blocks(g, max(p, 0), len(g), rb'\n-(\d+)=\{') if p >= 0 else ():
        parts = inside(g, b'variables', a, b).replace(b'=', b' ').split()
        if len(parts) > 100:                                             # not the sea
            out.append((int(k), {x.decode('latin-1'): number(v) for x, v in zip(parts[::2], parts[1::2])}))
            if len(out) == most:
                break
    return out


# what is true for (nearly) every settled province, with names from all over keys.txt: a version with one line more or less in the middle has
# the names after it in the wrong places
SUMS = [('Class_Total', [f'{c}_Total' for c in ('SF', 'NM', 'RE', 'NO', 'BG', 'CL')]), ('Class_Total', ['Class_Rural', 'Class_Urban', 'Class_Notables'])]
RANGES = [('Coord_X', 1, 5632), ('Coord_Y', 1, 2304), ('pv_ce', 0, 100), ('Modi_AutonomyNO', 0.5, 9), ('Land_AvgTemp', -40, 40), ('Land_PSize', 1, 9999), ('Modi_CE', 0, 3), ('TN_ProvPrc1', 0.5, 99)]
STEPS = ['Infra_Pathing', 'Infra_Harbourage', 'Infra_Amenities', 'Infra_Capitol', 'Infra_Garrison']


def fit(rows, names):
    """how well a keys.txt ({code: name}) belongs to a save, 0 to 1: the share of codes it knows, times that of the checks that hold"""
    if not rows:
        return 0.0
    code, known, good, asked = {n: c for c, n in names.items()}, 0, 0, 0
    if 'ID_Prov' not in code or 'Class_Total' not in code:
        return 0.0

    def ask(ok):
        nonlocal good, asked
        good, asked = good + bool(ok), asked + 1
    for id, v in rows:
        known += sum(c in names for c in v) / len(v)
        at = lambda n: v.get(code.get(n), 0)
        ask(at('ID_Prov') == id)
        for whole, parts in SUMS:
            if all(p in code for p in parts):
                ask(abs(sum(map(at, parts)) - at(whole)) < 0.02 + abs(at(whole)) * 0.001)
        for n, lo, hi in RANGES:
            if n in code and code[n] in v:
                ask(lo <= at(n) <= hi)
        for n in STEPS:
            if n in code and code[n] in v:
                ask(at(n) in range(8))
    return known / len(rows) * good / asked


def past(text, now):
    """{field: [[day, value], ...]} from the history of a province: how it began, and every change the game wrote down"""
    out = {f: [] for f in PAST}
    parts = re.split(r'\n\t\t\t(\d{1,4}\.\d{1,2}\.\d{1,2})=\{', text)
    for f, v in re.findall(r'\n\t\t\t(owner|religion|culture)="?([^"\n]*)', parts[0]):
        out[f].append([0, v])
    for d, body in zip(parts[1::2], parts[2::2]):
        for f, v in re.findall(r'\n\t\t\t\t(owner|religion|culture)="?([^"\n]*)', body):
            out[f].append([day(d), v])
    for f, l in out.items():
        l.sort(key=lambda x: x[0])                                      # stable: of one day the last word counts
        if now.get(f, '') != (l[-1][1] if l else ''):                   # what a script did without a word in the history: known since today only
            l.append([None, now.get(f, '')])
    return out


def renamed(owners, changes):
    """a country that takes another tag takes its land along, without a word in the history of its provinces. owners = [[province, day, tag], ...]
    by province and day, changes = [(day, old tag, new tag), ...]"""
    by = {}
    for x in owners:
        by.setdefault(x[0], []).append(x)
    for d, old, new in sorted(changes):
        for l in by.values():
            n = sum(x[1] is not None and x[1] <= d for x in l)
            if n and l[n - 1][2] == old:
                l.insert(n, [l[0][0], d, new])
    out = []
    for l in by.values():
        if len(l) > 1 and l[-1][1] is None and l[-1][2] == l[-2][2]:    # now it has a date
            l.pop()
        out += l
    return out


def read(g, names):
    """(provinces, countries, politics) of a save as text in bytes; names = {code: key}"""
    p, c, end = sections(g)
    provs = [(int(k), a, b) for k, a, b in blocks(g, p, c, rb'\n-(\d+)=\{')]
    lands = [(k.decode(), a, b) for k, a, b in blocks(g, c, end, rb'\n\t([A-Z][A-Z0-9]{2})=\{\n')]
    T, C = Table(len(provs)), Table(len(lands))
    field = re.compile(rb'\n\t\t(' + '|'.join(FIELDS).encode() + rb')="?([^"\n]*)')
    now, autonomy = {}, np.zeros(len(provs))
    history = {f: [] for f in PAST}
    for n, (id, a, b) in enumerate(provs):
        T.add(n, inside(g, b'variables', a, b))
        i = g.find(b'\n\t\thistory={', a, b)
        text = g[a:b]
        f = {}
        for k, v in field.findall(text):
            f.setdefault(k.decode(), v.decode('cp1252', 'replace'))
        now[id] = f = {k: '' if v == '---' else v for k, v in f.items()}
        autonomy[n] = number(f.get('local_autonomy', '0'))
        if i > 0:
            was = past(inside(g, b'history', i - 1, b).decode('cp1252', 'replace'), f)
            for k, l in was.items():
                history[k] += [[id, d, '' if v == '---' else v] for d, v in l]
    who, changes = {}, []
    for n, (tag, a, b) in enumerate(lands):
        C.add(n, inside(g, b'variables', a, b))
        rgb = re.compile(rb'\n\t\t\t(?:map_color|country_color)=\{\s*(\d+) (\d+) (\d+)').search(g, a, b)
        head = {k.decode(): v.decode('cp1252', 'replace') for k, v in re.compile(rb'\n\t\t(name|custom_name|capital|overlord)="?([^"\n]*)').findall(g, a, b)}
        who[tag] = {**({'color': '#%02x%02x%02x' % tuple(min(255, int(x)) for x in rgb.groups())} if rgb else {}),
                    **({'name': head['name']} if head.get('name') and not re.fullmatch(r'[A-Z][A-Z0-9]{2}(_ADJ)?', head['name']) else {}),
                    **({'overlord': head['overlord']} if head.get('overlord') else {})}
        for m in re.compile(rb'\n\t\t\t\tchanged_tag_from="?([A-Z][A-Z0-9]{2})').finditer(g, a, b):
            when = re.findall(rb'\n\t\t\t(\d{1,4}\.\d{1,2}\.\d{1,2})=\{', g[a:m.start()])
            if when:
                changes.append((day(when[-1].decode()), m[1].decode(), tag))
    history['owner'] = renamed(history['owner'], [c for c in changes if c[0]])
    (pc, lost), (cc, _) = T.columns(names), C.columns(names)
    pc['local_autonomy'] = autonomy
    politics = {'provinces': {str(id): [f.get('owner', ''), f.get('culture', ''), f.get('religion', ''), f.get('controller', '')] for id, f in now.items()}, 'countries': who, 'history': history}
    return {'ids': [id for id, *_ in provs], 'cols': pc, 'unknown': lost}, {'ids': [t for t, *_ in lands], 'cols': cc}, politics


def with_politics(static, p):
    """the map data of a version with the owners of a save"""
    now = {int(k): v for k, v in p['provinces'].items()}
    lands = {c['tag']: c for c in static['countries']}
    for tag in {v[0] for v in now.values() if v[0]} - set(lands):
        lands[tag] = {'tag': tag, 'name': p['countries'].get(tag, {}).get('name', tag)}
    return {**static, 'countries': list(lands.values()), 'provinces': [{**x, 'owner': now[x['id']][0] or None} if x['id'] in now else x for x in static['provinces']]}


def import_save(src, out, tools):
    """the file out/raw/save as a result in `out`"""
    from . import plugins
    own = plugins.tool(Path(tools), 'popinit', 'parse_keys')
    if not own:
        raise SystemExit('the reader of keys.txt is not installed')
    raw, out = Path(out) / 'raw' / 'save', Path(out)
    try:
        head, names = peek(raw), own.parse_keys((Path(src) / 'keys.txt').read_text(encoding='latin-1'))
        prov, land, politics = read(text_of(raw, 'gamestate'), names)
    except Unreadable as e:
        raise SystemExit(str(e)) from None
    if 'Class_Total' not in prov['cols']:
        raise SystemExit('this save has no population: it is not from a campaign with MEIOU and Taxes 3')
    final, at = {}, 0
    with open(out / 'data.bin', 'wb') as f:
        for scope, side in (('province', prov), ('country', land)):
            keys, cols = [], []
            for key in sorted(side['cols']):
                v = np.round(side['cols'][key] * 1000)
                if not np.nan_to_num(v).any() or np.nanmax(np.abs(v)) >= -int(NONE):
                    continue
                data = zlib.compress(np.where(np.isnan(v), NONE, v).astype('<i4').tobytes(), 1)
                f.write(data)
                keys.append(key)
                cols.append([at, len(data), 'i32z'])
                at += len(data)
            final[scope] = {'keys': keys, 'cols': cols}
    none = {'keys': [], 'iters': [], 'cols': []}
    index = {'format': 1, 'engine': 'Europa Universalis IV', 'iters': day(head['date']) // 10000, 'final': final, 'series': dict.fromkeys(('world', 'province', 'country'), none),
             'ids': {'province': prov['ids'], 'country': land['ids']}, 'summary': {}, 'warnings': []}
    (out / 'politics.json').write_text(json.dumps({**{k: head[k] for k in ('date', 'player', 'country')}, 'day': day(head['date']), **politics}, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    (out / 'index.json').write_text(json.dumps(index, separators=(',', ':')), encoding='utf-8')
