"""Commands of the command line. Each takes (lab, arguments) and returns one JSON object; text.py turns it into tables for people."""
import argparse, contextlib, json, logging, os, re, sys, time

from ..client import ENDED, ApiError, Lab, connect, values
from ..files import create
from . import schema, text

PROG = os.environ.get('SIMMEIOU_PROG') or 'python -m simlab.cli'           # how it was started, for examples that can be copied
EPILOG = '''with or without a server:
  Without an option it uses the SimMEIOU server that runs on this machine, else it works directly (--direct: same results, no server;
  simulations then run while the command runs). --server URL talks to another one; its token comes from SIMMEIOU_TOKEN or --token-file.

exit codes:
  0 fine   1 the simulation failed   2 wrong command line   3 not found or not valid   4 no answer, or the data folder is in use
  5 not allowed (token, login)   6 the time of --wait SECONDS is over, the run goes on   130 interrupted

results:
  Tables for people; with --json one JSON object on standard output (`schema COMMAND` describes it). Progress and notes go to standard error.
  Nothing asks questions. Long lists are cut and say so. "mock" in an answer: the engine is not installed and ALL NUMBERS ARE MADE UP.

first steps:
  simmeiou setup                                          what is there: engine, git, EU4
  simmeiou knobs list food --source v3.0-dev              find what can be changed
  simmeiou run v3.0-dev --seeds 4 --name base --wait      simulate (several seeds: one run is one roll of the dice)
  simmeiou run v3.0-dev --seeds 4 --name more --set needs.direct_food_SF=0.9 --wait
  simmeiou compare base more                              what really changed'''


def pair(s):
    """ID=NUMBER"""
    id, _, v = s.rpartition('=')
    try:
        if id.strip():
            return id.strip(), float(v)
    except ValueError:
        pass
    raise argparse.ArgumentTypeError(f'"{s}" is not ID=NUMBER')


def chosen(s):
    """CONFLICT=OPTION"""
    id, _, option = s.rpartition('=')
    if not id or not option:
        raise argparse.ArgumentTypeError(f'"{s}" is not CONFLICT=OPTION')
    return id, option


def seeds(s):
    try:
        v = [int(x) for x in s.split(',')]
    except ValueError:
        raise argparse.ArgumentTypeError('a number of seeds (4) or a list of them (1,7,9)') from None
    return v[0] if len(v) == 1 else v


def ranged(s):
    """ID or ID=from:to or ID=from:to:step"""
    id, _, r = s.partition('=') if '=' in s else (s, '', '')
    try:
        r = [float(x) for x in r.split(':')] if r else []
        if len(r) not in (0, 2, 3) or r and r[0] >= r[1]:
            raise ValueError
    except ValueError:
        raise argparse.ArgumentTypeError(f'"{s}" is not ID or ID=from:to or ID=from:to:step') from None
    return id, r


RUN = 'id,name,state,phase,iter,iters,seeds,seconds,error,mock,engine,cached,members,summary,source.id,source.label,sha,overrides,patches,author,created,ensemble,climate,moved,visibility'
SHORT = 'id,name,state,iter,iters,seeds,mock,source.label,created,author'


def small_run(r):
    """a Run without what is empty"""
    out = {k: v for k, v in r.items() if v not in (None, [], {}, False, '') or k in ('state', 'mock')}
    src = r.get('source')
    if isinstance(src, dict):
        out['source'] = {k: src.get(k) for k in ('id', 'label') if src.get(k)}
    if out.get('visibility') != 'private':                          # that everybody sees it is the usual case
        out.pop('visibility', None)
    return {k: v for k, v in out.items() if k in {f.split('.')[0] for f in RUN.split(',')}}


def listed(rows, limit, more):
    """{items, shown, cut} from one row more than was wanted"""
    return {'items': rows[:limit], 'shown': min(limit, len(rows)), **({'cut': more} if len(rows) > limit else {})}


# ------------------------------------------------------------------------------------------------ commands
def about(lab):
    """/status as soon as the engine has said who it is"""
    for _ in range(100):
        s = lab.api.get('/status')
        if s.get('ready', True):
            break
        time.sleep(0.1)
    return s


def setup(lab, a):
    s = about(lab)
    me = lab.api.get('/me')
    out = {'mode': 'direct' if lab.api.direct else 'server', 'where': lab.api.where, 'version': s['version'], 'user': me['name'], 'mock': bool(s.get('mock'))}
    problems = list(s.get('problems') or [])
    if lab.api.direct:
        out['data'] = str(lab.api.cfg.data)
    out['engine'] = s['engine']
    if 'git' in s:
        out.update(git=s['git'], eu4=s['eu4'])
        if not s['git']:
            problems.append('git is missing: branches, pull requests and commits from GitHub need it (https://git-scm.com)')
        if not s['eu4']:
            problems.append('EU4 was not found: names of provinces and the map may be missing. Show it once with --eu4 FOLDER')
    if out['mock']:
        problems.insert(0, 'The simulation engine is not installed: the MOCK engine makes up all numbers. Good for trying commands, worthless as results. '
                           'Build it (AGENTS.md, "Change it") or use a release.')
    return {**out, 'problems': problems}


def sources_resolve(lab, a):
    return lab.source(a.text)


def sources_prepare(lab, a):
    return lab.source(a.text, True)


def sources_list(lab, a):
    r = lab.api.get('/sources', q=a.query or None, kind=a.kind, fields='id,kind,label,sha,date,author,subject,prepared')
    return {**listed(r['items'], a.limit, 'more with --limit, or name words to look for'), 'total': len(r['items']), **({'note': r['stale']['error'] + ': this list may be old'} if r.get('stale') else {})}


def sources_refresh(lab, a):
    return lab.api.post('/sources/refresh')


def sources_diff(lab, a):
    old, new = (lab.ref(a.a), lab.ref(a.b)) if a.b else (lab.ref(a.a + '^'), lab.ref(a.a))
    r = lab.api.get(f'/sources/{new}/diff', against=old)
    rows = [x for x in r['literals'] if not a.only or all(w.lower() in x['id'].lower() for w in a.only.split())]
    count = {}
    for x in rows:
        file = x['id'].split('#')[0]
        count[file] = count.get(file, 0) + 1
    rows.sort(key=lambda x: count[x['id'].split('#')[0]])                       # a file with thousands of new coordinates comes last
    return {'a': old, 'b': new, 'numbers_by_file': count, 'script_changes': r['script_changes'], 'files': r['files'][:a.limit], 'files_total': len(r['files']), **listed(rows, a.limit, 'more with --limit, or words of the file or effect'), 'total': len(rows)}


