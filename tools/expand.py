#!/usr/bin/env python3
"""MEIOU script loader and macro expander (no dependencies).

Reproduces what MEIOU's own build (apply_scripts.py) does to a file, but lazily and memoised per (definition, arguments),
so the whole start simulation expands in seconds instead of producing gigabytes of text.

    lib = Library.from_dir('/path/MEIOUandTaxes1/src')            # or Library.from_ref(repo, 'origin/v3.0-ProjectionFix')
    ev  = lib.event('POP_StartUp.007')                            # Event: .immediate/.after/.options/.trigger/.fields
    for st in lib.expand(ev.immediate): ...                       # St(key, op, val, file, line, owner)

St.file/line/owner = where the statement is written (for key wrappers: the line of the set_key/check_key call).
St.val is a str (one token) or a list. A list holds St for `{ a = b }` blocks and str for bare-token lists.
`expand(body)` returns the fully expanded list. Results are shared objects: treat them as read-only.

Differences to apply_scripts.py, all deliberate and reported in `lib.notes`:
  * SYS-ProdSort.txt is `noinline` in the build (the engine expands it at load time). Pass inline_noinline=True (default) to
    expand it here too; the engine's result is the same text.
  * A call that cannot be resolved (typo in a key, raw variable passed to a *_by_var wrapper) stays in the tree as a
    statement; `is_unresolved()` recognises it. The engine drops such a statement.

CLI:  expand.py --src DIR | --ref REF [--repo DIR]  show NAME [k=v ...] | event ID | stats
Proof of equality with apply_scripts.py: expand_check.py
"""
import argparse, collections, io, os, re, subprocess, sys, tarfile

_block = re.compile(r'\#.*".*?".*')            # the build's four regexes, in the build's order
_string = re.compile(r'".*?"')
_comment = re.compile(r'#.*')
_punct = re.compile(r'(\[\[[\w&$]*\]|\^\^[\w&$]*\^|[\>\<\!\=]+|[\{\}\]^])')
OPS = {'=', '>', '<', '>=', '<=', '==', '!='}
CORE = re.compile(r'common/scripted_(effects|triggers)/(00-scripts|00-scripts_core|00-triggers|00-triggers_core|000-meta-\w+)\.txt$')
NOINLINE = ('common/scripted_effects/SYS-ProdSort.txt',)


class St:
    """one statement `key op val`; key '[p]' marks an unexpanded [[p] ...] block"""
    __slots__ = ('key', 'op', 'val', 'file', 'line', 'owner')

    def __init__(s, key, op, val, file, line, owner):
        s.key, s.op, s.val, s.file, s.line, s.owner = key, op, val, file, line, owner

    @property
    def block(s): return isinstance(s.val, list)

    def get(s, key, default=None):
        """last value of a field in this block"""
        r = default
        if isinstance(s.val, list):
            for c in s.val:
                if isinstance(c, St) and c.key == key: r = c.val
        return r

    def getall(s, key): return [c.val for c in s.val if isinstance(c, St) and c.key == key] if s.block else []

    def __repr__(s): return f'{s.key} {s.op} {text(s.val) if s.block else s.val}'


def text(body, ind=None):
    if isinstance(body, str): return body
    if ind is None:
        return '{ ' + ' '.join(c if isinstance(c, str) else f'{c.key} {c.op} {text(c.val)}' for c in body) + ' }'
    out = []
    for c in body:
        if isinstance(c, str): out.append('\t' * ind + c)
        elif c.block and c.val: out.append('\t' * ind + f'{c.key} {c.op} {{\n{text(c.val, ind + 1)}\n' + '\t' * ind + '}')
        else: out.append('\t' * ind + f'{c.key} {c.op} {"{ }" if c.block else c.val}')
    return '\n'.join(out)


def tokens(src):
    """same tokens as apply_scripts.parse_block, plus line numbers. (The build's quirks are per line, so a per-line scan
    is identical except for strings that span lines, which the build tears apart as well.)"""
    for n, l in enumerate(src.split('\n'), 1):
        if '#' in l: l = _block.sub('', l)
        if '"' in l:
            strs = _string.findall(l); l = _string.sub(' %s ', l)
        else: strs = ()
        if '#' in l: l = _comment.sub('', l)
        i = 0
        for t in _punct.sub(r' \1 ', l).split():
            if t == '%s' and i < len(strs): t = strs[i]; i += 1
            yield t, n


