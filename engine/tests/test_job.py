"""The program from the outside: job in, files out, on the made-up mod of tests/smoke.

    python engine/tests/test_job.py <engine>        (ctest runs it when it finds Python)"""
import json, struct, subprocess, sys, tempfile, zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tests' / 'smoke'))
import fixture                                                                      # noqa: E402

engine = str(Path(sys.argv[1]).resolve())
bad = []


def expect(ok, text):
    if not ok:
        bad.append(text)


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    mod, game = fixture.make(tmp)
    src = mod / 'MEIOUandTaxes1' / 'src'
    subprocess.run([engine, 'params', '--src', src, '--out', tmp / 'params.jsonl'], check=True)
    params = [json.loads(x) for x in (tmp / 'params.jsonl').read_text(encoding='utf-8').splitlines()]
    for p in params:
        text = (src / p['file']).read_bytes()
        expect(text[p['pos']:p['pos'] + len(p['text'])].decode('latin-1') == p['text'], f'position of {p["id"]}')
    expect(len({p['id'] for p in params}) == len(params), 'ids are unique')
    rate = next(p for p in params if p['text'] == '0.075')

    def run(name, overrides=(), **fields):
        out = tmp / name
        out.mkdir()
        job = {'format': 1, 'src': str(src), 'eu4': str(game), 'out': str(out), 'iters': 25, 'seed': 1, 'rulers': 0, 'finalise': True, 'overrides': list(overrides),
               'record': {'province_every': 10, 'keys': ['People', 'no such key']}, **fields}
        (tmp / (name + '.json')).write_text(json.dumps(job), encoding='utf-8')
        p = subprocess.run([engine, 'run', '--job', tmp / (name + '.json')], capture_output=True)
        lines = [json.loads(x) for x in p.stdout.decode('utf-8').splitlines()]
        return p.returncode, lines, {f.name: f.read_bytes() for f in sorted(out.iterdir())}

    def column(files, scope, key, part='final'):
        index = json.loads(files['index.json'])
        o = index[part][scope]
        at, size, kind = o['cols'][o['keys'].index(key)]
        raw = files['data.bin'][at:at + size]
        raw = zlib.decompress(raw) if kind.endswith('z') else raw
        code, width = {'i32': ('i', 4), 'i64': ('q', 8), 'f32': ('f', 4), 'f64': ('d', 8)}[kind.rstrip('z')]
        return list(struct.unpack(f'<{len(raw) // width}{code}', raw))

    def change(value, **other):
        return {**{k: rate[k] for k in ('id', 'file', 'line', 'col', 'pos', 'text')}, 'value': value, **other}

    code, lines, plain = run('plain')
    expect(code == 0 and lines[-1] == {'t': 'done'}, 'a plain job works')
    expect([x['iter'] for x in lines if x['t'] == 'progress'] == list(range(1, 26)), 'one progress line per iteration')
    expect(sorted(plain) == ['data.bin', 'index.json', 'state.json.z'], 'three files')
    index = json.loads(plain['index.json'])
    expect(index['series']['world']['keys'] == ['Total Wealth', 'Alder people'], 'world values, one of a single province')
    expect(index['series']['province']['keys'] == ['People'] and index['series']['province']['iters'] == [10, 20, 25], 'recorded key, unknown one skipped')
    people = column(plain, 'province', 'People')
    expect(round(column(plain, 'world', 'Alder people', 'series')[-1] * 1000) == people[index['ids']['province'].index(1)], 'series and end state agree')
    expect(run('again')[2] == plain, 'the same job gives the same bytes')
    expect(run('dice', seed=2)[2]['data.bin'] != plain['data.bin'], 'another seed gives another result')
    expect(run('same', [change('0.075')])[2]['data.bin'] == plain['data.bin'], 'an override with the old value changes nothing')
    changed = run('changed', [change('0.0810')])
    expect(changed[0] == 0 and column(changed[2], 'province', 'People') != people, 'an override changes the result')
    edited = src / rate['file']
    edited.write_bytes(edited.read_bytes().replace(b'0.075', b'0.081'))
    expect(run('edited')[2]['data.bin'] == changed[2]['data.bin'], 'an override equals an edit of the file')
    expect(index['warnings'] == [] and not any(x['t'] == 'log' and 'endless' in x['msg'] for x in lines), 'no warnings')
    text = edited.read_text(encoding='latin-1')
    edited.write_text(text.replace('Small_Harvest = {\n', 'Small_Harvest = {\n\twhile = {\n\t\tlimit = { always = yes }\n\t\tset_key = { lhs = Tmp2 value = 0 }\n\t}\n', 1), encoding='latin-1')
    code, lines, files = run('endless', iters=3)
    warnings = json.loads(files['index.json'])['warnings']
    expect(code == 0 and len(warnings) == 1, 'a loop without end is cut off and reported')
    where = {k: warnings[0][k] for k in ('kind', 'def', 'file', 'line', 'iter', 'count')} if warnings else {}
    expect(where == {'kind': 'endless_loop', 'def': 'Small_Harvest', 'file': rate['file'], 'line': 1 + text[:text.index('Small_Harvest = {')].count('\n') + 1, 'iter': 1, 'count': 15},
           f'place and number of the loop: {where}')
    expect(sum(x['t'] == 'log' and x['level'] == 'warn' and 'endless loop' in x['msg'] for x in lines) == 2, 'the log names it')
    edited.write_text(text, encoding='latin-1')
    code, lines, files = run('stale', [change('0.1')])
    expect(code != 0 and lines[-1]['t'] == 'error' and not files, 'an override whose old number is not there is an error')
    code, lines, files = run('here', out=str(tmp / 'new' / 'folder'))
    expect(code == 0 and sorted(x.name for x in (tmp / 'new' / 'folder').iterdir()) == ['data.bin', 'index.json', 'state.json.z'], 'a missing output folder is made')
    (tmp / 'file').write_text('x', encoding='utf-8')
    code, lines, files = run('nowhere', out=str(tmp / 'file' / 'folder'))
    expect(code != 0 and lines[-1]['t'] == 'error' and 'output folder' in lines[-1]['msg'] and not any(x['t'] == 'phase' for x in lines), 'an impossible output folder ends the job before it starts')
    # going on from a state (tools/save_state.py): it replaces the values of the first day, `iters` counts from the start of the game
    codes = dict(x.split(' : ') for x in (src / 'keys.txt').read_text(encoding='latin-1').splitlines() if ' : ' in x)
    state = tmp / 'game.state'
    state.write_text(f"own\tAAX\t2\t1\nown\tBBX\t3\t4\t6\nvar\t1\t{codes['People'].strip()}\t123456\nflag\t1\tsome_flag\nprov\t1\tdevastation\t5000\nctry\tAAX\tstability\t1000\n", encoding='latin-1')
    code, lines, files = run('state', iters=1, finalise=False, state=str(state))
    first = run('first', iters=1, finalise=False)[2]
    at = index['ids']['province'].index(1)
    expect(code == 0 and column(files, 'province', 'People')[at] > 5 * column(first, 'province', 'People')[at] > 0, 'a run goes on from the values of the state')
    expect(run('no_state', state=str(tmp / 'missing'))[0] != 0, 'a missing state is an error')
    edited.write_text(text, encoding='latin-1')
    subprocess.run([engine, 'profile', '--src', src, '--eu4', game, '--iters', '6', '--skip', '2', '-o', tmp / 'work.json'], check=True)
    work = json.loads((tmp / 'work.json').read_text(encoding='utf-8'))
    events = [k for k in work['year'] if k != 'POP_StartUp.007']
    expect(work['years'] == 4 and events and all(work['year'][k]['n'] == 1 for k in events), f'every event of the loop once a year: {[(k, work["year"][k]["n"]) for k in events]}')
    own, whole = [0] * len(work['kinds']), [0] * len(work['kinds'])
    for k in events:
        own = [a + sum(d[1][i] for d in work['year'][k]['defs'].values()) for i, a in enumerate(own)]
        whole = [a + b for a, b in zip(whole, work['year'][k]['defs']['event:' + k][2])]
    expect(sum(own) > 0 and all(abs(a - b) < 1e-3 * max(1, a) for a, b in zip(own, whole)), f'the own work of all definitions is the work of the events: {own} {whole}')
    expect(work['start'] and 'POP_StartUp.008' in work['final'] and 'POP_StartUp.008' in work['start'], 'the start and Finalise are kept apart')
    expect(work['final']['POP_StartUp.008']['defs']['event:POP_StartUp.008'][1][0] > 0, 'Finalise is counted')
    version = json.loads(subprocess.run([engine, 'version'], capture_output=True, check=True).stdout)['version']
    expect(version.split('+')[0] == (Path(__file__).resolve().parents[2] / 'VERSION').read_text(encoding='utf-8').strip(), f'version of the product: {version}')
    expect(index['engine'] == 'simlab-engine ' + version, 'the result names the engine')
    code, lines, files = run('broken', src=str(tmp / 'nowhere'))
    expect(code != 0 and lines[-1]['t'] == 'error', 'a missing source is an error')

for text in bad:
    print('FAILED:', text)
print('job:', 'ok' if not bad else f'{len(bad)} failed')
sys.exit(bool(bad))
