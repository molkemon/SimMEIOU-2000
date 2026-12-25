"""The hand-picked knobs: what they are, where their numbers live, why they matter.

tools/knobs_build.py turns this into knobs.json (default values, ranges, history). Edit here, never in knobs.json.

L(file, def, effect, args, ...) points at numbers: the statement `effect = { args }` inside definition `def`, its
parameter `param`, among several matches the one(s) with the value `hint`. `when` = text that must appear in an enclosing `limit`, `near` = text of another statement in the
same block, `ord` = pick the n-th match, `all` = take every match, `const` = the name in MEIOU's constants.txt whose
tag comment stands behind the number. `was` = older parameter names, `older` = the statement that held
the number before a refactoring; both for the history only.
K(..., mode='scale'): the knob is a factor (default 1) on all its numbers; otherwise all its numbers get the value.
"""

GROUPS = [
    ('needs', 'Population needs & consumption', 'What people spend, how much they want per head and what they grow or make themselves.'),
    ('rural', 'Rural industries', 'Goods made, goods used and hands needed per unit of farms, forests, mines and fisheries.'),
    ('urban', 'Urban industries', 'Goods made, goods used and hands needed per unit of workshops, trade and learning.'),
    ('labour', 'Labour, wages & skill', 'Who works, what they earn, how skill grows.'),
    ('prices', 'Prices', 'Where prices start, how fast they move and where they stop.'),
    ('trade', 'Trade & merchants', 'Stockpiles, trade income, who trades with whom.'),
    ('land', 'Land & crops', 'Arable land, crop yields and crop labour.'),
    ('property', 'Property & industry growth', 'Upkeep of property and how fast industries grow or shrink.'),
    ('infra', 'Infrastructure', 'Cost, size, decay and funding of roads, harbours, amenities, irrigation, capitals and garrisons.'),
    ('tax', 'Taxes & state', 'Tax rates, officials and how the simulated states spend their power points.'),
    ('military', 'Military upkeep', 'Goods and money that armies and fleets take out of the economy.'),
    ('promotion', 'Class sizes & urbanisation', 'How many nobles, clergy and burghers a province supports and how fast they change.'),
    ('startup', 'Start wealth & pacing', 'What the simulation starts from and how long it is held there.'),
    ('buildup', 'Start property', 'Property and industries each province gets before the first iteration.'),
    ('regional', 'Regional multipliers', 'Corrections for single regions of the world.'),
    ('growth', 'Births (final step only)', 'Birth and death rates. The simulation runs them once, in Finalise; they matter for the running game.'),
]

SE, ST, EV = 'common/scripted_effects/', 'common/scripted_triggers/', 'events/'
PROD, MISC, TNM, TRADE = SE + 'SYS-Prod.txt', SE + 'SYS-Prod_Misc.txt', SE + 'SYS-TN_Misc.txt', SE + 'SYS-Trade.txt'
INFRA, INFM, LAND, API = SE + 'SYS-Infra.txt', SE + 'SYS-Infra_Misc.txt', SE + 'SYS-Land.txt', SE + 'SYS-API.txt'
CENSUS, START, PROV = EV + 'SYS-CensusNew.txt', EV + 'SYS-StartUp.txt', SE + 'SYS-Prov_Misc.txt'
SCLASS, SPROD, SBUILD, SEFF = (SE + f'SYS-StartUp_{n}.txt' for n in ('Class', 'Produce', 'Building', 'Effects'))
MIL, MILM, PROMO, GROWTH = SE + 'SYS-Military.txt', SE + 'SYS-Military_Misc.txt', SE + 'SYS-Promotion.txt', SE + 'SYS-Growth.txt'
TAXAI, ADMIN, STAT = SE + 'SYS-TaxAI.txt', SE + 'SYS-Admin.txt', SE + 'SYS-Stat.txt'

KNOBS = []


def L(file, defn, effect=None, args=None, param='value', **kw):
    d = {'file': file, 'def': defn, 'effect': effect, 'args': args or {}, 'param': param, **kw}
    return {k: v for k, v in d.items() if v not in (None, {})}


def C(file, defn, name, **kw):
    return {'file': file, 'def': defn, 'const': name, 'all': True, **kw}


def K(id, group, label, description, targets, impact, why, affects, unit=None, lo=None, hi=None, step=None, mode='set', note=None):
    KNOBS.append(dict(id=id, group=group, label=label, description=description, locators=targets if isinstance(targets, list) else [targets],
                      impact=impact, impact_reason=why, affects=affects, unit=unit, min=lo, max=hi, step=step, mode=mode, note=note))


GOODS = {1: 'food', 2: 'salt', 4: 'fibre', 5: 'fuel', 6: 'raw materials', 9: 'exotics', 10: 'timber', 21: 'consumer products',
         22: 'military products', 23: 'naval products', 24: 'industrial products', 25: 'luxury products', 41: 'knowledge'}
CLASSES = {'SF': 'Peasants', 'NM': 'Nomads', 'RE': 'Residents', 'NO': 'Nobles', 'BG': 'Burghers', 'CL': 'Clergy'}

# ---------------------------------------------------------------- needs
for c, n in (('SF', 5), ('NM', 3), ('RE', 5), ('NO', 4), ('BG', 5), ('CL', 4)):
    K(f'needs.budget.{c}', 'needs', f'{CLASSES[c]}: share of wealth spent', f'Part of their wealth {CLASSES[c].lower()} spend on goods each year. '
      'Higher: more demand and higher prices, savings shrink. Lower: they hoard and demand drops.',
      L(TNM, 'TN_GetDmndBudgetAll', 'TN_GetDmndBudget', {'class': c}, 'mul', was=['div']), n,
      'Sets the whole demand side of this class every iteration; among the most often retuned numbers.',
      [f'{c}_Wealth', f'{c}_FillLifeC', 'TN_ProvPrc*'], 'x wealth', 0.01, 0.4, 0.005,
      note='In older versions this was a divisor (20 = 5 %).')
for t, imp, word in (('Comfort', 3, 'comforts (raw materials, timber, consumer and naval products)'), ('Luxury', 4, 'luxuries (exotics, industrial and luxury products)')):
    K(f'needs.{t.lower()}_elites', 'needs', f'Elites: {t.lower()} wanted per head', f'Factor on how much more {word} nobles, burghers and clergy want than a commoner step. Higher: their money buys more of these goods and less is left for the other steps.',
      [L(TNM, 'TN_GetDmndAll', 'TN_GetDmnd', {'class': c}, f'{t}Mult') for c in ('NO', 'BG', 'CL')], imp, 'Elites hold most of the money; this decides which goods it goes to.', [f'NO_Fill{t}', f'BG_Fill{t}', 'TN_SectorDmnd25', 'TN_SectorDmnd21'], 'x', 0.1, 5, 0.05, 'scale')
K('needs.common_steps', 'needs', 'Commoners: demand per head', 'Factor on all four need multipliers of peasants, nomads and residents. Higher: common people want more of everything before they are satisfied.',
  [L(TNM, 'TN_GetDmndAll', 'TN_GetDmnd', {'class': c}, f'{t}Mult') for c in ('SF', 'NM', 'RE') for t in ('Food', 'Life', 'Comfort', 'Luxury')], 5,
  'Nine out of ten people are commoners.', ['SF_FillLifeC', 'RE_FillLifeC', 'TN_SectorDmnd*'], 'x', 0.25, 4, 0.05, 'scale')
