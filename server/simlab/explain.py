"""A scripted effect, trigger or event in plain words: the script as a tree of sentences and formulas.

Arithmetic on keys becomes formulas. Helper keys (Tmp_0 ...) are followed and put in where they are used, so
    set Tmp_0 = A, multiply Tmp_0 by B, add Tmp_0 to C        reads        C goes up by A x B
Everything is read, nothing is guessed: a statement without a rule of its own is shown with its own words.

Nodes (JSON): {t: 'say', s: [parts], line, quiet?}               a sentence; quiet: only a text for the player
              {t: 'math', key, of?, op: '='|'+'|'-'|'*'|'/', e: expression, line, helper?, result?, var?}
                                                                 helper: a scratch value, result: one the caller goes on with, var: a variable of the game, not a key
              {t: 'if', arms: [{c: condition | null, b: [nodes]}], line}
              {t: 'in', s: [parts], at: place, c?: condition, b: [nodes], loop?, line}      the same in another place, or for each of many
                                                                 dice: with a chance, or one of its blocks; shown: only shown to the player, not done
parts:        text, or {k: key, of?}, {d: definition}, {n: loc or name}
expression:   number, {k, of?}, [op, a, b], ['fn', name, a], {x: text}
condition:    ['and'|'or', ...], ['not', c], ['when', [[condition | null, condition], ...]] (the first that fits decides), ['cmp', a, '>='|'<'|'='|'!='|'>'|'<=', b], ['say', [parts]], ['in', [place], condition],
              ['some', n, [conditions], 'at least'|'fewer than'], ['count', what, n, op, condition | null], ['raw', script]: what has no words is shown as it is, never left out"""
import collections, functools, re

from .codemap import C_SCOPES, EVENTS, LOOP, OPS, P_SCOPES, PARAM, SAME, TAG, VAR_WRITE, WRITE, parse

HELPER = re.compile(r'(?:\w*_)?Tmp_?\w*\Z|(?:x|y|X|Y)diff\Z|(?:sqrt|exp|ln|calc|temp|inp|lt|logistic|math|e|k|t|err)(?:_\w+)?\Z')
VARIABLE = {'set_variable': '=', 'change_variable': '+', 'subtract_variable': '-', 'multiply_variable': '*', 'divide_variable': '/'}
FN = {'sqrt_effect': 'square root of', 'magnitude_effect': 'size without sign of', 'exp_effect': 'e to the power of', '_whole_part_effect': 'whole part of', '_fractional_part_effect': 'digits behind the point of'}
PLACE = {'owner': 'the owner', 'OWNER': 'the owner', 'controller': 'the controller', 'capital_scope': 'the capital', 'capital': 'the capital', 'CAPITAL': 'the capital', 'overlord': 'the overlord', 'emperor': 'the emperor', 'EMPEROR': 'the emperor', 'ROOT': 'the starting place',
         'FROM': 'the place it came from', 'AAA': 'the world (AAA)', 'colonial_parent': 'the mother country', 'home_trade_node': 'the home trade node', 'location': 'the place of the unit', 'sea_zone': 'the sea next to it'}
LISTS = {'province': 'every province', 'country': 'every country', 'owned_province': 'every province the country owns', 'neighbor_province': 'every neighbouring province', 'neighbor_country': 'every neighbour', 'subject_country': 'every subject', 'ally': 'every ally',
         'trade_node_member_province': 'every province of the trade node', 'core_province': 'every core province', 'state_province': 'every province of the state', 'known_country': 'every known country', 'trade_node': 'every trade node', 'area': 'every province of the area'}
# effects and triggers of the game with one value: {v} = its value
EFFECT = {'set_province_flag': 'Set the province flag {v}', 'clr_province_flag': 'Clear the province flag {v}', 'set_country_flag': 'Set the country flag {v}', 'clr_country_flag': 'Clear the country flag {v}', 'set_global_flag': 'Set the global flag {v}', 'clr_global_flag': 'Clear the global flag {v}',
          'remove_province_modifier': 'Take away the province modifier {n}', 'remove_country_modifier': 'Take away the country modifier {n}', 'save_event_target_as': 'Remember this place as {v}', 'save_global_event_target_as': 'Remember this place everywhere as {v}',
          'clear_global_event_target': 'Forget the remembered place {v}', 'add_stability': 'Change stability by {v}', 'add_prestige': 'Change prestige by {v}', 'add_treasury': 'Change the treasury by {v} ducats', 'add_legitimacy': 'Change legitimacy by {v}', 'add_adm_power': 'Change administrative power by {v}',
          'add_dip_power': 'Change diplomatic power by {v}', 'add_mil_power': 'Change military power by {v}', 'change_culture': 'Change the culture to {v}', 'change_religion': 'Change the religion to {v}', 'add_base_tax': 'Change base tax by {v}', 'add_base_production': 'Change base production by {v}', 'add_base_manpower': 'Change base manpower by {v}',
          'add_building': 'Build {n}', 'remove_building': 'Remove the building {n}', 'change_trade_goods': 'Change the trade good to {v}', 'add_corruption': 'Change corruption by {v}', 'add_devastation': 'Change devastation by {v}', 'add_inflation': 'Change inflation by {v}', 'add_army_tradition': 'Change army tradition by {v}',
          'add_local_autonomy': 'Change local autonomy by {v}', 'add_unrest': 'Change unrest by {v}', 'cede_province': 'Give the province to {p}', 'kill_ruler': 'The ruler dies', 'log': None, 'picture': None}
TRIGGER = {'has_province_flag': 'the province flag {v} is set', 'has_country_flag': 'the country flag {v} is set', 'has_global_flag': 'the global flag {v} is set', 'has_province_modifier': 'the province has the modifier {n}', 'has_country_modifier': 'the country has the modifier {n}', 'has_building': 'the province has the building {n}',
           'owned_by': 'the owner is {p}', 'controlled_by': 'the controller is {p}', 'tag': 'the country is {p}', 'exists': 'the country {p} exists', 'religion': 'the religion is {v}', 'religion_group': 'the religion group is {v}', 'culture': 'the culture is {v}', 'culture_group': 'the culture group is {v}', 'primary_culture': 'the main culture is {v}',
           'has_reform': 'the government has the reform {n}', 'government': 'the government is {v}', 'has_idea': 'the country has the idea {n}', 'has_idea_group': 'the country has the idea group {n}', 'full_idea_group': 'the idea group {n} is complete', 'technology_group': 'the technology group is {v}', 'province_id': 'the province is number {v}',
           'area': 'it lies in the area {n}', 'region': 'it lies in the region {n}', 'superregion': 'it lies in {n}', 'continent': 'it lies in {n}', 'has_terrain': 'the terrain is {v}', 'has_climate': 'the climate is {v}', 'has_winter': 'the winter is {v}', 'trade_goods': 'the trade good is {v}', 'has_institution': 'the institution {n} has arrived',
           'has_dlc': 'the DLC {v} is active', 'is_year': 'the year is {v} or later', 'is_month': 'the month is {v} or later (0 = January)', 'years_of_peace': 'peace has lasted {v} years or longer', 'num_of_cities': 'the country has {v} cities or more', 'total_development': 'development is {v} or more', 'stability': 'stability is {v} or more',
           'treasury': 'the treasury holds {v} ducats or more', 'prestige': 'prestige is {v} or more', 'legitimacy': 'legitimacy is {v} or more', 'owns': 'the country owns province {v}', 'owns_core_province': 'the country owns its core province {v}', 'has_disaster': 'the disaster {n} is running', 'is_religion_enabled': 'the religion {n} exists', 'had_country_flag': None, 'has_government_attribute': 'the government has the attribute {v}', 'war_with': 'it is at war with {p}', 'alliance_with': 'it is allied with {p}', 'is_subject_of': 'it is a subject of {p}'}
