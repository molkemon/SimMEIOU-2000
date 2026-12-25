"""First start on a machine: finds the EU4 folder and checkouts of MEIOU and Taxes, and writes config.local.json.

    python -m simlab.setup            asks when run in a terminal, else takes what it finds
Everything also works without a checkout: the mod then comes from GitHub (which needs git on this machine)."""
import json, os, re, sys
from pathlib import Path

from .config import ROOT, config_path

GAME, STEAM_ID = 'Europa Universalis IV', 236850
SRC = Path('MEIOUandTaxes1/src')
SKIP = {'node_modules', '__pycache__', 'AppData', 'Library', '$RECYCLE.BIN', 'Windows', 'steamapps'}
GIT_HELP = 'install it from https://git-scm.com (Windows) or with the package manager (Linux) and start again'


def is_dir(p):
    """False also for what this account may not even look at (Path.is_dir raises then)"""
    try:
        return p.is_dir()
    except OSError:
        return False


def is_file(p):
    try:
        return p.is_file()
    except OSError:
        return False


def is_link(p):
    try:
        return p.is_symlink()
    except OSError:
        return True


def folders(p):
    """folders directly below p that can be seen, by name"""
    try:
        return sorted((c for c in p.iterdir() if is_dir(c)), key=lambda c: c.name.lower())
    except OSError:
        return []


def drives():
    return [Path(f'{c}:\\') for c in 'CDEFGHIJKLMNOPQRSTUVWXYZ' if is_dir(Path(f'{c}:\\'))] if os.name == 'nt' else []


def registry_steam():
    try:
        import winreg
    except ImportError:
        return []
    out = []
    for root, key, name in ((winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam', 'SteamPath'),
                            (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\WOW6432Node\Valve\Steam', 'InstallPath')):
        try:
            with winreg.OpenKey(root, key) as k:
                out.append(Path(winreg.QueryValueEx(k, name)[0]))
        except OSError:
            pass
    return out


def steam_folders():
    """Steam's own folder and its library folders"""
    home = Path.home()
    out = registry_steam()
    out += [d / p for d in drives() for p in ('Program Files (x86)/Steam', 'Steam', 'SteamLibrary', 'Games/Steam')]
    out += [home / p for p in ('.steam/steam', '.local/share/Steam', '.var/app/com.valvesoftware.Steam/.local/share/Steam')]
    libs = []
    for s in out:
        libs.append(s)
        try:
            text = (s / 'steamapps' / 'libraryfolders.vdf').read_text(encoding='utf-8', errors='replace')
        except OSError:
            continue
        libs += [Path(m.replace('\\\\', '\\')) for m in re.findall(r'"path"\s+"([^"]+)"', text)]
    return libs


def is_eu4(p):
    return is_dir(p / 'common') and is_file(p / 'map' / 'default.map')


def find_eu4():
    return next((str(p) for s in steam_folders() if is_eu4(p := s / 'steamapps' / 'common' / GAME)), '')


def usual_places():
    home = Path.home()
    names = ('', 'Projects', 'projects', 'Documents', 'Documents/GitHub', 'GitHub', 'git', 'repos', 'source/repos', 'src', 'dev', 'code',
             'Desktop', 'Downloads', f'Documents/Paradox Interactive/{GAME}/mod', f'.local/share/Paradox Interactive/{GAME}/mod')
    out = [ROOT.parent, ROOT.parent.parent, *(home / n for n in names)]
    out += [d / n for d in drives() for n in ('', 'Projects', 'GitHub', 'git', 'dev', 'Mods')]
    return [p for p in dict.fromkeys(out) if is_dir(p)]


def has_src(p):
    return is_file(p / SRC / 'keys.txt')


def checkout(p):
    """a found folder as a proposal. ticked: what the setup page suggests; a download may come from anybody"""
    p = p.resolve()
    return {'path': str(p), 'label': p.name, 'git': is_dir(p / '.git') or is_file(p / '.git'), 'ticked': 'downloads' not in (x.lower() for x in p.parts)}


def find_checkouts(places=None):
    """folders that hold MEIOUandTaxes1/src, at most two levels below the usual places"""
    out, tops = {}, {Path.home(), *drives()}

    def look(p, depth):
        if has_src(p):
            out[str(p.resolve())] = checkout(p)
        elif depth:
            for c in folders(p):
                if c.name not in SKIP and c.name[0] != '.' and not is_link(c):
                    look(c, depth - 1)
    for p in places or usual_places():
        look(p, 1 if p in tops else 2)
    return list(out.values())


def first_start(ask=None):
    """writes config.local.json when there is none. Returns the MEIOU folders somebody chose, or None if the file was there. What was found
    is only shown: nothing on this machine is read as a source before its owner says so. ask: None = ask when this is a terminal"""
    path = config_path()
    if path.exists():
        return None
    ask = bool(sys.stdin and sys.stdin.isatty()) if ask is None else ask
    eu4, found, chosen = find_eu4(), find_checkouts(), []
    print('First start of SimMEIOU 2000')
    print(f"  EU4 folder:      {eu4 or 'not found'}")
    for n, c in enumerate(found):
        print(f"  MEIOU checkout:  {n + 1}. {c['path']}")
    if found and not ask:
        print('                   None of them is used before you choose it: in the web app, with --checkout FOLDER, or "checkouts" in the settings')
    if not found:
        print('  MEIOU checkout:  none found (branches and pull requests come from GitHub)')
    vals = {'eu4': eu4}
    if ask:
        while e := input('EU4 folder [Enter = as above]: ').strip().strip('"'):
            if is_eu4(Path(e).expanduser()):
                vals['eu4'] = str(Path(e).expanduser())
                break
            print('  that is not an EU4 folder: it has to contain common and map')
        while e := input('MEIOU checkout to use: number or folder [Enter = no more]: ').strip().strip('"'):
            p = Path(found[int(e) - 1]['path'] if e.isascii() and e.isdigit() and 0 < int(e) <= len(found) else e).expanduser()
            if has_src(p):
                chosen.append(checkout(p))
            else:
                print('  no MEIOUandTaxes1/src in that folder')
        if e := input('Your name in the run list [Enter = account name]: ').strip():
            vals['owner'] = e[:40]
    path.write_text(json.dumps(vals, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f'  saved in {path}')
    return chosen


def register(sources, chosen=(), paths=()):
    """makes chosen folders sources: checkouts from the first start, paths from the settings or --checkout"""
    from .errors import Fail
    for p in paths:
        if not has_src(Path(p).expanduser()):
            print(f'{p}: no MEIOUandTaxes1/src in that folder', file=sys.stderr, flush=True)
    for c in [*(chosen or ()), *(checkout(Path(p).expanduser()) for p in paths if has_src(Path(p).expanduser()))]:
        try:
            sources.add_folder(c['path'], f"{c['label']} (working folder)")
            if c['git']:
                sources.add_repo(c['path'], c['label'])
        except Fail:
            pass


if __name__ == '__main__':
    if first_start() is None:
        print(f'{config_path()} is there already; delete it to start over')