K('needs.direct_food_SF', 'needs', 'Peasants: food grown for themselves', 'Share of their food need peasants cover straight from the harvest, without the market. Higher: less food reaches towns, but peasants depend less on prices.',
  [L(TNM, 'TN_GetDmndBudgetAll', 'TN_GetDmndWorkerDirect', {'class': 'SF', 'good': '1'}, p, was=['DirectBuyPerc']) for p in ('BaseDirectBuyPerc', 'MaxDirectBuyPerc')], 4,
  'Decides how much food is traded at all.', ['SF_FillFood', 'TN_SectorSply1', 'TN_ProvPrc1'], 'share', 0, 1, 0.01)
K('needs.direct_fibre_fuel_SF', 'needs', 'Peasants: fibre and fuel made for themselves', 'Share of their fibre and fuel need peasants always cover without the market. Higher: less wood and cloth fibre for the towns.',
  [L(TNM, 'TN_GetDmndBudgetAll', 'TN_GetDmndWorkerDirect', {'class': 'SF', 'good': g}, 'BaseDirectBuyPerc', was=['DirectBuyPerc']) for g in ('4', '5')], 3,
  'Fuel and fibre are the main inputs of urban industry.', ['TN_ProvPrc4', 'TN_ProvPrc5', 'SF_FillLife'], 'share', 0, 1, 0.01)
K('needs.direct_food_elite', 'needs', 'Nobles and clergy: food taken from peasants', 'How much of their food need nobles and clergy buy straight from the peasants at a fixed price. Higher: more cash for peasants, less food on the market.',
  [L(TNM, 'TN_GetDmndBudgetAll', 'TN_GetDmndEliteDirect', {'class': c, 'worker': 'SF', 'good': '1'}, 'DirectBuyPerc') for c in ('NO', 'CL')], 2,
  'Moves money from elites to peasants.', ['SF_Wealth', 'NO_Wealth'], 'x', 0.25, 4, 0.05, 'scale')
K('needs.direct_price', 'needs', 'Village prices', 'Factor on the fixed prices of food, salt, fibre and fuel that change hands in the village instead of on the market. Higher: self-supply eats more of the peasants\' budget and pays the producers more.',
  L(TNM, 'TN_GetDmndBudgetAll', 'TN_DirectBuyPriceMath', {}, 'BasePrice', without=['elite'], all=True), 4, 'Applies to most of the food in the world.', ['SF_Wealth', 'SF_FillLifeC'], 'x', 0.1, 5, 0.05, 'scale')

# ---------------------------------------------------------------- industries


def ind(n):
    return f'Prod_AddProduceHelper{n}'


def slot(n, key, **kw):
    return L(MISC, ind(n), 'set_key', {'lhs': f'Prod_S$slot${key}'}, **kw)


INIT = 'Read when an industry opens, so it works from the start of a simulation.'
RURAL = [  # id, slug, name, output good, impact, extra
    (6, 'fishery', 'Fisheries', 1, 3), (7, 'pasture', 'Settled pastures', 1, 3), (7, 'pasture', 'Settled pastures', 4, 3),
    (15, 'metal', 'Metal mines', 6, 3),
    (17, 'gold', 'Gold mines', 9, 4), (18, 'silver', 'Silver mines', 9, 4), (42, 'silk', 'Sericulture', 4, 2)]
for n, slug, name, g, imp in RURAL:
    K(f'rural.{slug}.out{g}', 'rural', f'{name}: {GOODS[g]} made', f'Units of {GOODS[g]} ten units of this industry make a year at 100 % skill. Higher: more supply, lower price, more profit for the owners until the price falls.',
      slot(n, f'SplyB{g}'), imp, INIT, [f'TN_SectorSply{g}', f'TN_ProvPrc{g}'], 'per 10 units')
# crop farms take their food from Land_CropOutput; the 1.3 of Prod_AddProduceHelper1 only switches the output on
K('rural.crops.food', 'rural', 'Crop farms: food made', 'Factor on the food of every crop farm, whatever it grows. Higher: more supply, lower price, more profit for the owners until the price falls.',
  L(PROD, 'Prod_SetSplyHelper', 'multiply_key', {'lhs': 'Prod_S$slot$Sply$prod$'}), 5, 'Crop farms feed the world, and the factor works in every iteration.', ['TN_SectorSply1', 'TN_ProvPrc1'], 'x', 0.25, 4, 0.05, 'scale',
  note='The harvest itself comes from the soil and the crop yields (Land & crops). The number 1.3 for crop farms in SYS-Prod_Misc.txt has no effect.')
K('rural.crops.fibre', 'rural', 'Crop farms: fibre made', 'Factor on the fibre crop farms make (0.6 normally, more with hemp, agave or cotton).', slot(1, 'SplyB4', all=True), 4,
  'Crop farms are the main fibre source of the world. ' + INIT, ['TN_SectorSply4', 'TN_ProvPrc4'], 'x', 0.25, 4, 0.05, 'scale')
K('rural.timber.fuel', 'rural', 'Forestry: fuel made', 'Factor on the firewood of all forestry variants (terrain and climate decide the variant).', slot(13, 'SplyB5', all=True), 4,
  'Wood is the main fuel before coal. ' + INIT, ['TN_SectorSply5', 'TN_ProvPrc5'], 'x', 0.25, 4, 0.05, 'scale')
K('rural.timber.timber', 'rural', 'Forestry: timber made', 'Factor on the timber of all forestry variants.', slot(13, 'SplyB10', all=True), 4,
  'Timber goes into every building, ship and road. ' + INIT, ['TN_SectorSply10', 'TN_ProvPrc10'], 'x', 0.25, 4, 0.05, 'scale')
K('rural.salt', 'rural', 'Salt works: salt made', 'Factor on the salt of all sea salt works and rock salt mines.', [slot(9, 'SplyB2', all=True), slot(10, 'SplyB2', all=True)], 2, 'Only the salt market. ' + INIT, ['TN_SectorSply2', 'TN_ProvPrc2'], 'x', 0.25, 4, 0.05, 'scale')
K('rural.spices.exotics', 'rural', 'Spices: exotics made', 'Factor on the exotics of all spice variants.', slot(20, 'SplyB9', all=True), 3, 'Sets how rich the spice coasts are. ' + INIT, ['TN_SectorSply9', 'TN_ProvPrc9'], 'x', 0.25, 4, 0.05, 'scale')
K('rural.cashcrop.exotics', 'rural', 'Cash crops: exotics made', 'Factor on the exotics of sugar, tea, incense and other cash crops.', slot(19, 'SplyB9', all=True), 3, 'Many provinces have cash crops. ' + INIT, ['TN_SectorSply9'], 'x', 0.25, 4, 0.05, 'scale')
RURAL_RE = r'Prod_AddProduceHelper(1|6|7|8|9|10|12|13|14|15|16|17|18|19|20|21|23|41|42)'
URBAN_RE = r'Prod_AddProduceHelper(2[4-8]|3[3-6]|39|4[03-9]|5[0-46-9])'
K('rural.labour', 'rural', 'All rural industries: hands needed', 'Factor on the workers every rural industry except crop farms needs. Higher: wages rise, less is made where people are short.',
  L(MISC, None, 'set_key', {'lhs': 'Prod_S$slot$DmndBR'}, def_re=r'Prod_AddProduceHelper(6|7|9|10|12|13|14|15|16|17|18|19|20|21|23|41|42)', all=True), 4, 'Competes with crop farms for the same peasants. ' + INIT, ['Class_PR', 'SF_IncomeProd', 'Prod_FillR'], 'x', 0.25, 4, 0.05, 'scale')
