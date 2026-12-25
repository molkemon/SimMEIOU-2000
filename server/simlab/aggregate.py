"""How the provinces of an area, a region, a country ... combine for one key: one rule for tables, series, comparisons, CSV,
the command line and the web app.

  sum    amounts (people, goods, money, buildings): added up
  mean   prices, shares, per-head values, levels, multipliers: the mean weighted by another key, the one the value is "per".
         A class's fulfilment counts by the people of that class, a price by the people who pay it, a fill rate by the demand.
         Estate power and loyalty follow MEIOU's own national averages (Nat_MainHelper): by development, loyalty only where the
         estate has power. (Provinces of trade companies count a tenth there; at the start nobody has one, so this is left out.)
  none   identifiers, coordinates, choices: no meaningful value for a group

Several seeds: every seed is worked out completely by itself, provinces combined and formulas applied, and the median over the seeds
comes last. A median of means, never a mean of medians. The difference between two runs is the difference of these medians, so that
A, B and B - A fit together; whether it is more than dice is judged from the single seeds (ensembles.py). The web app keeps to the same
order: it gets groups ready made from /table and /series, and for formulas the single seeds (`seeds=1`).

A person may ask for something else than the rule of the key: sum, mean (the rule's weights, else people), plain (every province counts
the same), median or max of the provinces that have a value.

Checked against the committed sim 2c42b6ff6: over the provinces, a sum key grows with population, a mean key does not
(tests/test_aggregate.py repeats this where such data is there). The first rule that fits a name decides."""
import re
from dataclasses import dataclass

PEOPLE = 'Class_Total'
GOOD = r'(?P<g>\d+)'
CLASS = r'(?P<c>SF|NM|RE|NO|BG|CL|LT|BU|TR)'
SECTOR = r'(?P<s>Agriculture|Forestry|Extraction|Fishery|Commercial|Industrial|Academic|Resources|Building)'
LAYER = r'(?P<l>Rural|Urban|Notables|Total)'

