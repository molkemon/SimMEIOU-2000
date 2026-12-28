"""GET /api/openapi.json and /api/guide.md. The table below describes every route; tests/test_openapi.py compares it with app.ROUTES, with the
parameters each handler reads and with real answers, so it cannot fall behind. What exists only on the machine itself is left out
of the public listener's version."""
import re
from pathlib import Path

from . import __version__
from .aggregate import HOWS
from .errors import Fail
from .tokens import allowed

S, I, N, B = ({'type': t} for t in ('string', 'integer', 'number', 'boolean'))


def ref(name):
    return {'$ref': f'#/components/schemas/{name}'}


def many(x):
    return {'type': 'array', 'items': x}


def maybe(x):
    return {'anyOf': [x, {'type': 'null'}]}


def obj(need=(), **props):
    return {'type': 'object', 'properties': props, 'additionalProperties': False, **({'required': list(need)} if need else {})}


def mapping(x):
    return {'type': 'object', 'additionalProperties': x}


ANY = {}
SIGNAL = {'type': 'string', 'enum': ['clear', 'weak', 'noise', 'unknown'], 'description': 'Is a difference more than dice? clear: beyond the 99 % limit, weak: beyond 90 %, noise: not, unknown: nothing to judge it by'}
STATE = {'type': 'string', 'enum': ['queued', 'running', 'done', 'failed', 'cancelled']}
MOCK = {'type': 'boolean', 'description': 'true: numbers of the mock engine, made up, no simulation'}
ROW = {'type': 'object', 'required': ['id'], 'properties': {'id': {'anyOf': [I, S]}, 'name': maybe(S), 'owner': S, 'region': S, 'band': mapping(many(maybe(N))), 'course': mapping(many(maybe(N)))}, 'additionalProperties': maybe(N)}
VERDICT = dict(value_a=maybe(N), value_b=maybe(N), diff=maybe(N), rel=maybe(N), spread=maybe(N), signal=SIGNAL)
DIFFERS = {'type': 'object', 'description': 'what was set differently: numbers [{target, a, b}], source, seeds, iters ...', 'additionalProperties': ANY}
OVERRIDE = obj(('target', 'value'), target={**S, 'description': 'id of a knob or of a number of the script'}, op={'type': 'string', 'enum': ['set', 'scale']}, value=N)
RECORD = obj(province_every={**I, 'description': 'record provinces every n iterations, 0 = never (default 10)'}, keys={**maybe(many(S)), 'description': 'keys to record over time; default: a list of about 45'}, also={**many(S), 'description': 'keys to record beside those'})
SPEC = dict(name=S, ref={**S, 'description': 'source id'}, iters={**I, 'minimum': 1, 'maximum': 1000, 'default': 350}, seed={**I, 'description': 'the first seed; the standard list starts at 1'},
            seeds={'anyOf': [I, many(I)], 'description': '1 to 16 seeds, or the list of them. 4 or more make differences judgeable'}, rulers={**I, 'description': 'seed of the rolled rulers, 0 = the standard set'},
            patches={**maybe(many(S)), 'description': 'fixes to apply; default: those marked default in /patches'}, overrides=many(OVERRIDE), base_run=maybe(S), notes=S, record=RECORD, finalise=B, tags=many(S),
            climate={**maybe(S), 'description': 'id of a climate scenario (/history/climate)'})
WHO = {'type': 'string', 'enum': ['shared', 'private'], 'description': 'shared: everybody with access sees the run; private: only its author and the person who runs this server, others see "private sim" in the queue. '
       'Default: private_runs of /me. A token may hide a run, not show it'}
CHOICES = {**mapping(S), 'description': '{id of a conflict, or a kind for all of that kind: id of one of its options}'}
CHANGES = obj((), run={**S, 'description': 'the numbers of this run'}, draft={**ref('RunSpec'), 'description': '... or of this run description'}, patches={**many(S), 'description': 'fixes to include (default: those of the run)'},
              climate={**B, 'description': 'false: without the climate scenario of the run'}, choices=CHOICES)
FOLDER = obj(('id', 'label', 'path'), id=S, label=S, path=S, branch=maybe(S), sha=maybe(S), dirty=maybe(B))
FILE = obj(('path', 'numbers', 'lines'), path=S, numbers=I, lines=I, diff=S, cut=S, summary={**many(obj(('key', 'numbers'), key=S, numbers=I, lowest=N, mean=N, highest=N)), 'description': 'how far the numbers of each key move, for files with very many'}, generated=obj(('by', 'source'), by=S, source=S),
           literals=many(obj(('line', 'col', 'from', 'to', 'by'), id=maybe(S), line=I, col=I, to=S, by=S, label=S, note=S, **{'from': S})))