K('rural.gold_income', 'rural', 'Precious metal mines: coin per bullion', 'Ducats a gold or silver mine earns per unit of bullion (the metal is not sold as a good). Higher: more money enters the world every year.',
  L(PROD, 'Prod_SetGoldIncome', 'multiply_key', {'lhs': 'Prod_S$slot$IncomeGold'}, near='which=Prod_S$slot$Sply9'), 5, 'Creates money from nothing, so it feeds every price in the end.', ['SF_Wealth', 'Building_ExtractionIncome', 'NO_Wealth'], 'ducats', 1, 50, 0.5)

URBAN = [(24, 'houseware', 'Houseware', 21, 5, 'fuel', 4), (25, 'textile', 'Textile', 21, 4, 'fibre', 5), (26, 'metalwork', 'Metalwork', 24, 6, 'raw materials', 4), (27, 'ships', 'Shipyards', 23, 10, 'timber', 3)]
for n, slug, name, g, i, iname, imp in URBAN:
    K(f'urban.{slug}.out', 'urban', f'{name}: {GOODS[g]} made', f'Units of {GOODS[g]} ten units of this industry make a year. Higher: cheaper {GOODS[g]}, bigger towns.', slot(n, f'SplyB{g}'), imp,
      'One of the four urban base industries. ' + INIT, [f'TN_SectorSply{g}', f'TN_ProvPrc{g}', 'Building_Industrial'], 'per 10 units')
    if slug == 'ships':
        continue
    K(f'urban.{slug}.in', 'urban', f'{name}: {iname} used', f'Units of {iname} ten units of this industry use a year. Higher: dearer {iname}, thinner profits.', slot(n, f'DmndB{i}'), imp - 1,
      'Its main input. ' + INIT, [f'TN_SectorDmnd{i}', f'TN_ProvPrc{i}'], 'per 10 units')
K('urban.cottage.out', 'urban', 'Cottage industry: goods made', 'Consumer, military and industrial products village craft makes per ten units (which one depends on the province). Higher: the countryside supplies itself and towns sell less.',
  [slot(38, f'SplyB{g}') for g in (21, 22, 24)], 4, 'Runs in nearly every province with 5000 peasants. ' + INIT, ['TN_SectorSply21', 'TN_SectorSply24', 'SF_IncomeProd'], 'per 10 units')
K('urban.commerce.out', 'urban', 'Urban commerce: trade capacity made', 'Trade capacity ten units of commerce give. Higher: bigger stockpiles, more trade income and trade power, steadier prices.', slot(32, 'SplyB51'), 5,
  'Stockpiles, trade income and trade power all hang on it. ' + INIT, ['TN_SectorSply51', 'BG_IncomeTradeValue', 'Building_Commercial'], 'per 10 units')
K('urban.religious.out', 'urban', 'Religious learning: knowledge made', 'Knowledge ten units of religious learning make.', slot(29, 'SplyB41'), 3, 'Main knowledge source in 1356. ' + INIT, ['TN_SectorSply41', 'TN_ProvPrc41'], 'per 10 units')
K('urban.all.out', 'urban', 'All urban workshops: goods made', 'Factor on every good every urban workshop makes, upgrades included. Higher: urban wages and profits rise, prices of finished goods fall.',
  L(MISC, None, 'set_key', {}, def_re=URBAN_RE, lhs_re=r'Prod_S\$slot\$SplyB\d+', all=True), 5, 'Shifts the whole town economy. ' + INIT, ['RE_IncomeProd', 'Building_Industrial', 'TN_ProvPrc21'], 'x', 0.25, 4, 0.05, 'scale')
K('urban.all.in', 'urban', 'All urban workshops: goods used', 'Factor on every input of every urban workshop. Higher: more demand for fuel, fibre, timber and raw materials, thinner profits.',
  L(MISC, None, 'set_key', {}, def_re=URBAN_RE, lhs_re=r'Prod_S\$slot\$DmndB\d+', all=True), 5, 'Links towns to the countryside. ' + INIT, ['TN_SectorDmnd4', 'TN_SectorDmnd5', 'Building_Industrial'], 'x', 0.25, 4, 0.05, 'scale')
K('urban.all.labour', 'urban', 'All urban workshops: hands needed', 'Factor on the residents every urban workshop needs.', L(MISC, None, 'set_key', {'lhs': 'Prod_S$slot$DmndBUL'}, def_re=URBAN_RE, all=True), 4,
  'Sets how many jobs a town needs. ' + INIT, ['Class_PUL', 'Prod_FillUL'], 'x', 0.25, 4, 0.05, 'scale')

# ---------------------------------------------------------------- labour
for t, nm, imp in (('R', 'Peasants', 5), ('UL', 'Residents', 5), ('BG', 'Burghers', 4)):
    K(f'labour.wage.{t}', 'labour', f'{nm}: base wage', 'Yearly wage per 1000 workers when there are exactly as many jobs as workers (1 is added on top). Fewer jobs: it falls with the square of the share. Higher: money moves from owners to workers.',
      L(PROD, 'Prod_DoMain', 'Prod_DoLabor', {'type': t}, 'BaseWage'), imp, 'Splits every industry\'s income between workers and owners.', [f'Class_P{t}', f'Prod_Fill{t}', 'Building_*Income'], 'ducats', 0.5, 60, 0.5)
K('labour.participation', 'labour', 'Share of people who work', 'Part of each class that looks for work (soldiers aside). Higher: more output where jobs exist, lower wages everywhere.', L(MISC, 'Prod_GetWorkerHelper', 'multiply_key', {'lhs': '$return$'}, hint=0.666, ord=1), 5,
  'Labour supply of the whole world.', ['WK_SF', 'WK_RE', 'Class_PR', 'Class_PUL'], 'share', 0.1, 1.5, 0.01)
K('labour.profit_share.R', 'labour', 'Peasants: share of the profits', 'Part of a rural industry\'s profit that goes to its workers before the owners are paid (nobles\' land share lowers it).', L(PROD, 'Prod_SetBuildingIncome', 'set_key', {'lhs': 'Tmp_0'}, near='which=Tmp_1'), 4, 'Peasants\' second income after wages.', ['SF_IncomePrp', 'Building_AgricultureIncome'], 'share', 0, 0.9, 0.01)
K('labour.profit_share.other', 'labour', 'Residents: share of the profits', 'Part of every other industry\'s profit that goes to its workers before the owners are paid.', L(PROD, 'Prod_SetBuildingIncome', 'set_key', {'lhs': 'Tmp_0'}, ord=3), 4, 'Main lever for how rich townspeople are.', ['RE_IncomePrp', 'Building_IndustrialIncome'], 'share', 0, 0.9, 0.01)

