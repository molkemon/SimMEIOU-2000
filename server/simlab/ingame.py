"""Sims that somebody ran in the game itself. MEIOU commits the end state of each as events/00-POP_Init-*.txt: from there it becomes a run like
any other, only without courses over the iterations. The reading of the files (work.py ingame) is a process of its own, like all that touches a tree."""
import json, re, zlib
from pathlib import Path

import numpy as np


FILES = 'events/00-POP_Init-'
PATH = f'MEIOUandTaxes1/src/{FILES}'
FORMAT = 1                          # raise when what import_files() writes changes: old results are made again
NONE = np.iinfo(np.int32).min
LINE = '@%H%x00%cI%x00%an%x00%s'


def run_id(sha):
    """the same sim has the same address everywhere. Other runs have hexadecimal ids, so none of them begins with an s"""
    return f'sim{sha[:13]}'


def commits(mirror):
    """[{sha, date, author, subject}] of every sim on GitHub, the newest first. The same result in several branches counts once, for the one who made it"""
    from .config import OFFICIAL_OWNER              # not at the top: the process that reads the files has no home folder, which these need
    from .gitio import GitError
    try:
        out = mirror.git('log', f'--glob=refs/r/{OFFICIAL_OWNER}/heads/*', '--no-merges', '--no-renames', '--raw', '--no-abbrev', f'--format={LINE}',
                         '--end-of-options', '--', f'{PATH}0.txt', timeout=120)
    except GitError:                                        # no copy of the repository yet
        return []
    rows, seen = [], set()
    for part in reversed(out.decode('utf-8', 'replace').split('\n@')):              # the oldest first
        head, _, rest = part.lstrip('@').partition('\n')
        cells, file = head.split('\0'), re.search(r'^:\d+ \d+ [0-9a-f]+ ([0-9a-f]{40}) [AM]\t', rest, re.M)
        if len(cells) == 4 and file and file[1] not in seen:
            seen.add(file[1])
            rows.append(dict(zip(('sha', 'date', 'author', 'subject'), (cells[0], cells[1], cells[2][:80], cells[3][:200]))))
    return sorted(rows, key=lambda r: r['date'], reverse=True)


def import_files(src, out, tools):
    """the files out/raw/* as a result in `out` (ENGINE-PROTOCOL.md): only the end state"""
    from . import plugins
    own, raw = plugins.tool(Path(tools), 'popinit', 'parse', 'parse_keys'), Path(out) / 'raw'
    if not own:
        raise SystemExit('the reader of the sim files is not installed')
    try:
        names = own.parse_keys((Path(src) / 'keys.txt').read_text(encoding='latin-1'))
        p = own.parse([f.read_bytes().replace(b'\r\n', b'\n') for f in sorted(raw.iterdir(), key=lambda f: int(re.search(r'\d+', f.stem.rpartition('-')[2])[0]))], names)
    except (ValueError, KeyError, AssertionError, OSError, UnicodeDecodeError) as e:
        raise SystemExit(f'the files of this sim cannot be read ({str(e)[:120]})') from None
    final, at = {}, 0
    with open(Path(out) / 'data.bin', 'wb') as f:
        for scope, side in (('province', p.prov), ('country', p.ctry)):
            val, keys, cols = np.asarray(side.val), [], []
            total = np.nonzero(side.keys == 'Class_Total')[0]
            lived = val[:, total[0]] > 0 if len(total) else np.ones(len(val), bool)          # the files leave out what is 0: there it is 0, elsewhere not set
            for n in np.argsort(side.keys, kind='stable'):
                key, v = str(side.keys[n]), val[:, n]
                if key.startswith('?') or key in keys[-1:] or np.abs(v).max(initial=0) >= -int(NONE):
                    continue
                data = zlib.compress(np.where((v == 0) & ~lived, NONE, v).astype('<i4').tobytes(), 6)
                f.write(data)
                keys.append(key)
                cols.append([at, len(data), 'i32z'])
                at += len(data)
            final[scope] = {'keys': keys, 'cols': cols}
    iters = p.get('c', 'iter')
    none = {'keys': [], 'iters': [], 'cols': []}
    index = {'format': 1, 'engine': 'Europa Universalis IV', 'iters': int(iters.max(initial=0)) // 1000, 'final': final, 'series': dict.fromkeys(('world', 'province', 'country'), none),
             'ids': {'province': [int(i) for i in p.prov.ids], 'country': [str(i) for i in p.ctry.ids]}, 'summary': {}, 'warnings': []}
    (Path(out) / 'index.json').write_text(json.dumps(index, separators=(',', ':')), encoding='utf-8')
