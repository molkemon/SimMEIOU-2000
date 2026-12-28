"""The code map of one MEIOU version: every key, who writes and who reads it and in which scope, and which effect, trigger or event calls which.

    python -m simlab.codemap SRC [-o FILE]          SRC = a prepared tree or .../MEIOUandTaxes1/src

The script is walked the way the build pastes it: from everything the game itself starts (events, decisions, on_actions, disasters, custom_gui, defined
texts ...) into the scripted effects and triggers, with the arguments of the call put in, so `$class$_Total` becomes SF_Total, NM_Total ... Conditions are
not evaluated: a listed place CAN touch the key. The scope is followed through the blocks (`owner`, `every_owned_province`, `PREV`, event targets ...);
where that is not possible it is '?'. Nothing of the tree is executed.

Result (JSON): see `build`. Text of the mod is only quoted as names and the comment above a definition."""
import collections, difflib, hashlib, json, re, sys, time
from pathlib import Path

VERSION = 14                # raise when the result changes, then every version is read again
MAX_FILE, MAX_STATES, MAX_DEPTH = 8 << 20, 3_000_000, 90
CALLS = 24                  # different calls of a definition that are kept

GENERATED = {'00-scripts.txt', '00-scripts_core.txt', '00-triggers.txt', '00-triggers_core.txt', '00-locs.txt'}
# folder -> (kind, scope of a definition in it or None = its own rule)
ROOTS = {'common/on_actions': 'on_action', 'common/disasters': 'disaster', 'common/custom_gui': 'interface', 'customizable_localization': 'text',
         'common/event_modifiers': 'modifier', 'common/triggered_modifiers': 'modifier', 'common/province_triggered_modifiers': 'modifier',
         'common/government_reforms': 'reform', 'common/ideas': 'ideas', 'common/estates': 'estate', 'common/estate_privileges': 'estate',
         'common/buildings': 'building', 'common/institutions': 'institution', 'common/rebel_types': 'rebels', 'common/advisortypes': 'advisor',
         'common/cb_types': 'diplomacy', 'common/peace_treaties': 'diplomacy', 'common/new_diplomatic_actions': 'diplomacy', 'common/wargoal_types': 'diplomacy',
         'common/church_aspects': 'religion', 'common/religious_reforms': 'religion', 'common/holy_orders': 'religion', 'common/personal_deities': 'religion',
         'common/religions': 'religion', 'common/factions': 'faction', 'common/policies': 'policy', 'common/decrees': 'decree', 'common/state_edicts': 'edict',
         'common/great_projects': 'monument', 'common/mercenary_companies': 'mercenaries', 'common/ages': 'age', 'common/colonial_regions': 'colonies',
         'common/tradecompany_investments': 'trade company', 'common/government_mechanics': 'reform', 'common/imperial_reforms': 'empire',
         'common/imperial_incidents': 'empire', 'common/incidents': 'empire', 'common/subject_types': 'diplomacy', 'common/hegemons': 'diplomacy',
         'common/parliament_issues': 'parliament', 'common/parliament_bribes': 'parliament', 'common/ruler_personalities': 'ruler', 'common/natives': 'colonies'}
PROVINCE_FILES = {'common/province_triggered_modifiers', 'common/institutions', 'common/buildings', 'common/tradecompany_investments', 'common/natives'}

WRITE = {'set_key': '=', 'change_key': '+', 'subtract_key': '-', 'multiply_key': '*', 'divide_key': '/', 'export_to_key': '='}
READ = {'check_key', 'is_key_equal'}
VAR_READ = {'set_var_from_key', 'change_var_by_key', 'subtract_var_by_key', 'multiply_var_by_key', 'divide_var_by_key', 'check_var_by_key', 'is_var_equal_to_key', 'export_key_to_var'}
VAR_WRITE = {'set_key_from_var': '=', 'change_key_by_var': '+', 'subtract_key_by_var': '-', 'multiply_key_by_var': '*', 'divide_key_by_var': '/'}
EVENTS = {'country_event': 'c', 'province_event': 'p'}

TOKEN = re.compile(r'#[^\n]*|"[^"\n]*"?|\[\[[^\]\n]*\]|\]|[{}]|[<>!]=|[=<>]|[^\s{}=<>"#\[\]]+(?:\[[^\]\s]*\][^\s{}=<>"#\[\]]*)*')
PARAM = re.compile(r'\$(\w+)\$')
OPS = {'=', '<=', '>=', '!=', '<', '>'}
TAG = re.compile(r'[A-Z][A-Z0-9]{2}\Z')
LOOP = re.compile(r'(?:every|random|any|all)_(\w+)\Z')
FLAG_SET = {f'{a}_{b}_flag' for a in ('set', 'clr') for b in ('province', 'country', 'global', 'ruler', 'heir', 'consort')} - {f'clr_{b}_flag' for b in ('province', 'country', 'global', 'ruler', 'heir', 'consort')}
FLAG_ASK = {f'{a}_{b}_flag' for a in ('has', 'had') for b in ('province', 'country', 'global', 'ruler', 'heir', 'consort')}
ESTATE = re.compile(r'(?<![A-Z])(?:NO|BG|CL|TR|BU)(?=[A-Z_]|\Z)')
GIFT = re.compile(r'(add|extend)_\w*modifier\Z')
GENERIC = re.compile(r'\w*Tmp')
NAME = re.compile(r'[A-Z][A-Za-z\d]*_\w+\Z|[A-Z][a-z]+[A-Z]\w*\Z')          # how MEIOU writes its own functions; those of the game are small
FORMAT = re.compile(r'(?:\w+\.)?GVA?P?\d*_(\w+)')

