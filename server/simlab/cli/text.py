"""Results as text for people: short tables, notes about what was cut, and a loud line when the numbers are made up."""
import builtins, shutil

MOCK = '*** MOCK ENGINE: all numbers of simulations below are made up ***'


def clean(text):
    """names, commit messages and script lines come from anybody: nothing in them may steer the terminal or hide"""
    return ''.join(c if c.isprintable() or c in '\n\t' else ' ' for c in str(text))


def print(*parts, **kw):
    builtins.print(*map(clean, parts), **kw)


def num(x):
    if x is None:
        return '-'
    if isinstance(x, bool):
        return 'yes' if x else 'no'
    if isinstance(x, float):
        a = abs(x)
        return f'{x:,.0f}' if a >= 10000 else f'{x:.1f}' if a >= 1000 else f'{x:.4g}'
    return str(x)


def percent(x):
    return '-' if x is None else f'{100 * x:+.1f} %'


def table(rows, cols, indent=''):
    """rows = dicts, cols = [(title, key or function)]"""
    if not rows:
        return
    cells = [[num(f(r) if callable(f) else r.get(f)) for _, f in cols] for r in rows]
    right = [all(isinstance(f(r) if callable(f) else r.get(f), (int, float, type(None))) for r in rows) for _, f in cols]
    width = [max(len(t), *(len(c[i]) for c in cells)) for i, (t, _) in enumerate(cols)]
    room = max(60, shutil.get_terminal_size((160, 40)).columns)
    last = len(cols) - 1
    for line in [[t for t, _ in cols], *cells]:
        out = '  '.join(c.rjust(w) if r else c.ljust(w) for c, w, r in zip(line, width, right))
        print((indent + (out if right[last] else out.rstrip()))[:room])


def notes(out):
    for k in ('note', 'cut', 'caution'):
        if out.get(k):
            print(f'({out[k]})')


def show(out, a):
    if out.get('mock'):
        print(MOCK)
    a.view(out, a)


def anything(out, a):
    for k, v in out.items():
        if k != 'mock':
            print(f'{k}: {v if not isinstance(v, float) else num(v)}')


def setup(out, a):
    print(f"SimMEIOU 2000 {out['version']}, {'without a server' if out['mode'] == 'direct' else 'server ' + out['where']}, as {out['user']}")
    print(f"engine: {out['engine']}" + (f"   git: {num(out['git'])}   EU4: {num(out['eu4'])}" if 'git' in out else '') + (f"\ndata: {out['data']}" if 'data' in out else ''))
    for p in out['problems']:
        print('! ' + p)


def source(s, a):
    print(f"{s['id']}\n  {s['kind'].replace('_', ' ')} {s['label']}" + (f"  {s['sha'][:9]}" if s.get('sha') else '') + (f"  {s['date'][:10]}" if s.get('date') else '') + (f"  {s['author']}" if s.get('author') else ''))
    if s.get('subject'):
        print('  ' + s['subject'])
    for w in s.get('warnings') or ():
        print(f'  ! {w}')
    print('  ready' if s.get('prepared') else '  not read yet (happens by itself)')


sources_resolve = sources_prepare = source


def sources_list(out, a):
    table(out['items'], [('id', 'id'), ('date', lambda s: (s.get('date') or '')[:10]), ('author', 'author'), ('about', lambda s: (s['label'] if s['kind'] in ('pr', 'commit') else s.get('subject') or '')[:80])])
    notes(out)


def sources_diff(out, a):
    print(f"{out['total']} numbers and {out['files_total']} files differ" + ('; the script itself changed too, not only numbers' if out['script_changes'] else '; only numbers changed' if out['total'] else ''))
    for f, n in out['numbers_by_file'].items() if out['total'] > len(out['items']) else ():
        print(f'  {n} numbers in {f}')
    table(out['items'], [('A', 'from'), ('B', 'to'), ('number', 'id')])
    if out['files']:
        print('files: ' + ', '.join(out['files'][:12]) + (' ...' if out['files_total'] > 12 else ''))
    notes(out)


