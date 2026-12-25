#!/usr/bin/env python3
"""Turns MEIOU's sim grapher (all_graphs.py + graph_pages.csv) into a declarative catalogue, knobs/graphs.json.

    graphs.py [--src DIR | --ref REF] [-o knobs/graphs.json]

Every graph function is run once with symbols instead of logged numbers and a recording plot object, so the catalogue
holds exactly what the function draws: names, colours, line styles and one expression per line. The run executes the
Python file of the given tree (matplotlib and numpy of that file are replaced or shared). Texts that explain a graph
(HELP) and our own graphs (EXTRA) live here.

Expressions (JSON lists): ["log", name] value of this iteration, ["prev", name] of the one before, ["num", v],
["+"|"-"|"*"|"/", a, b]. "expr" is the same as text."""
import argparse, csv, io, json, os, re, sys, types

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simlog, srctree

DIR = 'Tools for Modding/Simming graphs/'
CYCLE = ['#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd', '#8c564b', '#e377c2', '#7f7f7f', '#bcbd22', '#17becf']
NAMED = dict(zip(['tab:blue', 'tab:orange', 'tab:green', 'tab:red', 'tab:purple', 'tab:brown', 'tab:pink', 'tab:gray', 'tab:olive', 'tab:cyan'], CYCLE),
             rosybrown='#bc8f8f', teal='#008080')


# ---------------------------------------------------------------------------------------------- symbolic run
class Sym:
    __slots__ = ('e',)

    def __init__(self, e):
        self.e = e

    def _bin(op):
        def f(self, o):
            return Sym([op, self.e, sym(o)])
        return f

    def _rbin(op):
        def f(self, o):
            return Sym([op, sym(o), self.e])
        return f
    __add__, __sub__, __mul__, __truediv__ = _bin('+'), _bin('-'), _bin('*'), _bin('/')
    __radd__, __rsub__, __rmul__, __rtruediv__ = _rbin('+'), _rbin('-'), _rbin('*'), _rbin('/')


def sym(o):
    return o.e if isinstance(o, Sym) else ['num', float(o)]


N = 3                                                        # iterations in the symbolic log


def symbols(name):
    a = np.empty(N, object)
    a[:] = [Sym([('old', 'prev', 'log')[i], name]) for i in range(N)]
    return a


class Axes:
    """records what a graph function draws"""
    def __init__(self):
        self.lines, self.log, self.percent, self.n = [], False, False, 0
        self.yaxis = self

    def plot(self, x, y, color=None, label=None, linestyle='-', **kw):
        assert len(list(x)) == len(list(y)), f'{label}: x and y differ in length'
        if color is None:
            color = CYCLE[self.n % len(CYCLE)]
            self.n += 1
        self.lines.append((label, NAMED.get(color, color), {'-': 'solid', '--': 'dashed'}[linestyle], list(y)[-1].e))

    def set_yscale(self, s):
        self.log = s == 'log'

    def set_major_formatter(self, f):
        self.percent = True


def load_functions(tree):
    src = tree.bytes(DIR + 'all_graphs.py').decode('utf-8')
    tick = types.ModuleType('matplotlib.ticker')
    tick.FuncFormatter = lambda f: f
    saved = {k: sys.modules.get(k) for k in ('matplotlib', 'matplotlib.ticker')}
    sys.modules['matplotlib'], sys.modules['matplotlib.ticker'] = types.ModuleType('matplotlib'), tick
    try:
        ns = {'__name__': 'all_graphs'}
        exec(compile(src, 'all_graphs.py', 'exec'), ns)
    finally:
        for k, v in saved.items():
            if v is None:
                del sys.modules[k]
            else:
                sys.modules[k] = v
    return {k[5:].replace('_', ' '): v for k, v in ns.items() if k.startswith('graph') and callable(v)}, ns


def etext(e, top=True):
    k = e[0]
    if k == 'log':
        return '{' + e[1] + '}'
    if k == 'prev':
        return 'prev{' + e[1] + '}'
    if k == 'num':
        return f'{e[1]:g}'
    s = f'{etext(e[1], False)} {k} {etext(e[2], False)}'
    return s if top else f'({s})'


def refs(e):
    return [e[1]] if e[0] in ('log', 'prev') else [] if e[0] == 'num' else [x for a in e[1:] for x in refs(a)]


