"""What people type or paste, hostile input included. No git, no network."""
import pytest

from simlab.errors import Fail
from simlab.links import parse
from simlab.sources import split_id

O = 'MEIOU-and-Taxes'
U = f'https://github.com/{O}/MEIOUandTaxes'
SHA = '4fb3367871b8da19312ba161fe466c7b94bbefd5'


@pytest.mark.parametrize('text, want', [
    (f'{U}/pull/299', ('pr', O, None, 299)), (f'{U}/pull/299/files', ('pr', O, None, 299)), (f'{U}/pull/299/files#diff-abc', ('pr', O, None, 299)),
    (f'{U}/pull/299/commits', ('pr', O, None, 299)), (f'{U}/pull/299/commits/{SHA}', ('commit', O, SHA, 0)), (f' <{U}/pull/7> ', ('pr', O, None, 7)),
    ('#12', ('pr', O, None, 12)), ('12', ('pr', O, None, 12)), ('PR 12', ('pr', O, None, 12)), (f'{O}/MEIOUandTaxes#12', ('pr', O, None, 12)),
    ('forker/MEIOUandTaxes#3', ('pr', 'forker', None, 3)), ('github.com/forker/MEIOUandTaxes/pull/3', ('pr', 'forker', None, 3)),
    ('https://www.github.com/meiou-and-taxes/meiouandtaxes/pull/3?x=1', ('pr', O, None, 3)),
    (f'{U}/commit/{SHA}', ('commit', O, SHA, 0)), (f'{U}/commit/4fb3367.patch', ('commit', O, '4fb3367', 0)), (SHA, ('commit', None, SHA, 0)),
    ('4FB3367', ('commit', None, '4fb3367', 0)), (f'{U}/tree/v3.0-dev', ('tree', O, 'v3.0-dev', 0)),
    (f'{U}/tree/feature/slash/MEIOUandTaxes1/src', ('tree', O, 'feature/slash/MEIOUandTaxes1/src', 0)), (f'{U}/tree/a%2Fb', ('tree', O, 'a/b', 0)),
    (f'{U}/releases/tag/Alpha1', ('tag', O, 'Alpha1', 0)), (f'{U}/compare/a...forker:b', ('compare', 'forker', 'b', 0)),
    (f'{U}/compare/a..b', ('compare', O, 'b', 0)), ('forker:some/branch', ('name', 'forker', 'some/branch', 0)), ('feature/123', ('name', None, 'feature/123', 0)),
    ('v3.0-dev', ('name', None, 'v3.0-dev', 0)), (U, ('name', O, None, 0)), ('/some/folder', ('folder', None, '/some/folder', 0)), (r'C:\mods\x', ('folder', None, r'C:\mods\x', 0)),
])
def test_understood(text, want):
    w = parse(text)
    assert (w.kind, w.owner, w.name, w.number) == want


def test_merge_and_base():
    assert parse('#5#merge').merge and parse(f'{U}/pull/5#merge').merge and not parse(f'{U}/pull/5').merge
    assert parse(f'{U}/compare/x...y').base == (O, 'x')


HOSTILE = [
    '', ' ', None, 5, 'a' * 1001, '--upload-pack=touch /tmp/x', '-x', '--exec=ls', 'a b', 'a..b/../c', 'x@{1}', 'refs/heads/x.lock', 'a\nb', 'a\0b', 'x^{commit}',
    'x~1', 'x:y:z:w', ':/subject', 'ext::sh -c id', 'ext::sh%20-c%20id', 'file:///etc/passwd', 'file://localhost/etc', 'ssh://git@github.com/x/MEIOUandTaxes',
    'git@github.com:x/MEIOUandTaxes.git', 'http://127.0.0.1/x/MEIOUandTaxes/pull/1', 'https://github.com.evil.org/x/MEIOUandTaxes/pull/1',
    'https://github.com@evil.org/x/MEIOUandTaxes/pull/1', 'https://user:pw@github.com/x/MEIOUandTaxes/pull/1', 'https://github.com:444/x/MEIOUandTaxes/pull/1',
    'https://evil.org/github.com/MEIOUandTaxes/pull/1', 'https://github.com/x/other/pull/1', 'https://github.com/--upload-pack=x/MEIOUandTaxes/pull/1',
    'https://github.com/../MEIOUandTaxes/pull/1', 'https://github.com/x%2f..%2fy/MEIOUandTaxes/pull/1', f'{U}/pull/1e9', f'{U}/pull/-1', f'{U}/pull/0', f'{U}/pull/99999999999',
    f'{U}/commit/--help', f'{U}/commit/zzzzzzz', f'{U}/tree/--output=x', f'{U}/tree/a%00b', f'{U}/tree/a%0Ab', f'{U}/tree/%2e%2e', f'{U}/tree/%ff', f'{U}/releases/tag/-x',
    f'{U}/compare/-a...-b', f'{U}/actions/runs/5', f'{U}/pull/1\\..\\x', 'https://[::1', 'https://github.com/\u202e/MEIOUandTaxes/pull/1', 'x\u202ey', 'a:b:-c', '-owner:x', 'own_er:x',
]


@pytest.mark.parametrize('text', HOSTILE)
def test_refused(text):
    with pytest.raises(Fail) as e:
        parse(text)
    assert e.value.status == 422


@pytest.mark.parametrize('id', ['', 'x', None, 5, 'remote:x', 'remote:-x:y', f'remote:{O}:--help', f'remote:{O}:a..b', f'remote:{O}:HEAD^{{tree}}', 'commit:HEAD', 'commit:4fb3367',
                                f'commit:{SHA}@{SHA}', f'commit:{SHA}\n', 'pr:0', 'pr:-x:1', 'pr:1#merge2', 'pr:1#base', 'folder:-1', 'folder:../x', 'folder:1/../2', 'local:../x:main',
                                'local:a:-b', 'run:../../x', 'run:' + 'a' * 50, 'tag::x', 'folder:\u0661'])
def test_bad_ids(id):
    with pytest.raises(Fail) as e:
        split_id(id)
    assert e.value.status == 404
