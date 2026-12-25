#!/usr/bin/env python3
"""Model of MEIOU's industries as JSON: inputs, outputs, labour, skill, open conditions, upgrades, prices, profit.

    industries.py [--src DIR | --ref REF] [-o FILE]        the model, with unit economics at the start prices
    --state REF     add the state of a committed sim (its POP_Init files): prices, wages, and what every industry does
    --table         print a table instead of the JSON (best variant of each industry)

As a module: model(tree), state(world) (world = simcheck.World of any iteration), economics(ind, prices, wages, skill).

Reading of the script (SYS-Prod_Misc.txt, SYS-TN.txt, SYS-Prod.txt) after Mazutaki's industry editor
(share/meiou-ui-tools/tools/industry_model.py), rewritten for any source tree. Quantities are per 10 size:
  output  = SplyB x output modifiers x running size / 10
  input   = DmndB x running size / 10
  labour  = DmndB x min(3, 100 / skill) x size / 10
  land    = DmndB<property> x size
Numbers carry {file, line, pos} so that they can be matched to the literals of the source."""
import argparse, itertools, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pdxraw, srctree

F = {'def': 'common/scripted_effects/SYS-Prod_Misc.txt', 'can': 'common/scripted_triggers/SYS-TN.txt', 'prod': 'common/scripted_effects/SYS-Prod.txt',
     'ev': 'events/SYS-Prod.txt', 'start': 'common/scripted_effects/SYS-StartUp_Produce.txt', 'loc': 'localisation/SYS-Disp_Prod_l_english.yml'}
GOODS = {'1': 'Food', '2': 'Salt', '4': 'Fiber', '5': 'Fuel', '6': 'Raw Materials', '9': 'Exotics', '10': 'Timber', '21': 'Consumer Products', '22': 'Military Products',
         '23': 'Naval Products', '24': 'Industrial Products', '25': 'Luxury Products', '41': 'Knowledge', '51': 'Commerce Capacity'}
LABOUR = {'R': 'Rural', 'NM': 'Nomads', 'UL': 'Urban', 'NO': 'Nobles', 'BG': 'Burghers', 'CL': 'Clergy', 'LT': 'Literati'}
SLOTS = 16
SLOT_KEY = re.compile(r'Prod_S\$slot\$(SplyB|DmndB)(\w+)')
SIDE = {'out': 'out', 'in': 'in', 'labour': 'labour', 'prop': 'property'}


class Src:
    def __init__(self, tree, rel):
        self.rel, self.s = rel, tree.read(rel)
        self.nodes = pdxraw.parse(self.s)

    def at(self, pos):
        return {'file': self.rel, 'line': self.s.count('\n', 0, pos) + 1, 'pos': pos}

    def comment(self, n):
        m = re.search(r'#[#\s]*([^\n]*)', self.s[n.vs:self.s.find('\n', n.vs)])
        return m.group(1).strip() if m else ''


def walk(nodes):
    for n in nodes or ():
        yield n
        yield from walk(n.kids)


def args(n):
    return {c.key: c.val for c in n.kids or () if c.kids is None}


def number(t):
    try:
        return float(t)
    except (TypeError, ValueError):
        return None


def cond(nodes):
    """readable condition"""
    out = []
    for n in nodes or ():
        if n.kids is None:
            out.append(n.val if n.key == 'has_province_flag' else f'{n.key} {n.op} {n.val}' if n.op != '=' else f'{n.key} = {n.val}')
        elif n.key in ('check_key', 'is_key_equal'):
            a = args(n)
            out.append(f"{a.get('lhs')} {'>=' if n.key == 'check_key' else '='} {a.get('value', a.get('which'))}")
        elif n.key in ('OR', 'NOT'):
            t = ' or '.join(cond([c]) for c in n.kids)
            out.append(f'not ({t})' if n.key == 'NOT' else f'({t})' if len(n.kids) > 1 else t)
        else:
            out.append(cond(n.kids) if n.key == 'AND' else f'{n.key} ({cond(n.kids)})')
    return ' and '.join(out)