YES = {'ai': ('the computer plays the country', 'a person plays the country'), 'always': ('always', 'never'), 'is_city': ('it is a city', 'it is not a city'), 'is_capital': ('it is the capital', 'it is not the capital'), 'is_at_war': ('the country is at war', 'the country is at peace'), 'is_sea': ('it is sea', 'it is land'),
       'is_wasteland': ('it is wasteland', 'it is not wasteland'), 'has_port': ('it has a port', 'it has no port'), 'is_colony': ('it is a colony', 'it is not a colony'), 'is_overseas': ('it is overseas', 'it is not overseas'), 'is_subject': ('the country is a subject', 'the country is no subject'), 'is_empty': ('nobody owns it', 'somebody owns it'),
       'is_state': ('it is part of a state', 'it is no part of a state'), 'is_part_of_hre': ('it is part of the Empire', 'it is no part of the Empire'), 'is_nomad': ('it is a nomad country', 'it is no nomad country'), 'exists': ('the country exists', 'the country does not exist'), 'is_emperor': ('it is the emperor', 'it is not the emperor')}
TRIGGER |= {'controls': 'the country controls {p}', 'capital': 'the capital is {p}', 'owns_or_non_sovereign_subject_of': 'the country or a subject without sovereignty owns {p}', 'owns_or_vassal_of': 'the country or a vassal owns {p}', 'owns_or_subject_of': 'the country or a subject owns {p}',
            'has_discovered': '{p} is discovered', 'advisor_exists': 'the advisor number {v} is alive', 'same_trade_node_as': 'it lies in the same trade node as {p}'}
# from a country the province is named, from a province the country: a core on Paris, a core of France
LAND = {'add_core': ('Give a core to {p}', 'Give the country a core on {p}'), 'remove_core': ('Take away the core of {p}', 'Take away the core on {p}'), 'add_claim': ('Give a claim to {p}', 'Give the country a claim on {p}'), 'remove_claim': ('Take away the claim of {p}', 'Take away the claim on {p}'),
        'add_permanent_claim': ('Give a permanent claim to {p}', 'Give the country a permanent claim on {p}'), 'add_territorial_core': ('Give a territorial core to {p}', 'Give the country a territorial core on {p}'), 'remove_territorial_core': ('Take away the territorial core of {p}', 'Take away the territorial core on {p}'),
        'is_core': ('it is a core of {p}', 'the country has a core on {p}'), 'is_claim': ('it is a claim of {p}', 'the country has a claim on {p}'), 'is_permanent_claim': ('it is a permanent claim of {p}', 'the country has a permanent claim on {p}'), 'is_territorial_core': ('it is a territorial core of {p}', 'the country has a territorial core on {p}')}
OFF = ['say', ['never: switched off (always = no)']]
MANY = re.compile(r'(?!(?:add|set|remove|change|clr|has|create|is|num|every|random|any|all)_)(?:\w*_)?(?:area|region|group|superregion|continent|provinces|node)(?:_\d+)?\Z|(?:sr|cont|tradenode)_\w+\Z')
ALWAYS, NEVER = ['say', ['always']], ['say', ['never']]
FLIP = {'>=': '<', '<': '>=', '=': '!=', '!=': '=', '>': '<=', '<=': '>'}


def raw(k, v):
    """a statement in the words of the script, in one line"""
    if isinstance(v, list):
        return f'{k} = {{ ' + ' '.join(raw(a, b) for a, b, _ in v) + ' }' if k else '{ ' + ' '.join(raw(a, b) for a, b, _ in v) + ' }'
    return str(k) if v is None else f'{k} = {v}'


def plural(word):
    """every province the country owns -> provinces the country owns"""
    w = word.replace('every ', '', 1)
    for a, b in (('province', 'provinces'), ('country', 'countries'), ('neighbour', 'neighbours'), ('subject', 'subjects'), ('ally', 'allies'), ('trade node', 'trade nodes')):
        if re.search(rf'\b{a}\b', w):
            return re.sub(rf'\b{a}\b', b, w, count=1)
    return w


def words(name):
    return re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', name).replace('_', ' ').strip()


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def show(v):
    return int(v) if v == int(v) else round(v, 6)


def calc(op, a, b):
    """a and b as expressions -> one expression, numbers worked out"""
    n, m = (x if isinstance(x, (int, float)) else None for x in (a, b))
    if n is not None and m is not None and (op in '+-' or n in (0, 1, -1) or m in (0, 1, -1)) and (op != '/' or m):           # 11 x 0.666 stays: these are the numbers of the script
        return show({'+': n + m, '-': n - m, '*': n * m, '/': n / m if op == '/' else 0}[op])
    if op in '+-' and m == 0 or op in '*/' and m == 1:
        return a
    if op in '*/' and m and isinstance(a, list) and a[0] in ('*', '/') and len(a) == 3 and isinstance(a[2], (int, float)) and a[2]:
        x, y = a[2] if a[0] == '*' else 1 / a[2], m if op == '*' else 1 / m
        if 0 < x < 1 < y:                               # x 0.001 x 1000: the game keeps 3 decimals, so this cuts them off
            return ['fn', {0.001: 'whole number of', 0.01: 'cut to 1 decimal:', 0.1: 'cut to 2 decimals:'}[round(x, 3)], a[1]] if abs(x * y - 1) < 1e-9 and round(x, 3) in (0.001, 0.01, 0.1) else [op, a, b]
    if op == '+' and n == 0 or op == '*' and n == 1:
        return b
    if op == '*' and (n == 0 or m == 0):
        return 0
    if op in '+-' and m is not None and m < 0:
        return ['-' if op == '+' else '+', a, show(-m)]
    if op == '*' and n is not None and m is None:
        return ['*', b, a]
    if op == '+' and n is not None and m is None:
        return ['+', b, a]
    return [op, a, b]


def size(e):
    return 1 + sum(map(size, e[1:])) if isinstance(e, list) else 1


class Place(str):
    """a place by its words. Two places with the same words may differ, the id tells them apart"""
    id = ''

    def __new__(cls, label, parent=None):
        x = super().__new__(cls, label)
        x.id = label if parent is None else f'{parent.id} > {label}'
        return x


GROUPS = {'region': 'every province of its region', 'area': 'every province of its area', 'superregion': 'every province of its superregion', 'continent': 'every province of its continent', 'regiongroup': 'one province of every region', 'srgroup': 'one province of every superregion',
          'contgroup': 'one province of every continent', 'tradenode_centers': 'the main province of every trade node'}
CASES = {'random_list', 'trigger_switch'}         # 10 = { ... } in them is a weight or a value, not province 10
OWNED = 'province the country owns'
FIXED = {'FROM', 'AAA', 'emperor', 'EMPEROR'}                    # the same place wherever they are asked
ROOT_WORDS = Place('the place the event runs in (ROOT)')
BEFORE, BEFORE_THAT = Place('the place it is called from'), Place('the place before that')