def knobs_list(lab, a):
    return lab.api.get('/search', ref=lab.ref(a.source), q=' '.join(a.query), kinds='knobs', group=a.group, limit=a.limit)


def knobs_show(lab, a):
    return lab.api.get('/knob', ref=lab.ref(a.source), id=a.id)


def literals_search(lab, a):
    return lab.api.get('/literals', ref=lab.ref(a.source), q=' '.join(a.query), file=a.file, def_=a.definition, limit=a.limit)


def keys_search(lab, a):
    return lab.api.get('/search', ref=lab.ref(a.source), q=' '.join(a.query), kinds='keys', limit=a.limit)['keys']


def code(lab, a):
    return lab.api.get('/code/about', ref=lab.ref(a.source), name=a.name)


def patches(lab, a):
    return {'items': lab.api.get('/patches', ref=lab.ref(a.source))}


def run_options(lab, a):
    """(source, sets, scales, rest of the RunSpec) of the options that `run`, `sweep` and `optimize` share"""
    more = {'name': a.name, 'iters': a.iters, 'seeds': a.seeds, 'notes': a.notes, 'climate': a.climate, 'tags': a.tag or None, 'visibility': a.visibility}
    if a.patch or a.no_patches:
        more['patches'] = a.patch or []
    if a.with_patch:
        rows = {p['id']: p for p in lab.api.get('/patches', ref=lab.ref(a.source or f"run:{lab.find(a.like)}"))} if a.source or a.like else {}
        if bad := [p for p in a.with_patch if p not in rows]:
            raise ApiError(422, f'this version has no fix {bad[0]}', 'there are ' + ', '.join(rows))
        more['patches'] = sorted({*(more.get('patches') if 'patches' in more else [i for i, p in rows.items() if p['default']]), *a.with_patch})
    if a.record or a.every is not None:
        more['record'] = {**({'keys': sorted({k for r in a.record for k in r.split(',') if k} | {'Class_Total'})} if a.record else {}), **({'province_every': a.every} if a.every is not None else {})}
    sets, scales, source = list(a.set), list(a.scale), a.source
    if a.like:
        old = lab.api.get(f'/runs/{lab.find(a.like)}')
        source = source or f"run:{old['id']}"
        named = {t for t, _ in sets + scales}
        for o in old['overrides']:
            if o['target'] not in named:
                (sets if o['op'] == 'set' else scales).append((o['target'], o['value']))
        for k in ('iters', 'seeds', 'patches', 'record', 'climate', 'rulers', 'finalise'):
            if more.get(k) is None and old.get(k) is not None:
                more[k] = old[k]
        if more['visibility'] is None and old.get('visibility') == 'private':       # what is built on a private run is private too
            more['visibility'] = 'private'
        more['base_run'] = old['id']
    if not source:
        raise ApiError(422, 'which version?', 'name a branch, "#12", a commit or a link, or --like RUN')
    return source, sets, scales, more


def run(lab, a):
    source, sets, scales, more = run_options(lab, a)
    r = lab.run(source, sets, scales, **more)
    wait = a.wait if a.wait is not None else 0 if lab.api.direct else None
    if wait is None or r['state'] in ENDED:
        return small_run(r)
    return small_run(waited(lab, r['id'], wait))


def waited(lab, id, seconds):
    """0 = until the end"""
    return lab.wait(id, seconds or None)


def status(lab, a):
    if a.run:
        id = lab.find(a.run)
        return small_run(waited(lab, id, a.wait) if a.wait is not None else lab.api.get(f'/runs/{id}'))
    s, q = about(lab), lab.api.get('/queue')
    return {'engine': s['engine'], 'mock': bool(s.get('mock')), 'paused': s.get('paused', False), 'slots': q['slots'], 'running': len(q['running']), 'waiting': q['totals']['waiting'],
            'eta_all_done_s': q['totals']['eta_all_done_s'], 'you': q['you']}


def show(lab, a):
    r = lab.api.get(f'/runs/{lab.find(a.run)}')
    out = {**small_run(r), **{k: r[k] for k in ('notes', 'tags', 'started', 'finished', 'record', 'finalise', 'rulers') if r.get(k)}}
    if r.get('ensemble'):
        out['runs'] = [{'id': m['id'], 'seed': m['seed'], 'state': m['state']} for m in lab.api.get(f"/ensembles/{r['id']}")['runs']]
    return out


def runs(lab, a):
    rows = lab.api.get('/runs', q=' '.join(a.query) or None, mine=1 if a.mine else None, limit=a.limit + 1, fields=SHORT)
    return listed(rows, a.limit, 'more with --limit, or name words to look for')


def saves(lab, a):
    """the saved games of this machine, or one of them opened as a run"""
    if a.open is None:
        rows = [{'name': f"{s['folder']}/{s['name']}" if s['folder'] else s['name'], 'install': s['install'], 'date': s.get('date'), 'country': s.get('country'), 'time': s['time'], 'run': s.get('run'),
                 **({'error': s['error']} if s.get('error') else {})} for s in lab.api.get('/saves')['items']]
        return listed(rows[:a.limit + 1], a.limit, 'more with --limit')
    if a.open in ('', 'newest'):
        r = lab.api.post('/saves', {'newest': 'auto'})
    else:
        d, w = lab.api.get('/saves'), a.open.lower()
        order = [i['name'] for i in d['installs']]
        all_ = sorted(d['items'], key=lambda s: order.index(s['install']))                                             # the default game first, in each the newest
        hits = [s for s in all_ if w in f"{s['folder']}/{s['name']}".lower()] or [s for s in all_ if w in f"{s['install']}/{s['folder']}/{s['name']}".lower().replace('//', '/')]
        if not hits:
            raise ApiError(404, f'no save has “{a.open}” in its name', '`saves` lists them')
        r = lab.api.post('/saves', {'path': hits[0]['path']})
    r = lab.wait(r['id'])
    if r['state'] != 'done':
        raise ApiError(422, r.get('error') or 'this save cannot be read')
    return {'run': r['id'], 'name': r['name'], 'save': r['save'], 'next': f"query {r['id']} Class_Total pv_ce --scope country"}


