"""Changed numbers back into MEIOU's files (docs/API.md, contract addition 8).

  plan()     which bytes of which files change: every number of a run is found again in the target, numbers of constants.txt are written in
             all their places, and what is not certain becomes a conflict that a person decides. Pure: reads only
  Saves      writes a plan into a folder of this machine: all files or none, with a backup and undo
  handlers   /changes (for everybody: the same as text, patch or zip) and /apply (only on the machine itself)

A target is a Tree (the version of the run itself) or the Folder the numbers came from. Files are bytes: only the digits of a number are ever
replaced. What may be written at all says home(): own numbers of a folder or branch of this machine, back into that folder. Everything from
GitHub stays a download, so that no branch of a stranger can get near the files of this machine with a click."""
import json, os, re, secrets, stat, threading, time
from bisect import bisect_right
from contextlib import suppress
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

from starlette.exceptions import HTTPException

from . import exports, literals, plugins, specs
from .errors import Fail
from .files import create, replace
from .gitio import GitError, Repo
from .sources import folder_git, local_dir, split_id
from .threads import in_thread
from .trees import SRC, START_STATE, blob_id, safe

CONSTANTS, BOM = 'constants.txt', '\xef\xbb\xbf'                  # the mark as it looks when bytes are read as latin-1
NUM = re.compile(r'[+-]?(?=[\d.])\d*\.?\d*\Z', re.A)
DIGITS = re.compile(rb'[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)\Z')
WRITABLE = re.compile(r'(?:(?!\.)[^/]+/)+(?!\.)[^/]+\.txt\Z|constants\.txt\Z', re.I)      # script in the folders of src; nothing hidden, no programs
MERGE = re.compile(rb'^(<<<<<<<|>>>>>>>) ', re.M)
SHOWN_DIFF, SHOWN_NUMBERS, SHOWN_CANDIDATES, SHOWN_PLACES = 200_000, 400, 12, 40
MANY, FEW_NUMBERS = 400, 8                                       # a file with more changed numbers than MANY is summed up, with the first few as an example
MOST_LINE, MOST_ITEMS, MOST_TAGS = 2000, 20, 5000                # characters and names of a line with constants, names in a file (MEIOU: 234, 1, some dozens)
MOST_SCRIPT, MOST_TOGETHER = 40 << 20, 100 << 20                # bytes of a script file that is taken apart, and of all files of a request
MOST_TARGET = 200 << 20                                         # bytes of one file that is read
KEEP, TOKEN_LIFE, MOST_TOKENS = 100, 3600, 40                   # backups, seconds and number of previews that can still be saved
KEEP_STARTS = 2                                                  # backups of start states: 130 MB each
# files that a script of MEIOU writes: (file, script, what it is made of)
GENERATED = [(re.compile(p), by, src) for p, by, src in (
    (r'events/00-Province_Setup\.txt', 'provsize.py', 'the map and the climate and soil images'),
    (r'events/POP_Soil\.txt', 'soil.py', 'soil.png and the map'),
    (r'events/00-POP_Init-\d+\.txt', 'saveparse4.py', 'a save game made after a new sim'),
    (r'common/scripted_effects/SYS-ProdSort\.txt', 'prod_sort_createeffects.py', 'the list ORDER in that script and vars.txt'),
    (r'common/scripted_(effects|triggers)/SYS-RightsSteps\.txt', 'Rightswriter.py', 'RightsRaise.csv, RightsLower.csv and RightsCrownlandButtonUI.csv'),
    (r'common/scripted_effects/SYS-AI_Reform_Misc\.txt', 'ReformAIWriter.py', 'ReformDesire.csv'),
    (r'common/scripted_(effects/00-scripts|triggers/00-triggers)(_core)?\.txt', 'keys_2_createeffects.py', 'vars.txt'),
    (r'common/scripted_triggers/SYS-Advisors_Misc\.txt|common/advisortypes/00_\w+_advisors\.txt', 'AdvisorWriter.py', 'advisors.csv'),
    (r'common/mercenary_companies/01_ScaledMercenaryCompanies\.txt', 'MercenaryCompanyScaledWriter.py', 'MercenaryScaling.csv'),
    (r'(common/\w+|events|decisions)/MEC-Expeditions\w*\.txt', 'MEC-Expeditions_Writer.py', 'that script'))]
BESIDE = b' \t\r\n{}=<>!"#:'                                       # what can stand beside a number
SAYS_SO = re.compile(rb'(?:generated|written|made) (?:by|with|from) [^\n]{0,60}?([\w-]+\.py)', re.I)
# what a download does where a person would be asked: exactly the run, and constants.txt together with it
AS_IN_RUN = {'constant_differs': 'both', 'constant_partial': 'all', 'constant_values': 'script', 'generated': 'write', 'value': 'ours', 'moved': 'skip', 'missing': 'skip'}


# ------------------------------------------------------------------------------------------------ targets
class Tree:
    """the files of a prepared version, as they are stored"""
    local = False

    def __init__(self, trees, key):
        self.trees, self.key, self.names, self.cache = trees, key, trees.files(key), {}

    def peek(self, file):
        return (self.trees.path(self.key) / file).read_bytes() if file in self.names else None

    def read(self, file):
        if file not in self.cache:
            self.cache[file] = self.peek(file)
        return self.cache[file]

    def scripts(self):
        """script files in folders, the ones constants.py goes through. The start state is not needed for a tree and has no tags"""
        return [f for f in self.names if '/' in f and f.endswith('.txt')]


class Folder:
    """MEIOU's src in a folder of this machine, as it is now"""
    local = True

    def __init__(self, path, data):
        self.path = Path(path)
        from .trees import Trees
        self.root = Trees.find_src(self.path).resolve()
        if self.root.is_relative_to(Path(data).resolve()):
            raise Fail(422, 'that folder belongs to SimMEIOU itself', 'choose your own MEIOU folder')
        self.cache = {}

    def place(self, file):
        """path of a file below src; refuses links and everything that leads out of the folder"""
        p = self.root / file
        if not safe(file) or os.path.normcase(os.path.realpath(p)) != os.path.normcase(str(p)):
            raise Fail(422, f'{file[:200]} is a link or lies outside the folder', 'SimMEIOU writes only into real files of the folder itself')
        return p

    def peek(self, file):
        p = self.place(file)
        try:
            st = os.lstat(p)
            if not stat.S_ISREG(st.st_mode) or st.st_size > MOST_TARGET:
                raise Fail(422, f'{file[:200]} is no usual file')
            return p.read_bytes()
        except FileNotFoundError:
            return None
        except OSError as e:
            raise Fail(409, f'{file[:200]} cannot be read', e.strerror) from None

    def read(self, file):
        if file not in self.cache:
            self.cache[file] = self.peek(file)
        return self.cache[file]

    def scripts(self):
        out = []
        for top, dirs, files in os.walk(self.root):                 # does not follow links
            dirs[:] = sorted(d for d in dirs if d[0] != '.')
            rel = Path(top).relative_to(self.root).as_posix()
            if rel != '.':
                out += [f'{rel}/{f}' for f in sorted(files) if f.endswith('.txt') and f[0] != '.' and safe(f'{rel}/{f}')
                        and not os.path.islink(os.path.join(top, f))]
        return out