# ---------------------------------------------------------------------------------------------- names and colours
GOODS = [('food', 'Food', '#1f77b4'), ('salt', 'Salt', '#ff7f0e'), ('fiber', 'Fiber', '#2ca02c'), ('fuel', 'Fuel', '#d62728'), ('raw', 'Raw', '#9467bd'),
         ('exotics', 'Exotics', '#8c564b'), ('timber', 'Timber', '#3f6b2a'), ('consumer', 'Consumer', '#e377c2'), ('military', 'Military', '#7f7f7f'),
         ('naval', 'Naval', '#bcbd22'), ('industrial', 'Industrial', '#17becf'), ('luxury', 'Luxury', '#bc8f8f'), ('knowledge', 'Knowledge', '#008080')]
LOGGOOD = dict(food='Food', salt='Salt', fiber='Fiber', fuel='Fuel', raw='Raw Material', exotics='Exotics', timber='Timber', consumer='Consumer Product',
               military='Military Product', naval='Naval Product', industrial='Industrial Product', luxury='Luxury Product', knowledge='Knowledge')
CLASSES = [('peasant', 'Peasants', '#2ca02c'), ('nomad', 'Nomads', '#bcbd22'), ('resident', 'Residents', '#1f77b4'), ('noble', 'Nobles', '#d62728'),
           ('burgher', 'Burghers', '#9467bd'), ('clergy', 'Clergy', '#ff7f0e'), ('literati', 'Literati', '#17becf'), ('state', 'State', '#7f7f7f')]
REGIONS = [('europe', 'Europe', '#1f77b4', 'Europe'), ('me', 'Middle East', '#ff7f0e', 'ME'), ('africa', 'Africa', '#2ca02c', 'Africa'), ('india', 'India', '#d62728', 'India'),
           ('sea', 'Southeast Asia', '#9467bd', 'SEA'), ('asia', 'Asia + Japan', '#8c564b', 'Asia'), ('ca', 'Central Asia', '#e377c2', 'CA'),
           ('sa', 'South America', '#7f7f7f', 'SA'), ('na', 'North America', '#bcbd22', 'NA')]
CITIES = [(c.lower(), c, CYCLE[i]) for i, c in enumerate(['Paris', 'Moscow', 'Cairo', 'Gao', 'Mogadishu', 'Delhi', 'Malacca', 'Nanking', 'Mexico', 'Cuzco'])]
PALETTE = {x[0]: x[2] for x in GOODS + CLASSES + REGIONS + CITIES}
ALIAS = {'exotic': 'exotics', 'rural': 'peasant', 'urban': 'resident', 'goa': 'gao', 'cusco': 'cuzco'}


def entity(label):
    w = re.sub(r' (Wealth p\.c\.|Total|Direct|Size|Output)$', '', label)
    for k in (w.lower(), w.lower().rstrip('s'), {x[1]: x[0] for x in REGIONS}.get(w, '')):
        k = ALIAS.get(k, k)
        if k in PALETTE:
            return k
    return None


# ---------------------------------------------------------------------------------------------- texts
MONEY, QTY, PRICE = '¤ x100', 'units x100', '¤ per unit'
H = {}


def h(ids, unit, what, look, group=None):
    for i in ids.split(', '):
        H[i] = (unit, what, look, group)


G_PRICE, G_GOODS, G_LABOUR, G_MONEY, G_POP, G_STATE, G_NEEDS = 'Prices', 'Goods balance', 'Labour', 'Income and wealth', 'Population', 'State and property', 'Needs'
h('Prices, Prices Log', PRICE, 'World price of every good: the mean of all province prices, weighted by population.',
  'The first graph to look at. Lines should run flat from about iteration 150 on. A line that keeps climbing means demand outgrows supply (the price is held between 1 and 80 per province); all lines climbing together means money is created faster than goods.', G_PRICE)
h('Non High Price', PRICE, 'World prices without the expensive or odd goods (timber, exotics, luxury, knowledge).', 'Same reading as Prices, with a scale that shows the cheap goods.', G_PRICE)
for c in ('Moscow', 'Mogadishu', 'Mexico', 'Malacca', 'Paris', 'Cuzco', 'Delhi', 'Nanking', 'Cairo'):
    h(f'Price {c}', PRICE, f'Prices in the province {c}.', 'Shows whether a far corner of the world settles. Isolated markets (Mexico, Cuzco) react much more strongly than the world mean and may sit at the limits of 1 or 80.', G_PRICE)
