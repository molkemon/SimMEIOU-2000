"""Do two builds of the engine compute exactly the same?

    python tests/smoke/engine_identity.py run <engine> <result.json>       simulates the made-up mod, writes the hashes of all output files
    python tests/smoke/engine_identity.py compare <a.json> <b.json>        exit code 1 and the list of files when they differ

Run on Linux and on Windows by the CI. Two jobs: the plain simulation, and one with a changed number."""
import hashlib, json, subprocess, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fixture                                                                      # noqa: E402

ITERS = 200


def hashes(folder):
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.rglob('*')) if p.is_file()}


def run(engine, result):
    engine = str(Path(engine).resolve())
    out = {}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp).resolve()
        mod, game = fixture.make(tmp)
        src = mod / 'MEIOUandTaxes1' / 'src'
        params = tmp / 'params.jsonl'
        subprocess.run([engine, 'params', '--src', src, '--out', params], check=True)
        out['params'] = hashlib.sha256(params.read_bytes()).hexdigest()
        rate = next(x for x in map(json.loads, params.read_text(encoding='utf-8').splitlines()) if x['text'] == '0.075')
        change = {**{k: rate[k] for k in ('id', 'file', 'line', 'col', 'pos', 'text')}, 'value': '0.081'}
        for name, overrides in (('plain', []), ('changed', [change])):
            folder, job = tmp / name, tmp / f'{name}.json'
            folder.mkdir()
            job.write_text(json.dumps({'format': 1, 'src': str(src), 'eu4': str(game), 'out': str(folder), 'iters': ITERS, 'seed': 1, 'finalise': True,
                                       'overrides': overrides, 'record': {'province_every': 10, 'keys': list(fixture.KEYS)}}), encoding='utf-8')
            subprocess.run([engine, 'run', '--job', job], check=True, stdout=subprocess.DEVNULL)
            out |= {f'{name}/{k}': v for k, v in hashes(folder).items()}
    if out['plain/data.bin'] == out['changed/data.bin']:
        sys.exit('the changed number changed nothing')
    Path(result).write_text(json.dumps(out, indent=1), encoding='utf-8')
    print(f'{len(out)} files')


def compare(a, b):
    a, b = (json.loads(Path(p).read_text(encoding='utf-8')) for p in (a, b))
    if bad := sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k)):
        sys.exit('different results: ' + ', '.join(bad))
    print(f'{len(a)} files are identical')


if __name__ == '__main__':
    {'run': run, 'compare': compare}[sys.argv[1]](*sys.argv[2:])