class Explain:
    def __init__(self, keys, defs, touches, name_of=None, args=None, scopes='', roots=''):
        """keys: names of all keys; defs: name -> kind of scripted effects, triggers, events; touches(name) -> (keys it reads, keys it writes) with everything it calls;
        name_of(word) -> text of the game or None; args: the arguments of the call that is shown; scopes: letters of the kinds of place it is started in, roots: those of the event behind it (codemap)"""
        self.keys, self.defs, self.touches, self.args = keys, defs, touches, args or {}
        self.name_of = name_of or (lambda w: None)
        self.helper = lambda k: bool(HELPER.match(k or ''))
        self.travels, self.left, self.at_line, self.words = set(), set(), {}, {}
        self.root = True                                # ROOT is the place where this starts
        self.start = {'p': 'this province', 'c': 'this country'}.get(scopes.replace('?', ''), 'this place')
        self.scopes, self.roots, self.root_place = set(scopes) - {'?'}, set(roots) - {'?'}, ROOT_WORDS
        self.every = False                              # tools/explain_check.py: all helpers count as results

    # ---- small things
    def sub(self, x):
        return PARAM.sub(lambda m: self.args.get(m[1], m[0]), x) if x and '$' in x else x

    def pid(self, st):
        self.words[st[-1].id] = str(st[-1])
        return st[-1].id

    def may_be_same(self, a, b):
        """two places that could be one: not a province and a country, not a place and its owner"""
        for x, y in ((a, b), (b, a)):
            if x.startswith(y + ' > ') and x[len(y) + 3:] in PLACE.values():
                return False
        kind = [self.kind(self.words[p]) for p in (a, b)]
        return '?' in kind or kind[0] == kind[1]

    @staticmethod
    def kind(place):
        """p or c, ? if the words do not tell"""
        return 'c' if TAG.match(place) else next((k for k, w in (('p', ('province', 'capital', 'sea', 'node')), ('c', ('country', 'owner', 'controller', 'overlord', 'emperor', 'subject', 'ally', 'neighbour'))) if any(x in place for x in w)), '?')

    def meant(self, v, st):
        """a value in words: a place that is named by a scope word, or a name of the game"""
        if v and self.is_place(v) and not v.isdigit() and not TAG.match(v):
            return str(self.where(v, st)[-1])
        return self.named(v)

    def ref(self, key, at, here):
        """a key at another place gets the words of the place"""
        r = {'k': key}
        if at != self.pid(here):
            r['of'] = self.words[at]
        return r

    def where(self, word, st):
        """the way to a place after a scope word. PREV is where the script was before, also inside PREV = { }"""
        if word in ('PREV', 'Prev', 'prev'):
            return (*st, st[-2] if len(st) > 1 else BEFORE)
        if word == 'PREV_PREV':
            return (*st, st[-3] if len(st) > 2 else BEFORE_THAT)
        if word in ('THIS', 'This'):
            return st
        if word == 'ROOT':
            return (*st, st[0] if self.root else self.root_place)
        if word in ('owner', 'OWNER') and st[-1].endswith(OWNED) and len(st) > 1:
            return (*st, st[-2])                        # the owner of a province the country owns is that country
        if word in PLACE:
            return (*st, Place(PLACE[word], None if word in FIXED else st[-1]))
        if word.startswith('event_target:'):
            return (*st, Place(words(word[13:])))
        return (*st, Place(f'province {word}' if word.isdigit() else word if TAG.match(word) else words(word)))

    def named(self, v):
        t = self.name_of(v)
        return {'n': v, 'text': t} if t and t != v else {'n': v}

    def fill(self, text, v, st=None):
        out = []
        for p in re.split(r'(\{[vnp]\})', text):
            if p == '{v}':
                out.append('that of ' + self.where(v, st or (Place(self.start),))[-1] if self.is_place(v) and not v.isdigit() else {'n': v})
            elif p == '{n}':
                out.append('that of ' + self.where(v, st or (Place(self.start),))[-1] if self.is_place(v) and not v.isdigit() and not TAG.match(v) else self.named(v))
            elif p == '{p}':
                here = st or (Place(self.start),)
                at = self.where(v, here)[-1] if self.is_place(v) and not TAG.match(v) else None
                if at is None:
                    out.append(self.named(v))
                else:                                       # owned_by = PREV, and PREV is a province: the same owner
                    out.append(('that of ' if re.search(r'\b(owner|controller) is $', text.split('{p}')[0]) and self.kind(at) == 'p' and not v.isdigit() else '') + at)
            elif p:
                out.append(p)
        return out

    def flat(self, v):
        for k, x, line in v:
            if k and k.startswith('[['):
                p = k[2:-1]
                if (p.lstrip('!') in self.args) != p.startswith('!'):
                    yield from self.flat(x)
                elif not p.startswith('!'):
                    self.left.add(p)
            else:
                yield self.sub(k), self.sub(x) if isinstance(x, str) else x, line

    # ---- values
    def value(self, a, st, env, own):
        """the right side of `lhs = K which = X` or `value = N`"""
        w, v = a.get('which'), a.get('value')
        if w is None:
            n = num(v)
            return show(n) if n is not None else {'x': v or '?'}
        if w in self.keys or '$' in w or not self.is_place(w):             # a key that does not exist is one, too
            return self.look(w, st, env, st)
        at = self.where(w, st)
        return self.look(own, at, env, st)

    def look(self, key, at, env, here):
        at = self.pid(at)
        return env[at, key] if (at, key) in env else {'k': key, 'at': at}

    def final(self, e, here):
        """places of an expression as seen from here"""
        if isinstance(e, list):
            return [e[0], *(self.final(x, here) if not isinstance(x, str) else x for x in e[1:])]
        if isinstance(e, dict) and 'at' in e:
            return self.ref(e['k'], e['at'], here)
        return e

    # ---- conditions
    def cond(self, body, st, env):
        out, items, n = [], list(self.flat(body)), 0
        while n < len(items):
            k, v, _ = items[n]
            n += 1
            if k in ('if', 'else_if', 'else') and isinstance(v, list):
                arms = [(k, v)]
                while n < len(items) and items[n][0] in ('else_if', 'else') and isinstance(items[n][1], list):
                    arms.append(items[n][:2])
                    n += 1
                c = ALWAYS
                for k, v in reversed(arms):
                    limit = [(None, x, 0) for a, x, _ in self.flat(v) if a == 'limit' and isinstance(x, list)]
                    then = self.cond([x for x in self.flat(v) if x[0] != 'limit'], st, env) or ALWAYS
                    c = then if k == 'else' else self.either(self.cond(limit, st, env) or ALWAYS, then, c)
            else:
                c = self.one(k, v, st, env)
            if c:
                out.append(c)
        if NEVER in out:
            return NEVER
        out = [c for c in out if c != ALWAYS] or out[:1]
        return out[0] if len(out) == 1 else ['and', *out] if out else None

    def either(self, c, then, other):
        """if c: then, else: other"""
        if c in (ALWAYS, NEVER):
            return then if c == ALWAYS else other
        if then == other:
            return then
        if other == NEVER:
            return c if then == ALWAYS else ['and', c, then]
        if then == NEVER:
            return self.neg(c) if other == ALWAYS else ['and', self.neg(c), other]
        if other == ALWAYS:
            return ['or', self.neg(c), then]
        if then == ALWAYS:
            return ['or', c, other]
        return ['when', [[c, then], *(other[1] if other[0] == 'when' else [[None, other]])]]

    def neg(self, c):
        if c in (ALWAYS, NEVER):
            return NEVER if c == ALWAYS else ALWAYS
        if c[0] == 'cmp':
            return ['cmp', c[1], FLIP[c[2]], c[3]]
        if c[0] == 'not':
            return c[1]
        if c[0] == 'some':
            return [*c[:3], 'fewer than' if c[3] == 'at least' else 'at least']
        if c[0] == 'count':
            return [*c[:3], FLIP[c[3]], c[4]]
        return ['not', c]

    def one(self, k, v, st, env):
        if k in (None, 'tooltip', 'text', 'log', 'custom_tooltip') and not isinstance(v, list):
            return None
        if k in ('AND', 'and', 'limit', 'custom_trigger_tooltip', 'hidden_trigger', 'trigger') or k is None:
            return self.cond(v, st, env)
        if k in ('OR', 'or'):
            out = [c for a, b, _ in self.flat(v) for c in (self.one(a, b, st, env),) if c]
            if ALWAYS in out:
                return ALWAYS
            out = [c for c in out if c != NEVER] or out[:1]
            return out[0] if len(out) == 1 else ['or', *out] if out else None
        if k in ('NOT', 'not'):
            out = [c for a, b, _ in self.flat(v) for c in (self.one(a, b, st, env),) if c]
            return self.neg(out[0]) if len(out) == 1 else ['and', *map(self.neg, out)] if out else None
        if k in ('check_key', 'is_key_equal') and isinstance(v, list):
            a = {x: y for x, y, _ in self.flat(v)}
            left, right = self.look(a.get('lhs') or '?', st, env, st), self.value(a, st, env, a.get('lhs'))
            if k == 'check_key' and right == 0.001:
                return ['cmp', self.final(left, st), '>', 0]
            return ['cmp', self.final(left, st), '>=' if k == 'check_key' else '=', self.final(right, st)]
        if k in self.defs:
            c = ['say', [{'d': k}, *self.with_args(v, st, env)]]
            return ['not', c] if v == 'no' else c
        if k in YES and v in ('yes', 'no'):
            return ['say', [YES[k][v == 'no']]]
        if isinstance(v, str) and k in LAND:
            return ['say', self.fill(LAND[k][self.on_land(v, st)], v, st)]
        if k == 'province_id' and isinstance(v, str) and self.is_place(v) and not v.isdigit():
            return ['say', ['it is ' + self.where(v, st)[-1]]]
        if k == 'has_institution' and isinstance(v, str) and self.kind(st[-1]) == 'c':
            return ['say', ['the country has embraced the institution ', self.named(v)]]
        if TRIGGER.get(k) and isinstance(v, str):
            return ['say', self.fill(TRIGGER[k], v, st)]
        if k in ('check_variable', 'is_variable_equal') and isinstance(v, list):
            left, right = self.variables(v, st)
            return ['cmp', {'x': left}, '>=' if k == 'check_variable' else '=', right]
        if k == 'calc_true_if' and isinstance(v, list):
            n, out = 0, []
            for a, b, _ in self.flat(v):
                if a == 'amount':
                    n = show(num(b)) if num(b) is not None else b
                elif isinstance(b, list) and (a or '').startswith('all_') and self.loops(a) and len(self.others(v, 'amount')) == 1:        # counts the places, not the conditions
                    word = LISTS.get(self.loops(a)[1], 'every ' + words(self.loops(a)[1]))
                    return ['count', plural(word), n or next((show(num(y)) for x, y, _ in self.flat(v) if x == 'amount' and num(y) is not None), 1), '>=', self.cond(b, (*st, Place(word.replace('every', 'that', 1), st[-1])), env)]
                elif c := self.one(a, b, st, env):
                    out.append(c)
            return ['some', n, out, 'at least']
        if isinstance(v, list) and k.endswith('_with'):
            kind = 'province' if 'province' in k else 'country'
            inner = [x for x in self.flat(v) if x[0] not in ('value', 'percentage')]
            n = next((y for x, y, _ in self.flat(v) if x in ('value', 'percentage')), None)
            what = re.sub(r'^(num|percentage) of ', '', words(k[:-5]))
            return ['count', what + (' (share)' if any(x[0] == 'percentage' for x in self.flat(v)) else ''), show(num(n)) if num(n) is not None else n or 1, '>=', self.cond(inner, (*st, Place(f'that {kind}', st[-1])), env)]
        if isinstance(v, list):
            m = self.loops(k)
            if m:
                word = LISTS.get(m[1], 'every ' + words(m[1]))
                return ['in', [word.replace('every', 'any' if k.startswith('any') else 'every', 1)], self.cond(v, (*st, Place(word.replace('every', 'that', 1), st[-1])), env)]
            if self.is_place(k):
                at = self.where(k, st)
                return ['in', [at[-1]], self.cond(v, at, env)]
            inside = self.others(v, 'type')
            asks = any(isinstance(b, list) or a in self.defs or a in YES or a in TRIGGER or a in LAND for a, b, _ in inside)
            if asks and (k in GROUPS or MANY.match(k)):
                every = any(a == 'type' and b == 'all' for a, b, _ in self.flat(v))
                return ['in', [GROUPS.get(k, 'every province of ' + words(k)).replace('every', 'every' if every else 'any', 1)], self.cond(inside, (*st, Place('that province', st[-1])), env)]
            if any(isinstance(b, list) for _, b, _ in self.flat(v)):
                return ['raw', self.sub(raw(k, v))[:600]]
            return ['say', [words(k), *self.listed(v, st)]]
        if v in ('yes', 'no'):
            return ['say', [words(k) + (': no' if v == 'no' else '')]]
        n = num(v)
        return ['say', [f'{words(k)} is {v} or more']] if n is not None else ['say', [f'{words(k)}: ', self.meant(v, st)] if v else [words(k)]]

    def others(self, v, *but):
        return [x for x in self.flat(v) if x[0] not in but]

    def on_land(self, v, st):
        """is `v` of add_core = v a province?"""
        return v.isdigit() or not TAG.match(v) and self.kind(st[-1]) == 'c'

    def listed(self, v, st):
        """: a b, c d  of a statement with several values, in their order and with every repetition"""
        out = []
        for a, b, _ in self.flat(v):
            if a and isinstance(b, str):
                x = self.meant(b, st) if self.is_place(b) and not b.isdigit() and not TAG.match(b) else b
                out.append(f'{", " if out else ": "}{words(a)} {x}')
        return out

    def with_args(self, v, st, env):
        if not isinstance(v, list):
            return []
        out = []
        for a, b, _ in self.flat(v):
            if a and isinstance(b, str):
                out += [' (' if not out else ', ', words(a) + ' = ', {'k': b} if b in self.keys else {'d': b} if b in self.defs else b]
        return [*out, ')'] if out else []

    # ---- effects
    def writes_in(self, body, st, out=None):
        """(place, key) that a block may change, calls included"""
        out = set() if out is None else out
        for k, v, _ in self.flat(body):
            if k == 'tooltip':
                continue
            if k in CASES and isinstance(v, list):
                for _, b, _ in self.flat(v):
                    if isinstance(b, list):
                        self.writes_in(b, st, out)
                continue
            if isinstance(v, list) and (k in WRITE or k in VAR_WRITE or k in FN):
                name = 'lhs' if k in WRITE else 'key' if k in VAR_WRITE else 'which'
                lhs = next((b for a, b, _ in self.flat(v) if a == name), None)
                if lhs:
                    out.add((self.pid(st), lhs))
            elif k in self.defs:
                out |= {(self.pid(st), x) for x in (*self.touches(k)[1], *self.passed(v))}
            elif isinstance(v, list):
                self.writes_in(v, self.where(k, st) if self.is_place(k) else (*st, Place('x', st[-1])) if self.goes(k, v) else st, out)
        return out

    def passed(self, v):
        return [b for _, b, _ in self.flat(v) if isinstance(b, str) and b in self.keys] if isinstance(v, list) else []

    @staticmethod
    def is_place(k):
        return bool(k) and k not in SAME and (k in PLACE or k in C_SCOPES or k in P_SCOPES or k in ('PREV', 'THIS', 'PREV_PREV') or k.startswith('event_target:') or k.isdigit() or bool(re.fullmatch(r'[A-Z][A-Z0-9]{2}', k)) and k not in ('AND', 'NOT'))

    @staticmethod
    def loops(k):
        return LOOP.match(k or '') if k not in ('random_list', 'random_events') else None

    def many(self, k, st):
        """(words for all the places a block goes through, the way to one of them)"""
        m = self.loops(k)
        word = LISTS.get(m[1], 'every ' + words(m[1])) if m else GROUPS.get(k, 'every province of ' + words(k))
        return word, (*st, Place(word.replace('every', 'that', 1) if m else 'that province', st[-1]))

    def goes(self, k, v):
        """a block for each of many places: every_owned_province, or the name of a region, a group of provinces ..."""
        return bool(self.loops(k)) or bool(k) and k not in SAME and k not in self.defs and k not in EVENTS and k not in ('random', 'random_list', 'trigger_switch') and (any(isinstance(y, list) for _, y, _ in self.flat(v)) or bool(MANY.match(k)))

    def variables(self, v, st):
        """(name, value) of set_variable = { which = A value = 1 | which = B }"""
        w, n = [y for x, y, _ in self.flat(v) if x == 'which'], next((y for x, y, _ in self.flat(v) if x == 'value'), None)
        right = {'x': n or '?'} if num(n) is None else show(num(n))
        if len(w) > 1:
            right = {'x': f'{w[0]} of {self.where(w[1], st)[-1]}' if self.is_place(w[1]) else w[1]}
        return (w or ['?'])[0], right

    def settle(self, env, changed, st, out, line):
        """before `changed` is written: helpers that are among it or whose value names one of it become lines"""
        names = {k for _, k in changed}
        self.spill(env, {x for x, e in env.items() if x in changed or self.names(e) & names}, st, out, line)

    def names(self, e):
        return set().union(*map(self.names, e[1:])) if isinstance(e, list) else {e['k']} if isinstance(e, dict) and 'k' in e else set()

    def reads_in(self, body, out=None):
        out = set() if out is None else out
        for k, v, _ in self.flat(body):
            if k in self.defs:
                out |= {*self.touches(k)[0], *self.passed(v)}
            elif isinstance(v, list):
                if k in WRITE or k in ('check_key', 'is_key_equal'):
                    a = {x: y for x, y, _ in self.flat(v)}
                    if WRITE.get(k) != '=':
                        out.add(a.get('lhs'))
                    w = a.get('which')
                    if w:
                        out.add(w if w in self.keys else a.get('lhs'))
                elif k in FN:
                    out |= set(self.passed(v))
                else:
                    self.reads_in(v, out)
        return out

    def needed(self, item, live):
        """keys whose value from before the statement is still read, when `live` are those read after it"""
        k, v, _ = item
        if WRITE.get(k) == '=' and isinstance(v, list):
            a = {x: y for x, y, _ in self.flat(v)}
            lhs, w = a.get('lhs'), a.get('which')
            if lhs not in self.travels:
                live = live - {lhs}
            return live | ({w if w in self.keys else lhs} if w else set())
        if k in ('if', 'else_if', 'else', 'hidden_effect') and isinstance(v, list):
            inner = live
            for x in reversed([x for x in self.flat(v) if x[0] != 'limit']):
                inner = self.needed(x, inner)
            return live | inner | self.reads_in([(a, b, 0) for a, b, _ in self.flat(v) if a == 'limit'])
        more = self.reads_in([(k, v, 0)])
        return live if more <= live else live | more

    def abroad(self, body, away=False, out=None):
        """keys that are used in another place than where the block stands"""
        out = set() if out is None else out
        for k, v, _ in self.flat(body):
            if k in WRITE or k in ('check_key', 'is_key_equal'):
                a = {x: y for x, y, _ in self.flat(v)} if isinstance(v, list) else {}
                if away or a.get('which') and a['which'] not in self.keys:
                    out |= {a.get('lhs'), a.get('which')}
            elif k in CASES and isinstance(v, list):
                for _, b, _ in self.flat(v):
                    if isinstance(b, list):
                        self.abroad(b, away, out)
            elif isinstance(v, list):
                self.abroad(v, away or self.is_place(k) or self.goes(k, v), out)
        return out

    def spill(self, env, names, st, out, line):
        """helpers something else is going to read become lines of their own. A line that needs the old value of a helper stands before the line that changes it"""
        here, todo = self.pid(st), {x for x in names if x in env}
        while True:                                     # what stays in env must not name a helper that gets a new value here
            more = {x for x, e in env.items() if x not in todo and any(self.has(e, {'k': k, 'at': at}) for at, k in todo)}
            if not more:
                break
            todo |= more
        while todo:
            free = [x for x in sorted(todo) if not any(self.has(env[y], {'k': x[1], 'at': x[0]}) for y in todo if y != x)]
            at, k = x = (free or sorted(todo))[0]
            if not free:                                # two helpers that swap: the old value of one is kept under another name
                out.append({'t': 'math', 'key': k + '_before', 'op': '=', 'e': self.final({'k': k, 'at': at}, st), 'line': line, 'helper': True})
                for y in todo - {x}:
                    env[y] = self.swap(env[y], {'k': k, 'at': at}, {'k': k + '_before', 'at': here})
            todo.discard(x)
            e = env.pop(x)
            if e != {'k': k, 'at': at}:
                node = {'t': 'math', 'key': k, 'op': '=', 'e': self.final(e, st), 'line': self.at_line.get(x, line), 'helper': True}
                if at != here:
                    node['of'] = self.words[at]
                out.append(node)

    def swap(self, e, old, new):
        return new if e == old else [e[0], *(x if isinstance(x, str) else self.swap(x, old, new) for x in e[1:])] if isinstance(e, list) else e

    def chains(self, body):
        """the statements of a block. `else` may also stand inside its `if` (the older way to write it): it is put behind it"""
        out = []
        for k, v, line in self.flat(body):
            if k in ('if', 'else_if') and isinstance(v, list):
                own, inner, before = [], [], None
                for x in self.flat(v):
                    (inner if x[0] in ('else', 'else_if') and isinstance(x[1], list) and before not in ('if', 'else_if') or inner and x[0] in ('else', 'else_if') and before == 'moved' else own).append(x)
                    before = 'moved' if inner and inner[-1] is x else x[0]
                if inner:
                    out.append((k, own, line))
                    out += self.chains(inner)
                    continue
            out.append((k, v, line))
        return out

    @staticmethod
    def delay(a):
        """days = 30 random = 10: in 30 to 40 days"""
        n, r = num(a.get('days')) or 0, num(a.get('random')) or 0
        return [f' in {show(n)} to {show(n + r)} days'] if r else [f' in {show(n)} days'] if n else [f' in {a["days"]} days'] if a.get('days') not in (None, '0') else []

    def block(self, body, st, env, live=frozenset()):
        here = self.pid(st)
        out, wait = [], None             # wait: [key, expression, starts from its old value, line] of a key that is still being worked out
        items, rest = self.chains(body), None

        def after(n):
            """keys that are read from statement n on"""
            nonlocal rest
            if rest is None or len(rest) != len(items) + 1:
                rest = [live]
                for x in reversed(items):
                    rest.append(self.needed(x, rest[-1]))
                rest.reverse()
            return rest[n]

        def flush():
            nonlocal wait
            if not wait:
                return
            key, e, line = wait
            wait = None
            old = {'k': key, 'at': here}
            op, x = '=', e
            if isinstance(e, list) and len(e) == 3 and e[1] == old and not self.has(e[2], old):
                op, x = e[0], e[2]
            elif isinstance(e, list) and e[0] in '+-':              # K + a - b ...
                parts, cur = [], e
                while isinstance(cur, list) and len(cur) == 3 and cur[0] in ('+', '-') and cur != old:
                    parts.append((cur[0], cur[2]))
                    cur = cur[1]
                if cur == old and not any(self.has(p, old) for _, p in parts):
                    parts.reverse()
                    x, first = None, parts[0][0]
                    for s, p in parts:
                        x = p if x is None else calc(s if first == '+' else {'+': '-', '-': '+'}[s], x, p)
                    op = first
            if op != '=' or x != old:
                out.append({'t': 'math', 'key': key, 'op': op, 'e': self.final(x, st), 'line': line})

        def within(body, at, changed, line, own=False):
            """the lines of a block that runs perhaps, or often: what it leaves in helpers is written down at its end. own: it runs again and again"""
            inner, later = dict(env), after(n) | (self.reads_in(body) if own else frozenset())
            nodes = self.block(body, at, inner, later)
            self.spill(inner, {x for x in changed if x in inner and x[1] in later}, at, nodes, line)
            return nodes

        def forget(changed):
            for x in changed:
                env.pop(x, None)

        def limit(b, at, known):
            c = [(None, x, 0) for a, x, _ in self.flat(b) if a == 'limit' and isinstance(x, list)]
            return self.cond(c, at, known) if c else None

        bare = lambda b, *but: [x for x in self.flat(b) if x[0] not in ('limit', *but)]
        n = 0
        while n < len(items):
            k, v, line = items[n]
            n += 1
            line += 1
            many = isinstance(v, list)
            if many and (k in WRITE or k in VAR_WRITE or k in FN and any(a == 'which' and b for a, b, _ in self.flat(v))):
                a = {x: y for x, y, _ in self.flat(v)}
                key = a.get('lhs' if k in WRITE else 'key' if k in VAR_WRITE else 'which') or '?'
                if not self.helper(key) and not (wait and wait[0] == key):
                    flush()
                    self.settle(env, {(here, key)}, st, out, line)
                op = WRITE.get(k) or VAR_WRITE.get(k) or '='
                if k == 'export_to_key':
                    flush()
                    who = a.get('who')
                    e = {'x': words((a.get('value') or '?').split(':')[-1]) + (f' ({"modifier" if (a.get("value") or "").startswith("modifier:") else "of the game"})') + (f' of {self.where(who, st)[-1] if self.is_place(who) else words(who)}' if who else '')}
                elif k in VAR_WRITE:
                    e = {'x': a.get('var') or '?'}
                elif k in FN:
                    if wait and wait[0] != key:
                        flush()
                    e = ['fn', FN[k], wait[1] if wait else self.look(key, st, env, st)]
                else:
                    e = self.value(a, st, env, key)
                    if wait and self.has(e, {'k': wait[0], 'at': here}):       # its new value stands in a line of its own first
                        flush()
                if self.helper(key):
                    twins = {x for x in env if x[1] == key and x[0] != here and self.may_be_same(x[0], here)}
                    if twins:                                               # another name, perhaps for the same place: its value is not known any more
                        self.spill(env, twins, st, out, line)
                        forget(twins)
                        if k in WRITE and k != 'export_to_key':             # what stands in these lines now has its new value
                            e = self.value(a, st, env, key)
                    env[here, key] = e if op == '=' else calc(op, self.look(key, st, env, st), e)
                    self.at_line[here, key] = line
                    if size(env[here, key]) > 40:
                        self.spill(env, {(here, key)}, st, out, line)
                else:
                    old = wait[1] if wait else {'k': key, 'at': here}
                    wait = [key, e if op == '=' else calc(op, old, e), line if not wait else wait[2]]
                    if op == '=' and self.has(e, {'k': key, 'at': here}):
                        flush()
                continue
            flush()
            if k is None:
                if many:
                    out += self.block(v, st, env, after(n))
                continue
            if k in ('if', 'else_if', 'else', 'while') and many:
                chain = [(k, v, line)]
                while k in ('if', 'else_if') and n < len(items) and items[n][0] in ('else_if', 'else') and isinstance(items[n][1], list):
                    chain.append((items[n][0], items[n][1], items[n][2] + 1))
                    n += 1
                off = lambda b: any(a == 'limit' and isinstance(x, list) and any(p == 'always' and q == 'no' for p, q, _ in x) for a, x, _ in b)        # written into the script, not decided by an argument
                first = [None if kind == 'else' else OFF if off(b) else limit(b, st, {}) or ALWAYS for kind, b, _ in chain]
                chain = [x for x, c in zip(chain, first) if c != NEVER]        # decided by the arguments of the call
                if not chain:
                    continue
                if first[0] == ALWAYS and k != 'while' or len(chain) == 1 and chain[0][0] == 'else':
                    items[n:n] = bare(chain[0][1])
                    rest = None
                    continue
                changed = set().union(*(self.writes_in(bare(b), st) for _, b, _ in chain))
                self.settle(env, changed, st, out, line)                       # before the conditions are read: they stand behind these lines
                if k == 'while':
                    forget(changed)
                arms = [{'c': None if kind == 'else' else OFF if off(b) else limit(b, st, env) or ALWAYS, 'b': within(bare(b), st, changed, ln, k == 'while')} for kind, b, ln in chain]
                forget(changed)
                while arms and not arms[-1]['b']:
                    arms.pop()
                if arms:
                    out.append({'t': 'while' if k == 'while' else 'if', 'arms': arms, 'line': line})
                continue
            if k in self.defs and k not in EVENTS:
                reads, writes = self.touches(k)
                args = set(self.passed(v))
                self.settle(env, {(here, x) for x in (*writes, *args)}, st, out, line)
                self.spill(env, {(here, x) for x in reads if (here, x) in env}, st, out, line)
                forget({(here, x) for x in (*writes, *args)})
                out.append({'t': 'say', 's': [{'d': k}, *self.with_args(v, st, env)], 'line': line, 'call': 1})
                continue
            if k in EVENTS:
                a = {x: y for x, y, _ in self.flat(v)} if many else {'id': v}
                i = a.get('id') or '?'
                out.append({'t': 'say', 's': ['Start the event ', {'d': i} if i in self.defs else i, *self.delay(a)], 'line': line, 'call': 1})
                continue
            if many and k in ('hidden_effect', 'effect', 'immediate', 'after', 'AND', 'custom_tooltip'):
                out += self.block(v, st, env, after(n))
                continue
            if many and k == 'tooltip':
                nodes = self.block(v, st, dict(env))
                if nodes:
                    out.append({'t': 'in', 's': ['Only shown to the player, not done here'], 'at': st[-1], 'b': nodes, 'line': line, 'shown': 1})
                continue
            if many and self.is_place(k):
                at = self.where(k, st)
                c = limit(v, at, env)
                if c:
                    changed = self.writes_in(bare(v), at)
                    self.settle(env, changed, st, out, line)
                    c = limit(v, at, env)
                    nodes = within(bare(v), at, changed, line)
                    forget(changed)
                else:
                    nodes = self.block(bare(v), at, env, after(n))
                if nodes:
                    out.append({'t': 'in', 's': ['In ' + at[-1]], 'at': at[-1], **({'c': c} if c else {}), 'b': nodes, 'line': line})
                continue
            if many and self.goes(k, v):
                m = self.loops(k)
                word, at = self.many(k, st)
                one = m and not k.startswith('every')
                say = 'For one random ' + word.replace('every ', '', 1) if one else 'For ' + word
                changed = self.writes_in(bare(v), at)
                self.settle(env, changed, st, out, line)                       # what the loop changes outside of itself is not known afterwards
                forget(changed)
                c, nodes = limit(v, at, env), within(bare(v), at, changed, line, not one)
                if nodes:
                    out.append({'t': 'in', 's': [say], 'at': at[-1], **({'c': c} if c else {}), 'b': nodes, 'line': line, 'loop': 1})
                continue
            if k in ('random', 'random_list') and many:
                a = {x: y for x, y, _ in self.flat(v) if isinstance(y, str)}
                blocks = [(None, v, line)] if k == 'random' else [(w, b, ln + 1) for w, b, ln in self.flat(v) if isinstance(b, list)]
                changed = set().union(*(self.writes_in(bare(b, 'chance', 'modifier', 'trigger'), st) for _, b, _ in blocks))
                self.settle(env, changed, st, out, line)
                def odds(b):
                    """what the chance depends on: c = only possible if, more = [[factor, condition]]"""
                    c = self.cond([(None, x, 0) for q, x, _ in self.flat(b) if q == 'trigger' and isinstance(x, list)], st, env)
                    more = [[next((y for x, y, _ in self.flat(m) if x == 'factor'), '1'), self.cond([x for x in self.flat(m) if x[0] != 'factor'], st, env)] for q, m, _ in self.flat(b) if q == 'modifier' and isinstance(m, list)]
                    return {**({'c': c} if c else {}), **({'more': more} if more else {})}
                arms = [(w, within(bare(b, 'chance', 'modifier', 'trigger'), st, changed, ln), ln, odds(b)) for w, b, ln in blocks]
                forget(changed)
                if k == 'random':
                    out.append({'t': 'in', 's': [f'With a chance of {a.get("chance", "?")} %'], 'at': st[-1], **{x: y for x, y in arms[0][3].items() if x == 'more'}, 'b': arms[0][1], 'line': line, 'dice': 1})
                else:
                    out.append({'t': 'in', 's': ['One of these by chance'], 'at': st[-1], 'b': [{'t': 'in', 's': [f'{w} parts of the chance' + ('' if b else ': nothing')], 'at': st[-1], **more, 'b': b, 'line': ln} for w, b, ln, more in arms], 'line': line, 'dice': 1})
                continue
            if k == 'trigger_switch' and many:
                on = next((y for x, y, _ in self.flat(v) if x == 'on_trigger'), '?')
                blocks = [(w, b, ln + 1) for w, b, ln in self.flat(v) if isinstance(b, list)]
                changed = set().union(*(self.writes_in(b, st) for _, b, _ in blocks))
                self.settle(env, changed, st, out, line)
                arms = [{'c': None if w == 'fallback' else self.one(on, w, st, env), 'b': within(b, st, changed, ln)} for w, b, ln in blocks]
                forget(changed)
                out.append({'t': 'if', 'arms': arms, 'line': line})
                continue
            if k in VARIABLE and many:
                name, e = self.variables(v, st)
                out.append({'t': 'math', 'key': name, 'op': VARIABLE[k], 'e': e, 'line': line, 'var': 1})
                continue
            if many:
                a = {x: y for x, y, _ in self.flat(v) if isinstance(y, str)}
                if k in ('add_province_modifier', 'add_country_modifier', 'add_permanent_province_modifier', 'add_ruler_modifier', 'extend_province_modifier', 'extend_country_modifier'):
                    d = num(a.get('duration'))
                    out.append({'t': 'say', 's': ['Give the ' + ('province' if 'province' in k else 'country') + ' the modifier ', self.named(a.get('name') or '?'), '' if d is None or d < 0 else f' for {show(d)} days'], 'line': line})
                    continue
                if any(isinstance(y, list) for _, y, _ in self.flat(v)):
                    out.append({'t': 'raw', 's': self.sub(raw(k, v))[:600], 'line': line})
                    continue
                out.append({'t': 'say', 's': [words(k).capitalize(), *self.listed(v, st)], 'line': line})
                continue
            if k in ('custom_tooltip', 'tooltip') and v:
                out.append({'t': 'say', 's': ['Shows the text ', self.named(v)], 'line': line, 'quiet': 1})
                continue
            if k in LAND and v:
                out.append({'t': 'say', 's': self.fill(LAND[k][self.on_land(v, st)], v, st), 'line': line})
                continue
            if k in EFFECT:
                if EFFECT[k]:
                    out.append({'t': 'say', 's': self.fill(EFFECT[k], v or '', st), 'line': line})
                continue
            if v is not None:
                out.append({'t': 'say', 's': [words(k).capitalize() + ('' if v == 'yes' else ': '), *([] if v == 'yes' else [self.meant(v, st)])], 'line': line})
        flush()
        return out

    def has(self, e, ref):
        return e == ref or isinstance(e, list) and any(self.has(x, ref) for x in e[1:])

    def begin(self, body, event):
        """where it starts, and whether ROOT is that place: in an event always, in an effect when both share a key"""
        self.travels = self.abroad(body)
        if not event and self.scopes and self.roots and not self.scopes & self.roots:            # runs in a province, the event in a country
            self.root, kind = False, {'p': 'province', 'c': 'country'}.get(''.join(self.roots))
            if kind:
                self.root_place = Place(f'the {kind} the event runs in (ROOT)')
            return (Place(self.start),)
        self.root = event or bool(self.under_root(body, False) & self.under_root(body, True))
        return (Place(self.start),)

    def under_root(self, body, want, now=False, top=True, out=None):
        """helpers used in ROOT = { } (want) or right where the block stands"""
        out = set() if out is None else out
        for k, v, _ in self.flat(body):
            if not isinstance(v, list):
                continue
            if k in WRITE or k in ('check_key', 'is_key_equal'):
                a = {x: y for x, y, _ in self.flat(v)}
                if a.get('which') == 'ROOT' and want or (now if want else top):
                    out |= {x for x in (a.get('lhs'), a.get('which') if a.get('which') in self.keys else None) if self.helper(x)}
            else:
                away = self.is_place(k) or self.goes(k, v)
                self.under_root(v, want, k == 'ROOT' or now and not away, top and not away, out)
        return out

    def effect(self, body, name=None, event=False):
        env, st = {}, self.begin(body, event)
        mine = {k for _, k in self.writes_in(body, st) if self.helper(k)}
        given = {x for x in self.args.values() if x in mine}
        results = mine if self.every else mine & (given | (self.touches.results(name) if name and hasattr(self.touches, 'results') else set()) | (mine - self.reads_in(body)))
        out = self.block(body, st, env, frozenset(results))
        done = len(out)
        self.spill(env, {x for x in env if x[1] in results and (self.every or env[x] != 0)}, st, out, 0)
        for x in out[done:]:
            x['result'] = 1
        return out

    def trigger(self, body, event=False):
        c, st = None, self.begin(body, event)
        if any(k == 'always' and v == 'no' for k, v, _ in body) and (rest := [x for x in body if x[0] != 'always']):          # what it would ask if it were not switched off
            c = self.cond(rest, st, {})
            return ['and', OFF, *(c[1:] if c[0] == 'and' else [c])] if c and c not in (ALWAYS, NEVER) else OFF
        return self.cond(body, st, {})

    def odds(self, body, st=None):
        """[[factor, condition]] of the modifiers of a chance: ai_chance, mean_time_to_happen, random_list"""
        st = st or (Place(self.start),)
        return [[next((y for x, y, _ in self.flat(m) if x == 'factor'), '1'), self.cond(self.others(m, 'factor'), st, {})] for q, m, _ in self.flat(body) if q == 'modifier' and isinstance(m, list)]