C_SCOPES = {'owner', 'controller', 'emperor', 'overlord', 'colonial_parent', 'papal_controller', 'crusade_target', 'revolution_target', 'OWNER', 'EMPEROR', 'CONTROLLER', 'OVERLORD', 'strongest_trade_power', 'most_province_trade_power',
            'local_enemy', 'hegemon', 'previous_owner', 'heretic_rebels'}
P_SCOPES = {'capital_scope', 'capital', 'CAPITAL', 'home_trade_node', 'sea_zone', 'location', 'inland_sea', 'home_province', 'unit_location'}
PROVINCE_WORDS = ('province', 'provinces', 'node', 'nodes', 'area', 'region', 'state', 'zone', 'city', 'colony')
SAME = {'if', 'else_if', 'else', 'limit', 'AND', 'OR', 'NOT', 'while', 'hidden_effect', 'hidden_trigger', 'custom_tooltip', 'custom_trigger_tooltip', 'trigger', 'effect', 'potential', 'allow', 'immediate', 'option', 'after', 'random',
        'random_list', 'trigger_switch', 'calc_true_if', 'mean_time_to_happen', 'modifier', 'ai_will_do', 'ai_chance', 'text', 'tooltip', 'on_monthly', 'events', 'random_events'}


def parse(text):
    """[(key, value | [children] | None, line)]; key None = a block without a name, '[[x]' = text only used when the call has x. Comments are given to `note`"""
    out, stack, cur = [], [], None
    cur = out
    key = op = None
    at = line = 0
    pos = 0
    note, note_line = [], -9
    notes = {}
    for m in TOKEN.finditer(text):
        t = m.group()
        c = t[0]
        line += text.count('\n', pos, m.start())
        pos = m.start()
        if c == '#':
            if not stack:
                w = t.strip('#\t \r-=*')
                note = [*note, w] if note_line == line - 1 else [w]
                note_line = line
            continue
        if t in OPS:
            op = t if key is not None else None
            continue
        if c == '{' or c == '[' and t.startswith('[['):
            if c == '[':
                if key is not None:
                    cur.append((key, None, at))
                key, at = t, line
            elif key is not None and op is None:
                cur.append((key, None, at))
                key, at = None, line
            child = []
            cur.append((key, child, at if key is not None else line))
            if not stack and key is not None and note and note_line >= at - 1:
                notes[id(child)] = ' '.join(x for x in note if x)[:400]
            if len(stack) > 200:
                raise ValueError('too many blocks in blocks')
            stack.append(cur)
            cur, key, op = child, None, None
            continue
        if c in '}]':
            if key is not None:
                cur.append((key, None, at))
                key = op = None
            if stack:
                cur = stack.pop()
            if not stack:
                note = []
            continue
        if key is not None and op is not None:
            cur.append((key, t[1:-1] if c == '"' and len(t) > 1 and t[-1] == '"' else t, at))
            key = op = None
        else:
            if key is not None:
                cur.append((key, None, at))
            key, at, op = t, line, None
    if key is not None:
        cur.append((key, None, at))
    return out, notes


PLAIN = re.compile(r'#[^\n]*|"[^"\n]*"')


def syntax(text):
    """[(line, what)]: brackets that do not match, quotes that stay open, nothing behind a ="""
    bare = PLAIN.sub(lambda m: '""' if m[0][0] == '"' else '', text)
    out = [(bare.count('\n', 0, m.start()) + 1, 'a quote that is not closed in its line') for m in re.finditer('"', bare.replace('""', '  '))]
    out += [(bare.count('\n', 0, m.start()) + 1, 'nothing behind the =') for m in re.finditer(r'=\s*\}', bare)]
    out += [(bare.count('\n', 0, m.start()) + 1, f'{m[0]} has one ] too many: the block is always used') for m in re.finditer(r'\[\[!?\w+\]\s*\]', bare)]
    late = re.search(r'^(?:country|province)_event\s*=\s*\{', bare, re.M)
    if bare.count('{') == bare.count('}') and not late:
        return out
    stack, line = [], 1
    for m in re.finditer(r'\n|[{}]|^[\w.]+(?=\s*=\s*\{)', bare, re.M):
        c = m[0]
        if c == '\n':
            line += 1
        elif c == '{':
            stack.append(line)
        elif c == '}':
            if not stack:
                return [*out, (line, 'one } too many: everything of the file before it is closed')]
            stack.pop()
        elif stack and c in EVENTS:
            return [*out, (stack[0], f'this block is not closed: the next event begins inside it, in line {line}')]
    if stack:
        out.append((stack[0], f'{len(stack)} block{"s are" if len(stack) > 1 else " is"} not closed before the end of the file, the first one begins here'))
    return out


def child(block, name):
    return next((v for k, v, _ in block if k == name), None)


