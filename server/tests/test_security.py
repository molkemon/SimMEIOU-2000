"""Login, cross-site requests, limits, and above all: nothing about this machine's own files on the public listener."""
import http.client, json, re, time

import pytest

from conftest import ADD, git
from simlab.app import ROUTES
from simlab.config import OFFICIAL_OWNER as O
from simlab.errors import Fail

BRANCH = f'remote:{O}:v3.0-dev'
JSON = {'Content-Type': 'application/json'}


# ---- login
def test_login(lab):
    code = lab.core.auth.admit('Ann')
    c = lab.anonymous()
    for path in ('/me', '/runs', '/sources', '/queue', '/status', '/queue/events', '/static?ref=x', '/nothing'):
        assert c.get(path).status_code == 401
    for body in ({}, {'name': 'Ann'}, {'name': 'Ann', 'code': 'x'}, {'name': 'Bob', 'code': code}, {'name': ['Ann'], 'code': code}, [], 'x', {'name': 'Ann', 'code': ''}):
        assert c.request('POST', '/login', content=json.dumps(body), headers=JSON).status_code in (401, 422)
    r = c.request('POST', '/login', content=json.dumps({'name': 'ann', 'code': f' {code.upper()} '}), headers=JSON)
    assert r.json() == {'name': 'Ann', 'admin': False}
    ck = r.headers['set-cookie'].lower()
    assert 'httponly' in ck and 'samesite=strict' in ck and 'path=/' in ck
    me = c.read('/me')
    features = me.pop('features')
    assert features.pop('history') in (True, False) and features == {'local_sources': False, 'publish': False, 'git': True, 'tokens': True}
    assert me == {'name': 'Ann', 'admin': False, 'local': False, 'private_runs': False}
    value = c.cookies['simlab']
    row = lab.core.db.one('select * from sessions')
    assert value.split('.')[0] not in json.dumps(row) and code.replace('-', '') not in json.dumps(lab.core.db.all('select * from users'))
    for bad in (value[:-1] + ('0' if value[-1] != '0' else '1'), value.split('.')[0], '.', 'x.y', 'é.ü', ''):
        assert lab.core.auth.session(bad) is None
    c.post('/logout')
    c.cookies.set('simlab', value)
    assert c.get('/me').status_code == 401
    lab.core.auth.login('Ann', code, 'x')
    assert lab.core.auth.revoke('Ann')
    c.post('/login', {'name': 'Ann', 'code': code}, 401)


def knock(c, name, ip='203.0.113.9', **more):
    return c.request('POST', '/login', content=json.dumps({'name': name, **more}), headers={**JSON, 'CF-Connecting-IP': ip})


def test_closed_door(lab):
    c = lab.anonymous()
    assert c.read('/login') == {'open': False}
    assert knock(c, 'Ann').status_code == 422 and knock(c, 'Ann', code='').status_code in (401, 422)
    assert not lab.core.db.one("select 1 from users where name='Ann'")


def test_open_door(make_lab):
    lab = make_lab(open=True)
    code, c = lab.core.auth.admit('Bea'), lab.anonymous()
    assert c.read('/login') == {'open': True} and c.get('/runs').status_code == 401
    r = knock(c, ' Ann ')
    assert r.json() == {'name': 'Ann', 'admin': False} and 'max-age=31536000' in r.headers['set-cookie'].lower()
    me = c.read('/me')
    assert not me['admin'] and not me['local'] and not me['features']['local_sources'] and not me['features']['publish']
    x = lab.anonymous()
    for name in ('Ann', 'ANN', 'Bea', 'owner', 'Owner'):                        # nobody becomes somebody else
        assert knock(x, name).status_code == 409
    for name in ('', ' ', '<b>', None, ['Ann'], 'x' * 41):
        assert knock(x, name).status_code == 422
    for bad in ('guest', 'x'):                                                  # what stands in the database is no code
        assert knock(x, 'Ann', code=bad).status_code == 401
    assert knock(x, 'Bea', code=code).json()['name'] == 'Bea'
    token = c.post('/tokens', {'name': 't', 'scopes': ['read']})['token']
    t = lab.anonymous()
    t.headers['Authorization'] = f'Bearer {token}'
    assert t.get('/me').status_code == 200
    lab.core.cfg.open = False                                                   # closed again: guests are out, those with a code stay
    assert c.get('/me').status_code == 401 and t.get('/me').status_code == 401 and x.get('/me').status_code == 200
    lab.core.cfg.open = True
    assert c.get('/me').status_code == 200
    lab.core.auth.revoke('Ann')
    assert c.get('/me').status_code == 401 and knock(lab.anonymous(), 'Ann').status_code == 409


def test_nicknames(lab):
    for name in ('molkemon', 'xX_Dude_Xx', '_foo_', '[MEIOU] Bob', 'J\u00f6rg', "O'Neil", 'Mr. T!', '\u041c\u0438\u0448\u0430', '7'):
        assert lab.core.auth.admit(name)
    for name in ('', '_', '__', ' a', 'a ', '=1+1', '+a', '-a', '@a', '<b>a', 'a"b', 'a\nb', 'a\n', 'a\u202eb', 'a\x00', 'a/b', 'x' * 41):
        with pytest.raises(Fail):
            lab.core.auth.admit(name)


