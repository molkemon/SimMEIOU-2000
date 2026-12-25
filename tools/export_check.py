#!/usr/bin/env python3
"""Is an engine export the same KIND of file as the one MEIOU's developers commit? Everything but the numbers.

  export_check.py OUTDIR SRC [--ref SHA]      OUTDIR = result folder of the engine, SRC = the source tree it ran on (keys.txt)

Strict check of the files (always): ASCII, one kind of line end, braces, only the macros of 000-meta-effects.txt, values that fit EU4's range,
no zero, no double names, sorted variables, same bytes after reading and writing again (tools/popinit.py).
With --ref: comparison with the POP_Init files of that commit: rows and their order, keys that are present or absent, flags, modifiers with their
kind, order inside a block, sizes. What depends on amounts (a value that happens to be 0, bits of a sum like Stat_TaxVal_0.64) is counted only;
names listed under "structure" have to be explained. Exit code 1 when the strict check fails.
"""
import argparse, collections, os, re, sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import popinit, popinit_export

BLOCK = re.compile(r'(\d+|[A-Z][A-Z0-9]{2}) = \{')
ENTRY = {'_v': re.compile(r'_v=\{v=([A-Za-z_]\w*) n=(-?(?:0|[1-9]\d*)\.\d{3})\} '), '_f': re.compile(r'_([pc])f=\{f=([\w.\-]+)\} '),
         '_m': re.compile(r'(_pmh?|_ppmh?|_cmh?)=\{m=([^\s{}="]+)\} ')}


def strict(files, known=None):
    """problems of the files (list of bytes) as text; known = names a variable may have (codes of keys.txt and plain ones)"""
    bad = []
    note = lambda s: bad.append(s) if len(bad) < 50 else None
    for n, raw in enumerate(files):
        if not raw.isascii():
            note(f'file {n}: not ASCII')
        crlf, lf = raw.count(b'\r\n'), raw.count(b'\n')
        if raw.count(b'\r') != crlf or crlf not in (0, lf):
            note(f'file {n}: mixed line ends')
        t = raw.decode('latin-1').replace('\r\n', '\n')
        head, tail = popinit.HEAD % (n + 1), popinit.TAIL
        if not t.startswith(head) or not t.endswith(tail):
            note(f'file {n}: frame of the event')
            continue
        depth = 0
        for m in re.finditer('[{}]', t):
            depth += 1 if m[0] == '{' else -1
            if depth < 0:
                break
        if depth:
            note(f'file {n}: braces do not match')
        body = t[len(head):-len(tail)]
        lines = body.split('\n')[:-1]
        if len(lines) % 4:
            note(f'file {n}: blocks are not four lines each')
            continue
        for j in range(0, len(lines), 4):
            b = BLOCK.fullmatch(lines[j])
            if not b:
                note(f'file {n}, line {j}: {lines[j][:60]!r}')
                continue
            who, prov = b[1], b[1].isdigit()
            v = ENTRY['_v'].findall(lines[j + 1])
            if sum(len(a) + len(x) + 11 for a, x in v) != len(lines[j + 1]):
                note(f'{who}: variables')
            names = [a for a, _ in v]
            if any(a >= c for a, c in zip(names, names[1:])):
                note(f'{who}: variables not sorted or double')
            for a, x in v:
                if float(x) == 0 or abs(float(x)) > 2147483.647:
                    note(f'{who}: {a} = {x}')
                if known is not None and a not in known:
                    note(f'{who}: unknown variable {a}')
            f = ENTRY['_f'].findall(lines[j + 2])
            if not f or sum(len(x) + 9 for _, x in f) != len(lines[j + 2]) or any((a == 'p') != prov for a, _ in f) or len({x for _, x in f}) != len(f):
                note(f'{who}: flags')
            line = lines[j + 3]
            m = ENTRY['_m'].findall(line)
            if ' '.join(f'{k}={{m={x}}} ' for k, x in m) + '}' != line or any(k.startswith('_c') == prov for k, _ in m) or len({x for _, x in m}) != len(m):
                note(f'{who}: modifiers')
    if not bad:
        back = popinit.dump(popinit.parse(files), files=len(files))
        if back != files:
            note('not the same bytes after reading and writing')
    return bad


AMOUNT = re.compile(r'(_neg)?_\d+(\.\d+)?$')         # one bit of a sum


def names(side, row):
    return [str(x) for x in side.flags(row)], [f'{k} {m}' for k, m in side.mods(row)]