h('Price Goa', PRICE, 'Prices in the province Gao (West Africa). MEIOU labels the graph "Goa"; the province is Gao.', 'As for the other places.', G_PRICE)
for g, n in (('Food', 'food'), ('Salt', 'salt'), ('Raw', 'raw materials'), ('Fiber', 'fibre'), ('Fuel', 'fuel'), ('Timber', 'timber'), ('Exotics', 'exotics')):
    h(f'Price {g}', PRICE, f'The price of {n} in ten places of the world.', 'Trade should keep neighbours close to each other. One line leaving the bundle points at a local shortage or a broken trade link.', G_PRICE)
h('Price Naval', PRICE, 'Meant as the price of naval supplies in ten places, but the script logs good 24 (industrial goods) under this name. The world price of naval supplies on "Prices" is good 23 and correct.', 'Read it as industrial goods.', G_PRICE)
h('Production', QTY, 'What is produced of every good: market supply, subsistence supply and the goods classes take directly from their own land.', 'Should follow population and settle. A good that shrinks towards 0 has lost its industries (price or profit too low).', G_GOODS)
h('Non High Prod', QTY, 'Production without food, so the smaller goods are readable.', 'As Production.', G_GOODS)
h('Non High Demand', QTY, 'Market demand without food.', 'Demand follows income: if it keeps rising, wealth has not settled.', G_GOODS)
h('Prod Diff, Prod Diff Foodless', QTY, 'Production minus demand per good; direct purchases are added on both sides and cancel out.', 'Near 0 in balance. Below 0 the good is short and its price rises, above 0 it piles up and gets cheaper. In the committed sims of December 2026 fibre (+3 to +10) and consumer goods (+1 to +4) are over, food (-2 to -9) and fuel (-2 to -6) under.', G_GOODS)
h('Food', QTY, 'World food: market production and demand, plus what peasants, nomads, nobles and clergy take directly from their land.', 'Production and market demand should meet. About half of all food never reaches the market (direct buy about 340-350).', G_GOODS)
h('Salt, Fiber, Fuel', QTY, 'World production, market demand and direct purchases of the good.', 'Production and market demand should meet and run flat.', G_GOODS)
h('Raw', QTY, 'World production and demand of raw materials.', 'The two lines should meet and run flat.', G_GOODS)
h('Food Diff', QTY, 'Food supply minus demand per part of the world.', 'Regions trade food, so small gaps are normal. In the December sims South America sits in surplus (+3 to +4), East Asia is short (-3 to -8). A growing gap is a region that starves or floods the market.', G_GOODS)
h('Fiber Diff', QTY, 'Fibre supply minus demand per part of the world (MEIOU leaves North America out).', 'East Asia exports (+24 to +30), Europe and the Middle East import.', G_GOODS)
for r, n in (('Europe', 'Europe'), ('MENA', 'the Middle East and North Africa'), ('Africa', 'Africa'), ('Asia', 'East Asia with Japan'), ('SEA', 'Southeast Asia'), ('NA', 'North America'), ('SA', 'South America'), ('India', 'India'), ('Central Asia', 'Central and North Asia')):
    h(f'Food {r}', QTY, f'Food in {n}: market production, market demand and direct purchases.', 'Production and market demand should run close together and flat.', G_GOODS)
h('Trade Balance', MONEY, 'Trade income of all sectors (sector trade times commerce capacity).', 'Settles with prices. 225 to 310 in healthy committed sims.', G_MONEY)
h('Leak Test', MONEY, 'Does money appear or vanish? Prod: all production and property income minus all production, property, manpower and infrastructure spending. Tax: tax income minus tax spending. Infra: class infrastructure spending minus what the infrastructure pool received. Expected Wealth Change: money the script creates (mining, trade value, state wages) minus the net tax the state takes. Expected Income Spend: income minus spending of all classes.',
  'Infra must be exactly 0. Tax (33 to 49 in the committed sims) and Prod (-35 to 200) are never 0, because the tests do not know every flow, but they must be flat: a drift is a new leak. Expected Wealth Change is the best alarm of the whole set: healthy sims end between -23 and +8, the ones that had to be redone at +109, +115 and +407. While it stays above 0 the world keeps getting richer and prices rise.', G_MONEY)