def toucher(d):
    """a function: name -> (keys it reads, keys it writes), with everything it calls. d: a code map"""
    reads, writes, calls = collections.defaultdict(set), collections.defaultdict(set), collections.defaultdict(set)
    names = [k[0] for k in d['keys']]
    for i, k, op, _, _ in d['touch']:
        (reads if op == 'r' else writes)[i].add(names[k])
        if op not in 'r=':
            reads[i].add(names[k])
    for a, b, _ in d['calls']:
        if d['items'][b][1] != 'event':                 # an event runs later or by itself
            calls[a].add(b)
    at = {}
    for i, x in enumerate(d['items']):
        at.setdefault(x[0], i)

    @functools.lru_cache(maxsize=None)
    def f(name):
        r, w, seen, todo = set(), set(), set(), [at[name]] if name in at else []
        while todo:
            i = todo.pop()
            if i not in seen:
                seen.add(i)
                r |= reads[i]
                w |= writes[i]
                todo += calls[i]
        return frozenset(r), frozenset(w)

    callers = collections.defaultdict(set)
    for a, b, _ in d['calls']:
        callers[b].add(a)

    @functools.lru_cache(maxsize=None)
    def results(name):
        """keys that those who call it, or what they call besides, read by themselves"""
        i = at.get(name)
        near = {x for c in callers.get(i, ()) for x in (c, *calls[c])} - {i}
        far = {k for x in near for k in f(d['items'][x][0])[0] if not re.match(r'(Public|PublicHelper)?_?Tmp_?\d', k)}        # Tmp_0 and the like are used by everybody for something else
        return frozenset(far).union(*(reads[x] for x in near))
    f.results = results
    return f


