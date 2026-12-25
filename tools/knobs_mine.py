"""Mine the MEIOU git history for changed numbers.

    knobs_mine.py --repo MEIOU_CHECKOUT --out data/knobs/changes.jsonl

One line per changed literal: {sha, date, author, subject, file, def, sig, ord, from, to}. A change is recorded when the
statement stayed the same apart from its numbers and further arguments (statement sequences are aligned with difflib), so
moved or re-indented code never counts. Merge commits are skipped. The same change on several branches (rebases,
cherry-picks: same author date, definition, statement and values) counts once. Read-only on the checkout.
"""
import argparse, difflib, json, os, re, subprocess, sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pdxlit

ROOTS = ['MEIOUandTaxes1/src/', 'MEIOUandTaxes1/']
SUBS = ['common/scripted_effects', 'common/scripted_triggers', 'common/scripted_functions', 'common/defines',
        'common/defines.lua', 'common/static_modifiers', 'common/event_modifiers', 'common/prices', 'events',
        'constants.txt']
SKIP = re.compile(r'POP_Init|SYS-(Pin|GetProv|GetTag|GetTagName|SetTagID|RightsInit)\.txt|/(MTUI|TEMP|FE-|DIS-|DLC-)')
REPO = None


def git(*args, data=None):
    return subprocess.run(['git', '-C', REPO, *args], input=data, capture_output=True, check=True).stdout


def commits(refs):
    """[(sha, date, author, subject, [(old blob, new blob, path)])], oldest first."""
    paths = [r + s for r in ROOTS for s in SUBS]
    raw = git('log', '--no-merges', '--reverse', '--raw', '--no-abbrev', '--no-renames', '--format=%x01%H%x02%aI%x02%an%x02%s',
              *refs, '--', *paths).decode('utf-8', 'replace')
    for c in raw.split('\x01')[1:]:
        head, _, body = c.partition('\n')
        files, gone, new = [], {}, {}
        for line in body.splitlines():
            if not line.startswith(':'):
                continue
            meta, path = line.split('\t', 1)
            _, _, old, blob, _ = meta.split()
            if SKIP.search(path) or not path.endswith(('.txt', '.lua')):
                continue
            if not int(blob, 16):
                gone[os.path.basename(path)] = (old, path)
            elif not int(old, 16):
                new[os.path.basename(path)] = (blob, path)
            else:
                files.append((old, blob, path))
        files += [(gone[b][0], new[b][0], new[b][1]) for b in new if b in gone]  # moved to another folder
        if files:
            yield (*head.split('\x02'), files)


def by_def(blob, path):
    out = defaultdict(list)
    if path.endswith('constants.txt'):  # NAME : value  # comment
        for m in re.finditer(r'^(\w+)\s*:\s*(-?[\d.]+)', git('cat-file', 'blob', blob).decode('latin-1'), re.M):
            out[m.group(1)].append(('constant', float(m.group(2))))
        return out
    for l in pdxlit.literals(git('cat-file', 'blob', blob).decode('latin-1'), path):
        out[l.defn].append((l.sig, l.value))
    return out


def loose(sig):
    """Statement identity that survives added, removed or renamed further arguments: effect, first word argument, parameter."""
    stmt, _, param = sig.rpartition('@')
    effect, _, args = stmt.partition('{')
    first = next((a for a in args.rstrip('}').split() if not a.endswith('#')), '')
    return effect, first, param


def pairs(sa, sb):
    """Index pairs of the same number before and after."""
    if sa == sb:
        yield from ((i, i) for i in range(len(sa)))
        return
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, sa, sb, False).get_opcodes():
        if tag == 'equal':
            yield from zip(range(i1, i2), range(j1, j2))
        elif tag == 'replace' and i2 - i1 < 200 and j2 - j1 < 200:
            la, lb = [loose(s) for s in sa[i1:i2]], [loose(s) for s in sb[j1:j2]]
            for i, j, n in difflib.SequenceMatcher(None, la, lb, False).get_matching_blocks():
                yield from ((i1 + i + k, j1 + j + k) for k in range(n))


def job(c):
    sha, date, author, subject, files = c
    res = []
    for old, new, path in files:
        try:
            a, b = by_def(old, path), by_def(new, path)
        except RecursionError:
            continue
        for d in b:
            if a.get(d) == b[d] or d not in a:
                continue
            sa, sb = [s for s, _ in a[d]], [s for s, _ in b[d]]
            for i, j in pairs(sa, sb):
                if a[d][i][1] != b[d][j][1]:
                    s = sb[j]
                    res.append({'sha': sha[:9], 'date': date, 'author': author, 'subject': subject,
                                'file': re.sub(r'^MEIOUandTaxes1/(src/)?', '', path), 'def': d, 'sig': s,
                                'ord': sb[:j + 1].count(s), 'of': sb.count(s), 'from': a[d][i][1], 'to': b[d][j][1]})
    return res


def init(repo):
    global REPO
    REPO = repo


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--repo', required=True)
    p.add_argument('--out', required=True)
    p.add_argument('--jobs', type=int, default=6)
    p.add_argument('refs', nargs='*', default=['--all'])
    a = p.parse_args()
    init(os.path.abspath(a.repo))
    cs = list(commits(a.refs or ['--all']))
    seen, n = set(), 0
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with ProcessPoolExecutor(a.jobs, initializer=init, initargs=(REPO,)) as ex, open(a.out, 'w', encoding='utf-8') as f:
        for res in ex.map(job, cs, chunksize=4):
            for r in res:
                key = (r['date'], r['def'], r['sig'], r['ord'], r['from'], r['to'])
                if key not in seen:
                    seen.add(key)
                    n += 1
                    f.write(json.dumps(r) + '\n')
    print(f'{len(cs)} commits, {n} changed literals')


if __name__ == '__main__':
    main()