def query(lab, a):
    id = lab.find(a.run)
    if a.metric:
        return lab.api.get(f'/runs/{id}/metric', expr=a.metric)
    world = a.scope == 'world' or not a.keys and not a.scope
    return lab.api.get(f'/runs/{id}/query', scope='world' if world else a.scope or 'province', keys=','.join(a.keys) or None, q=a.search, in_=a.inside, ids=a.ids, where=a.where, sort=a.sort, top=a.top,
                       iter=a.iter, points=a.points, band=1 if a.band else None, agg=a.agg)


def compare(lab, a):
    one, two = lab.find(a.a), lab.find(a.b)
    if a.metric:
        return lab.api.get('/compare/metric', a=one, b=two, expr=a.metric)
    return lab.api.get('/compare/query', a=one, b=two, scope=a.scope or ('region' if a.keys else 'world'), keys=','.join(a.keys) or None, in_=a.inside, top=a.top, hide='none' if a.all else None, iter=a.iter)


def checks(lab, a):
    rows = lab.api.get(f'/runs/{lab.find(a.run)}/checks')
    order = {'bad': 0, 'warn': 1, 'na': 2, 'ok': 3}
    count = {s: sum(r['status'] == s for r in rows) for s in ('bad', 'warn', 'ok', 'na')}
    rows = sorted(rows if a.all else [r for r in rows if r['status'] in ('bad', 'warn')], key=lambda r: order.get(r['status'], 9))
    return {'mock': lab.api.mock, 'counts': count, 'items': [{k: r.get(k) for k in ('id', 'label', 'status', 'value', 'expected', 'unit', 'why', 'early')} for r in rows]}


def graphs(lab, a):
    id = lab.find(a.run)
    if not a.graph:
        rows = lab.api.get(f'/runs/{id}/graphs')
        rows = [{k: g.get(k) for k in ('id', 'title', 'unit', 'what')} for g in rows if all(w.lower() in f"{g['id']} {g['title']} {g.get('what')}".lower() for w in a.search or ())]
        return {**listed(rows, a.limit, 'more with --limit'), 'total': len(rows)}
    g = lab.api.get(f'/runs/{id}/graphs/{a.graph}')
    n = len(g['x'])
    at = range(n) if n <= a.points else sorted({round(i * (n - 1) / (a.points - 1)) for i in range(a.points)})
    return {**{k: g.get(k) for k in ('id', 'title', 'unit', 'what', 'look')}, 'x': [g['x'][i] for i in at], 'series': [{'name': s['name'], 'values': [s['values'][i] for i in at]} for s in g['series']],
            'mock': lab.api.mock, **({'cut': f'{len(at)} of {n} iterations; more with --points'} if len(at) < n else {})}


def history(lab, a):
    if not a.run:
        rows = lab.api.get('/history/metrics')['items']
        return {'items': [{k: m.get(k) for k in ('id', 'label', 'unit', 'comparability', 'role', 'n')} for m in rows], 'shown': len(rows)}
    id, more = lab.find(a.run), 'more with --top, one metric with --metric'
    if a.places:
        r = lab.api.get(f'/runs/{id}/history', metric=a.metric, by='place', limit=a.top)
        return {**r, **({'cut': more} if 'cut' in r else {}), 'mock': lab.api.mock}
    r = lab.api.get(f'/runs/{id}/history', metric=a.metric, scope=a.scope, compared=None if a.all else 1, limit=a.top)
    keep = ('metric', 'place_label', 'year', 'year_to', 'sim', 'low', 'best', 'high', 'unit', 'ratio', 'verdict', 'reason', 'confidence', 'source', 'locator', 'note')
    return {'mock': lab.api.mock, 'summary': [s for s in r['summary'] if not s['region']], 'items': [{k: x.get(k) for k in keep if x.get(k) not in (None, '')} for x in r['rows']],
            'total': r['total'], 'shown': r['shown'], **({'cut': more} if 'cut' in r else {})}


def finish_all(lab, ids, what):
    """waits for several runs, the first error ends it"""
    out = []
    for n, id in enumerate(ids):
        lab.say(f'{what}: {n} of {len(ids)} done')
        r = lab.wait(id)
        if r['state'] != 'done':
            raise ApiError(500, f"run {id} {r['state']}" + (f": {r['error']}" if r.get('error') else ''))
        out.append(r)
    return out


def sweep(lab, a):
    source, sets, scales, more = run_options(lab, a)
    vals = values(a.values)
    spec = lab.spec(source, sets, scales, **more)
    lab.source(spec['ref'], True)
    r = lab.api.post('/sweeps', {'base': spec, 'knob': lab.target(spec['ref'], a.knob), 'values': vals, 'op': 'scale' if a.factor else 'set'})
    ids = [x['id'] for x in r['runs']]
    out = {'sweep': r['id'], 'knob': a.knob, 'items': [{'value': v, 'run': i} for v, i in zip(vals, ids)]}
    if a.wait or lab.api.direct or a.metric:
        for x, d in zip(out['items'], finish_all(lab, ids, 'sweep')):
            x['state'] = d['state']
            if a.metric:
                m = lab.api.get(f"/runs/{x['run']}/metric", expr=a.metric)
                x.update(metric=m['value'], spread=m['spread'])
        if a.metric:
            out['metric'] = a.metric
            if len(vals) > 1 and len({(x['metric'], x['spread']) for x in out['items']}) == 1:
                out['note'] = 'exactly the same for every value: this number does not reach the result at all (the script may overwrite it)'
    return {**out, 'mock': bool(lab.api.mock or r['runs'][0].get('mock'))}


