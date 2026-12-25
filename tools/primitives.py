#!/usr/bin/env python3
"""Inventory of every engine primitive the start simulation really uses (docs/recon/primitives.json).

usage: primitives.py --src DIR [--out FILE] [--exe FILE]     DIR = MEIOUandTaxes1/src
Walks the fully expanded statement tree from the entry events, following country_event / province_event, and tracks the
scope kind (C country, P province) so wrong-scope uses show up. Counts are static occurrences in the expanded script
("compiled"), `sites` = distinct source lines. Events queued with days > 0 are listed but not followed: the sim runs paused.
"""
import argparse, collections, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from expand import Library, St, parse, is_unresolved, text

ENTRY = ('POP_StartUp.021 distance_calc.1 POP_Rugged.001 POP_Setup.001 POP_StartUp.001 POP_StartUp.002 POP_StartUp.003 '
         'POP_StartUp.004 POP_StartUp.005 POP_DG.001 POP_StartUp.006 POP_StartUp.007 POP_StartUp.008').split()
LOOP = 'POP_StartUp.007'

# --- classification: name -> (state touched / needed, ignorable for the sim's numbers?, note)
V, FL, MO, DI = 'variables', 'flags', 'modifiers', 'display'
E = {
 'set_variable': (V, 0, ''), 'change_variable': (V, 0, ''), 'subtract_variable': (V, 0, ''), 'multiply_variable': (V, 0, ''),
 'divide_variable': (V, 0, ''), 'sqrt_variable': (V, 0, 'approximate Newton iteration, see A-semantics 3.4'),
 'export_to_variable': ('variables + engine value', 0, 'see exports'),
 'set_province_flag': (FL, 0, ''), 'clr_province_flag': (FL, 0, ''), 'set_country_flag': (FL, 0, ''), 'clr_country_flag': (FL, 0, ''),
 'set_global_flag': (FL, 0, ''), 'clr_global_flag': (FL, 0, ''),
 'save_event_target_as': ('event targets', 0, 'kept for the event chain'), 'save_global_event_target_as': ('event targets', 0, ''),
 'add_province_modifier': (MO, 0, 'feeds modifier: exports and has_province_modifier; saved to POP_Init'),
 'add_permanent_province_modifier': (MO, 0, 'as add_province_modifier'), 'remove_province_modifier': (MO, 0, ''),
 'add_country_modifier': (MO, 0, 'feeds modifier: exports and has_country_modifier'), 'remove_country_modifier': (MO, 0, ''),
 'log': (DI, 1, 'formats text only'), 'custom_tooltip': (DI, 1, ''), 'highlight': (DI, 1, 'option field'), 'goto': (DI, 1, 'option field'),
 'set_saved_name': (DI, 1, 'text only'), 'clear_saved_name': (DI, 1, 'text only'), 'override_country_name': (DI, 1, ''),
 'add_treasury': ('country treasury', 0, 'read only by the AI tax rule "treasury = 7500" (AI_Tax.003): matters for very rich countries (YUA)'), 'add_years_of_income': ('country treasury', 0, 'as add_treasury'),
 'add_yearly_sailors': ('sailors', 1, ''), 'add_manpower': ('country manpower pool', 0, 'exported (manpower, max_manpower)'),
 'infantry': ('units', 0, 'unit counts are read back (army_size, num_of_*)'), 'cavalry': ('units', 0, ''), 'galley': ('units', 0, ''),
 'light_ship': ('units', 0, ''), 'heavy_ship': ('units', 0, ''), 'transport': ('units', 0, ''),
 'add_local_autonomy': ('province local autonomy', 0, 'exported (local_autonomy, average_autonomy)'),
 'set_local_autonomy': ('province local autonomy', 0, ''),
 'add_base_tax': ('province development', 0, 'exported'), 'add_base_production': ('province development', 0, 'exported'),
 'add_base_manpower': ('province development', 0, 'exported'),
 'add_devastation': ('province devastation', 0, 'read by trigger_switch devastation'), 'add_corruption': ('country corruption', 0, 'exported'),
 'add_legitimacy': ('country stats', 0, 'legitimacy scales static modifiers'), 'add_horde_unity': ('country stats', 0, 'scales static modifiers'),
 'add_stability': ('country stats', 0, 'exported'), 'add_prestige': ('country stats', 0, 'exported (DG only)'),
 'add_war_exhaustion': ('country stats', 0, 'exported'), 'add_meritocracy': ('country stats', 0, ''), 'define_ruler': ('ruler', 0, 'ADM/DIP/MIL exported'),
 'set_capital': ('capital', 0, 'YUA only'), 'cede_province': ('province owner', 0, 'YUA swallows the Chinese tags before the sim'),
 'add_building': ('buildings', 0, 'has_building; building modifiers'), 'remove_building': ('buildings', 0, ''),
 'add_institution_embracement': ('institutions', 0, 'has_institution / <institution> = N triggers'),
 'add_faction_influence': ('factions', 0, 'read back by faction_influence ladders'), 'add_government_reform': ('government', 0, 'has_reform, reform modifiers'),
 'add_trade_modifier': ('trade node modifiers', 0, 'could move province_trade_power (exported): UNVERIFIED'),
 'change_trade_goods': ('province trade good', 0, 'trade_goods trigger'), 'add_cardinal': ('papacy', 0, 'has_cardinal, num_of_cardinals (DG init only)'),
 'add_papal_influence': ('papacy', 1, ''), 'remove_opinion': ('opinion', 0, 'opinion exports; YUA'), 'remove_historical_rival': ('relations', 1, ''),
 'country_event': ('event call', 0, 'inline, see 4.3'), 'province_event': ('event call', 0, 'inline'),
}
CONTROL = {'if': 1, 'else_if': 1, 'else': 1, 'while': 1, 'random_list': 1, 'random': 1, 'trigger_switch': 1, 'hidden_effect': 1,
           'limit': 1, 'AND': 1, 'OR': 1, 'NOT': 1, 'custom_trigger_tooltip': 1, 'calc_true_if': 1}
