#!/usr/bin/env python3
"""The wiki: checks wiki/ and mirrors it, one way, to the wiki of the GitHub repository.

    python tools/publish_wiki.py               dry run: checks everything and shows what would change on GitHub
    python tools/publish_wiki.py --check       only the checks, without network: links, headings, pictures, links from the web app and the README
    python tools/publish_wiki.py --accuracy    writes the numbers of docs/VALIDATION.md into wiki/How-exact-is-it.md
    python tools/publish_wiki.py --out FOLDER  writes the pages as GitHub would get them into a folder
    python tools/publish_wiki.py --push        publishes

wiki/ is the source, the GitHub wiki a copy: pages edited or added there are overwritten or removed. In wiki/ links are ordinary relative links to files, so that they work in the
repository, in an editor and offline. For the wiki, which has no folders and shows its first page at another depth than the others, they become full addresses.
--repo owner/name, else $GITHUB_REPOSITORY, else the remote "origin". $GH_TOKEN is used when it is set, else git's own login. Exit codes: 1 something is wrong, 3 there is no wiki yet."""
import argparse, base64, difflib, os, re, shutil, statistics, subprocess, sys, tempfile
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
WIKI = ROOT / 'wiki'
BRANCH = 'main'
MOST_BYTES = 6_000_000
LINK = re.compile(r'(!?)\[((?:[^\[\]]|\[[^\]]*\])*)\]\(([^()\s]+)\)')
CODE = re.compile(r'(^(?P<f>```|~~~).*?^\s*(?P=f)\s*$|`(?!\]\()[^`\n]+`(?!\]\())', re.M | re.S)              # `code` as the whole label of a link stays part of the link
START, END = '<!-- accuracy:start -->', '<!-- accuracy:end -->'
NO_WIKI = """{repo} has no wiki yet. GitHub creates it with the first page, and only a person can make that one:
  1. In the settings of the repository, "Features": tick "Wikis".
  2. Open https://github.com/{repo}/wiki, press "Create the first page", then "Save page". The text does not matter, it is replaced.
  3. Run this again (or the workflow "Wiki")."""


def outside_code(text, f):
    """f on everything that is not code"""
    out, at = [], 0
    for m in CODE.finditer(text):
        out += [f(text[at:m.start()]), m[0]]
        at = m.end()
    return ''.join(out + [f(text[at:])])


def slugs(text):
    """the anchors GitHub gives to the headings of a page"""
    seen, out = {}, set()
    for h in re.findall(r'^#{1,6}\s+(.+?)\s*#*$', CODE.sub(lambda m: m[0] if m[0][0] == '`' and '\n' not in m[0] else '', text), re.M):
        s = re.sub(r'[^\w\- ]', '', LINK.sub(lambda m: m[2], h).replace('`', '').lower()).replace(' ', '-')
        n = seen.get(s, 0)
        seen[s] = n + 1
        out.add(f'{s}-{n}' if n else s)
    return out


def convert(text, repo, folder=WIKI):
    """a page of wiki/ as the GitHub wiki needs it"""
    web = f'https://github.com/{repo}'

    def link(m):
        bang, label, target = m.groups()
        if re.match(r'[a-z]+:|#', target):
            return m[0]
        path, _, anchor = target.partition('#')
        anchor = anchor and '#' + anchor
        full = Path(os.path.normpath(folder / unquote(path)))
        up = os.path.relpath(full, ROOT).replace(os.sep, '/')
        if up.startswith('../../'):                                         # ../../../releases: a page of the repository on GitHub
            new = f'{web}/{up[6:]}'
        elif full.parent == WIKI and full.suffix == '.md':
            new = f'{web}/wiki/{full.stem}'
        elif WIKI in full.parents and bang:
            new = f'https://raw.githubusercontent.com/wiki/{repo}/{full.relative_to(WIKI).as_posix()}'
        else:
            new = f"{web}/{'tree' if full.is_dir() else 'blob'}/{BRANCH}/{up}"
        return f'{bang}[{label}]({new}{anchor})'
    return outside_code(text, lambda s: LINK.sub(link, s))


