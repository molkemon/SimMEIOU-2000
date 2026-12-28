"""The key guide: MEIOU's keys sorted into classes (an industry slot, a population class, an estate ...) and its files into systems.

knobs/classes/_systems.json   {"systems": [{id, name, text, files: [regex]}], "functions": {system: [functions that belong there, wherever their file is]}, "sets": {"class": {"SF": "Peasants", ...}, "slot": "0..15", "n": "#"}}
knobs/classes/_year.json      [step]: what the game starts in which month, in order
knobs/classes/<part>.json     {"sets": {...}, "classes": [class], "files": {path: text or {system, text}}, "code": {effect, trigger or event: text}}

class   {id, name, system, scope, text, count?, sets?, fields: [field], links?: [{to, kind, text}], life?: text, group?}
        scope: province, country, both, node (a province that stands for its trade node or sector), world (the hidden country AAA), scratch
field   {key: pattern or [patterns], name, text, unit?, group?, role?, scope?}      role: id, input, state, result, display, scratch, unused
The words of a set stand in name and text as {set}: "{class}: savings" becomes "Burghers: savings".
A pattern is a key with <set> where it repeats: `Prod_S<slot>Size`, `<class>_Wealth`. "0..15" = these numbers, "#" = any number. The first class with a
key owns it. Keys nobody owns are listed as unsorted, so a new version of MEIOU never breaks the guide."""
import collections, functools, itertools, json, re

from .plugins import KNOBS

FOLDER = KNOBS / 'classes'
SCOPES = ('province', 'country', 'both', 'node', 'world', 'scratch')
ROLES = ('id', 'input', 'state', 'result', 'display', 'scratch', 'unused')
KINDS = ('has', 'part of', 'feeds', 'reads', 'sums into', 'copies', 'refers to')
HOLE = re.compile(r'<([\w-]+)>')


def values(v):
    """a set as {value: label}, or None for any number"""
    if v == '#':
        return None
    if isinstance(v, str):
        a, b = v.split('..')
        return {str(n): str(n) for n in range(int(a), int(b) + 1)}
    return {str(k): str(x) for k, x in v.items()} if isinstance(v, dict) else {str(k): str(k) for k in v}


def names(pattern, sets):
    """[(key, {set: value})], or a compiled pattern when a set takes any number"""
    holes = HOLE.findall(pattern)
    vs = [sets[h] for h in holes]
    if any(v is None for v in vs):
        parts, seen = HOLE.split(pattern), collections.Counter()
        out = ''
        for n, p in enumerate(parts):
            if n % 2 == 0:
                out += re.escape(p)
                continue
            seen[p] += 1
            v = sets[p]
            out += f'(?P<{re.sub(chr(45), "_", p)}__{seen[p]}>' + (r'\d+' if v is None else '|'.join(map(re.escape, sorted(v, key=len, reverse=True)))) + ')'
        return re.compile(out + r'\Z')
    uniq = list(dict.fromkeys(holes))                   # the same set twice in a pattern means the same value; <class>/<class2> for two
    return [(HOLE.sub(lambda m: dict(zip(uniq, c))[m[1]], pattern), dict(zip(uniq, c))) for c in itertools.product(*(sets[h] for h in uniq))]


def load(folder=None):
    folder = folder or FOLDER
    base = json.loads((folder / '_systems.json').read_text('utf-8'))
    for extra in ('year', 'build'):
        if (folder / f'_{extra}.json').is_file():
            base[extra] = json.loads((folder / f'_{extra}.json').read_text('utf-8'))
    parts = [(p.stem, json.loads(p.read_text('utf-8'))) for p in sorted(folder.glob('*.json')) if not p.name.startswith('_')]
    return base, parts


