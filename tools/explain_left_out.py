"""Looks for words of the script that the explanation of a function leaves out: names, numbers and flags that stand in it and nowhere in what is told.

  python3 tools/explain_left_out.py SRC MAP [--part 0/8] [--show 40]

Prints how often every statement lost its value, with examples. Raw script counts as told. A guard for explain.py: what it does not understand has to be shown, never dropped."""
import argparse, collections, json, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server'))
from simlab import explain as X
from simlab.codemap import EVENTS as EVENT_CALLS, LOOP

# not part of what a function does: the look of an event, notes for programmers
LOOK = {'log', 'picture', 'color', 'ai_will_do', 'major', 'namespace', 'id', 'title', 'desc', 'highlight', 'goto', 'provinces_to_highlight', 'tooltip', 'ai_importance', 'is_triggered_only', 'fire_only_once', 'hidden', 'lhs', 'which', 'on_trigger', 'duration'}


def acts(b):
    """does a block do anything? A condition around nothing, or around a log line, is not told"""
    return any(k not in ('log', 'limit') and (not isinstance(v, list) or k not in ('if', 'else_if', 'else', 'AND', None) and not LOOP.match(k) or acts(v)) for k, v, _ in b)


def strings(o, out):
    if isinstance(o, (str, int, float)):
        out.append(str(o))
    elif isinstance(o, dict):
        for k, v in o.items():
            if k not in ('line', 'at', 't'):
                strings(v, out)
    elif isinstance(o, (list, tuple)):
        for v in o:
            strings(v, out)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('src')
    ap.add_argument('map')
    ap.add_argument('--part', default='0/1')
    ap.add_argument('--show', type=int, default=40)
    a = ap.parse_args()
    src, d, (part, parts) = Path(a.src), json.loads(Path(a.map).read_text('utf-8')), map(int, a.part.split('/'))
    keys, defs, touches = {k[0] for k in d['keys']}, {}, X.toucher(d)
    for x in d['items']:
        if x[1] in ('effect', 'trigger', 'event'):
            defs.setdefault(x[0], x[1])
    trees, miss, seen, bad = {}, collections.defaultdict(list), 0, []
    for n, x in enumerate(d['items']):
        if x[1] not in ('effect', 'trigger', 'event', 'decision') or n % parts != part:
            continue
        f = d['files'][x[2]]
        if f not in trees:
            trees[f] = (src / f).read_text('latin-1')
        body, _ = X.body_of(trees[f], x[0], x[1])
        if body is None:
            bad.append((x[0], 'not found'))
            continue
        args = (d['args'].get(str(n)) or [{}])[0]
        e = X.Explain(keys, defs, touches, None, args, x[4], d['roots'].get(str(n), ''))
        try:
            told = strings([X.sections(e, body, x[1], x[0]), X.about(e, body) if x[1] == 'event' else {}], [])
        except Exception as q:
            bad.append((x[0], repr(q)[:160]))
            continue
        seen += 1
        text = ' '.join(told)
        plain = ' ' + re.sub(r'\s+', ' ', X.words(text)).lower() + ' '

        def look(b, path):
            for k, v, line in e.flat(b):
                if k in LOOK or k in X.YES or X.HELPER.match(str(v)) or v in ('ROOT', 'PREV', 'FROM', 'THIS'):
                    continue
                if isinstance(v, list):
                    if (k in ('if', 'else_if') or LOOP.match(k or '')) and x[1] != 'trigger' and not acts(v):
                        continue
                    if k in EVENT_CALLS and any(a == 'random' for a, _, _ in v):          # told as a sum: in 30 to 40 days
                        v = [q for q in v if q[0] != 'random']
                    if not (path and path[-1] == 'if' and k == 'limit' and any(p == 'always' for p, _, _ in v)):
                        look(v, (*path, k or '{}'))
                    continue
                if v is None or v.startswith('event_target:') or e.is_place(v) and not v.isdigit() or v in ('0', '0.001', '1000'):
                    continue
                w = k if v in ('yes', 'no') else v
                m = X.num(w)
                if not (w in text or X.words(w).lower() in plain or m is not None and (str(X.show(m)) in text or str(X.show(-m)) in text)):
                    miss[f'{path[-1]}.{k}' if path else k].append(f'{x[0]} ({f.split("/")[-1]}:{line + 1}): {w}')
        look(body, ())
    for n, e in bad:
        print('NOT TOLD', n, e)
    for k, v in sorted(miss.items(), key=lambda q: -len(q[1]))[:a.show]:
        print(len(v), k, v[:3])
    print(seen, 'functions,', sum(map(len, miss.values())), 'values left out')


if __name__ == '__main__':
    main()
