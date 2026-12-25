#!/usr/bin/env python3
"""Compares the engine's expansion of scripted calls with tools/expand.py on every event of the simulation.

  expand_digest.py ENGINE SRC [event id ...]      ids default to the events of docs/recon/primitives.json

Both sides hash the token stream of the fully expanded `immediate` block. The hash of two texts in a row can be computed
from their hashes, so a definition is expanded once per argument list however often it is used."""
import json, os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.setrecursionlimit(10000)
from expand import Library, St, _subst                                     # noqa: E402

P, B = (1 << 61) - 1, 1000003
_tok, _pow = {}, [1]


def token(t):
    h = _tok.get(t)
    if h is None:
        h = 14695981039346656037
        for c in t.encode('latin-1'):
            h = (h ^ c) * 1099511628211 & 0xffffffffffffffff
        h = _tok[t] = h % P
    return h


def power(n):
    return pow(B, n, P)


class Digest:
    def __init__(self, lib):
        self.lib, self.memo = lib, {}

    def body(self, body):
        """(hash, tokens) of an unexpanded, substituted body"""
        h = n = 0
        for f in body:
            if not isinstance(f, St):
                h, n = (h * B + token(f)) % P, n + 1
                continue
            if f.key in self.lib.defs:
                a, m = self.call(f.key, () if f.val in ('yes', 'no') else self.lib.args(f.val))
                if f.val == 'no':
                    a, m = self.wrap('NOT', a, m)
            else:
                a, m = token(f.key) * B + token(f.op), 2
                if isinstance(f.val, str):
                    a, m = (a * B + token(f.val)) % P, 3
                else:
                    b, k = self.body(f.val)
                    a = ((a * B + token('{')) * power(k) + b) % P * B + token('}')
                    m += k + 2
            h, n = (h * power(m) + a) % P, n + m
        return h, n

    @staticmethod
    def wrap(key, a, m):
        head = ((token(key) * B + token('=')) * B + token('{')) % P
        return ((head * power(m) + a) * B + token('}')) % P, m + 4

    def call(self, name, args):
        k = name, args
        r = self.memo.get(k)
        if r is None:
            r = self.memo[k] = self.body(_subst(self.lib.defs[name], args))
        return r


def main():
    engine, src, ids = sys.argv[1], sys.argv[2], sys.argv[3:]
    if not ids:
        ids = [e['id'] for e in json.load(open(os.path.join(ROOT, 'docs/recon/primitives.json')))['events']]
    out = subprocess.run([engine, 'digest', '--src', src, *ids], check=True, stdout=subprocess.PIPE, text=True).stdout
    theirs = {l.split()[0]: tuple(map(int, l.split()[1:])) for l in out.splitlines()}
    lib = Library.from_dir(src)
    d, bad, tokens = Digest(lib), 0, 0
    for i in ids:
        ev = lib.event(i)
        mine = d.body(ev.immediate) if ev else (0, 0)
        tokens += mine[1]
        if mine != theirs.get(i):
            bad += 1
            print('DIFFERENT', i, mine, theirs.get(i))
    print(f'{len(ids)} events, {bad} different, {tokens} tokens')
    return bad > 0


if __name__ == '__main__':
    sys.exit(main())