# ------------------------------------------------------------------------------------------------ MEIOU's constants.txt
def number(text):
    try:
        return Decimal(text) if NUM.match(text) else None
    except ArithmeticError:
        return None


def tags(text):
    """[(name, position, number text)]: every number that MEIOU's constants.py would rewrite. Its rule is the pattern `{.+#.*`(.+)`` in one
    line, items NAME~parameter split at ~~, and every `parameter = number` of what matched. Here without the pattern's search, which takes
    ages in lines made for that"""
    out, end, count = [], -1, 0
    while (last := text.find('`', end + 1)) >= 0:
        start, end = text.rfind('\n', 0, last) + 1, text.find('\n', last)
        end = len(text) if end < 0 else end
        if end - start > MOST_LINE:
            continue
        last = text.rfind('`', start, end)
        first = text.rfind('`', start, last - 1)
        mark = text.rfind('#', start, first) if first >= 0 else -1
        brace = text.find('{', start, mark - 1) if mark > start + 1 else -1
        if brace < 0:
            continue
        for item in text[first + 1:last].split('~~')[:MOST_ITEMS]:
            part = item.split('~')
            if len(part) > 1 and 0 < len(part[1]) <= 100:
                if (count := count + 1) > MOST_TAGS:
                    raise Fail(422, 'a script file has too many names of constants')
                out += [(part[0], brace + n.start(1), n[1]) for n in re.finditer(re.escape(part[1]) + r'\s{0,40}=\s{0,40}(\+?-?[0-9]*\.?[0-9]*)', text[brace:last + 1]) if number(n[1]) is not None]
    return out


def constants(text):
    """{name: [(position, value text)]} of constants.txt; the last one of a name counts"""
    out, at = {}, 0
    for line in text.split('\n'):
        name, colon, value = line.split('#', 1)[0].partition(':')
        if colon and ':' not in value and value.strip():
            out.setdefault(name.strip().removeprefix(BOM), []).append((at + len(name) + 1 + len(value) - len(value.lstrip()), value.strip()))
        at += len(line) + 1
    return out


# ------------------------------------------------------------------------------------------------ finding a number again
class Index:
    """the numbers of one script file, by position and by definition"""

    def __init__(self, pdx, data, file):
        if len(data) > MOST_SCRIPT:
            raise Fail(422, f'{file} is too large')
        self.text = data.decode('latin-1')                          # one character per byte
        plain = self.text.replace('`', "'")                         # the marks of constants are read by tags(); so the reader need not search for them
        self.at, self.defs, self.ways, self.equal, self.nth, self.like = {}, {}, {}, {}, {}, {}      # like: definitions with the same numbers in the source
        try:
            for l in pdx.literals('   ' + plain[3:] if plain.startswith(BOM) else plain, file):
                way = (l.sig, *l.path())                            # statement without its numbers, and the blocks around it
                d, w = self.defs.setdefault(l.defn, []), self.ways.setdefault(l.defn, [])
                self.at[l.pos], self.nth[l.pos] = l, len(d)
                self.equal.setdefault((l.defn, way), []).append(len(d))
                d.append(l), w.append(way)
        except RecursionError:
            raise Fail(422, f'{file}: blocks are nested too deep') from None
        self.starts = [0] + [m.end() for m in re.finditer('\n', self.text)]

    def line(self, pos):
        return bisect_right(self.starts, pos)

    def show(self, pos):
        n = self.line(pos)
        end = self.starts[n] if n < len(self.starts) else len(self.text)
        return re.sub(r'\s+', ' ', self.text[max(self.starts[n - 1], pos - 150):min(end, pos + 100)].split('#')[0]).strip()


def find(a, b, pos):
    """(the number of index b that is the one at pos in index a, or None, [those it might be])"""
    s = a.at.get(pos)
    if not s:
        return None, []
    mine, theirs, n = a.ways[s.defn], b.ways.get(s.defn, []), a.nth[pos]
    if s.defn not in b.like:
        b.like[s.defn] = mine == theirs
    if b.like[s.defn]:
        return b.defs[s.defn][n], []
    way = mine[n]
    same, here = a.equal[s.defn, way], b.equal.get((s.defn, way), [])
    if len(here) == len(same):
        i = here[same.index(n)]
        around = [[w[j] if 0 <= j < len(w) else None for j in range(k - 2, k + 3)] for w, k in ((mine, n), (theirs, i))]
        if len(here) == 1 or around[0] == around[1]:                # equal statements: only with equal neighbours
            return b.defs[s.defn][i], []
    return None, [b.defs[s.defn][i] for i in here] or [l for l in b.defs.get(s.defn, ()) if l.sig == s.sig]


# ------------------------------------------------------------------------------------------------ the plan
class Plan:
    def __init__(self):
        self.writes = {}                # file -> {position: (old text, new text, literal)}
        self.conflicts, self.warnings, self.already = [], [], 0
        self.saved = set()              # the parts of the run (fixes, climate, knobs) whose numbers are written or there already
        self.reads = {}                 # file -> sha256 of what the plan is based on
        self.new = {}                   # file -> (old bytes, new bytes)

    @property
    def open(self):
        return [c for c in self.conflicts if c['choice'] is None]


