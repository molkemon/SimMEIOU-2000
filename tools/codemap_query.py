#!/usr/bin/env python3
"""Questions to the code map (server/simlab/codemap.py) and checks of the key guide (knobs/classes).

  codemap_query.py key NAME ...          who writes and reads a key, with file:line, scope and how often; what the guide says
  codemap_query.py code NAME ...         an effect, trigger or event: callers, what it calls, keys it touches
  codemap_query.py tell NAME[,arg=value ...] ...    the script in formulas and sentences ($SRC = .../MEIOUandTaxes1/src); arguments: those of its first call
  codemap_query.py file PART             definitions of the files whose path holds PART, with callers and the comment above them
  codemap_query.py shapes LIST           the keys of a list file folded to patterns (classes, properties and numbers), with scopes and use
  codemap_query.py check [PART] [--keys LIST]   problems of the guide; with a list: which keys of it nobody describes; scope claims against the script
  codemap_query.py stale                              functions whose script changed since their words were written, and those without words
  codemap_query.py seen [--files LIST]                remembers the script of all described functions as it is in this map: after their words were checked
  codemap_query.py codecheck [--files LIST]     scripted effects, triggers without words in knobs/functions; LIST = files, one per line
The map is read from $CODEMAP (codemap.py -o FILE)."""
import collections, json, os, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'server'))
from simlab import codemap, keyguide

D = json.load(open(os.environ.get('CODEMAP') or sys.exit('CODEMAP is not set')))
I, K, F = D['items'], D['keys'], D['files']
KN = {k[0]: n for n, k in enumerate(K)}
WHERE = {'c': 'country', 'p': 'province', '?': 'open'}


def index():
    t, by = collections.defaultdict(list), collections.defaultdict(list)
    for i, k, o, s, n in D['touch']:
        t[k].append((i, o, s, n)), by[i].append((k, o, s, n))
    up, down = collections.defaultdict(list), collections.defaultdict(list)
    for a, b, n in D['calls']:
        up[b].append(a), down[a].append(b)
    return t, by, up, down


T, BY, UP, DOWN = index()
at = lambda i: f'{I[i][0]} [{I[i][1]}] {F[I[i][2]]}:{I[i][3]}'


def cut(rows, n=14):
    rows = list(rows)
    return rows[:n] + ([f'... and {len(rows) - n} more'] if len(rows) > n else [])


def scopes(k, write=None):
    return ''.join(sorted({s for i, o, s, n in T[k] if write is None or (o != 'r') == write}))


def key(name):
    k = KN.get(name)
    if k is None:
        return print(name, ': no such key')
    print(f'{name}  code {K[k][1]}  line {K[k][2]}  format {K[k][3] or "-"}  shown in {K[k][4]} texts  written in {scopes(k, True) or "-"}  read in {scopes(k, False) or "-"}')
    for title, w in (('written by', True), ('read by', False)):
        g = collections.defaultdict(set)
        for i, o, s, n in T[k]:
            if (o != 'r') == w:
                g[i].add(o + s if w else s)
        print(' ', title, len(g))
        for x in cut(f'    {" ".join(sorted(v)):8} {at(i)}' for i, v in sorted(g.items(), key=lambda q: I[q[0]][1] not in ('effect', 'trigger'))):
            print(x)
    for c in guide()[0]['classes']:
        for f in c['fields']:
            if any(k == q[0] for q in f['keys']):
                print(f"  guide: {c['id']} / {f['name']}: {f.get('text')}")


def code(name):
    hits = [i for i in range(len(I)) if I[i][0] == name]
    if not hits:
        print(name, ': no such definition')
    for i in hits:
        print(at(i), 'scope', I[i][4] or '-', '|', I[i][5])
        print('  called by', len(UP[i]), *cut((f'\n    {at(j)}' for j in UP[i]), 10))
        print('  calls', len(DOWN[i]), *cut((f'\n    {at(j)}' for j in DOWN[i]), 30))
        for t, w in (('writes', True), ('reads', False)):
            ks = sorted({K[k][0] for k, o, s, n in BY[i] if (o != 'r') == w})
            print(f'  {t}', len(ks), ' '.join(cut(ks, 60)))