class Mod:
    """the definitions of a tree: scripted effects and triggers by name, and the things the game starts by itself"""

    def __init__(self, src):
        self.src = Path(src)
        self.groups, self.spaces, self.skipped, self.broken = set(), set(), set(), []
        self.defs, self.items, self.starts, self.events = {}, [], [], {}        # defs: name -> number in items
        for folder, kind in (('common/scripted_effects', 'effect'), ('common/scripted_triggers', 'trigger')):
            for rel, tree, notes in self.files(folder):
                for k, v, line in tree:
                    if isinstance(v, list) and k:
                        self.defs[k] = self.add(k, kind, rel, line, v, notes, None)
        for rel, tree, notes in self.files('events'):
            for k, v, line in tree:
                if k == 'namespace' and isinstance(v, str):
                    self.spaces.add(v)
                if k in EVENTS and isinstance(v, list) and isinstance(child(v, 'id'), str):
                    i = child(v, 'id')
                    if i not in self.events:
                        self.events[i] = self.add(i, 'event', rel, line, v, notes, EVENTS[k])
                        self.starts.append(self.events[i])
        self.numbers = {(i.rsplit('.', 1)[0], i.rsplit('.', 1)[-1].lstrip('0')) for i in self.events}          # .4 and .004 are the same event
        for rel, tree, notes in self.files('decisions'):
            for k, v, _ in tree:
                for name, b, line in v if isinstance(v, list) else ():
                    if isinstance(b, list) and name:
                        self.starts.append(self.add(name, 'decision', rel, line, b, notes, 'c'))
        known = {f.split('/')[1] for f in ROOTS if '/' in f} | {'scripted_effects', 'scripted_triggers', 'scripted_functions', 'countries', 'country_tags', 'country_colors', 'cultures', 'units', 'province_names', 'tradenodes'}
        others = {f'common/{p.name}': p.name.replace('_', ' ') for p in sorted((self.src / 'common').glob('*')) if p.is_dir() and p.name not in known}
        for folder, kind in {**ROOTS, **others}.items():
            for rel, tree, notes in self.files(folder):
                for k, v, line in tree:
                    if not isinstance(v, list) or not k:
                        continue
                    if kind in ('interface', 'text'):
                        name = child(v, 'name')
                        if not isinstance(name, str):
                            continue
                        scope = '?'
                    else:
                        name = k
                        scope = '?' if kind in ('rebels', 'monument') else 'p' if folder in PROVINCE_FILES or kind == 'on_action' and re.search(r'province|siege|colony|colon|building|develop|native', k) and 'country' not in k else 'c'
                    self.starts.append(self.add(name, kind, rel, line, v, notes, scope))
        for f in ('area', 'region', 'superregion', 'continent', 'provincegroup', 'tradecompany', 'climate'):
            p = self.src / 'map' / f'{f}.txt'
            if p.is_file():
                self.groups |= {k for k, v, _ in parse(p.read_text('latin-1'))[0] if k and isinstance(v, list)}
        for p in sorted((self.src / 'common/tradenodes').glob('*.txt')) if (self.src / 'common/tradenodes').is_dir() else ():
            self.groups |= {k for k, v, _ in parse(p.read_text('latin-1'))[0] if k and isinstance(v, list)}

    def files(self, folder):
        d = self.src / folder
        if not d.is_dir():
            return
        for p in sorted(d.glob('*.txt'), key=lambda p: p.name.lower()):
            if p.name.startswith('00-POP_Init-') or p.stat().st_size > MAX_FILE:
                with open(p, encoding='latin-1') as f:                          # large start data: only which events are in it
                    self.skipped |= set(re.findall(r'^namespace\s*=\s*(\w+)', f.read(4000), re.M)) | {'POP_Init'}
                continue
            if p.name in GENERATED:
                continue
            text = p.read_text('latin-1')
            self.broken += [(f'{folder}/{p.name}', line, what) for line, what in syntax(text)]
            yield (f'{folder}/{p.name}', *parse(text))

    def rest(self):
        """scripts that are not walked but may set flags: missions, history, the start data, the game's own files"""
        out = [p.read_text('latin-1') for d in ('missions', 'history/countries', 'history/provinces') if (self.src / d).is_dir() for p in sorted((self.src / d).glob('*.txt'))]
        return '\n'.join(out + [p.read_text('latin-1') for p in sorted((self.src / 'events').glob('00-POP_Init-*'))])

    def add(self, name, kind, rel, line, body, notes, scope):
        title = child(body, 'title') if kind == 'event' else f'{name}_title' if kind == 'decision' else None
        self.items.append({'title': title if isinstance(title, str) else None, 'name': name, 'kind': kind, 'file': rel, 'line': line + 1, 'body': body, 'note': notes.get(id(body), ''), 'scope': scope})
        return len(self.items) - 1


def mark(body):
    """a fingerprint of what a definition does: comments, layout and log lines do not count"""
    def plain(b):
        return [(k, plain(v) if isinstance(v, list) else v) for k, v, _ in b if k != 'log']
    return hashlib.md5(repr(plain(body)).encode()).hexdigest()[:8]


def params_of(body):
    out = set()

    def w(b):
        for k, v, _ in b:
            if k:
                if k.startswith('[['):
                    out.add(k[2:-1].lstrip('!'))
                elif '$' in k:
                    out.update(PARAM.findall(k))
            if isinstance(v, list):
                w(v)
            elif v and '$' in v:
                out.update(PARAM.findall(v))
    w(body)
    return frozenset(out)


