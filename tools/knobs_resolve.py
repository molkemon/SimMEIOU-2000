"""Find the numbers of knobs/knobs.json in a MEIOU source tree.

    knobs_resolve.py SRC [--knobs FILE] [--json OUT] [-v]      SRC = folder with common/ and events/ (MEIOU's src)
    knobs_resolve.py --repo CHECKOUT --ref REF [...]           the same on a git ref, without a checkout

Prints every locator that is missing (statement gone), ambiguous (the number of matching statements changed and the
old value does not single one out) or changed (found, other value than at the reference ref). Exit code 1 when
something is missing or ambiguous.

Locator fields (all but `file` optional; every given one must hold):
  file            path below src/
  def | def_re    scripted effect/trigger name, event id or modifier name | regex for several of them
  const           name in MEIOU's constants.txt, tagged behind the number (`# `NAME~param``)
  effect          name of the statement
  args            {argument: value} the statement must carry (text compare)
  without         arguments it must not carry
  lhs_re          regex for its `lhs` argument
  param           the argument whose number is meant (default `value`)
  when            text inside a condition of an enclosing `limit`; only_when: of the innermost one
  after_when      we are in an `else`; text inside a condition of the branch before it
  near            text of another statement in the same block; near_up: that many blocks further out
  without_near    texts no statement in the same block may contain
  acts            an effect somewhere inside the enclosing if/else_if
  nonzero         skip zeros
  all             every matching number is meant, however many there are
  pick, of        otherwise: which of the matching numbers are meant (1-based, file order) and how many matched at the reference ref
  expect          their values at the reference ref
"""
import argparse, json, os, re, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pdxlit

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Tree:
    """Source files of a folder or a git ref, parsed once."""

    def __init__(self, src=None, repo=None, ref=None):
        self.src, self.repo, self.ref, self.cache = src, repo, ref, {}

    def read(self, path):
        if self.src:
            p = os.path.join(self.src, path)
            return open(p, encoding='latin-1', newline='').read() if os.path.exists(p) else None
        r = subprocess.run(['git', '-C', self.repo, 'show', f'{self.ref}:MEIOUandTaxes1/src/{path}'], capture_output=True)
        return r.stdout.decode('latin-1') if r.returncode == 0 else None

    def file(self, path):
        """{definition: [Literal]}; None when the file does not exist."""
        if path not in self.cache:
            text = self.read(path)
            if text is None:
                self.cache[path] = None
            else:
                d = {}
                for l in pdxlit.literals(text, path):
                    d.setdefault(l.defn, []).append(l)
                self.cache[path] = d
        return self.cache[path]


def siblings(l, up=0):
    """Texts of the other flat statements beside this one."""
    block = l.node.parent
    for _ in range(up):
        block = block.parent
    return [pdxlit.text_of(k) for k in block.kids if k is not l.node and (k.kids is None or k.flat)]


def contains(node, name):
    return any(k.key == name or (k.kids is not None and contains(k, name)) for k in node.kids)


def matches(l, c):
    """Does this number fit the locator (apart from which one of several is meant)?"""
    if 'const' in c:
        if l.const != c['const']:
            return False
    elif l.param != c.get('param', 'value'):
        return False
    if 'effect' in c and l.effect != c['effect']:
        return False
    if any(l.args.get(k) != str(v) for k, v in c.get('args', {}).items()) or any(k in l.args for k in c.get('without', ())):
        return False
    if 'lhs_re' in c and not re.fullmatch(c['lhs_re'], l.args.get('lhs', '')):
        return False
    if c.get('nonzero') and l.value == 0:
        return False
    if 'when' in c and not any(c['when'] in w for block in l.whens() for w in block):
        return False
    if 'only_when' in c and not any(c['only_when'] in w for w in (l.whens() or [[]])[0]):
        return False
    if 'after_when' in c:
        b = l.node.parent
        i = b.parent.kids.index(b) if b.key == 'else' else 0
        before = b.parent.kids[i - 1] if i else None
        if before is None or not any(c['after_when'] in w for k in before.kids or () if k.key == 'limit' for w in pdxlit.conditions(k)):
            return False
    if 'near' in c and not any(c['near'] in t for t in siblings(l, c.get('near_up', 0))):
        return False
    if any(n in t for n in c.get('without_near', ()) for t in siblings(l)):
        return False
    if 'acts' in c:
        b = l.node.parent
        while b is not None and b.key not in ('if', 'else_if'):
            b = b.parent
        if b is None or not contains(b, c['acts']):
            return False
    return True


