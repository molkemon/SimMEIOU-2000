"""Every number of the script as an addressable literal: one compressed list per prepared tree, searched in memory.

Id: `<file>#<definition>#<path of block names>.<key>#<n>` (n counts equal paths inside the definition). When the engine
has a `params` command its list is used instead (ids are opaque to the server); this scanner is the stand-in."""
import difflib, gzip, json, re
from pathlib import Path

from .cache import Cache

TOKEN = re.compile(r'#[^\n]*|"[^"\n]*"?|[{}]|[<>!=]=|[=<>]|[^\s{}=<>!"#]+|!')
NUMBER = re.compile(r'[+-]?(?=[\d.]{1,40}\Z)(?:[0-9]+\.?[0-9]*|\.[0-9]+)\Z')
WORDS = re.compile(r'[^\s{}=<>!"#]+')
WORD = re.compile(r'[A-Za-z_][\w.]*')
FOLDERS = ('common/scripted_effects/', 'common/scripted_triggers/', 'common/scripted_functions/', 'events/SYS-', 'events/00-Province_Setup',
           'common/event_modifiers/', 'common/static_modifiers/')
MAX_ROWS, MAX_DEPTH, MAX_SCRIPT = 500_000, 200, 60 << 20      # numbers of a tree (MEIOU: 115,000), blocks in blocks, bytes of a file
NEAR = 2000                                                     # a statement in a longer line is cut out around its number
SHOWN = 200                                                     # letters of a statement that are kept
FIELDS = ('id', 'file', 'def', 'line', 'col', 'pos', 'stmt', 'text', 'key', 'used_by', 'of')     # order in a row


def scan(text, file):
    """rows (FIELDS without used_by and of) for one script file"""
    rows, seen = [], {}
    stack = []                              # [block name, position of the brace] from the definition inwards
    prev = op = None                        # last word, and the operator behind it
    prev_at = 0
    ends = [m.start() for m in re.finditer('\n', text)] + [len(text) + 1]
    line = 1

    def add(tok, pos, key):
        nonlocal line
        while ends[line - 1] < pos:
            line += 1
        start, end = (ends[line - 2] + 1 if line > 1 else 0), min(ends[line - 1], len(text))
        begin = start
        if end - start > 2 * NEAR:                                               # a whole file in one line
            start, end = max(start, pos - 100), min(end, pos + 100)
        if len(rows) >= MAX_ROWS:
            raise ValueError(f'{file}: too many numbers')
        if len(stack) > 1 and pos - NEAR < stack[-1][1] < start and '\n' not in text[stack[-1][1]:pos].strip('{\n\t '):
            start = text.rfind('\n', 0, stack[-1][1]) + 1                       # a short block over two lines
        defn = stack[0][0]
        base = f"{file}#{defn}#{'.'.join([s[0] for s in stack[1:]] + [key or ''])}"
        n = seen[base] = seen.get(base, -1) + 1
        stmt = re.sub(r'\s+', ' ', re.sub(r'#[^\n]*', '', text[start:end])).strip()[:SHOWN]
        rows.append((f'{base}#{n}', file, defn, line, pos - begin + 1, pos, stmt, tok,
                     subject(stmt, key)))

    for m in TOKEN.finditer(text):
        tok = m.group()
        c = tok[0]
        if c == '#':
            continue
        if c in '{}' or prev is not None and c not in '=<>!' and not op:
            if prev is not None and not op and stack and NUMBER.match(prev):    # a bare number in a list
                add(prev, prev_at, None)
        if c == '{':
            stack.append([prev[:200] if op else '', m.start()])
            if len(stack) > MAX_DEPTH:
                raise ValueError(f'{file}: blocks are nested too deep')
            prev = op = None
        elif c == '}':
            if stack:
                stack.pop()
            prev = op = None
        elif c in '=<>!':
            op = tok if prev is not None else None
        elif op:
            if stack and NUMBER.match(tok):
                add(tok, m.start(), prev)
            elif len(stack) == 1 and prev == 'id' and stack[0][0] in ('country_event', 'province_event'):
                stack[0][0] = tok
            prev = op = None
        else:
            prev, prev_at = tok, m.start()
    return rows