class Walk:
    """follows the script from the starts. For every definition: the keys it touches itself (not through what it calls), and what it calls"""

    def __init__(self, mod, keys):
        self.mod, self.keys = mod, keys
        self.touch = collections.Counter()              # (item, key, op, scope) -> places
        self.calls = collections.Counter()              # (item, item) -> places
        self.scopes = collections.defaultdict(set)      # item -> scopes it is started in
        self.roots = collections.defaultdict(set)       # item -> scopes of the events behind it
        self.froms = collections.defaultdict(set)       # call state -> (who, his own state)
        self.given = set()                              # (key, item, state): written under a name that came in as an argument
        self.state = None
        self.targets = collections.defaultdict(set)     # event target -> scopes it was saved in
        self.unknown = collections.Counter()            # keys that are not in the list
        self.par, self.dry = {}, 0
        self.started = collections.defaultdict(lambda: collections.defaultdict(set))     # item -> scope -> who starts it there
        self.holes = collections.defaultdict(set)       # (item, argument it needs) -> calls without it
        self.flags = {'set': set(), 'ask': collections.defaultdict(set)}
        self.odd = collections.defaultdict(set)         # (kind, name) -> items that use a key, function or event that does not exist
        self.args = collections.defaultdict(dict)       # item -> arguments of its calls, in the order found
        self.seen, self.todo = set(), collections.deque()

    def run(self):
        for turn in range(2):                           # the second time the event targets are known
            self.touch.clear(), self.calls.clear(), self.scopes.clear(), self.seen.clear(), self.unknown.clear(), self.args.clear(), self.started.clear(), self.holes.clear(), self.odd.clear(), self.roots.clear(), self.froms.clear(), self.given.clear(), self.flags['ask'].clear()
            for i in self.mod.starts:
                self.push(i, {}, self.mod.items[i]['scope'], None)
            self.drain()
            for i in self.mod.defs.values():            # what nothing calls is walked too, without arguments
                if not self.scopes.get(i) and not self.params(i):
                    self.push(i, {}, '?', None)
            self.drain()
            self.alone = {i for i in self.mod.defs.values() if not self.scopes.get(i)}         # needs arguments, and nobody calls it: read as it stands
            keep = [{k: (set(v) if isinstance(v, set) else v) for k, v in x.items()} for x in (self.odd, self.holes, self.unknown)]
            for i in self.alone:
                self.push(i, {}, '?', None)
            self.drain()
            for x, old in zip((self.odd, self.holes, self.unknown), keep):         # what is missing there is only missing because nobody gives it
                x.clear(), x.update(old)

    def drain(self):
        while self.todo:
            i, env, scope, root, prev, self.by, self.state = self.todo.popleft()
            self.block(self.mod.items[i]['body'], i, env, (prev, scope), root or scope, 0)

    def params(self, i):
        if i not in self.par:
            self.par[i] = params_of(self.mod.items[i]['body'])
        return self.par[i]

    def push(self, i, env, scope, root, prev='?', by=None):
        state = (i, tuple(sorted(env.items())), scope, root, prev)
        self.scopes[i].add(scope)
        self.roots[i].add(root or scope)
        if by is not None:
            self.started[i][scope].add(by)
            self.froms[state].add((by, self.state))
        if state in self.seen:
            return
        if len(self.seen) > MAX_STATES:
            raise ValueError('the script branches too much')
        self.seen.add(state)
        if env and len(self.args[i]) < CALLS:
            self.args[i][state[1]] = 1
        self.todo.append((i, env, scope, root, prev, by, state))

    @staticmethod
    def sub(x, env):
        return PARAM.sub(lambda m: env.get(m[1], m[0]), x) if x and '$' in x else x

    def scope_of(self, word, st, root):
        """the stack inside a block with this name, or None when the name is no scope"""
        if word in ('ROOT', 'Root', 'root'):
            return (*st, root)
        if word in ('PREV', 'Prev', 'prev'):
            return (*st, st[-2] if len(st) > 1 else '?')                     # also in PREV = { PREV }: where the script came from
        if word == 'PREV_PREV':
            return (*st, st[-3] if len(st) > 2 else '?')
        if word in ('THIS', 'This'):
            return st
        if word in ('FROM', 'From', 'FROMFROM'):
            return (*st, '?')
        if word in C_SCOPES:
            return (*st, 'c')
        if word in P_SCOPES or word.isdigit():
            return (*st, 'p')
        if word.startswith('event_target:'):
            t = self.targets.get(word[13:], ())
            return (*st, next(iter(t)) if len(t) == 1 else '?')
        if word == 'provinces_to_highlight' or 'province' in word and word.endswith('_with'):
            return (*st, 'p')
        m = LOOP.match(word)
        if m:
            w = m[1]
            if w.endswith(PROVINCE_WORDS) or w.startswith(('province', 'owned', 'core_prov')):
                return (*st, 'p')
            if w in ('list', 'events', 'modifier'):
                return None
            return (*st, 'c')
        if word in self.mod.groups:
            return (*st, 'p')
        if TAG.match(word) and word not in ('AND', 'NOT'):
            return (*st, 'c')
        return None

    def key(self, i, name, op, scope):
        if self.dry:
            return
        if name in self.keys:
            self.touch[i, name, op, scope] += 1
        elif name and '$' in name:
            for p in PARAM.findall(name):
                self.hole(i, p)
        elif name and not re.match(r'[-+.\d]', name):
            self.unknown[name] += 1
            self.odd['key', name].add(i)

    def hole(self, i, p):
        if self.by is not None:
            self.holes[i, p].add(self.by)

    def which(self, i, lhs, w, st, root):
        """`which = X`: another key of this scope, or the same key of another scope"""
        s = self.scope_of(w, st, root) if w not in self.keys else None
        if s is None:
            self.key(i, w, 'r', st[-1])
        else:
            self.key(i, lhs, 'r', s[-1])

    def block(self, body, i, env, st, root, depth):
        if depth > MAX_DEPTH:
            return
        mod, once, asked = self.mod, set(), []
        for k, v, line in body:
            if k is None:
                if isinstance(v, list):
                    self.block(v, i, env, st, root, depth + 1)
                continue
            if k.startswith('[['):
                p = k[2:-1]
                if (p.lstrip('!') in env) != p.startswith('!'):
                    self.block(v, i, env, st, root, depth + 1)
                continue
            if '$' in k:
                k = self.sub(k, env)
            lst = isinstance(v, list)
            if lst and (k in WRITE or k in READ or k in VAR_READ or k in VAR_WRITE):
                a = {self.sub(x, env): self.sub(y, env) for x, y in self.flat(v, env)}
                if k in VAR_READ or k in VAR_WRITE:
                    self.key(i, a.get('key'), VAR_WRITE.get(k, 'r'), st[-1])
                    continue
                lhs, w = a.get('lhs'), a.get('which')
                if WRITE.get(k) in ('+', '-') and w and '$' not in f'{lhs}{w}' and not GENERIC.match(lhs or ''):
                    if (k, lhs, w) in once:                                 # a value added twice in one block
                        self.odd['twice', f'{line + 1}: {lhs} {WRITE[k]}= {w}'].add(i)
                    once.add((k, lhs, w))
                elif lhs:
                    once -= {x for x in once if lhs in x}
                if lhs:
                    if k in WRITE and not self.dry and any(x == 'lhs' and y and '$' in y for x, y, _ in v):
                        self.given.add((lhs, i, self.state))
                    self.key(i, lhs, WRITE.get(k, 'r'), st[-1])
                if w:
                    self.which(i, lhs, w, st, root)
                continue
            if lst and GIFT.match(k):
                self.flags.setdefault('gift', set()).add(self.sub(child(v, 'name') or '', env))
            if k in FLAG_SET or k in FLAG_ASK:
                name = self.sub(v if not lst else next((y for x, y in self.flat(v, env) if x == 'flag'), None), env)
                if name and '$' not in name:
                    name = name.split('@')[0]
                    if k in FLAG_SET:
                        self.flags['set'].add(name)
                    else:
                        self.flags['ask'][name].add(i)
                continue
            if k in ('if', 'else_if') and lst:
                asked = [] if k == 'if' else asked
                asked.append(v)
                if k == 'else_if' and self.once_more(asked, env):
                    self.odd['branch', f'{line + 1}: the condition of an earlier branch once more'].add(i)
            if k in mod.defs:
                if lst or v:
                    once.clear()
                j = mod.defs[k]
                e = {}
                if lst:
                    ps = self.params(j)
                    e = {a: b for a, b in ((self.sub(x, env), self.sub(y, env)) for x, y in self.flat(v, env)) if a in ps and b is not None}
                self.calls[i, j] += 1
                self.push(j, e, st[-1], root, st[-2] if len(st) > 1 else '?', i)
                continue
            if k in EVENTS:
                e = self.sub(next((y for x, y in self.flat(v, env) if x == 'id'), None) if lst else v, env)
                j = mod.events.get(e)
                if j is not None and j != i:
                    self.calls[i, j] += 1
                elif j is None and e and '$' not in e and '.' in e and e.rsplit('.', 1)[0] in mod.spaces and (e.rsplit('.', 1)[0], e.rsplit('.', 1)[1].lstrip('0')) not in mod.numbers:
                    self.odd['event', e].add(i)
                continue
            if k in ('save_event_target_as', 'save_global_event_target_as') and not lst and st[-1] != '?':
                self.targets[self.sub(v, env)].add(st[-1])
                continue
            if not lst:
                if v in ('yes', 'no') and NAME.match(k) and not k.isupper() and mod.items[i]['kind'] in ('effect', 'trigger', 'event', 'decision', 'on_action'):
                    self.odd['function', k].add(i)
                if v and v.startswith('$') and self.sub(v, env) in mod.defs:            # effect = $effect$
                    self.calls[i, mod.defs[self.sub(v, env)]] += 1
                elif v and mod.items[i]['kind'] == 'on_action' and v in mod.events:
                    self.calls[i, mod.events[v]] += 1
                continue
            if mod.items[i]['kind'] == 'on_action' and k in ('events', 'random_events'):
                for x, y, _ in v:
                    for w in (x, y):
                        if w in mod.events:
                            self.calls[i, mod.events[w]] += 1
                continue
            if k in ('random_list', 'trigger_switch'):                      # 10 = { ... }: a weight or a value, not province 10
                for _, b, _ in v:
                    if isinstance(b, list):
                        self.block(b, i, env, st, root, depth + 1)
                continue
            if k == 'tooltip':                                              # shown to the player, not done: only what it calls counts
                self.dry += 1
                self.block(v, i, env, st, root, depth + 1)
                self.dry -= 1
                continue
            s = None if k in SAME else self.scope_of(k, st, root)
            if k in ('owner', 'controller') and st[-1] == 'c' and mod.items[i]['kind'] in ('effect', 'trigger', 'event', 'decision'):
                self.odd['owner', f'{line + 1}: {k}'].add(i)
            if s is None and NAME.match(k) and k not in SAME and mod.items[i]['kind'] in ('effect', 'trigger', 'event', 'decision', 'on_action') and not k.isupper():
                self.odd['function', k].add(i)
            self.block(v, i, env, s or st, root, depth + 1)

    def once_more(self, arms, env):
        *old, new = ([b for a, b, _ in v if a == 'limit'] for v in arms)
        c = [self.told(b, env) for b in new]
        return bool(new) and any(len(o) == len(new) and [self.told(b, env) for b in o] == c for o in old)

    def told(self, b, env):
        return [(self.sub(k, env), self.told(v, env) if isinstance(v, list) else self.sub(v, env)) for k, v, _ in b]

    def flat(self, v, env):
        """name = value pairs of a call, those behind [[x] with it"""
        for k, x, _ in v:
            if k and k.startswith('[[') and isinstance(x, list):
                p = k[2:-1]
                if (p.lstrip('!') in env) != p.startswith('!'):
                    yield from self.flat(x, env)
            elif k and (x is None or isinstance(x, str)):
                yield k, x


