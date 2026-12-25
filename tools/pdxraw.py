"""Paradox script parsing that keeps positions in the raw text, for minimal in-place edits.

parse(s, start, end) -> [Node]: top-level statements of s[start:end] (comments skipped). Node: key, op, val (leaf
text or None), ks (key start), vs (value start; the '{' of a block), ve (end, just after the value), kids (list or
None for leaves).
Helpers for line-based moves (seg) and wrapping a statement in a block (wrap), plus a small pretty-printer (fmt) in
MEIOU's style (tabs, short leaf blocks on one line).
"""
import re

_tok = re.compile(r'"[^"]*"|[^\s={}<>#"]+')
_op = re.compile(r'<=|>=|=|<|>')


class Node:
    __slots__ = ('key', 'op', 'val', 'ks', 'vs', 've', 'kids')

    def __init__(self, key, op, val, ks, vs, ve, kids):
        self.key, self.op, self.val, self.ks, self.vs, self.ve, self.kids = key, op, val, ks, vs, ve, kids

    def child(self, key):
        return next((k for k in self.kids or () if k.key == key), None)

    def __repr__(self):
        return f'Node({self.key} {self.op} {self.val if self.kids is None else "{%d}" % len(self.kids)})'


def skip(s, i, end):
    while i < end:
        c = s[i]
        if c in ' \t\r\n':
            i += 1
        elif c == '#':
            j = s.find('\n', i)
            i = end if j < 0 or j > end else j
        else:
            break
    return i


def block_end(s, i):
    """i = index of '{'; index just after the matching '}'."""
    depth, j = 0, i
    while j < len(s):
        c = s[j]
        if c == '"':
            j = s.index('"', j + 1)
        elif c == '#':
            j = s.find('\n', j)
            if j < 0:
                break
            continue
        elif c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return j + 1
        j += 1
    raise ValueError('unbalanced braces')


def parse(s, start=0, end=None):
    end = len(s) if end is None else end
    out, i = [], start
    while True:
        i = skip(s, i, end)
        if i >= end:
            return out
        if s[i] == '{':                                   # anonymous block (lists of blocks)
            e = block_end(s, i)
            out.append(Node('', None, None, i, i, e, parse(s, i + 1, e - 1)))
            i = e
            continue
        m = _tok.match(s, i)
        assert m, s[i:i + 80]
        key, ks = m.group(0), i
        j = skip(s, m.end(), end)
        mo = _op.match(s, j)
        if not mo:                                        # bare token (list item)
            out.append(Node(key, None, key, ks, ks, m.end(), None))
            i = m.end()
            continue
        j = skip(s, mo.end(), end)
        if s[j] == '{':
            e = block_end(s, j)
            out.append(Node(key, mo.group(0), None, ks, j, e, parse(s, j + 1, e - 1)))
        else:
            mv = _tok.match(s, j)
            assert mv, s[j:j + 80]
            e = mv.end()
            out.append(Node(key, mo.group(0), mv.group(0), ks, j, e, None))
        i = e


def indent_of(s, pos):
    ls = s.rfind('\n', 0, pos) + 1
    return re.match(r'[ \t]*', s[ls:]).group(0)


def seg(s, n, with_comments=True):
    """Line range [a, b) holding node n alone: from its line start (plus the comment lines right above it) to the end
    of its last line. Asserts that nothing else shares those lines (except a trailing comment)."""
    a = s.rfind('\n', 0, n.ks) + 1
    assert not s[a:n.ks].strip(), ('shares its first line', s[a:n.ve][:120])
    b = s.find('\n', n.ve)
    b = len(s) if b < 0 else b + 1
    rest = s[n.ve:b].strip()
    assert not rest or rest.startswith('#'), ('shares its last line', s[n.ks:b][:160])
    if with_comments:
        while a > 0:
            p = s.rfind('\n', 0, a - 1) + 1
            if s[p:a].strip().startswith('#'):
                a = p
            else:
                break
    return a, b


def dedent(text, tabs=1):
    """Re-indent a block of lines: common leading whitespace removed, then `tabs` tabs added."""
    lines = text.rstrip('\n').split('\n')
    lead = [re.match(r'[ \t]*', l).group(0) for l in lines if l.strip()]
    n = min((len(x.expandtabs(4)) for x in lead), default=0)
    out = []
    for l in lines:
        if not l.strip():
            out.append('')
            continue
        w = re.match(r'[ \t]*', l).group(0)
        extra = len(w.expandtabs(4)) - n
        out.append('\t' * tabs + '\t' * (extra // 4) + ' ' * (extra % 4) + l[len(w):].rstrip())
    while out and not out[-1]:
        out.pop()
    while out and not out[0]:
        out.pop(0)
    return '\n'.join(out) + '\n'


def wrap(text, outer, head, ind):
    """text = one or more statements starting at a position indented by `ind`; returns them inside
    `outer = { head ... }` (one line if short, else one statement per line, inner lines one tab deeper)."""
    h = (head + ' ') if head else ''
    if '\n' not in text and len(ind.expandtabs(4)) + len(outer) + len(h) + len(text) < 110:
        return f'{outer} = {{ {h}{text} }}'
    lines = text.split('\n')
    body = [ind + '\t' + lines[0]] + [('\t' + l) if l.strip() else l for l in lines[1:]]
    return f'{outer} = {{\n' + (f'{ind}\t{head}\n' if head else '') + '\n'.join(body) + f'\n{ind}}}'


# ----------------------------------------------------------------------------- pretty printer
def _leaf(n):
    return n.kids is None


def _inline(n, budget):
    if n.kids is None:
        return f'{n.key} {n.op} {n.val}' if n.op else n.key
    if n.key in ('if', 'else_if', 'else', 'trigger', 'effect', 'immediate', 'option', 'hidden_effect') and len(n.kids) > 1:
        return None
    if len(n.kids) > 3:
        return None
    if sum(k.kids is not None for k in n.kids) > 1:
        return None
    parts = []
    for k in n.kids:
        t = _inline(k, budget)
        if t is None:
            return None
        parts.append(t)
    t = f'{n.key} {n.op} {{ ' + ' '.join(parts) + ' }' if parts else f'{n.key} {n.op} {{ }}'
    return t if len(t) <= budget else None


def fmt(nodes, depth=0):
    """MEIOU-style text for nodes: tabs, one statement per line, short blocks of leaves on one line."""
    out = []
    for n in nodes:
        ind = '\t' * depth
        t = _inline(n, 100 - 4 * depth) if depth or n.kids is None else None   # definitions: always one per line
        if t is not None:
            out.append(ind + t)
        else:
            out.append(f'{ind}{n.key} {n.op} {{')
            out.append(fmt(n.kids, depth + 1).rstrip('\n'))
            out.append(ind + '}')
    return '\n'.join(x for x in out if x != '') + '\n'


def fmt_text(text, depth=0):
    return fmt(parse(text), depth)


def fmt_file(s):
    """A whole script file in MEIOU's layout (fmt): comment lines and blank lines between top-level statements stay;
    a statement with a comment inside stays as written."""
    out, i = [], 0
    for n in parse(s):
        gap = s[i:n.ks]
        out.append(gap)
        raw = s[n.ks:n.ve]
        if '#' in raw or n.op is None:
            out.append(raw)
        else:
            out.append(fmt([n]).rstrip('\n'))
        i = n.ve
    out.append(s[i:])
    t = ''.join(out)
    t = re.sub(r'(?m)[ \t]+$', '', t)
    return t.rstrip('\n') + '\n'