def knobs_list(out, a):
    if out.get('groups'):
        return table(out['groups'], [('group', 'id'), ('knobs', 'knobs'), ('about', 'label')])
    k = out['knobs']
    table(k['items'], [('id', 'id'), ('now', 'value'), ('from', 'min'), ('to', 'max'), ('', lambda x: 'factor' if x.get('mode') == 'scale' else x.get('unit') or ''), ('about', 'label')])
    if not k['items']:
        print('nothing found; `literals search` looks through every number of the script')
    notes(k)


def knobs_show(k, a):
    print(f"{k['id']}: {k['label']}\n{k.get('description', '')}")
    print(f"now {num(k['value'])}, range {num(k['min'])} to {num(k['max'])}, step {num(k['step'])}" + (f" {k['unit']}" if k.get('unit') else '') + ('; a factor on all its numbers' if k.get('mode') == 'scale' else ''))
    if not k['available']:
        print('! not in this version: ' + '; '.join(k.get('missing') or ()))
    if k.get('affects'):
        print('affects ' + ', '.join(k['affects']))
    table(k['targets'][:10], [('value', 'value'), ('where', lambda t: f"{t['file']}:{t['line']}"), ('statement', 'stmt')])
    if k['targets_total'] > 10:
        print(f"({k['targets_total']} numbers in all)")
    for h in (k.get('history') or ())[:5]:
        print(f"  {h['date']} {h['author']}: {num(h['from'])} -> {num(h['to'])}")


def literals_search(out, a):
    table(out['items'], [('value', 'value'), ('id', 'id'), ('line', 'line'), ('statement', lambda x: x['stmt'][:70])])
    print(f"({out['total']} found" + (f", {len(out['items'])} shown; --limit shows more" if out['total'] > len(out['items']) else '') + ')')


def keys_search(out, a):
    table(out['items'], [('key', 'key'), ('groups', lambda k: k['agg'] + (f" by {k['weight']}" if k.get('weight') else '')), ('about', lambda k: k.get('label') or k.get('description') or k.get('about') or '')])
    notes(out)


def code(out, a):
    print(f"{out['name']} ({out['kind']}{', ' + out['scope'] if out.get('scope') else ''})" + (f": {out['label']}" if out.get('label') else ''))
    print(out['text'] or '(no description)')
    if out.get('file'):
        print(f"{out['file']}:{out['line']}")
    if c := out.get('cost'):
        print(f"cost: {num(c.get('total'))} ms per {c.get('per', 'year')}, {num(c.get('own'))} by itself ({c['how']})")
    for k in ('called_by', 'calls', 'written_by', 'named_in_a_call_by', 'read_by', 'writes', 'reads'):
        if out.get(k):
            print(f"\n{k.replace('_', ' ')}:")
            print('  ' + ('\n  ' if '(' in out[k][0] else ' ').join(out[k]))
    if out.get('told'):
        print('\n' + ' '.join(f'{k}={v}' for k, v in out['arguments'].items()))
        print('\n'.join(out['told']))


def patches(out, a):
    table(out['items'], [('id', 'id'), ('default', 'default'), ('needed here', 'available'), ('what', 'title')])


def overrides(r):
    return ', '.join(f"{o['target']} {'x' if o['op'] == 'scale' else '='} {o['value']:g}" for o in r.get('overrides') or ())


def one_run(r, a):
    n = len(r.get('seeds') or ()) or 1
    print(f"{r['id']}  {r.get('name', '')}\n  {r['state']}" + (f": {r['error']}" if r.get('error') else f", iteration {r.get('iter', 0)} of {r['iters']}" if r['state'] in ('queued', 'running') else '') +
          f", {r['iters']} iterations, {n} seed{'s' * (n > 1)}" + (f", {num(r['seconds'])} s" + ' of computing' * (n > 1) if r.get('seconds') else '') + (', known already' if r.get('cached') else ''))
    print(f"  version {r['source'].get('label')}" + (f" ({r['sha'][:9]})" if r.get('sha') else ''))
    if r.get('overrides'):
        print('  changed: ' + overrides(r))
    if r.get('climate'):
        print(f"  climate scenario: {r['climate']}")
    if r.get('visibility') == 'private':
        print('  private: others see only "private sim" in the queue')
    if r.get('summary'):
        print('  ' + ', '.join(f'{k} {num(v)}' for k, v in list(r['summary'].items())[:4]))