CHANGED = dict(files=many(FILE), numbers=I, already={**I, 'description': 'numbers that have the wanted value there already'}, open={**I, 'description': 'conflicts without a choice'}, warnings=many(S),
               conflicts=many({'type': 'object', 'required': ['id', 'kind', 'text', 'options', 'choice'], 'properties': {'id': S, 'text': S, 'choice': maybe(S), 'options': many(obj(('id', 'label'), id=S, label=S)), 'kind': {
                   'type': 'string', 'enum': ['value', 'moved', 'missing', 'constant_differs', 'constant_partial', 'constant_values', 'generated']}}, 'additionalProperties': ANY}),
               parts=obj(('patches', 'climate'), patches=many(obj(('id', 'title', 'on'), id=S, title=S, on=B)), climate=maybe(obj(('id', 'on'), id=S, on=B))))
SCHEMAS = {
    'Changes': obj(('files', 'numbers', 'conflicts', 'open', 'warnings'), **CHANGED),
    'Error': obj(('error',), error=S, hint=S, code=S, retry_s=N),
    'Source': obj(('id', 'kind', 'label'), id=S, kind={'type': 'string', 'enum': ['folder', 'local_branch', 'remote_branch', 'commit', 'pr', 'tag', 'published']}, label=S, repo=maybe(S), sha=maybe(S), base_sha=maybe(S), base_id=S, base_label={**S, 'description': 'what base_sha is, when it is not simply the commit before'}, commits={**I, 'description': 'commits from base_sha to sha'},
                  dirty=B, snapshot=maybe(S), date=maybe(S), author=maybe(S), subject=maybe(S), url=S, pr=ANY, prepared=B, warnings=many(S), alternatives=many(S), local=B, sim=B, used=S, path=S),
    'RunSpec': obj(('ref',), **SPEC, visibility=WHO),
    'Run': obj(('id', 'state', 'iters', 'mock'), **SPEC, id=S, author=S, created=S, started=maybe(S), finished=maybe(S), state=STATE, phase=maybe(S), iter=I, seconds=maybe(N), error=maybe(S), pinned=B,
               summary=mapping(N), source=ref('Source'), sha=maybe(S), cached={**B, 'description': 'the same run was calculated before'}, sweep=maybe(S), sweep_id=maybe(S), data={**B, 'description': 'false: its results were removed to free space'},
               engine=S, mock=MOCK, ingame={**B, 'description': 'made in the game itself, not here: only the end state is known'}, ensemble=B, members=mapping(I), ensemble_id=S, visibility={**S, 'description': 'shared or private; only for the author and the person who runs this server'}, savable={**B, 'description': 'on the machine itself: its numbers can be saved into src (made by the owner, from a folder or branch of this machine)'}, moved={**B, 'description': 'its branch has newer commits'}),
    'Knob': obj(('id', 'label', 'group', 'value', 'available'), id=S, label=S, group=S, description=S, unit=S, mode={'type': 'string', 'enum': ['set', 'scale'], 'description': 'set: all its numbers get the value; scale: the value is a factor'},
                value=N, min=N, max=N, step=N, log=B, impact=I, impact_reason=S, affects=many(S), edits=I, history=many(ANY), targets=ANY, targets_total=I, available=B, missing=many(S), note=S, constant=ANY),
    'Number': obj(('id', 'file', 'line', 'value'), id=S, file=S, line=I, col=I, **{'def': S}, stmt=S, at={**maybe(I), 'description': 'where in stmt the number stands'}, text=S, value=N, key={**maybe(S), 'description': 'the key or argument the number belongs to'}, used_by=I, of={**S, 'description': 'class of people the call is about (SF, NM ...), or empty'}),
    'Key': obj(('key', 'agg'), about={**S, 'description': 'plain words for the short forms in the name'}, key=S, code=S, scopes=many(S), group=S, label=S, description=S, unit=S, agg={'type': 'string', 'enum': ['sum', 'mean', 'none'], 'description': 'how the provinces of a group combine'},
               weight={**S, 'description': 'the key a mean is weighted by'}, only={**S, 'description': 'provinces count only where this key is at least 1'}),
    'Job': obj(('mine',), run_id=S, name=S, author=S, mine=B, source_label=S, sweep_id=maybe(S), ensemble_id=maybe(S), seed=I, iters=I, iter=I, phase=maybe(S), state=S, pos=I, eta_start_s=maybe(N), eta_done_s=maybe(N),
               eta_quality={'type': 'string', 'enum': ['measured', 'estimated', 'unknown']}, attached=B, private=B, label=S),
    'Queue': obj(('running', 'waiting'), slots=I, paused=B, running=many(ref('Job')), waiting=many(ref('Job')), totals=obj(running=I, waiting=I, eta_all_done_s=maybe(N)), you=obj(running=I, waiting=I, next_start_s=maybe(N),
               allowance=maybe(obj(core_hours=N, used=N, left=N, state={'type': 'string', 'enum': ['free', 'others first', 'used up']})))),
    'Token': obj(('id', 'name', 'scopes'), id=S, name=S, scopes=many({'type': 'string', 'enum': ['read', 'run']}), created=S, expires=maybe(S), last_used=maybe(S), expired=B, token={**S, 'description': 'the secret text, only in the answer that creates it'}),
    'Query': obj(('run', 'scope', 'total', 'shown', 'items'), run=S, name=S, state=S, seeds=I, scope=S, keys=many(S), iter={'anyOf': [I, S]}, total=I, shown=I, cut={**S, 'description': 'what was left out and how to get it'},
                 totals={'type': 'object', 'description': 'sum, mean, median, min, max over all rows that passed the filters', 'additionalProperties': mapping(maybe(N))}, agg=mapping(S), iters=many(I), note=S, no_values={**many(S), 'description': 'keys without a value anywhere'},
                 items=many({'anyOf': [ROW, obj(('key', 'value'), key=S, value=maybe(N), band=many(maybe(N)), course=many(maybe(N)))]}), mock=MOCK),
    'Metric': obj(('run', 'metric', 'value'), run=S, metric=S, value={**maybe(N), 'description': 'median over the seeds'}, mean=maybe(N), spread={**maybe(N), 'description': 'standard deviation between the seeds'},
                  members=many(obj(('seed', 'value'), seed=maybe(I), value=maybe(N))), note=S, mock=MOCK),
    'Comparison': obj(('a', 'b', 'basis', 'n', 'differs'), a=S, b=S, scope=S, basis={'type': 'string', 'enum': ['paired', 'groups', 'baseline', 'none']}, n=I, note=S, differs=DIFFERS, counts=mapping(I), total=I, shown=I, cut=S,
                      items=many(obj(('key', 'signal'), key=S, **{k: v for k, v in VERDICT.items() if k != 'spread'})), agg=mapping(S),
                      keys=mapping(obj(('counts', 'items'), whole=obj((), **VERDICT), counts=mapping(I), total=I, shown=I, cut=S, caution=S, note=S, items=many(obj(('id',), id={'anyOf': [I, S]}, name=maybe(S), region=S, **VERDICT)))), mock=MOCK),
    'MetricComparison': obj(('a', 'b', 'metric', 'signal'), a=S, b=S, metric=S, **VERDICT, basis=S, n=I, members=mapping(many(ANY)), differs=DIFFERS, mock=MOCK),
    'Found': obj(('q',), q=S, groups=many(obj(id=S, label=S, knobs=I)), **{k: obj(('total', 'items'), total=I, note=S, items=many(x)) for k, x in (
        ('knobs', ref('Knob')), ('numbers', ref('Number')), ('keys', ref('Key')))}),
    'Check': obj(('id', 'label', 'status'), id=S, label=S, status={'type': 'string', 'enum': ['ok', 'warn', 'bad', 'na']}, value=maybe(N), expected=ANY, detail=ANY, members=mapping(I), group=S, unit=S, why=S, warn=ANY,
                 early={**B, 'description': 'true: the expected range belongs to a sim that has settled (about 350 iterations), this one is short and still moving, so the status says nothing yet'},
                 log={**many(S), 'description': 'values of the log behind this check'}, where=obj(('key', 'filter'), key=S, filter={**S, 'description': 'the provinces that count, as a filter of the web app'})),
}

