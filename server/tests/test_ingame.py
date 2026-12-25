"""Sims from the game itself: the end states MEIOU commits as events/00-POP_Init-*.txt, opened as runs"""
import importlib.util, shutil, struct

import numpy as np
import pytest

from conftest import commit, git
from simlab.config import OFFICIAL_OWNER as O, ROOT

spec = importlib.util.spec_from_file_location('popinit_of_the_tests', ROOT / 'tools/popinit.py')
P = importlib.util.module_from_spec(spec)
spec.loader.exec_module(P)
BRANCH = f'remote:{O}:v3.0-dev'
NAME = 'events/00-POP_Init-0.txt'


def sim(people, iters=350, eol='\n'):
    """the file of a sim with {province: people}, every one of them with half of it as peasants and food at 1.5"""
    p = P.PopInit()
    for side, ids, codes in ((p.prov, list(people), ['aaa', 'aab', 'aac']), (p.ctry, ['AAA'], ['iter'])):
        side.ids, side.codes = np.array(ids), np.array(codes)
        side.val = np.array([[v * 1000, v * 500, 1500 if v else 0] for v in people.values()] if side is p.prov else [[iters * 1000]], np.int64)
        side.flag_off, side.mod_off = [0] * (len(ids) + 1), [0] * (len(ids) + 1)
    return P.dump(p, eol)[0].decode()


@pytest.fixture
def sims(hub):
    """two sims on GitHub, the second with Windows line ends, and the first one once more in another branch"""
    git(hub.work, 'checkout', '-q', '-B', 'v3.0-dev', 'v3.0-dev')
    sha = {'one': commit(hub.work, {NAME: sim({1: 100, 2: 40})}, 'new SIM'), 'two': commit(hub.work, {NAME: sim({1: 90, 2: 0}, 50, '\r\n')}, 'shallow SIM')}
    git(hub.work, 'checkout', '-q', '-b', 'other', hub.sha['dev1'])
    commit(hub.work, {NAME: sim({1: 100, 2: 40})}, 'the same again')
    git(hub.work, 'checkout', '-q', 'v3.0-dev')
    hub.push(O, 'v3.0-dev', 'other')
    return sha


def values(c, id, keys, scope='province'):
    d = c.read(f'/runs/{id}/table', keys=keys, scope=scope).content
    n, k = struct.unpack('<II', d[:8])
    return np.frombuffer(d, '<f4', n * k, 8 + 4 * n).reshape(k, n).tolist()


def fetched(lab, c):
    lab.core.sources.mirror.refresh(O)
    lab.core.sources.memo.clear()
    c.read('/sources')


def opened(c, sha):
    r = c.post('/ingame', {'sha': sha})
    return c.read(f"/runs/{r['id']}", wait=20)


def test_list_and_open(lab, sims):
    c = lab.public('Ann')
    fetched(lab, c)
    items = c.read('/ingame')['items']
    assert [x['subject'] for x in items if x['sha'] in sims.values()] == ['shallow SIM', 'new SIM'] and 'the same again' not in {x['subject'] for x in items}
    assert {x['state'] for x in items} == {None}
    r = opened(c, sims['one'])
    assert (r['state'], r['iters'], r['iter'], r['ingame'], r['author'], r['engine'], r['sha']) == ('done', 350, 350, True, 'Dev', 'Europa Universalis IV', sims['one']), r['error']
    assert values(c, r['id'], 'Class_Total,SF_Total,TN_ProvPrc1') == [[100, 40], [50, 20], [1.5, 1.5]]
    # it is not among the runs of the people here, nobody waits for it, and the same one is not read twice
    assert r['id'] not in {x['id'] for x in c.read('/runs')} and not c.read('/queue')['running']
    assert next(x for x in c.read('/ingame')['items'] if x['sha'] == sims['one'])['state'] == 'done'
    assert opened(c, sims['one'][:9])['id'] == r['id']
    short = opened(c, sims['two'])
    assert short['iters'] == 50
    v = values(c, short['id'], 'Class_Total')[0]
    assert v[0] == 90 and v[1] != v[1]                              # nobody lives there: no value
    b = c.run(BRANCH)
    for path, q in (('/compare', {'keys': 'Class_Total'}), ('/compare/world', {}), ('/compare/movers', {'keys': 'Class_Total'})):
        c.read(path, a=r['id'], b=b['id'], **q)
    c.read(f"/runs/{r['id']}/checks"), c.read(f"/runs/{r['id']}/index")


def test_what_goes_wrong(lab, hub, sims):
    c = lab.public('Ann')
    fetched(lab, c)
    c.post('/ingame', {'sha': 'x'}, 422)
    c.post('/ingame', {'sha': hub.sha['dev3']}, 404)                # a commit without a sim
    bad = opened(c, hub.sha['dev2'])                                # an empty file
    assert bad['state'] == 'failed' and 'cannot be read' in bad['error'], bad
    r = opened(c, sims['one'])
    c.read(f"/runs/{r['id']}/export/popinit", 422)
    c.send_json('DELETE', f"/runs/{r['id']}", status=403)
    # after the space was needed for something else it is read again
    key = lab.core.db.one('select result from runs where id=?', r['id'])['result']
    shutil.rmtree(lab.core.jobs.runs_dir / key)
    lab.core.db.run('delete from results where key=?', key)
    assert opened(c, sims['one'])['state'] == 'done' and values(c, r['id'], 'SF_Total') == [[50, 20]]