h('Wealth', MONEY, 'Savings of all classes, and the money in the infrastructure pools.', 'Should level off. The sim holds the classes near a fixed start wealth for the first 80 iterations, so judge it after that. 46,000 to 62,000 in healthy committed sims, 80,000 and more in the inflated ones.', G_MONEY)
h('Wealth Change', MONEY, 'The parts of the money the script adds to or takes from the classes. State income and special taxes count as minus.', 'The plus lines and the minus lines should cancel out over time. Infra (state infrastructure spending) is only 2 to 4; the inflated sims of 2026-10-09/10 showed 210.', G_MONEY)
h('Wealth per All, Wealth per Lower, Wealth per Elite', '¤ per 1000 people', 'Savings per 1000 people of each class.', 'Compare with the start assumption in constants.txt (INIT_WEALTH_PER_CAPITA x 1.15: peasants 4.6, nomads 3.5, residents 18, nobles 276, clergy 184, burghers 575). Flat lines near it mean the start values fit. Peasants end a little above it, nobles below (165 to 255), burghers far above (1,100 to 3,700).', G_MONEY)
h('Class Wealth, Non High Other', MONEY, 'Savings of each class.', 'All lines should level off at a similar iteration. One class pulling away has income it cannot spend.', G_MONEY)
h('Class Income', MONEY, 'Yearly income of each class.', 'Flat after the first 100 iterations.', G_MONEY)
h('Class Spend', MONEY, 'Yearly spending of each class.', 'Follows income with a delay.', G_MONEY)
h('Class Balance', MONEY, 'Income minus spending of each class.', 'Near 0 in balance. A class that stays above 0 hoards money, one below 0 lives off its savings.', G_MONEY)
h('Class Balance Prop', MONEY, 'Property income minus what the class spends on property.', 'Positive for every class: property pays more than its upkeep. A class near 0 has no reason to build.', G_MONEY)
for i, n in (('SF', 'peasants'), ('NM', 'nomads'), ('RE', 'residents'), ('NO', 'nobles'), ('CL', 'clergy'), ('BG', 'burghers')):
    h(f'{i} Income', MONEY, f'Where the income of the {n} comes from.', 'Shares should settle early; a share that keeps moving shows which system drives a class up or down.', G_MONEY)
for i, n in (('SF', 'peasants'), ('NO', 'nobles'), ('CL', 'clergy'), ('BG', 'burghers')):
    h(f'{i} Spend', MONEY, f'What the {n} spend their money on.', 'Prod is consumption and should stay the largest part.', G_MONEY)
