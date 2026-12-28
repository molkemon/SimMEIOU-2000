"""The description of the API against the API: every route, every parameter, real answers."""
import inspect, json, re

import pytest

import little
from simlab import agents, app, openapi

COMMON = {'run_query': 'agents ground chosen_rows world_query', 'compare_query': 'ground sides iteration compare_world', 'compare_metric': 'sides measured', 'run_metric': 'measured', 'run_series': 'groups_of', 'run_table': 'groups_of iteration',
          'export_csv': 'groups_of iteration', 'compare_table': 'sides groups_of iteration', 'compare_world': 'sides', 'compare_movers': 'sides groups_of iteration', 'judged': 'iteration'}


def routes():
    for r in app.ROUTES:
        if r.path.startswith('/api'):
            for m in r.methods - {'HEAD'}:
                yield m, re.sub(r'\{(\w+):\w+\}', r'{\1}', r.path.removeprefix('/api')), inspect.getclosurevars(r.endpoint).nonlocals['f']


def test_every_route_is_described_and_nothing_else():
    assert {f'{m} {p}' for m, p, _ in routes()} == set(openapi.OPS)


def test_every_parameter_is_described():
    """what a handler (and its helpers) reads from the query against what the description names"""
    def source(f):
        f = inspect.unwrap(f)
        inner = inspect.getclosurevars(f).nonlocals.get('f')                # behind local_only
        return inspect.getsource(inner or f)
    helpers = {n: getattr(m, n) for m in (agents, app) for n in dir(m) if inspect.isfunction(getattr(m, n))}

    def read(name, f):
        text = source(f)
        got = set(re.findall(r"""(?:query_params(?:\.get\(|\[)|\bq\.get\()\s*'(\w+)'""", text)) | set(re.findall(r"""(?:number|words|flag)\(request, '(\w+)'""", text))
        if 'ref_of(request)' in text:
            got.add('ref')
        if 'for x in (\'a\', \'b\')' in text:
            got |= {'a', 'b'}
        for h in COMMON.get(name, '').split():
            if h in helpers and h != name:
                got |= read(h, helpers[h])
        return got
    for m, p, f in routes():
        if m != 'GET' and p != '/sources/{id}/prepare':
            continue
        want = set(openapi.OPS[f'{m} {p}']['params'])
        got = read(f.__name__, f) - {'fields'} - ({'scope'} if p == '/compare/metric' else set())          #  looks at it, it has none
        assert got == want, (p, 'read but not described:', got - want, 'described but not read:', want - got)


SCHEMAS = {**openapi.SCHEMAS, **openapi.HERE}


def misfit(value, schema, where='answer'):
    """what does not fit, or None. The few parts of JSON Schema that openapi.py uses"""
    if '$ref' in schema:
        return misfit(value, SCHEMAS[schema['$ref'].rsplit('/', 1)[1]], where)
    if 'anyOf' in schema:
        bad = [misfit(value, s, where) for s in schema['anyOf']]
        return None if None in bad else bad[0]
    kind = schema.get('type')
    if kind:
        good = {'object': dict, 'array': list, 'string': str, 'integer': int, 'number': (int, float), 'boolean': bool, 'null': type(None)}[kind]
        if not isinstance(value, good) or isinstance(value, bool) and kind in ('integer', 'number'):
            return f'{where} is {json.dumps(value)[:80]}, not {kind}'
    if 'enum' in schema and value not in schema['enum']:
        return f'{where} is {value!r}'
    if isinstance(value, dict):
        for k in schema.get('required', ()):
            if k not in value:
                return f'{where} has no {k}'
        for k, v in value.items():
            s = schema.get('properties', {}).get(k, schema.get('additionalProperties', {}))
            if s is False:
                return f'{where}.{k} is not described'
            if s and (bad := misfit(v, s, f'{where}.{k}')):
                return bad
    if isinstance(value, list) and schema.get('items'):
        for n, v in enumerate(value[:300]):
            if bad := misfit(v, schema['items'], f'{where}[{n}]'):
                return bad
    return None


