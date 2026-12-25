"""API tokens: what they may do, what they never may, and that nothing but a hash is kept."""
import json, time

import pytest

from conftest import ADD
from simlab import tokens
from simlab.app import ROUTES
from simlab.config import OFFICIAL_OWNER as O
from simlab.errors import Fail

BRANCH = f'remote:{O}:v3.0-dev'
JSON = {'Content-Type': 'application/json'}


def call(c, method, path, data=None, **headers):
    return c.request(method, path, content=json.dumps({} if data is None else data), headers={**JSON, **headers})


def test_life_of_a_token(lab):
    c = lab.public('Ann')
    assert c.read('/tokens') == []
    t = c.post('/tokens', {'name': 'tuning', 'scopes': ['run'], 'expires_days': 7})
    raw = t.pop('token')
    assert raw.startswith('smt_') and len(raw) > 40 and t['scopes'] == ['read', 'run'] and t['last_used'] is None and t['expires'] > t['created']
    assert c.read('/tokens') == [t]                                                     # the text is not there again
    assert raw not in json.dumps(lab.core.db.all('select * from tokens')) and raw[4:20] not in json.dumps(lab.core.db.all('select * from tokens'))
    a = lab.anonymous()
    a.headers['Authorization'] = f'Bearer {raw}'
    me = a.read('/me')
    assert me['name'] == 'Ann' and me['admin'] is False and me['token']['name'] == 'tuning' and not me['features']['local_sources']
    assert c.read('/tokens')[0]['last_used']
    assert lab.public('Bob').read('/tokens') == []
    call(lab.public('Bob'), 'DELETE', f"/tokens/{t['id']}").status_code == 404
    assert a.get('/me').status_code == 200
    c.send_json('DELETE', f"/tokens/{t['id']}")
    assert a.get('/me').status_code == 401 and call(c, 'DELETE', f"/tokens/{t['id']}").status_code == 404


def test_bad_requests_for_a_token(lab):
    c = lab.local()
    for body in ({}, {'name': ''}, {'name': 'x', 'scopes': []}, {'name': 'x', 'scopes': ['admin']}, {'name': 'x', 'scopes': 'run'}, {'name': 'x', 'expires_days': 0},
                 {'name': 'x', 'expires_days': 1.5}, {'name': 'x', 'user': 1}, [], {'name': 'x' * 61}):
        assert call(c, 'POST', '/tokens', body).status_code == 422, body
    for _ in range(tokens.MOST):
        lab.core.tokens.create(lab.core.auth.owner(), {'name': 'x'})
    c.post('/tokens', {'name': 'x'}, 409)


def test_scopes(lab):
    r, w = lab.token(scopes=['read']), lab.token(scopes=['read', 'run'])
    assert r.post('/sources/resolve', {'input': 'v3.0-dev'})['id'] == BRANCH
    assert call(r, 'POST', f'/sources/{BRANCH}/prepare').status_code == 202
    for method, path in (('POST', '/runs'), ('POST', '/sweeps'), ('PATCH', '/runs/x'), ('DELETE', '/runs/x'), ('POST', '/runs/x/cancel'), ('POST', '/queue/order')):
        a = call(r, method, path)
        assert a.status_code == 403 and 'only read' in a.json()['error'], path
    run = w.run(BRANCH, iters=2)
    assert run['state'] == 'done' and run['author'] == 'Visitor' and r.read(f"/runs/{run['id']}")['id'] == run['id']
    w.send_json('PATCH', f"/runs/{run['id']}", {'name': 'mine'})
    other = lab.token('Other').run(BRANCH, iters=3)
    assert call(w, 'DELETE', f"/runs/{other['id']}").status_code == 403 and call(w, 'PATCH', f"/runs/{other['id']}", {'name': 'x'}).status_code == 403


