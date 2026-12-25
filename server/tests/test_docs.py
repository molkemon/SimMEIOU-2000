"""The commands in AGENTS.md and docs/AGENT-RECIPES.md are real: they parse, their knobs exist, their formulas can be read, their paths are routes, and
files they mention are there. (They were also run for real; what needs MEIOU itself cannot run here.)"""
import json, re, shlex
from pathlib import Path

import pytest

from simlab import app, metric
from simlab.cli import commands

ROOT = Path(__file__).resolve().parents[2]
DOCS = [ROOT / 'AGENTS.md', ROOT / 'docs' / 'AGENT-RECIPES.md']


def lines():
    for doc in DOCS:
        for block in re.findall(r'```sh\n(.*?)```', doc.read_text(encoding='utf-8'), re.S):
            for line in block.splitlines():
                if line.strip():
                    yield doc.name, line
        for line in re.findall(r'`(sm [^`]+)`', doc.read_text(encoding='utf-8')):
            yield doc.name, line


def words(line):
    return shlex.split(line, comments=True)


def test_commands_parse():
    ap, knobs, n = commands.parser(), {k['id'] for k in json.loads((ROOT / 'knobs' / 'knobs.json').read_text(encoding='utf-8'))['knobs']}, 0
    for doc, line in lines():
        w = words(line)
        if w[0] != 'sm' or '...' in line or w == ['sm', 'mcp'] or any(x in ('RUN', 'COMMAND', 'NAME', 'popinit`') for x in w) or w[1:] == ['checks'] or w[1:3] == ['export', 'RUN']:
            continue
        n += 1
        a = ap.parse_args(w[1:])                                # SystemExit = a mistake in the document
        for id, _ in [*getattr(a, 'set', []), *getattr(a, 'scale', [])]:
            assert '#' in id or id in knobs, (doc, line)
        for id in [k[0] for k in a.knob] if a.full == 'optimize' else [a.knob] if a.full == 'sweep' else [a.id] if a.full == 'knobs show' else []:
            assert id in knobs, (doc, line)
        if getattr(a, 'metric', None) and a.full != 'history':
            metric.parse(a.metric)
    assert n >= 30


def test_formulas_in_the_text():
    for doc in DOCS:
        for f in re.findall(r'`((?:mean|sum|growth|world)\([^`]*\))`', doc.read_text(encoding='utf-8')):
            if '...' not in f:
                metric.parse(f)


def test_paths_are_routes():
    known = {re.sub(r'\{[^}]+\}', '*', r.path) for r in app.ROUTES}
    seen = {re.sub(r'<id>', '*', p).rstrip('.') for d in DOCS for p in re.findall(r'(?<!src)(/api/[\w/<>.]+)', d.read_text(encoding='utf-8'))}
    assert seen and seen <= known, seen - known


@pytest.mark.parametrize('doc', DOCS, ids=lambda d: d.name)
def test_files_are_there(doc):
    text = doc.read_text(encoding='utf-8')
    for f in re.findall(r'`((?:engine|server|web|launcher|packaging|knobs|realworld|tools|docs|tests)/[\w./-]*)`', text):
        assert (ROOT / f).exists() or f in ('engine/build/simlab-engine', 'web/dist') or 'tests/test_' in f and (ROOT / 'server' / f).exists(), f
    for f in re.findall(r'python3? ((?:tools|tests)/\S+\.py)', text):
        assert (ROOT / f).is_file(), f


def test_the_guide_names_real_options():
    """parameters in the guide's examples exist in the description of the API"""
    from simlab import openapi
    text = openapi.guide(True)
    for path, query in re.findall(r'GET\s+/api(/[^\s?`]+)\?([^\s`]+)', text):
        path = re.sub(r'<[^>]+>', '{id}', path)
        names = set(re.findall(r'(?:^|&)(\w+)=', query))
        assert names <= {*openapi.OPS[f'GET {path}']['params'], 'fields'}, (path, names)


def test_links_lead_somewhere():
    """relative links between the documents; ../../wiki and ../../releases are pages of GitHub"""
    files = [*ROOT.glob('*.md'), *(f for d in ('docs', 'wiki', 'server', 'web', 'realworld', 'launcher', 'packaging', 'engine') for f in (ROOT / d).glob('*.md'))]
    assert len(files) > 25
    for f in files:
        text = re.sub(r'```.*?```', '', f.read_text(encoding='utf-8'), flags=re.S)
        for link in re.findall(r'\]\(([^)\s]+)\)|(?:src|href)="([^"]+)"', text):
            path = (link[0] or link[1]).split('#')[0]
            if path and not re.match(r'[a-z]+:|(\.\./)+(wiki($|/)|releases)', path):
                assert (f.parent / path).exists(), f'{f.name}: {path}'
        for name in re.findall(r'\b(docs/[A-Z][\w-]*\.md)\b', text):
            assert (ROOT / name).is_file(), f'{f.name}: {name}'
