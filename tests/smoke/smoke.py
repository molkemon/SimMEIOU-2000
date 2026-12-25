"""End-to-end test of a download, standard library only: unpack it, start it without a window, simulate the made-up mod, stop it.

    python tests/smoke/smoke.py dist/SimMEIOU-2000-1.0.0-linux-x64.tar.gz [--allow-mock]
    python tests/smoke/smoke.py --root <folder that has simmeiou.sh>

Checks: starts with an empty environment and a path with spaces and umlauts, does not write into its own folder, serves the web app,
prepares a local folder, runs and stores a simulation, gives the same numbers twice, a second start notices the first, and
everything ends after the launcher was told to stop."""
import argparse, contextlib, hashlib, json, os, signal, subprocess, sys, tarfile, tempfile, time, zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]
import fixture                                                                      # noqa: E402
from launcher import net                                                            # noqa: E402

WINDOWS = os.name == 'nt'
STEP = time.monotonic()


def note(text):
    print(f'{time.monotonic() - STEP:7.1f} s  {text}', flush=True)


def need(ok, text):
    if not ok:
        raise SystemExit(f'FAILED: {text}')


def snapshot(root):
    return {str(p.relative_to(root)): (p.stat().st_size, p.stat().st_mtime_ns) for p in sorted(root.rglob('*')) if p.is_file() and not p.is_symlink()}


def environment(home):
    keep = ('SYSTEMROOT', 'SYSTEMDRIVE', 'WINDIR', 'COMSPEC', 'PATHEXT', 'NUMBER_OF_PROCESSORS', 'PROCESSOR_ARCHITECTURE')
    env = {k: os.environ[k] for k in keep if k in os.environ}
    if WINDOWS:
        env.update(PATH=os.path.join(env['SYSTEMROOT'], 'System32'), LOCALAPPDATA=str(home / 'AppData' / 'Local'), USERPROFILE=str(home), TEMP=str(home), TMP=str(home))
    else:
        env.update(PATH='/usr/bin:/bin', HOME=str(home), LANG='C.UTF-8')
    return env


def api(port, path, body=None, timeout=120):
    if body is None:
        r = net.ask(port, '/api' + path, timeout)
        need(r is not None, f'GET {path} has no answer')
        return r
    status, r = net.post(port, '/api' + path, body, timeout)
    need(status < 400, f'POST {path}: {status} {r}')
    return r