def parse(src, file):
    """-> list of St / str, as apply_scripts._parse_file"""
    root = []; stack = [(root, False)]           # (container, close-with-value)
    pend = None                                   # (key, op, line) waiting for its value
    for t, n in tokens(src):
        cur = stack[-1]
        if t in OPS:
            key = cur.pop() if isinstance(cur, list) else cur[0].pop()
            pend = (key, t, n)
        elif t == '{':
            new = []
            if pend: stack[-1][0].append(St(pend[0], pend[1], new, file, pend[2], None)); pend = None
            else: stack[-1][0].append(new)
            stack.append((new, False))
        elif t in ('}', ']', '^'):
            if len(stack) == 1: raise SyntaxError(f'{file}:{n}: surplus {t}')
            stack.pop()
        elif '[[' in t or '^^' in t:
            new = []
            stack[-1][0].append(St(t[1:], '[', new, file, n, None)); stack.append((new, False))
        elif pend:
            stack[-1][0].append(St(pend[0], pend[1], t, file, pend[2], None)); pend = None
        else: stack[-1][0].append(t)
    return root


class Event:
    __slots__ = ('id', 'kind', 'file', 'line', 'fields', 'immediate', 'after', 'options', 'trigger')

    def __init__(s, st):
        s.kind, s.file, s.line, s.fields = st.key, st.file, st.line, {}
        s.immediate, s.after, s.options, s.trigger = [], [], [], []
        for c in st.val:
            if not isinstance(c, St): continue
            if c.key == 'immediate': s.immediate += c.val
            elif c.key == 'after': s.after += c.val
            elif c.key == 'trigger': s.trigger += c.val
            elif c.key == 'option': s.options.append(c.val)
            elif not c.block: s.fields[c.key] = c.val
        s.id = s.fields.get('id')


_core = re.compile(r'(?:set|change|subtract|multiply|divide)_key(?:_by_var)?(?:_value|_lhs|_rhs|_which)?(?:_.*)?$'
                   r'|(?:check_key|is_key_equal)(?:_value|_lhs|_rhs)?(?:_.*)?$|export_to_key.*$|_[a-w]$')


def is_unresolved(st):
    """a leftover macro call: the engine does not know it and drops the statement"""
    return '$' in st.key or bool(_core.match(st.key))