T_VAR = {'check_variable': V, 'is_variable_equal': V, 'has_province_flag': FL, 'has_country_flag': FL, 'has_global_flag': FL, 'had_global_flag': FL,
         'has_province_modifier': MO, 'has_country_modifier': MO, 'has_ruler_modifier': MO, 'has_local_modifier_value': MO, 'always': 'none', 'tooltip': DI}
STATIC = set('province_id area region superregion continent province_group has_terrain is_wasteland is_sea is_island has_port tag '
             'is_capital trade_goods same_trade_node_as province_group'.split())
SCOPES1 = dict(ROOT='R', FROM='F', PREV='V', THIS='=', owner='C', controller='C', emperor='C', overlord='C', capital_scope='P', sea_zone='P')


class Inv:
    def __init__(s, src):
        s.L = Library.from_dir(src); s.src = src
        s.geo = {}
        for k in ('area', 'region', 'superregion', 'continent', 'provincegroup'):
            for st in parse(open(f'{src}/map/{k}.txt', encoding='latin-1').read(), k):
                if isinstance(st, St): s.geo.setdefault(st.key, k)
        s.tags = set()
        for f in os.listdir(src + '/common/country_tags'):
            s.tags |= {x.key for x in parse(open(f'{src}/common/country_tags/{f}', encoding='latin-1').read(), f) if isinstance(x, St)}
        s.P = {}; s.events = collections.OrderedDict(); s.queued = []; s.exports = {}; s.wrong = {}; s.unres = {}; s.pops = collections.Counter(); s.dbl = []

    # a primitive record
    def rec(s, cls, name, st, ev, cur, operand):
        r = s.P.setdefault((cls, name), dict(count=0, sites=set(), kinds=collections.Counter(), scope=collections.Counter(), ev=set(), samples=[]))
        r['count'] += 1; r['kinds'][operand] += 1; r['scope'][cur] += 1; r['ev'].add(ev)
        k = f'{st.file}:{st.line}'
        if k not in r['sites']:
            r['sites'].add(k)
            if len(r['samples']) < 2: r['samples'].append(dict(at=k, owner=st.owner, stmt=str(st)[:160]))

    @staticmethod
    def opk(v):
        if isinstance(v, list): return 'block'
        if re.fullmatch(r'-?\d+(\.\d+)?', v): return 'number'
        if v in ('yes', 'no'): return v
        if v.startswith('event_target:'): return 'event_target'
        if v in ('ROOT', 'PREV', 'FROM', 'THIS', 'owner', 'OWNER', 'capital', 'emperor', 'controller', 'overlord'): return v
        return 'name'

    def var_kind(s, st):
        w = st.getall('which'); v = st.get('value')
        if len(w) + (v is not None) != (1 if st.key == 'sqrt_variable' else 2): s.dbl.append(f'{st} {st.file}:{st.line}')
        if v is not None: return 'value=' + ('number' if s.opk(v) == 'number' else v)
        if len(w) < 2: return 'which'
        k = s.opk(w[1]); return 'which=' + ('variable' if k == 'name' else k)

    def newscope(s, k, cur, prev, root, frm):
        """-> new scope kind or None if k is not a scope changer"""
        if k in s.tags: return 'C'
        if k.isdigit(): return 'P'
        if k.startswith('event_target:'): return '?'
        if k in s.geo or k in ('area', 'region'): return 'P'
        if k in SCOPES1:
            x = SCOPES1[k]; return {'R': root, 'F': frm, 'V': prev[-1] if prev else cur, '=': cur}.get(x, x)
        m = re.match(r'(every|random|any|all)_(.*)', k)
        if m:
            t = m[2]
            return 'C' if re.search(r'country|ally|elector|countries', t) else 'P'

    def walk(s, body, ctx, cur, prev, root, frm, ev):
        for st in body:
            if isinstance(st, str): s.unres.setdefault('bare token ' + st, ev); continue
            k = st.key; a = (cur, prev, root, frm, ev); r = lambda c, n, op: s.rec(c, n, st, ev, cur, op)
            if is_unresolved(st): s.unres.setdefault(k, f'{st.file}:{st.line} {ev}'); continue
            if k in ('set_variable', 'change_variable', 'subtract_variable', 'multiply_variable', 'divide_variable', 'sqrt_variable', 'check_variable', 'is_variable_equal'):
                r('effect' if ctx == 'E' else 'trigger', k, s.var_kind(st)); continue
            if ctx == 'E':
                if k in ('country_event', 'province_event'):
                    i, d = st.get('id'), st.get('days'); r('effect', k, 'days' if d else 'inline')
                    if (k == 'country_event') != (cur == 'C') and cur != '?': s.wrong.setdefault(f'{k} in {cur}', f'{st} {st.file}:{st.line}')
                    if d: s.queued.append(dict(id=i, days=d, at=f'{st.file}:{st.line}', from_event=ev))
                    else: s.visit(i, ev, 'C' if k[0] == 'c' else 'P', root)
                    continue
                if k == 'random_list':
                    dyn = any(isinstance(y, St) and y.key in ('modifier', 'trigger') for x in st.val for y in x.val)
                    r('control', k, 'weights+modifiers' if dyn else 'static weights: ' + '/'.join(x.key for x in st.val))
                    for x in st.val:
                        for y in x.val:
                            if isinstance(y, St) and y.key in ('modifier', 'trigger'): s.walk([z for z in y.val if z.key != 'factor'], 'T', *a)
                        s.walk([y for y in x.val if not (isinstance(y, St) and y.key in ('modifier', 'trigger'))], 'E', *a)
                    continue
                if k == 'random':
                    r('control', k, 'chance=' + st.get('chance')); s.walk([x for x in st.val if x.key != 'chance'], 'E', *a); continue
                if k == 'trigger_switch':
                    on = st.get('on_trigger'); r('control', k, on); s.rec('trigger', on, st, ev, cur, 'switch')
                    for x in st.val:
                        if x.key != 'on_trigger': s.walk(x.val, 'E', *a)
                    continue
                if k == 'limit': s.walk(st.val, 'T', *a); continue
                if k in ('if', 'else_if', 'else', 'while', 'hidden_effect'):
                    r('control', k, 'block'); s.walk(st.val, 'E', *a); continue
                if k in ('trigger', 'ai_chance', 'name'): continue           # option fields
            else:
                if k in ('AND', 'OR', 'NOT', 'if', 'else_if', 'else', 'limit', 'custom_trigger_tooltip', 'hidden_trigger', 'calc_true_if'):
                    r('control', k + ' (trigger)', 'block'); s.walk([x for x in st.val if x.key not in ('amount', 'tooltip')], 'T', *a); continue
            n = s.newscope(k, cur, prev, root, frm) if st.block else None
            if n:
                g = s.geo.get(k)
                nm = ('<country tag>' if k in s.tags else '<province id>' if k.isdigit() else 'event_target:<name>' if k.startswith('event_target:')
                      else (f'<{g}>' if g != 'provincegroup' else '<provincegroup> ' + re.sub(r'\d+', 'N', k)) if g and k not in ('area', 'region') else k)
                r('scope_effect' if ctx == 'E' else 'scope_trigger', nm, 'block' + ('+limit' if st.get('limit') is not None else ''))
                s.walk(st.val, ctx, n, (prev + cur)[-4:], root, frm, ev); continue
            if k == 'export_to_variable':
                r('effect', k, re.sub(r':.*', ':', st.get('value')) if ':' in st.get('value') else 'name')
                x = s.exports.setdefault(st.get('value'), dict(count=0, who=set(), scope=set(), events=set(), at=set()))
                x['count'] += 1; x['who'].add(st.get('who') or 'THIS'); x['scope'].add(cur); x['events'].add(ev); x['at'].add(f'{st.file}:{st.line}'); continue
            op = '{' + ' '.join(sorted({x.key if isinstance(x, St) else '*' for x in st.val})) + '}' if st.block else s.opk(st.val)
            r('effect' if ctx == 'E' else 'trigger', k, op)

    def visit(s, i, frm_ev, kind, frm):
        e = s.L.event(i)
        x = s.events.get(i)
        if x: x['from'].add(frm_ev); return
        x = s.events[i] = {'from': {frm_ev}}
        if not e: x['missing'] = True; return
        x.update(at=f'{e.file}:{e.line}', kind=e.kind, trigger=bool(e.trigger), hidden=e.fields.get('hidden') == 'yes', options=[], after=bool(e.after))
        a = (kind, '', kind, frm, i)
        s.walk(s.L.expand(e.trigger), 'T', *a); s.walk(s.L.expand(e.immediate), 'E', *a)
        for o in e.options:
            b = [t for t in s.L.expand(o) if t.key not in ('name', 'ai_chance', 'highlight', 'goto', 'trigger', 'custom_tooltip')]
            x['options'].append(len(b)); s.walk(b, 'E', kind, '', kind, frm, i + ':option')
        s.walk(s.L.expand(e.after), 'E', kind, '', kind, frm, i + ':after')

    def run(s):
        for e in ENTRY:
            s.visit(e, 'POP_StartUp.009', 'C', 'C')
        # which events run per iteration (closure of the loop event)
        loop = {LOOP}; grow = True
        while grow:
            grow = False
            for i, x in s.events.items():
                if i not in loop and any(f.split(':')[0] in loop and f != 'POP_StartUp.009' for f in x['from']): loop.add(i); grow = True
        s.loop = loop; return s


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--src', required=True); ap.add_argument('--out'); ap.add_argument('--exe')
    a = ap.parse_args(); sys.setrecursionlimit(5000)
    s = Inv(a.src).run(); exe = json.load(open(a.exe)) if a.exe else {}
    out = collections.OrderedDict(entry=ENTRY, loop_event=LOOP, totals={}, control=[], scope_effects=[], scope_triggers=[], effects=[], triggers=[], exports=[])
    sect = dict(control='control', scope_effect='scope_effects', scope_trigger='scope_triggers', effect='effects', trigger='triggers')
    for (cls, name), r in sorted(s.P.items(), key=lambda x: (x[0][0], -x[1]['count'], x[0][1])):
        o = dict(name=name, count=r['count'], sites=len(r['sites']), operands=dict(r['kinds'].most_common(12)), scope=dict(r['scope']),
                 in_loop=any(e.split(':')[0] in s.loop for e in r['ev']), events=len(r['ev']), samples=r['samples'])
        if cls == 'effect':
            t = E.get(name, ('UNCLASSIFIED', 0, '')); o.update(state=t[0], ignorable=bool(t[1]), note=t[2], pure=t[0] in (V, FL, MO, 'event targets', DI))
        if cls == 'trigger':
            o['state'] = T_VAR.get(name) or ('static map/province data' if name in STATIC else 'engine state')
            o['pure'] = name in T_VAR; o['static'] = name in STATIC
        base = re.sub(r' \(trigger\)$', '', name)
        x = exe.get(('T:' if 'trigger' in cls or name.endswith('(trigger)') else 'E:') + base)
        if x: o['exe_fn'] = x
        out[sect[cls]].append(o)
    for k, x in sorted(s.exports.items(), key=lambda x: -x[1]['count']):
        out['exports'].append(dict(value=k, count=x['count'], who=sorted(x['who']), scope=sorted(x['scope']), in_loop=any(e.split(':')[0] in s.loop for e in x['events']),
                                   events=sorted(x['events']), at=sorted(x['at'])[:4]))
    out['events'] = [dict(id=i, in_loop=i in s.loop, **{k: sorted(v) if isinstance(v, set) else v for k, v in x.items()}) for i, x in s.events.items()]
    q = collections.OrderedDict((json.dumps(x), x) for x in s.queued); out['queued_events_never_run_while_paused'] = list(q.values())
    out['unresolved_calls'] = s.unres; out['wrong_scope'] = s.wrong; out['odd_variable_statements'] = s.dbl[:50]
    out['totals'] = dict(events=len(s.events), loop_events=len(s.loop), statements=sum(r['count'] for r in s.P.values()), memoised_calls=len(s.L.memo))
    t = json.dumps(out, indent=1, ensure_ascii=False)
    if a.out: open(a.out, 'w').write(t + '\n')
    print(json.dumps(out['totals']), {k: len(out[k]) for k in ('control', 'scope_effects', 'scope_triggers', 'effects', 'triggers', 'exports')})
    print('unclassified:', [o['name'] for o in out['effects'] if o['state'] == 'UNCLASSIFIED'], '| unresolved:', len(s.unres), '| wrong scope:', s.wrong, '| odd:', len(s.dbl))


if __name__ == '__main__': main()
