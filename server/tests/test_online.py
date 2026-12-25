"""Against the real GitHub: SIMLAB_TEST_ONLINE=1 python -m pytest tests/test_online.py
SIMLAB_TEST_CHECKOUT = a checkout of MEIOU and Taxes, for the tests of local branches (never written to)."""
import os
from pathlib import Path

import pytest

from simlab.app import Core
from simlab.config import OFFICIAL_OWNER as O, Config
from simlab.gitio import Unreachable, git

pytestmark = pytest.mark.skipif(os.environ.get('SIMLAB_TEST_ONLINE') != '1', reason='needs the network')
U = f'https://github.com/{O}/MEIOUandTaxes'


@pytest.fixture(scope='module', params=['api', 'git only'])
def sources(request, tmp_path_factory):
    core = Core(Config(data=tmp_path_factory.mktemp('online')))
    if request.param == 'git only':
        core.sources.github.get = lambda path: (_ for _ in ()).throw(Unreachable())
    yield core.sources
    core.db.close()


@pytest.mark.parametrize('text, sha, base', [
    (f'{U}/pull/299', 'b35165ca1', '14b7ca524'), (f'{U}/pull/300/files', '8ce305240', '14b7ca524'),
    ('4fb336787', '4fb336787', 'f539828ec'), (f'{U}/commit/4fb3367871b8da19312ba161fe466c7b94bbefd5', '4fb336787', 'f539828ec'),
    ('OpenAlpha29', '13fb3ec4b', None),
])
def test_known_versions(sources, text, sha, base):
    sources.mirror.refresh(max_age=300)
    s = sources.resolve(text)
    assert s['kind'] == 'pr' or s['sha'].startswith(sha)            # a pull request may have moved on since this was written
    assert not base or s['kind'] == 'pr' and s['base_sha'] or s['base_sha'].startswith(base)


def test_moving_versions(sources):
    a, b = sources.resolve(f'{U}/pull/301'), sources.resolve(f'{U}/tree/v3.0-dev/MEIOUandTaxes1')
    assert a['kind'] == 'pr' and b['id'] == f'remote:{O}:v3.0-dev'
    assert sources.resolve('8ce305240eb6c5c57d6890942645713340c9c731')['kind'] == 'commit'       # pushed to a fork
    assert len(sources.listing(1, False)['items']) > 40


@pytest.mark.skipif(not os.environ.get('SIMLAB_TEST_CHECKOUT'), reason='needs a checkout')
def test_a_checkout_is_only_read(sources):
    p = Path(os.environ['SIMLAB_TEST_CHECKOUT'])

    def state():
        return git(p, 'for-each-ref'), git(p, 'count-objects', '-v'), (p / '.git/index').stat().st_mtime_ns, (p / '.git/HEAD').read_text()
    before = state()
    repo = sources.add_repo(str(p))
    rows = sources.listing(1, True, kind='local_branch')['items']
    assert rows and all(r['id'].startswith(f"local:{repo['id']}:") for r in rows)
    s = sources.get(rows[0]['id'], True)
    assert 'keys.txt' in sources.trees.files(sources.fetch_tree(s['sha'], lambda *a: None))
    f = sources.add_folder(str(p))
    assert sources.freeze(f['id'], True)[1] and state() == before
