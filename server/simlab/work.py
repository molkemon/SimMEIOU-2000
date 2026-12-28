"""Work on untrusted trees, in a process of its own (Jobs.worker): a crash or endless loop there hurts nothing.

    python -m simlab.work index <src> <meta dir> <tools dir> <literals of the engine, or ''>
    python -m simlab.work static <src> <data/static> <EU4 folder, or ''>        prints the folder
    python -m simlab.work codemap <src> <meta dir> <file name>
    python -m simlab.work cost <src> <meta dir> <map> <file name> <profile of the engine>
    python -m simlab.work climate <src> <meta dir> <tools dir>
    python -m simlab.work ingame <src> <result dir with the files in raw/> <tools dir>"""
import json, os, sys, traceback
from pathlib import Path

from . import literals, plugins


def index(src, meta, tools, params):
    try:
        _index(src, meta, tools, params)
    except Exception as e:
        traceback.print_exc()
        raise SystemExit(f'the script files are broken ({type(e).__name__}: {str(e)[:200]})') from e


def _index(src, meta, tools, params):
    src, meta = Path(src), Path(meta)
    literals.build(src, meta / 'literals.json.gz', params)
    write(meta / 'keys.json', plugins.keys(src))
    lits = literals.load(meta)
    write(meta / 'patches.json', plugins.patches(lits))
    write(meta / 'knobs.json', plugins.knobs(Path(tools), src, lits))


def write(path, value):
    new = path.with_suffix('.new')                              # somebody may be reading the old one
    new.write_text(json.dumps(value, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    os.replace(new, path)


def static(src, data, eu4):
    from .static_data import ensure
    try:
        print(ensure(src, data=data, vanilla=eu4 or None))
    except FileNotFoundError as e:
        raise SystemExit(f'{e.args[0]} is missing') from None
    except Exception as e:
        traceback.print_exc()
        raise SystemExit(f'the map files are broken ({type(e).__name__}: {str(e)[:200]})') from e


def codemap(src, meta, name):
    from .codemap import build
    d = build(src)
    write(Path(meta) / name, d)
    price(src, meta, d, 'cost-rough.json')


def cost(src, meta, name, out, profile):
    price(src, meta, json.loads((Path(meta) / name).read_text(encoding='utf-8')), out, json.loads(Path(profile).read_text(encoding='utf-8')))


def price(src, meta, codes, out, profile=None):
    from .cost import build
    d = build(src, codes, profile)
    write(Path(meta) / out, {**d, 'calibration': {k: v for k, v in d['calibration'].items() if k != 'points'}, 'stamp': stamp()})


def stamp():
    """the measurement a cost was made with"""
    from .cost import CALIBRATION
    return CALIBRATION.stat().st_mtime_ns


def climate(src, meta, tools):
    from .history import build_climate
    build_climate(Path(src), Path(meta), Path(tools))


def ingame(src, out, tools):
    from .ingame import import_files
    import_files(src, out, tools)


def save(src, out, tools):
    from .savegame import import_save
    import_save(src, out, tools)


if __name__ == '__main__':
    {'index': index, 'static': static, 'climate': climate, 'codemap': codemap, 'cost': cost, 'ingame': ingame, 'save': save}[sys.argv[1]](*sys.argv[2:])