def body_of(text, name, kind):
    """the tree of one definition of a file"""
    tree, _ = parse(text)
    for k, v, line in tree:
        if not isinstance(v, list):
            continue
        if kind == 'event':
            if k in EVENTS and next((b for a, b, _ in v if a == 'id'), None) == name:
                return v, line
        elif kind == 'decision':
            for a, b, ln in v:
                if a == name and isinstance(b, list):
                    return b, ln
        elif kind in ('interface', 'text'):
            if next((b for a, b, _ in v if a == 'name'), None) == name:
                return v, line
        elif k == name:
            return v, line
    return None, 0


def about(x, body):
    """what makes an event an event: when it comes, once, hidden"""
    a = {k: v for k, v, _ in x.flat(body) if isinstance(v, str)}
    wait = next((v for k, v, _ in body if k == 'mean_time_to_happen' and isinstance(v, list)), [])
    t = next((f'{v} {k}' for k, v, _ in x.flat(wait) if k in ('years', 'months', 'days') and isinstance(v, str)), None)
    when = 'Only when something starts it' if a.get('is_triggered_only') == 'yes' else f'By chance, about every {t}' if t else 'By chance'
    more = x.odds(wait) if a.get('is_triggered_only') != 'yes' else []
    return {'when': when, **({'more': more} if more else {}), **{q: True for q, p in (('once', 'fire_only_once'), ('hidden', 'hidden')) if a.get(p) == 'yes'}}