def sort(keys, folder=None):
    """{'systems', 'sets', 'year', 'classes': [... fields with 'keys': [[index in keys, value of each set]]], 'files', 'words': {index: [name, text]}, 'unsorted': [index]} and a list of problems"""
    base, parts = load(folder)
    at = {k: n for n, k in enumerate(keys)}
    by = collections.defaultdict(list)
    for k in keys:
        by[k[:2]].append(k)
    owner, bad, classes, files, words = {}, [], [], {}, {}
    ids = {c['id'] for _, p in parts for c in p.get('classes', ())}
    systems = {s['id'] for s in base['systems']}
    for part, p in parts:
        shared = {**base['sets'], **p.get('sets', {})}
        for path, x in p.get('files', {}).items():
            files[path] = x if isinstance(x, dict) else {'text': x}
        for c in p.get('classes', ()):
            sets = {k: values(v) for k, v in {**shared, **c.get('sets', {})}.items()}
            where = f"{part}: {c['id']}"
            if c.get('system') not in systems:
                bad.append(f"{where}: unknown system {c.get('system')}")
            if c.get('scope') not in SCOPES:
                bad.append(f"{where}: unknown scope {c.get('scope')}")
            for x in c.get('links', ()):
                if x.get('to') not in ids:
                    bad.append(f"{where}: link to unknown class {x.get('to')}")
                if x.get('kind') not in KINDS:
                    bad.append(f"{where}: unknown kind of link {x.get('kind')}")
            fields = []
            for f in c.get('fields', ()):
                own, used = [], {}
                if f.get('role', 'state') not in ROLES or f.get('scope', 'both') not in SCOPES:
                    bad.append(f"{where}: {f.get('key')}: unknown role or scope")
                for pat in [f['key']] if isinstance(f['key'], str) else f['key']:
                    try:
                        hits = names(pat, sets)
                    except KeyError as e:
                        bad.append(f'{where}: {pat}: unknown set {e}')
                        continue
                    if isinstance(hits, re.Pattern):
                        head = pat.split('<')[0][:2]
                        hits = [(k, {n.rsplit('__', 1)[0]: v for n, v in m.groupdict().items()}) for k in (by[head] if len(head) == 2 else keys) if (m := hits.match(k))]
                    found = [(k, b) for k, b in hits if k in at]
                    if not found:
                        bad.append(f'{where}: {pat} matches no key')
                    for k, b in found:
                        if k in owner:
                            if owner[k] != (c['id'], f['name']):
                                bad.append(f'{where}: {k} already belongs to {owner[k][0]}')
                            continue
                        owner[k] = c['id'], f['name']
                        own.append(at[k])
                        used[at[k]] = b
                fields.append({**f, 'keys': [[n, *used[n].values()] for n in sorted(own)], 'sets': list(dict.fromkeys(h for q in ([f['key']] if isinstance(f['key'], str) else f['key']) for h in HOLE.findall(q)))})
                for n in own:
                    words[n] = [fill(str(f.get(t, '')), used[n], sets) for t in ('name', 'text')]
            classes.append({**{k: v for k, v in c.items() if k != 'sets'}, 'part': part, 'fields': fields})
    labels = {k: v for k, v in ((n, values(v)) for n, v in {**base['sets'], **{a: b for _, p in parts for a, b in p.get('sets', {}).items()}}.items()) if v}
    return {'systems': base['systems'], 'moved': {f: s for s, names in base.get('functions', {}).items() for f in names}, 'sets': labels, 'year': base.get('year', []), 'classes': classes, 'files': files, 'words': words, 'build': base.get('build'),
            'unsorted': [n for k, n in at.items() if k not in owner]}, bad


def functions(known, folder=None):
    """({effect, trigger or event: what it is for}, problems) from knobs/functions/<part>.json: {"sets": {...}, "code": {name or pattern: text}}"""
    base = load()[0]['sets']
    out, bad, have = {}, [], set(known)
    for p in sorted((folder or KNOBS / 'functions').glob('*.json')):
        if p.name.startswith('_'):
            continue
        d = json.loads(p.read_text('utf-8'))
        sets = {k: values(v) for k, v in {**base, **d.get('sets', {})}.items()}
        for pat, text in d['code'].items():
            try:
                hits = names(pat, sets) if '<' in pat else [(pat, {})]
            except KeyError as e:
                bad.append(f'{p.stem}: {pat}: unknown set {e}')
                continue
            if isinstance(hits, re.Pattern):
                hits = [(k, {n.rsplit('__', 1)[0]: v for n, v in m.groupdict().items()}) for k in known if (m := hits.match(k))]
            hits = [(k, b) for k, b in hits if k in have]
            if not hits:
                bad.append(f'{p.stem}: {pat} matches nothing')
            for k, b in hits:
                if '<' in pat and k in out:                 # words of its own win over those of a pattern
                    continue
                out[k] = fill(text, b, sets)
    return out, bad


def seen(folder=None):
    """{effect or trigger: fingerprints of the versions its words were written for} (knobs/functions/_seen.json, made by tools/codemap_query.py seen)"""
    p = (folder or KNOBS / 'functions') / '_seen.json'
    return json.loads(p.read_text('utf-8')) if p.is_file() else {}


def fill(text, bound, sets):
    return re.sub(r'\{([\w-]+)\}', lambda m: (sets.get(m[1]) or {}).get(bound[m[1]], bound[m[1]]) if m[1] in bound else m[0], text)


def system_of(guide):
    """a function: file -> system. The words of a part win over the patterns of a system, first pattern first"""
    rules = [(re.compile(r), s['id']) for s in guide['systems'] for r in s.get('files', ())]

    @functools.lru_cache(maxsize=None)
    def f(path):
        own = guide['files'].get(path, {}).get('system')
        return own or next((s for r, s in rules if r.search(path)), 'other')
    return f


def stamp():
    """changes when somebody edits the guide"""
    return tuple(sorted((p.name, p.stat().st_mtime_ns) for d in (FOLDER, KNOBS / 'functions') if d.is_dir() for p in d.glob('*.json')))


@functools.lru_cache(maxsize=4)
def _of(known, _stamp):
    return sort(known)[0]


def guide(known):
    return _of(tuple(known), stamp())


def described(rows):
    """the key list of a version with the words of the guide: label, description, class and unit"""
    if not FOLDER.is_dir():
        return rows
    g = guide([r['key'] for r in rows])
    unit = {k[0]: f['unit'] for c in g['classes'] for f in c['fields'] if f.get('unit') for k in f['keys']}
    out = []
    for n, r in enumerate(rows):
        w = g['words'].get(n)
        out.append({**r, 'label': w[0], 'description': w[1], **({'unit': unit[n]} if n in unit else {})} if w else r)
    return out