def shape(k):
    k = re.sub(r'(?<![A-Za-z])(SF|NM|RE|NO|BG|CL|LT|TR|BU)(?=_|[A-Z][a-z]|\d|$)|(?<=[_a-z\d])(SF|NM|RE|NO|BG|CL|LT|TR|BU)(?=[A-Z][a-z]|_|\d|$)', '@', k)
    return re.sub(r'\d+', '#', re.sub('Agriculture|Forestry|Extraction|Fishery|Commercial|Industrial|Academic', '%', k))


def shapes(path):
    g = collections.defaultdict(list)
    for k in open(path).read().split():
        g[shape(k)].append(k)
    print('# @ class or estate, % property type, # number | keys | writers, readers, texts | written in | example')
    for s, ks in g.items():
        ns = [KN[k] for k in ks]
        w = {i for n in ns for i, o, _, _ in T[n] if o != 'r'}
        r = {i for n in ns for i, o, _, _ in T[n] if o == 'r'}
        print(f"{s} | {len(ks)} | {len(w)}w {len(r)}r {sum(K[n][4] for n in ns)}t | {''.join(sorted({x for n in ns for x in scopes(n, True)})) or '-'} | {' '.join(ks[:3])} | {', '.join(cut((I[i][0] for i in w), 3))}")


_G = None


def guide():
    global _G
    _G = _G or keyguide.sort([k[0] for k in K])
    return _G


def check(args):
    g, bad = guide()
    part = args[0] if args and not args[0].startswith('--') else None
    say = [b for b in bad if not part or b.startswith(part + ':')]
    for c in g['classes']:
        if part and c['part'] != part:
            continue
        for f in c['fields']:
            sc = f.get('scope', c['scope'])
            want = {'province': 'p', 'node': 'p', 'country': 'c', 'world': 'c'}.get(sc)
            wrong = [K[k][0] for k, *_ in f['keys'] if want and (w := scopes(k, True).replace('?', '')) and want not in w]
            if wrong:
                say.append(f"{c['part']}: {c['id']} / {f['name']}: said {sc}, but the script writes {wrong[0]} in {scopes(KN[wrong[0]], True)}" + (f' (and {len(wrong) - 1} more)' if len(wrong) > 1 else ''))
            if not f.get('text') or not f.get('name'):
                say.append(f"{c['part']}: {c['id']}: {f['key']}: no words")
            dead = [k for k, *_ in f['keys'] if not T[k] and not K[k][4]]
            if f['keys'] and len(dead) == len(f['keys']) and f.get('role') != 'unused':
                say.append(f"{c['part']}: {c['id']} / {f['name']}: nothing in the script touches it, role should be unused")
    print('\n'.join(say[:200]) or 'no problems', f'\n{len(say)} problems')
    left = {K[n][0] for n in g['unsorted']}
    if '--keys' in args:
        left &= set(open(args[args.index('--keys') + 1]).read().split())
    left = sorted(left, key=lambda k: KN[k])
    print(len(left), 'keys without a class', ' '.join(left[:150]))


def codecheck(args):
    said, bad = keyguide.functions([x[0] for x in I])
    files = set(open(args[args.index('--files') + 1]).read().split('\n')) if '--files' in args else None
    left = [i for i, x in enumerate(I) if x[1] in ('effect', 'trigger') and (not files or F[x[2]] in files) and x[0] not in said]
    print('\n'.join(bad[:60]) or 'no problems')
    print(len(left), 'without words')
    for i in left[:150]:
        print(' ', at(i))