RULES = [(re.compile(p + r'\Z'), *r) for p, *r in (
    # identifiers and choices
    (r'(\w*_)?Tmp(_?\w*)', 'none'),
    (r'(ID|S_ID|Coord|pv_prev|TN_Pass|Construct|LandInt|UI|CH|Char|Post_S\d+Owner|CE_BestId).*', 'none'),
    (r'(Prod_S\d+|MN_S\d+|TN_SectorScore|TN_SectorTrade|TN_SectorTV|TN_River|Concern_(Urbs|Diversions|Consultation|Welfare)|.*Date|POP_Year|Current_Year|iter)', 'none'),
    # estates: MEIOU's national averages
    (r'Prov_(?P<c>NO|BG|CL|TR|BU)Loy(Change)?', 'mean', 'Dev_Total', 'Prov_{c}Pow'),
    (r'Prov_(NO|BG|CL|TR|BU)Pow\w*', 'mean', 'Dev_Total'),
    # prices, trade
    (r'TN_ProvPrc(Rec)?\d+', 'mean', PEOPLE),
    (r'TN_ProvFill' + GOOD, 'mean', 'TN_ProvDmnd{g}'),
    (r'TN_SectorSpend' + GOOD, 'mean', 'TN_SectorDmnd{g}'),
    (r'TN_SectorEarn' + GOOD, 'mean', 'TN_SectorSply{g}'),
    (r'pan_\w*(pop|deaths)\w*', 'sum'),
    (r'pan_\w+', 'mean', PEOPLE),
    (r'(pv_ce(_pre)?|pv_CEauto|local_autonomy)', 'mean', PEOPLE, 'Modi_AutonomyNO'),                # only land somebody owns: there it is at least 1
    (r'(Tariff_Rate\d+|TN_Subsistence(Disp)?|Post_\w*Influence|Sector_ScoreDisp|CE_\w+|export)', 'mean', PEOPLE),
    # people: per head, shares, fulfilment
    (r'Class_' + LAYER + r'(FillLifeC|WealthPC|WealthPP)', 'mean', 'Class_{l}'),
    (r'Class_(Rural|Urban|Notables)R', 'mean', PEOPLE),
    (r'Class_P(R|NM|UL|NO|BG|CL|LT)', 'mean', PEOPLE),
    (CLASS + r'_(Ratio|Layer)', 'mean', PEOPLE),
    (CLASS + r'_(Fill\w+|Lit(Rec)?|Edu|Mood\w*|WealthP[PC]|Freedom|MPPerc|Relation\w+)', 'mean', '{c}_Total'),
    (CLASS + r'_(DirectFill\d+|BudgetFulfil)', 'mean', '{c}_Total'),
    (CLASS + r'_SpendTaxR', 'mean', '{c}_Income'),
    (CLASS + r'_MPTaxR', 'mean', '{c}_MP'),
    (r'(?P<c>\w+?)_MP(?P<d>SF|NM|RE|NO|BG|CL)(Maint)?Skill\w*', 'mean', '{c}_MP{d}Cur'),
    (r'(pop_share|pop_level|Growth_\w+|POP_DeathFactor|Unrest_\w+|Plague_(Resistance|SpawnChance|Sanitation|Factors)\d*|LHMA)', 'mean', PEOPLE),
    (r'MN_S\d+(?P<l>Rur|Urb|Not|Tot)P', 'mean', 'Class_{l}'),                                   # Rur -> Rural ...: see LONG
    (r'(MN_S\d+(INF|ENT|(Rur|Urb|Not|Tot)?_Var|Rural|Urban|Notables)|MN_(Rel|Tol)_\d+|MN_Autonomy\w*|Concern_\w+|Stat_(Lit|Edu|Temp))', 'mean', PEOPLE),
    # industry and property
    (r'Prod_S(?P<g>\d+)(Soph|Throughput|ThroughputD|IncomeD|DmndB\w*|SplyB\d*)', 'mean', 'Prod_S{g}Size'),
    (r'Prod_S(?P<g>\d+)ProfitPerc', 'mean', 'Prod_S{g}Spend'),
    (r'Prod(?P<l>[TRUE])_(Soph|Throughput)', 'mean', 'Prod{l}_Size'),
    (r'Prod(?P<l>[TRUE])_ProfitPerc', 'mean', 'Prod{l}_Spend'),
    (r'Prod_Fill' + SECTOR, 'mean', 'Building_{s}'),
    (r'Prod_Fill\w+', 'mean', PEOPLE),
    (CLASS + r'_Prp' + SECTOR, 'mean', 'Building_{s}'),
    (r'Building_' + SECTOR + r'Fill', 'mean', 'Building_{s}Max'),
    (r'Building_' + SECTOR + r'(Wage|Cost\d*)', 'mean', 'Building_{s}'),
    (r'(StatePropertyPercCap|SkillCapIndu\d+)', 'mean', PEOPLE),
    # state, taxes, army
    (r'Admin_Effic(Change|Rest)?(?P<l>Uni|Dir|Ind)', 'mean', 'Admin_Demand{l}'),
    (r'Tax_CostProp' + SECTOR, 'mean', 'Building_{s}'),
    (r'Tax_Cost\w+', 'sum'),
    (r'Tax_Effic(?P<l>Uni|Dir|Ind)', 'mean', 'Admin_Demand{l}'),
    (r'(Admin_(Wage|Hire|Base\w+|Reach)|Tax_\w+(Rate|Burden)|Tax_AdminEffic|Crpt_\w+|State_Crpt\w*|Admin_EfficReach)', 'mean', PEOPLE),
    (r'(Mil_(CostMaint|CostBuild|Fill|\w+Share|\w+Type)|Loot_(Rate|Effic))', 'mean', PEOPLE),
    # infrastructure: levels, not sizes
    (r'Infra_(Pathing|Harbourage|Amenities|Irrigation|Capitol|Courthouse|Garrison)(Decay|Nomad|Silk|Goal|(Size|Goal)Cost\d*)?', 'mean', PEOPLE),
    (r'Infra_Fill', 'mean', 'Infra_Spend'),
    # land: temperatures, rain, soil and what a unit of land yields, by usable land
    (r'Land_(Size|Forest|Usuable|Resource|Fish|HMA)', 'sum'),
    (r'Land_P(Port|Sea|Size|Rad)', 'none'),
    (r'Land_\w+', 'mean', 'Land_Size'),
    # modifiers: multipliers, except what each province adds
    (r'Modi_Merchant(Base|FromTradeCenter)', 'sum'),
    (r'(Modi|Privilege|Rights|Pol|Scaling|Desire)_\w+', 'mean', PEOPLE),
    # what is left: names that say it
    (r'\w*(Ratio|Perc|PerCap|Rate|Price|Prc|Skill|Effic|Share|Average|Scalar|Multi|FundPer)', 'mean', PEOPLE),
)]
RULES = [(p, *(list(r) + [None, None])[:3]) for p, *r in RULES]
AVERAGE = re.compile(r'Building_\w+IncomeAverage\Z')                    # the income of recent years, an amount
LONG = {'Rur': 'Rural', 'Urb': 'Urban', 'Not': 'Notables', 'Tot': 'Total'}