def test_a_token_is_never_an_admin(lab):
    """the owner's token, on both sides, against everything an admin or the owner may do"""
    here, there = lab.token('Owner', local=True), lab.token('Owner')
    stranger = lab.token('Ann').run(BRANCH, iters=2)['id']
    for c in (here, there):
        assert c.read('/me')['admin'] is False and c.read('/me')['features']['publish'] is False
        for method, path, body in (('POST', '/queue/pause', {'paused': True}), ('POST', '/baseline', {'id': None}), ('DELETE', f'/runs/{stranger}', None), ('GET', '/tokens', None),
                                   ('POST', '/tokens', {'name': 'x'}), ('GET', '/setup', None), ('POST', '/setup', {'owner': 'x'}), ('POST', '/folders', {'path': '/'}), ('POST', '/repos', {'path': '/'}),
                                   ('POST', '/folders/detect', None), ('GET', '/fs/list', None), ('GET', '/disk', None), ('DELETE', '/folders/1', None), ('POST', '/login', {}), ('POST', '/logout', None)):
            assert call(c, method, path, body).status_code == 403, (method, path)


def test_what_is_open_is_listed():
    """a new route that writes is closed for tokens until somebody opens it here and in tokens.py"""
    open_ = set()
    for r in ROUTES:
        for m in r.methods - {'GET', 'HEAD'}:
            try:
                tokens.allowed(['read', 'run'], m, r.path.removeprefix('/api').replace('{id:path}', 'a:b/c').replace('{id}', 'x'))
                open_.add(f"{m} {r.path.removeprefix('/api')}")
            except Fail:
                pass
    assert open_ == {'POST /refs/fetch', 'POST /sources/resolve', 'POST /sources/refresh', 'POST /sources/{id:path}/prepare', 'POST /queue/estimate', 'POST /runs', 'PATCH /runs/{id}',
                     'DELETE /runs/{id}', 'POST /runs/{id}/cancel', 'POST /runs/{id}/move', 'POST /sweeps', 'POST /queue/order',
                     'POST /changes', 'POST /changes/patch', 'POST /changes/files'}                                   # these only show; /apply writes and stays closed


def test_local_sources_only_here_and_never_published(lab, tmp_path):
    p, _ = lab.checkout(tmp_path)
    folder = lab.local().post('/folders', {'path': str(p), 'label': 'mine'})['id']
    here, there = lab.token('Owner', local=True), lab.token('Owner')
    run = here.run(folder, iters=2)
    assert run['state'] == 'done' and run['visibility'] == 'local'
    there.read(f"/runs/{run['id']}", 404)
    there.post('/runs', {'ref': folder, 'iters': 2}, 404)
    for path, body in (('/runs', {'ref': folder, 'iters': 2, 'visibility': 'shared'}), ('/sweeps', {'base': {'ref': folder, 'visibility': 'shared'}, 'knob': ADD, 'values': [1]})):
        here.post(path, body, 403)
    here.send_json('PATCH', f"/runs/{run['id']}", {'visibility': 'shared'}, 403)
    there.read(f"/runs/{run['id']}", 404)


def test_cookies_origins_and_wrong_tokens(lab):
    c = lab.public('Ann', admin=True)                                                   # a valid cookie of an admin ...
    t = lab.core.tokens.create(lab.core.db.one("select * from users where name='Ann'"), {'name': 'x'})
    assert call(c, 'POST', '/queue/pause', {'paused': False}).status_code == 200
    assert call(c, 'POST', '/queue/pause', {'paused': True}, Authorization=f"Bearer {t['token']}").status_code == 403      # ... does not help a token
    assert c.get('/me', headers={'Authorization': 'Bearer smt_' + 'x' * 43}).status_code == 401
    assert c.get('/me', headers={'Authorization': 'Bearer'}).status_code == 401 and c.get('/me', headers={'Authorization': 'Basic eDp5'}).status_code == 200
    assert lab.local().get('/me', headers={'Authorization': 'Bearer nonsense'}).status_code == 401      # not silently the owner
    a = lab.token('Ann')
    assert call(a, 'POST', '/sources/resolve', {'input': 'v3.0-dev'}).status_code == 200                # no Origin needed ...
    assert call(a, 'POST', '/sources/resolve', {'input': 'v3.0-dev'}, Origin='https://evil.example.org').status_code == 403     # ... but a foreign one is refused
    assert lab.token('Ann', local=True).get('/me').status_code == 401                   # tokens of others do not open the owner's side