# ---------------------------------------------------------------- prices
K('prices.start_all', 'prices', 'Start prices: all goods', 'Factor on every price in the first iteration.', [L(SPROD, 'StartUp_InitProduce', 'set_key', {'lhs': f'TN_ProvPrc{g}'}) for g in GOODS], 2, 'Prices move away from it within a few dozen iterations.', ['TN_ProvPrc*'], 'x', 0.1, 5, 0.05, 'scale')
for g, nm in ((g, GOODS[g]) for g in (9,)):
    K(f'prices.start.{g}', 'prices', f'Start price: {nm}', f'Price of {nm} in the first iteration. Only a starting point, but a far-off one distorts the early growth of industries.', L(SPROD, 'StartUp_InitProduce', 'set_key', {'lhs': f'TN_ProvPrc{g}'}), 2,
      'Prices move away from it within a few dozen iterations.', [f'TN_ProvPrc{g}'], 'ducats', 1, 80, 0.5)
for slug, goods, nm, imp in (('basic', (1, 2, 4, 5), 'food, salt, fibre and fuel', 4), ('building', (6, 10), 'raw materials and timber', 3), ('consumer', (21,), 'consumer products', 3), ('state', (22, 23, 24), 'military, naval and industrial products', 3), ('fine', (9, 25, 41), 'exotics, luxuries and knowledge', 3)):
    K(f'prices.speed.{slug}', 'prices', f'Price swing: {nm}', 'How strongly these prices react to shortage and surplus. Higher: faster balance, but prices may start to swing.', [L(CENSUS, 'POP_Census.0016', 'TN_SetPrcFill', {'prod': str(g)}, 'fluctuationFactor') for g in goods], imp,
      'Speed and stability of these markets.', [f'TN_ProvPrc{g}' for g in goods], 'x', 0.05, 5, 0.05)
K('prices.speed', 'prices', 'Price swing: all goods', 'Per cent a price can move in one year when a whole stockpile is missing or left over. Higher: faster balance, more swing.', L(TRADE, 'TN_SetPrcFill', 'multiply_key', {'lhs': 'Public_Tmp1'}, hint=11, near='lhs=Public_Tmp1 which=Public_Tmp0', all=True), 5,
  'Every price, every iteration.', ['TN_ProvPrc*'], '%', 1, 50, 0.5)
K('prices.brake', 'prices', 'High prices: brake on further rises', 'The higher a price already is, the less it still rises: divided by 1 + this x price. Higher: prices level off lower.', L(TRADE, 'TN_SetPrcFill', 'multiply_key', {'lhs': 'Public_Tmp0'}, near='which=TN_ProvPrc$prod$', ord=1), 3,
  'Shapes expensive goods.', ['TN_ProvPrc25', 'TN_ProvPrc9'], None, 0.001, 0.2, 0.001)

# ---------------------------------------------------------------- trade
K('trade.stock_size', 'trade', 'Stockpile per trade capacity', 'Units of a good the merchants of a sector can store per unit of trade capacity. Higher: more goods bridge bad years and move between sectors, prices settle.', L(TRADE, 'TN_SpreadStockpile', 'multiply_key', {'lhs': 'Public_Tmp1'}), 5,
  'Raised from 15 to 200 between September 2023 and January 2024; it limits all trade.', ['TN_SectorStockpileSize*', 'TN_ProvPrc*'], 'units', 5, 1000, 5)
K('trade.stock_price', 'trade', 'Stockpile: size loss from price', 'Factor on how strongly a high price shrinks the stock merchants keep. Higher: dear goods are stored less.', [L(TRADE, 'TN_SpreadStockpile', 'TN_SpreadStockpileHelper2', {'prod': str(g)}, 'PriceFactor') for g in GOODS], 3,
  'Decides which goods travel.', ['TN_SectorStockpileSize*'], 'x', 0.1, 5, 0.05, 'scale')
K('trade.stock_min', 'trade', 'Stockpile: least size', 'Factor on the years of local supply or demand (whichever is larger) that merchants store at least: 3 for basic goods, 3.25 for finished goods, 4.5 for exotics and luxuries.', [L(TRADE, 'TN_SumSector', 'TN_SumSectorHelper2', {'prod': str(g)}, 'limit_multiplier', older=('TN_SumSectorHelper2', 'multiply_key', 'Public_Tmp2')) for g in GOODS], 4,
  'Floor of every stockpile; retuned seven times.', ['TN_SectorStockpileSize*'], 'x', 0.1, 5, 0.05, 'scale')
K('trade.stock_drift', 'trade', 'Stockpile: size kept each year', 'Part of last year\'s stockpile size that carries over; what merchants sold is added. Higher: stocks react more slowly and grow larger.', L(TRADE, 'TN_SpreadStockpileHelper1', 'multiply_key'), 3, 'Memory of the merchants.', ['TN_SectorStockpileSize*'], 'share', 0.1, 0.99, 0.01)
for name, slug, label, desc, imp, lo, hi, st in (
        ('TRADE_VALUE_GLOBAL_MULTIPLIER', 'value', 'Trade value for the base game', 'Factor on the trade value that commerce puts on the trade map of the base game. It works in the running game only: prices and wealth of the simulation stay the same.', 1, 0, 12, 0.1),
        ('TRADE_VALUE_FRACTION_DIRECTLY_TO_VANILLA_TRADE', 'to_state', 'Trade value: share for the base game', 'Part of the new trade value that goes to the trade map of the base game; the classes get the rest.', 3, 0, 1, 0.01),
        ('TRADE_VALUE_FRACTION_DIRECTLY_TO_BG', 'to_BG', 'Trade value: share for burghers', 'Part of the classes\' trade value paid to burghers. The three shares should add up to 1.', 4, 0, 1, 0.01),
        ('TRADE_VALUE_FRACTION_DIRECTLY_TO_RE', 'to_RE', 'Trade value: share for residents', 'Part of the classes\' trade value paid to residents.', 3, 0, 1, 0.01),
        ('TRADE_VALUE_FRACTION_DIRECTLY_TO_NO', 'to_NO', 'Trade value: share for nobles', 'Part of the classes\' trade value paid to nobles.', 3, 0, 1, 0.01)):
    K(f'trade.{slug}', 'trade', label, desc, C(TRADE, 'TN_SetTradeIncome', name), imp, 'Nothing in the simulation reads it. What the classes earn from commerce does not pass through this number.' if slug == 'value' else 'Splits the created money.',
      ['trade_value'] if slug == 'value' else ['BG_Wealth', 'RE_Wealth', 'NO_Wealth', 'trade_value'], 'x' if slug == 'value' else 'share', lo, hi, st)

# ---------------------------------------------------------------- land
K('land.density', 'land', 'Arable land per square kilometre', 'Factor that turns province area into arable land, before terrain, water, soil and temperature. Higher: every province can hold more farms and more people.', L(START, 'POP_StartUp.002', 'multiply_key', {'lhs': 'Land_Size'}, near='lhs=Land_Size which=Land_PSize', ord=2), 5,
  'Scales farmland of the whole world. The first number to look at after the projection fix.', ['Land_Size', 'Building_AgricultureMax'], 'x', 0.05, 3, 0.01)
