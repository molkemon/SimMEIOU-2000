"""Dev data for the mock adapter, derived from a local MEIOU checkout into web/.mock (git-ignored, never committed).

    python3 scripts/mock_data.py [--src .../MEIOUandTaxes1/src] [--out .mock]

Real map, real names and colours, real end-of-sim values (00-POP_Init-*.txt), real literals and source files.
Only the course of an iteration and the reaction to a knob are invented, by src/api/mock.
"""
import argparse, glob, json, os, re, shutil, sys, zlib
from collections import Counter, defaultdict
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument('--src', default=os.path.join(HERE, '../../../meiou-a/MEIOUandTaxes1/src'))
ap.add_argument('--out', default=os.path.join(HERE, '../.mock'))
A = ap.parse_args()
SRC, OUT = os.path.abspath(A.src), os.path.abspath(A.out)
os.makedirs(OUT, exist_ok=True)
rd = lambda p, enc='latin-1': open(os.path.join(SRC, p), encoding=enc, errors='replace').read()


def dump(name, obj):
    with open(os.path.join(OUT, name), 'w') as f:
        json.dump(obj, f, separators=(',', ':'), ensure_ascii=False)
    print(name, os.path.getsize(os.path.join(OUT, name)) // 1024, 'KB')


# --- map and geography: made by the server's own static_data module ------------------------------------------------
SERVER = os.path.abspath(os.path.join(HERE, '../../server'))
sys.path.insert(0, SERVER)
from simlab.static_data import ensure  # noqa: E402
folder = str(ensure(SRC))
link = os.path.join(OUT, 'map')
if os.path.islink(link): os.unlink(link)
os.symlink(folder, link)
static = json.load(open(os.path.join(folder, 'static.json')))
MAXID = max(p['id'] for p in static['provinces'])
tags = [c['tag'] for c in static['countries']]
tidx = {t: i for i, t in enumerate(tags)}

# --- keys and end values -----------------------------------------------------------------------------------------
code = {}
for l in rd('keys.txt').splitlines():
    if ' : ' in l:
        a, b = l.split(' : '); code[b.strip()] = a.strip()
desc = {}; sect = {}; cur = ''
for l in rd('vars_important_explanation.csv').splitlines():
    p = l.split(';')
    if p[0].endswith(':') and not p[0].startswith('Key Name'): cur = p[0][:-1]
    elif len(p) > 1 and p[1]: desc[p[0]] = p[1]; sect[p[0]] = cur
pv = defaultdict(dict); cv = defaultdict(dict)
for f in sorted(glob.glob(SRC + '/events/00-POP_Init-?.txt')):
    cur = None
    for line in open(f, encoding='latin-1'):
        m = re.match(r'\s*(\w+) = \{\s*$', line)
        if m: cur = m[1]
        if cur and '_v={' in line:
            isp = cur.isdigit(); store = pv if isp else cv; k0 = int(cur) if isp else cur
            for mm in re.finditer(r'_v=\{v=(\w+) n=([-\d.]+)\}', line):
                store[code.get(mm[1], mm[1])][k0] = float(mm[2])
print('province keys', len(pv), 'country keys', len(cv))
for d in ('keys', 'ckeys', 'src'):
    shutil.rmtree(os.path.join(OUT, d), ignore_errors=True); os.makedirs(os.path.join(OUT, d))
used_p, used_c = [], []
for k, vals in pv.items():
    if len(vals) < 12 or re.search(r'^UNUSED|Tmp|^tv', k): continue
    a = np.zeros(MAXID + 1, np.float32)
    for i, v in vals.items():
        if i <= MAXID: a[i] = v
    a.tofile(os.path.join(OUT, 'keys', k + '.f32')); used_p.append(k)
for k, vals in cv.items():
    if len(vals) < 3 or re.search(r'^UNUSED|Tmp|^tv', k): continue
    a = np.zeros(len(tags), np.float32)
    for t, v in vals.items():
        if t in tidx: a[tidx[t]] = v
    a.tofile(os.path.join(OUT, 'ckeys', k + '.f32')); used_c.append(k)
GR = [('Population', r'^(SF|NM|RE|NO|BG|CL|LT|BU|TR)_|^Class_|^POP_|^Growth|^Ideal|^Dev_'), ('Production', r'^Prod'), ('Trade', r'^TN_|^Trade|^CE_|^export'),
      ('Land and climate', r'^Land|^Coord'), ('Buildings and property', r'^Building|Prp'), ('Infrastructure', r'^Infra'), ('Tax and administration', r'^Tax|^Admin|^BU_|^Crpt|^Stat'),
      ('Migration', r'^MN_'), ('Estates and rights', r'^Prov_|^Rights|^Privilege|^Concern'), ('Military', r'^Mil|^MP_'), ('Modifiers', r'^Modi'), ('Identity', r'^ID_|^S_ID')]
rc = {v: k for k, v in code.items()}
P, C = set(used_p), set(used_c)
dump('keys.json', [dict(key=k, code=rc.get(k, ''), scopes=[s for s, S in (('province', P), ('country', C)) if k in S],
                        group=next((g for g, r in GR if re.search(r, k)), 'Other'), label=k.replace('_', ' '),
                        **({'description': desc[k]} if k in desc else {})) for k in sorted(P | C)])

ind = [dict(id=int(a), name=(b.strip() or f'Industry {a}')) for a, b in re.findall(r'(?m)^Prod_AddProduceHelper(\d+)\s*=\s*\{\s*#?\s*([^\n]*)', rd('common/scripted_effects/SYS-Prod_Misc.txt'))]
static['groups']['industry'] = {str(i['id']): dict(name=i['name']) for i in ind}
dump('static.json', static)

# --- literals ----------------------------------------------------------------------------------------------------
lits = []; seen = Counter()
FILES = [f for p in ('events/POP_StartUp*', 'events/SYS-P*', 'events/SYS-T*', 'events/SYS-C*', 'common/scripted_effects/SYS-P*', 'common/scripted_effects/SYS-T*', 'common/scripted_effects/SYS-Land*',
                     'common/scripted_effects/SYS-Mig*', 'common/scripted_effects/SYS-Growth*', 'common/scripted_effects/SYS-Edu*', 'common/scripted_effects/SYS-Infra*') for f in sorted(glob.glob(f'{SRC}/{p}.txt'))]
for f in FILES:
    rel = os.path.relpath(f, SRC)
    if re.search(r'ProdSort|SYS-Pin|ProvUI|Politics|Plague|Privilege', rel) or os.path.getsize(f) > 3e6: continue
    text = open(f, encoding='latin-1').read(); depth = 0; name = ''
    keep = False
    for no, raw in enumerate(text.splitlines(), 1):
        l = raw.split('#')[0]
        if depth == 0 and (m := re.match(r'\s*([\w.\-]+)\s*=\s*\{', l)): name = m[1]
        if name == 'country_event' and (m := re.match(r'\s*id\s*=\s*([\w.]+)', l)): name = m[1]
        if depth > 0 and not re.match(r'\s*(id|title|desc|picture)\s*=', l):
            key = re.search(r'lhs\s*=\s*(\w+)', l)
            for o, m in enumerate(re.finditer(r'(?<![\w.\-])-?\d+(?:\.\d+)?(?![\w.])', l)):
                st = ' '.join(l.split()); sig = f'{rel}#{name}#{zlib.crc32(st.encode()):08x}#'; seen[sig] += 1
                lits.append(dict(id=f'{sig}{seen[sig] * 10 + o}', file=rel, line=no, **{'def': name}, stmt=st[:160], value=float(m[0]), **({'key': key[1]} if key else {}), used_by=1 + (zlib.crc32(name.encode()) % 9))); keep = True
        depth += l.count('{') - l.count('}')
    if keep:
        os.makedirs(os.path.join(OUT, 'src', os.path.dirname(rel)), exist_ok=True)
        open(os.path.join(OUT, 'src', rel), 'w', encoding='utf-8').write(text)
dump('literals.json', lits)
print(len(lits), 'literals')

# --- knobs, graphs, sources --------------------------------------------------------------------------------------
import random, subprocess
KN = os.path.join(HERE, '../../knobs')
for n in ('graphs', 'checks'):
    if os.path.exists(f'{KN}/{n}.json'): shutil.copy(f'{KN}/{n}.json', f'{OUT}/{n}.json')
repo = os.path.abspath(os.path.join(SRC, '../..'))
git = lambda *a: subprocess.run(['git', '-C', repo, *a], capture_output=True, text=True).stdout
F = '%(refname:short)%09%(objectname)%09%(committerdate:iso-strict)%09%(authorname)%09%(subject)'
def refs(ns, kind, name):
    out = []
    for l in git('for-each-ref', '--sort=-committerdate', '--format=' + F, ns).splitlines():
        r, sha, date, who, sub = l.split('\t', 4)
        b = r.split('/', 1)[1] if kind == 'remote_branch' and '/' in r else r
        if b in ('HEAD', r) and kind == 'remote_branch': continue
        out.append(dict(id=f'{kind}:{r}', kind=kind, label=b, repo=name, sha=sha, date=date, author=who, subject=sub, prepared=len(out) < 3, warnings=[]))
    return out
rem = refs('refs/remotes/origin', 'remote_branch', 'MEIOU-and-Taxes/MEIOUandTaxes'); locb = refs('refs/heads', 'local_branch', 'MEIOUandTaxes')
sims = []
for l in git('log', '-12', '-i', '--grep=^new sim', '--all', '--format=%H%x09%cI%x09%an%x09%s').splitlines():
    sha, date, who, sub = l.split('\t', 3)
    sims.append(dict(id='commit:' + sha, kind='commit', label=sha[:9], repo='MEIOU-and-Taxes/MEIOUandTaxes', sha=sha, base_sha=git('rev-parse', sha + '^').strip(), date=date, author=who, subject=sub, prepared=False, warnings=[],
                     url='https://github.com/MEIOU-and-Taxes/MEIOUandTaxes/commit/' + sha))
prs = [dict(r, id=f'pr:{301 - i}', kind='pr', label=f'#{301 - i}', base_sha=rem[-1]['sha'], prepared=False, url=f'https://github.com/MEIOU-and-Taxes/MEIOUandTaxes/pull/{301 - i}',
            pr=dict(number=301 - i, title=r['subject'], state='merged' if i % 3 == 2 else 'open', base='v3.0-dev', head=r['label'])) for i, r in enumerate(rem[1:12])]
dump('sources.json', dict(items=rem + locb + sims + prs))
if os.path.exists(f'{KN}/knobs.json'):
    shutil.copy(f'{KN}/knobs.json', f'{OUT}/knobs.json')
else:
    rnd = random.Random(7); pool = [l for l in lits if l.get('key') and l['value'] not in (0, 1, -1, 100, 2) and not l['key'].startswith('Tmp') and abs(l['value']) < 5000]
    by = defaultdict(list)
    for l in pool: by[l['def'] + '/' + l['key']].append(l)
    pick = sorted(by.items()); rnd.shuffle(pick); kn = []
    G = [('prod', 'Production', r'Prod'), ('trade', 'Trade and prices', r'TN'), ('pop', 'Population and classes', r'POP|Class|Growth|Edu'), ('tax', 'Tax and state', r'Tax|Admin|Public'), ('land', 'Land and climate', r'Land|Mig'), ('infra', 'Infrastructure', r'Infra')]
    for name, ls in pick[:150]:
        l = ls[0]; v = l['value']; g = next((a for a, _, r in G if re.search(r, l['file'] + l['key'])), 'prod'); e = min(23, int(rnd.paretovariate(0.9))) - 1; h = []; x = v
        for j in range(e):
            y = round(x * rnd.choice([.5, .8, .9, 1.1, 1.25, 1.5]), 3)
            h.append(dict(sha='%040x' % rnd.getrandbits(160), date=f'{2026 - j // 5}-{12 - (j * 2) % 12:02d}-{1 + (j * 7) % 27:02d}T12:00:00Z', author=rnd.choice(['Dev A', 'Dev B', 'Dev C']), **{'from': y, 'to': x})); x = y
        a = abs(v)
        kn.append(dict(id='k.' + name, label=l['key'].replace('_', ' ') + ' in ' + l['def'].split('_', 1)[-1].replace('_', ' '), group=g, description='', value=v, min=min(v * 4, 0) if v < 0 else 0 if a > 0.02 else 0, max=round(a * 4, 4) if v > 0 else 0,
                       step=0.001 if a < 1 else 0.01 if a < 20 else 1, log=a > 500, targets=[q['id'] for q in ls[:6]], impact=rnd.choice([1, 2, 2, 3, 3, 4, 5]), edits=e, history=h[::-1], affects=[l['key']], available=rnd.random() > .04))
    dump('knobs.json', dict(groups=[dict(id=a, label=b, description='') for a, b, _ in G], knobs=kn))