run = one_run


def status(out, a):
    if 'id' in out:
        return one_run(out, a)
    print(f"engine {out['engine']}, {out['running']} running, {out['waiting']} waiting" + (', the queue is paused' if out['paused'] else ''))


def view_run(r, a):
    one_run(r, a)
    for k in ('notes', 'tags'):
        if r.get(k):
            print(f'  {k}: {r[k]}')
    for m in r.get('runs') or ():
        print(f"    seed {m['seed']}: {m['id']} {m['state']}")


def runs(out, a):
    table(out['items'], [('id', 'id'), ('state', 'state'), ('iters', 'iters'), ('seeds', lambda r: len(r.get('seeds') or ()) or 1), ('version', lambda r: (r.get('source.label') or '')[:30]), ('name', lambda r: ('[MOCK] ' if r.get('mock') else '') + r['name'][:60])])
    notes(out)


def course(out, rows, key):
    print('iteration ' + ' '.join(str(i).rjust(9) for i in out['iters']))
    for name, v in rows:
        print(f'{name[:24]:<24}  {key[:20]:<20} ' + ' '.join(num(x).rjust(9) for x in v))


def query(out, a):
    if 'metric' in out:
        print(f"{out['metric']} = {num(out['value'])}" + (f"   mean {num(out['mean'])}, spread between seeds {num(out['spread'])}" if out['spread'] is not None else ''))
        if len(out['members']) > 1:
            print('  ' + ', '.join(f"seed {m['seed']}: {num(m['value'])}" for m in out['members']))
        return notes(out)
    if out['scope'] == 'world':
        table(out['items'], [('value', 'value'), ('world value after iteration ' + str(out['iter']), 'key')] if not a.band else [('value', 'value'), ('from', lambda x: x['band'][0]), ('to', lambda x: x['band'][1]), ('world value', 'key')])
        if 'iters' in out:
            course(out, [(x['key'], x['course']) for x in out['items']], '')
        return notes(out)
    keys = out['keys']
    cols = [('id', 'id'), ('name', 'name')] + [(k, k) for k in keys]
    if a.band:
        cols += [(f'{k} from..to', lambda x, k=k: '..'.join(num(v) for v in x['band'][k])) for k in keys]
    table(out['items'], cols)
    for k, t in out['totals'].items():
        print(f"all {t['rows']} rows, {k}: " + ', '.join(f'{n} {num(v)}' for n, v in t.items() if n != 'rows'))
    for k, v in (out.get('agg') or {}).items():
        if v != 'sum':
            print(f'{k}: {v}')
    for k in keys if 'iters' in out else ():
        course(out, [(str(x.get('name') or x['id']), x['course'][k]) for x in out['items']], k)
    notes(out)


def plain(v):
    return 'as the script stands' if v is None else ', '.join(map(str, v)) or 'none' if isinstance(v, list) else 'yes' if v is True else 'no' if v is False else v


def differ(d):
    for k, v in d.items():
        if k == 'numbers':
            for x in v:
                print(f"  {x['target']}: A {x['a']}, B {x['b']}")
        elif k != 'numbers_total':
            print(f'  {k}: A {plain(v[0])}, B {plain(v[1])}')


def compare(out, a):
    print('set differently:' if out['differs'] else 'nothing was set differently')
    differ(out['differs'])
    how = {'paired': f"judged by {out['n']} pairs with the same dice", 'groups': f"judged by {out['n']} seeds per side", 'baseline': 'judged by the usual spread between dice', 'none': 'cannot be judged'}[out['basis']]
    cols = [('A', 'value_a'), ('B', 'value_b'), ('B - A', 'diff'), ('', lambda x: percent(x.get('rel'))), ('signal', 'signal')]
    if 'metric' in out:
        print(f"{out['metric']}  ({how})")
        table([out], cols)
    elif 'items' in out:
        print(f"world values ({how}): " + ', '.join(f'{n} {k}' for k, n in out['counts'].items() if n))
        table(out['items'], cols + [('value', 'key')])
    else:
        print(how)
        for k, x in out['keys'].items():
            print(f"\n{k} by {out['scope'].replace('_', ' ')}: " + ', '.join(f'{n} {s}' for s, n in x['counts'].items() if n))
            if x.get('whole'):
                table([{**x['whole'], 'name': 'all of it'}, *({**r, 'name': r.get('name') or r['id']} for r in x['items'])], cols + [('where', 'name')])
            else:
                table([{**r, 'name': r.get('name') or r['id']} for r in x['items']], cols + [('where', 'name')])
            notes(x)
    notes(out)