K('land.area_unit', 'land', 'Size of one area unit', 'Turns the measured province size into square kilometres. It belongs to the measurement (provsize.py), not to balance.', L(START, 'POP_StartUp.002', 'multiply_key', {'lhs': 'Land_Size'}, near='lhs=Land_Size which=Land_PSize', ord=1), 4, 'Same effect as the density.', ['Land_Size'], 'km2', 1, 12, 0.1)
K('land.sf_bonus', 'land', 'Extra land for peasants', 'Arable land added per 1000 settled people at the start, whatever the terrain. Higher: crowded provinces starve less.', L(SEFF, 'Startup_LandSizeBoosts', 'multiply_key', {'lhs': 'Tmp_2'}, hint=0.55), 4, 'Hides errors of the land model in dense provinces.', ['Land_Size', 'Building_AgricultureFill'], 'per 1000', 0, 3, 0.05)
for crop, imp in (('Wheat', 5), ('Barley', 4), ('Millet', 4)):
    K(f'land.yield.{crop}', 'land', f'{crop}: yield', f'Food a perfect field of {crop.lower()} gives per season. Higher: more food where {crop.lower()} is the best crop, and more provinces choose it.', L(LAND, 'Land_CalcCrops', 'multiply_key', {'lhs': f'Land_{crop}'}, hint={'Wheat': 2.6, 'Barley': 2.1, 'Millet': 2.1}[crop], all=True), imp,
      {'Wheat': 'Main crop of Europe, the Middle East and north China.', 'Barley': 'Cool and dry lands.', 'Millet': 'Dry Africa, India and north China.'}[crop], ['Land_CropOutput', 'TN_SectorSply1'], 'x', 0.5, 10, 0.1)
for slug, w, nm, imp in (('Rice', None, 'Rice', 5), ('RiceIndia', 'continent=indian_continent', 'Rice in India', 4)):
    K(f'land.yield.{slug}', 'land', f'{nm}: yield', 'Food a perfect rice field gives per season.', L(LAND, 'Land_CalcCrops', 'multiply_key', {'lhs': 'Land_Rice'}, all=True, **({'when': w} if w else {'after_when': 'continent=indian_continent'})), imp, 'Feeds a third of the world.' if imp == 5 else 'Regional variant.', ['Land_CropOutput', 'TN_SectorSply1'], 'x', 0.5, 12, 0.1)
K('land.labour.Wheat', 'land', 'Wheat: hands needed', 'Workers a wheat field needs. Higher: dearer food, fewer hands for other work.', L(LAND, 'Land_CalcCrops', 'set_key', {'lhs': 'Land_WheatLabour'}, nonzero=True, all=True), 4, 'Crop farms employ most people of the world. Three decimals only: steps of 0.001.', ['Land_CropLabour', 'Class_PR'], 'x', 0.001, 0.1, 0.001)
K('land.labour.other', 'land', 'Barley, millet, maize, potato: hands needed', 'Factor on the workers these fields need.', [L(LAND, 'Land_CalcCrops', 'set_key', {'lhs': f'Land_{crop}Labour'}, nonzero=True, all=True) for crop in ('Barley', 'Millet', 'Maize', 'Potato')], 4, 'Same as wheat for the drier half of the world. The numbers behind it have three decimals, so small factors do nothing.', ['Land_CropLabour', 'Class_PR'], 'x', 0.1, 5, 0.05, 'scale')
K('land.labour.Rice', 'land', 'Rice: hands needed', 'Factor on the workers a rice field needs (three regional values).', L(LAND, 'Land_CalcCrops', 'set_key', {'lhs': 'Land_RiceLabour'}, nonzero=True, all=True), 4, 'Asia\'s labour demand.', ['Land_CropLabour', 'Class_PR'], 'x', 0.1, 5, 0.05, 'scale')
K('land.crop_labour_all', 'land', 'All industries: size of one unit', 'Every industry\'s labour demand per unit of property is multiplied by this (definitions are per ten units).', L(PROD, 'Prod_DoLaborHelper1', 'multiply_key', {'lhs': 'Prod_S$slot$Dmnd$type$'}, hint=0.1, ord='last'), 5, 'Total labour demand of the world.', ['Class_PR', 'Class_PUL'], 'x', 0.01, 0.5, 0.005)
K('land.water_need', 'land', 'Crops: rain needed', 'Factor on the least rain each crop needs. Higher: dry lands lose crops.', L(LAND, None, 'Land_WaterFactor', {}, 'Need', def_re=r'Land_Calc(Wheat|Barley|Rice|Maize|Millet|Potato)', all=True), 3, 'Moves the edge of farming.', ['Land_CropOutput'], 'x', 0.25, 4, 0.05, 'scale')
K('land.gdd', 'land', 'Crops: warmth needed', 'Factor on the warmth sum each crop needs for a full harvest. Higher: the north yields less.', L(LAND, None, 'Land_GrowingDegreeDays$Season$', {}, 'GDD', def_re=r'Land_Calc(Wheat|Barley|Rice|Maize|Millet|Potato)', all=True), 4, 'Works on the temperatures that were just corrected.', ['Land_CropOutput'], 'x', 0.25, 4, 0.05, 'scale')

# ---------------------------------------------------------------- property
PROP = {'Agriculture': 'Farms', 'Forestry': 'Forestry', 'Extraction': 'Mines', 'Fishery': 'Fisheries', 'Commercial': 'Commerce', 'Industrial': 'Workshops', 'Academic': 'Learning'}
K('property.upkeep_rate', 'property', 'Upkeep: all property', 'Goods a unit of farms, forests, mines, fisheries or workshops uses for repairs each year. Higher: more demand for timber and tools, less profit for owners.',
  [L(CENSUS, 'POP_Census.001', 'Infra_SetMaint', {'type': t}, 'rate') for t in ('Agriculture', 'Forestry', 'Extraction', 'Fishery', 'Industrial')], 4, 'Every unit of property in the world pays it.', ['Building_*Spend', 'TN_SectorDmnd10'], 'share', 0.001, 0.1, 0.001)
K('property.build_factor', 'property', 'Cost of growth', 'Goods needed per new unit of farms, forests, mines, fisheries and workshops, in years of a full set of upkeep goods. Higher: growth eats more goods.',
  [L(CENSUS, 'POP_Census.001', 'Infra_SetMaint', {'type': t}, 'factor') for t in ('Agriculture', 'Forestry', 'Extraction', 'Fishery', 'Industrial')], 4, 'Paid for every unit that is built.', ['Building_*Spend', 'TN_SectorDmnd10', 'TN_SectorDmnd24'], 'x', 0.05, 5, 0.05)
for t, p, g, imp in (('Agriculture', 'timber', 'timber', 4), ('Industrial', 'indust', 'industrial products', 4), ('Commercial', 'indust', 'industrial products', 3)):
    K(f'property.mix.{t}.{p}', 'property', f'{PROP[t]}: {g} in upkeep', f'Share of {g} in what a unit of this property needs for repair and growth.', L(CENSUS, 'POP_Census.001', 'Infra_SetMaint', {'type': t}, p), imp,
      'Large property type.' if imp > 2 else 'Small property type.', [f'TN_SectorDmnd{10 if p == "timber" else 24}', f'Building_{t}Spend'], 'share', 0, 1, 0.005)
K('property.grow_margin', 'property', 'Growth: profit needed', 'An industry grows only above this profit margin (after its fill rate is weighed in). Higher: fewer industries grow.', L(INFRA, 'Infra_SetMaintHelper', 'check_key', {'lhs': 'Tmp_1'}, hint=0.04, all=True), 4,
  'Threshold in front of all growth.', ['Prod_S*Change', 'Building_*'], 'margin', 0.001, 0.5, 0.001)
