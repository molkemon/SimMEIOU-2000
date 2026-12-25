"""Where is Europa Universalis IV, and is a folder really the game? Pure decisions on a Host (host.py)."""
import json, re

GAME, APP = 'Europa Universalis IV', '236850'
NEEDED = ('common', 'map/default.map', 'map/provinces.bmp', 'history/provinces', 'history/countries', 'localisation')
MOD_SIGNS = ('MEIOUandTaxes1', 'descriptor.mod', 'keys.txt', 'src')


def missing(h, p):
    """what a complete game folder would have and `p` has not"""
    out = []
    for n in NEEDED:
        q = h.join(p, *n.split('/'))
        if not (h.is_file(q) if '.' in n else h.is_dir(q)):
            out.append(n if '.' in n else n + '/')
    return out


def vdf_paths(text):
    """library folders of a libraryfolders.vdf, new ("path" "D:\\\\Steam") and old ("1" "D:\\\\Steam") layout"""
    found = re.findall(r'^\s*"(?:path|\d+)"\s+"((?:[^"\\]|\\.)*)"', text or '', re.M)
    return [p for p in (re.sub(r'\\(.)', r'\1', f) for f in found) if re.match(r'[A-Za-z]:|/|\\\\', p)]


def steam_roots(h):
    home, env = h.home, h.env
    if h.windows:
        out = [h.registry('HKEY_CURRENT_USER', r'Software\Valve\Steam', 'SteamPath'),
               h.registry('HKEY_LOCAL_MACHINE', r'SOFTWARE\WOW6432Node\Valve\Steam', 'InstallPath'),
               h.registry('HKEY_LOCAL_MACHINE', r'SOFTWARE\Valve\Steam', 'InstallPath')]
        out += [h.join(d, p) for d in h.drives() for p in ('Program Files (x86)\\Steam', 'Program Files\\Steam', 'Steam', 'SteamLibrary',
                                                           'Games\\Steam', 'Games\\SteamLibrary')]
    else:
        share = env.get('XDG_DATA_HOME') or h.join(home, '.local/share')
        out = [h.join(home, '.steam/steam'), h.join(home, '.steam/root'), h.join(share, 'Steam'), h.join(home, '.local/share/Steam'),
               h.join(home, '.steam/debian-installation'), h.join(home, '.var/app/com.valvesoftware.Steam/.local/share/Steam'),
               h.join(home, '.var/app/com.valvesoftware.Steam/data/Steam'), h.join(home, 'snap/steam/common/.local/share/Steam')]
        user = h.path.basename(home)
        for top in ('/mnt', '/media', f'/media/{user}', f'/run/media/{user}'):
            out += [h.join(top, n, p) for n in h.names(top) for p in ('SteamLibrary', 'Steam')]
    return [h.join(p) for p in out if p]


def libraries(h):
    """Steam's folders and every library named in their libraryfolders.vdf"""
    out = []
    for root in dict.fromkeys(steam_roots(h)):
        if not h.is_dir(root):
            continue
        out.append(root)
        for sub in ('steamapps', 'config'):
            out += [h.join(p) for p in vdf_paths(h.read(h.join(root, sub, 'libraryfolders.vdf')))]
    return list(dict.fromkeys(out))


def in_library(h, lib):
    apps = h.join(lib, 'steamapps')
    m = re.search(r'"installdir"\s+"([^"\\/]+)"', h.read(h.join(apps, f'appmanifest_{APP}.acf')) or '')
    return [h.join(apps, 'common', n) for n in dict.fromkeys(([m[1]] if m else []) + [GAME])]


def other_places(h):
    """Epic, GOG, Game Pass and what Windows lists under installed programs"""
    if not h.windows:
        return [h.join(h.home, p, GAME) for p in ('GOG Games', 'Games', 'Games/Heroic')]
    out = [h.registry('HKEY_LOCAL_MACHINE', rf'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Steam App {APP}', 'InstallLocation')]
    manifests = h.join(h.env.get('PROGRAMDATA') or r'C:\ProgramData', r'Epic\EpicGamesLauncher\Data\Manifests')
    for n in h.names(manifests):
        if n.lower().endswith('.item'):
            try:
                item = json.loads(h.read(h.join(manifests, n)) or '')
                if 'europa' in str(item.get('DisplayName')).lower() and isinstance(item.get('InstallLocation'), str):
                    out.append(item['InstallLocation'])
            except (ValueError, AttributeError):
                pass
    for d in h.drives():
        out += [h.join(d, p) for p in (rf'Program Files\Epic Games\{GAME}', r'Program Files\Epic Games\EuropaUniversalis4', rf'Epic Games\{GAME}',
                                       rf'GOG Games\{GAME}', rf'Program Files (x86)\GOG Galaxy\Games\{GAME}', rf'XboxGames\{GAME}\Content',
                                       rf'Games\{GAME}')]
    return [p for p in out if p]


def find(h, remembered=''):
    """the first complete game folder: the remembered one, Steam's libraries, other shops; None when there is none"""
    def places():
        if remembered:
            yield remembered
        for lib in libraries(h):
            yield from in_library(h, lib)
        yield from other_places(h)
    seen = set()
    for p in places():
        if p not in seen and h.is_dir(p) and not missing(h, p):
            return p
        seen.add(p)
    return None


def settle(h, picked):
    """(game folder, '') for what a person picked: eu4.exe, the Linux binary eu4, the folder, a folder a little above or below;
    or (None, a sentence that says what is wrong)"""
    p = (picked or '').strip().strip('"').strip()
    if p.startswith('~'):
        p = h.join(h.home, p[1:].lstrip('/\\'))
    if not p or not h.path.isabs(p):
        return None, 'Please choose a folder or the file eu4.exe.'
    p = h.join(p)
    if h.is_file(p):
        p = h.path.dirname(p)
    elif not h.is_dir(p):
        return None, f'{p} does not exist.'
    up, tries = p, [p]
    for _ in range(3):
        up = h.path.dirname(up)
        tries.append(up)
    tries += [h.join(p, *q) for q in ((GAME,), ('common', GAME), ('steamapps', 'common', GAME), ('Content',))]
    for t in tries:
        if not missing(h, t):
            return t, ''
    gone = missing(h, p)
    if any(h.is_dir(q) or h.is_file(q) for q in (h.join(p, s) for s in MOD_SIGNS)):
        return None, f'{p} looks like a mod folder. SimMEIOU needs the folder of the game itself, the one with eu4.exe (or eu4) in it.'
    if h.is_dir(h.join(p, 'game')) or h.is_dir(h.join(p, 'map_data')):
        return None, f'{p} looks like another game of the series. SimMEIOU needs {GAME}.'
    if len(gone) == len(NEEDED):
        return None, f'{p} is not the game folder: none of the game\'s files are in it. It is the folder with eu4.exe (or eu4) in it.'
    return None, f'{p} is not complete. Missing: {", ".join(gone)}. In Steam, "Verify integrity of game files" repairs that.'