def plan(edits, source, target, pdx, simulated, choices=None, defaults=None):
    """edits = [{id, file, pos, text, value, by, exact, factor}] of numbers in `source`. simulated(file, position) = is it one of the
    numbers the simulation reads. choices = {conflict id or kind: option}, defaults = {kind: option} for what nobody chose"""
    out, choices, defaults = Plan(), choices or {}, defaults or {}
    indexes, read = {}, 0
    places, kept = [], set()                           # places = [(edit, file, position, text now)]; kept = where somebody chose the folder's value

    def noted(file, data):
        nonlocal read
        if data is not None and MERGE.search(data):
            raise Fail(409, f'{file} has unresolved merge conflicts', 'finish the merge first')
        if file not in out.reads and (read := read + len(data or b'')) > MOST_TOGETHER:
            raise Fail(422, 'the files with these numbers are too large together')
        out.reads.setdefault(file, sha256(data).hexdigest() if data is not None else None)
        return data

    def index(side, file):
        if (side, file) not in indexes:
            indexes[side, file] = Index(pdx, side.read(file) or b'', file)
        return indexes[side, file]

    def ask(id, kind, options, **more):
        """the option somebody chose for a conflict, or None"""
        have = [o['id'] for o in options]
        many = choices.get(kind)                                    # one answer for all of a kind, but never for places in the script
        choice = next((c for c in (choices.get(id), None if str(many).startswith('at:') else many, defaults.get(kind)) if c in have), None)
        out.conflicts.append({'id': id, 'kind': kind, **more, 'options': options, 'choice': choice})
        return choice

    # ---- 1. where each number is now, and whether it still has the value the run started from
    for file in sorted({e['file'] for e in edits}):
        a, b = source.read(file), noted(file, target.read(file))
        for e in sorted((e for e in edits if e['file'] == file), key=lambda e: e['pos']):
            if a is None or a[e['pos']:e['pos'] + len(e['text'])] != e['text'].encode('latin-1'):
                raise Fail(500, 'the numbers of this run do not fit its source files')
            if a == b:
                places.append((e, file, e['pos'], e['text']))
                continue
            ia = index(source, file)
            lit, others = find(ia, index(target, file), e['pos']) if b is not None else (None, [])
            ib, at = index(target, file) if b is not None else None, file
            about = {'number': e['id'], 'file': file, 'was': e['text'], 'ours': e['value'], 'stmt': ia.show(e['pos'])}
            picked = lit is None
            if lit is None:
                maybe, skip = others[:SHOWN_CANDIDATES], {'id': 'skip', 'label': 'leave it out'}
                if not maybe:
                    ask('missing:' + e['id'], 'missing', [skip], **about, text='This statement does not exist in the folder any more.')
                    continue
                got = ask('moved:' + e['id'], 'moved', [*({'id': f'at:{n}', 'label': f'{file} line {ib.line(l.pos)}: {ib.show(l.pos)}'} for n, l in enumerate(maybe)), skip], **about,
                          text='The script around this number was changed in the folder since the run, so its place is not certain.')
                if got in (None, 'skip'):
                    continue
                lit = maybe[int(got[3:])]
            now = ib.text[lit.pos:lit.pos + len(re.match(r'[^\s{}=<>!"#]+', ib.text[lit.pos:])[0])]
            if number(now) not in (number(e['text']), number(e['value'])) and not picked:
                options = [{'id': 'ours', 'label': f"write {e['value']}"}, {'id': 'theirs', 'label': f'keep {now}'}]
                if e.get('factor') is not None:
                    try:
                        scaled = specs.rounded(number(now) * e['factor'], now)
                    except (ArithmeticError, TypeError):
                        raise Fail(422, f"{now} x {plain(e['factor'])} in {file} is no number for the script") from None
                    options.insert(1, {'id': 'scaled', 'label': f"write {scaled}: {now} x {plain(e['factor'])}"})
                got = ask('value:' + e['id'], 'value', options, **{**about, 'line': ib.line(lit.pos)}, theirs=now,
                          text=f"The folder has {now} here, the run started from {e['text']}.")
                if got in (None, 'theirs'):
                    kept |= {(at, lit.pos)} if got else set()
                    continue
                if got == 'scaled':
                    e = {**e, 'value': scaled, 'exact': None}
            places.append((e, at, lit.pos, now))

    # ---- 2. numbers with a second home in constants.txt
    book = constants((noted(CONSTANTS, target.read(CONSTANTS)) or b'').decode('latin-1'))
    mine = {}                                                       # file -> {position: name} of the tags where numbers are changed
    for _, file, _, _ in places:
        if file not in mine:
            mine[file] = {p: name for name, p, _ in tags(target.read(file).decode('latin-1'))}
    touched = {}
    for p in places:
        if name := mine[p[1]].get(p[2]):
            touched.setdefault(name, []).append(p)
    changed = {(e['file'], e['pos']) for e in edits}
    everywhere = tagged(target, None if target.local else touched, lambda name, file, data: noted(file, data) if name in touched else None)
    before = tagged(source, touched) if touched and source is not target else None
    for name in sorted(touched):
        ours, spots = touched[name], everywhere[name]
        known = {(f, p) for _, f, p, _ in ours}
        values = sorted({e['value'] for e, *_ in ours}, key=Decimal)
        have = book.get(name)
        const = number(have[-1][1]) if have else None
        value, how = values[0], 'both'
        about = {'name': name, 'constant': have[-1][1] if have else None, 'ours': ' / '.join(values), 'places': [{'file': f, 'line': line, 'value': t} for f, _, t, line in spots[:SHOWN_PLACES]]}
        others = [(f, p) for f, p, t, _ in spots if (f, p) not in known and number(t) != number(value)]
        untouched = any((f, p) not in changed and simulated(f, p) and number(t) != number(value) for f, p, t, _ in (before or everywhere)[name])
        every = {'id': 'all', 'label': f'write {value} in all {len(spots)} places and in constants.txt'}
        script = {'id': 'script', 'label': 'write only the numbers of the run; the next run of constants.py takes them back'}
        skip = {'id': 'skip', 'label': 'leave this constant out'}
        if len(values) > 1:
            how = ask('constant:' + name, 'constant_values', [*({'id': f'all:{v}', 'label': f'write {v} everywhere'} for v in values), script, skip], **about,
                      text=f'{name} is one constant, but the run gives its places different values.')
            if how and how.startswith('all:'):
                how, value = 'all', how[4:]
        elif others and (untouched or kept & set(others)):          # numbers the run read with another value. Places the simulation never reads just follow
            how = ask('constant:' + name, 'constant_partial', [every, script, skip], **about,
                      text=f'{name} stands in {len(spots)} places and the run changed {len(ours)} of them. Together they are one constant, so the result will differ from the run if all are written.')
        elif const is not None and const != number(value) and any(number(now) != const for *_, now in ours):
            how = ask('constant:' + name, 'constant_differs', [{'id': 'both', 'label': f'write {value} into the script and constants.txt'}, {**script, 'label': f'write only the script; constants.txt keeps {have[-1][1]}, and the next run of constants.py takes the change back'}, skip],
                      **about, text=f'{name} is {have[-1][1]} in constants.txt but {ours[0][3]} in the script already.')
        if how in (None, 'skip'):
            places = [p for p in places if (p[1], p[2]) not in known]
            continue
        if not have:
            out.warnings.append(f'constants.txt has no {name}, though the script names it: only the script is changed')
        elif const is None:
            out.warnings.append(f'constants.txt gives {name} no number: only the script is changed')
        if how == 'script':
            out.warnings.append(f'constants.txt keeps {have[-1][1] if have else "nothing"} for {name}: the next run of constants.py takes your change back')
            continue
        if const is not None and const != number(value) and any(number(now) != const for *_, now in ours):
            out.warnings.append(f'{name} was {have[-1][1]} in constants.txt and {ours[0][3]} in the script: both are {value} now')
        same = number(value)
        if all(number(t) == same for _, _, t, _ in spots) and (const is None or const == same):
            places = [p for p in places if (p[1], p[2]) not in known]
            out.already += len(known)
            out.saved.update(*(e.get('parts', ()) for e, *_ in ours))
            continue
        places = [({**p[0], 'value': value}, *p[1:]) if (p[1], p[2]) in known else p for p in places]
        because = {'id': None, 'by': f'constant:{name}', 'value': value, 'exact': None, 'text': None}
        places += [(because, f, p, t) for f, p, t, _ in spots if (f, p) not in known]
        if const is not None:
            places += [(because, CONSTANTS, p, t) for p, t in have]

    if odd := sorted(n for n, spots in everywhere.items() if n not in touched and n in book and (c := number(book[n][-1][1])) is not None and any(number(t) != c for _, _, t, _ in spots)):
        out.warnings.append(f"constants.txt and the script disagree already about {', '.join(odd[:8])}" + (f' and {len(odd) - 8} more' if len(odd) > 8 else '') + ' (not part of your numbers): the next run of constants.py changes the script there')

    # ---- 3. files that a script writes
    for file in sorted({f for _, f, p, now in places if f != CONSTANTS}):
        if any(now != e['value'] for e, f, _, now in places if f == file) and (made := generated(file, target.read(file))):
            got = ask('generated:' + file, 'generated', [{'id': 'write', 'label': 'write it anyway'}, {'id': 'skip', 'label': 'leave this file out'}], file=file, **made,
                      text=f"{file} is written by {made['by']}: its next run overwrites these numbers. Their real source is {made['source']}, so a lasting change belongs there.")
            if got != 'write':
                places = [p for p in places if p[1] != file]
            else:
                out.warnings.append(f"{file} is written by {made['by']} from {made['source']}: its next run overwrites these numbers")

    # ---- 4. the new files
    for e, file, pos, now in places:
        out.saved.update(e.get('parts', ()))
        tag = e['id'] is None or mine[file].get(pos)                # all places of a constant are written alike, "2" and not "2.0" in one of them
        if now == e['value'] or number(now) == number(e['value']) and not tag:
            out.already += e['id'] is not None
            continue
        if pos in out.writes.setdefault(file, {}):
            raise Fail(422, f'two numbers were given the same place in {file}', 'choose different places')
        out.writes[file][pos] = now, e['value'], e
    for file, w in out.writes.items():
        old = target.read(file)
        if not WRITABLE.match(file):
            raise Fail(422, f'{file} is no script file', 'numbers are only written into the .txt files of src')
        new = rewrite(old, [(p, a, b) for p, (a, b, _) in w.items()])
        out.new[file] = old, new
    return out