K('property.grow_small', 'property', 'Growth: push for small industries', 'Units a small industry gains or loses per 100 % margin whatever its size. Higher: small industries appear and vanish faster.', L(INFRA, 'Infra_SetMaintHelper', 'set_key', {'lhs': 'Tmp_2'}, hint=33, all=True), 4, 'Drives all small provinces.', ['Prod_S*Change'], 'units', 1, 200, 1)
K('property.grow_large', 'property', 'Growth: size share', 'Part of its own size an industry gains or loses per 100 % margin. Higher: big industries react faster.', L(INFRA, 'Infra_SetMaintHelper', 'multiply_key', {'lhs': 'Tmp_1'}, hint=0.3, near='lhs=Tmp_2 which=Tmp_1', all=True), 4, 'Drives all large industries.', ['Prod_S*Change'], 'share', 0.02, 2, 0.01)
K('property.grow_speed', 'property', 'Growth: overall speed', 'Factor on every wish to grow or shrink. Higher: the economy settles in fewer iterations but may overshoot.', L(INFRA, 'Infra_SetMaintHelper', 'multiply_key', {'lhs': 'Tmp_1'}, hint=0.15), 5, 'Speed and stability of the whole property side.', ['Prod_S*Change', 'Building_*'], 'x', 0.01, 1, 0.01)
K('property.max_up', 'property', 'Growth: yearly limit', 'Most an industry can grow in one year, as a share of its size.', C(INFRA, 'Infra_SetMaintHelper', 'Industry_NaturalMax_ChangeUp'), 3, 'Reached by small, very profitable industries.', ['Prod_S*Change'], 'share', 0.05, 5, 0.05)
K('property.max_down', 'property', 'Shrinking: yearly limit', 'Most an industry can shrink in one year, as a share of its size (negative).', C(INFRA, 'Infra_SetMaintHelper', 'Industry_NaturalMax_ChangeDown'), 3, 'Reached by failing industries.', ['Prod_S*Change'], 'share', -1, -0.01, 0.01)
K('property.shrink_div', 'property', 'Shrinking: slower than growth', 'Shrinking is divided by this. Higher: losing industries hang on longer.', C(INFRA, 'Infra_SetMaintHelper', 'Industry_NaturalShrinkage_DivisionFactor'), 3, 'All losing industries.', ['Prod_S*Change'], 'x', 0.5, 10, 0.5)
K('property.sim_up', 'property', 'First 100 iterations: growth', 'Extra factor on growth while the simulation warms up.', L(INFRA, 'Infra_SetMaintHelper', 'multiply_key', {'lhs': 'Tmp_2'}, when='has_global_flag=POP_Sim10', ord=1), 3, 'Changes how fast the start values are forgotten.', ['Building_*'], 'x', 0.1, 5, 0.05)
K('property.sim_down', 'property', 'First 100 iterations: shrinking', 'Extra factor on shrinking while the simulation warms up.', L(INFRA, 'Infra_SetMaintHelper', 'multiply_key', {'lhs': 'Tmp_2'}, when='has_global_flag=POP_Sim10', ord=2), 3, 'Changes how fast the start values are forgotten.', ['Building_*'], 'x', 0.1, 5, 0.05)
# ---------------------------------------------------------------- infrastructure
for c, imp in (('NO', 4), ('BG', 4), ('CL', 3), ('SF', 4), ('RE', 3)):
    K(f'infra.invest.{c}', 'infra', f'Money for infrastructure: {CLASSES[c].lower()}', f'Weight of what {CLASSES[c].lower()} pay into the infrastructure pool each year (before Banking).', L(CENSUS, 'POP_Census.0017', 'Infra_DoIncomeInfra', {'class': c}, 'div'), imp,
      'Raised step by step in the last sims; before that it was a divisor.', ['Infra_Wealth', f'{c}_SpendInfra'], 'x', 0.005, 1, 0.005, note='A divisor in older versions (140 = 1/140).')
K('infra.maint_share', 'infra', 'Pool: share for upkeep', 'Part of the infrastructure pool that may be spent on upkeep each year; the rest is saved for building.', C(INFRA, 'Infra_SetFillInfra', 'INFRA_MAINTENANCE_BUDGET_FRACTION'), 4, 'Decides whether infrastructure is kept up.', ['Infra_Fill', 'Infra_*Size'], 'share', 0.02, 1, 0.01)
K('infra.decay', 'infra', 'Decay when upkeep is missing', 'Higher: infrastructure decays faster when goods or workers are missing. Both constants (rural: roads, irrigation, garrisons; urban: harbours, amenities, capitals).', [C(CENSUS, 'POP_Census.0017', f'INFRA_DECAY_BALANCE_FACTOR_{w}') for w in ('RURAL', 'URBAN')], 3, 'All infrastructure of the world.', ['Infra_*Size', 'Infra_*Decay'], 'x', 0.5, 20, 0.5)
INFRA_GOODS = {'Pathing': ('6', '10', '24', 'R'), 'Harbourage': ('23', '24', 'UL'), 'Amenities': ('24', '41', 'UL'), 'Irrigation': ('6', '10', 'R'), 'Capitol': ('24', '41', 'UL'), 'Garrison': ('22', '24', 'R')}
for slug, call, nm, imp in (('upkeep', 'Maint', 'upkeep', 4), ('cost', 'Build', 'building cost', 3)):
    K(f'infra.{slug}', 'infra', f'All infrastructure: {nm}', 'Factor on the goods and workers one unit needs ' + ('each year.' if slug == 'upkeep' else 'to be built.'), [L(INFM, f'Infra_GetCost{call}{t}', 'set_key', {'lhs': f'Infra_Cost{g}'}) for t, goods in INFRA_GOODS.items() for g in goods], imp, 'All provinces with infrastructure.', ['Infra_*Size', 'Infra_Fill', 'TN_SectorDmnd24'], 'x', 0.1, 10, 0.05, 'scale')
for t, nm, imp in (('Pathing', 'Roads', 3), ('Amenities', 'Amenities', 4), ('Irrigation', 'Irrigation', 3)):
    K(f'infra.goal.{t}', 'infra', f'{nm}: size of a level', 'Factor on the units each level needs. Higher: levels are harder to reach and to keep.', [L(INFM, f'Infra_GetGoal{t}', 'Infra_GetGoalHelper', {'type': t}, f'val{i}') for i in range(7)], imp, 'Changed in every infrastructure pass since 2025.', [f'Infra_{t}'], 'x', 0.1, 10, 0.05, 'scale')
K('infra.goal.other', 'infra', 'Harbours, capitals, garrisons: size of a level', 'Factor on the units each level needs.', [L(INFM, f'Infra_GetGoal{t}', 'Infra_GetGoalHelper', {'type': t}, f'val{i}') for t in ('Harbourage', 'Capitol', 'Garrison') for i in range(7)], 2, 'Changed together with the other goals.', ['Infra_Harbourage', 'Infra_Capitol', 'Infra_Garrison'], 'x', 0.1, 10, 0.05, 'scale')
K('infra.amenities_cap', 'infra', 'Amenities: people per level', 'Factor on how many residents each amenities level supports (3000 without, 15 000 at level 1, 2 million at level 7).', [L(INFM, 'Infra_GetAmenities_Cap', 'set_key', {'lhs': '$return$'}, all=True)], 4, 'Caps the size of every town.', ['RE_Total', 'Ideal_ResidentSize'], 'x', 0.1, 10, 0.05, 'scale')