def via(w):
    """[(key, item, caller)]: who has a key written by an effect that gets its name, or a part of it, as an argument. Callers that only pass the argument on are followed up. Those who call most come first"""
    out, calls = [], collections.Counter()
    for (a, _), n in w.calls.items():
        calls[a] += n

    def up(key, state, seen):
        env = {v for _, v in state[1] if v and len(v) > 1 and v in key}
        for by, own in w.froms.get(state, ()):
            if own and own not in seen and env & {v for _, v in own[1]} and w.mod.items[by]['kind'] in ('effect', 'trigger'):
                yield from up(key, own, {*seen, own})
            else:
                yield by
    memo = {}
    for key, i, state in w.given:
        if state and key in w.keys and not GENERIC.match(key):
            memo.setdefault((key, i), set()).update(up(key, state, {state}))
    for (key, i), by in memo.items():
        out += [(key, i, b) for b in sorted(by, key=lambda b: (-w.calls.get((b, i), 0), w.mod.items[b]['name']))]
    return out


OUTSIDE = Path(__file__).resolve().parents[2] / 'knobs/functions/_missions.json'         # names that missions use, for sources without the folder missions (tools/codemap_query.py missions)


def elsewhere(mod):
    """name -> where it is used, for functions and events that files name which are not walked: missions, units, scripted functions"""
    out, names = {}, {x['name'] for x in mod.items if x['kind'] in ('effect', 'trigger', 'event')}

    def look(b, where):
        for k, v, _ in b:
            for x in (k, None if isinstance(v, list) else v):
                if x in names:
                    out.setdefault(x, where)
            if isinstance(v, list):
                look(v, where)
    for d, where in (('missions', 'missions'), ('common/units', 'units'), ('common/scripted_functions', 'functions of the game')):
        for p in sorted((mod.src / d).glob('*.txt')) if (mod.src / d).is_dir() else ():
            look(parse(p.read_text('latin-1'))[0], where)
    if not (mod.src / 'missions').is_dir() and OUTSIDE.is_file():
        out |= {n: 'missions' for n in json.loads(OUTSIDE.read_text('utf-8'))['names'] if n in names and n not in out}
    return out


