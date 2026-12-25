"""Catalogue against MEIOU's own grapher: a made-up game.log goes through both, every line drawn must match.
   python3 tools/test_graphs.py [--ref REF]"""
import argparse, json, os, random, re, sys, tempfile

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import graphs, simcheck, simlog, srctree

ap = argparse.ArgumentParser()
srctree.add_args(ap)
tree = srctree.from_args(ap.parse_args())
logged = {'names': simlog.names(tree)}
cat = graphs.build(tree)[0]
random.seed(1)
raw = [t for t, _l, _c in simlog.Run(tree).logs]
lines = []
for it in range(5):
    for t in raw:
        m = re.match(r'(.*?):(\s*)\[(?:\d+\.)?GV_\w+\]$', t)
        lines.append(f'[effectimplementation.cpp:21736]: {m[1]}:{m[2]}£3px££1px£{random.uniform(1, 90):.3f}' if m else t)
text = '\n'.join(lines).encode('latin-1').decode('cp1252', 'replace') + '\n'          # £ is the same byte in both
with tempfile.NamedTemporaryFile('w', encoding='cp1252', errors='replace', suffix='.log', delete=False) as f:
    f.write(text)
series = simcheck.read_log(f.name, logged)
os.unlink(f.name)


def get_data(_t, name):                                                               # MT_grapher.get_data
    out, loc = [], 0
    while (loc := text.find(name, loc)) != -1:
        end = text.find('\n', loc)
        out.append(float(text[loc:end].strip().split(':')[1].strip().split('£')[-1]))
        loc = end
    return np.array(out)


class Axes(graphs.Axes):
    def plot(self, x, y, color=None, label=None, linestyle='-', **kw):
        if len(list(x)) != len(list(y)):
            raise ValueError('x and y differ in length')
        self.lines.append((label, None, None, [float(v) for v in y]))


funcs, ns = graphs.load_functions(tree)
ns['get_data'] = get_data
bad = same = 0
broken = []
for g in cat['graphs']:
    if g.get('ours'):
        continue
    ax = Axes()
    try:
        funcs[g['name']](None, ax)
    except ValueError as e:
        broken.append(g['name'])
        assert any('fails' in n for n in g.get('notes', [])), (g['name'], e)
        continue
    mine = simcheck.graph(g, series)
    assert len(mine) == len(ax.lines), g['name']
    for m, (label, _c, _s, y) in zip(mine, ax.lines):
        v = [x for x in m['values'] if x is not None][-len(y):]
        ok = m['name'] == label and len(v) == len(y) and np.allclose(v, y, atol=2e-5)
        same, bad = same + ok, bad + (not ok)
        if not ok:
            print('differs:', g['name'], label, v[:3], y[:3])
print(f'{same} lines equal, {bad} differ; fail in MEIOU\'s grapher itself: {broken}')
sys.exit(bool(bad))