def stale(args):
    said, _ = keyguide.functions([x[0] for x in I])
    old = keyguide.seen()
    marks = {i: m for i, m in ((int(i), m) for i, m in D['marks'].items())}
    changed = [i for i, m in marks.items() if I[i][0] in said and I[i][1] in ('effect', 'trigger') and m not in old.get(I[i][0], ())]
    missing = [i for i in marks if I[i][0] not in said and I[i][1] in ('effect', 'trigger')]
    for t, l in (('changed since their words were written', changed), ('without words', missing)):
        print(len(l), t)
        print('\n'.join('  ' + at(i) for i in l))


def seen(args):
    said, _ = keyguide.functions([x[0] for x in I])
    files = set(open(args[args.index('--files') + 1]).read().split('\n')) if '--files' in args else None
    old = keyguide.seen()
    for i, m in D['marks'].items():
        x = I[int(i)]
        if x[0] in said and x[1] in ('effect', 'trigger') and (not files or F[x[2]] in files):
            old.setdefault(x[0], []).append(m)
    p = keyguide.KNOBS / 'functions/_seen.json'
    p.write_text(json.dumps({k: sorted(set(v)) for k, v in sorted(old.items())}, indent=0), 'utf-8')
    print(len(old), 'remembered')


def tell(what):
    from simlab import explain
    name, *a = what.split(',')
    src = Path(os.environ.get('SRC') or sys.exit('SRC is not set'))
    defs = {x[0]: x[1] for x in I if x[1] in ('effect', 'trigger', 'event')}
    for i in [i for i in range(len(I)) if I[i][0] == name]:
        x = I[i]
        body, _ = explain.body_of((src / F[x[2]]).read_text('latin-1'), name, x[1])
        args = dict(q.split('=', 1) for q in a) if a else (D.get('args', {}).get(str(i)) or [{}])[0]
        print(at(i), args or '')
        for s in explain.sections(explain.Explain(set(KN), defs, explain.toucher(D), None, args, x[4], D.get('roots', {}).get(str(i), '')), body, x[1], name):
            print(' ', s['title'], explain.parts([s['name']]) if s.get('name') else '', ('if ' if s['title'] != 'True when' else '') + explain.condition(s['c']) if s.get('c') else '')
            print('\n'.join(explain.lines(s.get('b', []))))


def file(part):
    for i, x in enumerate(I):
        if part.lower() in F[x[2]].lower():
            print(f"{F[x[2]]}:{x[3]} {x[0]} [{x[1]} {x[4] or '-'}] callers {len(UP[i])} writes {len({k for k, o, *_ in BY[i] if o != 'r'})} reads {len({k for k, o, *_ in BY[i] if o == 'r'})} | {x[5][:160]}")


def missions(_):
    """names of functions, events and flags that the folder missions uses: the server reads sources without that folder"""
    src = Path(os.environ['SRC'])
    text = '\n'.join(re.sub(r'#.*', '', p.read_text('latin-1')) for p in sorted((src / 'missions').glob('*.txt')))
    words, names = set(re.findall(r'[\w.:-]+', text)), {x[0] for x in I if x[1] in ('effect', 'trigger', 'event')}
    out = {'names': sorted(words & names), 'flags': sorted(set(re.findall(r'(?:set_\w+_flag\s*=\s*\{?\s*(?:flag\s*=\s*)?)"?([\w.:-]+)', text)))}
    codemap.OUTSIDE.write_text(json.dumps(out, indent=1) + '\n', 'utf-8')
    print(len(out['names']), 'names,', len(out['flags']), 'flags')


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ('key', 'code', 'file', 'shapes', 'check', 'codecheck', 'tell', 'stale', 'seen', 'missions'):
        sys.exit(__doc__)
    c, a = sys.argv[1], sys.argv[2:]
    if c == 'check':
        check(a)
    elif c in ('codecheck', 'stale', 'seen', 'missions'):
        {'codecheck': codecheck, 'stale': stale, 'seen': seen, 'missions': missions}[c](a)
    else:
        for x in a:
            {'key': key, 'code': code, 'file': file, 'shapes': shapes, 'tell': tell}[c](x)


main()