h('Labor Balance', MONEY, 'What each class would pay for labour minus what labour cost. (MEIOU labels the last line "State"; it is the literati labour.)', 'Above 0 workers are short and wages rise, below 0 there are more workers than jobs. Always clearly above 0 for rural labour.', G_LABOUR)
h('Labor Funding', MONEY, 'Money offered for each kind of labour.', 'Flat once prices are flat.', G_LABOUR)
h('Labor Cost', MONEY, 'Money actually paid for each kind of labour.', 'Follows wages times employed people.', G_LABOUR)
h('Labor Money', MONEY, 'Money each class has available to hire labour.', 'Follows class wealth.', G_LABOUR)
h('Wages, Labor Wages', '¤ per unit of labour', 'World mean wage of each kind of labour, weighted by class size.', 'Flat and in the order rural < urban < burgher. Rural 5.7 to 6.3, urban 9 to 12, burgher 12 to 17 in the committed sims.', G_LABOUR)
h('Infra', MONEY, 'Money in the infrastructure pools of all provinces.', 'At iterations 5, 10, 20, 30, 40, 60, 80, 100 and every 50 after that the sim resets it to 6 times the yearly infrastructure spending + 100, which shows as steps. The steps should get smaller.', G_STATE)
h('Infra Class', MONEY, 'What each class pays into infrastructure.', 'Flat. Nomads pay nothing.', G_STATE)
h('Property', 'levels x100', 'Total size of all property by kind; rural and urban are the sums.', 'Grows at the start and must level off. Endless growth means property always pays.', G_STATE)
h('BU Tax', MONEY, 'State taxes: direct, indirect, elite obligations and property income; tax farming and corruption are the losses (minus). "Revenue" is counted twice in the script: the real figure is half of it.', 'State income should be flat; watch the share lost to corruption.', G_STATE)
h('BU Tax All', MONEY, 'Every single state tax.', 'Which tax carries the state. Land tax and feudal rents lead.', G_STATE)
h('Commerce Size', 'levels', 'Commercial property in six trade cities.', 'Genoa leads, then Lübeck and Venice (Lübeck is logged but not drawn by MEIOU). They grow slowly; a city going to 0 has lost its trade.', G_STATE)
h('Commerce Output', 'units', 'Commerce capacity produced in six trade cities.', 'As Commerce Size.', G_STATE)
h('Total World', 'thousand people', 'World population.', 'Population does not grow during the sim (growth runs once, at Finalise), so this is a flat line at about 388 million.', G_POP)
h('Total Pop Peasant, Total Pop Nomad, Total Pop Urban, Total Pop Elite, Total Pop Burgher, Total Pop All', 'thousand people', 'Number of people per class.', 'Flat, except the burghers: from iteration 15 on they are promoted and demoted every iteration, following commerce.', G_POP)
h('Growth Rates All, Growth Rates Rural, Growth Rates Urban, Growth Rates Elite, Growth Rates BG', '% per iteration', 'Change of each class since the last iteration.', 'Close to 0 during the sim, except for the burghers, who move from iteration 15 on. More useful in observer games.', G_POP)
h('Urbanization', '%', 'Residents divided by peasants and nomads.', 'Flat at about 7 %.', G_POP)
h('Fulfill Food', '% of need', 'How much of their food need each class gets, in total and from its own land (direct).', 'Peasants about 140, residents 224 to 259 in the committed sims. Peasants near 100 or below means hunger.', G_NEEDS)
h('Fulfill Life', '% of need', 'How much of their basic needs each class gets, in total and from its own land (direct).', 'Peasants 87 to 98, residents 160 to 207 in the committed sims. Nomads fell from about 100 to 45 on 2026-12-20. The birth rate does not use this figure but <class>_FillLifeC (neutral at 0.825), see the checks.', G_NEEDS)
h('Fulfill Comfort', '% of need', 'How much of their comfort need each class gets.', 'Peasants about 18, residents 77 to 118, elites far above 100.', G_NEEDS)
h('Fulfill Luxury', '% of need', 'How much of their luxury need each class gets.', 'Peasants 1.5 to 2, residents 15 to 48.', G_NEEDS)


def L(n):
    return Sym(['log', n])


def P(n):
    return Sym(['prev', n])


def _total(names):
    a = L(names[0])
    for n in names[1:]:
        a = a + L(n)
    return a


def extra():
    """our own graphs: (id, title, unit, what, look, group, [(label, expression)])"""
    good = [(l, k) for k, l, _c in GOODS]
    p, d = (lambda k: L(LOGGOOD[k] + ' Production')), (lambda k: L(LOGGOOD[k] + ' Demand'))
    return [
        ('lab_supply_demand', 'Supply / Demand', 'ratio', 'Market production divided by market demand, per good.', '1 is balance. Unlike Prod Diff it compares small and large goods on one scale. Most goods end between 0.9 and 1.2; naval supplies wander between 0.75 and 2.', G_GOODS,
         [(l, p(k) / d(k)) for l, k in good]),
        ('lab_price_step', 'Price change per iteration', '% per iteration', 'Change of every world price since the last iteration.', 'Has the sim settled? After iteration 200 every line should be close to 0.', G_PRICE,
         [(l, L(f'Global {LOGGOOD[k]} Price') / P(f'Global {LOGGOOD[k]} Price') - 1) for l, k in good]),
        ('lab_food_ratio', 'Food supply / demand by region', 'ratio', 'Food production divided by market demand in each part of the world.', '1 is balance; below 0.9 the region depends on imports.', G_GOODS,
         [(n, L(f'{c} Food R Supply') / L(f'{c} Food R Demand')) for _k, n, _c, c in REGIONS]),
        ('lab_wealth_step', 'Wealth change: actual and expected', MONEY, 'How much the savings of all classes really changed, next to what the script expects from money it creates and takes.', 'From iteration 81 on the two lines should move together. A lasting gap is money appearing or vanishing somewhere else.', G_MONEY,
         [('Actual', L('Total Wealth') - P('Total Wealth')), ('Expected', L('Expected Wealth Change')), ('Income minus spending', L('Expected Income Spend'))]),
        ('lab_industry', 'Industry result', MONEY, 'Sales, labour cost, material cost and what is left over for all industries.', 'Profit should be positive and flat. 35 to 41 % of sales in healthy committed sims, 50 % and more in the inflated ones.', G_GOODS,
         [('Sales', L('Industry Sales')), ('Labour', L('Industry Labor Cost')), ('Materials', L('Industry Material Cost')), ('Profit', L('Industry Sales') - L('Industry Labor Cost') - L('Industry Material Cost'))]),
        ('lab_state', 'State budget', MONEY, 'Income of all states and what they spend on property, infrastructure, wages and soldiers.', 'Income 250 to 290, soldiers 84 to 125 in healthy sims. Infrastructure spending is tiny; a jump to 210 here inflated the sims of 2026-10-09/10.', G_STATE,
         [('Income', L('Bureau Income')), ('Property', L('Bureau Spend Property')), ('Infrastructure', L('Bureau Spend Infra')), ('Wages', L('Bureau Spend Wages')), ('Manpower', L('Bureau Spend Manpower'))]),
        ('lab_income_head', 'Income per 1000 people', '¤ per 1000 people', 'Yearly income of each class per 1000 people.', 'Real differences between classes without the effect of their size.', G_MONEY,
         [(l, L(f'{a} Income Total') / L(f'{b} Pop Total')) for l, a, b in (('Peasants', 'Peasant', 'Peasant'), ('Nomads', 'Nomad', 'Nomads'), ('Residents', 'Resident', 'Residents'), ('Nobles', 'Noble', 'Nobles'), ('Burghers', 'Burgher', 'Burghers'), ('Clergy', 'Clergy', 'Clergy'))]),
    ]