HERE = {                                                            # what only the machine itself knows
    'SavePreview': obj(('files', 'numbers', 'conflicts', 'open', 'warnings', 'token', 'folder'), **CHANGED, token=S, folder=FOLDER, differs=obj(('total', 'files'), total={**I, 'description': 'files that differ from those of the run in other ways'}, files=many(S))),
    'Save': obj(('id', 'state', 'files', 'can_undo'), start={**B, 'description': 'a start state, not numbers'}, id=S, folder=S, run=maybe(S), name=maybe(S), state={'type': 'string', 'enum': ['saved', 'undone', 'writing', 'undoing', 'interrupted']}, numbers=I, created=S, files=many(obj(('path', 'numbers'), path=S, numbers=I)), can_undo=B),
    'Saved': obj(('id', 'folder', 'files', 'summary', 'next', 'simulate'), id=maybe(S), folder=FOLDER, files=many(FILE), numbers=I, summary=S, warnings=many(S), next={**many(S), 'description': 'what the game still needs'}, simulate={**ref('RunSpec'), 'description': 'the same run from the folder, to confirm the result'}),
}

# parameters used in several places: (schema, description)
P = {
    'ref': ({**S, 'required': True}, 'source id, for example remote:MEIOU-and-Taxes:v3.0-dev, commit:<40 hex digits>, pr:MEIOU-and-Taxes:12, or run:<id> = the files a run used'),
    'scope': ({'type': 'string', 'enum': ['world', 'province', 'country', 'area', 'region', 'superregion', 'continent', 'trade_node']}, 'what a row is'),
    'keys': (S, 'names, separated by commas'), 'ids': (S, 'rows, separated by commas'), 'iter': (I, 'a recorded iteration; default: the final state'),
    'land': (S, 'scope=owner: a run whose countries count instead, to compare a saved game within the same borders'),
    'agg': ({'type': 'string', 'enum': list(HOWS)}, 'overrides how provinces combine (default: the rule of the key; plain = unweighted mean; median and max = of the provinces with a value)'),
    'seeds': (I, '1: the values of every single seed as well'),
    'band': (I, '1: also the lowest and highest seed (from 8 seeds on: 10 % and 90 %)'), 'top': (I, 'number of rows shown'), 'limit': (I, 'number of entries'), 'offset': (I, 'entries to skip'),
    'q': (S, 'words to look for'), 'a': ({**S, 'required': True}, 'run A'), 'b': ({**S, 'required': True}, 'run B; differences are B - A'),
    'in': (S, 'only provinces of a place: France (any kind of place), region:Tibet, owner:FRA, area:..., several with ;'), 'full': (I, '1: everything'),
    'expr': ({**S, 'required': True}, 'a formula, for example mean("NM_FillLifeC") or sum("Class_Total", place="Tibet"); see /guide.md'),
}