def test_open_door_has_a_brake(make_lab):
    lab = make_lab(open=True)
    c = lab.anonymous()
    assert [knock(c, f'Ann {i}').status_code for i in range(5)] == [200] * 3 + [429] * 2
    assert [knock(c, f'Bob {i}', f'198.51.100.{i}').status_code for i in range(40)] == [200] * 37 + [429] * 3


def test_new_code_ends_old_sessions(lab):
    c = lab.public('Ann')
    c.read('/me')
    lab.core.auth.admit('Ann')
    assert c.get('/me').status_code == 401


def test_owner_has_no_code(lab):
    lab.local().read('/me')
    for code in ('', ' ', '-'):
        assert lab.anonymous().request('POST', '/login', content=json.dumps({'name': 'Owner', 'code': code}), headers=JSON).status_code in (401, 422)


def test_guessing_is_slowed_down(lab):
    code = lab.core.auth.admit('Ann')
    c = lab.anonymous()

    def attempt(ip, code='x'):
        return c.request('POST', '/login', content=json.dumps({'name': 'Ann', 'code': code}), headers={**JSON, 'CF-Connecting-IP': ip}).status_code
    assert [attempt('203.0.113.5') for _ in range(12)] == [401] * 10 + [429] * 2
    assert attempt('203.0.113.5', code) == 429 and attempt('203.0.113.6', code) == 200
    assert [attempt(f'2001:db8::{n}') for n in range(11)][-1] == 429                 # one IPv6 network = one visitor
    from simlab.auth import client
    assert client('198.51.100.7', {'cf-connecting-ip': '1.2.3.4'}) == '198.51.100.7' and client('127.0.0.1', {'cf-connecting-ip': 'x'}) == 'unknown'


# ---- browsers on other sites
def raw(port, method, path, headers=(), body=b''):
    h = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
    h.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
    for k, v in dict(headers).items():
        h.putheader(k, v)
    if body:
        h.putheader('Content-Length', str(len(body)))
    h.endheaders(body)
    r = h.getresponse()
    out = r.status, dict(r.getheaders()), r.read(100000)
    h.close()
    return out


@pytest.mark.parametrize('side', ['local', 'public'])
def test_host_origin_and_type(lab, side):
    port = lab.cfg.port if side == 'local' else lab.cfg.public_port
    host = {'Host': f'127.0.0.1:{port}'}
    ok = 200 if side == 'local' else 401
    assert raw(port, 'GET', '/api/me', host)[0] == ok and raw(port, 'GET', '/api/me', {'Host': f'localhost:{port}'})[0] == ok
    for h in ('evil.example.org', f'evil.example.org:{port}', '127.0.0.1', f'localhost:{port + 1}', '', f'127.0.0.1:{port}.evil.org'):
        assert raw(port, 'GET', '/api/me', {'Host': h})[0] == 421, h
    path, body = ('/api/sources/refresh', b'{}') if side == 'local' else ('/api/login', b'{"name":"a","code":"b"}')
    good = {200} if side == 'local' else {401}
    assert raw(port, 'POST', path, {**host, **JSON, 'Origin': f'http://127.0.0.1:{port}'}, body)[0] in good
    for extra, want in (({'Origin': 'https://evil.example.org'}, 403), ({'Origin': 'null'}, 403), ({'Origin': f'http://localhost:{port + 1}'}, 403), ({'Sec-Fetch-Site': 'cross-site'}, 403),
                        ({'Sec-Fetch-Site': 'same-site'}, 403), ({'Content-Type': 'text/plain'}, 415), ({'Content-Type': 'application/x-www-form-urlencoded'}, 415)):
        assert raw(port, 'POST', path, {**host, **JSON, **extra}, body)[0] == want, extra
    assert raw(port, 'GET', '/api/me', {**host, 'Sec-Fetch-Site': 'cross-site'})[0] == 403
    assert raw(port, 'POST', path, {**host, **JSON}, b'x' * (1 << 20) + b'x')[0] == 413
    assert raw(port, 'POST', path, {**host, **JSON}, b'{"a":' * 5000)[0] == 400
    status, head, _ = raw(port, 'GET', '/api/me', host)
    assert "default-src 'self'" in head['Content-Security-Policy'] and head['X-Content-Type-Options'] == 'nosniff' and head['Cache-Control'] == 'no-store'
    assert not any(k.lower().startswith('access-control') for k in head) and 'uvicorn' not in str(head).lower()


def test_tunnel_pointed_at_the_wrong_port(lab):
    host = {'Host': f'127.0.0.1:{lab.cfg.port}'}
    for h in ('CF-Connecting-IP', 'Cf-Ray', 'X-Forwarded-For', 'X-Forwarded-Proto', 'Forwarded'):
        assert raw(lab.cfg.port, 'GET', '/api/me', {**host, h: 'x'})[0] == 421