def pages():
    return sorted(WIKI.glob('*.md'))


def check():
    bad, used, texts = [], set(), {p: p.read_text(encoding='utf-8') for p in [*pages(), ROOT / 'README.md']}
    for page, text in texts.items():
        name = page.relative_to(ROOT)
        if len(LINK.findall(CODE.sub('', text))) != len(re.findall(r'\]\(', CODE.sub('', text))):
            bad.append(f'{name}: a link that this tool cannot read (blanks or brackets in the address?)')
        for bang, label, target in LINK.findall(CODE.sub('', text)):
            if re.match(r'[a-z]+:', target):
                continue
            path, _, anchor = target.partition('#')
            full = Path(os.path.normpath(page.parent / unquote(path))) if path else page
            up = os.path.relpath(full, ROOT).replace(os.sep, '/')
            if up.startswith('../../'):
                rest = up[6:]
                if rest.startswith('wiki/') and not (WIKI / f"{rest[5:].split('/')[0]}.md").is_file():
                    bad.append(f'{name}: no wiki page {rest[5:]}')
                elif rest.split('/')[0] not in ('releases', 'issues', 'wiki', 'discussions'):
                    bad.append(f'{name}: {target} leads out of the repository')
                continue
            if up.startswith('..') or not full.exists():
                bad.append(f'{name}: {target} does not exist')
                continue
            if bang:
                used.add(full)
            if anchor and full.suffix == '.md' and anchor not in slugs(texts.get(full) or full.read_text(encoding='utf-8')):
                bad.append(f'{name}: {target}: there is no such heading')
    names = {p.stem for p in pages()}
    side = {Path(t.partition('#')[0]).stem for _, _, t in LINK.findall((WIKI / '_Sidebar.md').read_text(encoding='utf-8'))}
    bad += [f'wiki/{n}.md is missing in _Sidebar.md' for n in sorted(names - side - {'_Sidebar', '_Footer'})]
    app = ROOT / 'web' / 'src'
    for f in [*app.rglob('*.tsx'), app / 'lib' / 'wiki.ts']:
        s = f.read_text(encoding='utf-8')
        found = re.findall(r"^\s+map: .*", s, re.M) if f.name == 'wiki.ts' else []
        want = re.findall(r'<HelpLink page="([^"]+)"', s) + re.findall(r"wiki\('([^']+)'\)", s) + [x for line in found for x in re.findall(r": '([^']+)'", line)]
        bad += [f'{f.relative_to(ROOT)}: the help opens a wiki page that does not exist: {p}' for p in want if p not in names]
    pics = [p for p in (WIKI / 'images').rglob('*') if p.is_file()]
    bad += [f'{p.relative_to(ROOT)} is not used on any page' for p in pics if p not in used]
    if (size := sum(p.stat().st_size for p in pics)) > MOST_BYTES:
        bad.append(f'the pictures have {size / 1e6:.1f} MB, at most {MOST_BYTES / 1e6:.0f}')
    now = (WIKI / 'How-exact-is-it.md').read_text(encoding='utf-8')
    return bad


# ------------------------------------------------------------------------------------------------ the numbers of "How exact is it"
# rows of the table "World totals" that a balancer asks for, in plain words
FIGURES = (('people', 'People'), ('wealth, all classes', 'Savings of all classes'), ('wealth of peasants', 'Savings of the peasants'), ('wealth of burghers', 'Savings of the burghers'), ('price 1 (food)', 'Price of food'),
           ('price 5 (fuel)', 'Price of fuel'), ('price 4 (fibre)', 'Price of fibre'), ('price 21 (consumer goods)', 'Price of consumer products'), ('price 23 (naval)', 'Price of naval products'),
           ('price 25 (luxury)', 'Price of luxury products'), ('supply of food', 'Food made'), ('agriculture', 'Size of farms'), ('workshops', 'Size of workshops'), ('commerce', 'Size of commerce'), ('burghers', 'Number of burghers'), ('development', 'Development'))
