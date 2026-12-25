"""The server: python -m simlab.serve

Opens the local listener (no login, only for this machine) and, when `public` is on, the public one, the only address a
tunnel or reverse proxy may point at. Both listen on 127.0.0.1 only. SIGTERM or Ctrl+C ends it, simulations included;
interrupted ones start again with the next start. Settings: config.local.json, or the options below (which win)."""
import argparse, asyncio, contextlib, logging, os, signal, socket, sys, webbrowser
from pathlib import Path

import uvicorn

from . import setup
from .app import Core, make_app
from .config import config_path, load
from .files import InUse
from .gitio import have_git

log = logging.getLogger('simlab')


class Plain(logging.Formatter):
    """file and branch names of other people end up in messages: no control characters for the terminal, no made-up lines"""

    def format(self, record):
        text = super().format(record)
        text = ''.join(c if c.isprintable() or c in '\n\t' else '?' for c in text)
        return text if record.exc_info else text.replace('\n', '\n    ')


class Server(uvicorn.Server):
    """signals are handled once for both listeners, in serve()"""

    @contextlib.contextmanager
    def capture_signals(self):
        yield


def server(core, local, **kw):
    """the web server of one listener"""
    return Server(uvicorn.Config(make_app(core, local), **{
        'loop': 'none', 'log_config': None, 'access_log': False, 'server_header': False, 'date_header': False, 'proxy_headers': False,
        'timeout_graceful_shutdown': 3, 'limit_concurrency': 400, 'timeout_keep_alive': 30, **kw}))


def listen(port):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if os.name != 'nt':
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    else:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    try:
        s.bind(('127.0.0.1', port))
    except OSError:
        raise SystemExit(f'Port {port} is taken: SimMEIOU 2000 may be running already. Another port: "port" in {config_path()}') from None
    return s


async def serve(cfg, found=None, browser=False):
    ports = [(cfg.port, True)] + ([(cfg.public_port, False)] if cfg.public else [])
    socks = [listen(p) for p, _ in ports]                       # first of all: a second server must not touch the data
    try:
        core = Core(cfg)
    except InUse as e:
        raise SystemExit(str(e)) from None
    setup.register(core.sources, found, cfg.checkouts)
    servers = [server(core, local) for _, local in ports]
    loop = asyncio.get_running_loop()

    def stop(*_):
        def end():
            core.jobs.close_streams()
            for s in servers:
                s.should_exit = True
        loop.call_soon_threadsafe(end)
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop)
        except NotImplementedError:                             # Windows
            signal.signal(sig, stop)
    tasks = [asyncio.create_task(s.serve(sockets=[sock])) for s, sock in zip(servers, socks)]
    while not all(s.started for s in servers) and not any(t.done() for t in tasks):
        await asyncio.sleep(0.05)
    print(f'SimMEIOU 2000: http://localhost:{cfg.port}', flush=True)
    if cfg.public:
        print(f"Public listener: 127.0.0.1:{cfg.public_port}{' for ' + cfg.public_origin if cfg.public_origin else ''}", flush=True)
    if not have_git():
        print(f'git was not found: only local folders work. For GitHub versions {setup.GIT_HELP}.', flush=True)
    await core.jobs.ready.wait()
    if core.jobs.engine['engine'] == 'mock':
        print('The simulation engine is not installed: the MOCK engine makes up numbers.', flush=True)
    if browser:
        webbrowser.open(f'http://localhost:{cfg.port}')
    await asyncio.gather(*tasks)


def main():
    ap = argparse.ArgumentParser(prog='simlab.serve', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--config', type=Path, help='settings file instead of config.local.json')
    ap.add_argument('--data', type=Path, help='folder for runs, sources and the database')
    ap.add_argument('--eu4', help='EU4 game folder')
    ap.add_argument('--checkout', action='append', default=[], metavar='FOLDER', help='MEIOU folder or git checkout to offer as a source (several times)')
    ap.add_argument('--port', type=int, help='local listener')
    ap.add_argument('--public-port', type=int)
    ap.add_argument('--open-browser', action='store_true')
    a = ap.parse_args()
    os.umask(0o077)                                             # runs, sources and the database are for this account only
    out = logging.StreamHandler()
    out.setFormatter(Plain('%(asctime)s %(levelname).1s %(message)s', '%H:%M:%S'))
    logging.basicConfig(level=logging.INFO, handlers=[out])
    if a.config:
        os.environ['SIMLAB_CONFIG'] = str(a.config.absolute())
    over = {k: v for k in ('data', 'eu4', 'port', 'public_port') if (v := getattr(a, k)) is not None}
    found = setup.first_start(False if over else None)          # with options somebody else has asked already
    cfg = load(**over)
    cfg.checkouts = [*cfg.checkouts, *a.checkout]
    if not cfg.eu4 or not setup.is_eu4(Path(cfg.eu4)):
        print(f"EU4 {'is not in ' + cfg.eu4 if cfg.eu4 else 'was not found'}: choose its folder in the web app, or set \"eu4\" in {config_path()}. "
              'Until then names and map details may be missing.', flush=True)
        cfg.eu4 = ''
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(serve(cfg, found, a.open_browser))


if __name__ == '__main__':
    sys.exit(main())