def subject(stmt, key):
    """the MEIOU key a statement works on: `lhs = X`, else the name in front of the number"""
    m = re.search(r'\blhs\s*=\s*([^\s{}=]+)', stmt)
    return m[1] if m else key


def around(text, pos, stmt, key):
    """(statement, key, class of people) of the number at `pos`, as its own block says them: a line can hold many statements, and the same
    argument of a call stands once for each class. In `text` comments are blanks"""
    brace, depth, least = pos, 0, max(0, pos - NEAR)
    while brace > least:
        brace -= 1
        if text[brace] == '}':
            depth += 1
        elif text[brace] == '{':
            if not depth:
                break
            depth -= 1
    else:
        return stmt, key, ''
    inner = re.sub(r'\{[^{}]*\}', '', text[brace + 1:pos])
    who, start, end = re.search(r'\bclass\s*=\s*([A-Z]{2})\b', inner), text.rfind('\n', 0, pos) + 1, text.find('\n', pos)
    if brace > start and (end if end >= 0 else len(text)) - start > SHOWN and (close := text.find('}', pos, end if end >= 0 else None)) >= 0:
        name = re.search(r'[\w.]*\s*=\s*\Z', text[max(start, brace - 100):brace])
        stmt = re.sub(r'\s+', ' ', (name[0] if name else '') + text[brace:close + 1])[:SHOWN]
    return stmt, subject(inner, key), who[1] if who else ''


def build(src, out, params=None):
    """writes the list `out` for the tree `src`; params = JSON lines file of the engine, if it made one"""
    src, rows, words = Path(src), [], {}
    if params:
        with open(params, encoding='utf-8') as f:
            for r in map(json.loads, f):
                if len(rows) >= MAX_ROWS or not NUMBER.match(r['text']):
                    raise ValueError(f"{r['file']}: too many numbers, or {r['text'][:40]} is none")
                rows.append((r['id'][:400], r['file'], r['def'], r['line'], r['col'], r['pos'], r['stmt'][:300], r['text'], r.get('key'), r.get('used_by', 0)))
    else:
        for p in sorted(src.rglob('*.txt')):
            rel = p.relative_to(src).as_posix()
            if not rel.startswith(FOLDERS) or '/00-POP_Init' in rel:
                continue
            if p.stat().st_size > MAX_SCRIPT:
                raise ValueError(f'{rel} is too large')
            text = p.read_bytes().decode('latin-1')
            for w in WORD.findall(text):
                words[w] = words.get(w, 0) + 1
            rows += scan(text, rel)
            if len(rows) > MAX_ROWS or len(words) > 5_000_000:
                raise ValueError('this source has too many numbers')
        rows = [(*r, max(0, words.get(r[2], 1) - 1)) for r in rows]
    texts = {f: re.sub(r'"[^"\n]*"?|#[^\n]*', lambda m: m[0] if m[0][0] == '"' else ' ' * len(m[0]), (src / f).read_bytes().decode('latin-1')) for f in {r[1] for r in rows}}
    for i, r in enumerate(rows):
        stmt, key, who = around(texts[r[1]], r[5], r[6], r[8])
        rows[i] = (*r[:6], stmt, r[7], key, r[9], who)
    tmp = Path(str(out) + '.tmp')
    tmp.write_bytes(gzip.compress(json.dumps(rows, ensure_ascii=False, separators=(',', ':')).encode('utf-8'), 2))
    tmp.replace(out)