class Library:
    def __init__(s, files, inline_noinline=True):
        """files: {relative path under src: text}"""
        s.files, s.notes, s.memo, s.parsed, s._core = files, [], {}, {}, {}
        s.defs, s.kind, s.where = {}, {}, {}
        for path in sorted(files):
            eff, trg = path.startswith('common/scripted_effects/'), path.startswith('common/scripted_triggers/')
            if not (eff or trg) or not path.endswith('.txt'): continue
            if path in NOINLINE and not inline_noinline: continue
            for st in s.tree(path):
                if not isinstance(st, St): continue
                if st.key in s.defs: s.notes.append(f'duplicate definition {st.key}: {s.where[st.key][0]} and {path}')
                body = st.val
                if trg and isinstance(body, list) and len(body) > 1 and not path.endswith('00-triggers.txt'):
                    body = [St('AND', '=', body, path, st.line, st.key)]
                s.defs[st.key], s.kind[st.key], s.where[st.key] = body, 'effect' if eff else 'trigger', (path, st.line)
                _own(body, st.key)
        s.events = {}

    # -- sources
    @classmethod
    def from_dir(cls, src, **kw):
        files = {}
        for top in ('common', 'events', 'decisions'):
            for d, _, fs in os.walk(os.path.join(src, top)):
                for f in fs:
                    if f.endswith('.txt'):
                        p = os.path.join(d, f); r = os.path.relpath(p, src).replace(os.sep, '/')
                        if cls._skip(r): continue
                        with open(p, encoding='latin-1', newline='') as h: files[r] = h.read().replace('\r', '')
        return cls(files, **kw)

    @classmethod
    def from_ref(cls, repo, ref, sub='MEIOUandTaxes1/src', **kw):
        raw = subprocess.run(['git', '-C', repo, 'archive', ref, f'{sub}/common', f'{sub}/events'], capture_output=True, check=True).stdout
        files = {}
        with tarfile.open(fileobj=io.BytesIO(raw)) as t:
            for m in t:
                r = m.name[len(sub) + 1:]
                if m.isfile() and r.endswith('.txt') and not cls._skip(r):
                    files[r] = t.extractfile(m).read().decode('latin-1').replace('\r', '')
        return cls(files, **kw)

    @staticmethod
    def _skip(r): return '/00-POP_Init-' in r

    def tree(s, path):
        if path not in s.parsed: s.parsed[path] = parse(s.files[path], path)
        return s.parsed[path]

    def event(s, eid):
        if not s.events:
            for p in sorted(s.files):
                if not p.startswith('events/'): continue
                for st in s.tree(p):
                    if isinstance(st, St) and st.key in ('country_event', 'province_event') and st.block:
                        e = Event(st); _own(st.val, 'event:' + str(e.id))
                        if e.id in s.events: s.notes.append(f'duplicate event id {e.id}')
                        else: s.events[e.id] = e
        return s.events.get(eid)

    # -- expansion
    def expand(s, body):
        """fully expand a list of statements"""
        out = []
        for f in body:
            if not isinstance(f, St): out.append(f); continue
            if f.key in s.defs:
                v = f.val
                r = s.call(f.key, () if v in ('yes', 'no') else s.args(v))
                # key wrappers (set_key ...): the statement belongs to the caller's line, not to the generated wrapper
                if s.core(f.key) and not CORE.match(f.file): r = [_at(x, f) for x in r]
                if v == 'no': out.append(St('NOT', '=', r, f.file, f.line, f.owner))
                else: out.extend(r)
            elif f.block and f.val and isinstance(f.val[0], St):
                out.append(St(f.key, f.op, s.expand(f.val), f.file, f.line, f.owner))
            else: out.append(f)
        return out

    def core(s, name):
        r = s._core.get(name)
        if r is None: r = s._core[name] = bool(CORE.match(s.where[name][0]))
        return r

    @staticmethod
    def args(v):
        if isinstance(v, str): return ()
        return tuple((a.key, a.val if isinstance(a.val, str) else text(a.val)) for a in v if isinstance(a, St))

    def call(s, name, args):
        k = (name, args); r = s.memo.get(k)
        if r is None:
            s.memo[k] = Ellipsis
            r = s.memo[k] = s.expand(_subst(s.defs[name], args))
        elif r is Ellipsis: raise RecursionError(f'recursive scripted call {name}')
        return r

    def body(s, name, args=()):
        """substituted but not yet expanded body (one level), for walkers that want to see the call tree"""
        return _subst(s.defs[name], tuple(args))


def _at(st, f):
    """copy of a small wrapper result with the file/line/owner of the call"""
    if not isinstance(st, St): return st
    return St(st.key, st.op, st.val if isinstance(st.val, str) else [_at(x, f) for x in st.val], f.file, f.line, f.owner)


def _own(body, owner):
    if isinstance(body, list):
        for c in body:
            if isinstance(c, St): c.owner = owner; _own(c.val, owner)
            elif isinstance(c, list): _own(c, owner)


def _rep(t, args):
    if '$' in t:
        for p, v in args: t = t.replace(f'${p}$', v)      # one parameter after the other, in the order of the call
    return t


def _subst(body, args):
    """apply_scripts.apply_paras"""
    if isinstance(body, str): return [_rep(body, args)]
    out = []
    for c in body:
        if isinstance(c, str): out.append(_rep(c, args))
        elif isinstance(c, list): out.append(_subst(c, args))
        elif c.op == '[':
            for p, _ in args:                             # kept once if the parameter is passed, whatever its value
                if c.key[1:-1] == p: out.extend(_subst(c.val, args)); break
        else: out.append(St(_rep(c.key, args), c.op, _rep(c.val, args) if isinstance(c.val, str) else _subst(c.val, args),
                            c.file, c.line, c.owner))
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--src'); ap.add_argument('--ref', default='origin/v3.0-ProjectionFix')
    ap.add_argument('--repo', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'meiou-a'))
    ap.add_argument('cmd', choices=['show', 'event', 'stats']); ap.add_argument('rest', nargs='*')
    a = ap.parse_args()
    lib = Library.from_dir(a.src) if a.src else Library.from_ref(a.repo, a.ref)
    if a.cmd == 'show':
        print(text(lib.call(a.rest[0], tuple(tuple(x.split('=', 1)) for x in a.rest[1:])), 0))
    elif a.cmd == 'event':
        e = lib.event(a.rest[0]); print(f'# {e.file}:{e.line} {e.kind}'); print(text(lib.expand(e.immediate), 0))
    else:
        lib.event(''); print(len(lib.defs), 'definitions,', len(lib.events), 'events'); print('\n'.join(lib.notes))


if __name__ == '__main__': main()