def body(src, kids):
    """statements: ('num', side, id, op, value, where) | ('note', text) | ('if', [(condition, statements)])"""
    out = []
    for n in kids:
        if n.key in ('if', 'else_if', 'else') and n.kids is not None:
            lim = n.child('limit')
            br = (cond(lim.kids) if lim is not None else 'otherwise', body(src, [c for c in n.kids if c.key != 'limit']))
            if n.key == 'if' or not out or out[-1][0] != 'if':
                out.append(('if', [br]))
            else:
                out[-1][1].append(br)
            continue
        lhs = n.child('lhs') if n.kids else None
        m = SLOT_KEY.fullmatch(lhs.val) if lhs is not None and lhs.val else None
        if m and n.key.endswith('_key'):
            v = n.child('value')
            side = 'out' if m[1] == 'SplyB' else 'in' if m[2].isdigit() else 'labour' if m[2] in LABOUR else 'prop'
            if v is not None and number(v.val) is not None:
                out.append(('num', side, m[2], n.key[:-4], number(v.val), src.at(v.vs)))
            else:
                w = n.child('which')
                out.append(('num', side, m[2], n.key[:-4], None, {'key': w.val if w is not None else None}))
        elif n.key == 'Prod_GrowingPeriod':
            b, a = n.child('Base'), args(n)
            out.append(('num', 'out', a['Good'], 'set', number(b.val), src.at(b.vs)))
            out.append(('note', f"{GOODS.get(a['Good'], a['Good'])}: times the growing season (0 to 1, best at {a.get('Min')} to {a.get('Max')} degrees, none below {a.get('TrueMin')} or above {a.get('TrueMax')})"))
        elif n.key == 'Prod_SoilFactor':
            out.append(('note', f"{GOODS.get(args(n).get('Good'), '')}: times the soil quality"))
        elif n.key not in ('set_province_flag', 'clr_province_flag'):
            out.append(('note', 'also runs ' + n.key))
    return out


def variants(st):
    """every combination of branches -> [(conditions, {out, in, labour, property}, notes)]"""
    chains = [s for s in st if s[0] == 'if']
    options = [c[1] + ([] if c[1][-1][0] == 'otherwise' else [('otherwise', [])]) for c in chains]
    res = []
    for pick in itertools.product(*options):
        v, notes, it, names = {'out': {}, 'in': {}, 'labour': {}, 'property': {}}, [], iter(pick), []
        for s in st:
            if s[0] != 'if':
                apply(v, notes, [s])
                continue
            name, sub = next(it)
            if len(options) == 1 or name != 'otherwise':
                names.append(name)
            for w in variants(sub)[:1] if any(x[0] == 'if' for x in sub) else [None]:
                apply(v, notes, [x for x in sub if x[0] != 'if'])
                if w is not None:
                    notes.append('further conditions inside this case are not listed')
        res.append({'when': ' and '.join(names) or None, **v, **({'notes': notes} if notes else {})})
    return res


def apply(v, notes, st):
    for s in st:
        if s[0] == 'note':
            if s[1] not in notes:
                notes.append(s[1])
            continue
        _k, side, g, op, x, where = s
        d = v[SIDE[side]]
        if x is None:                                        # factor from a key of the province, known only in a run
            d[g] = {'v': None, 'key': where['key']} if op == 'set' else {**d.get(g, {'v': 0}), 'times' if op == 'multiply' else op: where['key']}
            continue
        c = d.get(g, {}).get('v') or 0
        d[g] = {'v': round({'set': x, 'change': c + x, 'subtract': c - x, 'multiply': c * x, 'divide': c / x if x else 0}[op], 4), 'src': [where] if op == 'set' else d.get(g, {}).get('src', []) + [where]}