CELL = re.compile(r'([+-][\d.]+) % \(([\d.]+)\)( \*\*out\*\*)? / ([\d.]+) \(([\d.]+)\)')


def table(text, heading):
    """header and rows of the first table below a heading"""
    m = re.search(rf'^#+ {re.escape(heading)}\s*$(.*?)(?=^#+ |\Z)', text, re.M | re.S)
    rows = [[c.strip() for c in line.strip().strip('|').split('|')] for line in re.findall(r'^\|.*\|\s*$', m[1], re.M)] if m else []
    if len(rows) < 3:
        raise SystemExit(f'docs/VALIDATION.md has no table below "{heading}" any more: adapt accuracy() in tools/publish_wiki.py')
    return rows[0], rows[2:]


def accuracy():
    """the block between the marks, from docs/VALIDATION.md"""
    text = (ROOT / 'docs' / 'VALIDATION.md').read_text(encoding='utf-8')
    head, rows = table(text, 'World totals')
    full = [i for i, h in enumerate(head) if '(350)' in h]                  # only simulations of full length
    have = {r[0]: [CELL.fullmatch(r[i]) for i in full] for r in rows if len(r) == len(head)}
    if missing := [k for k, _ in FIGURES if not all(have.get(k) or [None])]:
        raise SystemExit(f'docs/VALIDATION.md, "World totals": cannot read {", ".join(missing)}')
    out = [f'World values after 350 iterations, in {len(full)} sims of the devs:', '', '| | difference to the game | is that more than dice? |', '|---|---|---|']
    for key, label in FIGURES:
        c = have[key]
        off, beyond = [abs(float(m[1])) for m in c], sum(bool(m[3]) for m in c)
        lo, hi = f'{min(off):.1f}', f'{max(off):.1f}'
        out.append(f"| {label} | {'none' if hi == '0.0' else f'{hi} %' if lo == hi else f'{lo} to {hi} %'} | {'no' if not beyond else f'in {beyond} of {len(c)} sims'} |")
    every = [m for cells in have.values() for m in cells if m]
    ratio = [float(m[4]) / float(m[5]) for m in every if float(m[5]) > 0]
    same = [float(m[1]) for m in every]
    out += ['', f'Over all {len(have)} world values of that comparison, half are off by less than {statistics.median(map(abs, same)):.1f} %. A single province differs from the game about '
            f'{statistics.median(ratio):.1f} times as much as it differs between two of our own runs with other dice.', '']
    head, rows = table(text, 'Is the machinery exact?')
    long = [r for r in rows if r[1] == '350']
    out += [f"And the counting itself? Far away in Chile a few provinces trade with nobody, so no small gap from elsewhere can reach them. There, after 350 iterations, "
            f"{min(r[2] for r in long)} of all numbers are equal to the last digit. With other dice it would be {min(r[3] for r in long)} to {max(r[3] for r in long)}.", '']
    return '\n'.join(out)


def with_accuracy(page):
    a, rest = page.split(START)
    return f'{a}{START}\n{accuracy()}{END}{rest.split(END)[1]}'