def candidates(tree, c):
    """All numbers that fit, in file order; None when the file is gone."""
    defs = tree.file(c['file'])
    if defs is None:
        return None
    if 'def_re' in c:
        pool = [l for d, ls in defs.items() if re.fullmatch(c['def_re'], d) for l in ls]
    else:
        pool = defs.get(c['def'], [])
    return [l for l in pool if matches(l, c)]


def resolve(tree, c):
    """(status, [Literal], detail). Status: ok | changed | missing | ambiguous."""
    found = candidates(tree, c)
    if found is None:
        return 'missing', [], 'file is gone'
    if not found:
        return 'missing', [], 'no such statement'
    pick, of, expect = c.get('pick'), c.get('of'), c.get('expect')
    if c.get('all'):
        pick = list(range(1, len(found) + 1))
    elif len(found) != of:
        pick = [i for i, l in enumerate(found, 1) if l.value in expect]
        if len(pick) != len(c['pick']):
            return 'ambiguous', found, f'{len(found)} statements match, {of} at the reference'
    hits = [found[i - 1] for i in pick]
    if [l.value for l in hits] != expect:
        return 'changed', hits, f'{expect} -> {[l.value for l in hits]}'
    return 'ok', hits, ''


def literal_id(tree, l):
    """<file>#<definition>#<statement with # for numbers>@<parameter>#<n-th such statement of the definition>."""
    same = [x for x in tree.file(l.file)[l.defn] if x.sig == l.sig]
    return f'{l.file}#{l.defn}#{l.sig}#{next(i for i, x in enumerate(same, 1) if x is l)}'


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('src', nargs='?')
    p.add_argument('--repo')
    p.add_argument('--ref')
    p.add_argument('--knobs', default=os.path.join(HERE, 'knobs', 'knobs.json'))
    p.add_argument('--json', help='write {knob: {available, mode, value, targets: [{id, file, line, col, value}]}}')
    p.add_argument('-v', action='store_true', help='print every target')
    a = p.parse_args()
    if not a.src and not (a.repo and a.ref):
        p.error('give SRC or --repo and --ref')
    tree = Tree(a.src, a.repo, a.ref)
    data, count, out = json.load(open(a.knobs, encoding='utf-8')), {}, {}
    for k in data['knobs']:
        hits, usable = [], True
        for c in k['locators']:
            status, found, detail = resolve(tree, c)
            count[status] = count.get(status, 0) + 1
            if status != 'ok':
                print(f'{status:9} {k["id"]}: {c["file"]} {c.get("def") or c.get("def_re")} {c.get("const") or c.get("effect")} {c.get("args", "")}: {detail}')
            if status in ('missing', 'ambiguous'):
                usable = False
            else:
                hits += found
        if a.v:
            for l in hits:
                print(f'          {k["id"]} = {l.value:g}  {l.file}:{l.line}:{l.col}')
        vals = {l.value for l in hits}
        mode = 'scale' if len(vals) > 1 else k['mode']
        if usable and mode != k['mode']:
            print(f'split     {k["id"]}: its numbers differ here, so it becomes a factor: {sorted(vals)}')
        out[k['id']] = {'available': usable, 'mode': mode, 'value': 1.0 if mode == 'scale' else hits[0].value if usable else None, 'targets': [
            {'id': literal_id(tree, l), 'file': l.file, 'line': l.line, 'col': l.col, 'value': l.value} for l in hits]}
    print(f'{len(data["knobs"])} knobs, {sum(count.values())} locators: ' + ', '.join(f'{v} {k}' for k, v in sorted(count.items())))
    if a.json:
        json.dump(out, open(a.json, 'w', encoding='utf-8'), indent=1)
    return 1 if count.get('missing') or count.get('ambiguous') else 0


if __name__ == '__main__':
    sys.exit(main())