def optimize(lab, a):
    from ..ensembles import seed_list
    from ..optimize import MOST_KNOBS, Search
    source, sets, scales, more = run_options(lab, a)
    if len(a.knob) > MOST_KNOBS:
        raise ApiError(422, f'{MOST_KNOBS} knobs are the most', 'find the ones that matter first: `sweep --metric` one by one')
    n = more['seeds'] if isinstance(more['seeds'], int) else len(more['seeds'] or ()) or 4
    first = more['seeds'] if isinstance(more['seeds'], list) else seed_list(1, n)
    others = [s for s in seed_list(1, 16) if s not in first][:n]
    more['seeds'] = first
    base = lab.spec(source, sets, scales, **more)
    ref = lab.source(base['ref'], True)['id']
    knobs = []
    for text_, r in a.knob:
        id = lab.target(ref, text_)
        if '#' in id:
            found = lab.api.get('/literals', ref=ref, q=id.split('#')[-2].split('.')[-1], file=id.split('#')[0], def_=id.split('#')[1], limit=1000)['items']
            now = next((x['value'] for x in found if x['id'] == id), None)
            if now is None or not r:
                raise ApiError(422, f'the number {id} ' + ('is not in this version' if now is None else 'needs a range'), '--knob "ID=from:to"')
            k = {'value': now, 'min': r[0], 'max': r[1]}
        else:
            k = lab.api.get('/knob', ref=ref, id=id)
        lo, hi = (r[0], r[1]) if r else (k['min'], k['max'])
        start = next((o['value'] for o in base.get('overrides', ()) if o['target'] == id), k['value'])
        step = r[2] if len(r) == 3 else k.get('step') if not r or (k.get('step') or 0) < (hi - lo) / 20 else (hi - lo) / 200
        knobs.append({'id': id, 'lo': lo, 'hi': hi, 'start': min(hi, max(lo, start)), 'step': step, 'log': bool(k.get('log'))})
    ids = {k['id'] for k in knobs}
    fixed = [o for o in base.get('overrides', ()) if o['target'] not in ids]
    goal = ('want', a.want) if a.want is not None else ('max', None) if a.max else ('min', None)

    def evaluate(points, dice=None):
        jobs = []
        for p in points:
            name = f"{a.name or 'optimize'}: " + ', '.join(f"{k['id'].split('#')[-1]} = {v:g}" for k, v in zip(knobs, p))
            jobs.append(lab.api.post('/runs', {**base, 'name': name[:200], 'seeds': dice or first, 'tags': ['optimize'], 'overrides': [*fixed, *({'target': k['id'], 'op': 'set', 'value': v} for k, v in zip(knobs, p))]})['id'])
        out = []
        for r in finish_all(lab, jobs, 'optimize'):
            m = lab.api.get(f"/runs/{r['id']}/metric", expr=a.metric)
            out.append(([x['value'] for x in m['members']], r['id']))
        return out

    lab.say(f'up to {a.budget} points x {n} seeds = {a.budget * n} simulations', True)
    found = Search(evaluate, knobs, goal, a.budget, a.tolerance, lambda t: lab.say(t, True), None if a.no_check or a.budget < 4 else lambda p: evaluate([p], others)[0]).run()
    for x in found['evaluations']:
        x['run'] = x.pop('note')
    runs_ = {json.dumps(x['values']): x['run'] for x in found['evaluations']}
    for x in (found['best'], found['start']):
        x['run'] = runs_[json.dumps(x['values'])]
    if 'with_other_dice' in found:
        found['with_other_dice']['run'] = found['with_other_dice'].pop('note')
    return {'metric': a.metric, 'source': ref, 'knobs': knobs, 'seeds': first, 'budget': a.budget, 'used': len(found['evaluations']) + ('with_other_dice' in found), **found, 'mock': lab.api.mock}


def export(lab, a):
    id = lab.find(a.run)
    params = {'scope': a.scope or 'province', 'keys': ','.join(a.keys) or None, 'iter': a.iter} if a.what == 'csv' else {}
    if a.what == 'popinit' and lab.api.get(f'/runs/{id}', fields='mock')['mock'] and not a.mock_too:
        raise ApiError(422, 'this run was made by the MOCK engine: its start state is made up', 'it must never get into MEIOU. --mock-too writes it anyway')
    headers, data = lab.api.raw('GET', f'/runs/{id}/export/{a.what}', params)
    m = re.search(r'filename="(simmeiou-[\w.-]+)"', headers.get('content-disposition', ''))       # not any name a server likes
    name = a.output or (m[1] if m else f'{id}.{a.what}')
    if name == '-':
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()
        return None
    if os.path.isdir(name):
        name = os.path.join(name, m[1] if m else f'{id}.{a.what}')
    try:
        with open(name, 'wb') if a.force else create(name) as f:
            f.write(data)
    except FileExistsError:
        raise ApiError(422, f'{name} is there already', '--force overwrites it') from None
    return {'file': os.path.abspath(name), 'bytes': len(data), 'mock': lab.api.mock}


def apply(lab, a):
    """list, undo, preview or save. What is not certain is never decided here: it ends with the list of open questions"""
    if a.undo:
        return {'undone': lab.api.post('/apply/undo', {'id': a.undo})}
    if not a.run and not a.set and not a.scale:
        return lab.api.get('/apply')
    if not lab.api.get('/me')['local']:
        raise ApiError(422, 'numbers can only be saved on the machine where SimMEIOU runs', '`export RUN patch` gives a patch for `git apply`')
    to = a.to if not a.to or re.fullmatch(r'(folder|repo):[\w.-]+', a.to) else os.path.abspath(os.path.expanduser(a.to))
    if a.run:
        if a.set or a.scale:
            raise ApiError(422, 'a run or --set, not both', 'simulate the changed run first: run --like RUN --set ...')
        what = {'run': lab.find(a.run)}
        if a.start:                                                 # the end state of the run, not its numbers
            p = lab.api.post('/apply/start', what)
            return {k: v for k, v in p.items() if k != 'token'} if a.dry_run else {**lab.api.post('/apply/start', {'token': p['token']}), 'warnings': p['warnings']}
    else:
        if a.start:
            raise ApiError(422, '--start needs a run', 'apply RUN --start')
        if not a.source and not to:
            raise ApiError(422, 'into which folder?', '--to FOLDER, a MEIOU folder of this machine')
        if not a.source:                                            # as the folder is now, not as it was when it was read last
            lab.prepared({**lab.source(to), 'prepared': False})
        what = {'draft': {**lab.spec(a.source or to, a.set, a.scale), 'patches': a.with_patch or []}}
    choices = {**({'value': a.values, 'constant_differs': 'both'} if a.values == 'ours' else {'value': a.values} if a.values else {}), **({'generated': 'write'} if a.generated else {}), **dict(a.choose)}
    p = lab.api.post('/apply/preview', {**what, **({'folder': to} if to else {}), 'choices': choices, **({'patches': []} if a.no_fixes else {}), **({'climate': False} if a.no_climate else {})})
    if a.dry_run or not p['open'] and not p['files']:
        return {k: v for k, v in p.items() if k != 'token'}
    if p['open']:
        ask = [c for c in p['conflicts'] if c['choice'] is None]
        raise ApiError(409, f"nothing was written: {len(ask)} questions are open\n" + '\n'.join(f"  {c['id']}: {c['text']}\n" + '\n'.join(f"    --choose \"{c['id']}={o['id']}\"  {o['label']}" for o in c['options']) for c in ask[:8]),
                       'answer with --choose, for all of a kind with --choose KIND=OPTION (kinds: ' + ', '.join(sorted({c['kind'] for c in ask})) + '); --dry-run shows everything', conflicts=ask[:200])
    return {**lab.api.post('/apply', {'token': p['token']}), 'differs': p['differs']}


