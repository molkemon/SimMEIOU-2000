"""Numeric literals of Paradox script files, with enough context to find each one again.

A Literal is one numeric token on the right side of `=` (or a bare number in a list). Its statement is the innermost
block that holds only scalars (`multiply_key = { lhs = X value = 0.8 }`), else the `key = number` line itself.
No MEIOU knowledge in here; used by knobs_resolve.py (locators) and knobs_mine.py (git history).
"""
import re
from bisect import bisect_right

TOKEN = re.compile(r'#[^\n]*|"[^"\n]*"?|[{}]|[<>!]=|[=<>]|[^\s{}=<>!"#]+|!')
NUMBER = re.compile(r'[+-]?(\d+\.?\d*|\.\d+)$')
OPS = {'=', '<=', '>=', '!=', '<', '>'}
CONST = re.compile(r'\{.+#.*`(.+)`')  # `{ lhs = X value = 4 } # `NAME~value``: numbers MEIOU's constants.py rewrites
EVENTS = {'country_event', 'province_event'}


class Node:
    __slots__ = ('key', 'val', 'kids', 'pos', 'vpos', 'parent')

    def __init__(self, key, pos, parent):
        self.key, self.pos, self.parent = key, pos, parent
        self.val = self.kids = self.vpos = None

    def get(self, key):
        """Scalar value of the first child `key`."""
        for k in self.kids or ():
            if k.key == key and k.kids is None:
                return k.val
        return None

    @property
    def flat(self):
        """True for a block that holds only scalars."""
        return self.kids is not None and all(k.kids is None for k in self.kids)


def parse(text):
    """Tolerant parser: list of top-level Nodes."""
    toks = [(m.group(), m.start()) for m in TOKEN.finditer(text) if text[m.start()] != '#']
    root = Node(None, 0, None)
    root.kids = []
    cur, i, n = root, 0, len(toks)
    while i < n:
        t, p = toks[i]
        i += 1
        if t == '}':
            if cur.parent is not None:
                cur = cur.parent
            continue
        node = Node(None if t == '{' else t, p, cur)
        cur.kids.append(node)
        if t == '{':
            node.kids = []
            cur = node
            continue
        if i < n and toks[i][0] in OPS and i + 1 < n:
            v, vp = toks[i + 1]
            i += 2
            if v == '{':
                node.kids = []
                cur = node
            elif v == '}':
                i -= 1
            else:
                node.val, node.vpos = v, vp
        else:  # bare token of a list
            node.val, node.vpos, node.key = t, p, None
    return root.kids


def definitions(nodes):
    """(name, node) of every top-level definition: events by id, everything else by key."""
    for d in nodes:
        if d.kids is None:
            continue
        if d.key in EVENTS:
            yield d.get('id') or d.key, d
        else:
            yield d.key, d


def norm(tok):
    return '#' if tok is not None and NUMBER.match(tok) else tok


class Literal:
    """One number. `stmt` = effect name + args with this statement's numbers as '#'."""
    __slots__ = ('file', 'defn', 'effect', 'param', 'value', 'pos', 'line', 'col', 'args', 'stmt', 'node', 'nth', 'const')

    @property
    def sig(self):
        return f'{self.stmt}@{self.param}' + (f'.{self.nth}' if self.nth else '')

    def whens(self):
        """Conditions around this statement (one list per enclosing block that has a limit), innermost first."""
        out, b = [], self.node.parent
        while b is not None and b.key is not None:
            for k in b.kids or ():
                if k.key == 'limit' and k is not self.node:
                    out.append(conditions(k))
            b = b.parent
        return out

    def path(self):
        out, b = [], self.node.parent
        while b is not None and b.parent is not None and b.parent.key is not None:
            out.append(b.key)
            b = b.parent
        return out[::-1]


def text_of(node):
    """Canonical one-line text of a flat statement: `effect{a=b c=d}` or `key=value`."""
    if node.kids is None:
        return f'{node.key}={node.val}' if node.key else str(node.val)
    return f'{node.key}{{{" ".join(text_of(k) for k in node.kids)}}}'


def conditions(block):
    """Every condition in a limit, nested logic flattened."""
    out = []
    for k in block.kids or ():
        if k.kids is None or k.flat:
            out.append(text_of(k))
        else:
            out += conditions(k)
    return out


def literals(text, file=''):
    """Every numeric literal of a script file, in file order."""
    starts = [0] + [m.end() for m in re.finditer('\n', text)]
    out = []
    tags = {}  # line -> {parameter: name in MEIOU's constants.txt}
    lines = enumerate(text.split('\n'), 1) if '`' in text else ()                 # line by line and not the long ones: the pattern can take ages
    for n, m in ((n, m) for n, line in lines if line.count('`') > 1 and len(line) <= 2000 for m in CONST.finditer(line)):
        tags[n] = {t.split('~')[1]: t.split('~')[0] for t in m.group(1).split('~~') if '~' in t}

    def emit(node, stmt_node, effect, args, stmt, param, name, nth):
        l = Literal()
        l.file, l.defn, l.effect, l.param, l.value = file, name, effect, param, float(node.val)
        l.pos, l.args, l.stmt, l.node, l.nth = node.vpos, args, stmt, stmt_node, nth
        l.line = bisect_right(starts, node.vpos)
        l.col = node.vpos - starts[l.line - 1] + 1
        l.const = tags.get(l.line, {}).get(param)
        out.append(l)

    def walk(block, name):
        if block.flat and any(k.val and NUMBER.match(k.val) for k in block.kids) and block.parent.key is not None:
            args = {k.key: k.val for k in block.kids if k.key}
            stmt = f'{block.key}{{{" ".join(f"{k.key}={norm(k.val)}" if k.key else norm(k.val) for k in block.kids)}}}'
            bare = 0
            for k in block.kids:
                if k.val and NUMBER.match(k.val):
                    if k.key is None:
                        bare += 1
                    emit(k, block, block.key, args, stmt, k.key, name, bare if k.key is None else 0)
            return
        for k in block.kids:
            if k.kids is not None:
                walk(k, name)
            elif k.key and k.val and NUMBER.match(k.val):
                emit(k, k, k.key, {}, f'{block.key}/{k.key}=#' if block.parent.key is not None else f'{k.key}=#', 'value', name, 0)

    if file.endswith('.lua'):
        return lua_literals(text, file, starts)
    for name, d in definitions(parse(text)):
        walk(d, name)
    return out


def lua_literals(text, file, starts):
    """defines: `NAME = number` (also NDefines.NGroup.NAME = number)."""
    out = []
    for m in re.finditer(r'^[ \t]*([\w.]+)\s*=\s*(-?[\d.]+)\s*,?', text, re.M):
        if not NUMBER.match(m.group(2)):
            continue
        l = Literal()
        name = m.group(1).split('.')[-1]
        l.file, l.defn, l.effect, l.param, l.value = file, name, name, 'value', float(m.group(2))
        l.pos, l.args, l.stmt, l.node, l.nth = m.start(2), {}, f'{name}=#', Node(name, m.start(1), None), 0
        l.line = bisect_right(starts, l.pos)
        l.col = l.pos - starts[l.line - 1] + 1
        l.const = None
        out.append(l)
    return out