def test_public_origin(make_lab):
    lab = make_lab(public_origin='https://sim.example.org')
    p, code = lab.cfg.public_port, lab.core.auth.admit('Ann')
    host = {'Host': 'sim.example.org'}
    body = json.dumps({'name': 'Ann', 'code': code}).encode()
    assert raw(p, 'GET', '/api/me', host)[0] == 401 and raw(p, 'GET', '/api/me', {'Host': f'127.0.0.1:{p}'})[0] == 421
    assert raw(p, 'POST', '/api/login', {**host, **JSON, 'Origin': 'http://sim.example.org'}, body)[0] == 403
    status, head, _ = raw(p, 'POST', '/api/login', {**host, **JSON, 'Origin': 'https://sim.example.org'}, body)
    assert status == 200 and head['set-cookie'].startswith('__Host-simlab=') and 'Secure' in head['set-cookie'] and 'Strict-Transport-Security' in head
    assert raw(lab.cfg.port, 'GET', '/api/me', host)[0] == 421
    assert raw(lab.cfg.port, 'GET', '/api/me', {'Host': f'localhost:{lab.cfg.port}'})[0] == 200


def test_web_files(lab):
    web = lab.cfg.web
    port = lab.cfg.port
    host = {'Host': f'127.0.0.1:{port}'}
    assert raw(port, 'GET', '/', host)[0] == 503
    (web / 'assets').mkdir(parents=True)
    (web / 'index.html').write_text('<title>app</title>')
    (web / 'assets/a-1.js').write_text('js')
    (web / '.hidden').write_text('no')
    (web.parent / 'outside.txt').write_text('no')
    (web / 'link.txt').symlink_to(web.parent / 'outside.txt')
    assert raw(port, 'GET', '/assets/a-1.js', host)[2] == b'js' and raw(port, 'GET', '/assets/b.js', host)[0] == 404
    for path in ('/', '/runs/5', '/../outside.txt', '/%2e%2e/outside.txt', '/..%2foutside.txt', '//etc/passwd', '/.hidden', '/link.txt', '/%5c..%5coutside.txt', '/c:/x', '/a%00b'):
        status, _, text = raw(port, 'GET', path, host)
        assert (status, text) == (200, b'<title>app</title>'), path
    assert raw(port, 'GET', '/api/nope', host)[0] == 404


def test_errors_show_no_insides(lab, monkeypatch):
    c = lab.public()

    def boom(*a, **k):
        raise RuntimeError('/home/me/secret')
    monkeypatch.setattr(lab.core.jobs, 'queue', boom)
    r = c.get('/queue')
    assert r.status_code == 500 and re.fullmatch(r'\{"error":"internal error [0-9a-f]{8}"\}', r.text)


# ---- the leak test
SECRET_NAME, SECRET_NOTE, LABEL = 'zz-hidden-run', 'zz-hidden-note', 'zz-folder-label'
PRIVATE = 'yy-private-run', 'yy-private-note', 'yy-tag', 'yy-carol', '61626.5'                   # runs of public versions, "Only for me"


@pytest.fixture
def leaky(make_lab, tmp_path, monkeypatch):
    """a lab where the owner works with a folder and a local branch: finished, running, waiting and swept runs"""
    monkeypatch.setenv('MOCK_ITER', '0.2')
    lab = make_lab(parallel=1)
    c = lab.local()
    p, sha = lab.checkout(tmp_path)
    folder = c.post('/folders', {'path': str(p), 'label': LABEL})
    repo = c.post('/repos', {'path': str(p), 'label': 'zz-repo'})
    done = c.run(folder['id'], name=SECRET_NAME, notes=SECRET_NOTE, tags=['zz-tag'], iters=2)
    c.post('/sources/resolve', {'input': sha})
    c.read('/sources')
    mine = {'visibility': 'private', 'name': PRIVATE[0], 'notes': PRIVATE[1], 'tags': [PRIVATE[2]], 'overrides': [{'target': ADD, 'op': 'set', 'value': 61626.5}]}
    private = {'private': c.run(BRANCH, iters=4, **mine)['id'], 'private_many': c.run(BRANCH, iters=2, seeds=2, **mine)['id'],
               'private_sweep': c.post('/sweeps', {'base': {'ref': BRANCH, 'iters': 2, **mine}, 'knob': ADD, 'values': [61626.5]})['sweep_id'],
               'private_of_carol': lab.public('Carol').run(BRANCH, iters=6, visibility='private', name=PRIVATE[3])['id']}
    branch = f"local:{repo['id']}:secret-branch"
    c.post('/queue/pause', {'paused': True})                    # until all are prepared: then the first one is the first to run
    sweep = c.post('/sweeps', {'base': {'ref': folder['id'], 'iters': 300, 'name': SECRET_NAME}, 'knob': ADD, 'values': [71828.5, 32.5]})
    twin = c.run(branch, False, iters=300, name=SECRET_NAME)
    private['private_waiting'] = c.run(BRANCH, False, iters=290, **mine)['id']
    many = c.post('/runs', {'ref': folder['id'], 'iters': 2, 'seeds': 3, 'name': SECRET_NAME})
    member = c.read(f"/ensembles/{many['id']}")['runs'][0]['id']
    end = time.time() + 40
    while lab.core.db.all("select 1 from runs where state='queued' and result is null"):
        assert time.time() < end
        time.sleep(0.05)
    c.post('/queue/pause', {'paused': False})
    c.until(sweep['runs'][0]['id'], 'running')
    hidden = {'run': done['id'], 'running': sweep['runs'][0]['id'], 'waiting': twin['id'], 'swept': sweep['runs'][1]['id'], 'sweep': sweep['sweep_id'],
              'many': many['id'], 'member': member, 'sha': sha, 'snapshot': done['source']['snapshot'], 'folder': folder['id'], 'branch': branch, 'path': str(p), 'private': private}
    words = [hidden[k] for k in ('run', 'running', 'waiting', 'swept', 'sweep', 'many', 'member', 'sha', 'snapshot', 'path', 'branch')]
    words += [SECRET_NAME, SECRET_NOTE, 'zz-', LABEL, 'secret-branch', 'secret-subject', sha[:7], 'folder:', 'local:', 'local_branch', str(tmp_path), '71828.5']
    return lab, hidden, words