def queue(lab, a):
    q = lab.api.get('/queue')
    keep = ('run_id', 'name', 'author', 'mine', 'source_label', 'state', 'iter', 'iters', 'pos', 'eta_start_s', 'eta_done_s', 'eta_quality', 'seed', 'label')
    return {'slots': q['slots'], 'paused': q['paused'], 'running': [{k: j[k] for k in keep if k in j} for j in q['running']], 'waiting': [{k: j[k] for k in keep if k in j} for j in q['waiting'][:a.limit]],
            'totals': q['totals'], 'you': q['you'], **({'cut': f"{len(q['waiting']) - a.limit} more wait; --limit shows them"} if len(q['waiting']) > a.limit else {})}


def cancel(lab, a):
    return {'items': [small_run(lab.api.post(f'/runs/{lab.find(r)}/cancel')) for r in a.run]}


def delete(lab, a):
    ids = [lab.find(r) for r in a.run]
    for id in ids:
        lab.api.json('DELETE', f'/runs/{id}')
    return {'deleted': ids}


def tokens_create(lab, a):
    if a.login:
        code = os.environ.get('SIMMEIOU_CODE') or ('' if sys.stdin is None or sys.stdin.isatty() else sys.stdin.readline().strip())
        if not code:
            raise ApiError(401, 'your personal code is missing', 'put it into the environment variable SIMMEIOU_CODE, or pipe it in')
        lab.api.login(a.login, code)
    try:
        return lab.api.post('/tokens', {'name': a.name, 'scopes': ['read', 'run'] if a.scope == 'run' else ['read'], 'expires_days': a.days or None})
    finally:
        if a.login:
            with contextlib.suppress(ApiError):
                lab.api.post('/logout')


def tokens_list(lab, a):
    return {'items': lab.api.get('/tokens')}


def tokens_revoke(lab, a):
    rows = [t for t in lab.api.get('/tokens') if a.token in (t['id'], t['name'])]
    if len(rows) != 1:
        raise ApiError(404 if not rows else 422, f'{len(rows) or "no"} tokens are called "{a.token}"', '`tokens list` shows their ids')
    lab.api.json('DELETE', f"/tokens/{rows[0]['id']}")
    return {'revoked': rows[0]['id'], 'name': rows[0]['name']}


