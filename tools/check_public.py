"""Refuse to publish private or third-party content.

Usage: python tools/check_public.py [--history]
Scans tracked files (and with --history every commit, message and author on HEAD) for the patterns in
secrets/private-patterns.txt (one regex per line, git-ignored because the list is itself private), for typical secrets,
and for file types that belong to Paradox or MEIOU. Exit code 1 when something is found.
"""
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SECRETS = [r'gh[pousr]_[A-Za-z0-9]{30,}', r'eyJhIjoi[A-Za-z0-9+/=]{40,}', r'-----BEGIN [A-Z ]*PRIVATE KEY-----']
GAME_FILES = re.compile(r'(\.(dds|tga|bmp|eu4|mod)$)|(^|/)00-POP_Init|(^|/)(provinces|heightmap|rivers|terrain)\.png$', re.I)


def git(*args):
    return subprocess.run(['git', *args], cwd=ROOT, capture_output=True, check=True).stdout


def main():
    local = ROOT / 'secrets' / 'private-patterns.txt'
    own = [l.strip() for l in local.read_text().splitlines() if l.strip()] if local.exists() else []
    if not own:
        print('note: no secrets/private-patterns.txt, only generic checks run')
    rx = re.compile('|'.join(f'(?:{p})' for p in own + SECRETS).encode(), re.I)
    bad = []
    for name in git('ls-files', '-z').decode().split('\0'):
        if not name:
            continue
        if GAME_FILES.search(name):
            bad.append(f'{name}: looks like a game or mod file')
        path = ROOT / name
        if path.is_file():
            for n, line in enumerate(path.read_bytes().split(b'\n'), 1):
                if rx.search(line):
                    bad.append(f'{name}:{n}: private pattern')
    if '--history' in sys.argv:
        for sha in git('rev-list', 'HEAD').decode().split():
            if rx.search(git('show', '--format=%an %ae %cn %ce %B', sha)):
                bad.append(f'commit {sha[:9]}: private pattern in author, message or diff')
    print('\n'.join(bad) or 'clean')
    return bool(bad)


if __name__ == '__main__':
    sys.exit(main())