# ---------------------------------------------------------------- tax
for slug, near, lab, desc, imp, lo, hi in (('land', 'TaxName=TaxLand', 'Land tax', 'Per cent of the income value of farms, forests, mines and fisheries taken at full funding.', 4, 0, 40), ('property', 'TaxName=TaxProp', 'Property tax', 'Per cent of the income value of commerce, workshops and learning taken at full funding.', 3, 0, 40), ('poll', 'TaxName=TaxPoll', 'Poll tax', 'Ducats per 1000 free people at full funding.', 4, 0, 60)):
    K(f'tax.{slug}', 'tax', f'{lab}: rate', desc + ' Higher: richer states and bigger armies, poorer classes.', L(PROV, 'Prov_DoTaxBU', 'set_key', {'lhs': 'Tax_TmpBase'}, near=near), imp, 'A main tax of the simulated states.', ['TaxD_Revenue', 'SF_SpendTax'], '%' if slug != 'poll' else 'ducats', lo, hi, 0.5)
K('tax.noble_dues', 'tax', 'Noble dues: rate', 'Factor on the dues nobles owe the crown (10 to 15 % by obligation level, +5 in the capital).', L(PROV, 'Tax_DoObligations', 'set_key', {'lhs': 'Tax_TmpBase'}, near='TaxName=TaxNoble', near_up=1, all=True), 3, 'Main income of feudal states.', ['TaxD_Revenue', 'NO_Wealth'], 'x', 0, 4, 0.05, 'scale')
K('tax.mana', 'tax', 'Power points spent on taxes', 'Factor on the share of their yearly power points simulated states put into collecting taxes and dues (20 % ADM, 22.5 % DIP, 25 % MIL). Higher: better funded taxes.', [C(TAXAI, 'Tax_ManaAI', f'DEFINE_AI_YEARLY_MANA_SPEND_BASE_RATIO_{p}') for p in ('ADM', 'DIP', 'MIL')], 4,
  'Taxes are only as good as their funding.', ['Tax_Cost*Rate', 'TaxD_Revenue'], 'x', 0, 4, 0.05, 'scale')

# ---------------------------------------------------------------- military
ARMY = ('1', '2', '5', '21', '22', '24', '41')
K('military.upkeep', 'military', 'Armies: goods for upkeep', 'Factor on all goods 1000 soldiers use each year. Higher: more demand for weapons and food, smaller armies for the same money.', [L(MIL, 'Military_GetMaint', 'set_key', {'lhs': f'$out${g}'}) for g in ARMY], 4, 'Every regiment in the world.', ['Mil_Maint*', 'TN_SectorDmnd22'], 'x', 0.1, 10, 0.05, 'scale')
K('military.ship_naval', 'military', 'Fleets: naval products', 'Factor on the naval products ships use (four ship types).', L(MIL, None, 'set_key', {'lhs': 'Mil_23'}, def_re='Military_Do(Transport|Galley|Light|Heavy)', nonzero=True, all=True), 3, 'Sets the size of the shipyards of the world; retuned in almost every naval pass.', ['TN_SectorDmnd23', 'TN_ProvPrc23'], 'x', 0.1, 10, 0.05, 'scale')
K('military.budget', 'military', 'Classes: money for their troops', 'Factor on the part of their wealth nobles, burghers and clans set aside for the troops they owe. Higher: bigger class armies, poorer elites.', L(MIL, 'Military_GetBudget', 'multiply_key', {'lhs': '$from$_MilBudget'}, hint=0.04, near='value=125', ord='last'), 4, 'Pays all noble, burgher and clan troops.', ['NO_MilBudget', 'NO_Wealth'], 'x', 0.005, 0.5, 0.005)
for e, nm in (('BU', 'State'),):
    K(f'military.cost.{e}', 'military', f'{nm} troops: cost', 'Factor on the cost of these troops. Higher: fewer of them.', L(API, 'Modi_MilCountry', 'set_key', {'lhs': f'Modi_Mil{e}Cost'}), 3, 'One army type.', [f'Modi_Mil{e}Cost'], 'x', 0.1, 4, 0.05)

# ---------------------------------------------------------------- promotion
K('promotion.noble_share', 'promotion', 'Nobles: share of the people', 'Part of a province\'s people that is noble in the long run. Start size is 80 % of it.', L(PROMO, 'Promotion_DeriveNobleRestingPoint', 'set_key', {'lhs': 'Tmp_1'}), 5, 'Nobles are the largest spenders. Three decimals only.', ['NO_Total', 'Ideal_NobleSize'], 'share', 0.001, 0.1, 0.001)
K('promotion.clergy_share', 'promotion', 'Clergy: share of the people', 'Part of a province\'s people that is clergy in the long run; also the start size.', L(PROMO, 'Promotion_DeriveClergyRestingPoint', 'set_key', {'lhs': 'Tmp_1'}), 4, 'Sets religious learning and church spending. Three decimals only.', ['CL_Total', 'Ideal_ClergySize'], 'share', 0.001, 0.05, 0.001)
K('promotion.burgher_start', 'promotion', 'Burghers: share of residents at the start', 'Part of a town\'s residents that starts as burghers, before trade bonuses.', L(SCLASS, 'StartUp_InitUpper', 'StartUp_InitUpperHelper', {'return': 'BG_Total'}, 'rate'), 4, 'Burghers bring commerce, so this shapes the first 15 iterations and beyond.', ['BG_Total', 'Building_Commercial'], 'share', 0.001, 0.05, 0.001)
K('promotion.burgher_speed', 'promotion', 'Burghers: yearly change', 'Part of the gap to their ideal number that burghers gain or lose each year, before needs and trade are weighed in.', [L(PROMO, f'Promotion_BG{d}', 'set_key', {'lhs': 'Tmp_3'}, ord=1) for d in ('Promotion', 'Demotion')], 3, 'Runs from iteration 15 on.', ['BG_Total', 'Building_Commercial'], 'share', 0.001, 0.2, 0.001)

# ---------------------------------------------------------------- startup
for c, imp in (('SF', 3), ('RE', 3), ('BG', 3), ('NO', 4), ('CL', 3)):
    K(f'startup.wealth.{c}', 'startup', f'Start wealth: {CLASSES[c].lower()}', 'Ducats per 1000 people this class starts with. The first 80 iterations pull wealth back towards it.', C(SCLASS, 'StartUp_CalcWealth', f'INIT_WEALTH_PER_CAPITA_{c}'), imp, 'Held for 80 iterations, then the simulation runs free.', [f'{c}_Wealth'], 'ducats', 0.5, 2000 if imp > 2 else 50, 0.5)
K('startup.wealth_all', 'startup', 'Start wealth: all classes', 'Factor on the start wealth of every class.', C(SCLASS, 'StartUp_CalcWealth', 'INIT_WEALTH_ALL_CLASSES_BALANCE_MULTIPLIER'), 4, 'Total money of the world at the start.', ['*_Wealth'], 'x', 0.1, 5, 0.05)
for i, (v, lab, desc) in enumerate(((15, 'Pacing: wealth fixed until', 'Up to this iteration every class is reset to its start wealth. Burgher promotion starts at 15 on its own.'), (26, 'Pacing: 1/2 anchor until', 'Up to this iteration wealth is the mean of its own value and the start value.'), (41, None, None), (61, None, None), (81, 'Pacing: free from', 'Up to this iteration a fifth of the start wealth is mixed in; afterwards classes keep only what they earn.')), 1):
    if not lab:
        continue  # the steps at 41 and 61 between them: raw numbers of POP_StartUp.007
    K(f'startup.pace{i}', 'startup', lab, desc, L(START, 'POP_StartUp.007', 'check_key', {'lhs': 'iter'}, acts='StartUp_SetWealth', ord=i), 3, 'Later: safer warm-up, less time to find the real balance.', ['*_Wealth'], 'iteration', 1, 300, 1)

