"""The seams to parts that other tools own. Each is optional; the server works without any of them.

tools/knobs_resolve.py   finds the numbers of the curated list knobs/knobs.json in one source tree. A knob's mode is 'set'
                         (all its numbers get the value) or 'scale' (the value is a factor, default 1).
tools/popinit_export.py  export(run_dir: str, src: str) -> {file name: bytes}     POP_Init files of a finished run.
tools/simcheck.py        graph(g, series), checks(series, world)                  MEIOU's sim graphs and sanity checks
knobs/graphs.json, checks.json, reference.json, keys.json                        catalogues for them; key descriptions
"""
import functools, hashlib, importlib.util, json, os, re, sys
from pathlib import Path

from .aggregate import rule
from .config import ROOT

KNOBS = ROOT / 'knobs'


def reader(tools):
    """a fingerprint of everything that decides what is read from a version: its numbers, names, fixes and knobs"""
    h = hashlib.sha1()
    for p in (KNOBS / 'knobs.json', Path(tools) / 'knobs_resolve.py', *(Path(__file__).with_name(f'{n}.py') for n in ('literals', 'pdxsource', 'plugins'))):
        h.update(p.read_bytes().replace(b'\r\n', b'\n') if p.is_file() else b'-')
    return h.hexdigest()[:12]


