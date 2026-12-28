"""What each command gives with --json, as JSON schema: `simmeiou schema COMMAND`. tests/test_cli.py checks real output against it."""
from .. import openapi
from ..openapi import ANY, B, I, MOCK, N, S, SIGNAL, STATE, many, mapping, maybe, obj, ref

SCHEMAS = {**openapi.SCHEMAS, **openapi.HERE}

CUT = {**S, 'description': 'what was left out and how to get it'}


def rows(item, need=('items',), **more):
    return obj(need, items=many(item), shown=I, total=I, cut=CUT, note=S, mock=MOCK, **more)


RUN = obj(('id', 'state', 'mock'), id=S, name=S, state=STATE, phase=S, iter=I, iters=I, seeds=many(I), seconds=N, error=S, mock=MOCK, engine=S, cached=B, members=mapping(I), summary=mapping(N),
          source=obj(id=S, label=S), sha=S, overrides=many(ANY), patches=many(S), author=S, created=S, ensemble=B, climate=S, moved=B, visibility={**S, 'description': 'private: only for its author and whoever runs the server'})
POINT = obj(('values', 'metric', 'run'), values=mapping(N), metric=N, spread=maybe(N), plus_minus={**maybe(N), 'description': 'how far the mean may be off by dice (90 %)'}, run=S)
FILES = obj(('file', 'bytes'), file=S, bytes=I, mock=MOCK)
KNOBS = {'knobs': SCHEMAS['Found']['properties']['knobs'], 'groups': SCHEMAS['Found']['properties']['groups']}
OF = {
    'setup': obj(('mode', 'engine', 'mock', 'problems'), mode={'type': 'string', 'enum': ['direct', 'server']}, where=S, version=S, user=S, mock=MOCK, data=S, engine=S, git=B, eu4=B, problems=many(S)),
    'sources resolve': ref('Source'), 'sources prepare': ref('Source'), 'sources list': rows(ANY), 'sources refresh': obj(('ok',), ok=B, warning=S),
    'sources diff': rows(obj(('id',), id=S, key=maybe(S), file=S, line=I, stmt=S, of=S, to=maybe(N), **{'def': S, 'from': maybe(N)}), a=S, b=S, numbers_by_file=mapping(I), script_changes={**B, 'description': 'more than numbers changed'}, files=many(S), files_total=I),
    'knobs list': obj(('q', 'knobs'), q=S, **KNOBS), 'knobs show': ref('Knob'), 'literals search': obj(('total', 'items'), total=I, items=many(ref('Number'))), 'keys search': rows(ref('Key')),
    'code': {'type': 'object', 'description': 'a key: label, text, class, scope, written_by, named_in_a_call_by (who hands its name to a shared function that writes it), read_by; a function: text, file, line, called_by, calls, writes, reads, arguments, told (its formulas as lines), cost'},
    'patches': rows(obj(('id',), id=S, title=S, description=S, default=B, available=B)), 'run': RUN,
    'status': {'anyOf': [RUN, obj(('engine', 'mock', 'running', 'waiting'), engine=S, mock=MOCK, paused=B, slots=I, running=I, waiting=I, eta_all_done_s=maybe(N), you=ANY)]},
    'show': {**RUN, 'properties': {**RUN['properties'], 'notes': S, 'tags': many(S), 'started': S, 'finished': S, 'record': ANY, 'finalise': B, 'rulers': I, 'runs': many(obj(('id', 'seed', 'state'), id=S, seed=I, state=STATE))}},
    'saves': {'type': 'object', 'description': 'items (name, install, date, country, time, run), or with --open: run, name, save, next'},
    'runs': rows(ANY), 'query': {'anyOf': [ref('Query'), ref('Metric')]}, 'compare': {'anyOf': [ref('Comparison'), ref('MetricComparison')]},
    'checks': rows(obj(('id', 'label', 'status'), id=S, label=S, status=S, value=maybe(N), expected=ANY, unit=maybe(S), why=maybe(S), early=ANY), counts=mapping(I)),
    'graphs': {'anyOf': [rows(obj(('id', 'title'), id=S, title=S, unit=maybe(S), what=maybe(S))), obj(('id', 'x', 'series'), id=S, title=S, unit=maybe(S), what=maybe(S), look=maybe(S), x=many(I), series=many(obj(name=S, values=many(maybe(N)))), mock=MOCK, cut=CUT)]},
    'history': {'anyOf': [rows(ANY, summary=many(ANY)), obj(('places',), places=many(ANY), total=I, shown=I, cut=CUT, mock=MOCK)]}, 'sweep': obj(('sweep', 'knob', 'items'), note=S, sweep=S, knob=S, metric=S, mock=MOCK, items=many(obj(('value', 'run'), value=N, run=S, state=STATE, metric=maybe(N), spread=maybe(N)))),
    'optimize': obj(('metric', 'goal', 'best', 'start', 'stopped', 'evaluations', 'notes', 'mock'), metric=S, source=S, seeds=many(I), budget=I, used=I, mock=MOCK,
                    knobs=many(obj(('id', 'lo', 'hi', 'start'), id=S, lo=N, hi=N, start=N, step=maybe(N), log=B)), goal=obj(('kind',), kind={'type': 'string', 'enum': ['want', 'max', 'min']}, value=N),
                    best=POINT, start=POINT, better_than_start=maybe(obj(('diff', 'signal'), diff=N, signal=SIGNAL)), reached={**B, 'description': 'the wanted number is met within the noise or the step of the knob'}, off_by=N,
                    with_other_dice=obj(('mean', 'run'), mean=N, spread=maybe(N), holds=B, run=S), stopped={**S, 'description': 'why the search ended'}, evaluations=many(POINT), notes={**many(S), 'description': 'what speaks against the result'}),
    'apply': {'anyOf': [openapi.OPS['GET /apply']['returns'], obj(('undone',), undone=ref('Save')), {**SCHEMAS['Saved'], 'properties': {**SCHEMAS['Saved']['properties'], 'differs': ANY}},
                        {**SCHEMAS['SavePreview'], 'required': ['files', 'conflicts', 'open', 'folder'], 'properties': {k: v for k, v in SCHEMAS['SavePreview']['properties'].items() if k != 'token'}}]},
    'export': FILES, 'queue': obj(('running', 'waiting', 'totals'), slots=I, paused=B, running=many(ANY), waiting=many(ANY), totals=ANY, you=ANY, cut=CUT), 'cancel': rows(RUN), 'delete': obj(('deleted',), deleted=many(S)),
    'tokens create': ref('Token'), 'tokens list': rows(ref('Token')), 'tokens revoke': obj(('revoked',), revoked=S, name=S),
}
ERROR = obj(('error', 'status'), error=S, hint=S, status={**I, 'description': 'HTTP status; 0 = no server answered'}, code=S)


def of(command):
    """schema of one command, complete in itself; without a command: the list of them"""
    if command not in OF:
        return {'commands': sorted(OF), 'note': 'simmeiou schema COMMAND gives the schema of its --json output. Every command may instead give an error object (exit code not 0)', 'error': ERROR}
    used, todo = {}, [OF[command]]
    while todo:                                                 # the named parts it refers to, and what those refer to
        x = todo.pop()
        if isinstance(x, dict):
            name = str(x.get('$ref', '')).rsplit('/', 1)[-1]
            if name and name not in used:
                used[name] = SCHEMAS[name]
                todo.append(SCHEMAS[name])
            todo += x.values()
        elif isinstance(x, list):
            todo += x
    return {'command': command, 'schema': OF[command], **({'components': {'schemas': used}} if used else {})}
