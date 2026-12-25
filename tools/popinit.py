#!/usr/bin/env python3
"""Reader and writer for MEIOU's generated start state, src/events/00-POP_Init-{0,1,2,..}.txt.

  popinit.py load <sha|ref|folder> [--force]   parse and cache as data/truth/<sha>/popinit.npz
  popinit.py roundtrip <sha|ref|folder> ...    parse, write again, compare byte for byte
  popinit.py write <npz|sha> <outdir>          write the event files
  popinit.py show <sha> <id|TAG> [key ...]     values of one province/country
  popinit.py order <sha>                       check province/country order against history/ of the same commit

Values are int64 thousandths (EU4 fixed point). A variable that is 0 is never written by saveparse4.py, so
"missing" and "0" are the same thing in this data. See docs/recon/F-ground-truth.md for the layout.
"""
import argparse, glob, json, os, re, subprocess, sys, tempfile
import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.environ.get('MEIOU_REPO', os.path.join(os.path.dirname(HERE), 'meiou-a'))
TRUTH = os.path.join(HERE, 'data', 'truth')
SRC = 'MEIOUandTaxes1/src/'
LIMIT = 1024 * 48024            # saveparse4.py: file_size_limit
KINDS = ['_pm', '_pmh', '_ppm', '_ppmh', '_cm', '_cmh']   # (country) modifier, h = hidden, pp = permanent

HEAD = ("\n\tcountry_event = {\n\t\tid = POP_Init.00%d\n\t\ttitle = no_localisation\n\t\tdesc = no_localisation\n"
        "\t\tpicture = MEIOU_AND_TAXES_eventPicture\n\n\t\tis_triggered_only = yes\n\t\thidden = yes\n\n"
        "\t\timmediate = {\n\t\t\thidden_effect = {\n\t\t\t\t")
TAIL = ("\n\t\t\t}\n\t\t}\n\t\toption = {\n\t\t\tname = no_localisation\n\t\t}\n\t}\n\t")

_var = re.compile(r'_v=\{v=(\S+) n=(-?\d+)\.(\d{3})\} ')
_flag = re.compile(r'_[pc]f=\{f=(\S+)\} ')
_mod = re.compile(r'(_\w+)=\{m=([^}]*)\} ')


def git(*args, repo=REPO):
    return subprocess.run(['git', '-C', repo, *args], check=True, stdout=subprocess.PIPE).stdout


def resolve(ref):
    return git('rev-parse', '--verify', ref + '^{commit}').decode().strip()[:9]


def read_files(source):
    """raw bytes of the POP_Init files, in order; source = folder or git ref"""
    if os.path.isdir(source):
        d = source
        for sub in ('events', 'src/events', SRC + 'events'):
            if glob.glob(os.path.join(source, sub, '00-POP_Init-*.txt')):
                d = os.path.join(source, sub)
        names = glob.glob(os.path.join(d, '00-POP_Init-*.txt'))
        names.sort(key=lambda n: int(re.search(r'-(\d+)\.txt$', n)[1]))
        return [open(n, 'rb').read() for n in names]
    names = [n for n in git('ls-tree', '--name-only', source, SRC + 'events/').decode().splitlines()
             if re.search(r'/00-POP_Init-\d+\.txt$', n)]
    names.sort(key=lambda n: int(re.search(r'-(\d+)\.txt$', n)[1]))
    return [git('show', f'{source}:{n}') for n in names]


def key_names(source):
    """3-letter code -> key name at that ref (codes get reused between commits: compare by NAME across commits)"""
    if os.path.isdir(source):
        for sub in ('', 'src', SRC, '..'):
            p = os.path.join(source, sub, 'keys.txt')
            if os.path.exists(p):
                text = open(p, encoding='latin-1').read()
                break
        else:
            return {}
    else:
        text = git('show', f'{source}:{SRC}keys.txt').decode('latin-1')
    return parse_keys(text)


def parse_keys(text):
    out = {}
    for line in text.splitlines():
        m = re.match(r'\s*([^\s#]+)\s*[:=]\s*(\w+)\s*$', line)        # Diplo_Range_Country : aaa
        if m:
            out[m[2]] = m[1]
    return out


