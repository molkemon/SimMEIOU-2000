"""Takes the pictures of the README and the wiki from a running SimMEIOU 2000 with the real engine.

    python tools/doc_shots.py [--url http://127.0.0.1:8900] [--folder PATH] [--only NAME,...] [--list]

Missing simulations are queued first and are found again by their names, so a second start only takes pictures (about 15 minutes of computing the first time).
Use an instance of its own for this: "owner" in its settings is a name everybody may see, its data folder is empty, and --folder is a private copy of a MEIOU
checkout (git archive v3.0-dev), never one somebody works in. Nothing is written into it: the save dialog is only opened.
Names of people and paths are replaced on the page before a picture is taken. Look at every picture all the same before you commit it.
Needs Playwright for Python with Chromium. Refuses to work with the mock engine.
"""
import argparse, base64, json, sys, time, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'wiki' / 'images'
WIDTH, HEIGHT, LIMIT = 1600, 900, 6_000_000                 # below 1560 the names of the views disappear
REF = 'remote:MEIOU-and-Taxes:v3.0-dev'
WHEAT = 'land.yield.Wheat'
FOLDER_SHOWN = 'C:\\MEIOU\\MEIOUandTaxes'
SHOTS = {}


def shot(name, w=WIDTH, h=HEIGHT, clip=None):
    """registers a picture: the function drives the page, clip = the part to keep, as a selector or as x, y, width, height"""
    def deco(f):
        SHOTS[name] = (f, w, h, clip)
        return f
    return deco


class Lab:
    def __init__(self, url, folder):
        self.url, self.folder, self.runs = url.rstrip('/'), folder, {}

    def call(self, path, body=None):
        req = urllib.request.Request(f'{self.url}/api{path}', None if body is None else json.dumps(body).encode(), {'Content-Type': 'application/json', 'Origin': self.url})
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.load(r)

    def wanted(self):
        solid = {'iters': 350, 'seed': 1, 'seeds': 4, 'finalise': True, 'overrides': []}
        wheat = [{'target': WHEAT, 'op': 'set', 'value': 2.9}]
        yield 'base', {**solid, 'name': 'v3.0-dev as it is', 'ref': REF}
        yield 'wheat', {**solid, 'name': 'Better wheat', 'ref': REF, 'overrides': wheat}
        yield 'short', {**solid, 'name': 'Better wheat, quick look', 'ref': REF, 'iters': 100, 'seeds': 1, 'overrides': wheat}
        yield 'cold', {**solid, 'name': 'Maunder Minimum', 'ref': REF, 'climate': 'maunder'}
        if self.folder:
            yield 'mine', {**solid, 'name': 'Better wheat, my folder', 'ref': self.folder, 'overrides': wheat}

    def prepare(self):
        if self.call('/status').get('mock'):
            raise SystemExit('This is the mock engine: its numbers are made up and must not get into the documentation.')
        if self.folder and not self.folder.startswith('folder:'):
            self.folder = self.call('/folders', {'path': self.folder, 'label': 'MEIOUandTaxes'})['id']
        have = {r['name']: r['id'] for r in self.call('/runs')}
        for key, spec in self.wanted():
            self.runs[key] = have.get(spec['name']) or self.call('/runs', spec)['id']
        sweeps = [r['sweep_id'] for r in self.call('/runs') if r.get('sweep_id') and r['name'].startswith('Wheat yield')]
        self.runs['sweep'] = sweeps[0] if sweeps else self.call('/sweeps', {'base': {'name': 'Wheat yield, five values', 'ref': REF, 'iters': 350, 'seed': 1, 'overrides': []}, 'knob': WHEAT, 'values': [2, 2.3, 2.6, 2.9, 3.2]})['sweep_id']
        while (q := self.call('/queue')['totals'])['running'] + q['waiting']:
            print(f"{q['running']} running, {q['waiting']} waiting, about {q.get('eta_all_done_s') or 0:.0f} s", file=sys.stderr)
            time.sleep(15)


# Names of people and folders do not belong into a public picture. Everything else on the page stays as the program shows it.
CLEAN = """folder => {
  const put = (sel, text) => document.querySelectorAll(sel).forEach(e => { e.textContent = text })
  put('.src .w > span', 'a MEIOU dev'); put('.khist td:nth-child(2)', '…')
  document.querySelectorAll('.srcfield .t small').forEach(e => { const p = e.textContent.split(' · '); if (p.length === 3) e.textContent = p[0] + ' · ' + p[2] })
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT)
  for (let n; (n = walk.nextNode());) if (/(\\/(home|tmp|Users)\\/|[A-Z]:\\\\Users)/.test(n.data)) n.data = n.data.replace(/(\\/(home|tmp|Users)\\/|[A-Z]:\\\\Users)[^\\s"]*( [^\\s"/]*)*/g, folder)
}"""