BOARDS = [
    {'id': 'prices_leaks', 'title': 'Prices and money leaks', 'panels': ['prices', 'leak_test'], 'source': 'Graph_Prices_leaks_Overlayed.py',
     'what': 'Prices above, the leak tests below, on the same iterations.', 'look': 'If prices start to climb where a leak starts, the money is the cause.'},
    {'id': 'wealth_overlay', 'title': 'Wealth and its causes', 'panels': ['wealth', 'wealth_change'], 'source': 'Wealth_Overlayed.py, Wealth_Change_Overlayed.py',
     'what': 'Total and infrastructure wealth above, the money the script adds and takes below.', 'look': 'Shows which source moves total wealth.'},
]


def correlations(logged):
    pr = [f'Global {LOGGOOD[k]} Price' for k, _l, _c in GOODS]
    lk = ['Prod Leak Test', 'Tax Leak Test', 'Expected Wealth Change', 'Expected Income Spend', 'Infra Leak Test', 'Tariff_Income']
    lab = [l for _k, l, _c in GOODS]
    return [{'id': 'corr_prices', 'title': 'Correlation of prices', 'names': pr, 'labels': lab, 'source': 'Correlation_Prices.py',
             'what': 'Pearson correlation of the world prices over all iterations.', 'look': 'Goods that move together share an input, a class of buyers or the general price level. Skip the first iterations, they dominate the result.'},
            {'id': 'corr_leaks', 'title': 'Correlation of prices and leaks', 'names': pr + lk, 'labels': lab + ['Prod Leak', 'Tax Leak', 'Expected Wealth', 'Expected Income', 'Infra Leak', 'Tariff Income'],
             'source': 'Correlation_PricesLeaks.py', 'what': 'The same with the leak tests.', 'look': 'High values between a price and a leak point at the good through which money leaks.'}]


# ---------------------------------------------------------------------------------------------- catalogue
def slug(name):
    return re.sub(r'\W+', '_', name.lower()).strip('_')


def substitutes(name, logged):
    """a name the grapher reads but the script never logs -> the name it means"""
    if name in logged:
        return name
    for alt in (name.replace('Food R Production', 'Food R Supply'), name.rstrip(': '), name.strip()):
        if alt in logged:
            return alt
    return None