@dataclass(frozen=True)
class Rule:
    agg: str = 'sum'                # sum, mean, none
    weight: str = None              # key the mean is weighted by; None = every province counts the same
    only: str = None                # provinces count only where this key is at least 1

    def fields(self):
        return {'agg': self.agg, **({'weight': self.weight} if self.weight else {}), **({'only': self.only} if self.only else {})}

    def needs(self):
        return [k for k in (self.weight, self.only) if k]


SUM, NONE = Rule(), Rule('none')
HOWS = ('sum', 'mean', 'plain', 'median', 'max')


def rule(key, known=None):
    """the Rule of a key. `known` = names the version has: a weight it does not have falls back to the population"""
    if AVERAGE.match(key):
        return SUM
    if m := re.match(r'(Census_S\d+\.)(.+)', key):                       # the numbers of earlier years, each with its own weights
        r = rule(m[2])
        return Rule(r.agg, r.weight and (m[1] + r.weight if known is None or m[1] + r.weight in known else PEOPLE), None)
    for pattern, agg, weight, only in RULES:
        if m := pattern.match(key):
            part = {k: LONG.get(v, v) for k, v in m.groupdict().items()}
            weight, only = (x and x.format(**part) for x in (weight, only))
            if known is not None:
                weight = weight if weight in known else PEOPLE if PEOPLE in known else None
                only = only if only in known else None
            return Rule(agg, weight if agg == 'mean' else None, only)
    return SUM


def chosen(how, key, known=None):
    """the rule for a request: how = None or one of HOWS"""
    own = rule(key, known)
    if how is None or how == own.agg:
        return own
    return {'sum': SUM, 'plain': Rule('mean'), 'median': Rule('median'), 'max': Rule('max'), 'mean': Rule('mean', PEOPLE if known is None or PEOPLE in known else None)}[how]


class Chooser:
    """key -> Rule for one request, and what was used in the end (a weight that was not recorded has a stand-in): {key: text}"""

    def __init__(self, how=None, known=None):
        self.how, self.known, self.used = how, known, {}

    def __call__(self, key):
        return chosen(self.how, key, self.known)

    def weights(self, key, load):
        """(aggregation, weight column, column it needs to be at least 1); load(key) = the column or None"""
        r = self(key)
        weight, by = None, None
        for k in dict.fromkeys((r.weight, PEOPLE)) if r.weight else ():
            if (weight := load(k)) is not None:
                by = k
                break
        only = load(r.only) if r.only else None
        self.used[key] = r.agg if r.agg != 'mean' else f"mean by {by}" + (f' where {r.only} >= 1' if only is not None else '') if by else 'plain mean'
        return r.agg, weight, only