def in_order(a, b):
    """longest common start of two lists of common names, as a share"""
    s = set(a) & set(b)
    a, b = [x for x in a if x in s], [x for x in b if x in s]
    return a == b


def compare(a, b, out=print):
    """a = export, b = committed. Returns {(scope, what, name): (only export, only committed)}"""
    res = {}
    for sc in 'pc':
        A, B = a.side(sc), b.side(sc)
        ia, ib = [str(x) for x in A.ids], [str(x) for x in B.ids]
        out(f'\n{"PROVINCES" if sc == "p" else "COUNTRIES"}: {len(ia)} rows, committed {len(ib)}, ' + ('same rows in the same order' if ia == ib else
            f'only in the export {sorted(set(ia) - set(ib))[:10]}, only committed {sorted(set(ib) - set(ia))[:10]}, order {"same" if [x for x in ia if x in set(ib)] == [x for x in ib if x in set(ia)] else "DIFFERENT"}'))
        xa, xb = A.index(), B.index()
        ids = [i for i in ib if i in xa]
        ra, rb = [xa[i] for i in ids], [xb[i] for i in ids]
        ka, kb = ({str(k).lstrip('?'): n for n, k in enumerate(S.keys)} for S in (A, B))
        zero = np.zeros(len(ids), bool)
        cells = [0, 0, 0]
        for k in sorted(ka.keys() | kb.keys()):
            x = A.val[ra, ka[k]] != 0 if k in ka else zero
            y = B.val[rb, kb[k]] != 0 if k in kb else zero
            o, u = int((x & ~y).sum()), int((y & ~x).sum())
            cells = [cells[0] + int((x & y).sum()), cells[1] + o, cells[2] + u]
            if o or u:
                res[sc, 'variable', k] = (o, u, int((x & y).sum()), ' '.join(np.array(ids)[x & ~y][:5]) + ' | ' + ' '.join(np.array(ids)[y & ~x][:5]))
        out(f'  variables: present in both {cells[0]}, only in the export {cells[1]}, only committed {cells[2]}')
        for j, what in enumerate(('flag', 'modifier')):
            both, one, two = collections.Counter(), collections.defaultdict(list), collections.defaultdict(list)
            same = 0
            for r, q, i in zip(ra, rb, ids):
                l, m = names(A, r)[j], names(B, q)[j]
                s, t = set(l), set(m)
                both.update(s & t)
                for z in s - t: one[z].append(i)
                for z in t - s: two[z].append(i)
                same += in_order(l, m)
            out(f'  {what}s: in both {sum(both.values())}, only in the export {sum(map(len, one.values()))}, only committed {sum(map(len, two.values()))}; same order in {same} of {len(ids)} blocks')
            for z in one.keys() | two.keys():
                res[sc, what, z] = (len(one[z]), len(two[z]), both[z], ' '.join(one[z][:6]) + ' | ' + ' '.join(two[z][:6]))
    return res


def structure(res, drift):
    """the differences that amounts do not explain. drift = names that also differ between two runs of the engine with other dice"""
    return {k: v for k, v in res.items() if k not in drift and not (k[1] == 'modifier' and AMOUNT.search(k[2]))}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('out')
    ap.add_argument('src')
    ap.add_argument('--ref')
    ap.add_argument('--other', help='a run of the same tree with other dice: what differs between the two runs counts as amounts')
    a = ap.parse_args()
    files = list(popinit_export.export(a.out, a.src).values())
    codes = popinit_export.codes(a.src)
    bad = strict(files, set(codes.values()) | popinit_export.plain(a.out, codes))
    print(f'strict check of {len(files)} files, {[len(f) for f in files]} bytes:', 'OK' if not bad else 'FAILED')
    for b in bad:
        print('  ', b)
    if a.ref:
        truth = popinit.load(a.ref)
        print(f'committed {a.ref}: {truth.meta["sizes"]} bytes')
        mine = popinit.parse(files, {c: k for k, c in codes.items()})
        drift = {}
        if a.other:
            other = popinit.parse(list(popinit_export.export(a.other, a.src).values()), {c: k for k, c in codes.items()})
            drift = compare(mine, other, lambda *_: None)
        res = structure(compare(mine, truth), drift)
        print('\nstructure (name, only in the export, only committed, in both, examples):' if res else '\nno difference in structure')
        for (sc, what, name), v in sorted(res.items(), key=lambda x: (x[0][0], x[0][1], -(x[1][0] + x[1][1]))):
            print(f'  {"province" if sc == "p" else "country"} {what} {name:44} {v[0]:5} {v[1]:5} {v[2]:6}  {v[3]}')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