def loc_names(tree):
    out = {}
    if tree.exists(F['loc']):
        for m in re.finditer(r'(?m)^\s*([\w.]+):\d*\s*"(.*)"\s*$', tree.bytes(F['loc']).decode('utf-8-sig').replace('\r', '')):
            out[m[1]] = re.sub(r'§[A-Za-z!]', '', m[2]).strip()
    return out


def model(tree):
    S = {k: Src(tree, rel) for k, rel in F.items() if k != 'loc'}
    loc = loc_names(tree)
    top = {}
    for k in ('def', 'can'):
        for n in S[k].nodes:
            m = re.fullmatch(r'(Prod_AddProduceHelper|Prod_Can_)(\d+)', n.key)
            if m and n.kids is not None:
                top.setdefault(m[2], {})[k] = n
    skill, wages = {}, {}
    for n in walk(S['prod'].nodes):
        a = args(n) if n.kids else {}
        if n.key == 'Prod_DoSophSetMax' and a.get('id', '').isdigit():
            skill[a['id']] = {'types': [{'type': a[f'type{i}'], 'factor': number(a.get(f'factor{i}', 1))} for i in (1, 2, 3) if f'type{i}' in a], 'guild': a.get('guild') == 'yes', **S['prod'].at(n.ks)}
        elif n.key == 'Prod_DoLabor' and 'BaseWage' in a:
            wages[a['type']] = {'class': a['class'], 'base': number(a['BaseWage']), 'max': number(a['WageMax']), 'max_multi': number(a['WageMaxMulti']),
                                'src': {k: S['prod'].at(n.child(k).vs) for k in ('BaseWage', 'WageMax', 'WageMaxMulti')}}
    prices = {}
    for n in walk(S['start'].nodes):
        a = args(n) if n.key == 'set_key' and n.kids else {}
        m = re.fullmatch(r'TN_ProvPrc(\d+)', a.get('lhs', ''))
        if m and number(a.get('value')) is not None and m[1] not in prices:
            prices[m[1]] = {'v': number(a['value']), 'src': S['start'].at(n.child('value').vs)}
    ups = {}
    for ev in S['ev'].nodes:
        eid = ev.child('id').val if ev.kids and ev.child('id') is not None else None
        for o in [k for k in ev.kids if k.key == 'option'] if eid == 'POP_Prod.11' else [ev] if eid == 'POP_Prod.12' else []:
            who = 'player' if eid == 'POP_Prod.11' else 'ai'
            name = o.child('name').val if who == 'player' and o.child('name') is not None else None
            for x in walk(o.kids):
                a = args(x) if x.key == 'Public_ChangeProduce' and x.kids else {}
                if 'TargetID' in a and 'FromID' in a:
                    u = ups.setdefault((a['FromID'], a['TargetID']), {'from': a['FromID'], 'to': a['TargetID'], 'player': False, 'ai': False})
                    u[who] = True
                    if name:
                        u['option'] = loc.get(name, name)
    ind = {}
    for i in sorted(top, key=int):
        d, c = top[i].get('def'), top[i].get('can')
        note = S['def'].comment(d) if d is not None else S['can'].comment(c)
        name = loc.get('Disp_Prod0_' + i, '')
        if not name or '[' in name:
            name = re.split(r'\s+(?:is dead|-|not used)', note)[0].strip('" ') or f'Industry {i}'
        st = body(S['def'], d.kids) if d is not None else []
        vs = variants(st)
        ind[i] = {'id': int(i), 'name': name, 'used': i in skill and not re.search(r'dead|unused|not used|no longer', note, re.I), 'note': note,
                  'property': next(iter(vs[0]['property']), None), 'labour': sorted({l for v in vs for l in v['labour']}),
                  'dynamic': 'Land_CropOutput / Land_CropLabour of the province replace output and labour' if i == '1' else None,
                  'variants': vs, 'open_if': cond(c.kids) if c is not None else None, 'skill': skill.get(i),
                  'upgrades_from': [u['from'] for u in ups.values() if u['to'] == i], 'upgrades_to': [u['to'] for u in ups.values() if u['from'] == i],
                  'src': {k: S[k].at(n.ks) for k, n in top[i].items()}}
    m = {'ref': tree.name, 'sha': tree.sha(), 'per': '10 size', 'goods': GOODS, 'labour': LABOUR, 'start_prices': prices, 'wages': wages, 'industries': ind, 'upgrades': list(ups.values())}
    p, w = {g: x['v'] for g, x in prices.items()}, {l: 1 + x['base'] for l, x in wages.items()}
    for x in ind.values():
        for v in x['variants']:
            v['start'] = economics(v, p, w)
    return m