class Side:
    """one half of the data (provinces or countries), in file order"""

    def __init__(self):
        self.ids, self.codes, self.val = [], None, None
        self.flag_names, self.flag_off, self.flag_idx = [], [0], []
        self.mod_names, self.mod_off, self.mod_idx, self.mod_kind = [], [0], [], []

    def index(self):
        return {str(i): n for n, i in enumerate(self.ids)}

    def flags(self, row):
        return [self.flag_names[i] for i in self.flag_idx[self.flag_off[row]:self.flag_off[row + 1]]]

    def mods(self, row):
        a, b = self.mod_off[row], self.mod_off[row + 1]
        return [(KINDS[k], self.mod_names[i]) for k, i in zip(self.mod_kind[a:b], self.mod_idx[a:b])]

    def dense_flags(self):
        m = np.zeros((len(self.ids), len(self.flag_names)), bool)
        m[np.repeat(np.arange(len(self.ids)), np.diff(self.flag_off)), self.flag_idx] = True
        return m

    def dense_mods(self):
        m = np.zeros((len(self.ids), len(self.mod_names)), np.int16)
        np.add.at(m, (np.repeat(np.arange(len(self.ids)), np.diff(self.mod_off)), self.mod_idx), 1)
        return m


class PopInit:
    """prov / ctry: Side with .ids (int32 / U3), .codes (sorted), .keys (names), .val [rows x codes] int64"""

    def __init__(self):
        self.prov, self.ctry, self.meta = Side(), Side(), {}

    def side(self, scope):
        return self.prov if scope[0] == 'p' else self.ctry

    def get(self, scope, key):
        """column by key name (or code); zeros if the key is not in the data"""
        s = self.side(scope)
        w = np.nonzero(s.keys == key)[0]
        if not len(w):
            w = np.nonzero(s.codes == key)[0]
        return s.val[:, w[0]] if len(w) else np.zeros(len(s.ids), np.int64)

    def save(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        d = {'meta': json.dumps(self.meta)}
        for n, s in (('prov', self.prov), ('ctry', self.ctry)):
            for a in ('ids', 'codes', 'keys', 'val', 'flag_names', 'flag_off', 'flag_idx', 'mod_names', 'mod_off',
                      'mod_idx', 'mod_kind'):
                d[f'{n}_{a}'] = getattr(s, a)
        tmp = path + f'.{os.getpid()}.tmp.npz'
        np.savez_compressed(tmp, **d)
        os.replace(tmp, path)

    @staticmethod
    def open(path):
        z, p = np.load(path), PopInit()
        p.meta = json.loads(str(z['meta']))
        for n, s in (('prov', p.prov), ('ctry', p.ctry)):
            for a in z.files:
                if a.startswith(n + '_'):
                    setattr(s, a[5:], z[a])
        return p


def parse(raw, names=None, meta=None):
    """raw: list of file contents (bytes) -> PopInit"""
    out = PopInit()
    eol = {b'\r\n' if f.count(b'\r\n') == f.count(b'\n') else b'\n' if b'\r' not in f else b'mixed' for f in raw}
    if len(eol) != 1 or b'mixed' in eol:
        raise ValueError(f'mixed line ends: {eol}')
    acc, unsorted = {}, 0
    for s in (out.prov, out.ctry):
        acc[id(s)] = ({}, [], [], [], {}, {}, [])     # code ids, row, col, value, flag ids, mod ids, unsorted rows
    for i, f in enumerate(raw):
        t = f.decode('ascii').replace('\r\n', '\n')
        head = HEAD % (i + 1)
        if not t.startswith(head) or not (t.endswith('}\n' + TAIL) or t == head + TAIL):
            raise ValueError(f'file {i}: unexpected frame')
        lines = t[len(head):-len(TAIL)].split('\n')
        assert lines.pop() == ''
        if len(lines) % 4:
            raise ValueError(f'file {i}: {len(lines)} lines is not a multiple of 4')
        for j in range(0, len(lines), 4):
            name = lines[j].removesuffix(' = {')
            s = out.prov if name.isdigit() else out.ctry
            ids, rows, cols, vals, fids, mids, _ = acc[id(s)]
            r = len(s.ids)
            s.ids.append(name)
            vs = _var.findall(lines[j + 1])
            if sum(len(a) + len(b) + 15 for a, b, _c in vs) != len(lines[j + 1]):   # '_v={v= n=.000} '
                raise ValueError(f'{name}: unexpected text in the variables line')
            codes = [v[0] for v in vs]
            if any(a >= b for a, b in zip(codes, codes[1:])):
                unsorted += 1          # hand-edited file (7055b0534 renamed variables in place): write() sorts again
            rows.append(np.full(len(vs), r))
            cols.append(np.fromiter((ids.setdefault(c, len(ids)) for c in codes), np.int64, len(vs)))
            vals.append(np.fromiter((int(a + b) for _c, a, b in vs), np.int64, len(vs)))
            if any(int(a + b) == 0 for _c, a, b in vs):
                raise ValueError(f'{name}: zero value written')
            fl = _flag.findall(lines[j + 2])
            s.flag_idx += [fids.setdefault(x, len(fids)) for x in fl]
            s.flag_off.append(len(s.flag_idx))
            mo = _mod.findall(lines[j + 3])
            s.mod_idx += [mids.setdefault(m, len(mids)) for _k, m in mo]
            s.mod_kind += [KINDS.index(k) for k, _m in mo]
            s.mod_off.append(len(s.mod_idx))
    names = names or {}
    for s in (out.prov, out.ctry):
        ids, rows, cols, vals, fids, mids, _ = acc[id(s)]
        codes = np.array(list(ids), dtype=str)
        order = np.argsort(codes, kind='stable')
        inv = np.empty(len(order), np.int64)
        inv[order] = np.arange(len(order))
        s.val = np.zeros((len(s.ids), len(codes)), np.int64)
        if rows:
            s.val[np.concatenate(rows), inv[np.concatenate(cols)]] = np.concatenate(vals)
        s.codes = codes[order]
        s.keys = np.array([names.get(str(c), '?' + str(c)) for c in s.codes], dtype=str)
        s.ids = np.array(s.ids, dtype=np.int32 if s is out.prov else 'U3')
        s.flag_names = np.array(list(fids), dtype=str)
        s.mod_names = np.array(list(mids), dtype=str)
        s.flag_off, s.mod_off = np.array(s.flag_off, np.int64), np.array(s.mod_off, np.int64)
        s.flag_idx, s.mod_idx = np.array(s.flag_idx, np.int32), np.array(s.mod_idx, np.int32)
        s.mod_kind = np.array(s.mod_kind, np.int8)
    out.meta = {**(meta or {}), 'eol': eol.pop().decode(), 'sizes': [len(f) for f in raw], 'unsorted_blocks': unsorted}
    return out


def fmt(v):
    v = int(v)
    a = abs(v)
    return f"{'-' if v < 0 else ''}{a // 1000}.{a % 1000:03d}"


def entries(p):
    """text of each block, provinces first, exactly as saveparse4.py builds them"""
    for s, fm in ((p.prov, '_pf'), (p.ctry, '_cf')):
        codes = [f'_v={{v={c} n=' for c in s.codes]
        for r, name in enumerate(s.ids):
            row = s.val[r]
            nz = np.nonzero(row)[0]
            var = ''.join([f'{codes[c]}{fmt(v)}}} ' for c, v in zip(nz.tolist(), row[nz].tolist())])
            flags = s.flags(r) or ['foo']            # get_flag() of saveparse4.py: a block without flags gets "foo"
            fl = ''.join([f'{fm}={{f={f}}} ' for f in flags])
            mo = ' '.join([f'{k}={{m={m}}} ' for k, m in s.mods(r)])
            yield f'{name} = {{\n{var}\n{fl}\n{mo}}}\n'


def dump(p, eol=None, files=None):
    """-> list of file contents (bytes); split like saveparse4.py (48024 KiB of block text, counted with \\n). files = as many as the mod's script
    loads (POP_Init.001 to .00N): larger ones when the text needs more, an empty one at the end when it needs fewer"""
    texts = list(entries(p))

    def split(limit):
        parts, size = [[]], 0
        for e in texts:
            if size + len(e) > limit:
                parts.append([])
                size = 0
            parts[-1].append(e)
            size += len(e)
        return parts
    parts = split(LIMIT)
    if files and len(parts) > files:
        parts = split(-(-sum(map(len, texts)) // files) + max(map(len, texts)))
    parts += [[]] * ((files or 0) - len(parts))
    eol = eol or p.meta.get('eol', '\r\n')
    return [(HEAD % (i + 1) + ''.join(x) + TAIL).replace('\n', eol).encode('latin-1') for i, x in enumerate(parts)]


def load(source, force=False):
    """PopInit of a sha/ref (cached in data/truth/<sha>/) or of a folder (not cached)"""
    if source.endswith('.npz'):
        return PopInit.open(source)
    if os.path.isdir(source):
        return parse(read_files(source), key_names(source), {'source': os.path.abspath(source)})
    sha = resolve(source)
    path = os.path.join(TRUTH, sha, 'popinit.npz')
    if os.path.exists(path) and not force:
        return PopInit.open(path)
    raw = read_files(sha)
    if not raw:
        raise SystemExit(f'{source}: no 00-POP_Init files')
    p = parse(raw, key_names(sha), {'sha': sha})
    p.save(path)
    return p


def _parse_pdx_ids(text, name):
    m = re.search(r'\b' + name + r'\s*=\s*\{(.*?)\}', re.sub(r'#[^\n]*', '', text), re.S)
    return set(m[1].split()) if m else set()


def export_order(ref):
    """(province ids, tags) in the order saveparse4.py writes them on Windows: file names of history/provinces and
    history/countries as NTFS lists them (upper-cased name order), without seas, lakes, random-only and impassable"""
    ls = git('-c', 'core.quotepath=off', 'ls-tree', '-r', '-z', '--name-only', ref, SRC + 'history/provinces/',
             SRC + 'history/countries/').decode('utf-8', 'surrogateescape').split('\0')
    dm = git('show', f'{ref}:{SRC}map/default.map').decode('latin-1')
    cl = git('show', f'{ref}:{SRC}map/climate.txt').decode('latin-1')
    skip = set().union(*(_parse_pdx_ids(dm, n) for n in ('only_used_for_random', 'lakes', 'sea_starts')),
                       _parse_pdx_ids(cl, 'impassable'))
    res = []
    for sub in ('provinces', 'countries'):
        pre = SRC + f'history/{sub}/'
        f = sorted((x[len(pre):] for x in ls if x.startswith(pre) and x.endswith('.txt') and '/' not in x[len(pre):]),
                   key=str.upper)
        ids = [os.path.splitext(x)[0].split('-')[0].strip() for x in f]
        res.append([i for i in ids if i not in skip] if sub == 'provinces' else ids)
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['load', 'roundtrip', 'write', 'show', 'order'])
    ap.add_argument('args', nargs='+')
    ap.add_argument('--force', action='store_true')
    a = ap.parse_args()
    ok = True
    if a.cmd == 'load':
        for s in a.args:
            p = load(s, a.force)
            print(s, 'provinces', p.prov.val.shape, 'countries', p.ctry.val.shape, p.meta)
    elif a.cmd == 'roundtrip':
        for s in a.args:
            raw = read_files(s)
            with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:     # through the npz, like an engine run
                parse(raw).save(os.path.join(tmp, 'x.npz'))
                new = dump(PopInit.open(os.path.join(tmp, 'x.npz')))
            same = [x == y for x, y in zip(raw, new)]
            good = len(raw) == len(new) and all(same)
            ok &= good
            print(s, 'IDENTICAL' if good else f'DIFFERENT {len(raw)} vs {len(new)} files, {same}', [len(x) for x in new])
    elif a.cmd == 'write':
        os.makedirs(a.args[1], exist_ok=True)
        for i, b in enumerate(dump(load(a.args[0]))):
            with open(os.path.join(a.args[1], f'00-POP_Init-{i}.txt'), 'wb') as f:
                f.write(b)
    elif a.cmd == 'show':
        p = load(a.args[0])
        s = p.prov if a.args[1].isdigit() else p.ctry
        r = s.index()[a.args[1]]
        for k, c, v in zip(s.keys, s.codes, s.val[r]):
            if (v and len(a.args) == 2) or any(re.fullmatch(x, k) for x in a.args[2:]):
                print(f'{c} {k:40} {fmt(v)}')
        if len(a.args) == 2:
            print('flags', *s.flags(r))
            print('modifiers', *(f'{k}:{m}' for k, m in s.mods(r)))
    elif a.cmd == 'order':
        for s in a.args:
            p, (pr, ct) = load(s), export_order(s)
            x, y = [str(i) for i in p.prov.ids], [str(i) for i in p.ctry.ids]
            print(s, 'provinces', 'OK' if x == pr else f'DIFFERENT {len(x)} {len(pr)} extra {sorted(set(x) - set(pr))[:9]} '
                  f'missing {sorted(set(pr) - set(x))[:9]}', 'countries', 'OK' if y == ct else f'DIFFERENT {len(y)} {len(ct)}'
                  f' {[(q, w) for q, w in zip(y, ct) if q != w][:4]}')
            ok &= x == pr and y == ct
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
