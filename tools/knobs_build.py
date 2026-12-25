"""Build knobs/knobs.json from knobs/curated.py.

    knobs_build.py --repo MEIOU_CHECKOUT [--ref origin/v3.0-ProjectionFix] [--changes data/knobs/changes.jsonl]

Pins every locator at the reference ref (which match, how many, value), traces each number back through the changed
literals mined by knobs_mine.py, and names the next simulation commit after every change. Read-only on the checkout.
"""
import argparse, json, os, re, subprocess, sys
from collections import defaultdict

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(HERE, 'tools'), os.path.join(HERE, 'knobs')]
import curated
import knobs_resolve as R

IMPORTS = {'454f057ad', '7f8509616', 'd8d49e066', '89fd14198'}  # whole branches copied in: real changes, no real date


def git(repo, *args):
    return subprocess.run(['git', '-C', repo, *args], capture_output=True, text=True, check=True, errors='replace').stdout


def pin(tree, knob, c):
    """Locator with pick/of/expect at the reference ref; the authoring hints `ord`, `hint` and `all` go away."""
    c = dict(c)
    if c.get('only_when') is True:
        c['only_when'] = c.pop('when')
    order, hint, every = c.pop('ord', None), c.pop('hint', None), c.pop('all', False)
    was = c.pop('was', [])
    found = R.candidates(tree, c) or []
    idx = [i for i, l in enumerate(found, 1) if hint is None or l.value == float(hint)]
    if order == 'last':
        idx = idx[-1:]
    elif order:
        idx = idx[order - 1:order]
    if not idx or (len(idx) > 1 and not every):
        lines = [f'{l.line}={l.value:g}' for l in found]
        raise SystemExit(f'{knob}: {len(idx)} of {len(found)} matches, need one: {lines[:12]}\n  {c}')
    c.update({'all': True} if every and len(idx) == len(found) else {'pick': idx}, of=len(found), expect=[found[i - 1].value for i in idx])
    return c, [found[i - 1] for i in idx], was