def tagged(side, names, noted=lambda name, file, data: None):
    """{name: [(file, position, text, line)]}: all places of these constants (None: of all constants)"""
    out = {n: [] for n in names or ()}
    for file in side.scripts() if names or names is None else ():
        data = side.peek(file) if not file.startswith(START_STATE) else None
        if data and b'`' in data and b'~' in data:
            text, starts = data.decode('latin-1'), None
            for name, pos, now in tags(text):
                if names is None or name in out:
                    starts = starts or [m.end() for m in re.finditer('\n', text)]
                    noted(name, file, data)
                    out.setdefault(name, []).append((file, pos, now, bisect_right(starts, pos) + 1))
    return out


def rewrite(data, edits):
    """the bytes with other numbers: edits = [(position, old text, new text)]. The last look before anything is written: a whole number is
    replaced by a number, digits and nothing else, wherever the texts came from"""
    out, end = [], 0
    for pos, old, new in sorted(edits):
        old, new = old.encode('latin-1', 'replace'), new.encode('latin-1', 'replace')
        after = pos + len(old)
        if pos < end or data[pos:after] != old:
            raise Fail(500, 'a number is not where it should be')
        if not DIGITS.match(new) or not DIGITS.match(old) or len(new) > 60 or data[pos - 1:pos].strip(BESIDE) and pos or data[after:after + 1].strip(BESIDE):
            raise Fail(500, 'something else than a number would change')
        out += [data[end:pos], new]
        end = after
    return b''.join([*out, data[end:]])


def generated(file, data):
    """{by, source} of a file that a script writes, or None"""
    for pattern, by, source in GENERATED:
        if pattern.fullmatch(file):
            return {'by': by, 'source': source}
    m = SAYS_SO.search((data or b'')[:1500])
    return {'by': m[1].decode('latin-1'), 'source': 'what that script reads'} if m else None


def plain(x):
    s = format(Decimal(x).normalize(), 'f')
    return s if len(s) < 12 else f'{float(x):.6g}'


# ------------------------------------------------------------------------------------------------ what people see
def shown(data):
    """text of a file part for the screen"""
    try:
        return data.decode('utf-8')
    except UnicodeDecodeError:
        return data.decode('latin-1')


def summed(text, writes):
    """[{key, numbers, lowest, mean, highest}]: how far the numbers of each key move"""
    keys = {}
    for pos, (was, value, _) in writes.items():
        name = re.findall(r'\blhs\s*=\s*([^\s{}=]+)', text[max(0, pos - 200):pos])
        keys.setdefault(name[-1] if name else 'others', []).append(float(value) - float(was))
    return [{'key': k, 'numbers': len(v), 'lowest': round(min(v), 3), 'mean': round(sum(v) / len(v), 3), 'highest': round(max(v), 3)} for k, v in sorted(keys.items(), key=lambda x: -len(x[1]))[:20]]


def report(out, labels):
    """the plan as JSON"""
    files = []
    for file in sorted(out.new, key=lambda f: (f == CONSTANTS, f)):
        old, new = out.new[file]
        many = len(out.writes[file]) > MANY
        if many:                                                    # some examples, old and new beside each other
            new = rewrite(old, [(p, *out.writes[file][p][:2]) for p in sorted(out.writes[file])[:FEW_NUMBERS]])
        diff, most, few = shown(exports.patch({file: (old, new)})), SHOWN_DIFF, FEW_NUMBERS if many else SHOWN_NUMBERS
        starts = [0] + [m.end() for m in re.finditer(b'\n', old)]
        lits = []
        for pos, (was, value, e) in sorted(out.writes[file].items()):
            line = bisect_right(starts, pos)
            row = {'id': e['id'], 'line': line, 'col': pos - starts[line - 1] + 1, 'from': was, 'to': value, 'by': e['by'], 'label': labels(e['by'])}
            if e['exact'] is not None and e['exact'] != Decimal(value):
                row['note'] = f"rounded from {plain(e['exact'])}: the script has three decimals"
            lits.append(row)
        made = generated(file, old)
        files.append({'path': file, 'numbers': len(lits), 'lines': len({x['line'] for x in lits}), 'diff': diff[:diff.rfind('\n', 0, most) + 1] if len(diff) > most else diff, 'literals': lits[:few],
                      **({'cut': f'{len(lits):,} numbers: only the first {few} are shown'} if len(diff) > most or len(lits) > few else {}), **({'generated': made} if made else {}),
                      **({'summary': summed(old.decode('latin-1'), out.writes[file])} if many else {})})
    return {'files': files, 'numbers': sum(f['numbers'] for f in files), 'already': out.already, 'conflicts': out.conflicts, 'open': len(out.open), 'warnings': out.warnings}


# ------------------------------------------------------------------------------------------------ writing
def digest(data):
    return sha256(data).hexdigest()


