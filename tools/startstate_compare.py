"""Compare a built start state with a save made after "Play" (see docs/recon/B-start-state.md).

The save keeps the parsed history of every province and country (history = { ... }), so the parser can be checked
exactly even where on_startup or the setup events changed the live value afterwards.
"""
import collections, re, zipfile

TOK = re.compile(r'"[^"\n]*"|[{}]|=|[^\s{}="]+')


def parse_save(s):
    t = TOK.findall(s); n = len(t); i = 0
    root = cur = []; stack = []
    while i < n:
        k = t[i]; i += 1
        if k == '}':
            if stack: cur = stack.pop()
        elif k == '{':
            new = []; cur.append((None, new)); stack.append(cur); cur = new
        elif i < n and t[i] == '=':
            v = t[i + 1]; i += 2
            if v == '{': new = []; cur.append((k.strip('"'), new)); stack.append(cur); cur = new
            else: cur.append((k.strip('"'), v.strip('"')))
        else: cur.append((None, k.strip('"')))
    return root


def load_save(path):
    s = zipfile.ZipFile(path).read('gamestate').decode('cp1252', 'replace')
    ps = s.index('\nprovinces={\n'); cs = s.index('\ncountries={\n')
    pe = s.index('\n}\n', ps); ce = s.index('\n}\n', cs)
    P = {-int(k): v for k, v in parse_save(s[ps:pe + 2])[0][1] if k}
    C = collections.OrderedDict(parse_save(s[cs:ce + 2])[0][1])
    return P, C, parse_save(s[:ps]), parse_save(s[ce + 3:])


def g(b, k, d=None):
    for a, v in b:
        if a == k: return v
    return d


def vals(b):
    return [v for k, v in (b or []) if k is None]


def all_(b, k):
    return [v for a, v in (b or []) if a == k]


def fx(s):
    m = re.match(r'(-?)(\d*)(?:\.(\d*))?', s)
    v = int(m[2] or 0) * 1000 + int(((m[3] or '') + '000')[:3])
    return -v if m[1] else v


DATE = re.compile(r'(\d+)\.(\d+)\.(\d+)$')


def echo(hist, start, tail_after):
    """history of the save as applied entries; the run-time log (blocks dated start or later) is left out"""
    out = [(k, v) for k, v in hist if not (k and DATE.match(k))]
    for k, v in hist:
        m = k and DATE.match(k)
        if m and tuple(map(int, m.groups())) < start and isinstance(v, list): out += v
    return out


class Report:
    def __init__(self): self.rows, self.bad = [], []

    def check(self, name, pairs, note='', show=12):
        pairs = list(pairs); bad = [(i, a, b) for i, a, b in pairs if a != b]
        n = len(pairs)
        self.rows.append((name, n - len(bad), n, note)); self.bad.append((name, bad, show))
        return bad

    def text(self):
        o = ['%-46s %8s / %-8s %7s  %s' % ('attribute', 'match', 'checked', 'rate', 'note')]
        for n, m, t, note in self.rows:
            o.append('%-46s %8d / %-8d %6.2f%%  %s' % (n, m, t, 100 * m / t if t else 100, note))
        o.append('\nmismatches (id, built, save)')
        for n, bad, show in self.bad:
            if bad:
                o.append('%s: %d' % (n, len(bad)))
                o += ['   %s | %s | %s' % (i, str(a)[:160], str(b)[:160]) for i, a, b in bad[:show]]
        return '\n'.join(o)


def key_codes(src):
    out = {}
    for line in open(src + '/keys.txt', encoding='cp1252'):
        if ':' in line:
            a, b = line.split(':', 1); out[a.strip()] = b.strip()
    return out


