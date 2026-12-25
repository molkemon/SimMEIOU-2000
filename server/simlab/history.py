"""Real history and climate (docs/API.md, contract addition 7): the data and rules in realworld/, read when they are there. Without them
everything else works, and the web app does not mention them.

climate   realworld/climate/scenarios.json with tools/climate_scenario.py: shifts of the climate numbers of the provinces, applied to a run
          like overrides, before the user's own
history   realworld/compare.py with data/*.csv, metrics.json, places.json: observations, and how a finished run stands against them. The rules
          (what can be compared, plague, weights, verdicts) are all there; this module only hands over the numbers of a run
"""
import gzip, hashlib, importlib.util, json, logging, sys, threading

from . import plugins
from .cache import Cache
from .config import ROOT
from .errors import Fail

FOLDER = ROOT / 'realworld'
SETUP = 'events/00-Province_Setup.txt'                      # where MEIOU sets the climate of its provinces
CLIMATE = 'climate.json.gz'                                 # in the meta folder of a tree


def ready():
    return (FOLDER / 'compare.py').is_file() and (FOLDER / 'metrics.json').is_file() and next((FOLDER / 'data').glob('*.csv'), None) is not None


# ---- observations and comparison
log = logging.getLogger('simlab')
lock, loaded = threading.Lock(), {}                         # signature of the files -> (module, History)
results = Cache(4)                                          # the last comparisons: a page asks for several parts of one
COLUMNS = ('id', 'metric', 'place_type', 'place', 'place_label', 'year', 'year_to', 'low', 'best', 'high', 'unit', 'source', 'locator', 'method', 'confidence', 'basis', 'note')


def book():
    """(module compare, its History), read again when a file has changed"""
    if not ready():
        raise Fail(404, 'this server has no data about real history')
    files = [FOLDER / 'compare.py', FOLDER / 'metrics.json', FOLDER / 'places.json', *sorted((FOLDER / 'data').glob('*.csv')), *sorted((FOLDER / 'sources').glob('*.json')), FOLDER / 'sources.json']
    sign = tuple((p.name, p.stat().st_mtime_ns, p.stat().st_size) for p in files if p.is_file())
    with lock:
        if sign not in loaded:
            try:
                spec = importlib.util.spec_from_file_location('simlab_realworld_compare', FOLDER / 'compare.py')
                mod = sys.modules[spec.name] = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                got = mod, mod.History(FOLDER)
            except Exception as e:                          # somebody is editing the data
                log.error('real history: %s', e)
                raise Fail(503, 'the data about real history has a mistake at the moment', 'tools/realworld_check.py names it') from None
            loaded.clear()
            loaded[sign] = got
        return (sign, *loaded[sign])


def metrics():
    return book()[2].metric_list()


def sources():
    keep = ('id', 'title', 'authors', 'year', 'publication', 'doi', 'url', 'isbn', 'note', 'licence', 'evidence')
    return [{k: s[k] for k in keep if s.get(k) not in (None, '')} for s in book()[2].sources.values()]


def observations(metric=None, place=None, year_from=None, year_to=None, confidence=None):
    return [{k: r[k] for k in COLUMNS} for r in book()[2].observations(metric, place, year_from, year_to, confidence)]


def places(static):
    """[{id, label, names, kind, provinces}] of the collection on one map: what an observation about a place speaks about, and names people look for"""
    _, mod, h = book()
    m = mod.Map({**static, 'groups': {k: Groups(v) for k, v in static['groups'].items()}}, h.places)
    return [{'id': k, 'label': p['label'], 'names': p.get('names', []), 'kind': p['kind'], 'provinces': m.provinces('group', k)} for k, p in h.places.items()]


class Groups(dict):
    """areas and regions of a version; one that it does not have (older maps) is a place without provinces"""

    def __missing__(self, key):
        return {'name': key, 'members': ()}


def compared(key, ids, columns, static, label):
    """compare.Result of a finished state. key names it for the cache; columns = one function per seed: column(name) = decimal values of the provinces or None"""
    sign, mod, h = book()

    def make():
        try:
            m = mod.Map({**static, 'groups': {k: Groups(v) for k, v in static['groups'].items()}}, h.places)
            return mod.compare(h, m, mod.from_seeds(ids, columns, m, label=label))
        except (KeyError, ValueError, IndexError, ZeroDivisionError) as e:
            log.exception('real history')
            raise Fail(422, 'this version cannot be compared with real history', f'its map or its keys do not fit the collection ({type(e).__name__})') from None
    return results.get((sign, key), make)


# ---- climate
def climate_tool(tools):
    if not (FOLDER / 'climate' / 'scenarios.json').is_file():
        return None
    return plugins.tool(tools, 'climate_scenario', 'Tree', 'scenarios', 'shifted', 'overrides')


def climates(tools):
    """[ClimateScenario] as the web app shows them"""
    mod = climate_tool(tools)
    if not mod:
        return []
    keep = ('id', 'label', 'period', 'description', 'default', 'regions')
    return [{**{k: s[k] for k in keep if k in s}, 'sources': sorted({x.strip() for r in s.get('regions', ()) for x in str(r.get('source') or '').split(',') if x.strip()})} for s in mod.scenarios().values()]


def known_climate(tools, id):
    if id and id not in (have := [s['id'] for s in climates(tools)]):
        raise Fail(422, 'unknown climate scenario', 'there are ' + ', '.join(have) if have else 'this server has none')


def stamp(tools):
    """changes when the scenarios or their rule change"""
    h = hashlib.sha256()
    for p in (FOLDER / 'climate' / 'scenarios.json', tools / 'climate_scenario.py'):
        h.update(p.read_bytes() if p.is_file() else b'')
    return h.hexdigest()[:16]


def load_climate(meta):
    try:
        return json.loads(gzip.decompress((meta / CLIMATE).read_bytes()))
    except (OSError, ValueError, EOFError):
        return {}


def climate_ready(tools, meta):
    return load_climate(meta).get('stamp') == stamp(tools)


def build_climate(src, meta, tools):
    """writes the changed numbers of every scenario for one tree (in the box of simlab.work: the tree is not trusted)"""
    mod = climate_tool(tools)
    if not (src / SETUP).is_file():
        raise SystemExit('this version does not set the climate of its provinces in the script')
    tree = mod.Tree(src)
    out = {'stamp': stamp(tools), 'scenarios': {id: mod.overrides(tree, mod.shifted(tree, s), True) for id, s in mod.scenarios().items()}}
    tmp = meta / (CLIMATE + '.tmp')
    tmp.write_bytes(gzip.compress(json.dumps(out, separators=(',', ':')).encode('utf-8'), 3))
    tmp.replace(meta / CLIMATE)


def climate_edits(meta, id, lits):
    """[(number, new value text)] of a scenario. The number is looked up in the list of the tree; a tree read by the stand-in scanner does
    not list this file, then the place in the file has to do"""
    rows = load_climate(meta).get('scenarios', {}).get(id)
    if rows is None:
        raise Fail(409, 'the numbers of this climate scenario are not worked out for this version', 'run it again')
    return [(lits.get(r['id']) or {k: r[k] for k in ('id', 'file', 'line', 'col', 'pos', 'text')}, r['value']) for r in rows]