def forms(w):
    """a Windows path is written in several ways: as it is, in JSON, with slashes"""
    return {w, json.dumps(w)[1:-1], w.replace('\\', '/')}


def check(r, words, asked=''):
    seen = r.text + str(dict(r.headers))
    for w in {f for w in words for f in forms(w)}:
        assert w not in seen, f'{w!r} is visible in {asked}: {seen[:600]}'


@pytest.mark.parametrize('who', ['visitor', 'admin', 'owner', 'visitor token', 'owner token'])
def test_no_leaks_anywhere(leaky, who, monkeypatch):
    monkeypatch.setattr('simlab.tokens.PER_MINUTE', 10 ** 6)
    monkeypatch.setattr('simlab.app.PER_MINUTE', 10 ** 6)
    lab, h, words = leaky
    here = lab.local()                                      # the words are good bait: this side shows them
    seen = here.get('/runs').text + here.get('/sources').text + here.get('/queue').text + here.get('/folders').text + here.get(f"/ensembles/{h['many']}").text
    assert [w for w in words if not any(f in seen for f in forms(w))] == []
    # same person, logged in from outside: still nothing
    owner, admin, token = who.startswith('owner'), who in ('owner', 'admin'), who.endswith('token')
    if not owner:                                           # private runs of public versions: the owner sees them from outside too, nobody else does
        seen = here.get('/runs').text
        assert [w for w in (*PRIVATE, *(x for k, x in h['private'].items() if k != 'private_waiting')) if w not in seen] == []
        words = [*words, *PRIVATE, 'yy-', *h['private'].values()]
    v = lab.token(who.split()[0].title()) if token else lab.public('Owner' if owner else 'Visitor', admin)
    assert v.read('/me')['local'] is False
    own = v.run(BRANCH, False, iters=3)['id']
    gone = 'f' * 16
    ids = [h[k] for k in ('run', 'running', 'waiting', 'swept', 'many', 'member')] + ([] if owner else [x for k, x in h['private'].items() if k != 'private_sweep'])
    sweeps = [h['sweep']] + ([] if owner else [h['private']['private_sweep']])
    refs = [h['folder'], f"{h['folder']}@{h['snapshot']}", h['branch'], f"{h['branch']}@{h['sha']}", f"commit:{h['sha']}", *(f'run:{h[k]}' for k in ('run', 'running', 'waiting')), *([] if owner else [f"run:{h['private']['private']}"]),
            f"remote:{O}:v3.0-dev@{h['sha']}", f"pr:{O}:1@{h['sha']}", f"tag:{O}:Alpha1@{h['sha']}"]
    asked = set()

    def same(method, make, real, fake, body=None):
        """a hidden thing and a made-up one get the same answer"""
        a, b = (v.request(method, make(x), content=json.dumps(body) if body is not None else None, headers=JSON) for x in (real, fake))
        assert (a.status_code, a.json()) == (b.status_code, b.json()), (method, make(real), a.text, b.text)
        assert a.status_code in (404, 422) or token and a.status_code == 403 and method != 'GET', (method, make(real), a.status_code)
        check(a, words, make(real))

    for route in ROUTES:
        path = route.path.removeprefix('/api')
        for method in route.methods - {'HEAD'}:
            asked.add((method, path))
            if '{gid}' in path or path.startswith(('/runs/{id}', '/sweeps/{id}', '/ensembles/{id}')):
                for id in ids if not path.startswith('/sweeps') else sweeps:
                    q = '?keys=Class_Total&scope=province&ids=1' if method == 'GET' else ''
                    same(method, lambda x: path.replace('{gid}', 'prices').replace('{id}', x) + q, id, gone, None if method == 'GET' else {'name': 'x', 'to': 'first'})
            elif path.startswith('/sources/{'):
                for ref in refs:
                    q = f'?against={BRANCH}' if path.endswith('diff') else ''
                    same(method, lambda x: path.replace('{id:path}', x) + q, ref, 'remote:x', None if method == 'GET' else {})
                    if q:
                        same(method, lambda x: path.replace('{id:path}', BRANCH) + '?against=' + x, ref, 'remote:x')
            elif path in ('/knobs', '/history/climate', '/knob', '/search', '/literals', '/source', '/keys', '/code', '/code/explain', '/code/about', '/code/diff', '/patches', '/static', '/map/{name}'):
                for ref in refs:
                    same(method, lambda x: path.replace('{name}', 'provinces.png') + f'?ref={x}&file=keys.txt', ref, 'remote:x')
            elif path.startswith('/changes'):
                for id in ids:
                    a, b = (v.request(method, path, content=json.dumps({'run': x}), headers=JSON) for x in (id, gone))
                    assert (a.status_code, a.text) == (b.status_code, b.text) == (404, '{"error":"unknown run"}')
                for ref in refs:
                    a = v.request(method, path, content=json.dumps({'draft': {'ref': ref}}), headers=JSON)
                    assert a.status_code == 404 and a.json() == {'error': 'unknown source'}, (ref, a.text)
                a = v.request(method, path, content=json.dumps({'run': gone, 'folder': h['folder']}), headers=JSON)
                assert a.status_code == 422
                check(a, words, path)
            elif path.startswith('/apply'):                         # saving into a folder: the same answers as for an address that does not exist
                for data in ({}, {'run': h['run'], 'folder': h['folder']}, {'run': own, 'folder': h['path']}, {'token': 'x'}):
                    a, b = (v.request(method, u, content=json.dumps(data) if method != 'GET' else None, headers=JSON) for u in (path, path.replace('apply', 'zzzzz')))
                    assert (a.status_code, a.text, set(a.headers)) == (b.status_code, b.text, set(b.headers)) and a.status_code in (403, 404, 405), (path, a.text, b.text)
                    check(a, words, path)
            elif path.startswith(('/folders', '/repos', '/fs/', '/setup', '/disk')):
                u = re.sub(r'\{id(:int)?\}', '1', path)
                r = v.request(method, u + f"?path={h['path']}", content=json.dumps({'path': h['path']}), headers=JSON)
                assert r.status_code in (404, 405) or token and r.status_code == 403, (method, u, r.status_code)
                check(r, words, u)
            elif path in ('/runs', '/sweeps') and method == 'POST':
                for ref in refs:
                    spec = {'ref': ref, 'iters': 2}
                    a = v.request('POST', path, content=json.dumps(spec if path == '/runs' else {'base': spec, 'knob': ADD, 'values': [1]}), headers=JSON)
                    assert a.status_code == 404 and a.json() == {'error': 'unknown source'}, (ref, a.text)
                for id in ids:
                    a, b = (v.request('POST', '/runs', content=json.dumps({'ref': BRANCH, 'base_run': x}), headers=JSON) for x in (id, gone))
                    assert (a.status_code, a.text) == (b.status_code, b.text) == (404, '{"error":"unknown run"}')
            elif path == '/sources/resolve':
                for text in (h['sha'], h['sha'][:9], 'secret-branch', h['path'], *refs):
                    a, b = (v.request('POST', path, content=json.dumps({'input': x}), headers=JSON) for x in (text, 'no-such-thing'))
                    assert a.status_code == 422, (text, a.text)
                    check(a, words, text)
            elif path == '/sources/refresh' or path == '/refs/fetch':
                a, b = (v.request('POST', path, content=json.dumps({'repo': x}), headers=JSON) for x in ('checkout', 'nothing'))
                assert (a.status_code, a.text) == (b.status_code, b.text) and a.status_code in (404, 429)
            elif path.startswith('/compare'):
                for id in ids:
                    for q in ('?keys=Class_Total&a={}&b=' + own, '?keys=Class_Total&b={}&a=' + own):
                        same(method, lambda x: path + q.format(x), id, gone)
            elif path == '/baseline' and method == 'POST':
                for id in ids if admin else ():
                    a, b = (v.request(method, path, content=json.dumps({'id': x}), headers=JSON) for x in (id, gone))
                    assert (a.status_code, a.text) == (b.status_code, b.text) and a.status_code == 404
            elif path == '/queue/order':
                def order():
                    return [r['id'] for r in lab.core.db.all("select id from runs where state='queued' order by pos")]
                before = order()
                check(v.request(method, path, content=json.dumps({'run_ids': ids[::-1]}), headers=JSON), words, path)
                assert before == order()
            elif path == '/queue/events':
                with v.stream('GET', path) as r:
                    text = ''
                    for line in r.iter_lines():
                        text += line
                        if line.startswith('data'):
                            break
                assert not any(w in text for w in words), text
            elif method == 'GET':
                for q in ('', '?q=zz', '?q=secret', '?kind=folder,local_branch,recent', '?mine=1', '?pinned=1', f"?q={h['sha'][:9]}", '?limit=1'):
                    r = v.get(path.replace('{path:path}', '') + q)
                    check(r, words, path + q)
    assert len(asked) > 45
    told = v.get('/openapi.json').text + v.get('/guide.md').text + v.get('/me').text
    assert not [w for w in ('/apply', 'Save', '"save', 'undo', 'folder:') if w in told]
    # what the lists do say
    src = v.read('/sources')
    assert src['folders'] == [] and all(r['kind'] == 'remote' for r in src['repos'])
    assert {s['kind'] for s in src['items']} <= {'remote_branch', 'tag', 'pr', 'commit'}
    runs = v.read('/runs')
    assert {r['id'] for r in runs} - {own} == ({r['id'] for r in here.read('/runs') if r['visibility'] == 'private'} if owner else set())
    q = v.read('/queue')
    assert q['totals'] == {'running': 1, 'waiting': 6, 'eta_all_done_s': q['totals']['eta_all_done_s']} and q['you']['waiting'] == 1 + owner and q['you']['running'] == 0
    private = [j for j in q['running'] + q['waiting'] if j.get('private')]
    assert len(private) == 6 - owner
    for j in private:
        assert set(j) == {'private', 'label', 'mine', 'state', 'pos', 'eta_start_s', 'eta_done_s', 'eta_quality'} and j['label'] == 'private sim' and not j['mine']
    assert all('run_id' not in j for j in v.read('/status')['running'])