def mentions(mod):
    """names of events anywhere in the script, except as their own id: in lists (`events = { a.1 a.2 }`), as `on_start = a.1`"""
    out = set()

    def look(b, top):
        for k, v, _ in b:
            if isinstance(v, list):
                look(v, False)
            elif not (top and k == 'id'):
                out.add(v if v is not None else k)
    for x in mod.items:
        look(x['body'], x['kind'] == 'event')
    return out


def slips(mod):
    """[kind, 'line: words', item]: again = the same if-block twice in a row; mixup = a key is worked on again although another one was set in between and never is"""
    plain = lambda b: [(k, plain(v) if isinstance(v, list) else v) for k, v, _ in b if k not in ('log',)]     # noqa: E731

    def work(k, v):
        a = {x: y for x, y, _ in v} if isinstance(v, list) and k in WRITE else {}
        return (a.get('lhs'), WRITE[k], a.get('which') or a.get('value') or '') if a.get('lhs') else None

    def look(b, i):
        for n, (k, v, line) in enumerate(b):
            if isinstance(v, list):
                if k == 'if' and n and b[n - 1][0] == 'if' and isinstance(b[n - 1][1], list) and plain(v) == plain(b[n - 1][1]) and 'random' not in repr(v):          # the dice twice is meant
                    yield ['again', f'{line + 1}: the block before it once more', i]
                if n > 2 and (d := work(k, v)) and d[1] in '*/+-':
                    s0, s1, s2 = (work(*b[n - m][:2]) for m in (3, 2, 1))
                    if s0 and s1 and s2 and s1[:2] == d[:2] and s0[1] == '=' == s2[1] and s0[0] == d[0] and s2[0] != d[0] and not GENERIC.match(d[0]) and (n + 1 >= len(b) or (work(*b[n + 1][:2]) or ('',))[0] != s2[0]):
                        yield ['mixup', f'{line + 1}: {d[0]} {d[1]} {d[2]} a second time, {s2[0]} was set in between', i]
                yield from look(v, i)
    for i, x in enumerate(mod.items):
        if x['kind'] in ('effect', 'trigger', 'event', 'decision', 'on_action'):
            yield from look(x['body'], i)