def checks(out, a):
    print(', '.join(f'{n} {s}' for s, n in out['counts'].items()))
    if any(c.get('early') for c in out['items']):
        print('This run is short and still moving: most expected ranges belong to a settled sim of about 350 iterations ("too early").')
    table(out['items'], [('', lambda c: 'too early' if c.get('early') and c['status'] in ('bad', 'warn') else c['status']), ('value', 'value'), ('expected', lambda c: '..'.join('' if x is None else num(x) for x in c['expected']) if isinstance(c.get('expected'), list) else str(c.get('expected'))), ('check', 'label')])


def graphs(out, a):
    if 'items' in out:
        table(out['items'], [('id', 'id'), ('title', 'title'), ('what', lambda g: (g.get('what') or '')[:90])])
    else:
        print(f"{out['title']} ({out.get('unit') or ''}): {out.get('what') or ''}")
        course({'iters': out['x']}, [(s['name'], s['values']) for s in out['series']], '')
    notes(out)


def history(out, a):
    if 'places' in out:
        table(out['places'], [('finding', 'finding'), ('sim', 'sim'), ('sources say', 'best'), ('from', 'low'), ('to', 'high'), ('unit', 'unit'), ('conf.', 'confidence'), ('metric', 'metric'), ('place', 'label'), ('sources', lambda p: ', '.join(p['witnesses'])[:60])])
        return notes(out)
    if 'summary' not in out:
        return table(out['items'], [('id', 'id'), ('unit', 'unit'), ('compared', 'comparability'), ('is', 'role'), ('observations', 'n'), ('what', 'label')])
    table([s for s in out['summary'] if s['observations']], [('metric', 'metric'), ('compared', 'compared'), ('of', 'observations'), ('people covered', lambda s: '-' if s.get('coverage') is None else f"{100 * s['coverage']:.0f} %"),
                                                                 ('inside', 'inside'), ('near', 'near'), ('too low', 'low'), ('too high', 'high'), ('sim/history', 'median_ratio')])
    print()
    table(out['items'], [('verdict', 'verdict'), ('sim', 'sim'), ('history', 'best'), ('from', 'low'), ('to', 'high'), ('year', 'year'), ('conf.', 'confidence'), ('metric', 'metric'), ('place', lambda x: x['place_label'][:30]), ('source', 'source')] + ([('why', 'reason')] if a.all else []))
    notes(out)
    print('(no total score: look at how much is compared and how sure the sources are)')


def sweep(out, a):
    print(f"{out['knob']}, sweep {out['sweep']}")
    table(out['items'], [('value', 'value'), ('run', 'run')] + ([(out['metric'], 'metric'), ('spread', 'spread')] if 'metric' in out else []) + ([('state', 'state')] if 'state' in out['items'][0] else []))
    notes(out)