class Saves:
    """backups of what was written: <data>/saves/<id>/info.json and the old files 0, 1, 2 ... A crash in the middle is undone at the next use"""

    def __init__(self, data):
        self.folder, self.lock, self.tokens = Path(data) / 'saves', threading.RLock(), {}
        self.recovered = False

    def info(self, id):
        if not re.fullmatch(r'[0-9a-f]{16}', id or ''):
            raise Fail(404, 'unknown save')
        try:
            return json.loads((self.folder / id / 'info.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            raise Fail(404, 'unknown save') from None

    def note(self, info, **more):
        info.update(more)
        d = self.folder / info['id']
        put(d / 'info.json.tmp', json.dumps(info, ensure_ascii=False).encode('utf-8'))
        replace(d / 'info.json.tmp', d / 'info.json')
        settle(d)

    def list(self):
        """newest first"""
        with self.lock:
            self.recover()
            out = []
            for d in self.folder.iterdir() if self.folder.is_dir() else ():
                with suppress(Fail):
                    out.append(self.info(d.name))
            return sorted(out, key=lambda x: -x['time'])

    def view(self, info):
        """what the web app shows; can_undo: the files are still as they were left"""
        same = info['state'] in ('saved', 'interrupted') and not self.others(info)
        return {**{k: info[k] for k in ('id', 'folder', 'run', 'name', 'state', 'numbers')}, 'start': bool(info.get('start')), 'created': when(info['time']), 'files': [{k: f[k] for k in ('path', 'numbers')} for f in info['files']], 'can_undo': same}

    def others(self, info):
        """files that are not as this save left them. Of an interrupted one some files may have their old content already"""
        fine = ('after', 'before') if info['state'] != 'saved' else ('after',)
        return [f['path'] for f in info['files'] if self.now(Path(info['root']), f['path']) not in [f[x] for x in fine]]

    def back(self, info):
        """[(file, sha256 it has now, old bytes)] of what is still to be taken back"""
        return [(f['path'], f['after'], (self.folder / info['id'] / str(n)).read_bytes()) for n, f in enumerate(info['files'])
                if self.now(Path(info['root']), f['path']) == f['after'] != f['before']]

    @staticmethod
    def now(root, file):
        try:
            p = root / file
            if os.path.normcase(os.path.realpath(p)) != os.path.normcase(str(p)):
                return None
            return digest(p.read_bytes())
        except OSError:
            return None

    def write(self, target, new, numbers, **about):
        """new = {file: (old bytes, new bytes)}. All or nothing; the record of it"""
        with self.lock:
            self.recover()
            id = secrets.token_hex(8)
            d = self.folder / id
            d.mkdir(parents=True, mode=0o700)
            files = [{'path': f, 'before': digest(a), 'after': digest(b), 'numbers': numbers[f]} for f, (a, b) in sorted(new.items())]
            info = {'id': id, 'root': str(target.root), 'folder': str(target.path), 'time': time.time(), 'numbers': sum(numbers.values()), 'files': files, **about}
            try:
                for n, f in enumerate(files):
                    put(d / str(n), new[f['path']][0])
                self.note(info, state='writing')
                swap(target.root, id, [(f['path'], f['before'], new[f['path']][1]) for f in files])
                self.note(info, state='saved')                      # without this record a later start would take everything back
            except BaseException as e:
                with suppress(Fail, OSError):
                    swap(target.root, id, self.back(info))
                if not self.back(info):
                    self.drop(id)
                    if isinstance(e, OSError):
                        raise Fail(507, f'the backup could not be written: {e.strerror or e}', 'nothing was changed. Is the disk full?') from None
                    raise
                with suppress(OSError):                             # could not be taken back either: the old files are in the backup
                    self.note(info, state='interrupted')
                raise Fail(500, 'only some of the files were written, and they could not be taken back: ' + ', '.join(f for f, *_ in self.back(info))[:400],
                           f'undo save {id} when the disk has room and no other program holds the files, or use git. The old files are in {d}') from e
            starts = [x for x in self.list() if x.get('start')]
            for old in self.list()[KEEP:] + starts[KEEP_STARTS:]:
                self.drop(old['id'])
            return info

    def undo(self, id):
        with self.lock:
            self.recover()
            info = self.info(id)
            if info['state'] not in ('saved', 'interrupted'):
                raise Fail(409, 'this was undone already')
            root, was = Path(info['root']), info['state']
            if other := self.others(info):
                raise Fail(409, 'changed since then: ' + ', '.join(other)[:500], 'nothing was undone. Take the change back with git, or by hand')
            self.note(info, state='undoing')
            try:
                swap(root, id, self.back(info))
            except BaseException:
                whole = all(self.now(root, f['path']) == f['after'] for f in info['files'])
                with suppress(OSError):
                    self.note(info, state=was if whole else 'interrupted')
                raise
            with suppress(OSError):                                 # done; without the note the next start finds nothing left to do
                self.note(info, state='undone')
            return info

    def recover(self):
        """a program that ended in the middle: the files get their old content back, unless somebody has worked on one of them since"""
        if self.recovered:
            return
        self.recovered = True
        for d in self.folder.iterdir() if self.folder.is_dir() else ():
            try:
                info = self.info(d.name)
            except Fail:
                continue
            if info['state'] not in ('writing', 'undoing'):
                continue
            root = Path(info['root'])
            for f in info['files']:
                if self.now(root, f['path']) is not None:           # the real file of the folder: then its neighbour is ours
                    with suppress(OSError):
                        os.unlink(temporary(root / f['path'], info['id']))
            with suppress(OSError):
                try:
                    clean = not self.others(info)
                    if clean:
                        swap(root, info['id'], self.back(info))
                    self.note(info, state='undone' if clean else 'interrupted')
                except (Fail, OSError):
                    self.note(info, state='interrupted')

    def drop(self, id):
        d = self.folder / id
        for p in d.iterdir() if d.is_dir() else ():
            p.unlink(missing_ok=True)
        with suppress(OSError):
            d.rmdir()

    # ---- previews that may be saved
    def offer(self, what):
        with self.lock:
            now = time.time()
            self.tokens = {k: v for k, v in self.tokens.items() if now - v['time'] < TOKEN_LIFE}
            while len(self.tokens) >= MOST_TOKENS:
                del self.tokens[next(iter(self.tokens))]
            token = secrets.token_urlsafe(24)
            self.tokens[token] = {**what, 'time': now}
            return token

    def take(self, token):
        with self.lock:
            hit = self.tokens.get(token) if isinstance(token, str) else None
            if not hit or time.time() - hit['time'] > TOKEN_LIFE:
                raise Fail(409, 'this preview is too old', 'look at it again', code='stale')
            return hit


def temporary(path, id):
    return path.with_name(f'.{path.name}.simmeiou-{id}.tmp')


def put(path, data):
    """a new file, on the disk when this returns"""
    with create(path) if path.name != 'info.json.tmp' else open(path, 'wb') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def settle(folder):
    """what was renamed in a folder survives a power cut (Windows does that by itself, or cannot be asked)"""
    if os.name != 'nt':
        with suppress(OSError):
            fd = os.open(folder, os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)


def swap(root, id, changes):
    """changes = [(file, sha256 it must have, new bytes)]: every file gets its new content, or none does"""
    ready, done = [], []
    try:
        for file, want, data in changes:
            p = root / file
            tmp = temporary(p, id)
            old = still(root, file, want)
            ready.append((p, tmp, old, want, file))
            put(tmp, data)
            os.chmod(tmp, stat.S_IMODE(os.stat(p).st_mode))
        for p, tmp, _, want, file in ready:                         # nothing was changed while the new files were written
            still(root, file, want)
        for p, tmp, old, _, _ in ready:
            replace(tmp, p)
            done.append((p, tmp, old))
        for d in {p.parent for p, *_ in ready}:
            settle(d)
    except BaseException as e:
        for _, tmp, *_ in ready:                                    # first of all: room on a full disk
            with suppress(OSError):
                tmp.unlink(missing_ok=True)
        stuck = []
        for p, tmp, old in done:                                    # as it was; one that cannot be taken back does not keep the others
            try:
                put(tmp, old)
                os.chmod(tmp, stat.S_IMODE(os.stat(p).st_mode))
                replace(tmp, p)
            except OSError:
                stuck.append(p)
                with suppress(OSError):
                    tmp.unlink(missing_ok=True)
        if stuck:
            raise Fail(500, 'could not be taken back: ' + ', '.join(p.name for p in stuck)[:300]) from e
        if isinstance(e, OSError):
            raise Fail(409, f'could not write into the folder: {e.strerror or e}', 'nothing was changed. Is a file open in another program, or the disk full?') from None
        raise


def still(root, file, want):
    p = root / file
    if os.path.normcase(os.path.realpath(p)) != os.path.normcase(str(p)):
        raise Fail(422, f'{file} is a link or lies outside the folder')
    data = p.read_bytes() if p.is_file() else None
    if data is None or digest(data) != want:
        raise Fail(409, f'{file} was changed meanwhile', 'nothing was written. Look at the preview again', code='stale')
    if not os.access(p, os.W_OK):
        raise Fail(409, f'{file} is write-protected', 'nothing was changed')
    return data


def when(t):
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t))