def powers(body, paid, out=None):
    """{adm, dip, mil: highest amount} that an effect takes (paid), or a trigger asks for"""
    out = collections.Counter() if out is None else out
    for k, v, _ in body:
        if isinstance(v, list) and any(a == 'limit' and isinstance(b, list) and any(c == 'ai' and d == 'yes' for c, d, _ in b) for a, b, _ in v):
            continue                                                    # what only the computer does
        if isinstance(v, list) and k != 'tooltip':
            if paid and k and k.endswith('ManaCost'):
                v = [(f'add_{a}', f'-{b}', 0) for a, b, _ in v if isinstance(b, str)]
            powers(v, paid, out)
        elif isinstance(v, str) and (m := re.fullmatch(r'add_(adm|dip|mil)_power' if paid else r'(adm|dip|mil)_power', k or '')) and re.fullmatch(r'-\d+' if paid else r'\d+', v):
            out[m[1]] = max(out[m[1]], abs(int(v)))
    return +out


def prices(w):
    """buttons that ask for another amount of power than they take: ...Raise and ...CanRaise or ...RaiseAllow"""
    for name, i in w.mod.defs.items():
        if m := re.fullmatch(r'(\w+?)(Raise|Lower)', name):
            for asks in (f'{m[1]}Can{m[2]}', f'{name}Allow'):
                if (j := w.mod.defs.get(asks)) is not None:
                    a, b = powers(w.mod.items[j]['body'], False), powers(w.mod.items[i]['body'], True)
                    if a != b and (a or b):
                        yield ['price', ', '.join(f'{x} {a[x]} {b[x]}' for x in ('adm', 'dip', 'mil') if a[x] or b[x]), i, [j]]


def checks(w):
    """[[kind, what, item or -1, items that do it]]: what is probably a mistake. key, function, event: a name that does not exist; argument: a call leaves out one that
    is needed; scope: nearly everybody starts it in the other kind of place; owner: owner asked for in a country; twice: a value added twice in one block; branch: a condition
    that stood in an earlier branch of the same if; flag: asked for, but nothing sets it; flagmod: a flag is asked for, but only a modifier has that name; again, mixup: see slips;
    idle: an event that has to be started, and nothing does; price: item takes another
    amount of monarch power than its condition asks for, what = power asked taken. Owner, twice and branch begin with their line. `build` adds syntax: file:line: brackets and quotes that do not match"""
    out = [[kind, name, -1, sorted(by)] for (kind, name), by in w.odd.items() if not (kind == 'event' and name.rsplit('.', 1)[0] in w.mod.skipped)]
    lives, reads = collections.defaultdict(set), collections.defaultdict(set)
    for i, k, op, s in w.touch:
        if op == 'r':
            reads[i].add(k)
        else:
            lives[k].add(s)
    out += [['argument', p, i, sorted(by)] for (i, p), by in w.holes.items()]
    for i, by in w.started.items():
        c, p = (by.get(x, set()) - by.get(y, set()) for x, y in ('cp', 'pc'))
        few, many, where = (c, p, 'c') if len(c) < len(p) else (p, c, 'p')
        absent = [k for k in reads[i] if lives[k] and not lives[k] & {where, '?'}]             # it asks for a key that nothing there ever sets
        effect = w.mod.items[i]['kind'] == 'effect' and not reads[i] and not any(k == 'set_in_empire' for k, _, _ in w.mod.items[i]['body'])     # the game takes that in both
        if few and len(many) >= 8 and len(few) <= max(2, len(many) / 20) and (absent or effect):
            out.append(['scope', where, i, sorted(few)])
    rest = w.mod.rest()
    given = set(re.findall(r'(?:set_\w+_flag\s*=\s*\{?\s*(?:flag\s*=\s*)?)"?([\w.:-]+)', rest))
    if not (w.mod.src / 'missions').is_dir() and OUTSIDE.is_file():
        given |= set(json.loads(OUTSIDE.read_text('utf-8'))['flags'])
    known = sorted(w.flags['set'] | given)
    gifts = {x['name'] for x in w.mod.items if x['kind'] == 'modifier'} | w.flags.get('gift', set())
    for f, by in w.flags['ask'].items():
        if f not in w.flags['set'] and f not in given:
            if f in gifts:
                out.append(['flagmod', f, -1, sorted(by)])
                continue
            near = difflib.get_close_matches(f, [x for x in known if abs(len(x) - len(f)) < 3 and x[:2] == f[:2] and re.sub(r'\d', '', x) != re.sub(r'\d', '', f)], 1, 0.93)
            shape = re.sub(ESTATE, '*', f)                       # one of four estates, and the others are not set either: no slip
            if near and shape != f and sum(re.sub(ESTATE, '*', x) == shape for x in w.flags['ask'] if x not in w.flags['set'] and x not in given) > 1:
                near = []
            out.append(['flag', f + (f' (meant: {near[0]}?)' if near else ''), -1, sorted(by)])
    called = {b for _, b in w.calls}
    named = set(re.findall(r'[\w-]+\.\d+', rest)) | mentions(w.mod)
    away = elsewhere(w.mod)
    out += [['idle', '', i, []] for i, x in enumerate(w.mod.items) if x['kind'] == 'event' and i not in called and child(x['body'], 'is_triggered_only') == 'yes' and x['name'] not in named and x['name'] not in away]
    return [*out, *prices(w), *([k, what, -1, [i]] for k, what, i in slips(w.mod))]