def test_expiry_and_ends(lab):
    a = lab.token('Ann')
    a.read('/me')
    lab.core.db.run('update tokens set expires=?', time.time() - 1)
    assert a.get('/me').status_code == 401
    lab.core.db.run('update tokens set expires=null')
    a.read('/me')
    lab.core.auth.invite('Ann')                                                         # a new code: somebody may have the old one
    assert a.get('/me').status_code == 401
    b = lab.token('Ann')
    lab.core.auth.revoke('Ann')
    assert b.get('/me').status_code == 401 and lab.core.db.all('select * from tokens') == []


def test_limits(lab, monkeypatch):
    monkeypatch.setattr(tokens, 'PER_MINUTE', 5)
    a, b = lab.token('Ann'), lab.token('Bob')
    assert [a.get('/me').status_code for _ in range(7)] == [200] * 5 + [429] * 2 and b.get('/me').status_code == 200
    c = lab.anonymous()
    wrong = [c.get('/me', headers={'Authorization': 'Bearer smt_' + 'x' * 43, 'CF-Connecting-IP': '203.0.113.5'}).status_code for _ in range(32)]
    assert wrong == [401] * 30 + [429] * 2
    assert c.get('/me', headers={'Authorization': b.headers['Authorization'], 'CF-Connecting-IP': '203.0.113.6'}).status_code == 200


@pytest.mark.parametrize('raw', ['x', 'é', 'x' * 5000, 'smt_', "smt_' or 1=1 --aaaaaaaaaaaaaaaaaaaaaaaaaaa"])
def test_strange_tokens(lab, raw):
    r = lab.anonymous().get('/me', headers={'Authorization': b'Bearer ' + raw.encode('latin-1')})
    assert r.status_code == 401


def test_a_reading_token_changes_nothing(lab, tmp_path):
    """on the machine itself a path in /sources/resolve registers a folder: for a token only when it may run and was made here"""
    p, _ = lab.checkout(tmp_path)
    q, _ = lab.checkout(tmp_path, 'second')
    c = lab.local()

    def here(scopes, local=True):
        t = lab.core.tokens.create(lab.core.auth.owner(), {'name': 'x', 'scopes': scopes}, local)['token']
        x = lab.local()
        x.headers['Authorization'] = f'Bearer {t}'
        return x
    for x in (here(['read']), here(['read', 'run'], local=False)):                  # made through the public address: not enough
        a, b = (call(x, 'POST', '/sources/resolve', {'input': path}) for path in (str(p), str(tmp_path / 'nothing')))
        assert a.status_code == b.status_code == 403 and a.json() == b.json()       # nor does it tell which folders exist
        assert c.read('/folders') == []
    known = c.post('/folders', {'path': str(p)})['id']
    reader = here(['read'])
    assert reader.post('/sources/resolve', {'input': str(p)})['id'] == known
    before = [lab.core.db.all(f'select * from {t}') for t in ('folders', 'repos', 'recent', 'runs', 'sweeps')]
    reader.post('/sources/resolve', {'input': 'v3.0-dev'}), reader.read(f'/sources/{BRANCH}'), reader.read('/runs'), reader.read('/queue')
    assert before == [lab.core.db.all(f'select * from {t}') for t in ('folders', 'repos', 'recent', 'runs', 'sweeps')]
    assert here(['read', 'run']).post('/sources/resolve', {'input': str(q)})['kind'] == 'folder' and len(c.read('/folders')) == 2
    made = c.post('/tokens', {'name': 'web', 'scopes': ['run']})                     # the web app and the command line on this machine
    assert lab.core.db.one('select here from tokens where id=?', made['id'])['here'] == 1
    v = lab.public()
    assert lab.core.db.one('select here from tokens where id=?', v.post('/tokens', {'name': 'far'})['id'])['here'] == 0