# ------------------------------------------------------------------------------------------------ requests
class Wanted:
    """the numbers a request is about: those of a run or of an unfinished run description, in the version it belongs to"""

    @classmethod
    async def of(cls, c, b, *more):
        if not isinstance(b, dict) or set(b) - {'run', 'draft', 'patches', 'climate', 'choices', *more} or ('run' in b) == ('draft' in b):
            raise Fail(422, 'send {run: id} or {draft: run description}')
        w = cls()
        w.run = None
        if 'run' in b:
            r = c.jobs.see(b['run'] if isinstance(b['run'], str) else '', c.side)
            w.run, w.spec, w.tree, w.name, w.author = r['id'], json.loads(r['spec']), r['tree'], r['name'], r['author']
            w.source = json.loads(r['source'])                          # as it was recorded; only /apply looks at it, never what visitors get
            if not c.trees.has(w.tree):
                raise Fail(410, 'the source files of this run are no longer stored', 'prepare the source again')
        else:
            w.spec = specs.check(b['draft'])
            w.tree, w.name, w.author = await c.tree(w.spec['ref']), w.spec['name'], c.user['id']
            w.source = await in_thread(c.sources.get, w.spec['ref'], c.side)
        w.all = w.spec
        patches, climate = b.get('patches'), b.get('climate', True)
        if patches is not None and (not isinstance(patches, list) or not all(isinstance(p, str) for p in patches)) or not isinstance(climate, bool):
            raise Fail(422, 'patches is a list of fixes to save, climate true or false')
        w.spec = {**w.spec, 'patches': w.spec['patches'] if patches is None else patches, 'climate': w.spec.get('climate') if climate else None}
        w.choices = b.get('choices') or {}
        if not isinstance(w.choices, dict) or len(w.choices) > 20_000 or not all(isinstance(v, str) for v in w.choices.values()):
            raise Fail(422, 'choices is {conflict: option}')
        await c.jobs.climate(w.spec, w.tree)
        w.meta, w.tools = c.trees.meta / w.tree, c.cfg.tools
        return w

    def edits(self):
        notes = {}
        over = specs.resolve(self.spec, self.meta, notes)
        self.meant = set().union(*(notes[o['id']]['parts'] for o in over))
        done = {o['id'] for o in over}
        self.lost = sum(1 for id, n in notes.items() if id not in done and n['exact'] is not None and (r := literals.load(self.meta).get(id)) and n['exact'] != Decimal(r['text']))
        return [{**o, **notes[o['id']]} for o in over]

    def plan(self, c, target=None, choices=None):
        """the plan for a folder, or for the version itself (then everything as in the run)"""
        pdx = plugins.tool(self.tools, 'pdxlit', 'literals')
        if not pdx:
            raise Fail(501, 'the reader of script files is not installed')
        source = Tree(c.trees, self.tree)
        edits = self.edits()
        known = set()

        def simulated(file, pos):
            if not known:
                known.update((r[1], r[5]) for r in literals.load(self.meta).rows if r[9] or r[1].startswith('events/'))
            return (file, pos) in known
        out = plan(edits, source, target or source, pdx, simulated, self.choices if choices is None else choices, None if target else AS_IN_RUN)
        if self.lost:
            out.warnings.append(f'{self.lost} numbers stay as they are: the change is smaller than the three decimals of the script')
        self.source_files = source
        return out

    def labels(self):
        """text of who changed a number"""
        knobs = {k['id']: k['label'] for k in json.loads((self.meta / 'knobs.json').read_text(encoding='utf-8'))['knobs']}
        patches = {p['id']: p['title'] for p in json.loads((self.meta / 'patches.json').read_text(encoding='utf-8'))}

        def label(by):
            kind, _, id = by.partition(':')
            if kind == 'constant':
                return f'the same constant, {id}'
            return f'Fix: {patches.get(id, id)}' if kind == 'patch' else f'Climate: {id}' if kind == 'climate' else knobs.get(by) or 'a number of the script'
        return label

    def parts(self):
        """what can be ticked: the fixes and the climate scenario beside the changed numbers"""
        rows = [p for p in json.loads((self.meta / 'patches.json').read_text(encoding='utf-8')) if p['edits']]
        used = self.all['patches'] if self.all['patches'] is not None else [p['id'] for p in rows if p['default']]
        now = self.spec['patches'] if self.spec['patches'] is not None else used
        return {'patches': [{'id': p['id'], 'title': p['title'], 'on': p['id'] in now} for p in rows if p['id'] in used],
                'climate': {'id': self.all['climate'], 'on': bool(self.spec['climate'])} if self.all.get('climate') else None}


# ---- where numbers may go: only back to where they came from
DOWNLOAD = 'download the patch or the changed files instead and use them yourself, for example with git apply'


def own_work(source, by_owner):
    """may the numbers of this source be saved into src at all. Decided by what was recorded when the run was made, never by comparing files:
    a branch of GitHub can have the same content as a folder here"""
    return source.get('kind') in ('folder', 'local_branch') and by_owner


def refused(text, hint=DOWNLOAD):
    return Fail(403, text, hint, code='not_local')