def wait(what, f, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if (r := f()) is not None:
            return r
        time.sleep(0.2)
    raise SystemExit(f'FAILED: {what} took longer than {seconds} s')


def simulate(port, src, name):
    run = api(port, '/runs', {'name': name, 'ref': src, 'iters': 20, 'seed': 1, 'patches': [], 'overrides': [], 'finalise': True, 'record': {'province_every': 5}})

    def state():
        r = api(port, f"/runs/{run['id']}")
        need(r['state'] not in ('failed', 'cancelled'), f"the run ended as {r['state']}: {r.get('error')}")
        return r if r['state'] == 'done' else None
    return wait('the simulation', state, 180)


def check_server(port, mod, web, allow_mock):
    page = net.LOCAL.open(f'http://127.0.0.1:{port}/', timeout=30).read()
    need(b'<div id="root">' in page, 'the web app is not served')
    status = wait('the engine check', lambda: s if (s := api(port, '/status')).get('ready') else None, 60)
    note(f"engine: {status['engine']}")
    need(allow_mock or 'mock' not in json.dumps(status['engine']).lower(), 'this package has the mock engine')
    need(status['eu4'], 'the EU4 folder did not arrive at the server')
    folder = api(port, '/folders', {'path': str(mod), 'label': 'Tiny mod'})
    src = next(s['id'] for s in api(port, '/sources')['items'] if s['kind'] == 'folder')
    need(folder, 'the folder was not registered')
    api(port, f'/sources/{src}/prepare', {})
    lits = wait('reading the script', lambda: x if (x := net.ask(port, f'/api/literals?ref={src}&limit=500', 60)) and x.get('total') else None, 120)
    need(any(x['value'] == 0.075 for x in lits['items']), 'the numbers of the script are not listed')
    static = wait('the map', lambda: net.ask(port, f'/api/static?ref={src}', 120), 120)
    need(len(static['provinces']) == 6 and static['countries'][0]['name'] == 'Ay', 'the static data is wrong')
    note('source prepared, map drawn')
    run = simulate(port, src, 'smoke')
    index = api(port, f"/runs/{run['id']}/index")
    key = index['keys']['province'][0]
    with net.LOCAL.open(f"http://127.0.0.1:{port}/api/runs/{run['id']}/table?scope=province&keys={key}", timeout=60) as r:
        table = r.read()
    need(len(table) > 8, 'the result table is empty')
    note(f"simulated {run['iters']} iterations, {len(index['keys']['province'])} province keys")
    return hashlib.sha256(table).hexdigest()


def command(root, args):
    """the start script; on Windows as one string, because cmd.exe has quoting rules of its own"""
    if WINDOWS:
        return f'"{os.environ["COMSPEC"]}" /d /s /c "{subprocess.list2cmdline([str(root / "SimMEIOU.bat"), *args])}"'
    return [str(root / 'simmeiou.sh'), *args]


def check_cli(root, home, mod, allow_mock, mode, data=None):
    """the command line of the same package: through the running server, or without one"""
    def cli(*args):
        p = subprocess.run(command(root, ['cli', *args, '--json', '--data', str(data or home / 'data')]), env=environment(home), cwd=home, stdin=subprocess.DEVNULL, capture_output=True, timeout=300)
        need(p.returncode == 0, f'cli {" ".join(args)}: exit code {p.returncode} {p.stdout[-500:]} {p.stderr[-1500:]}')
        return json.loads(p.stdout)
    s = cli('setup')
    need(s['mode'] == mode and (allow_mock or not s['mock']), f'cli setup: {s}')
    r = cli('run', str(mod), '--iters', '3', '--name', f'cli {mode}', '--wait')
    need(r['state'] == 'done', f'cli run: {r}')
    need(cli('query', r['id'], '--scope', 'province', cli('keys', 'search', 'People', '-s', str(mod))['items'][0]['key'])['total'] >= 5, 'cli query')
    note(f'command line works ({mode})')


def stop(p):
    if WINDOWS:
        p.stdin.close()
    else:
        p.send_signal(signal.SIGTERM)


@contextlib.contextmanager
def started(root, home, args):
    log = open(home / 'launcher.txt', 'w+b')
    cmd, flags = command(root, args), {'start_new_session': True}
    if WINDOWS:                                     # no signals there: it ends when we close its standard input
        cmd, flags = command(root, [*args, '--end-with-stdin']), {}
    p = subprocess.Popen(cmd, env=environment(home), cwd=home, stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT, **flags)
    try:
        yield p
    except BaseException:
        log.flush()
        print((home / 'launcher.txt').read_text(encoding='utf-8', errors='replace')[-6000:])
        for f in sorted(home.rglob('*.log')):
            print(f'--- {f}\n' + f.read_text(encoding='utf-8', errors='replace')[-6000:])
        raise
    finally:
        if p.poll() is None:
            p.kill()
        log.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('package', nargs='?', type=Path)
    ap.add_argument('--root', type=Path, help='test this folder instead of unpacking a package')
    ap.add_argument('--allow-mock', action='store_true')
    ap.add_argument('--port', type=int, default=8960)
    ap.add_argument('--work', type=Path, help='empty folder to work in (default: a temporary one)')
    a = ap.parse_args()
    with tempfile.TemporaryDirectory(prefix='simmeiou-smoke-', ignore_cleanup_errors=True) as tmp:
        work = Path(a.work or tmp).resolve() / 'Übung mit Leerzeichen'
        home = work / 'home'
        home.mkdir(parents=True)
        mod, game = fixture.make(work)
        root = a.root and a.root.resolve()
        if not root:
            if a.package.suffix == '.zip':
                zipfile.ZipFile(a.package).extractall(work / 'app')
            else:
                with tarfile.open(a.package) as t:
                    t.extractall(work / 'app', filter='tar')
            root = next((work / 'app').iterdir())
            note(f'unpacked {root.name}')
        before = snapshot(root) if not a.root else None
        args = ['--headless', '--no-update-check', '--no-git', '--eu4', str(game), '--port', str(a.port), '--data', str(home / 'data')]
        if a.allow_mock and not (root / 'release.json').is_file():      # a git clone
            args.append('--mock')
        t = time.monotonic()
        with started(root, home, args) as p:
            port = wait('the start', lambda: need(p.poll() is None, 'the launcher ended') or next((x for x in range(a.port, a.port + 5) if net.ours(x)), None), 300)
            note(f'started in {time.monotonic() - t:.1f} s on port {port}')
            first = check_server(port, mod, root, a.allow_mock)
            check_cli(root, home, mod, a.allow_mock, 'server')
            again = subprocess.run(command(root, args), env=environment(home), cwd=home, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
            need(again.returncode == 0 and b'running already' in again.stdout, f'the second start did not notice the first: {again.stdout[-500:]}')
            stop(p)
            p.wait(40)
            wait('stopping', lambda: None if net.ask(port) else True, 20)
            need(p.returncode == 0, f'exit code {p.returncode}')
            note('stopped')
        t = time.monotonic()
        with started(root, home, args) as p:                # same data folder: the finished run is still there
            port = wait('the second start', lambda: need(p.poll() is None, 'the launcher ended') or next((x for x in range(a.port, a.port + 5) if net.ours(x)), None), 60)
            note(f'started again in {time.monotonic() - t:.1f} s')
            runs = api(port, '/runs')
            runs = runs if isinstance(runs, list) else runs['items']
            need([r['state'] for r in runs] == ['done', 'done'], f'a finished run is gone: {runs}')
            stop(p)
            p.wait(40)
        check_cli(root, home, mod, a.allow_mock, 'direct')
        if before is not None:
            after = snapshot(root)
            need(before == after, f'the program folder was changed: {sorted(set(before.items()) ^ set(after.items()))[:5]}')
        print(json.dumps({'table': first}))
    print('OK')


if __name__ == '__main__':
    main()
