"""Checks run descriptions from requests and turns knobs, fixes and factors into plain literal values."""
import json, math, re
from decimal import ROUND_HALF_UP, Decimal

from . import ensembles, history, literals
from .errors import Fail

RECORD_KEYS = ['Class_Total', 'SF_Total', 'NM_Total', 'RE_Total', 'NO_Total', 'BG_Total', 'CL_Total', 'LT_Total', 'Class_Urban',
               'SF_Wealth', 'NM_Wealth', 'RE_Wealth', 'NO_Wealth', 'BG_Wealth', 'CL_Wealth', 'BU_Wealth', 'SF_Income', 'NM_Income',
               'RE_Income', 'NO_Income', 'BG_Income', 'CL_Income', 'BU_Income', 'Building_Agriculture', 'Building_Forestry',
               'Building_Extraction', 'Building_Commercial', 'Building_Industrial', 'Building_Academic', 'Building_Fishery',
               'Infra_Wealth', 'Infra_Spend', 'Dev_Total', 'pv_ce', 'local_autonomy', 'Modi_AutonomyNO', *(f'TN_ProvPrc{g}' for g in (1, 2, 4, 5, 6, 9, 10, 21, 22, 23, 24, 25, 41))]
SEED = 2 ** 30 - 1                                # the game's generator ignores the higher bits
RUN_ID = re.compile(r'[a-z0-9]{8,40}\Z')
KEY = re.compile(r'[^\x00-\x1f"\\]{1,120}\Z')


def text(v, name, n):
    if v is None:
        return ''
    if not isinstance(v, str) or len(v) > n:
        raise Fail(422, f'{name} must be text of at most {n} characters')
    return ''.join(c for c in v if c.isprintable() or c in '\n\t').strip()


def whole(v, name, lo, hi, default):
    if v is None:
        return default
    if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
        raise Fail(422, f'{name} must be a whole number from {lo} to {hi}')
    return v


def tags(v):
    if not isinstance(v, list) or len(v) > 20:
        raise Fail(422, 'tags must be a short list')
    return [t for t in (text(x, 'a tag', 40) for x in v) if t]


def finite(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or abs(v) > 2_000_000 or not math.isfinite(v):
        raise Fail(422, 'values must be numbers between -2,000,000 and 2,000,000')
    return v


def check(body):
    """a clean RunSpec from request data; no unknown fields, no text where numbers belong"""
    if not isinstance(body, dict):
        raise Fail(422, 'a run description is needed')
    known = {'name', 'ref', 'iters', 'seed', 'seeds', 'rulers', 'patches', 'overrides', 'base_run', 'notes', 'record', 'finalise', 'tags', 'climate'}
    if bad := set(body) - known:
        raise Fail(422, 'unknown fields: ' + ', '.join(sorted(map(str, bad)))[:200])
    if not isinstance(body.get('ref'), str):
        raise Fail(422, 'ref (the source) is missing')
    over = [] if body.get('overrides') is None else body['overrides']
    if not isinstance(over, list) or len(over) > 2000:
        raise Fail(422, 'overrides must be a list of at most 2000 entries')
    clean = []
    for o in over:
        if not isinstance(o, dict) or set(o) - {'target', 'op', 'value'} or not isinstance(o.get('target'), str) \
                or len(o['target']) > 400 or o.get('op', 'set') not in ('set', 'scale'):
            raise Fail(422, 'an override is {target, op: "set" or "scale", value}')
        clean.append({'target': o['target'], 'op': o.get('op', 'set'), 'value': finite(o.get('value'))})
    if sum(len(o['target']) for o in clean) > 100_000:          # stored with every job of a sweep or ensemble
        raise Fail(422, 'too many changed numbers for one run', 'change groups of numbers with a knob')
    patches = body.get('patches')
    if patches is not None and (not isinstance(patches, list) or len(patches) > 50
                                or not all(isinstance(p, str) and len(p) < 100 for p in patches)):
        raise Fail(422, 'patches must be a list of ids')
    rec = {} if body.get('record') is None else body['record']
    if not isinstance(rec, dict) or set(rec) - {'province_every', 'keys', 'also'}:
        raise Fail(422, 'record is {province_every, keys, also}')
    keys = rec.get('keys')
    if rec.get('also') and isinstance(rec['also'], list) and (keys is None or isinstance(keys, list)):     # beside the usual ones
        keys = [*(keys or RECORD_KEYS), *(k for k in rec['also'] if k not in (keys or RECORD_KEYS))]
    if keys is not None and (not isinstance(keys, list) or len(keys) > 400
                             or not all(isinstance(k, str) and re.fullmatch(r'[\w.]{1,80}', k) for k in keys)):
        raise Fail(422, 'record.keys must be a list of at most 400 keys')
    iters = whole(body.get('iters'), 'iters', 1, 1000, 350)
    every = whole(rec.get('province_every'), 'record.province_every', 0, 1000, 10)
    if every and iters / every * len(keys or RECORD_KEYS) > 20000:
        raise Fail(422, 'this would record too much', 'record fewer keys or less often')
    fin = body.get('finalise', True)
    if not isinstance(fin, bool):
        raise Fail(422, 'finalise must be true or false')
    seed, seeds = whole(body.get('seed'), 'seed', 0, SEED, ensembles.STANDARD), body.get('seeds')
    if isinstance(seeds, list):
        if not 1 <= len(seeds) <= ensembles.MOST or None in seeds:
            raise Fail(422, f'seeds must be a number from 1 to {ensembles.MOST} or a list of that many seeds')
        seeds = list(dict.fromkeys(whole(x, 'a seed', 0, SEED, None) for x in seeds))
    else:
        seeds = ensembles.seed_list(seed, whole(seeds, 'seeds', 1, ensembles.MOST, 1))
    climate = body.get('climate')
    if climate is not None and not (isinstance(climate, str) and re.fullmatch(r'[\w-]{1,60}', climate)):
        raise Fail(422, 'climate must be the id of a scenario')
    base = body.get('base_run')
    if base is not None and not (isinstance(base, str) and RUN_ID.match(base)):
        raise Fail(422, 'base_run must be the id of a run')
    return {'name': text(body.get('name'), 'name', 200), 'ref': body['ref'], 'iters': iters,
            'seed': seeds[0], 'seeds': seeds, 'rulers': whole(body.get('rulers'), 'rulers', 0, SEED, 0), 'patches': patches, 'overrides': clean, 'base_run': base,
            'notes': text(body.get('notes'), 'notes', 20000), 'record': {'province_every': every, 'keys': keys}, 'finalise': fin, 'climate': climate if climate != 'script' else None,
            'tags': tags(body.get('tags') or [])}


def rounded(value, like):
    """decimal text of a new value: three decimals like the game, more only where the script has more"""
    places = min(12, max(3, len(like.partition('.')[2])))
    d = Decimal(repr(value) if isinstance(value, float) else value).quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP)
    s = format(d, 'f')
    s = s.rstrip('0').rstrip('.') if '.' in s else s
    return '0' if s == '-0' else s