# ---------------------------------------------------------------- start property
K('buildup.commercial', 'buildup', 'Commerce per 1000 burghers', 'Units of commerce at the start for every 1000 burghers.', L(SBUILD, 'StartUp_InitBuilding', 'multiply_key', {'lhs': 'Building_Commercial'}), 4, 'Commerce grows slowly afterwards.', ['Building_Commercial'], 'units', 5, 500, 1)
K('buildup.industrial', 'buildup', 'Workshops per 1000 residents', 'Units of workshops at the start for every 1000 residents.', L(SBUILD, 'StartUp_InitBuilding', 'multiply_key', {'lhs': 'Tmp_0'}, near='which=RE_Total', hint=1.75, ord=1), 4, 'Size of every town economy at the start.', ['Building_Industrial'], 'units', 0.1, 10, 0.05)
K('buildup.cottage', 'buildup', 'Peasants per unit of cottage industry', 'Factor on the peasants it takes for one unit of village craft at the start (17 000, in India 16 000). Higher: less cottage industry.', [L(SBUILD, 'StartUp_InitBuilding', 'divide_key', {'lhs': 'Tmp_0'}, hint=h) for h in (16, 17)] + [L(SPROD, 'StartUp_InitProduce', 'divide_key', {'lhs': 'Tmp_9'}, near='prod=38')], 3, 'All settled provinces.', ['Building_Industrial'], 'x', 0.1, 5, 0.05, 'scale')
K('buildup.farm_all', 'buildup', 'Farms: hands per unit, all', 'Divides the farms every province starts with. Higher: fewer farms at the start.', L(SBUILD, 'StartUp_InitBuilding', 'divide_key', {'lhs': 'Tmp_0'}, hint=0.4, near='which=Tmp_1'), 4, 'Farms of the whole world.', ['Building_Agriculture'], 'x', 0.05, 4, 0.01)

# ---------------------------------------------------------------- regional
for slug, w, nm, prev, imp in (('mena', 'continent=mena', 'Middle East, North and South Africa, Oceania', None, 4), ('europe', 'continent=europe', 'Europe, Russia, Persia, West Africa', None, 5), ('north_america', 'continent=north_america', 'North America', None, 2), ('asia', 'continent=asia', 'China, Japan, Southeast Asia', None, 5), ('india', 'continent=indian_continent', 'India', None, 5)):
    K(f'regional.crop_share.{slug}', 'regional', f'Crop farms at the start: {nm}', 'Share of the farmland that starts as crop farms; pastures, cash crops and the rest fill up later. Higher: more food early on.', L(SPROD, 'StartUp_InitProduce', 'multiply_key', {'lhs': 'Tmp_9'}, when=w, only_when=True, ord=1), imp, 'Together the regional crop shares are the start values changed most often.', ['Prod_S*Size', 'TN_ProvPrc1'], 'share', 0.02, 1, 0.005)
for slug, w, nm, imp in (('india', 'continent=indian_continent', 'India, Central America', 4), ('asia', 'superregion=southeast_asia_superregion', 'East and Southeast Asia', 4)):
    K(f'regional.farm_hands.{slug}', 'regional', f'Hands per farm unit at the start: {nm}', 'Peasants per unit of farms at the start. Higher: fewer farms for the same people.', L(SBUILD, 'StartUp_InitBuilding', 'divide_key', {'lhs': 'Tmp_0'}, when=w, near='which=SF_Total', ord='last'), imp, 'Farm count of the region at the start.', ['Building_Agriculture'], 'x', 0.2, 10, 0.05)
K('regional.farm_hands.rest', 'regional', 'Hands per farm unit at the start: everywhere else', 'The same for Europe, the Middle East and the rest.', L(SBUILD, 'StartUp_InitBuilding', 'divide_key', {'lhs': 'Tmp_0'}, hint=1.75, near='which=SF_Total', ord='last'), 4, 'Farm count of Europe and the Middle East.', ['Building_Agriculture'], 'x', 0.2, 10, 0.05)
for slug, w, nm, imp in (('europe', 'continent=europe', 'Europe and the Middle East', 4),):
    K(f'regional.forest.{slug}', 'regional', f'Forestry at the start: {nm}', 'Factor on the forestry a province starts with. Higher: more timber and fuel early on.', L(SBUILD, 'StartUp_InitBuilding', 'multiply_key', {'lhs': 'Building_Forestry'}, when=w), imp, 'Timber and fuel of the region.', ['Building_Forestry', 'TN_ProvPrc10'], 'x', 0.05, 5, 0.05)
K('regional.forest.all', 'regional', 'Forestry at the start: whole world', 'Forestry units per 1000 peasants before the regional factors.', L(SBUILD, 'StartUp_InitBuilding', 'multiply_key', {'lhs': 'Building_Forestry'}, ord=1), 3, 'Timber and fuel everywhere.', ['Building_Forestry'], 'x', 0.02, 4, 0.02)
for slug, w, sup, nm, imp in (('india_food', 'continent=indian_continent', '1', 'India: extra food per head', 5),):
    K(f'regional.demand.{slug}', 'regional', nm, 'Added to the demand factor (1) of every class in the region. Higher: people there want more and prices rise.', L(API, 'Modi_DemandProvince', 'change_key', {'lhs': f'Modi_ClassDemand{sup}'}, when=w), imp, 'Consumption of the region.', [f'TN_SectorDmnd{sup}'], 'x', 0, 2, 0.01)
K('regional.demand.europe_food', 'regional', 'Europe and Middle East: food per head', 'Factor on the food people there want.', L(API, 'Modi_DemandProvince', 'multiply_key', {'lhs': 'Modi_ClassDemand1'}, when='continent=europe'), 5, 'Food demand of a third of the world.', ['TN_SectorDmnd1', 'TN_ProvPrc1'], 'x', 0.2, 3, 0.01)
for slug, w, nm in (('asia', 'continent=asia', 'China'),):
    K(f'regional.land.{slug}', 'regional', f'Arable land: {nm}', 'Factor on the arable land of the region after all other rules.', L(SEFF, 'Startup_LandSizeBoosts', 'multiply_key', {'lhs': 'Land_Size'}, when=w, only_when=True, ord='last'), 5 if slug == 'asia' else 2, 'A hand correction of the land model: check again after the projection fix.', ['Land_Size'], 'x', 0.1, 4, 0.05)

# ---------------------------------------------------------------- growth
for p, nm in (('rBirth', 'birth'), ('rDeath', 'death')):
    K(f'growth.{nm}', 'growth', f'All classes: {nm} rate', f'Factor on the base {nm} rate of every class.', [L(GROWTH, 'Growth_GetBirthProv', 'Growth_GetBirth', {'class': c}, p) for c in CLASSES], 1, 'Runs once, in the final step.', ['*_Birth', '*_Total'], 'x', 0.1, 4, 0.05, 'scale')
