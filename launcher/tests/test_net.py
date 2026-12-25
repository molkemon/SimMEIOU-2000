import hashlib, io, os, socket, urllib.error

import pytest

from launcher import net


class Web:
    """an opener that answers from memory"""

    def __init__(self, data):
        self.data = data

    def open(self, req, timeout=0):
        r = io.BytesIO(self.data)
        r.headers = {'Content-Length': str(len(self.data))}
        return r


def test_port_choice():
    taken = {8900, 8902}
    pick = lambda want, known=(), ours=(): net.choose_port(want, known, [8901], lambda p: p not in taken, lambda p: p in ours)
    assert pick(8900) == ('start', 8903)                # 8901 belongs to the public listener
    assert pick(8910) == ('start', 8910)
    assert pick(8900, ours=(8900,)) == ('open', 8900)
    assert pick(8900, (8907,), ours=(8907,)) == ('open', 8907)
    with pytest.raises(OSError):
        net.choose_port(8900, (), (), lambda p: False, lambda p: False)


def test_free_and_ours_on_real_sockets():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        s.listen()
        port = s.getsockname()[1]
        assert not net.free(port)
    assert net.free(port) and not net.ours(port)
    assert net.ours(1, lambda p: {'product': 'SimMEIOU 2000'}) and not net.ours(1, lambda p: {'product': 'other'}) and not net.ours(1, lambda p: [])


def test_download_is_only_kept_when_the_hash_fits(tmp_path):
    good, to = hashlib.sha256(b'data').hexdigest(), tmp_path / 'new' / 'file'
    seen = []
    assert net.download('https://example.org/x', str(to), good.upper(), lambda t, p=None: seen.append(p), via=Web(b'data')) == str(to)
    assert to.read_bytes() == b'data' and seen[-1] == 1
    to.unlink()
    for data, limit in ((b'evil', 100), (b'data', 3)):
        with pytest.raises(ValueError):
            net.download('https://example.org/x', str(to), good, limit=limit, via=Web(data))
        assert os.listdir(to.parent) == []

    def cancel(text, part=None):
        raise net.Cancelled
    with pytest.raises(net.Cancelled):
        net.download('https://example.org/x', str(to), good, cancel, via=Web(b'data'))
    assert os.listdir(to.parent) == []


def test_only_https():
    with pytest.raises(ValueError):
        net.request('http://example.org')
    with pytest.raises(urllib.error.URLError):
        net.HttpsOnly().redirect_request(net.request('https://example.org'), None, 302, '', {}, 'http://example.org')


def test_certificates():
    assert net.ca_bundle({'SSL_CERT_FILE': '/x'}) == ''
