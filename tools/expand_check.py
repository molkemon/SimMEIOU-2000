#!/usr/bin/env python3
"""Proves tools/expand.py equal to MEIOU's own build: compiles event files with both and compares the statement trees.
usage: expand_check.py DIR_WITH_apply_scripts.py_AND_src [event file names ...]   (default: every file the sim uses)
Nothing is written; apply_scripts.py is only imported."""
import multiprocessing, os, sys
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from expand import Library

root = os.path.abspath(sys.argv[1]); sys.path.insert(0, root); sys.dont_write_bytecode = True
import apply_scripts as A
A.load_scripts()
L = Library.from_dir(os.path.join(root, 'src'), inline_noinline=False)


def mine(body): return [c if isinstance(c, str) else mine(c) if isinstance(c, list) else [c.key, c.op, c.val if isinstance(c.val, str) else mine(c.val)] for c in body]


def one(f):
    t = A.parse_file(os.path.join('src', 'events', f)); c = [True]
    while c[0]:
        c[0] = False; t = A.apply_script(t, A.scripts, c)
    return f, t == mine(L.expand(L.tree('events/' + f)))


files = sys.argv[2:] or [f for f in sorted(os.listdir('src/events')) if f.endswith('.txt') and not f.startswith('00-POP_Init')]
bad = 0
with ProcessPoolExecutor(6, multiprocessing.get_context('fork')) as ex:
    for f, ok in ex.map(one, files):
        if not ok: bad += 1; print('DIFFERENT', f)
print(len(files), 'files,', bad, 'different')
sys.exit(bad > 0)
