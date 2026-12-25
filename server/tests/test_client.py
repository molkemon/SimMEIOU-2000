"""The client against a server that is not friendly, and what the command line writes to files and terminals."""
import json, socketserver, sys, threading
from http.server import BaseHTTPRequestHandler

import pytest

from simlab import client
from simlab.cli import main
from simlab.client import ApiError, Http, Lab


@pytest.fixture
def bad():
    """a server that answers whatever `bad.say[path]` holds: (headers, parts of the body)"""
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            head, parts = self.server.say.get(self.path.split('?')[0].removeprefix('/api'), ({'Content-Type': 'application/json'}, [b'{}']))
            self.send_response(200)
            for k, v in head.items():
                self.send_header(k, v)
            self.end_headers()
            try:
                for p in parts:
                    self.wfile.write(p)
            except OSError:
                self.server.gone.set()

        do_POST = do_GET

        def log_message(self, *a):
            pass

    class S(socketserver.ThreadingTCPServer):
        allow_reuse_address = daemon_threads = True
    s = S(('127.0.0.1', 0), H)
    s.say, s.gone, s.url = {}, threading.Event(), f'http://127.0.0.1:{s.server_address[1]}'
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s
    s.shutdown()
    s.server_close()


JSON = {'Content-Type': 'application/json'}


def endless():
    while True:
        yield b'x' * 65536


def test_answers_without_end(bad, monkeypatch):
    monkeypatch.setattr(client, 'MOST', 3 << 20)
    bad.say['/a'] = JSON, endless()
    with pytest.raises(ApiError, match='too much'):
        Http(bad.url).get('/a')
    assert bad.gone.wait(5)
    for text in (b'[' * 200000, b'{', b'\xff\xfe'):
        bad.say['/a'] = JSON, [text]
        with pytest.raises(ApiError, match='no JSON'):
            Http(bad.url).get('/a')
    bad.say['/a'] = {**JSON, 'Content-Length': '500'}, [b'{}']                      # cut off on the way
    with pytest.raises(ApiError, match='does not answer'):
        Http(bad.url).get('/a')


def test_ids_become_no_paths(bad):
    bad.say['/runs'] = JSON, [json.dumps([{'id': '../../../tmp/x', 'name': 'base'}]).encode()]
    with pytest.raises(ApiError, match='proper id'):
        Lab(Http(bad.url)).find('base')


@pytest.mark.parametrize('name', ['.bashrc', '../up.csv', '..', 'run.bat', 'simmeiou-a/b.csv'])
def test_the_server_does_not_choose_file_names(bad, tmp_path, monkeypatch, name):
    folder = tmp_path / 'here'
    folder.mkdir()
    monkeypatch.chdir(folder)
    id = 'a' * 16
    bad.say[f'/runs/{id}/export/csv'] = {'Content-Type': 'text/csv', 'Content-Disposition': f'attachment; filename="{name}"'}, [b'x']
    assert main(['export', id, 'csv', '--server', bad.url, '--json']) == 0
    assert [p.name for p in tmp_path.rglob('*') if p.is_file()] == [f'{id}.csv']


def test_files_are_not_overwritten_through_links(bad, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    id, target = 'a' * 16, tmp_path / 'target'
    bad.say[f'/runs/{id}/export/csv'] = {'Content-Type': 'text/csv'}, [b'new']
    (tmp_path / 'out.csv').symlink_to(target)                                        # leads to a file that does not exist yet
    assert main(['export', id, 'csv', '-o', 'out.csv', '--server', bad.url]) == 3 and not target.exists()
    assert main(['export', id, 'csv', '-o', 'out.csv', '--force', '--server', bad.url]) == 0 and target.read_bytes() == b'new'


def test_nothing_steers_the_terminal(bad, capsys):
    evil = 'a\x1b]0;title\x07\x9b2J\u202e\u200bz'
    row = {'id': 'x', 'kind': 'commit', 'label': evil, 'subject': evil, 'author': evil, 'date': evil, 'prepared': True}
    bad.say['/sources'] = JSON, [json.dumps({'items': [row]}).encode()]
    assert main(['sources', 'list', '--server', bad.url]) == 0
    seen = capsys.readouterr().out
    assert 'title' in seen and all(c.isprintable() or c == '\n' for c in seen)
    assert main(['sources', 'list', '--server', bad.url, '--json']) == 0
    seen = capsys.readouterr().out
    assert all(c.isprintable() or c == '\n' for c in seen) and json.loads(seen)['items'][0]['label'] == evil
    bad.say['/sources'] = JSON, [b'{"items": 5}']
    bad.say['/runs'] = {**JSON}, [json.dumps([]).encode()]
    assert main(['show', evil, '--server', bad.url]) == 3
    assert all(c.isprintable() or c == '\n' for c in capsys.readouterr().err)