def home(c, source, author):
    """(id, path, label) of the folder or checkout that the numbers came from, or the refusal"""
    if not own_work(source, True):
        raise refused('these numbers belong to a single commit, not to a folder or branch of this machine' if source.get('local') else
                      'these numbers belong to a version from GitHub: only numbers of a folder or branch of this machine can be saved into src')
    if not own_work(source, author == c.core.auth.owner()['id']):
        raise refused('somebody else made this run: only your own can be saved into src')
    kind, repo, name, _, _ = split_id(source['id'])
    row = c.core.db.one('select label, path from folders where id=?', name) if kind == 'folder' else c.core.db.one('select label, path from repos where id=?', repo)
    if not row:
        raise refused(f"the {'folder' if kind == 'folder' else 'checkout'} these numbers came from is no source here any more")
    if kind == 'folder':
        return f'folder:{name}', row['path'], row['label']
    try:
        now = Repo(Path(row['path']), repo).git('rev-parse', '--abbrev-ref', 'HEAD').decode('utf-8', 'replace').strip()
    except (GitError, OSError):
        now = 'nothing'
    if now != name:
        raise refused(f"the checkout {row['label']} is on {'no branch' if now == 'HEAD' else now} now, these numbers belong to its branch {name}", 'switch to that branch first, or ' + DOWNLOAD)
    return f'repo:{repo}', row['path'], row['label']


def named(c, id):
    """path of a folder that a request names: folder:<n>, repo:<id>, or typed on this machine"""
    kind, _, n = id.partition(':') if isinstance(id, str) else ('', '', '')
    if kind in ('folder', 'repo'):
        r = c.core.db.one(f'select path from {kind}s where id=?', int(n) if n.isascii() and n.isdigit() and len(n) < 10 else n)
        if not r:
            raise Fail(404, 'unknown folder')
        return r['path']
    return str(local_dir(id))


def hidden(f):
    """for the machine itself only: elsewhere the same answer as for an address that does not exist"""
    async def g(request, c):
        if not c.local:
            raise HTTPException(404 if request.method in ('GET', 'HEAD') else 405)
        if c.grant and request.method == 'GET' and not c.may_register:
            raise Fail(403, 'a token cannot do this')
        return await f(request, c)
    g.__name__ = f.__name__
    return g


def same_as_run(c, w, target, out):
    """files the simulation reads that will differ from the run's in more than comments and line ends: then its result may differ as well"""
    want, ideal, known, differ, here = w.source_files.names, w.plan(c), c.trees.stat_cache, [], set()       # ideal: the version itself with the numbers of the run
    for file, st in c.trees.scan(target.root)[0]:
        here.add(file)
        if not matters(file):
            continue
        if file not in want:
            differ.append(file)
            continue
        if file not in out.new and file not in ideal.new:
            sig = (str(target.root / file), st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_ino)
            if known.get(sig) == want[file]:
                continue
            now = target.peek(file)
            oid = blob_id(now)
            if time.time_ns() - st.st_mtime_ns > 3e9:                   # as in Trees.snapshot
                known[sig] = oid
            if oid == want[file]:
                continue
        else:
            now = out.new[file][1] if file in out.new else target.read(file)
        old = ideal.new[file][1] if file in ideal.new else w.source_files.peek(file)
        if now != old and (not file.endswith('.txt') or script(now) != script(old)):
            differ.append(file)
    return sorted(differ + [f for f in want if f not in here and matters(f)])


def matters(file):
    return file.startswith(('common/', 'events/', 'map/', 'history/', 'keys.txt')) and not file.startswith(START_STATE)


def script(data):
    return [t for t in literals.TOKEN.findall(data.decode('latin-1').removeprefix(BOM)) if t[0] != '#']


async def targets(request, c):
    """what was saved before"""
    return await in_thread(lambda: {'saves': [c.core.saves.view(s) for s in c.core.saves.list()[:20]]})


async def preview(request, c):
    """`folder` need not be sent: it is the one the numbers came from, and any other is refused"""
    b = await body(request)
    w = await Wanted.of(c, b, 'folder')

    def work():
        id, path, label = home(c, w.source, w.author)
        c.core.saves.list()                                         # repairs what an interrupted save left behind
        target = Folder(path, c.cfg.data)
        if b.get('folder') is not None and Folder(named(c, b['folder']), c.cfg.data).root != target.root:
            raise refused(f'numbers are only saved into the folder they came from: {path}')
        out = w.plan(c, target)
        differ = same_as_run(c, w, target, out)
        g = folder_git(path)
        branch = (g.get('subject') or '').partition(': ')[0] or None
        was = (w.source.get('subject') or '').partition(': ')[0]
        if branch and w.source['kind'] == 'folder' and was and was != branch:
            out.warnings.append(f'the folder is on the branch {branch} now, it was on {was} when the numbers were calculated')
        token = c.core.saves.offer({'wanted': w, 'path': path, 'reads': out.reads, 'draft': b.get('draft')})
        return {**report(out, w.labels()), 'token': token, 'folder': {'id': id, 'label': label, 'path': path, 'branch': branch, 'sha': g.get('sha'), 'dirty': g.get('dirty')}, 'parts': w.parts(),
                'differs': {'total': len(differ), 'files': differ[:20]}}
    return await held(c, w.tree, work)


async def save(request, c):
    b = await body(request)
    if not isinstance(b, dict) or set(b) - {'token', 'choices'} or not isinstance(b.get('choices') or {}, dict):
        raise Fail(422, 'send {token, choices}')
    hit = c.core.saves.take(b.get('token'))
    if 'wanted' not in hit:
        raise Fail(422, 'this preview is one of a start state', 'send it to /apply/start')
    w = hit['wanted']
    choices = {**w.choices, **(b.get('choices') or {})}
    if not c.trees.has(w.tree):
        raise Fail(410, 'the source files of this run are no longer stored', 'prepare the source again')

    def work():
        if home(c, w.source, w.author)[1] != hit['path']:
            raise refused('the folder these numbers came from is another one now')
        target = Folder(hit['path'], c.cfg.data)
        out = w.plan(c, target, choices)
        if stale := [f for f, h in out.reads.items() if hit['reads'].get(f, '') != h]:
            raise Fail(409, 'changed since the preview: ' + ', '.join(stale)[:500], 'nothing was written. Look at the preview again', code='stale')
        if out.open:
            raise Fail(409, f'{len(out.open)} questions are open', 'nothing was written. Choose for each conflict', code='open', conflicts=out.open[:200])
        info = None
        if out.new:
            info = c.core.saves.write(target, out.new, {f: len(x) for f, x in out.writes.items()}, run=w.run, name=w.name)
        s = c.sources.add_folder(hit['path'])
        keep = ('iters', 'seeds', 'rulers', 'record', 'finalise')
        # what was saved must not be applied once more: a fix or a shift of the climate would change the new numbers again
        left = [p['id'] for p in w.parts()['patches'] if not p['on'] or f"patch:{p['id']}" in w.meant - out.saved]
        cold = w.all.get('climate') if not w.spec['climate'] or 'climate' in w.meant - out.saved else None
        spec = {'ref': s['id'], 'name': f"{w.name or 'Saved numbers'} (saved in src)"[:200], **{k: w.all[k] for k in keep if w.all.get(k) is not None}, 'patches': left, **({'climate': cold} if cold else {}),
                 **({'base_run': w.run} if w.run else {})}
        files = [{'path': f, 'numbers': len(x), 'lines': len({out.new[f][0].count(b'\n', 0, p) for p in x})} for f, x in sorted(out.writes.items())]
        n, m = sum(f['numbers'] for f in files), sum(f['lines'] for f in files)
        return {'id': info['id'] if info else None, 'folder': {'id': s['id'], 'path': hit['path'], 'label': s['label']}, 'files': files, 'numbers': n,
                'summary': f"{len(files)} file{'s' * (len(files) != 1)} changed, {n} number{'s' * (n != 1)} in {m} line{'s' * (m != 1)}" if files else 'nothing to change: the folder has these numbers already',
                'warnings': out.warnings, 'next': NEXT if files else [], 'simulate': spec}
    done = await held(c, w.tree, work)
    c.sources.forget()                                              # "has uncommitted edits" is new now
    return done