def test_equal_public_run_shows_no_trace_of_the_hidden_one(make_lab, tmp_path, hub):
    """the owner's folder has exactly the content of a public branch, and the same run is already done"""
    lab = make_lab(parallel=1)
    c, v = lab.local(), lab.public()
    p, _ = lab.checkout(tmp_path)
    git(p, 'checkout', '-qf', 'v3.0-dev')
    f = c.post('/folders', {'path': str(p)})
    a = c.run(f['id'], iters=7)
    assert a['state'] == 'done'
    key = a['source']['snapshot']
    assert not v.read(f'/sources/{BRANCH}')['prepared'] and not any(s['prepared'] for s in v.read('/sources')['items'])
    v.read('/knobs', 409, ref=BRANCH)
    b = v.run(BRANCH, False, iters=7)
    assert b['state'] in ('queued', 'running') and not b['cached']
    assert v.until(b['id'])['cached'] is False
    assert lab.core.jobs.row(b['id'])['tree'] == key and lab.core.jobs.row(b['id'])['result'] != lab.core.jobs.row(a['id'])['result']
    # the other way round nothing is computed twice
    assert v.run(BRANCH, iters=8)['cached'] is False and c.run(f['id'], iters=8)['cached'] is True
    # a run of a public branch that the owner keeps to himself is hidden the same way
    assert c.run(BRANCH, iters=9, visibility='local')['state'] == 'done'
    assert v.run(BRANCH, iters=9)['cached'] is False