def op(summary, returns=ANY, params=(), body=None, mime='application/json', status=200, local=False, **own):
    names = params.split() if isinstance(params, str) else list(params)
    return {'summary': summary, 'returns': returns, 'params': {n: own.get(n) or P[n] for n in names}, 'body': body, 'mime': mime, 'status': status, 'local': local}


OK = obj(('ok',), ok=B, warning=S)
FOLD = ({'type': 'string', 'enum': [*P['scope'][0]['enum'], 'owner', 'everything']}, 'what a row is. country: values of the countries themselves; owner: the provinces each country has at the start, combined; everything: all provinces combined')
SSE = 'text/event-stream'
OPS = {
    'GET /login': op('Whether a name alone is enough to enter (no login needed)', obj(open=B)),
    'POST /login': op('Log in with a personal code, or by name alone where that is open (browsers; scripts use tokens)', obj(name=S, admin=B), body=obj(('name',), name=S, code=S)),
    'POST /logout': op('End the session', OK),
    'GET /me': op('Who am I, and what does this server offer', obj(('name', 'admin', 'local'), name=S, admin=B, local=B, features=mapping(B), private_runs={**B, 'description': 'new runs are private unless they say something else'}, public_address={**S, 'description': 'on the machine itself: the address others use'}, token=ref('Token'))),
    'GET /tokens': op('One\'s own API tokens (not with a token)', many(ref('Token'))),
    'POST /tokens': op('Create an API token; its text is shown only in this answer (not with a token)', ref('Token'), body=obj(('name',), name=S, scopes=many({'type': 'string', 'enum': ['read', 'run']}), expires_days=maybe(I))),
    'DELETE /tokens/{id}': op('Revoke a token (not with a token)', OK),
    'GET /status': op('Engine, version, running and waiting jobs', obj(('engine', 'mock', 'version'), engine=S, mock=MOCK, version=S, product=S, ready=B, base_ref={**S, 'description': 'the source a new run starts from: the development branch of the settings'}, cores=I, paused=B, queue=many(ref('Job')), running=many(ref('Job')), git=B, eu4=B, disk=ANY, problems=many(S))),
    'GET /refs': op('All sources in short', many(obj(('ref', 'label'), ref=S, label=S, sha=maybe(S), date=maybe(S), author=maybe(S), subject=maybe(S), prepared=B))),
    'POST /refs/fetch': op('Same as /sources/refresh', OK, body=obj(repo=S)),
    'GET /sources': op('Branches, pull requests, tags and commits with a committed sim, newest first', obj(('items',), items=many(ref('Source')), stale=ANY, repos=many(ANY), folders=many(ANY)), 'q kind', kind=(S, 'only these kinds, separated by commas')),
    'POST /sources/resolve': op('Find the source for a branch, commit, tag, "#12" or a GitHub link', ref('Source'), body=obj(('input',), input=S, register={**B, 'description': 'false: a folder of this machine counts only when it is a source already (on the machine itself)'})),
    'POST /sources/refresh': op('Fetch from GitHub', OK, body=obj(repo=S)),
    'POST /sources/{id}/prepare': op('Fetch and read a source, needed before its knobs, keys and numbers can be read (a run does it by itself)', ref('Source'), 'wait', status=202, wait=(I, 'seconds (up to 60) to wait until "prepared" is true; an error says why it failed')),
    'GET /sources/{id}/events': op('Progress of preparing: events "progress" {phase, progress, error?}', S, mime=SSE),
    'GET /sources/{id}/diff': op('What differs from another source: files, numbers (from = the other one), script', obj(('files', 'literals', 'script_changes'), files=many(S), literals=many(obj(id=S, key=maybe(S), file=S, line=I, stmt=S, of=S, to={**maybe(N), 'description': 'null: only the other source has it'}, **{'def': S, 'from': {**maybe(N), 'description': 'null: new in this source'}})), script_changes=B, counts={**ANY, 'description': 'changed, new, gone: all numbers, also those a long list leaves out'}, total=I, cut=ANY),
                                 'against as', against=({**S, 'required': True}, 'the other source'), **{'as': (S, 'patch: a unified diff from the other source to this one, for git apply; without the files a sim writes')}),
    'GET /sources/{id}': op('One source', ref('Source')),
    'GET /knobs': op('All knobs with history (large; /search and /knob give parts)', obj(('groups', 'knobs'), groups=many(ANY), knobs=many(ref('Knob'))), 'ref'),
    'GET /knob': op('One knob with its history and the places in the script it changes', ref('Knob'), 'ref id', id=({**S, 'required': True}, 'knob id')),
    'GET /search': op('Knobs, keys and numbers of the script by words; without q: the groups of knobs', ref('Found'), 'ref q kinds group limit', kinds=(S, 'a list of knobs, keys, numbers (default: all)'), group=(S, 'only knobs of this group')),
    'GET /literals': op('Every number in the simulated script', obj(('total', 'items'), total=I, items=many(ref('Number'))), 'ref q file def limit offset id', id=(S, 'only the number with this id (several times for several)'), file=(S, 'part of a file name'), **{'def': (S, 'part of the name of an effect, trigger or event')}),
    'GET /source': op('Lines of a script file', obj(('lines', 'from', 'total'), lines=many(S), total=I, **{'from': I}), 'ref file from to', file=({**S, 'required': True}, 'file below src/'), **{'from': (I, 'first line')}, to=(I, 'last line')),
    'GET /keys': op('All keys (variables) of a version; large, /search finds single ones', many(ref('Key')), 'ref'),
    'GET /code': op('The code of a version as data: keys with their meaning, functions, classes, systems, who calls, writes and reads what, the calendar, the cost (some megabytes; the first time takes about ten seconds)',
                    {'type': 'object', 'required': ['systems', 'classes', 'files', 'items', 'keys', 'calls', 'touch'], 'additionalProperties': ANY}, 'ref'),
    'GET /code/about': op('A key or a function of the script in a few lines: meaning, scope, who writes, reads and calls it, its formulas', {'type': 'object', 'required': ['kind', 'name', 'text'], 'additionalProperties': ANY}, 'ref name', name=({**S, 'required': True}, 'name of a key, effect, trigger, event or decision')),
    'GET /code/diff': op('What a version does differently from another one: functions in words before and after, new and removed functions and keys. If the other one has gone on since both were one, the common commit is compared (base); since=tip compares them as they are. Changed numbers alone: /sources/{id}/diff',
                         {'type': 'object', 'required': ['changed', 'new', 'gone', 'keys'], 'additionalProperties': ANY}, 'ref against since', against=({**S, 'required': True}, 'source to compare with'), since=(S, 'tip: also what the other one got since both were one')),
    'GET /code/explain': op('One effect, trigger, event or decision told in sentences and formulas, with its script', {'type': 'object', 'required': ['item', 'args', 'calls', 'sections', 'file', 'script'], 'additionalProperties': ANY}, 'ref name kind args',
                            name=({**S, 'required': True}, 'name of the effect, trigger, event or decision'), kind=(S, 'effect, trigger, event or decision, when two have the same name'), args=(S, 'arguments of a call: name=value,name=value (default: those of its first call)')),
    'GET /patches': op('Fixes that can be applied', many(obj(('id', 'title', 'default'), id=S, title=S, description=S, default=B, available=B)), 'ref'),
    'GET /static': op('Provinces, countries and groups of the map (some megabytes)', ANY, 'ref'),
    'GET /map/{name}': op('Map images', S, 'ref', mime='image/*'),
    'GET /runs': op('Runs, newest first', many(ref('Run')), 'q mine pinned limit offset', mine=(I, '1: only one\'s own'), pinned=(I, '1: only pinned ones')),
    'POST /runs': op('Queue a simulation. The same run is never calculated twice', ref('Run'), body=ref('RunSpec')),
    'GET /runs/{id}': op('State and summary of a run', ref('Run'), 'wait', wait=(I, 'seconds (up to 60) to wait for its end; answers at once when it has ended')),
    'PATCH /runs/{id}': op('Rename, annotate, pin, show or hide', ref('Run'), body=obj(name=S, notes=S, pinned=B, tags=many(S), visibility=WHO)),
    'DELETE /runs/{id}': op('Delete one\'s own run', OK),
    'POST /runs/{id}/cancel': op('Stop a waiting or running run', ref('Run')),
    'POST /runs/{id}/move': op('Another place among one\'s own waiting runs', ref('Queue'), body=obj(('to',), to={'anyOf': [I, S], 'description': '"first", "last" or a position'})),
    'GET /runs/{id}/events': op('Live progress: events "state", "progress", "log"', S, mime=SSE),
    'GET /runs/{id}/index': op('What a run holds: iterations and all key names (large)', ANY),
    'GET /runs/{id}/query': op('Values with names: filtered, sorted, cut to `top` rows, with totals of all rows', ref('Query'), 'scope keys in ids where sort top iter points agg band q',
                               keys=(S, 'up to 20 names, separated by commas; world: empty = all'), where=(S, 'conditions like Class_Total>100,NM_Total>0'), sort=(S, 'a key, -key (largest first, the default), or name'),
                               points=(I, 'adds the course over time with this many iterations (2 to 100) as `course`'), q=(S, 'scope=world: words in the names')),
    'GET /runs/{id}/metric': op('One number from a formula, for every seed', ref('Metric'), 'expr'),
    'GET /runs/{id}/series': op('Recorded values over all iterations', obj(('iters', 'series'), iters=many(I), series=many(obj(key=S, id=ANY, values=many(maybe(N)), low=many(maybe(N)), high=many(maybe(N)), seeds={**many(many(maybe(N))), 'description': 'the values of each seed'})), agg=mapping(S), seeds=many(maybe(I)), mock=MOCK), 'scope ids keys agg band seeds', scope=FOLD),
    'GET /runs/{id}/table': op('Binary columns for programs: u32 rows, u32 columns, i32 row ids, float32 columns, little endian; X-Keys. With seeds=1 one block of columns per seed (X-Seeds) instead of medians', S, 'scope keys iter agg band seeds names land', scope=FOLD, names=(I, '1: the ids of the rows as a JSON list behind the numbers, X-Names bytes long'), mime='application/octet-stream'),
    'GET /runs/{id}/graphs': op('MEIOU\'s own sim graphs', ANY, 'full'),
    'GET /runs/{id}/graphs/{gid}': op('The lines of one graph', obj(('id', 'x', 'series'), id=S, title=S, unit=S, scale=S, format=S, what=S, look=S, x=many(I), series=many(ANY), mock=MOCK), 'band'),
    'GET /runs/{id}/checks': op('Sanity checks', many(ref('Check'))),
    'GET /runs/{id}/export/csv': op('Table as CSV; world: all iterations', S, 'scope keys iter agg', scope=FOLD, mime='text/csv'),
    'GET /runs/{id}/export/patch': op('The changed numbers as a patch for git apply, constants.txt included', S, mime='text/x-patch'),
    'GET /runs/{id}/export/files': op('The script files with the changed numbers in them, as zip', S, mime='application/zip'),
    'POST /changes': op('What a run or an unfinished run description changes in the script files', ref('Changes'), body=CHANGES),
    'POST /changes/patch': op('The same as a patch for git apply', S, body=CHANGES, mime='text/x-patch'),
    'POST /changes/files': op('The same as a zip of the changed files', S, body=CHANGES, mime='application/zip'),
    'GET /runs/{id}/export/popinit': op('MEIOU\'s start state files 00-POP_Init-*.txt as zip', S, mime='application/zip'),
    'GET /ensembles/{id}': op('An ensemble and its single runs', obj(('id', 'ensemble', 'runs'), id=S, ensemble=ref('Run'), runs=many(ref('Run')))),
    'GET /history/metrics': op('What can be compared with real history, and how it is read from a run', obj(('items',), items=many(ANY))),
    'GET /history/sources': op('The works behind the observations', obj(('items',), items=many(ANY))),
    'GET /history/places': op('The places of the collection on the map of a version: names people know, and their provinces', obj(('items',), items=many(obj(('id', 'label', 'provinces'), id=S, label=S, names=many(S), kind=S, provinces=many(I)))), 'ref'),
    'GET /history/observations': op('Observations: one statement of one source about one place and time', obj(('items', 'total'), items=many(ANY), total=I, shown=I, cut=S), 'metric place from to confidence limit offset',
                                    metric=(S, 'id of a metric'), place=(S, 'id of a place'), to=(I, 'last year'), confidence=(S, 'A (best) to D, several like AB'), **{'from': (I, 'first year')}),
    'GET /runs/{id}/history': op('A run against real history around 1356: a verdict (inside, near, low, high, not_comparable) per observation, a summary per metric and part of the world. No total score: read the coverage',
                                 {'type': 'object', 'properties': {'rows': many(ANY), 'places': many(ANY), 'summary': many(ANY), 'total': I, 'shown': I, 'cut': S, 'mock': MOCK}, 'additionalProperties': False}, 'metric scope by compared limit',
                                 metric=(S, 'only this metric'), scope=(S, 'only this part of the world (china, italy-balkans ...: `region` in the answer) or kind of place (group, province, country)'), by=(S, 'place: the joint finding of all sources per place, strongest deviations first'),
                                 compared=(I, '1: leave out what cannot be compared'), limit=(I, 'only so many, the strongest deviations first')),
    'GET /history/climate': op('Climate scenarios for `climate` in a run (Little Ice Age and others)', obj(('items',), items=many(ANY)), 'ref', ref=(S, 'leave out scenarios that this source cannot use')),
    'GET /saves': op('Saved games of this machine that were played with MEIOU, the newest first, and those opened before', ANY, local=True),
    'POST /saves': op('Opens a saved game as a run with the values at its date (only {path} of the list, or {newest}): GET /runs/{id}?wait= says when it is ready', ref('Run'),
                      body=obj((), path=S, newest={'type': 'string', 'enum': ['auto', 'any']}), local=True),
    'POST /saves/upload': op('The same with a file as the body (application/octet-stream)', ref('Run'), name={**S, 'description': 'its file name'}, time={**I, 'description': 'when it was written (seconds)'}, local=True),
    'GET /runs/{id}/politics': op('Of a saved game: owner, culture and religion of every province, and [province, day, value] of every change before. day is 14540111, 0 = from the start, null = not known', ANY),
    'GET /ingame': op('Sims that people ran in the game itself and committed, the newest first', obj(('items',), items=many(obj(('sha', 'date', 'author', 'subject', 'run'), sha=S, date=S, author=S, subject=S, run={**S, 'description': 'its run id, once it was opened'}, state={**maybe(S), 'description': 'null: nobody has opened it yet'})))),
    'POST /ingame': op('Opens such a sim as a run (only its end state): GET /runs/{id}?wait= says when it is ready. Not computed, so it costs nothing', ref('Run'), body=obj(('sha',), sha=S)),
    'GET /seeds': op('The standard seeds, and those of sims that MEIOU committed', obj(standard=many(I), presets=many(ANY), about=ANY)),
    'GET /baseline': op('The ensemble that measures plain dice noise', obj(('baseline',), baseline=maybe(ref('Run')))),
    'POST /baseline': op('Choose it (admin)', obj(('baseline',), baseline=maybe(ref('Run'))), body=obj(('id',), id=maybe(S))),
    'GET /compare/query': op('B against A: the whole, how many rows differ how surely, and the largest differences', ref('Comparison'), 'a b scope keys in top hide iter agg', hide=({'type': 'string', 'enum': ['noise', 'none']}, 'noise (default): leaves out what dice explain')),
    'GET /compare/metric': op('One number from a formula on both sides', ref('MetricComparison'), 'a b expr'),
    'GET /compare': op('Binary like /table with the blocks named in X-Blocks', S, 'a b scope keys iter agg', scope=FOLD, mime='application/octet-stream'),
    'GET /compare/world': op('All world values of both sides', obj(('basis', 'n', 'items'), basis=S, n=I, items=many(obj(key=S, a=maybe(N), b=maybe(N), diff=maybe(N), rel=maybe(N), spread=maybe(N), signal=SIGNAL)), mock=MOCK), 'a b scope keys iter'),
    'GET /compare/movers': op('Rows of one key that differ most', ANY, 'a b scope keys iter agg limit hide', hide=(S, 'noise: leaves out what dice explain')),
    'POST /sweeps': op('One run (or ensemble) per value of a knob', obj(('id', 'runs'), id=S, sweep_id=S, runs=many(ref('Run'))), body=obj(('base', 'knob', 'values'), base=ref('RunSpec'), knob={**S, 'description': 'knob or number id'}, values=many(N), op={'type': 'string', 'enum': ['set', 'scale']})),
    'GET /sweeps/{id}': op('A sweep and its runs', obj(('id', 'knob', 'values', 'runs'), id=S, sweep_id=S, knob=S, values=many(N), base=ANY, runs=many(ref('Run')))),
    'GET /queue': op('Running and waiting jobs with estimates', ref('Queue')),
    'GET /queue/events': op('The queue as a stream', S, mime=SSE),
    'GET /queue/estimate': op('When runs queued now would start and end', obj(eta_start_s=maybe(N), eta_done_s=maybe(N), eta_quality=S), 'iters runs', iters=(I, 'iterations'), runs=(I, 'number of runs')),
    'POST /queue/estimate': op('The same', obj(eta_start_s=maybe(N), eta_done_s=maybe(N), eta_quality=S), body=obj(iters=I, runs=I)),
    'POST /queue/order': op('Order of one\'s own waiting runs', ref('Queue'), body=obj(('run_ids',), run_ids=many(S))),
    'POST /queue/pause': op('Hold the queue (admin)', ref('Queue'), body=obj(('paused',), paused=B)),
    'GET /openapi.json': op('This description', ANY),
    'GET /guide.md': op('How to use all this, written for language models', S, mime='text/markdown'),
    'GET /apply': op('What was saved into folders of this machine before', obj(('saves',), saves=many(ref('Save'))), local=True),
    'POST /apply/preview': op('What saving numbers into the folder or checkout they came from would change. Only for your own runs and drafts of a folder or branch of this machine; everything from GitHub is refused (403 not_local): use /changes. Writes nothing', ref('SavePreview'),
                              body={**CHANGES, 'properties': {**CHANGES['properties'], 'folder': {**S, 'description': 'not needed; another folder than the own one is refused'}}}, local=True),
    'POST /apply': op('Write it: all files or none, with a backup. Refused when a file changed since the preview, or a conflict is open (not with a token)', ref('Saved'), body=obj(('token',), token={**S, 'description': 'from the preview'}, choices=CHOICES), local=True),
    'POST /apply/start': op('{run}: which files of the MEIOU folder of this run its start state would replace, and what to know before; writes nothing. {token}: write them, with a backup. Only for your own runs of a folder or branch of this machine (not with a token)', ANY,
                            body=obj((), run=S, token={**S, 'description': 'from the look at it'}), local=True),
    'POST /apply/undo': op('Take a save back, if nobody changed its files since (not with a token)', ref('Save'), body=obj(('id',), id=S), local=True),
    'GET /folders': op('Registered folders', many(ANY), local=True), 'POST /folders': op('Register a folder with the mod', ref('Source'), body=obj(('path',), path=S, label=S), local=True),
    'POST /folders/detect': op('Look for checkouts of the mod', ANY, local=True), 'DELETE /folders/{id}': op('Forget a folder', OK, local=True),
    'GET /repos': op('Registered git checkouts', many(ANY), local=True), 'POST /repos': op('Register a git checkout', ANY, body=obj(('path',), path=S, label=S), local=True), 'DELETE /repos/{id}': op('Forget a checkout', OK, local=True),
    'GET /fs/list': op('Folders below a folder', ANY, 'path', path=(S, 'folder'), local=True), 'GET /setup': op('Where EU4 and git are', ANY, local=True),
    'POST /setup': op('Correct it', ANY, body=obj(eu4=S, owner=S, private_runs={**B, 'description': 'default for new runs of the owner'}, seen={**B, 'description': 'the folders found on this machine were looked at'}), local=True), 'GET /disk': op('Space used', ANY, local=True),
}