# ------------------------------------------------------------------------------------------------ command line
def parser():
    common = argparse.ArgumentParser(add_help=False, argument_default=argparse.SUPPRESS)
    g = common.add_argument_group('for every command')
    g.add_argument('--json', action='store_true', help='one JSON object instead of tables')
    g.add_argument('--direct', action='store_true', help='without a server')
    g.add_argument('--server', metavar='URL', help='this server (or SIMMEIOU_SERVER)')
    g.add_argument('--token-file', metavar='FILE', help='file with an API token (or SIMMEIOU_TOKEN)')
    g.add_argument('--data', metavar='FOLDER', help='data folder for --direct')
    g.add_argument('--eu4', metavar='FOLDER', help='EU4 folder for --direct')
    g.add_argument('--quiet', '-q', action='store_true', help='no progress')
    ap = argparse.ArgumentParser(prog=PROG, description='SimMEIOU 2000: runs and compares the start simulation of MEIOU and Taxes from the command line.', epilog=EPILOG.replace('  simmeiou ', f'  {PROG} '),
                                 formatter_class=argparse.RawDescriptionHelpFormatter, parents=[common])
    top = ap.add_subparsers(dest='command', required=True, metavar='COMMAND')

    def add(name, f, help, examples='', to=top, view=None):
        p = to.add_parser(name, help=help, description=help[0].upper() + help[1:] + '.', parents=[common], formatter_class=argparse.RawDescriptionHelpFormatter,
                          epilog='examples:\n' + '\n'.join(f"  {x.replace('simmeiou', PROG) if ' simmeiou ' in x else PROG + ' ' + x}" for x in examples.strip().splitlines()) if examples else None)
        full = f'{to.metavar_of} {name}' if hasattr(to, 'metavar_of') else name
        p.set_defaults(f=f, full=full, view=view or getattr(text, full.replace(' ', '_'), text.anything))
        return p

    def group(name, help):
        p = top.add_parser(name, help=help, description=help[0].upper() + help[1:] + '.')
        s = p.add_subparsers(dest='sub', required=True, metavar='COMMAND')
        s.metavar_of = name
        return s

    def source_option(p):
        p.add_argument('--source', '-s', required=True, help='version: branch, "#12", commit, link, id, or run:ID')

    def limit(p, n=20):
        p.add_argument('--limit', type=int, default=n, help=f'rows (default {n})')

    def run_like(p, seeds_=None):
        p.add_argument('source', nargs='?', help='version: branch, "#12", "#12#merge", commit, GitHub link, source id, folder; ^ at the end = what it is based on')
        p.add_argument('--like', metavar='RUN', help='take over version and settings of this run; the other options change them')
        p.add_argument('--name', help='what you will recognise it by')
        p.add_argument('--set', '-S', type=pair, action='append', default=[], metavar='ID=VALUE', help='a knob or number gets this value (several times)')
        p.add_argument('--scale', type=pair, action='append', default=[], metavar='ID=FACTOR', help='... is multiplied by this')
        p.add_argument('--iters', type=int, help='iterations (350)')
        p.add_argument('--seeds', type=seeds, default=seeds_, help='how many dice, or a list of seeds (1; 4 or more to compare)')
        p.add_argument('--patch', action='append', metavar='ID', help='only these fixes (default: see `patches`)')
        p.add_argument('--with-patch', action='append', metavar='ID', help='this fix as well, beside the default ones (see `patches`)')
        p.add_argument('--no-patches', action='store_true', help='the script as it stands, without our fixes')
        p.add_argument('--record', action='append', metavar='KEY,...', help='record these keys over time (default: a list of about 45)')
        p.add_argument('--every', type=int, metavar='N', help='record provinces every N iterations (10)')
        p.add_argument('--climate', metavar='ID', help='climate scenario')
        p.add_argument('--notes')
        p.add_argument('--tag', action='append')
        p.add_argument('--private', dest='visibility', action='store_const', const='private', help='only you (and whoever runs the server) see it; others see "private sim" in the queue')
        p.add_argument('--shared', dest='visibility', action='store_const', const='shared', help='everybody with access sees it (not with a token)')

    def places(p):
        p.add_argument('--scope', choices=['world', 'province', 'country', 'area', 'region', 'superregion', 'continent', 'trade_node'], help='what a row is')
        p.add_argument('--in', dest='inside', metavar='PLACE', help='only provinces of a place: France, region:Tibet, owner:FRA, area:... (several with ;)')
        p.add_argument('--iter', type=int, help='a recorded iteration instead of the final state')
        p.add_argument('--metric', '-m', metavar='FORMULA', help='one number instead, e.g. mean("NM_FillLifeC") (see `guide`)')

    add('setup', setup, 'show what is there: engine, git, EU4, mode', 'setup\nsetup --direct --eu4 "/games/Europa Universalis IV"')
    s = group('sources', 'versions of MEIOU: branches, pull requests, commits, folders')
    p = add('resolve', sources_resolve, 'find the version for a text or link', 'sources resolve v3.0-dev\nsources resolve "#224"', s)
    p.add_argument('text')
    p = add('list', sources_list, 'list versions, newest first', 'sources list\nsources list new SIM --kind commit', s)
    p.add_argument('words', nargs='*')
    p.add_argument('--kind', help='remote_branch, pr, tag, commit, recent ... (with commas)')
    limit(p)
    p = add('diff', sources_diff, 'what changed from version A to version B; with one version: what it changed itself', 'sources diff e876e91c7\nsources diff v3.0-dev "#224" --only Prod_Misc', s)
    p.add_argument('a')
    p.add_argument('b', nargs='?')
    p.add_argument('--only', metavar='WORDS', help='only numbers whose id has these words')
    limit(p, 40)
    p = add('prepare', sources_prepare, 'fetch and read a version (other commands do it by themselves)', 'sources prepare v3.0-dev', s)
    p.add_argument('text')
    add('refresh', sources_refresh, 'fetch the newest state from GitHub', 'sources refresh', s)
    s = group('knobs', 'the balancing numbers, with names and ranges')
    p = add('list', knobs_list, 'find knobs by words; without words: the groups', 'knobs list -s v3.0-dev\nknobs list peasant food -s v3.0-dev', s)
    p.add_argument('query', nargs='*')
    p.add_argument('--group')
    source_option(p)
    limit(p)
    p = add('show', knobs_show, 'one knob: range, history, script lines', 'knobs show needs.budget.SF -s v3.0-dev', s)
    p.add_argument('id')
    source_option(p)
    s = group('literals', 'every number in the simulated script')
    p = add('search', literals_search, 'find numbers by words, file or effect', 'literals search Growth_Birth -s v3.0-dev\nliterals search 0.825 --file SYS-Growth -s v3.0-dev', s)
    p.add_argument('query', nargs='*')
    p.add_argument('--file', help='part of the file name')
    p.add_argument('--def', dest='definition', help='part of the name of the effect, trigger or event')
    source_option(p)
    limit(p)
    s = group('keys', 'the variables of the simulation')
    p = add('search', keys_search, 'find keys by words', 'keys search nomad fill -s v3.0-dev', s)
    p.add_argument('query', nargs='+')
    source_option(p)
    limit(p)
    p = add('code', code, 'what a key or function of the script means and does: formulas, who writes, reads and calls it', 'code Prov_DoLoy -s v3.0-dev\ncode SF_Wealth -s v3.0-dev')
    p.add_argument('name', help='name of a key, effect, trigger, event or decision')
    source_option(p)
    source_option(add('patches', patches, 'list our fixes for the script', 'patches -s v3.0-dev'))
    p = add('run', run, 'simulate a version, with changed numbers if wanted', 'run v3.0-dev --seeds 4 --name base --wait\nrun v3.0-dev --seeds 4 --name "village food" --set needs.direct_food_SF=0.95 --wait\nrun --like base --scale urban.all.out=1.1 --name shops\nrun "#224" --seeds 4 --iters 100 --wait 600')
    run_like(p)
    p.add_argument('--wait', '-w', nargs='?', type=int, const=0, metavar='SECONDS', help='until it has ended, or that long (--direct always waits)')
    p = add('status', status, 'state of a run, or of the whole queue', 'status\nstatus base --wait')
    p.add_argument('run', nargs='?')
    p.add_argument('--wait', '-w', nargs='?', type=int, const=0, metavar='SECONDS')
    p = add('runs', runs, 'list runs, newest first', 'runs\nruns nomads --mine')
    p.add_argument('query', nargs='*')
    p.add_argument('--mine', action='store_true')
    limit(p)
    p = add('saves', saves, 'saved games of EU4 on this machine: the list, or --open one as a run with the values at its date', 'saves\nsaves --open              the newest autosave\nsaves --open Lubeck1454\nsaves --open linux/autosave   of another installed game')
    p.add_argument('--open', nargs='?', const='', metavar='NAME', help='part of its name; without one the newest autosave')
    limit(p)
    add('show', show, 'everything about one run', 'show base\nshow last', view=text.view_run).add_argument('run')
    p = add('query', query, 'values of a run: by province, region ... or for the world', 'query base                                       world values\nquery base --search price\nquery base Class_Total TN_ProvPrc1 --scope region --top 10\nquery base NM_Total --in Tibet --where "NM_Total>1"\n'
            'query base TN_ProvPrc1 --scope region --points 8     course over time\nquery base --metric "mean(\\"NM_FillLifeC\\")"')
    p.add_argument('run')
    p.add_argument('keys', nargs='*')
    places(p)
    p.add_argument('--search', metavar='WORDS', help='world: only values with these words')
    p.add_argument('--ids', help='only these rows (with commas): ids or names')
    p.add_argument('--where', metavar='CONDITIONS', help='e.g. "Class_Total>100,NM_Total>0"')
    p.add_argument('--sort', help='KEY, -KEY (largest first) or name; write --sort=-KEY')
    p.add_argument('--top', type=int, default=20)
    p.add_argument('--points', type=int, help='add the course over time with this many iterations')
    p.add_argument('--band', action='store_true', help='add lowest and highest seed')
    p.add_argument('--agg', choices=['sum', 'mean', 'plain', 'median', 'max'], help='how provinces combine, if not as the key wants')
    p = add('compare', compare, 'what differs in run B from run A, and is it more than dice', 'compare base more\ncompare base more TN_ProvPrc1 --in France --scope province\ncompare base more --metric "mean(\\"NM_FillLifeC\\")"')
    p.add_argument('a')
    p.add_argument('b')
    p.add_argument('keys', nargs='*', help='keys to look at by region (or --scope)')
    places(p)
    p.add_argument('--top', type=int, default=10)
    p.add_argument('--all', action='store_true', help='also show what dice explain')
    p = add('checks', checks, 'sanity checks of a run', 'checks base\nchecks base --all')
    p.add_argument('run')
    p.add_argument('--all', action='store_true', help='also those that are fine')
    p = add('graphs', graphs, "MEIOU's own sim graphs: the list, or one as numbers", 'graphs base\ngraphs base prices --points 8')
    p.add_argument('run')
    p.add_argument('graph', nargs='?')
    p.add_argument('--search', nargs='+')
    p.add_argument('--points', type=int, default=12)
    limit(p, 40)
    p = add('history', history, 'compare a run with real history; without a run: what can be compared', 'history\nhistory base --places\nhistory base --metric population --top 10')
    p.add_argument('run', nargs='?')
    p.add_argument('--metric')
    p.add_argument('--places', action='store_true', help='what all sources together say about each place, strongest deviations first')
    p.add_argument('--scope', help='only group, province, region or country')
    p.add_argument('--top', type=int, default=15)
    p.add_argument('--all', action='store_true', help='also what cannot be compared, with the reason')
    p = add('sweep', sweep, 'one run for each of several values of a knob', 'sweep v3.0-dev --knob needs.direct_food_SF --values 0.75,0.85,0.95 --seeds 4 --metric "mean(\\"TN_ProvPrc1\\")"\nsweep --like base --knob urban.all.out --values 0.8:1.2:5')
    run_like(p)
    p.add_argument('--knob', '-k', required=True, metavar='ID')
    p.add_argument('--values', '-v', required=True, help='1.1,1.3 or from:to:count')
    p.add_argument('--factor', action='store_true', help='the values are factors')
    p.add_argument('--metric', '-m', metavar='FORMULA', help='one number of each run (waits)')
    p.add_argument('--wait', '-w', action='store_true')
    p = add('optimize', optimize, 'find the values of 1 to 4 knobs that bring a number where you want it', 'optimize v3.0-dev --knob needs.direct_food_SF=0.6:1 --metric "mean(\\"NM_FillLifeC\\")" --want 0.825 --budget 12\noptimize --like base --knob urban.all.out --knob needs.direct_food_SF --metric "world(\\"Total Wealth\\")" --max')
    run_like(p, 4)
    p.add_argument('--knob', '-k', type=ranged, action='append', required=True, metavar='ID[=FROM:TO[:STEP]]', help='a knob and the range to search (default: its own range)')
    p.add_argument('--metric', '-m', required=True, metavar='FORMULA')
    x = p.add_mutually_exclusive_group(required=True)
    x.add_argument('--want', type=float, metavar='NUMBER')
    x.add_argument('--max', action='store_true')
    x.add_argument('--min', action='store_true')
    p.add_argument('--budget', type=int, default=12, help='most points to try; each is one run with all seeds (12)')
    p.add_argument('--tolerance', type=float, default=0.0, help='near enough to --want')
    p.add_argument('--no-check', action='store_true', help='do not repeat the best point with other dice')
    p = add('export', export, 'write a file: popinit (start state), patch (changed numbers), files (the changed script files), csv', 'export more patch\nexport base csv Class_Total TN_ProvPrc1 --scope region -o regions.csv\nexport more popinit')
    p.add_argument('run')
    p.add_argument('what', choices=['popinit', 'patch', 'files', 'csv'])
    p.add_argument('keys', nargs='*', help='csv: these keys (default: all)')
    p.add_argument('--scope')
    p.add_argument('--iter', type=int)
    p.add_argument('--output', '-o', metavar='FILE', help='file or folder; - = standard output')
    p.add_argument('--force', action='store_true', help='overwrite')
    p.add_argument('--mock-too', action='store_true', help=argparse.SUPPRESS)
    p = add('apply', apply, "save the changed numbers of your own work back into the MEIOU folder of this machine they came from: exactly the numbers, constants.txt included. Never commits. Versions from GitHub are refused: `export RUN patch`. Without arguments: earlier saves",
            'apply more --dry-run\napply more\napply more --start\napply --set needs.direct_food_SF=0.95 --to ~/Projects/MEIOUandTaxes\napply --undo 1f2e3d4c5b6a7988')
    p.add_argument('run', nargs='?', help='the numbers of this run (its fixes and climate scenario too)')
    p.add_argument('--start', action='store_true', help='write the start state of the run (events/00-POP_Init-*.txt) instead of its numbers')
    p.add_argument('--to', metavar='FOLDER', help='with --set: the MEIOU folder. A run goes back into the folder or checkout it came from; naming another one is refused')
    p.add_argument('--set', '-S', type=pair, action='append', default=[], metavar='ID=VALUE', help='without a run: this knob or number')
    p.add_argument('--scale', type=pair, action='append', default=[], metavar='ID=FACTOR')
    p.add_argument('--source', '-s', help='with --set: a branch of a checkout of this machine (local:...) instead of a folder')
    p.add_argument('--with-patch', action='append', metavar='ID', help='with --set: this fix as well (see `patches`)')
    p.add_argument('--dry-run', '-n', action='store_true', help='show what would change')
    p.add_argument('--choose', type=chosen, action='append', default=[], metavar='CONFLICT=OPTION', help='answer an open question')
    p.add_argument('--values', choices=['ours', 'theirs'], help='where the folder has another value than the run started from: write ours or keep theirs')
    p.add_argument('--generated', action='store_true', help='also write files that a script of MEIOU overwrites the next time it runs')
    p.add_argument('--no-fixes', action='store_true', help='without the fixes of the run')
    p.add_argument('--no-climate', action='store_true', help='without its climate scenario')
    p.add_argument('--undo', metavar='SAVE', help='take a save back, if nobody changed its files since')
    limit(add('queue', queue, 'running and waiting simulations with estimates', 'queue'))
    add('cancel', cancel, 'stop waiting or running runs', 'cancel last').add_argument('run', nargs='+')
    add('delete', delete, 'delete own runs and their results', 'delete 1f2e3d4c5b6a7988').add_argument('run', nargs='+')
    s = group('tokens', 'API tokens: let scripts and agents use a server in your name')
    p = add('create', tokens_create, 'make a token; its text is shown only now', 'tokens create "tuning agent" --scope run --days 30\nSIMMEIOU_CODE=... simmeiou tokens create laptop --server https://sim.example.org --login Ann', s)
    p.add_argument('name')
    p.add_argument('--scope', choices=['read', 'run'], default='read', help='read: look only (default); run: also simulate')
    p.add_argument('--days', type=int, default=90, help='valid for this many days, 0 = until revoked (90)')
    p.add_argument('--login', metavar='NAME', help='on a server that asks who you are: your name there; the code comes from SIMMEIOU_CODE or standard input')
    add('list', tokens_list, 'list your tokens', 'tokens list', s)
    add('revoke', tokens_revoke, 'end a token', 'tokens revoke "tuning agent"', s).add_argument('token', help='id or name')
    p = add('mcp', None, 'MCP server on standard input and output, for assistants that speak MCP', 'mcp\nmcp --folder ~/Projects/MEIOUandTaxes\nmcp --server https://sim.example.org')
    p.add_argument('--exports', metavar='FOLDER', help='folder for exported files (default: the current one)')
    p.add_argument('--folder', metavar='FOLDER', action='append', default=[], help='MEIOU folder on this machine the assistant may use (several times); others only if they are sources already')
    p.add_argument('--allow-save', action='store_true', help="the assistant may write the changed numbers of your runs into the MEIOU folder of this machine they came from (without it: only show what would change)")
    p.add_argument('--any-folder', action='store_true', help='the assistant may name any folder of this machine and make it a source. It reads texts of strangers (commits, pull requests) that may ask it to')
    add('guide', None, 'how to use the API and read results, written for language models', 'guide')
    p = add('schema', None, 'JSON schema of what a command gives with --json', 'schema query\nschema compare')
    p.add_argument('of', nargs='*', metavar='COMMAND')
    return ap