def economics(v, prices, wages, skill=100.0, output=1.0):
    """money per 10 size and year of one variant; wages = price per unit of labour (1 + base wage when supply = demand)"""
    q = lambda d: {g: x['v'] for g, x in d.items() if x['v']}
    lf = min(3.0, 100.0 / skill) if skill else 3.0
    out = {g: x * output * prices.get(g, 0) for g, x in q(v['out']).items()}
    inp = {g: x * prices.get(g, 0) for g, x in q(v['in']).items()}
    lab = {l: x * lf * wages.get(l, 0) for l, x in q(v['labour']).items()}
    sales, cost, wage = sum(out.values()), sum(inp.values()), sum(lab.values())
    r = {'sales': sales, 'inputs': cost, 'wages': wage, 'profit': sales - cost - wage, 'margin': (sales - cost - wage) / sales if sales else None}
    n = sum(x * lf for x in q(v['labour']).values())
    free = [g for d in (v['out'], v['in']) for g in q(d) if not prices.get(g)]
    if free:
        r['unpriced'] = free                                 # commerce capacity earns through trade, not through a price
    r['profit_per_labour'] = r['profit'] / n if n else None
    if out:
        g = max(out, key=out.get)
        r['main'] = g
        r['break_even_price'] = (cost + wage - (sales - out[g])) / (v['out'][g]['v'] * output)
        if lab and not all(x == 0 for x in lab.values()):
            r['break_even_skill'] = 100.0 * (wage / lf) / (sales - cost) if sales > cost else None
    return {k: round(x, 4) if isinstance(x, float) else x for k, x in r.items()}


FIELDS = {'Size': 'size', 'Income': 'income', 'IncomeProd': 'sales', 'IncomeGold': 'gold', 'Spend': 'spend', 'SpendL': 'wages', 'SpendProd': 'inputs', 'SpendTax': 'tax'}