class Literals:
    """the numbers of one tree"""

    def __init__(self, path):
        same = {}                                   # file and definition names repeat thousands of times
        rows = json.loads(gzip.decompress(Path(path).read_bytes()))
        self.rows = [(r[0], same.setdefault(r[1], r[1]), same.setdefault(r[2], r[2]), *r[3:]) for r in rows]
        self.by_id = {r[0]: r for r in self.rows}
        self.places = None
        self.nth, last, n = {}, None, 0             # which number of its line it is
        for r in sorted(self.rows, key=lambda r: (r[1], r[3], r[5])):
            n = n + 1 if (r[1], r[3]) == last else 0
            last = r[1], r[3]
            if n:
                self.nth[r[0]] = n

    def search(self, q='', file='', defn='', limit=100, offset=0):
        words, file, defn = q.lower().split()[:8], file.lower(), defn.lower()
        hits = [r for r in self.rows if (not file or file in r[1].lower()) and (not defn or defn in r[2].lower())
                and all(w in r[0].lower() or w in r[6].lower() or len(r) > 10 and w == r[10].lower() for w in words)] if words or file or defn else self.rows
        return {'total': len(hits), 'items': [self.item(r) for r in hits[offset:offset + limit]]}

    def find(self, ids):
        return {'total': len(hits := [r for i in ids if (r := self.by_id.get(i))]), 'items': [self.item(r) for r in hits]}

    def item(self, r):
        at = self.spot(r)
        return {'id': r[0], 'file': r[1], 'line': r[3], 'col': r[4], 'def': r[2], 'stmt': r[6], 'at': at, 'text': r[7], 'value': float(r[7]), 'key': self.about(r, at), 'used_by': r[9], 'of': r[10] if len(r) > 10 else ''}

    def spot(self, r):
        """where in its statement the number stands, None when that is not certain"""
        all = [m.start() for m in WORDS.finditer(r[6]) if NUMBER.match(m[0])]
        n = self.nth.get(r[0], 0)
        if n < len(all) and r[6].startswith(r[7], all[n]):
            return all[n]
        same = [p for p in all if WORDS.match(r[6], p)[0] == r[7]]      # a short block over two lines counts from the line above
        return same[0] if len(same) == 1 else None

    @staticmethod
    def about(r, at):
        """the MEIOU key or argument this number belongs to: a line can hold many"""
        last = r[0].split('#')[2].rpartition('.')[2] if r[0].count('#') >= 2 else ''
        if last not in ('', 'value') and not NUMBER.match(last):
            return last
        if at is None:
            return r[8]
        near = [m for m in re.finditer(r'\blhs\s*=\s*([^\s{}=]+)', r[6][:at])]
        return near[-1][1] if near and '}' not in r[6][near[-1].end():at] else r[8]

    def get(self, id):
        r = self.by_id.get(id)
        return dict(zip(FIELDS, r)) if r else None

    def at(self, file, line, col):
        """id of the number at a place"""
        if self.places is None:
            self.places = {r[1:2] + r[3:5]: r[0] for r in self.rows}
        return self.places.get((file, line, col))

    def values(self, files):
        files = set(files)
        return {r[0]: r[7] for r in self.rows if r[1] in files}


_cache = Cache(2)


def load(meta):
    """Literals of a prepared tree; the last two stay in memory"""
    path = Path(meta) / 'literals.json.gz'
    return _cache.get((str(path), path.stat().st_mtime_ns), lambda: Literals(path))


def skeleton(data):
    """a script file without its numbers, spaces and comments: equal skeletons differ in numbers only"""
    return ['0' if NUMBER.match(t) else t for t in TOKEN.findall(data.decode('latin-1')) if t[0] != '#']


# ---- what differs between two versions
MOST_PAIRS = 4_000_000                                          # beyond that the exact alignment would take too long