def test_only_for_me(make_lab, tmp_path):
    lab = make_lab(parallel=1)
    ann, bob, zoe, owner, here = lab.public('Ann'), lab.public('Bob'), lab.public('Zoe', admin=True), lab.public('Owner', admin=True), lab.local()
    a = ann.run(BRANCH, iters=6, visibility='private', name='secret plan')
    u = f"/runs/{a['id']}"
    assert a['visibility'] == 'private' and ann.read('/runs')[0]['visibility'] == 'private' and lab.token('Ann').read(u)['name'] == 'secret plan'
    for x in (bob, zoe, lab.token('Bob')):                                          # an admin from outside is not the owner
        assert x.read('/runs') == [] and x.read(u, 404) == {'error': 'unknown run'} and 'secret plan' not in x.get('/queue').text
    for x in (owner, here, lab.token('Owner'), lab.token('Owner', local=True)):
        assert x.read(u)['visibility'] == 'private' and [r['id'] for r in x.read('/runs')] == [a['id']]
    # an equal run of somebody else gets no trace of it, one's own is found again
    assert bob.run(BRANCH, iters=6)['cached'] is False and ann.run(BRANCH, iters=6, visibility='private')['cached'] is True
    bob.post('/runs', {'ref': BRANCH, 'base_run': a['id'], 'iters': 2}, 404)
    assert owner.run(BRANCH, iters=2, base_run=a['id'])['base_run'] == a['id'] and [r['base_run'] for r in bob.read('/runs') if r['author'] == 'Owner'] == [None]
    # who may switch: hiding is easier than showing
    zoe.send_json('PATCH', u, {'visibility': 'shared'}, 404)
    for x in (owner, here):
        x.send_json('PATCH', u, {'visibility': 'shared'}, 403)
    ann.send_json('PATCH', u, {'visibility': 'local'}, 422), ann.send_json('PATCH', u, {'visibility': None}, 422)
    lab.token('Ann').send_json('PATCH', u, {'visibility': 'shared'}, 403)
    assert ann.send_json('PATCH', u, {'visibility': 'shared'})['visibility'] == 'shared' and 'visibility' not in bob.read(u)
    bob.send_json('PATCH', u, {'visibility': 'private'}, 403), zoe.send_json('PATCH', u, {'visibility': 'private'}, 403)
    assert lab.token('Ann').send_json('PATCH', u, {'visibility': 'private'})['visibility'] == 'private'
    bob.read(u, 404)
    # several seeds are hidden and shown together, sweeps too
    m = ann.run(BRANCH, iters=3, seeds=2, visibility='private')
    one = ann.read(f"/ensembles/{m['id']}")['runs'][0]['id']
    assert ann.read(f'/runs/{one}')['visibility'] == 'private' and bob.get(f'/runs/{one}').status_code == bob.get(f"/ensembles/{m['id']}").status_code == 404
    ann.send_json('PATCH', f'/runs/{one}', {'visibility': 'shared'}, 422)
    ann.send_json('PATCH', f"/runs/{m['id']}", {'visibility': 'shared'})
    assert bob.read(f'/runs/{one}')['id'] == one
    s = ann.post('/sweeps', {'base': {'ref': BRANCH, 'iters': 2, 'name': 'sweep plan', 'visibility': 'private'}, 'knob': ADD, 'values': [3, 4]})
    assert all(r['visibility'] == 'private' for r in s['runs']) and ann.read(f"/sweeps/{s['id']}")['base']['name'] == 'sweep plan'
    bob.read(f"/sweeps/{s['id']}", 404)
    ann.send_json('PATCH', f"/runs/{s['runs'][0]['id']}", {'visibility': 'shared', 'name': 'one of them'})
    seen = bob.get(f"/sweeps/{s['id']}")
    assert len(seen.json()['runs']) == 1 and 'sweep plan' not in seen.text
    ann.post('/runs', {'ref': BRANCH, 'visibility': 'local'}, 422)