def state(world, top=8):
    """what the industries do in one iteration, summed over all slots of all owned provinces"""
    import numpy as np
    v = world.valid
    col = lambda k: world.key(k)[v] / 1000
    ids = np.asarray(world.ids)[v]
    ind, goods, labour = {}, {}, {}
    for n in range(SLOTS):
        p = f'Prod_S{n}'
        kind, size = col(p).astype(int), col(p + 'Size')
        m = (kind > 0) & (size > 0)
        for i in np.unique(kind[m]):
            r = np.nonzero(m & (kind == i))[0]
            x = ind.setdefault(int(i), {'slots': 0, 'running': 0.0, 'skill': 0.0, **{f: 0.0 for f in FIELDS.values()}, 'out': {}, 'in': {}, 'labour': {}, '_p': {}})
            x['slots'] += len(r)
            for k, f in FIELDS.items():
                x[f] += col(p + k)[r].sum()
            x['running'] += col(p + 'SizeCur')[r].sum()
            x['skill'] += (size[r] * col(p + 'Soph')[r]).sum()
            for q, d, names in (('Sply', x['out'], GOODS), ('Dmnd', x['in'], GOODS), ('Dmnd', x['labour'], LABOUR)):
                for g in names:
                    t = col(f'{p}{q}{g}')[r].sum()
                    if t:
                        d[g] = d.get(g, 0.0) + t
            for pid, s in zip(ids[r].tolist(), size[r].tolist()):
                x['_p'][pid] = x['_p'].get(pid, 0) + s
    pop = col('Class_Total')
    for g in GOODS:
        pr, s, d = col('TN_ProvPrc' + g), col('TN_ProvSply' + g) + col('TN_ProvSubsistSply' + g), col('TN_ProvDmnd' + g)
        w = s + d
        goods[g] = {'price': (pr * w).sum() / w.sum() if w.sum() else 0.0, 'price_by_people': (pr * pop).sum() / pop.sum() if pop.sum() else 0.0, 'supply': s.sum(), 'demand': d.sum()}
    for l in LABOUR:
        t = sum(col(f'Prod_S{n}Dmnd{l}') for n in range(SLOTS))
        labour[l] = {'wage': (t * col('Class_P' + l)).sum() / t.sum() if t.sum() else 0.0, 'employed': t.sum(), 'fill': (t * col('Prod_Fill' + l)).sum() / t.sum() if t.sum() else 0.0}
    for x in ind.values():
        pr = x.pop('_p')
        x['provinces'] = len(pr)
        x['top'] = sorted(pr, key=lambda k: -pr[k])[:top]
        x['skill'] /= x['size']
        x['running'] = 100 * x['running'] / x['size']
        x['profit'] = x['income'] - x['spend']
        x['margin'] = x['profit'] / x['income'] if x['income'] else None
    r3 = lambda o: {k: r3(y) for k, y in o.items()} if isinstance(o, dict) else [r3(y) for y in o] if isinstance(o, list) else round(float(o), 3) if isinstance(o, (float, np.floating)) else o
    return r3({'industries': dict(sorted(ind.items())), 'goods': goods, 'labour': labour})


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    srctree.add_args(ap)
    ap.add_argument('-o')
    ap.add_argument('--state')
    ap.add_argument('--table', action='store_true')
    a = ap.parse_args()
    m = model(srctree.from_args(a))
    if a.state:
        import simcheck
        m['state'] = {'sim': a.state, **state(simcheck.popinit_world(a.state))}
        p, w = {g: x['price'] for g, x in m['state']['goods'].items()}, {l: x['wage'] for l, x in m['state']['labour'].items()}
        for i, x in m['industries'].items():
            sk = m['state']['industries'].get(int(i), {}).get('skill', 100)
            for v in x['variants']:
                v['now'] = economics(v, p, w, sk)
    if a.table:
        print(f"{'':28}{'sales':>8}{'inputs':>8}{'wages':>8}{'profit':>8}{'main':>12}{'even at':>9}" + ('   slots     size  skill  run%    sales   profit  margin' if a.state else ''))
        for i, x in m['industries'].items():
            if not x['used']:
                continue
            e = max((v['now' if a.state else 'start'] for v in x['variants']), key=lambda e: e['sales'])
            t = f"{i:>3} {x['name'][:23]:24}{e['sales']:8.2f}{e['inputs']:8.2f}{e['wages']:8.2f}{e['profit']:8.2f}{GOODS.get(e.get('main'), '-')[:11]:>12}{e.get('break_even_price', 0):9.2f}"
            s = m.get('state', {}).get('industries', {}).get(int(i))
            print(t + (f"{s['slots']:8}{s['size']:9.0f}{s['skill']:7.0f}{s['running']:6.0f}{s['sales']:9.0f}{s['profit']:9.0f}{(s['margin'] or 0):8.2f}" if s else ''))
        return
    t = json.dumps(m, ensure_ascii=False, indent=1 if a.o else None) + '\n'
    if a.o:
        with open(a.o, 'w', encoding='utf-8') as f:
            f.write(t)
        print(f"{len(m['industries'])} industries, {len(m['upgrades'])} upgrade paths -> {a.o}")
    else:
        sys.stdout.write(t)


if __name__ == '__main__':
    main()