class Page:
    def __init__(self, pg, lab):
        self.pg, self.lab = pg, lab

    def go(self, view, wait=2500, until=None, **params):
        for k in ('a', 'b'):
            if params.get(k):
                params[k] = self.lab.runs[params[k]]
        self.pg.goto('about:blank')
        self.pg.goto(f'{self.lab.url}/#/{view}?' + urllib.parse.urlencode(params, quote_via=urllib.parse.quote))
        if until:
            self.pg.locator(until).first.wait_for(timeout=60_000)
        self.pg.wait_for_timeout(wait)

    def click(self, sel, wait=500):
        self.pg.locator(sel).first.click(timeout=15_000)
        self.pg.wait_for_timeout(wait)

    def fill(self, sel, text, wait=700):
        self.pg.locator(sel).first.fill(text, timeout=15_000)
        self.pg.keyboard.press('Tab')
        self.pg.wait_for_timeout(wait)

    def code(self, until='.cv-main', **params):
        """the page Code. A version that nobody has opened yet is read first"""
        self.go('code', 1000, **params)
        self.pg.locator(until).first.wait_for(timeout=240_000)
        self.pg.wait_for_timeout(5000)

    def draft(self, **d):
        """what "This run" holds, as the browser would remember it"""
        full = {'name': '', 'ref': REF, 'iters': 350, 'seed': 1, 'seeds': 4, 'patches': None, 'changes': {}, 'notes': '', 'every': 10, 'finalise': True, **d}
        self.pg.goto(self.lab.url)
        self.pg.evaluate("d => localStorage.setItem('simmeiou-draft', JSON.stringify(d))", full)


FRANCE = {'fly': 'superregion:france_superregion'}
PULL = 'pr:MEIOU-and-Taxes:312'                             # a pull request with changes that are easy to read


@shot('map')
def _(p):
    p.go('map', 9000, a='base', v='TN_ProvPrc1', sel='183', cam='2750,560,2.6')

@shot('map-difference')
def _(p):
    p.go('map', 9000, a='base', b='wheat', v='TN_ProvPrc1', m='ratio', g='superregion', **FRANCE)

@shot('map-topics', clip=(0, 48, 900, 560))
def _(p):
    p.go('map', 9000, a='base', cam='2900,900,0.75')
    p.click('.panel.value .what button', 700)

@shot('palettes', clip=(0, 48, 900, 852))
def _(p):
    p.go('map', 9000, a='base', v='Class_Total * 1000 / km2', cam='2900,900,0.75')
    p.click('.palbtn', 900)

@shot('colours', h=1000, clip='dialog[open]')
def _(p):
    p.go('map', 7000, a='base')
    p.click('[aria-label="Link, settings, colours"], [title="Link, settings, colours"]')
    p.click('text=Colours and colour blindness', 1500)

@shot('lengths')
def _(p):
    p.go('map', 9000, a='base', b='short', v='TN_ProvPrc1', m='ratio', g='superregion', cam='2950,900,0.55')

@shot('build')
def _(p):
    p.draft(changes={WHEAT: {'op': 'set', 'value': 2.9}}, name='Better wheat')
    p.go('build', 2500, until='.knobrow', kq='wheat yield')
    p.click('.knobrow .name', 2500)

@shot('every-number', h=820)
def _(p):
    p.draft()
    p.go('build', 4000, bt='numbers', kq='Land_Wheat')

@shot('source', clip='dialog[open]')
def _(p):
    p.draft()
    p.go('build', 2000, until='.srcfield .field')
    p.click('.srcfield .field', 1500)
    p.pg.locator('dialog[open] input').first.fill('v3.0')
    p.pg.wait_for_timeout(1200)

@shot('climate', h=1000)
def _(p):
    p.go('map', 12000, a='base', b='cold', v='Land_AvgTemp', m='diff', nz='show', cam='2950,1000,0.45')

@shot('runs', h=640)
def _(p):
    p.go('runs/' + p.lab.runs['wheat'], 12000, a='base', b='wheat')

@shot('runs-select', h=640)
def _(p):
    p.go('runs', 5000, a='base')
    p.click('button:has-text("Select")')
    for name in ('Better wheat, quick look', 'Maunder Minimum'):
        p.click(f'[aria-label="Mark “{name}”"]')

@shot('sweep')
def _(p):
    p.go('runs/' + urllib.parse.quote(f"sweep:{p.lab.runs['sweep']}"), 20000, a='base')

@shot('compare', h=1150)
def _(p):
    p.go('compare', 15000, a='base', b='wheat', v='TN_ProvPrc1', g='superregion', mb='ratio')

@shot('infographic', w=1200, h=2300, clip='#picture')
def _(p):
    p.go('compare', 15000, a='base', b='wheat')
    p.click('text=Copy infographic', 25000)
    p.pg.evaluate('''async () => {
        const store = await caches.open('simmeiou-infographic'), blob = await (await store.match((await store.keys())[0])).blob(), img = new Image()
        img.id = 'picture'; img.style.cssText = 'display: block; width: 1000px'; img.src = URL.createObjectURL(blob); await img.decode()
        document.body.style.overflow = 'visible'; document.body.replaceChildren(img)
    }''')

