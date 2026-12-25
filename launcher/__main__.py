"""python -I launcher/__main__.py [options]     (simmeiou.sh and SimMEIOU.bat do exactly this)"""
import argparse, os, signal, sys, traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if sys.path[:1] == [os.path.dirname(os.path.abspath(__file__))]:            # started without -I: our modules must not hide others
    del sys.path[0]
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
os.environ['NoDefaultCurrentDirectoryInExePath'] = '1'                      # Windows: never start a program from the current folder


def options(argv):
    ap = argparse.ArgumentParser(prog='simmeiou', description='Starts SimMEIOU 2000 and opens it in the browser. `cli` as the first word is the command line: cli --help')
    ap.add_argument('--headless', action='store_true', help='plain text in the terminal, no windows, no browser')
    ap.add_argument('--no-browser', action='store_true', help='do not open the browser')
    ap.add_argument('--eu4', metavar='FOLDER', help='EU4 game folder (or eu4.exe); remembered')
    ap.add_argument('--no-git', action='store_true', help='do not ask about git when it is missing')
    ap.add_argument('--port', type=int, help='first port to try (8900)')
    ap.add_argument('--data', metavar='FOLDER', help='keep settings, downloads and results in this folder')
    ap.add_argument('--no-update-check', action='store_true', help='do not ask GitHub whether there is a newer release')
    ap.add_argument('--end-with-stdin', action='store_true', help='with --headless: end when standard input is closed (for programs that start this one)')
    ap.add_argument('--check', action='store_true', help='only do the checks and the setup, then end')
    ap.add_argument('--build', action='store_true', help='git clone: build the engine and the web app here instead of downloading them')
    ap.add_argument('--mock', action='store_true', help='git clone: go on without the engine; all numbers are made up')
    ap.add_argument('--add-to-menu', action='store_true', help='Linux: add SimMEIOU 2000 to the application menu')
    ap.add_argument('--remove-from-menu', action='store_true', help='Linux: take it out again')
    ap.add_argument('--version', action='store_true')
    o = ap.parse_args(argv)
    o.no_browser = o.no_browser or o.headless
    return o


def report_crash(ui, text, log):
    """the last resort: an error nobody expected must still be readable"""
    if log:
        try:
            with open(log, 'w', encoding='utf-8') as f:     # the last error only
                f.write(text + '\n')
        except OSError:
            pass
    from launcher.ui import Ask
    try:
        ui.ask(Ask('Something went wrong', 'SimMEIOU 2000 ran into an error in its launcher. Please report it with the details below.',
                   [('exit', 'Close')], detail=text, copy=True, icon='error'))
    except Exception:
        if sys.stderr:
            print(text, file=sys.stderr)
        if os.name == 'nt':
            from launcher.ui.windows import message
            message('SimMEIOU 2000', text[-1500:])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ['cli']:                                 # the command line: no windows, its own options
        from launcher import cli, paths
        from launcher.host import Host
        host = Host()
        return cli.main(host, paths.Paths, argv[1:])
    o = options(argv)
    from launcher import app, menu, paths, ui
    from launcher.host import Host
    if sys.stdout is None:                                  # pythonw has no standard streams
        sys.stdout = sys.stderr = open(os.devnull, 'w', encoding='utf-8')
    host = Host()
    if o.version:
        print(paths.Paths(host, o.data).version)
        return 0
    if o.add_to_menu or o.remove_from_menu:
        print(menu.change(host, o.add_to_menu))
        return 0
    face, log = None, ''
    try:
        face = ui.choose(host, o.headless, os.environ.get('SIMMEIOU_UI', ''))
        for s in ('SIGINT', 'SIGTERM', 'SIGHUP', 'SIGBREAK'):
            if hasattr(signal, s):
                signal.signal(getattr(signal, s), face.signal)
        a = app.App(host, face, o)
        log = str(a.paths.logs / 'launcher.log')
        return a.main()
    except KeyboardInterrupt:
        return 0
    except Exception:
        report_crash(face, traceback.format_exc(), log)
        return 1
    finally:
        if face:
            face.close()


if __name__ == '__main__':
    sys.exit(main())