def test_real_answers_fit(make_lab, tmp_path):
    """one real call of (almost) every route; the rest is listed, so that a new route needs a decision"""
    mod, game = little.make(tmp_path / 'little')
    lab = make_lab(eu4=str(game))
    c = lab.local()
    c.post('/sources/resolve', {'input': 'v3.0-dev'})
    ref = c.post('/folders', {'path': str(mod)})['id']
    spec = {'ref': ref, 'iters': 4, 'seeds': 2, 'record': {'province_every': 2, 'keys': ['Class_Total']}}
    a = c.run(ref, name='a', iters=4, seeds=2, record=spec['record'])['id']
    b = c.run(ref, name='b', iters=4, seeds=2, record=spec['record'], overrides=[{'target': little.YIELD, 'value': 1.2}])['id']
    knob = c.read('/knobs', ref=ref)['knobs'][0]['id']
    world = c.read(f'/runs/{a}/query', scope='world')['items'][0]['key']
    token = c.post('/tokens', {'name': 'x'})['id']
    sweep = c.post('/sweeps', {'base': spec, 'knob': little.YIELD, 'values': [1.3]})['id']
    query = {'GET /literals': {'q': 'Small'}, 'GET /source': {'file': 'keys.txt'}, 'GET /knob': {'id': knob}, 'GET /code/explain': {'name': 'Small_Harvest'}, 'GET /code/diff': {'against': ref}, 'GET /code/about': {'name': 'Small_Harvest'}, 'GET /search': {'q': 'small'}, 'GET /sources/{id}/diff': {'against': ref}, 'GET /runs/{id}/query': {'keys': 'Class_Total', 'points': 2, 'band': 1},
             'GET /runs/{id}/metric': {'expr': 'sum("Class_Total")'}, 'GET /compare/metric': {'expr': 'sum("Class_Total")'}, 'GET /runs/{id}/series': {'keys': world, 'band': 1}, 'GET /compare/movers': {'keys': 'Class_Total'},
             'GET /compare/query': {'keys': 'Class_Total', 'scope': 'area'}, 'GET /queue/estimate': {'iters': 5}, 'GET /runs/{id}/table': {'keys': 'Class_Total'}, 'GET /compare': {'keys': 'Class_Total'}}
    bodies = {'POST /login': {}, 'POST /tokens': {'name': 'y'}, 'POST /sources/resolve': {'input': 'v3.0-dev'}, 'POST /runs': spec, 'PATCH /runs/{id}': {'name': 'c'}, 'POST /sweeps': {'base': spec, 'knob': little.YIELD, 'values': [1.4]},
              'POST /queue/order': {'run_ids': []}, 'POST /queue/pause': {'paused': False}, 'POST /baseline': {'id': None}, 'POST /queue/estimate': {}, 'POST /refs/fetch': {}, 'POST /sources/refresh': {}, 'POST /runs/{id}/cancel': {}, 'POST /logout': {},
              **dict.fromkeys(('POST /changes', 'POST /changes/patch', 'POST /changes/files'), {'run': b}), 'POST /apply/preview': {'run': b}}
    left_out = {'POST /saves', 'POST /saves/upload', 'GET /runs/{id}/politics',              # test_savegame.py
                'GET /sources/{id}/events', 'GET /runs/{id}/events', 'GET /queue/events', 'POST /runs/{id}/move', 'POST /setup', 'POST /folders', 'POST /folders/detect', 'POST /repos', 'DELETE /repos/{id}', 'DELETE /folders/{id}'}
    order = sorted(openapi.OPS, key=lambda k: k.startswith('DELETE'))
    assert misfit(c.read('/compare/query', a=a, b=b), SCHEMAS['Comparison']) is None and misfit(c.read('/nothing', 404), SCHEMAS['Error']) is None
    assert misfit(c.read('/search', ref=ref), SCHEMAS['Found']) is None and misfit(c.read(f'/runs/{a}/query', scope='world', points=2, band=1), SCHEMAS['Query']) is None
    for k in order:
        if k in left_out:
            continue
        if k == 'POST /apply':
            bodies[k] = {'token': c.post('/apply/preview', bodies['POST /apply/preview'])['token']}
        if k == 'POST /apply/start':
            bodies[k] = {'run': bodies['POST /apply/preview']['run']}
        if k == 'POST /ingame':
            bodies[k] = {'sha': c.read('/ingame')['items'][0]['sha']}
        if k == 'POST /apply/undo':
            bodies[k] = {'id': c.read('/apply')['saves'][0]['id']}
        method, path = k.split()
        o = openapi.OPS[k]
        own = ref if path.startswith('/sources/') else sweep if path.startswith('/sweeps/') else token if path.startswith('/tokens/') else a
        params = {**({'ref': ref} if 'ref' in o['params'] else {}), **({'a': a, 'b': b} if 'a' in o['params'] else {}), **query.get(k, {})}
        path = path.replace('{id}', own).replace('{gid}', 'prices').replace('{name}', 'provinces.png')
        r = c.request(method, path, params=params, **({'content': json.dumps(bodies.get(k, {})), 'headers': {'Content-Type': 'application/json'}} if method != 'GET' else {}))
        assert r.status_code == o['status'], (k, r.status_code, r.text[:300])
        got = r.headers.get('content-type', '').split(';')[0]
        assert got == o['mime'] or o['mime'].endswith('/*') and got.startswith(o['mime'][:-1]), (k, got)
        if got == 'application/json':
            assert not (bad := misfit(r.json(), o['returns'])), (k, bad)


def test_document(lab):
    here, there = lab.local().read('/openapi.json'), lab.public().read('/openapi.json')
    assert '/api/folders' in here['paths'] and '/api/folders' not in there['paths'] and '/api/fs/list' not in there['paths'] and 'folder' not in there['components']['schemas']['Source']['properties']['kind']['enum']
    text = json.dumps(here)
    assert set(re.findall(r'#/components/schemas/(\w+)', text)) <= set(here['components']['schemas'])
    run = here['paths']['/api/runs']
    assert run['post']['security'] == [{'token': ['run']}] and run['get']['security'] == [{'token': ['read']}] and here['paths']['/api/tokens']['post']['security'] == [{'session': []}]
    assert {p['name'] for p in here['paths']['/api/runs/{id}']['get']['parameters']} == {'id', 'wait', 'fields'}


def test_guide(lab):
    here, there = (c.get('/guide.md').text for c in (lab.local(), lab.token()))
    assert 'Bearer <token>' in there and 'only answers on this machine' in here and 'only answers on this machine' not in there and '<!--' not in here + there
    known = {re.sub(r'\{\w+\}', '*', p) for _, p, _ in routes()}
    for path in re.findall(r'/api(/[^\s`?",)]+)', here):
        assert re.sub(r'<[^>]+>', '*', path) in known or path == '/runs/<run>/history', path
    assert len(here) < 9000


def test_examples_of_the_guide_are_valid():
    """every formula in the guide can be read"""
    from simlab import metric
    text = openapi.guide(True)
    found = re.findall(r'(?:world|sum|growth|country|mean)\((?:"[^"]+"|world="[^"]+")(?:, ?(?:"\w+"|\w+=(?:"[^"]+"|-?\d+)))*\)', text)
    assert len(found) >= 6
    for f in found:
        metric.parse(f)