def test_private_runs_in_the_queue(make_lab, monkeypatch):
    monkeypatch.setenv('MOCK_ITER', '0.2')
    lab = make_lab(parallel=1)
    ann, bob, owner = lab.public('Ann'), lab.public('Bob'), lab.public('Owner')
    first = ann.run(BRANCH, False, iters=300, visibility='private', name='secret plan')
    ann.until(first['id'], 'running')                       # else the second one may be ready before it
    second = ann.run(BRANCH, False, iters=299, visibility='private', name='second plan')
    ann.until(second['id'], 'queued')
    q = bob.read('/queue')
    assert [set(j) >= {'private', 'label'} and 'run_id' not in j and not j['mine'] for j in q['running'] + q['waiting']] == [True, True] and 'plan' not in json.dumps(q)
    for x in (ann, owner, lab.local()):
        q = x.read('/queue')
        assert [j['name'] for j in q['running'] + q['waiting']] == ['secret plan', 'second plan']
    assert 'plan' not in bob.get('/queue').text                                     # nor from what was made ready for the others
    # somebody who watches a run loses it when it becomes private
    ann.send_json('PATCH', f"/runs/{first['id']}", {'visibility': 'shared'})
    assert bob.read('/queue')['running'][0]['name'] == 'secret plan'
    got = []
    with bob.stream('GET', f"/runs/{first['id']}/events") as r:
        for line in r.iter_lines():
            if line.startswith('event: progress') and not got:
                got.append(line)
                ann.send_json('PATCH', f"/runs/{first['id']}", {'visibility': 'private'})
    assert got and 'plan' not in bob.get('/queue').text                             # the server ended the stream
    ann.post(f"/runs/{first['id']}/cancel"), ann.post(f"/runs/{second['id']}/cancel")


def test_private_by_default(make_lab, tmp_path):
    lab = make_lab()
    here, ann, owner = lab.local(), lab.public('Ann'), lab.public('Owner')
    assert here.run(BRANCH, iters=2)['visibility'] == 'shared' and here.read('/me')['private_runs'] is here.read('/setup')['private_runs'] is False
    here.post('/setup', {'private_runs': 'yes'}, 422)
    assert here.post('/setup', {'private_runs': True})['private_runs'] is True and json.loads((tmp_path / 'config.json').read_text())['private_runs'] is True
    assert here.run(BRANCH, iters=3)['visibility'] == owner.run(BRANCH, iters=4)['visibility'] == lab.token('Owner').run(BRANCH, iters=5)['visibility'] == 'private'
    assert here.run(BRANCH, iters=3, visibility='shared')['visibility'] == 'shared'
    assert ann.read('/me')['private_runs'] is False and ann.run(BRANCH, iters=7)['visibility'] == 'shared'                 # the owner's setting is for the owner
    assert here.run(BRANCH, iters=3, visibility='local')['visibility'] == 'local'
    # what comes from a folder stays on this machine, whatever the wish is
    p, _ = lab.checkout(tmp_path)
    f = here.post('/folders', {'path': str(p)})
    r = here.run(f['id'], iters=2, visibility='private')
    assert r['visibility'] == 'local' and owner.get(f"/runs/{r['id']}").status_code == 404
    here.send_json('PATCH', f"/runs/{r['id']}", {'visibility': 'shared'})
    owner.send_json('PATCH', f"/runs/{r['id']}", {'visibility': 'private'}, 403)
    assert here.send_json('PATCH', f"/runs/{r['id']}", {'visibility': 'private'})['visibility'] == 'local'