# ------------------------------------------------------------------------------------------------ publishing
def repo_name():
    if r := os.environ.get('GITHUB_REPOSITORY'):
        return r
    url = subprocess.run(['git', 'remote', 'get-url', 'origin'], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    m = re.search(r'github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?$', url)
    return m[1] if m else None


def build(out, repo):
    for p in pages():
        (out / p.name).write_text(convert(p.read_text(encoding='utf-8'), repo), encoding='utf-8', newline='\n')
    shutil.copytree(WIKI / 'images', out / 'images')


def git(*args, cwd=None, ok=False):
    env = {**os.environ, 'GIT_TERMINAL_PROMPT': '0', 'LC_ALL': 'C'}
    if token := os.environ.get('GH_TOKEN'):                                  # through the environment: a command line can be read by others
        login = base64.b64encode(f'x-access-token:{token}'.encode()).decode()
        env |= {'GIT_CONFIG_COUNT': '1', 'GIT_CONFIG_KEY_0': 'http.https://github.com/.extraheader', 'GIT_CONFIG_VALUE_0': f'AUTHORIZATION: basic {login}'}
    r = subprocess.run(['git', *args], cwd=cwd, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode and not ok:
        raise SystemExit(f'git {args[0]} failed: {r.stderr.strip()}')
    return r


def publish(repo, url, push):
    with tempfile.TemporaryDirectory(prefix='simmeiou-wiki-') as tmp:
        there = Path(tmp) / 'wiki'
        r = git('clone', '-q', '--depth', '1', url, str(there), ok=True)
        if r.returncode:
            if re.search(r'not found|could not read Username|does not exist|not appear to be a git', r.stderr, re.I):
                print(NO_WIKI.format(repo=repo), file=sys.stderr)
                return 3
            raise SystemExit(f'the wiki could not be fetched: {r.stderr.strip()}')
        old = {p.relative_to(there).as_posix(): p.read_bytes() for p in there.rglob('*') if p.is_file() and '.git' not in p.relative_to(there).parts}
        for p in there.iterdir():
            if p.name != '.git':
                shutil.rmtree(p) if p.is_dir() else p.unlink()
        build(there, repo)
        new = {p.relative_to(there).as_posix(): p.read_bytes() for p in there.rglob('*') if p.is_file() and '.git' not in p.relative_to(there).parts}
        changed = [n for n in sorted(old.keys() | new.keys()) if old.get(n) != new.get(n)]
        for n in changed:
            print('  added   ' if n not in old else '  removed ' if n not in new else '  changed ', n)
            if not push and n in old and n in new and n.endswith('.md'):
                diff = difflib.unified_diff(old[n].decode('utf-8', 'replace').splitlines(True), new[n].decode().splitlines(True), 'on GitHub', 'here', n=0)
                print(''.join(list(diff)[:20]))
        if not changed:
            print('the wiki is up to date')
            return 0
        if not push:
            print(f'{len(changed)} files would change. Nothing was sent (--push does it).')
            return 0
        sha = git('rev-parse', '--short', 'HEAD', cwd=ROOT, ok=True).stdout.strip()
        git('add', '-A', cwd=there)
        git('-c', 'user.name=github-actions[bot]', '-c', 'user.email=41898282+github-actions[bot]@users.noreply.github.com', 'commit', '-q', '-m', f'Pages of wiki/ at {sha}', cwd=there)
        git('push', '-q', 'origin', 'HEAD', cwd=there)
        print(f'{len(changed)} files published: https://github.com/{repo}/wiki')
        return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--check', action='store_true'); ap.add_argument('--accuracy', action='store_true'); ap.add_argument('--push', action='store_true')
    ap.add_argument('--out', type=Path); ap.add_argument('--repo'); ap.add_argument('--remote', help='address of the wiki repository, for tests')
    a = ap.parse_args()
    if a.accuracy:
        p = WIKI / 'How-exact-is-it.md'
        p.write_text(with_accuracy(p.read_text(encoding='utf-8')), encoding='utf-8', newline='\n')
        print(f'{p.relative_to(ROOT)} has the numbers of docs/VALIDATION.md')
        return 0
    if bad := check():
        print('\n'.join(bad))
        return 1
    print(f'{len(pages())} pages, all links and pictures are there')
    if a.check:
        return 0
    repo = a.repo or repo_name()
    if not repo or not re.fullmatch(r'[\w.-]+/[\w.-]+', repo):
        raise SystemExit('which repository? --repo owner/name')
    if a.out:
        a.out.mkdir(parents=True, exist_ok=True)
        if any(a.out.iterdir()):
            raise SystemExit(f'{a.out} is not empty')
        build(a.out, repo)
        return 0
    return publish(repo, a.remote or f'https://github.com/{repo}.wiki.git', a.push)


if __name__ == '__main__':
    sys.exit(main())