NEXT = ['Look at the change with git diff and commit it yourself: SimMEIOU never does.',
        'Build the mod again (apply_scripts), so that the game sees the new numbers.',
        'The start state (events/00-POP_Init-*.txt) still belongs to the old numbers: it needs a new sim.']


# ---- the start state of a run, written over events/00-POP_Init-*.txt of its folder
START_NEXT = ['Look at it with git and commit it yourself: SimMEIOU never does.', 'Build the mod again (apply_scripts), so that the game starts with it. A game that is already going on keeps its own state.']


async def start(request, c):
    """{run}: what would be written and where, with a token. {token}: write it, with a backup. The same folder rule as for numbers"""
    from . import app
    b = await body(request)
    if not isinstance(b, dict) or len(b) != 1 or not {'run', 'token'} & set(b):
        raise Fail(422, 'send {run} to look or {token} to write')
    hit = c.core.saves.take(b['token']) if 'token' in b else None
    if hit and 'start' not in hit:
        raise Fail(422, 'this preview is one of changed numbers', 'send it to /apply')
    w = await Wanted.of(c, {'run': hit['start'] if hit else b['run']})
    if not w.run:
        raise Fail(422, 'only a run has a start state')
    r = c.jobs.see(w.run, c.side)
    make = app.start_state(c, r, c.seen(await in_thread(c.jobs.data, r)))

    def work():
        id, path, label = home(c, w.source, w.author)
        if hit and path != hit['path']:
            raise refused('the folder of this run is another one now')
        c.core.saves.list()                                         # repairs what an interrupted save left behind
        target = Folder(path, c.cfg.data)
        if names(target.read('keys.txt')) != names(Tree(c.trees, w.tree).read('keys.txt')):
            raise Fail(409, 'keys.txt of the folder is not that of the run any more: the start state would set other variables', 'simulate the folder as it is now')
        g = folder_git(path)
        folder = {'id': id, 'label': label, 'path': path, 'branch': (g.get('subject') or '').partition(': ')[0] or None, 'sha': g.get('sha'), 'dirty': g.get('dirty')}
        if not hit:
            out = w.plan(c, target)
            differ, warnings = same_as_run(c, w, target, out), []
            if out.new or out.open:
                warnings.append('the run was made with changed numbers that the folder does not have. Save them too, or the game goes on with other numbers than the sim')
            if differ:
                warnings.append(f"{len(differ)} file{'s' * (len(differ) != 1)} of the folder {'differ' if len(differ) != 1 else 'differs'} from the version of the run, for example {differ[0]}")
            if not w.all.get('finalise', True):
                warnings.append('this run was not finalised. The game expects the finalised state')
            here = sorted(p.name for p in (target.root / 'events').glob('00-POP_Init-*.txt'))
            return {'token': c.core.saves.offer({'start': w.run, 'path': path}), 'folder': folder, 'files': [f'events/{x}' for x in here], 'warnings': warnings}
        seed, files = make()
        new = {}
        for file, data in sorted((f'events/{k}', v) for k, v in files.items()):
            old = target.read(file)
            if not file.startswith(START_STATE) or old is None:
                raise Fail(409, f'the folder has no {file}', 'nothing was written. Download the files instead')
            if old != data:
                new[file] = (old, data)
        info = c.core.saves.write(target, new, dict.fromkeys(new, 0), run=w.run, name=w.name, start=True) if new else None
        n = len(new)
        return {'id': info['id'] if info else None, 'folder': folder, 'files': list(new), 'seed': seed, 'next': START_NEXT if n else [],
                'summary': f"{n} file{'s' * (n != 1)} written" if n else 'nothing to write: the folder has this start state already'}
    done = await held(c, w.tree, work)
    if hit:
        c.sources.forget()
    return done


def names(data):
    """the lines of keys.txt, whatever their ends"""
    return [x.strip() for x in (data or b'').splitlines() if x.strip()]


async def undo(request, c):
    b = await body(request)
    info = await in_thread(c.core.saves.undo, b.get('id') if isinstance(b, dict) and isinstance(b.get('id'), str) else None)
    c.sources.forget()
    return c.core.saves.view(info)


async def held(c, tree, work):
    """work() in a thread while the tree cannot be cleaned up"""
    c.trees.hold(tree)
    try:
        return await in_thread(work)
    finally:
        c.trees.release(tree)


# ---- for everybody: the same as text, patch or files
async def changes(request, c):
    w = await Wanted.of(c, await body(request))

    def work():
        return {**report(w.plan(c), w.labels()), 'parts': w.parts()}
    return await held(c, w.tree, work)


async def as_patch(c, w):
    def work():
        out = w.plan(c)
        head = ''.join(f'# {x}\n' for x in out.warnings).encode('utf-8')     # git apply skips what stands before the first file
        return head + exports.patch(out.new)
    from .app import download
    return download(await held(c, w.tree, work), f"simmeiou-{w.run or 'changes'}.patch", 'text/x-patch; charset=iso-8859-1')


async def as_files(c, w):
    def work():
        return exports.zipped({f'{SRC}/{f}': new for f, (_, new) in sorted(w.plan(c).new.items())})
    from .app import download
    return download(await held(c, w.tree, work), f"simmeiou-{w.run or 'changes'}-files.zip", 'application/zip')


async def changes_patch(request, c):
    return await as_patch(c, await Wanted.of(c, await body(request)))


async def changes_files(request, c):
    return await as_files(c, await Wanted.of(c, await body(request)))


async def export_patch(request, c):
    return await as_patch(c, await Wanted.of(c, {'run': c.run(request)['id']}))


async def export_files(request, c):
    return await as_files(c, await Wanted.of(c, {'run': c.run(request)['id']}))


async def body(request):
    from . import app
    return await app.body(request)


def costs():
    return {**dict.fromkeys((changes, hidden_preview, hidden_save, hidden_start), 'heavy'), **dict.fromkeys((changes_patch, changes_files, export_patch, export_files), 'export')}


def routes(api):
    return [api('/changes', changes, 'POST'), api('/changes/patch', changes_patch, 'POST'), api('/changes/files', changes_files, 'POST'),
            api('/runs/{id}/export/patch', export_patch), api('/runs/{id}/export/files', export_files),
            api('/apply', hidden_targets, 'GET'), api('/apply', hidden_save, 'POST'), api('/apply/preview', hidden_preview, 'POST'), api('/apply/undo', hidden_undo, 'POST'), api('/apply/start', hidden_start, 'POST')]


hidden_targets, hidden_preview, hidden_save, hidden_undo, hidden_start = (hidden(f) for f in (targets, preview, save, undo, start))