def sections(x, body, kind, name=None):
    """[(title, nodes or condition)] of a definition"""
    if kind == 'trigger':
        return [{'title': 'True when', 'c': x.trigger(body)}]
    if kind == 'effect':
        return [{'title': '', 'b': x.effect(body, name)}]
    out, names = [], {'potential': 'Offered when', 'allow': 'Possible when', 'trigger': 'Happens when', 'immediate': 'At once', 'effect': 'What it does', 'after': 'Afterwards', 'on_monthly': 'Every month', 'on_start': 'When it starts', 'on_end': 'When it ends', 'can_start': 'Can start when', 'can_stop': 'Stops when'}
    for k, v, line in x.flat(body):
        if not isinstance(v, list):
            continue
        if k in ('potential', 'allow', 'trigger', 'can_start', 'can_stop'):
            c = x.trigger(v, True)
            if c:
                out.append({'title': names[k], 'c': c, 'line': line + 1})
        elif k in names:
            out.append({'title': names[k], 'b': x.effect(v, None, True), 'line': line + 1})
        elif k == 'option':
            label = next((b for a, b, _ in x.flat(v) if a == 'name'), None)
            t = [b for a, b, _ in x.flat(v) if a == 'trigger' and isinstance(b, list)]
            c = x.trigger(t[0], True) if t else None
            ai = next((next((q for p, q, _ in x.flat(b) if p in ('factor', 'base')), None) for a, b, _ in x.flat(v) if a == 'ai_chance' and isinstance(b, list)), None)
            out.append({'title': 'Choice', **({'ai': show(num(ai))} if num(ai) is not None else {}), **({'aiMore': more} if (more := [m for a, b, _ in x.flat(v) if a == 'ai_chance' and isinstance(b, list) for m in x.odds(b)]) else {}), 'name': x.named(label) if label else None, **({'c': c} if c else {}), 'b': x.effect([q for q in x.flat(v) if q[0] not in ('name', 'trigger', 'ai_chance', 'highlight', 'goto')], None, True), 'line': line + 1})
        elif k == 'text' and kind == 'text':
            t = [b for a, b, _ in x.flat(v) if a == 'trigger' and isinstance(b, list)]
            c = x.trigger(t[0], True) if t else None
            label = next((b for a, b, _ in x.flat(v) if a == 'localisation_key'), None)
            out.append({'title': 'Shows', 'name': x.named(label) if label else None, **({'c': c} if c else {}), 'line': line + 1})
    if not out:
        out = [{'title': '', 'b': x.effect(body, None, True)}]
    return out