class History:
    def __init__(self, path, repo, ref):
        self.repo = repo
        dates = set(git(repo, 'log', '--format=%aI', ref).split())
        self.by_def, self.const = defaultdict(list), defaultdict(list)
        for line in open(path, encoding='utf-8'):
            r = json.loads(line)
            if r['date'] in dates:
                (self.const if r['file'] == 'constants.txt' else self.by_def)[r['def']].append(r)
        for d in (*self.by_def.values(), *self.const.values()):
            d.sort(key=lambda r: r['date'], reverse=True)
        self.sims = [l.split('\x02') for l in git(repo, 'log', '--no-merges', '--reverse', '--date=short', '--format=%h\x02%aI\x02%s', ref, '--',
                                                  'MEIOUandTaxes1/src/events/00-POP_Init-0.txt', 'MEIOUandTaxes1/events/00-POP_Init-0.txt').splitlines()]
        self.next = {}

    def next_sim(self, r):
        if r['sha'] not in self.next:
            hit = None
            for sha, date, _ in self.sims:
                if date >= r['date'] and subprocess.run(['git', '-C', self.repo, 'merge-base', '--is-ancestor', r['sha'], sha]).returncode == 0:
                    hit = sha
                    break
            self.next[r['sha']] = hit
        return self.next[r['sha']]

    def trace(self, tree, l, was):
        """Changes of one number, newest first: follow its value backwards through the records of the same statement."""
        same = [x for x in tree.file(l.file)[l.defn] if x.sig == l.sig]
        nth, value, out = same.index(l) + 1, l.value, []
        groups = defaultdict(list)
        for r in self.by_def.get(l.defn, ()):
            stmt, _, param = r['sig'].rpartition('@')
            if stmt.partition('{')[0].split('/')[-1].split('=')[0] != l.effect or param not in (l.param, *was):
                continue
            words = dict(p.split('=', 1) for p in stmt.partition('{')[2].rstrip('}').split() if '=' in p)
            if any(words.get(k, '#') not in ('#', v) for k, v in l.args.items() if k != l.param and k in ('lhs', 'class', 'type', 'return', 'output', 'worker')):
                continue
            groups[r['date'], r['sha']].append(r)
        for (_, _), rs in sorted(groups.items(), reverse=True):
            hits = [r for r in rs if r['to'] == value]
            exact = [r for r in hits if r['ord'] == nth and (r['sig'] == l.sig or r['sig'].rpartition('@')[2] != l.param)]
            hits = [r for r in hits if r['sig'] != l.sig or r['of'] != len(same)]  # position comparable, but another one
            if exact or len({r['from'] for r in hits}) == 1:
                r = (exact or hits)[0]
                out.append(r)
                value = r['from']
        old = [r for (_, _), rs in sorted(groups.items(), reverse=True) for r in rs if r['sig'].rpartition('@')[2] in was]
        return out if any(r in out for r in old) else out + old  # the parameter was renamed together with its unit

    def trace_older(self, older):
        """Changes from before a refactoring: (definition, effect, lhs) of the statement that held the number then."""
        defn, effect, lhs = older
        return [r for r in self.by_def.get(defn, ()) if r['sig'].startswith(f'{effect}{{lhs={lhs} value=#')]

    def trace_const(self, l):
        out, value = [], l.value
        for r in self.const.get(l.const, ()):
            if r['to'] == value:
                out.append(r)
                value = r['from']
        return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--repo', required=True)
    p.add_argument('--ref', default='origin/v3.0-ProjectionFix')
    p.add_argument('--changes', default=os.path.join(HERE, 'data', 'knobs', 'changes.jsonl'))
    p.add_argument('--out', default=os.path.join(HERE, 'knobs', 'knobs.json'))
    a = p.parse_args()
    tree, hist, knobs, seen = R.Tree(repo=a.repo, ref=a.ref), History(a.changes, a.repo, a.ref), [], set()
    for k in curated.KNOBS:
        assert k['id'] not in seen, k['id']
        seen.add(k['id'])
        pinned, hits, changes = [], [], {}
        for c in k['locators']:
            older = c.pop('older', None)
            c, ls, was = pin(tree, k['id'], c)
            pinned.append(c)
            hits += ls
            for l in ls:
                for r in (hist.trace(tree, l, was) or (hist.trace_const(l) if l.const else [])) + (hist.trace_older(older) if older else []):
                    changes.setdefault(r['sha'], r)
        values = {l.value for l in hits}
        if k['mode'] == 'set' and len(values) > 1:
            raise SystemExit(f'{k["id"]}: its numbers differ ({sorted(values)}), use mode="scale"')
        value = 1.0 if k['mode'] == 'scale' else values.pop()
        history = [{'sha': r['sha'], 'date': r['date'][:10], 'author': r['author'], 'message': r['subject'], 'from': r['from'], 'to': r['to'],
                    'sim': hist.next_sim(r), **({'what': f'{r["def"]}: {r["sig"]}'[:160]} if k['mode'] == 'scale' else {}), **({'import': True} if r['sha'] in IMPORTS else {})} for r in sorted(changes.values(), key=lambda r: r['date'], reverse=True)]
        lo, hi, step = k['min'], k['max'], k['step']
        lo = value / 5 if lo is None else lo
        hi = value * 5 if hi is None else hi
        step = step or max(0.001, 10 ** (len(str(int(value))) - 2) if value >= 10 else 0.01 if value >= 0.1 else 0.001)
        lo, hi = round(lo, 3), round(hi, 3)
        assert lo <= value <= hi, (k['id'], lo, value, hi)
        entry = {f: k[f] for f in ('id', 'label', 'group', 'description')}
        if k['unit']:
            entry['unit'] = k['unit']
        entry.update(mode=k['mode'], value=value, min=lo, max=hi, step=step)
        if lo > 0 and hi / lo >= 50:
            entry['log'] = True
        const = {l.const for l in hits}
        if len(const) == 1 and None not in const:
            entry['constant'] = const.pop()
        entry.update(impact=k['impact'], impact_reason=k['impact_reason'], affects=k['affects'],
                     edits=sum('import' not in h for h in history), history=history, targets=[R.literal_id(tree, l) for l in hits], locators=pinned)
        if k['note']:
            entry['note'] = k['note']
        knobs.append(entry)
    data = {'version': 1, 'ref': a.ref, 'sha': git(a.repo, 'rev-parse', a.ref).strip(),
            'groups': [dict(zip(('id', 'label', 'description'), g)) for g in curated.GROUPS], 'knobs': knobs}
    text = json.dumps(data, indent=1, ensure_ascii=False)
    text = re.sub(r'\[\s+((?:-?[\d.]+,?\s*)+)\]', lambda m: '[' + ' '.join(m.group(1).split()) + ']', text)
    open(a.out, 'w', encoding='utf-8').write(text + '\n')
    print(f'{len(knobs)} knobs, {sum(len(k["targets"]) for k in knobs)} numbers, {sum(k["edits"] > 0 for k in knobs)} with history')


if __name__ == '__main__':
    main()