def tool(tools, name, *needs):
    """module tools/<name>.py if it is there and has the wanted functions"""
    key = f'simlab_tool_{name}'
    if key not in sys.modules:
        path = tools / f'{name}.py'
        if not path.is_file():
            return None
        if str(tools) not in sys.path:
            sys.path.append(str(tools))
        spec = importlib.util.spec_from_file_location(key, path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        try:
            spec.loader.exec_module(mod)
        except BaseException:
            del sys.modules[key]
            raise
    mod = sys.modules[key]
    return mod if all(hasattr(mod, n) for n in needs) else None


def catalogue(name, default=None):
    try:
        return json.loads((KNOBS / f'{name}.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return default


# ---- fixes
def patches(lits):
    """none: a version is simulated exactly as it was committed (owner's rule). The rest of the program can still carry fixes ([{id, title, description,
    default, available, edits: [(literal id, new value text)]}]), which the tests put into SIMLAB_FIXES as JSON"""
    out = []
    for f in json.loads(os.environ.get('SIMLAB_FIXES') or '[]'):
        row = next((r for r in lits.search(defn=f['def'], limit=1000)['items'] if r['def'] == f['def'] and r['stmt'].startswith(f['stmt'])), None)
        if row:
            bad = row['value'] == f['from']
            out.append({'id': f['id'], 'title': f['title'], 'description': f['description'], 'default': True, 'available': bad,
                        'edits': [(row['id'], f['to'])] if bad else []})
    return out


# ---- knobs
def stub_knobs(lits):
    """a handful of real numbers, so that the app has knobs before the curated catalogue exists"""
    groups = [{'id': 'examples', 'label': 'Examples', 'description': 'Stand-ins until the curated list is installed.'}]
    knobs = []
    for defn, label in (('Prod_GrowingPeriodHelper', 'Growing period'), ('POP_StartUp.007', 'Simulation loop')):
        for r in [r for r in lits.search(defn=defn, limit=400)['items'] if r['value']][:6]:
            v = r['value']
            knobs.append({'id': 'x-' + re.sub(r'\W+', '-', r['id'].split('#', 1)[1]).strip('-').lower()[:80], 'label': f"{label}: {r['stmt'][:60]}",
                          'group': 'examples', 'description': f"{r['file']} line {r['line']}", 'value': v, 'min': min(0, 2 * v),
                          'max': max(0, 2 * v), 'step': 0.01 if abs(v) < 5 else 1, 'targets': [r['id']], 'edits': 0,
                          'history': [], 'affects': [], 'available': True, 'mode': 'set'})
    return {'groups': groups, 'knobs': knobs}


def knobs(tools, src, lits):
    """{groups, knobs}: the curated list with this tree's own values, modes and literal ids"""
    mod, table = tool(tools, 'knobs_resolve', 'Tree', 'resolve'), catalogue('knobs')
    if not mod or not table:
        return stub_knobs(lits)
    tree, out = mod.Tree(str(src)), []
    for k in table['knobs']:
        hits, notes = [], []
        for c in k['locators']:
            status, found, detail = mod.resolve(tree, c)
            if status in ('missing', 'ambiguous'):
                notes.append(f"{c.get('def') or c.get('def_re') or c['file']}: {detail}")
            else:
                hits += found
        ids = [lits.at(h.file, h.line, h.col) for h in hits]
        if None in ids:
            notes.append('a number is outside the simulated script')
        values = {h.value for h in hits}
        ok = bool(hits) and not notes
        mode = 'scale' if len(values) > 1 else k['mode']
        value = k['value'] if not ok else 1.0 if mode == 'scale' else hits[0].value
        rec = {f: v for f, v in k.items() if f != 'locators'}
        rec.update(value=value, mode=mode, targets=[i for i in ids if i] if ok else [], available=ok)
        if mode != k['mode']:                       # its numbers differ in this version, so it became a factor
            rec.update(min=0.0, max=4.0, step=0.05, unit='x')
        elif value > k['max'] or value < k['min']:
            rec.update(min=min(k['min'], value), max=max(k['max'], value))
        if not ok:
            rec['missing'] = notes[:5]
        out.append(rec)
    return {'groups': table['groups'], 'knobs': out}


# ---- keys
def keys(src):
    """[{key, code, scopes, group, label?, description?, agg, weight?, only?}] from keys.txt and MEIOU's own list of explanations;
    agg, weight, only: how provinces combine (aggregate.py)"""
    info = {}
    try:
        for line in (src / 'vars_important_explanation.csv').read_text('latin-1').splitlines():
            p = [x.strip() for x in line.split(';')]
            if len(p) >= 3 and p[0] and p[1]:
                info[p[0]] = p
    except OSError:
        pass
    ours = catalogue('keys', {}) or {}
    ours = ours.get('keys', ours) if isinstance(ours, dict) else {}
    out = []
    for line in (src / 'keys.txt').read_text('latin-1').splitlines():
        if len(out) >= 100_000:                             # MEIOU: 12,500; the server reads this list again and again
            raise ValueError('keys.txt: too many keys')
        m = re.match(r'\s*([^\s#:=]{1,120})\s*[:=]\s*(\w{1,40})\s*$', line)
        if not m or m[1].startswith('<'):
            continue
        name, d = m[1], info.get(m[1])
        scope = d[2].lower() if d else ''
        rec = {'key': name, 'code': m[2], 'group': name.split('_')[0] if '_' in name else 'Other',
               'scopes': [s for s in ('province', 'country') if s in scope] or ['province', 'country']}
        if d:
            rec['description'] = d[1][:2000]
        extra = ours.get(name)
        if isinstance(extra, dict):
            rec.update({k: v for k, v in extra.items() if k in ('label', 'description', 'group', 'unit', 'scopes')})
        out.append(rec)
    return figures(out)


def figures(out):
    """the list of keys with the numbers of the game itself that the engine adds to a result, and how each one combines"""
    names = {r['key'] for r in out}
    if 'local_autonomy' not in names:
        out = [*out, {'key': 'local_autonomy', 'code': 'local_autonomy', 'group': 'Autonomy', 'scopes': ['province'], 'label': 'Local autonomy', 'unit': '%',
                      'description': 'Autonomy of the province as scripts read it, in percent. MEIOU works it out from everything that raises or lowers it, communication efficiency among it. '
                                     'Not in runs of older engines and not in sims made in the game.'}]
    return [{**r, **rule(r['key'], names).fields()} for r in out]


@functools.lru_cache(maxsize=8)
def _read(path, *_stamps):
    from .keyguide import described
    return described(figures(json.loads(Path(path).read_text(encoding='utf-8'))))


def read_keys(path):
    """keys.json of a version. Lists written before the engine had figures of its own get them here"""
    from .keyguide import stamp
    return _read(str(path), path.stat().st_mtime_ns, stamp())