def changes(new, old, files):
    """numbers that differ between two trees (Literals), as a diff sees them: lines are matched first, and only then their numbers compared.
    By position alone, everything behind an inserted line would look changed.
    [{id, from, to, key, file, line, def, stmt}]: from is None = new, to is None = gone. Changed ones come first, in the order of the script"""
    files, sides = set(files), []
    for lits in (new, old):
        by = {}
        for r in lits.rows:
            if r[1] in files:
                by.setdefault((r[1], r[2]), []).append(r)
        sides.append(by)
    a, b = sides
    changed, added, gone = [], [], []
    for d in sorted(a.keys() | b.keys()):
        x, y = a.get(d, ()), b.get(d, ())
        x, y = sorted(x, key=lambda r: r[5]), sorted(y, key=lambda r: r[5])
        for was, now in moved(pairs(y, x)):
            if was is None:
                added.append((now, None, now, new))
            elif now is None:
                gone.append((was, was, None, old))
            elif float(was[7]) != float(now[7]):
                changed.append((now, was, now, new))
    out = []
    for r, was, now, lits in (*changed, *added, *gone):
        i = lits.item(r)
        out.append({'id': r[0], 'from': was and float(was[7]), 'to': now and float(now[7]), **{k: i[k] for k in ('key', 'file', 'line', 'def', 'stmt', 'of')}})
    return out


def pairs(old, new):
    """[(row or None, row or None)] of one definition without what is the same on both sides"""
    def path(r):
        """the statement around the number; not the blocks further out: an if around a hundred lines changes none of their numbers"""
        return '.'.join(r[0].rpartition('#')[0].rpartition('#')[2].split('.')[-2:])

    def tight(r):
        return re.sub(r'\s*([{}=])\s*', r'\1', r[6])

    def exact(r):
        return path(r), tight(r), r[7]

    def shape(r):
        return path(r), re.sub(r'(?<![\w.$])[+-]?(?:\d+\.?\d*|\.\d+)(?![\w$])', '0', tight(r))

    out = []
    for i, j, k, l in blocks([exact(r) for r in old], [exact(r) for r in new]):
        x, y = old[i:j], new[k:l]
        a, b = [shape(r) for r in x], [shape(r) for r in y]
        if a == b:
            out += zip(x, y)
            continue
        i = k = 0
        for i2, j2, k2, l2 in [*blocks(a, b), (len(x), len(x), len(y), len(y))]:
            out += zip(x[i:i2], y[k:k2])                        # the same statement around another number
            out += [(r, None) for r in x[i2:j2]] + [(None, r) for r in y[k2:l2]]
            i, k = j2, l2
    return out


MOVE = 12                                                       # so many numbers in a row that are the same elsewhere are a block that has moved


def moved(found):
    """what `pairs` found, without blocks that only stand in another place of the definition now"""
    if len(found) < 2 * MOVE:
        return found
    old, new = [w for w, _ in found if w], [n for _, n in found if n]
    key = lambda r: ('.'.join(r[0].rpartition('#')[0].rpartition('#')[2].split('.')[-2:]), re.sub(r'\s', '', r[6]), r[7])       # noqa: E731
    a, b, some = [key(r) for r in old], [key(r) for r in new], False
    for _ in range(200):
        m = difflib.SequenceMatcher(None, a, b, autojunk=False).find_longest_match()
        if m.size < MOVE:
            break
        some = True
        for n in range(m.size):                                 # taken out: nothing is equal to it any more
            a[m.a + n], b[m.b + n] = (None, m.a + n), (m.b + n, None)
    if not some:
        return found
    return pairs([r for r, k in zip(old, a) if k[0] is not None], [r for r, k in zip(new, b) if k[1] is not None or len(k) == 3])


def blocks(a, b):
    """[(i, j, k, l)]: a[i:j] stands where b[k:l] stands and they are not the same"""
    i, end = 0, min(len(a), len(b))
    while i < end and a[i] == b[i]:
        i += 1
    n = 0
    while n < end - i and a[-1 - n] == b[-1 - n]:
        n += 1
    x, y = a[i:len(a) - n], b[i:len(b) - n]
    if not x and not y:
        return []
    m = difflib.SequenceMatcher(None, x, y, autojunk=len(x) * len(y) > MOST_PAIRS)
    return [(i + p, i + q, i + r, i + s) for op, p, q, r, s in m.get_opcodes() if op != 'equal']