# ---- as plain text, for the command line and for agents
def expression(e, strong=0):
    if isinstance(e, (int, float)):
        return f'{e:.6f}'.rstrip('0').rstrip('.') if isinstance(e, float) else str(e)
    if isinstance(e, dict):
        return e['x'] if 'x' in e else e['k'] + (f" of {e['of']}" if 'of' in e else '')
    if e[0] == 'fn':
        return f'{e[1]} ({expression(e[2])})'
    n = 1 if e[0] in '+-' else 2
    s = f"{expression(e[1], n)} {e[0]} {expression(e[2], n + (e[0] in '-/'))}"
    return f'({s})' if n < strong else s


def parts(s):
    return ''.join(x if isinstance(x, str) else x.get('d') or x.get('k') or x.get('text') or x.get('n') or '?' for x in s)


def condition(c):
    if not c:
        return 'always'
    if c[0] in ('and', 'or'):
        return '(' + f' {c[0]} '.join(map(condition, c[1:])) + ')'
    if c[0] == 'not':
        return 'not ' + condition(c[1])
    if c[0] == 'cmp':
        return f'{expression(c[1])} {c[2]} {expression(c[3])}'
    if c[0] == 'some':
        return f'{c[3]} {c[1]} of (' + '; '.join(map(condition, c[2])) + ')'
    if c[0] == 'count':
        return f'number of {c[1]} {c[3]} {c[2]}' + (f' where {condition(c[4])}' if c[4] else '')
    if c[0] == 'raw':
        return f'[{c[1]}]'
    if c[0] == 'when':
        return '(' + '; '.join((f'if {condition(a)}: ' if a else 'otherwise: ') + condition(b) for a, b in c[1]) + ')'
    return f'{parts(c[1])}: {condition(c[2])}' if c[0] == 'in' else parts(c[1])


def lines(nodes, deep=0):
    for n in nodes:
        t = f"{n['line']:>6}  " + '  ' * deep
        if n['t'] == 'math':
            yield f"{t}{'(result) ' if n.get('result') else '(helper) ' if n.get('helper') else ''}{n['key']}{' of ' + n['of'] if n.get('of') else ''} {'=' if n['op'] == '=' else n['op'] + '='} {expression(n['e'])}"
        elif n['t'] == 'say':
            yield t + parts(n['s'])
        elif n['t'] == 'raw':
            yield f"{t}[{n['s']}]"
        elif n['t'] == 'in':
            yield f"{t}{parts(n['s'])}{', if ' + condition(n['c']) if n.get('c') else ''}{''.join(f', x {f} if {condition(c)}' for f, c in n.get('more', ()))}:"
            yield from lines(n['b'], deep + 1)
        else:
            for i, a in enumerate(n['arms']):
                yield t + (('while ' if n['t'] == 'while' else 'if ') if not i else 'else if ' if a['c'] else 'else') + (condition(a['c']) if a['c'] else '') + ':'
                yield from lines(a['b'], deep + 1)


assert OPS                                              # the reader of codemap and this file share one grammar