class Progress:
    """one line on standard error that changes on a terminal; elsewhere a line now and then"""

    def __init__(self, on):
        self.on, self.tty, self.last, self.open = on, sys.stderr.isatty(), 0, False

    def __call__(self, line, done=False):
        if not self.on or not line and not self.open:
            return
        line = text.clean(line).replace('\n', ' ')
        if self.tty:
            sys.stderr.write('\r\x1b[K' + line[:150] + ('\n' if done and line else ''))
            self.open = not done
        elif line and (done or time.monotonic() - self.last > 20):
            sys.stderr.write(line + '\n')
            self.last = time.monotonic()
        sys.stderr.flush()


def code_of(e):
    return 5 if e.status in (401, 403) else 3 if e.status in (404, 409, 410, 415, 422) else 1 if e.status == 500 else 4


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        with contextlib.suppress(AttributeError, ValueError):
            s.reconfigure(encoding='utf-8', errors='replace')
    a = parser().parse_args(argv)
    opt = lambda k, d=None: getattr(a, k, d)
    as_json = opt('json', False)

    def give(out):
        print(re.sub(r'[\x7f-\x9f\u200b-\u200f\u2028-\u202e\u2060-\u206f\ufeff]', lambda m: f'\\u{ord(m[0]):04x}', json.dumps(out, ensure_ascii=False, separators=(',', ':'))))
    if a.full == 'schema':
        give(schema.of(' '.join(a.of)))
        return 0
    logging.basicConfig(level=logging.ERROR, stream=sys.stderr, format='%(message)s')
    if a.full == 'sources list':
        a.query = ' '.join(a.words)
    say = Progress(not opt('quiet', False))
    api = None
    try:
        token = None
        if opt('token_file'):
            with open(a.token_file, encoding='utf-8') as f:
                token = f.read().strip()
        if a.full == 'guide' and not opt('server'):
            from ..openapi import guide
            print(guide(True))
            return 0
        api = connect(opt('server'), token, opt('direct', False), opt('data'), opt('eu4'), lambda t: say(t, True))
        if a.full == 'guide':
            print(api.raw('GET', '/guide.md')[1].decode())
            return 0
        if a.full == 'mcp':
            from ..mcp import serve
            for f in a.folder:                                      # chosen by a person: known from now on
                Lab(api).source(os.path.abspath(os.path.expanduser(f)))
            return serve(api, a.exports or os.getcwd(), a.any_folder, a.allow_save)
        lab = Lab(api, say)
        out = a.f(lab, a)
        if out is None:
            return 0
        if api.mock and out.get('mock') is None:
            out['mock'] = True
        if as_json:
            give(out)
        else:
            text.show(out, a)
        if a.full in ('run', 'status') and out.get('state') in ('failed', 'cancelled'):
            return 1
        return 6 if a.full in ('run', 'status') and opt('wait') and out.get('state') in ('queued', 'running') else 0
    except ApiError as e:
        say('', True)
        if as_json:
            give(e.body())
        else:
            text.print(f'{e.error}' + (f'\n  {e.hint}' if e.hint else ''), file=sys.stderr)
        return code_of(e)
    except KeyboardInterrupt:
        say('', True)
        if api and api.direct:                                      # nobody would finish what was started here
            api.drop()
        print('interrupted' + ('' if a.full != 'optimize' else ': finished runs are kept, the same command goes on where it stopped'), file=sys.stderr)
        return 130
    except BrokenPipeError:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 0
    except OSError as e:
        print(f'{e.strerror or e}: {e.filename or ""}', file=sys.stderr)
        return 4
    finally:
        if api:
            api.close()