def build(tree):
    logged = simlog.names(tree)
    funcs, ns = load_functions(tree)
    pages, place = [], {}
    for row in csv.reader(io.StringIO(tree.bytes(DIR + 'graph_pages.csv').decode('utf-8')), delimiter=';'):
        if row and row[0].startswith(':'):
            pages.append(row[0][1:].strip())
            continue
        if not pages:
            continue
        r = 1 + max([v[1] for v in place.values() if v[0] == len(pages)], default=-1)
        for c, x in enumerate(row):
            if x.strip():
                place[x.strip()[:-2] if x.strip()[-2:-1] == ':' else x.strip()] = (len(pages), r, c)
    ns['get_data'] = lambda _t, name: symbols(name)
    graphs, unknown = [], {}
    for name, f in funcs.items():
        ax = Axes()
        f(None, ax)
        notes, renamed, series = [], [], []
        for label, color, style, e in ax.lines:
            e = json.loads(json.dumps(e))
            for old in dict.fromkeys(refs(e)):
                new = substitutes(old, logged)
                if new is None:
                    unknown.setdefault(name, []).append(old)
                elif new != old:
                    e = json.loads(json.dumps(e).replace(json.dumps(old), json.dumps(new)))
                    if old.rstrip(': ') != new:
                        renamed.append(f'MEIOU\'s grapher asks for "{old}", which is not logged, and fails; "{new}" is meant.')
            s = {'name': label, 'color': color, 'style': style, 'expr': etext(e), 'ast': e}
            if entity(label):
                s['entity'] = entity(label)
            series.append(s)
        notes += dict.fromkeys(renamed)
        page, row, col = place.get(name, (None, None, None))
        unit, what, look, group = H.get(name, ('', '', '', None))
        doc = (f.__doc__ or '').strip()
        title = doc if doc and not doc.startswith('<') else name
        for s in series:
            for n in refs(s['ast']):
                notes += [x for x in logged.get(n, {}).get('notes', []) if x not in notes]
        if any(n.endswith('Naval Product Price') and logged[n]['keys'] == ['TN_ProvPrc24'] for s in series for n in refs(s['ast'])):
            notes.append('"Naval" is good 24 (industrial goods) in the script, not good 23.')
        g = {'id': slug(name), 'name': name, 'title': title, 'page': page, 'row': row, 'col': col, 'group': group, 'doc': doc, 'unit': unit, 'what': what, 'look': look,
             'x': 'iteration', 'scale': 'log' if ax.log else 'linear', 'format': 'percent' if ax.percent else 'number', 'series': series}
        if notes:
            g['notes'] = notes
        graphs.append(g)
    graphs.sort(key=lambda g: (g['page'] or 99, g['row'] or 0, g['col'] or 0))
    names = {n: i for i, n in enumerate(pages, 1)}
    for i, (gid, title, unit, what, look, group, lines) in enumerate(extra()):
        series = []
        for j, (label, s) in enumerate(lines):
            assert all(n in logged for n in refs(s.e)), (gid, refs(s.e))
            d = {'name': label, 'color': PALETTE.get(entity(label), CYCLE[j % 10]), 'style': 'solid', 'expr': etext(s.e), 'ast': s.e}
            if entity(label):
                d['entity'] = entity(label)
            series.append(d)
        graphs.append({'id': gid, 'name': title, 'title': title, 'page': len(pages) + 1, 'row': 0, 'col': i, 'group': group, 'doc': '', 'unit': unit, 'what': what, 'look': look,
                       'x': 'iteration', 'scale': 'linear', 'format': 'percent' if unit.startswith('%') else 'number', 'series': series, 'ours': True})
    missing = [g['name'] for g in graphs if not g['what']]
    return {'ref': tree.name, 'sha': tree.sha(), 'source': DIR + 'all_graphs.py', 'pages': [{'n': i, 'title': n.capitalize()} for n, i in names.items()] + [{'n': len(pages) + 1, 'title': 'Sim Lab'}],
            'palette': PALETTE, 'graphs': graphs, 'boards': BOARDS, 'correlations': correlations(logged)}, unknown, missing, set(place) - set(funcs)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    srctree.add_args(ap)
    ap.add_argument('-o', default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'knobs', 'graphs.json'))
    a = ap.parse_args()
    d, unknown, missing, nofunc = build(srctree.from_args(a))
    with open(a.o, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
        f.write('\n')
    print(f"{len(d['graphs'])} graphs, {sum(len(g['series']) for g in d['graphs'])} series -> {a.o}")
    for t, x in (('names nothing logs', unknown), ('graphs without a text here', missing), ('buttons without a graph', nofunc)):
        if x:
            print(f'{t}: {x}')