def optimize(out, a):
    g = out['goal']
    print(f"{out['metric']}: " + (f"wanted {num(g['value'])}" if g['kind'] == 'want' else {'max': 'as large as possible', 'min': 'as small as possible'}[g['kind']]))
    row = lambda p: {**p['values'], 'm': p['metric'], 'pm': p.get('plus_minus'), 'run': p['run']}
    ids = [k['id'] for k in out['knobs']]
    table([row(p) for p in out['evaluations']], [*((i.split('#')[-1] if '#' in i else i, i) for i in ids), ('metric', 'm'), ('+-', 'pm'), ('run', 'run')])
    best = ', '.join(f'{k} = {num(v)}' for k, v in out['best']['values'].items())
    print(f"\nbest: {best}   metric {num(out['best']['metric'])}" + (f" +- {num(out['best']['plus_minus'])}" if out['best'].get('plus_minus') is not None else '') + (f", goal {'reached' if out['reached'] else 'NOT reached'}" if 'reached' in out else ''))
    if out['better_than_start']:
        print(f"against the start: {num(out['better_than_start']['diff'])} ({out['better_than_start']['signal']})")
    if out.get('with_other_dice'):
        o = out['with_other_dice']
        print(f"with other dice: {num(o['mean'])}" + (f" ({'holds' if o['holds'] else 'does NOT hold'})" if 'holds' in o else ''))
    print(f"stopped: {out['stopped']}; {out['used']} of {out['budget']} points used, {len(out['seeds'])} seeds each")
    for n in out['notes']:
        print(f'! {n}')


def export(out, a):
    print(f"{out['file']} ({out['bytes']:,} bytes)")


def apply(out, a):
    if 'saves' in out:
        print('saved before:' if out['saves'] else 'nothing was saved into a folder yet')
        return table(out['saves'], [('save', 'id'), ('when', 'created'), ('state', 'state'), ('numbers', 'numbers'), ('undo', 'can_undo'), ('run', 'name'), ('folder', 'folder')], '  ')
    if 'undone' in out:
        return print(f"undone: {', '.join(f['path'] for f in out['undone']['files'])}")
    if 'summary' in out:
        print(f"{out['summary']} in {out['folder']['path']}")
        table(out['files'], [('file', 'path'), ('numbers', 'numbers'), ('lines', 'lines')], '  ')
    else:
        for f in out['files']:
            print(f['diff'].rstrip('\n'))
        if not out['files'] and not out['open']:
            print('nothing to change: the folder has these numbers already' if out['already'] else 'nothing to change')
        for c in out['conflicts']:
            print(f"? {c['id']}: {c['text']}" + (f" -> {c['choice']}" if c['choice'] else ''))
            for o in c['options'] if not c['choice'] else ():
                print(f"    {o['id']}: {o['label']}")
    for w in out['warnings']:
        print('! ' + w)
    if n := out['differs']['total'] if not out.get('open') else 0:
        print(f"! {n} other files of the folder differ from the version of the run ({', '.join(out['differs']['files'][:3])}{', ...' if n > 3 else ''}): its result there can differ too")
    for x in out.get('next', ()):
        print('- ' + x)
    if out.get('id'):
        s = out['simulate']
        print(f"undo: apply --undo {out['id']}\nconfirm: run {s['ref']} --iters {s['iters']} --seeds {','.join(map(str, s['seeds']))}" + (''.join(f' --patch {p}' for p in s['patches']) or ' --no-patches') + (f" --climate {s['climate']}" if s.get('climate') else ''))


def queue(out, a):
    print(f"{out['totals']['running']} running, {out['totals']['waiting']} waiting, {out['slots']} side by side" + (', paused' if out['paused'] else ''))
    table(out['running'] + out['waiting'], [('state', 'state'), ('run', 'run_id'), ('iteration', lambda j: f"{j.get('iter', '?')}/{j.get('iters', '?')}"), ('starts in s', 'eta_start_s'), ('done in s', 'eta_done_s'), ('by', 'author'), ('name', lambda j: j.get('name') or j.get('label'))])
    notes(out)


def cancel(out, a):
    for r in out['items']:
        print(f"{r['id']} {r['state']}")


def tokens_create(t, a):
    print(f"{t['token']}\n  This is the only time it is shown. Name {t['name']}, may {' and '.join(t['scopes'])}, valid until {(t['expires'] or 'revoked')[:10]}.\n  Use it: SIMMEIOU_TOKEN=... or Authorization: Bearer ...")


def tokens_list(out, a):
    table(out['items'], [('id', 'id'), ('may', lambda t: ' and '.join(t['scopes'])), ('created', lambda t: t['created'][:10]), ('valid until', lambda t: (t['expires'] or 'revoked')[:10] + (' (over)' if t['expired'] else '')), ('last used', lambda t: (t['last_used'] or 'never')[:10]), ('name', 'name')])