def compare(S, src, save, report=None):
    P, C, H, T = load_save(save)
    R = Report(); M, PV, CV, D = S['map']['provinces'], S['provinces'], S['countries'], S['defs']
    start = tuple(S['start_date']); land = [i for i, q in M.items() if q['kind'] == 'land']
    code = key_codes(src)

    # ---------------------------------------------------------------- 1. parsed history, echoed by the save
    E = {i: echo(g(P[i], 'history', []), start, start) for i in PV if i in P}

    def last(e, k): v = all_(e, k); return v[-1] if v else None

    def num(e, k): v = last(e, k); return fx(v) if v else 0
    def tag(e, k):
        v = last(e, k)
        return g(v, 'tag') if isinstance(v, list) else v
    ids = sorted(E)
    for k in ('owner', 'controller', 'culture', 'religion', 'trade_goods'):
        R.check('hist prov ' + k, ((i, PV[i][k], None if tag(E[i], k) == '---' else tag(E[i], k)) for i in ids if k != 'controller' or tag(E[i], k)))
    for k in ('base_tax', 'base_production', 'base_manpower', 'native_size', 'unrest'):
        R.check('hist prov ' + k, ((i, PV[i].get(k, 0), num(E[i], k)) for i in ids))
    R.check('hist prov hre', ((i, PV[i]['hre'], last(E[i], 'hre') == 'yes') for i in ids))

    def cores(e):
        c = []
        for k, v in e:
            if k == 'add_core' and v not in c: c.append(v)
            if k == 'add_territorial_core' and v not in c: c.append(v)
            if k == 'remove_core' and v in c: c.remove(v)
        return c
    R.check('hist prov cores (ordered)', ((i, PV[i]['cores'], cores(E[i])) for i in ids))
    R.check('hist prov flags (ordered)', ((i, PV[i]['flags'], list(dict.fromkeys(v for k, v in E[i] if k == 'set_province_flag'))) for i in ids))
    R.check('hist prov buildings', ((i, sorted(PV[i]['buildings']), sorted({k for k, v in E[i] if k in D['buildings']})) for i in ids))

    # ---------------------------------------------------------------- 2. live province state
    def var(i, k): v = g(g(P.get(i, []), 'variables', []), code.get(k)); return fx(v) if v else None
    R.check('live owner', ((i, PV[i]['owner'], g(P[i], 'owner')) for i in ids))
    R.check('live controller', ((i, PV[i]['controller'], g(P[i], 'controller')) for i in ids))
    R.check('live culture', ((i, PV[i]['culture'], g(P[i], 'culture')) for i in ids))
    R.check('live original_culture', ((i, PV[i]['culture'], g(P[i], 'original_culture')) for i in ids))
    R.check('live religion', ((i, PV[i]['religion'], g(P[i], 'religion')) for i in ids))
    R.check('live original_religion', ((i, PV[i]['religion'], g(P[i], 'original_religion')) for i in ids))
    R.check('live capital name', ((i, PV[i].get('rename_capital') or PV[i]['capital'], g(P[i], 'capital')) for i in ids if PV[i]['capital']))
    R.check('live cores (set)', ((i, sorted(PV[i]['cores']), sorted(vals(g(P[i], 'cores')))) for i in ids))
    R.check('live cores (order)', ((i, PV[i]['cores'], vals(g(P[i], 'cores'))) for i in ids if len(PV[i]['cores']) > 1))
    R.check('live hre', ((i, PV[i]['hre'], g(P[i], 'hre') == 'yes') for i in ids))
    R.check('live is_city', ((i, PV[i]['is_city'], g(P[i], 'is_city') == 'yes') for i in ids))
    R.check('live original_tax = sum of start dev', ((i, sum(PV[i][k] for k in ('base_tax', 'base_production', 'base_manpower')),
                                                  fx(g(P[i], 'original_tax', '0'))) for i in ids if M[i]['kind'] == 'land'))
    R.check('live buildings', ((i, sorted(PV[i]['buildings']), sorted(k for k, _ in g(P[i], 'buildings', []))) for i in ids))
    R.check('live flags kept', ((i, [], [f for f in PV[i]['flags'] if g(g(P[i], 'flags', []), f) is None]) for i in ids if PV[i]['flags']))
    R.check('live modifiers kept', ((i, [], [m['name'] for m in PV[i]['modifiers'] if m['name'] not in
                                    [g(x, 'modifier') for x in all_(P[i], 'modifier')]]) for i in ids if PV[i]['modifiers']))
    names = {m['name'] for i in ids for m in PV[i]['modifiers']}
    onlive = {g(x, 'modifier') for i in ids for x in all_(P[i], 'modifier')}
    R.check('live modifiers, no script removes them', ((i, [], [m['name'] for m in PV[i]['modifiers'] if m['name'] in onlive and m['name'] not in
                                                    [g(x, 'modifier') for x in all_(P[i], 'modifier')]]) for i in ids if PV[i]['modifiers']),
            'removed everywhere: ' + ' '.join(sorted(names - onlive)))
    for k in sorted({k for i in ids for k in PV[i]['vars']}):
        R.check('variable ' + k, ((i, PV[i]['vars'][k], var(i, k)) for i in ids if k in PV[i]['vars']), show=0)
    for n, k in enumerate(D['institutions']):
        if D['institution_history'].get(k):
            R.check('institution %s = 100' % k, ((i, k in PV[i]['institutions'], vals(g(P[i], 'institutions'))[n] == '100.000') for i in land), 'after the script Inst_Init')
    R.check('live unrest', ((i, PV[i].get('unrest', 0), fx(g(P[i], 'unrest', '0'))) for i in ids))
    R.check('live trade node', ((i, M[i]['trade_node'], g(P[i], 'trade')) for i in M if i in P))
    ks = ['Coord_SeaX', 'Coord_SeaY']
    R.check('sea_zone (Coord_Sea of the sea = of the port)', ((i, tuple(var(M[i]['sea_zone'], k) for k in ks), tuple(var(i, k) for k in ks))
                                                             for i in land if M[i]['has_port'] and var(i, ks[0]) is not None))
    R.check('has_port (Coord_SeaX set and not 0)', ((i, M[i]['has_port'], bool(var(i, ks[0]))) for i in land))

    # ---------------------------------------------------------------- 3. countries
    tags = [t for t in CV if t in C]
    R.check('country list and order', [('order', [t for t in CV], [t for t in C][:len(CV)])], 'dynamic tags follow at the end')
    EC = {t: echo(g(C[t], 'history', []), start, start) for t in tags}
    for k, kk in (('government', 'government'), ('primary_culture', 'primary_culture'), ('religion', 'religion'), ('tech_group', 'technology_group')):
        R.check('hist country ' + kk, ((t, CV[t][k], last(EC[t], kk)) for t in tags))
    ref = lambda t: [x for x in vals(g(g(g(C[t], 'government', []), 'reform_stack', []), 'reforms')) if x]
    R.check('reform stack (countries that do not exist)', ((t, sorted(x for x in CV[t]['reform_stack'] if x), sorted(ref(t))) for t in tags if not CV[t]['exists']))
    ideas = lambda t: [tuple(x) for x in g(C[t], 'active_idea_groups')]
    R.check('idea groups and counts (existing countries)', ((t, [(a, str(b)) for a, b in CV[t]['ideas']], ideas(t)) for t in tags if CV[t]['exists']))
    R.check('national idea group (existing countries)', ((t, CV[t]['ideas'][0][0], ideas(t)[0][0]) for t in tags if CV[t]['exists']))
    for k in ('legitimacy', 'republican_tradition', 'horde_unity', 'devotion', 'prestige', 'treasury', 'corruption'):
        R.check(k + ' (countries that do not exist)', ((t, CV[t]['scalars'][k], fx(g(C[t], k, '0'))) for t in tags if not CV[t]['exists'] and CV[t]['government']))
    R.check('stability (+1 from Play)', ((t, min(3000, CV[t]['scalars']['stability'] + 1000), fx(g(C[t], 'stability'))) for t in tags if CV[t]['exists']))
    R.check('live government', ((t, CV[t]['government'], g(g(C[t], 'government', []), 'government')) for t in tags))
    R.check('live primary culture', ((t, CV[t]['primary_culture'], g(C[t], 'primary_culture')) for t in tags))
    R.check('live accepted cultures', ((t, CV[t]['accepted_cultures'], all_(C[t], 'accepted_culture')) for t in tags))
    R.check('live religion', ((t, CV[t]['religion'], g(C[t], 'religion')) for t in tags))
    R.check('live tech group', ((t, CV[t]['tech_group'], g(C[t], 'technology_group')) for t in tags))
    R.check('live capital', ((t, str(CV[t]['capital'] or 0), g(C[t], 'capital')) for t in tags))
    R.check('live original_capital', ((t, str(CV[t]['capital'] or 0), g(C[t], 'original_capital', '0')) for t in tags))
    R.check('live tech level', ((t, [CV[t][k] for k in ('adm_tech', 'dip_tech', 'mil_tech')], [int(v) for k, v in g(C[t], 'technology')]) for t in tags))
    R.check('exists', ((t, CV[t]['exists'], bool(g(C[t], 'owned_provinces'))) for t in tags))
    R.check('owned provinces', ((t, [str(i) for i in CV[t]['owned']], vals(g(C[t], 'owned_provinces'))) for t in tags if CV[t]['exists']))
    R.check('mercantilism', ((t, CV[t]['mercantilism'], fx(g(C[t], 'mercantilism'))) for t in tags if CV[t]['mercantilism'] is not None))
    R.check('flags kept', ((t, [], [f for f in CV[t]['flags'] if g(g(C[t], 'flags', []), f) is None]) for t in tags if CV[t]['flags']))
    R.check('modifiers kept', ((t, [], [m['name'] for m in CV[t]['modifiers'] if m['name'] not in
                               [g(x, 'modifier') for x in all_(C[t], 'modifier')]]) for t in tags if CV[t]['modifiers']))
    R.check('overlord', ((t, CV[t]['overlord'], g(C[t], 'overlord')) for t in tags))
    R.check('at war', ((t, CV[t]['at_war'], g(C[t], 'is_at_war') == 'yes') for t in tags))
    R.check('allies', ((t, sorted(CV[t]['allies']), sorted(vals(g(C[t], 'allies')))) for t in tags))
    R.check('subjects (order)', ((t, CV[t]['subjects'], vals(g(C[t], 'subjects'))) for t in tags if CV[t]['subjects']))
    dep = {g(v, 'second'): g(v, 'subject_type') for v in all_(g(T, 'diplomacy'), 'dependency')}
    R.check('subject type', ((t, CV[t]['subject_type'], dep.get(t)) for t in tags))
    R.check('emperor', [('hre', S['relations']['emperor'], g(g(H, 'empire'), 'emperor')),
                        ('china', S['relations']['celestial_emperor'], g(g(H, 'celestial_empire'), 'emperor'))])

    # ---------------------------------------------------------------- 4. adjacency seen through the save
    own = {i: g(P[i], 'owner') for i in P}

    def neigh(t, straits):
        s = set()
        for i in vals(g(C[t], 'owned_provinces')):
            q = M[int(i)]
            for j in q['neighbors'] + (q['straits'] if straits else []):
                o = own.get(j)
                if o and o != t: s.add(o)
        return sorted(s)
    ex = [t for t in tags if g(C[t], 'owned_provinces')]
    R.check('neighbours (borders only)', ((t, neigh(t, False), sorted(vals(g(C[t], 'neighbours')))) for t in ex))
    R.check('neighbours (borders + straits)', ((t, neigh(t, True), sorted(vals(g(C[t], 'neighbours')))) for t in ex))

    def border(t):
        return [i for i in vals(g(C[t], 'owned_provinces')) if any(own.get(j) != t and M[j]['kind'] == 'land' or M[j]['kind'] == 'land' and own.get(j) is None
                                                                  for j in M[int(i)]['neighbors'] + M[int(i)]['straits'])]
    R.check('ports per country (num_of_total_ports)', ((t, sum(M[int(i)]['has_port'] for i in vals(g(C[t], 'owned_provinces'))),
                                                       int(g(C[t], 'num_of_total_ports', '0'))) for t in ex))
    txt = R.text()
    if report: open(report, 'w').write(txt + '\n')
    print(txt)
    return R