def read_keys(src):
    """key -> (code, line in vars.txt, format)"""
    codes = {}
    for line in (src / 'keys.txt').read_text('latin-1').splitlines():
        m = re.match(r'\s*([^\s#:=]{1,120})\s*[:=]\s*(\w{1,40})\s*$', line)
        if m and not m[1].startswith('<'):
            codes[m[1]] = m[2]
    lines = {}
    if (src / 'vars.txt').is_file():
        for n, line in enumerate((src / 'vars.txt').read_text('latin-1').splitlines(), 1):
            p = line.split()
            if p and p[0][0] not in '#<':
                lines.setdefault(p[0], (n, ' '.join(p[1:])))
    return {k: (c, *lines.get(k, (0, ''))) for k, c in codes.items()}


def shown(src, keys):
    """key -> number of texts that show it: [GV_x.GetValue] and the like in localisation"""
    out, codes = collections.Counter(), {c[0]: k for k, c in keys.items()}
    d = src / 'localisation'
    for p in sorted(d.rglob('*_l_english.yml')) if d.is_dir() else ():
        if p.name == '00-locs_l_english.yml':
            continue
        for m in re.finditer(r'\[[^\]\n]*\]', '\n'.join(x for x in p.read_text('utf-8', 'replace').splitlines() if not x.lstrip().startswith('#'))):
            for w in {*re.findall(r'\w+', m[0])}:
                f = re.sub(r'^GVA?P?\d*_', '', w)
                if f in keys and f != w:
                    out[f] += 1
                elif w in codes and '.GetValue' in m[0]:                 # texts are not compiled: a key stands there by its code, any other name is a plain variable
                    out[codes[w]] += 1
    return out


def build(src, log=lambda s: None):
    """{version, items: [name, kind, file number, line, scopes, note], files, keys: [name, code, line, format, texts], args: {item: [arguments of a call]}, titles: {item: name of its title in localisation}, marks: {item: fingerprint}, checks: see `checks`, elsewhere: {item: files that use it and are not walked}, roots: {item: scopes of the events behind it, where they are others}, via: see `via`, calls: [from, to, places],
    touch: [item, key, operation, scope, places], unknown}. Numbers point into the lists; operation: = + - * / write, r read; scope: c country, p province, ? open"""
    src, t = Path(src), time.time()
    keys = read_keys(src)
    mod = Mod(src)
    log(f'{len(mod.items)} definitions read, {time.time() - t:.1f} s')
    w = Walk(mod, keys)
    w.run()
    log(f'{len(w.seen)} calls followed, {time.time() - t:.1f} s')
    texts = shown(src, keys)
    names = list(keys)
    at = {k: n for n, k in enumerate(names)}
    files = sorted({x['file'] for x in mod.items})
    fat = {f: n for n, f in enumerate(files)}
    used = {i for by in w.odd.values() for i in by} | {i for i, x in enumerate(mod.items) if x['kind'] in ('event', 'decision')} | {i for i, _, _, _ in w.touch} | {i for e in w.calls for i in e}
    order = [i for i in range(len(mod.items)) if i in used or i in mod.defs.values()]
    new = {i: n for n, i in enumerate(order)}
    out = {
        'version': VERSION, 'files': files,
        'items': [[x['name'], x['kind'], fat[x['file']], x['line'], ''.join(sorted(w.scopes.get(i, ()))), x['note']] for i in order for x in (mod.items[i],)],
        'keys': [[k, *keys[k], texts[k]] for k in names],
        'marks': {new[i]: mark(mod.items[i]['body']) for i in order if mod.items[i]['kind'] in ('effect', 'trigger', 'event', 'decision')},
        'roots': {new[i]: ''.join(sorted(r)) for i in order if (r := w.roots.get(i)) and w.scopes.get(i) != r},
        'via': [[at[k], new[i], new[b]] for k, i, b in via(w) if k in at and i in new and b in new],
        'elsewhere': {new[mod.defs.get(n, mod.events.get(n))]: where for n, where in elsewhere(mod).items() if mod.defs.get(n, mod.events.get(n)) in new},
        'titles': {new[i]: mod.items[i]['title'] for i in order if mod.items[i]['title'] not in (None, 'no_localisation')},
        'calls': sorted([new[a], new[b], n] for (a, b), n in w.calls.items()),
        'touch': sorted([new[i], at[k], op, s, n] for (i, k, op, s), n in w.touch.items()),
        'args': {new[i]: [dict(a) for a in w.args[i]] for i in order if w.args.get(i)},
        'unknown': dict(w.unknown.most_common(300)),
        'checks': [[k, n, new.get(i, -1), [new[b] for b in by if b in new]] for k, n, i, by in checks(w)] + [['syntax', f'{f}:{n}: {t}', -1, []] for f, n, t in mod.broken],
    }
    log(f'done, {time.time() - t:.1f} s')
    return out


def main():
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('src')
    ap.add_argument('-o', '--out')
    a = ap.parse_args()
    d = build(a.src, lambda s: print(s, file=sys.stderr))
    if a.out:
        Path(a.out).write_text(json.dumps(d, separators=(',', ':')), 'utf-8')
    print({k: len(v) for k, v in d.items() if hasattr(v, '__len__')})


if __name__ == '__main__':
    main()