@shot('noise', h=1150, clip=(720, 56, 872, 740))
def _(p):
    p.go('compare', 15000, a='base', b='wheat', v='TN_ProvPrc21', g='superregion', mb='ratio')

@shot('charts')
def _(p):
    p.go('charts', 4000, until='svg', a='base', b='wheat')

@shot('own-chart', h=700)
def _(p):
    p.go('charts/own', 9000, a='base', b='wheat', cx='TN_ProvPrc1')

@shot('tables', h=640)
def _(p):
    p.go('tables', 5000, a='base', f='superregion = "France"')

@shot('filter', h=640)
def _(p):
    p.go('tables', 5000, a='base')
    box = p.pg.locator('input[aria-label="Filter"]').first
    box.click()
    box.press_sequentially('superregion = fra', delay=50)
    p.pg.wait_for_timeout(1200)

@shot('checks', h=760)
def _(p):
    p.go('output', 5000, a='base', b='wheat')

@shot('history')
def _(p):
    p.go('history', 6000, a='base', hv='scatter')

@shot('save', clip='dialog[open]', h=1000)
def _(p):
    p.go('output', 5000, a='mine')
    p.click('text=Save to src', 4000)

@shot('code')
def _(p):
    p.code(a='base', xq='Where does my trade income come from?', see='f:effect:TN_SetTradeIncome')

@shot('code-classes')
def _(p):
    p.code(a='base', tab='classes', see='c:industry', xl='1')

@shot('code-connections')
def _(p):
    p.code(a='base', tab='map')

@shot('code-zoom')
def _(p):
    p.code(a='base', tab='map', see='f:effect:TN_SetTradeIncome', mv='d:common/scripted_effects/SYS-Trade.txt')

@shot('code-year', h=760)
def _(p):
    p.code(a='base', tab='year', yp='jan')

@shot('code-changes')
def _(p):
    p.code(a='base', tab='changes', cref=PULL, until='.cx-card')

@shot('code-doctor', h=760)
def _(p):
    p.code(a='base', tab='doctor')


def picture(pg, clip, target):
    """WebP straight from the browser: sharp text, a tenth of a PNG"""
    box = dict(zip(('x', 'y', 'width', 'height'), clip)) if isinstance(clip, tuple) else pg.locator(clip).first.bounding_box() if clip else {'x': 0, 'y': 0, 'width': pg.viewport_size['width'], 'height': pg.viewport_size['height']}
    got = pg.context.new_cdp_session(pg).send('Page.captureScreenshot', {'format': 'webp', 'quality': 88, 'clip': {**box, 'scale': 1}})
    target.write_bytes(base64.b64decode(got['data']))
    return f"{box['width']:.0f} x {box['height']:.0f}", target.stat().st_size


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--url', default='http://127.0.0.1:8900'); ap.add_argument('--folder', default='', help='private copy of a MEIOU checkout, for the pictures about local folders')
    ap.add_argument('--only', default=''); ap.add_argument('--out', type=Path, default=OUT); ap.add_argument('--list', action='store_true')
    a = ap.parse_args()
    if a.list:
        return print('\n'.join(SHOTS))
    names = [n for n in a.only.split(',') if n] or list(SHOTS)
    if bad := [n for n in names if n not in SHOTS]:
        raise SystemExit(f'no such picture: {", ".join(bad)}')
    lab = Lab(a.url, a.folder)
    lab.prepare()
    from playwright.sync_api import sync_playwright
    a.out.mkdir(parents=True, exist_ok=True)
    failed = []
    with sync_playwright() as pw:
        b = pw.chromium.launch(args=['--enable-gpu', '--use-gl=angle'])
        for n in names:
            f, w, h, clip = SHOTS[n]
            c = b.new_context(viewport={'width': w, 'height': h})
            c.add_init_script("localStorage.setItem('simmeiou-ui', JSON.stringify({theme: 'dark', met: true, ...JSON.parse(localStorage.getItem('simmeiou-ui') ?? '{}')}))")
            pg = c.new_page()
            try:
                f(Page(pg, lab))
                pg.evaluate(CLEAN, FOLDER_SHOWN)
                size, n_bytes = picture(pg, clip, a.out / f'{n}.webp')
                print(f'{n:16} {size:12} {n_bytes / 1000:5.0f} KB')
            except Exception as e:
                failed.append(n)
                print(f'{n:16} FAILED: {str(e).splitlines()[0]}')
            c.close()
        b.close()
    total = sum(x.stat().st_size for x in a.out.glob('*.webp'))
    print(f'{total / 1e6:.1f} MB in {a.out.name}/ (at most {LIMIT / 1e6:.0f})')
    return bool(failed) or total > LIMIT


if __name__ == '__main__':
    sys.exit(main())