def document(routes, local):
    paths = {}
    for r in routes:
        path = re.sub(r'\{(\w+):\w+\}', r'{\1}', r.path.removeprefix('/api'))
        for method in sorted(r.methods - {'HEAD'}):
            o = OPS.get(f'{method} {path}')
            if not o or o['local'] and not local:
                continue
            params = [{'name': n, 'in': 'path', 'required': True, 'schema': S} for n in re.findall(r'\{(\w+)\}', path)]
            for n, (schema, text) in o['params'].items():
                must = schema.get('required') is True
                params.append({'name': n, 'in': 'query', **({'required': True} if must else {}), 'schema': {k: v for k, v in schema.items() if not (must and k == 'required')}, 'description': text})
            if method == 'GET' and o['mime'] == 'application/json':
                params.append({'name': 'fields', 'in': 'query', 'schema': S, 'description': 'only these fields, separated by commas'})
            entry = {'summary': o['summary'], **({'parameters': params} if params else {}), 'responses': {
                str(o['status']): {'description': 'OK', 'content': {o['mime']: {'schema': o['returns']}}}, 'default': {'description': 'Error', 'content': {'application/json': {'schema': ref('Error')}}}}}
            if o['body']:
                entry['requestBody'] = {'required': True, 'content': {'application/json': {'schema': o['body']}}}
            entry['security'] = [{'token': [s]} for s in ('read', 'run') if token_may([s], method, path)][:1] or [{'session': []}]
            paths.setdefault('/api' + path, {})[method.lower()] = entry
    shown = {**SCHEMAS, **HERE} if local else {**SCHEMAS, 'Source': {**SCHEMAS['Source'], 'properties': {**SCHEMAS['Source']['properties'], 'kind': {'type': 'string', 'enum': ['remote_branch', 'commit', 'pr', 'tag', 'published']}}}}
    return {'openapi': '3.1.0', 'info': {'title': 'SimMEIOU 2000', 'version': __version__, 'description': 'Start: GET /api/guide.md. Numbers marked "mock": true are made up.'},
            'paths': paths, 'components': {'schemas': shown, 'securitySchemes': {
                'token': {'type': 'http', 'scheme': 'bearer', 'description': 'A personal API token. The scope "run" includes "read".'}, 'session': {'type': 'apiKey', 'in': 'cookie', 'name': 'simlab'}}}}


def token_may(scopes, method, path):
    try:
        allowed(scopes, method, path)
        return True
    except Fail:
        return False


def guide(local):
    """guide.md without the parts that are only for the other listener"""
    text = (Path(__file__).parent / 'guide.md').read_text(encoding='utf-8')
    gone = 'public' if local else 'here'
    text = re.sub(rf'<!-- {gone} -->.*?<!-- /{gone} -->\n?', '', text, flags=re.S)
    return re.sub(r'<!-- /?(here|public) -->\n?', '', text)