def resolve(spec, meta, notes=None):
    """[override of the engine job] of a spec for one tree: fixes first, then the climate, then the user's values in order.
    notes: a dict that gets {number id: {by, parts, exact, factor}}: who changed it last, all who did, its value before rounding, the factor if it was only multiplied"""
    knobs = {k['id']: k for k in json.loads((meta / 'knobs.json').read_text(encoding='utf-8'))['knobs']}
    patches = {p['id']: p for p in json.loads((meta / 'patches.json').read_text(encoding='utf-8'))}
    now, lits, notes = {}, literals.load(meta), {} if notes is None else notes

    def lit(id):
        r = lits.get(id)
        if not r:
            raise Fail(422, f'this version has no number {id[:200]}')
        return r
    for pid in spec['patches'] if spec['patches'] is not None else [p for p in patches if patches[p]['default']]:
        for id, value in patches[pid]['edits'] if pid in patches else ():       # else: nothing to repair in this version
            now[id] = (lit(id), value)
            notes[id] = {'by': f'patch:{pid}', 'parts': {f'patch:{pid}'}, 'exact': Decimal(value), 'factor': None}
    for r, value in history.climate_edits(meta, spec['climate'], lits) if spec.get('climate') else ():
        if r['id'] in now:                                                      # a fix has changed it already: the scenario is a shift
            value = rounded(Decimal(now[r['id']][1]) + Decimal(value) - Decimal(r['text']), r['text'])
        now[r['id']] = (r, value)
        notes[r['id']] = {'by': f"climate:{spec['climate']}", 'parts': {'climate', *notes.get(r['id'], {'parts': ()})['parts']}, 'exact': Decimal(value), 'factor': None}
    for o in spec['overrides']:
        k = knobs.get(o['target'])
        if k and not k['available']:
            raise Fail(422, f"this version does not have the knob {k['label'][:100]}")
        scale = o['op'] == 'scale' or bool(k and k.get('mode') == 'scale')
        for id in k['targets'] if k else [o['target']]:
            r, old = now.get(id) or (lit(id), None)
            try:
                v = Decimal(old or r['text']) * Decimal(repr(o['value'])) if scale else o['value']
                now[id] = (r, rounded(v, r['text']))
                was, v = notes.get(id), Decimal(repr(o['value']))
                notes[id] = {'by': o['target'], 'parts': {o['target'], *(was['parts'] if was else ())}, 'exact': (was['exact'] if was else Decimal(r['text'])) * v if scale else v,
                             'factor': None if not scale or was and not was['factor'] else (was['factor'] if was else 1) * v}
            except ArithmeticError:
                raise Fail(422, f'the new value of {id[:200]} is too large') from None
    return [{'id': r['id'], 'file': r['file'], 'line': r['line'], 'col': r['col'], 'pos': r['pos'], 'text': r['text'], 'value': v}
            for r, v in sorted(now.values(), key=lambda x: x[0]['id']) if Decimal(v) != Decimal(r['text'])]