def test_publishing_a_run(leaky):
    lab, h, words = leaky
    c, v = lab.local(), lab.public()
    c.post(f"/runs/{h['running']}/cancel"), c.post(f"/runs/{h['swept']}/cancel"), c.post(f"/runs/{h['waiting']}/cancel"), c.post(f"/runs/{h['many']}/cancel")
    u = f"/runs/{h['run']}"
    v.send_json('PATCH', u, {'visibility': 'shared'}, 404)
    c.send_json('PATCH', u, {'visibility': 'shared', 'name': 'for everyone', 'notes': 'look', 'tags': []})
    still = [w for w in words if w not in (h['run'], 'local:')]
    for path in ('', '/index', '/series?keys=Total%20Wealth', '/graphs/prices', '/checks', '/export/patch', '/export/files', '/export/csv?keys=Class_Total', '/export/popinit'):
        r = v.get(u + path)
        assert r.status_code == 200, (path, r.text[:300])
        check(r, still, path)
    r = v.read(u)
    assert r['source']['kind'] == 'published' and r['ref'] == f"run:{h['run']}" and r['sha'] is None and r['author'] == 'Owner'
    assert v.read('/source', ref=r['ref'], file='common/scripted_effects/SYS-Prod_Misc.txt')['lines'][1].endswith('1.88 }')
    check(v.get(f"/sources/{r['ref']}"), still, 'source')
    v.post('/runs', {'ref': r['ref'], 'iters': 2}, 422)                 # to look at, not to build on
    v.read(f"/sources/{h['folder']}", 404)
    assert len(v.read('/runs')) == 1
    c.send_json('PATCH', u, {'visibility': 'local'})
    v.read(u, 404)
    v.read('/keys', 404, ref=r['ref'])


def test_stream_ends_when_a_run_is_hidden_again(make_lab, monkeypatch):
    monkeypatch.setenv('MOCK_ITER', '0.1')
    lab = make_lab()
    c, v = lab.local(), lab.public()
    c.run(BRANCH, iters=1)
    r = c.run(BRANCH, False, iters=200)
    n = 0

    def seen(e, d):
        nonlocal n
        n += 1
        if n == 3:
            c.send_json('PATCH', f"/runs/{r['id']}", {'visibility': 'local'})
        return n > 60
    v.events(f"/runs/{r['id']}/events", seen)
    assert n < 10


def test_warnings_about_local_branches_stay_here(lab, tmp_path):
    c, v = lab.local(), lab.public()
    p, _ = lab.checkout(tmp_path)
    git(p, 'checkout', '-qf', 'v3.0-dev')
    git(p, 'commit', '-q', '--allow-empty', '-m', 'mine')
    c.post('/repos', {'path': str(p)})
    s = c.post('/sources/resolve', {'input': 'v3.0-dev'})
    assert 'local branch' in s['warnings'][0]
    r = c.run(s['id'])
    text = v.get(f"/runs/{r['id']}").text + v.get('/sources').text
    assert 'local branch' not in text and 'local:' not in text and 'checkout' not in text


def test_rate_limits(lab):
    c = lab.public()
    codes = [c.request('POST', '/sources/refresh', content='{}', headers=JSON).status_code for _ in range(8)]
    assert codes == [200] * 6 + [429] * 2


def test_redact(monkeypatch):
    from simlab import gitio
    from simlab.gitio import HOME, redact
    assert HOME not in redact(f'cannot open {HOME}/mods/x.txt: no') and 'mods' not in redact(f'cannot open {HOME}/mods/x.txt: no')
    monkeypatch.setitem(gitio.OURS, 'eu4', '/games/Europa Universalis IV')
    assert redact('bad: /games/Europa Universalis IV/map/a.txt line 3') == 'bad: <path> line 3'
    assert redact(r'C:\Users\me\x.txt is bad') == '<path> is bad' and redact('events/a.txt line 5') == 'events/a.txt line 5' and '/tmp' not in redact('in "/tmp/a b"')


@pytest.mark.parametrize('path', [r'C:\Users\Jane Doe\mods\x.txt', 'C:/Users/Jane Doe/mods/x.txt', 'c:/users/jane doe/mods/x.txt', r'C:\\Users\\Jane Doe\\mods\\x.txt',
                                  r'D:\mods\x.txt', 'D:/mods/x.txt', r'\\nas\mods\x.txt'])
def test_redact_on_windows(monkeypatch, path):
    """git and Python write them in different ways, and names hold blanks"""
    from simlab import gitio
    monkeypatch.setattr(gitio, 'HOME', r'C:\Users\Jane Doe')
    monkeypatch.setattr(gitio, 'WINDOWS', True)
    assert gitio.redact(f"cannot open '{path}': no") == "cannot open '<path>': no"
    assert gitio.redact('see https://example.org/a or file:3') == 'see https://example.org/a or file:3'
