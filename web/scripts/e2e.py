"""Walks through the app against its built-in mock and measures it. Needs Playwright for Python with Chromium.

    npm run dev                                     # in another shell
    python scripts/e2e.py [--url http://127.0.0.1:8910] [--gpu] [--only NAME]
"""
import argparse, sys, time
from playwright.sync_api import sync_playwright

ap = argparse.ArgumentParser()
ap.add_argument('--url', default='http://127.0.0.1:8910'); ap.add_argument('--gpu', action='store_true'); ap.add_argument('--only', default='')
a = ap.parse_args()
SOFT = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']
HARD = ['--use-gl=angle', '--use-angle=vulkan', '--enable-features=Vulkan', '--ignore-gpu-blocklist', '--enable-gpu']
TESTS, FAILED = [], []
test = lambda f: TESTS.append(f) or f


def ok(cond, what):
    print(('  ok    ' if cond else '  FAIL  ') + what)
    if not cond: FAILED.append(what)


param = lambda p, k: p.evaluate("k => new URLSearchParams(location.hash.split('?')[1] ?? '').get(k)", k)
view = lambda p: p.evaluate("location.hash.slice(2).split(/[/?]/)[0]")


def ready(p):
    p.wait_for_selector('.lgd svg', timeout=40000); p.wait_for_function("!document.querySelector('.center.over')"); p.wait_for_timeout(500)


@test
def map_selection(p):
    p.goto(a.url + '/?mock=local#/map?cam=2700,500,5'); ready(p)
    p.mouse.click(1000, 500); p.wait_for_timeout(300); ok(bool(param(p, 'sel')), 'a click selects a province'); ok(p.locator('.insp h2').count() == 1, 'the inspector opens')
    p.keyboard.down('Control'); p.mouse.click(1120, 620); p.keyboard.up('Control'); p.wait_for_timeout(300); ok(len((param(p, 'sel') or '').split(',')) == 2, 'Ctrl click adds to the selection')
    p.keyboard.press('Escape'); p.wait_for_timeout(300); ok(not param(p, 'sel'), 'Escape clears it')
    p.keyboard.down('Shift'); p.mouse.move(800, 400); p.mouse.down(); p.mouse.move(1100, 650, steps=5); p.mouse.up(); p.keyboard.up('Shift'); p.wait_for_timeout(300); ok(len((param(p, 'sel') or '').split(',')) > 2, 'Shift drag selects a box')


@test
def map_camera(p):
    p.goto(a.url + '/?mock=local#/map?cam=2800,620,3'); ready(p)
    p.mouse.move(1000, 500); p.mouse.wheel(0, -600); p.wait_for_timeout(1500); z = float(param(p, 'cam').split(',')[2]); ok(z > 4, f'the wheel zooms in, zoom {z}')
    p.mouse.down(); p.mouse.move(700, 500, steps=6); p.wait_for_timeout(120); p.mouse.up(); p.wait_for_timeout(900); ok(float(param(p, 'cam').split(',')[0]) > 2805, 'dragging moves the map')
    c = param(p, 'cam'); p.reload(); ready(p); p.wait_for_timeout(600); ok(param(p, 'cam') == c, 'the address brings back the same view')
    p.keyboard.press('0'); p.wait_for_timeout(1500); ok(float(param(p, 'cam').split(',')[2]) < 1, '0 shows the whole world')


@test
def time_and_filter(p):
    p.goto(a.url + '/?mock=local#/map'); ready(p)
    p.keyboard.press('Home'); p.wait_for_timeout(500); ok(param(p, 'it') == '0', 'Home goes to the first iteration'); p.keyboard.press('ArrowRight'); p.wait_for_timeout(400); ok(param(p, 'it') == '10', 'the arrow goes to the next one')
    p.keyboard.press(' '); p.wait_for_timeout(2500); n = int(param(p, 'it') or 350); p.keyboard.press(' '); ok(n > 20, f'playback runs, now at {n}')
    b = p.locator('.lgd svg').bounding_box(); p.mouse.move(b['x'] + b['width'] * .7, b['y'] + 30); p.mouse.down(); p.mouse.move(b['x'] + b['width'] * .95, b['y'] + 30, steps=4); p.mouse.up(); p.wait_for_timeout(400); ok('highlighted' in p.locator('.lgd .hintline').inner_text(), 'the histogram highlights a range')
    p.locator('.filter input').fill('Land_Soil > 80 and lat > 0'); p.keyboard.press('Enter'); p.wait_for_timeout(1200); ok('match' in p.locator('.filter .hintline').inner_text(), 'a condition filters the map')
    p.locator('.filter input').fill('Land_Soill > 80'); p.keyboard.press('Enter'); p.wait_for_timeout(500); ok('Did you mean Land_Soil' in p.locator('.filter .err').inner_text(), 'a wrong key is explained')


@test
def palette_and_png(p):
    p.goto(a.url + '/?mock=local#/runs'); p.wait_for_selector('.run'); p.wait_for_timeout(800)
    p.keyboard.press('Control+k'); p.keyboard.type('food price'); p.wait_for_timeout(300); p.keyboard.press('Enter'); ready(p); ok(view(p) == 'map' and param(p, 'v') == 'TN_ProvPrc1', 'the palette opens a measure on the map')
    with p.expect_download(timeout=30000) as d: p.get_by_text('Image', exact=True).click(); p.get_by_text('This view, double size').click()
    ok(d.value.suggested_filename.endswith('.png'), 'the map is saved as an image')


@test
def build_and_run(p):
    p.goto(a.url + '/?mock=local#/build'); p.wait_for_selector('.knobrow .num')
    p.locator('.knobrow .num').first.fill('0.2'); p.keyboard.press('Enter'); ok(p.locator('.changes li').count() == 1, 'a changed knob is in the tray')
    p.get_by_role('button', name='50', exact=True).click(); p.get_by_text('Solid', exact=True).click(); p.wait_for_timeout(700); ok('done in' in p.locator('.when').inner_text(), 'the expected finish is shown'); p.get_by_text('Queue 4 runs').click(); p.get_by_text('Watch').click(); p.wait_for_selector('.detail .prog'); ok(True, 'the run is queued and shows its progress')
    p.wait_for_selector('.detail .badge.done', timeout=40000); ok(True, 'it finishes'); p.get_by_text('Compare as B').click(); p.wait_for_selector('.vals.big tbody tr'); p.wait_for_function("document.querySelectorAll('.vals.big .sig').length > 3 && !!document.querySelector('.movers button')", timeout=30000); ok(True, 'the comparison is there')


@test
def visitors(p):
    p.goto(a.url + '/?mock=public#/build'); p.wait_for_selector('.srcfield .field'); p.locator('.srcfield .field').click(); p.wait_for_selector('.src'); d = p.locator('dialog'); t = (d.locator('.tabs').inner_text() + d.locator('header').inner_text() + (d.locator('input').get_attribute('placeholder') or '')).lower()
    ok(not any(w in t for w in ('folder', 'local', 'machine')) and d.locator('footer').count() == 0, 'a visitor finds no word about local sources'); p.get_by_role('tab', name='Pull requests').click(); ok(p.get_by_text('PR vs its base').count() > 0, 'but every GitHub source')
    p.goto(a.url + '/?mock=login'); p.wait_for_selector('.login'); p.get_by_label('Name in your invitation').fill('Ada'); p.get_by_label('Code in your invitation').fill('demo-code'); p.get_by_text('Enter', exact=True).click(); p.wait_for_selector('.top'); ok(True, 'the login lets a visitor in')
    p.goto(a.url + '/?mock=nogame'); p.wait_for_selector('.setup'); t = p.locator('.setup').inner_text(); ok('Git was not found' in t and 'game was not found' in t, 'the first start names what is missing')


@test
def save_to_src(p):
    p.goto(a.url + '/?mock=local#/build'); p.wait_for_selector('.knobrow .num')
    for i, v in enumerate(('0.2', '0.3')): p.locator('.knobrow .num').nth(i).fill(v); p.keyboard.press('Enter')
    t = p.locator('.tray').inner_text(); ok('Save to src' not in t and 'Download changes' in t, 'numbers of a version from GitHub are only downloaded, on the machine itself too')
    p.locator('.tray .srcfield .field').click(); p.wait_for_selector('.src'); p.get_by_role('tab', name='Folders').click(); p.locator('dialog').get_by_text('Working copy').first.click(); p.wait_for_function("document.querySelector('.tray').innerText.includes('Save to src')")
    p.locator('.tray').get_by_text('Save to src').click(); d = p.locator('.save'); go = d.locator('footer .primary')
    p.wait_for_selector('.ask.open'); ok(go.is_disabled() and '2 questions open' in go.inner_text(), 'nothing is saved while questions are open')
    d.get_by_text('into the script and constants.txt').click(); p.wait_for_timeout(900); d.get_by_text('keep 0.9').click(); p.wait_for_function("!document.querySelector('.save footer .primary').disabled"); ok(d.locator('.udiff .add b').count() > 0, 'the changed numbers are marked in the diff')
    ok('constants.txt' in d.locator('.sfiles').inner_text() and '3 other files' in d.inner_text(), 'constants.txt is one of the files, and other differences are named')
    go.click(); p.wait_for_selector('.saved'); ok('Undo' in d.locator('footer').inner_text() and 'commit it yourself' in d.inner_text(), 'the result says what is left to do')
    d.get_by_text('Undo', exact=True).click(); p.wait_for_selector('.save .udiff'); ok(d.locator('.saved').count() == 0, 'undo goes back to the preview'); p.keyboard.press('Escape'); ok(p.locator('.save').count() == 0 and p.locator('.changes li').count() == 2, 'Escape closes it, and the changes are still there')
    p.locator('.tray').get_by_text('Save to src').click(); p.wait_for_selector('.ask.open'); d.get_by_text('into the script and constants.txt').click(); p.wait_for_timeout(900); d.get_by_text('keep 0.9').click(); p.wait_for_function("!document.querySelector('.save footer .primary').disabled"); go.click(); p.wait_for_selector('.saved'); d.get_by_text('Close', exact=True).click(); p.wait_for_timeout(300)
    ok(p.locator('.changes li').count() == 0, 'what was saved is no change any more, so a factor is not applied twice')
    p.goto(a.url + '/?mock=public#/build'); p.wait_for_selector('.knobrow .num'); p.locator('.knobrow .num').first.fill('0.2'); p.keyboard.press('Enter'); t = p.locator('.tray').inner_text()
    ok('Save to src' not in t and 'computing time left' in t, 'a visitor sees his computing time and nothing about saving'); p.locator('.tray').get_by_text('Download changes').click(); p.wait_for_selector('.save .udiff')
    with p.expect_download() as f: p.locator('.save footer').get_by_text('Download patch').click()
    ok(f.value.suggested_filename.endswith('.patch') and 'folder' not in p.locator('.save').inner_text().lower(), 'and downloads the same change as a patch')


@test
def history_and_tokens(p):
    p.goto(a.url + '/?mock=local#/history?hv=table'); p.wait_for_selector('.drow'); p.locator('.drow').first.click(); p.wait_for_selector('.hdet .cite'); ok('demo data' in p.locator('.hdet .cite').first.inner_text(), 'an observation shows its source')
    n = p.locator('.dgrid').get_attribute('aria-rowcount'); p.get_by_label('Confidence', exact=True).select_option('A'); p.wait_for_timeout(300); ok(int(p.locator('.dgrid').get_attribute('aria-rowcount')) < int(n), 'the confidence filters')
    p.get_by_label('Confidence', exact=True).select_option('D'); p.locator('.history nav button', has_text='Product per head').click(); p.get_by_text('Sim against source').click(); p.wait_for_timeout(400); ok('Not comparable' in p.locator('.hmain').inner_text(), 'what cannot be compared is not scored')
    p.get_by_label('Tokens for scripts and agents').click(); p.get_by_label('What is it for?').fill('test'); p.get_by_role('button', name='Create').click(); p.wait_for_selector('.fresh code'); t = p.locator('.fresh code').inner_text(); p.get_by_text('I have it').click(); ok(t not in p.locator('dialog').inner_text(), 'a token is shown once')
    k = p.locator('.tokens .places li', has_text='test').last; k.get_by_text('Revoke').click(); k.get_by_text('Really revoke?').click(); p.wait_for_timeout(300); ok(p.locator('.tokens .places li').count() == 1, 'and can be revoked')
    p.keyboard.press('Escape'); p.goto(a.url + '/?mock=local#/build'); p.locator('.more2 summary').click(); p.get_by_label('Climate', exact=True).select_option('maunder'); ok(p.locator('.clim').count() == 1, 'a climate scenario shows its shifts')


@test
def sizes(p):
    q = 'a=r-0110&b=r-0111&g=superregion&mb=ratio'
    for w, h in ((1366, 768), (1600, 900), (1920, 1080), (3440, 1440), (820, 1180)):
        p.set_viewport_size({'width': w, 'height': h}); p.goto(a.url + '/?mock=local#/compare?' + q); p.wait_for_selector('.compare .movers button'); p.wait_for_timeout(400)
        r = p.evaluate("""() => { const b = s => document.querySelector(s).getBoundingClientRect(), s = [...document.querySelectorAll('.slot')].at(-1).getBoundingClientRect(), q = b('.qchip')
            return { map: b('.compare .minimap').height, slot: s.width, clear: s.right <= q.left && q.right <= b('.tools').left, right: b('.tools').right - innerWidth, wide: document.documentElement.scrollWidth - innerWidth, names: [...document.querySelectorAll('.top nav a span')].filter(e => e.offsetWidth).length } }""")
        ok(r['map'] > 280 and r['slot'] > 100 and r['clear'] and r['right'] <= 0 and r['wide'] <= 0 and (r['names'] == 8 or w < 1300), f'{w} x {h}: nothing is squashed, covered or cut {r}')
    p.set_viewport_size({'width': 1600, 'height': 900}); p.goto(a.url + '/?mock=local#/build'); p.wait_for_selector('.knobrow .num'); p.locator('.knobrow .num').first.fill('0.2'); p.keyboard.press('Enter'); p.locator('.tray').get_by_text('Remove all').click(); p.wait_for_selector('.toast')
    ok(p.evaluate("document.querySelector('.toast').getBoundingClientRect().right <= document.querySelector('.tray').getBoundingClientRect().left && document.scrollingElement.scrollTop === 0"), 'a message does not cover the tray')


@test
def helpful(p):
    p.goto(a.url + '/?mock=local#/map'); ready(p); names = p.evaluate("fetch('/mock-data/static.json').then(r => r.ok && (r.headers.get('content-type') ?? '').includes('json') ? r.json() : null).then(s => s && Object.values(s.groups.superregion ?? {}).some(g => g.name === 'France'))")
    if names:
        p.locator('.filter input').fill('region = "France"'); p.keyboard.press('Enter'); p.wait_for_selector('.nomatchhint'); ok('superregion' in p.locator('.nomatchhint').inner_text(), 'a filter that finds nothing says what is called so'); p.locator('.nomatchhint .lnk').click(); p.wait_for_timeout(500); ok(p.locator('.nomatchhint').count() == 0 and param(p, 'f') == 'superregion = "France"', 'and offers the right one')
    p.goto(a.url + '/?mock=local#/compare?a=r-0110&b=r-0111'); p.wait_for_selector('.compare .look h2'); ok('Food price' in p.locator('.look h2').first.inner_text(), 'Compare opens with the food price')


@test
def only_for_me(p):
    for who in ('local', 'public'):
        p.goto('about:blank'); p.goto(a.url + f'/?mock={who}#/build'); p.evaluate('localStorage.removeItem("simmeiou-draft")'); p.reload(); p.wait_for_selector('.knobrow .num'); t = p.locator('.tray .tick', has_text='Only for me'); ok(t.count() == 1 and not t.locator('input').is_checked(), f'{who}: a run is for everybody unless told otherwise')
        ok(('person who runs this server' in t.get_attribute('title')) == (who == 'public'), f'{who}: a visitor is told who sees it all the same')
        t.click(); p.get_by_role('button', name='50', exact=True).click(); p.get_by_text('Queue this run').click(); p.get_by_text('Watch', exact=True).click(); p.wait_for_selector('.detail .badge.local'); ok('Only for me' in p.locator('.detail .badge.local').inner_text(), f'{who}: the run says that it is private')
        p.locator('.detail .tick', has_text='Only for me').click(); p.wait_for_timeout(500); ok(p.locator('.detail .badge.local').count() == 0, f'{who}: and can be shown later')
    p.goto('about:blank'); p.goto(a.url + '/?mock=local#/build'); p.evaluate('localStorage.removeItem("simmeiou-draft")'); p.reload(); p.wait_for_selector('.knobrow .num'); p.get_by_label('Folders and settings').click(); p.locator('.defaults .tick').click(); p.wait_for_timeout(900); p.keyboard.press('Escape'); ok(p.locator('.tray .tick', has_text='Only for me').locator('input').is_checked(), 'the settings change the default')


@test
def way_out(p):
    """nobody is left on a page that does not say what to do, and no letter goes where it should not"""
    p.goto(a.url + '/?mock=local#/map?a=no-such-run'); p.wait_for_selector('.chooseb'); ok('cannot be shown' in p.locator('main').inner_text() and p.locator('.slot.a b').count() == 0, 'an unknown run is named, and no other one takes its place')
    p.goto('about:blank'); p.goto(a.url + '/?mock=local#/runs?a=r-0110&b=r-0111'); p.wait_for_selector('.run'); p.locator('.slot.a').click(); p.wait_for_timeout(200); p.keyboard.type('text')
    ok(p.evaluate("document.activeElement.value") == 'text' and param(p, 'a') == 'r-0110', 'typing in the list of runs searches it'); p.keyboard.press('Escape'); p.wait_for_timeout(150); ok('slot' in p.evaluate("document.activeElement.className"), 'and the button has the focus again')
    p.keyboard.press('Control+k'); p.wait_for_timeout(200); p.keyboard.type('#224'); p.wait_for_timeout(200); p.keyboard.press('Enter'); p.wait_for_selector('.picker'); ok(p.locator('.picker input').first.input_value() == '#224', 'a pull request in the search opens the choice of a source'); p.keyboard.press('Escape')
    p.keyboard.press('?'); p.get_by_role('button', name='Clear, weak, noise').click(); p.wait_for_selector('.reader h2'); ok('Dice and noise' in p.locator('.reader').inner_text(), 'explanations open inside the app'); p.keyboard.press('Escape')
    p.goto('about:blank'); p.goto(a.url + '/?mock=setup'); p.get_by_role('button', name='Use this', exact=True).first.click(); p.get_by_role('button', name='Start', exact=True).click(); p.wait_for_selector('.build'); ok(view(p) == 'build', 'the first start leads to Build')


FRAMES = """async ms => { const t = []; let l = performance.now(); const e = l + ms; await new Promise(r => { const f = n => { t.push(n - l); l = n; n < e ? requestAnimationFrame(f) : r() }; requestAnimationFrame(f) }); t.sort((a, b) => a - b); return { frames: t.length, median: +t[t.length >> 1].toFixed(1), p95: +t[Math.floor(t.length * .95)].toFixed(1) } }"""


@test
def performance(p):
    t = time.time(); p.goto(a.url + '/?mock=local#/map'); ready(p); print(f'  first map after {time.time() - t:.1f} s')
    print('  renderer:', p.evaluate("(() => { const g = document.createElement('canvas').getContext('webgl2'), e = g.getExtension('WEBGL_debug_renderer_info'); return g.getParameter(e ? e.UNMASKED_RENDERER_WEBGL : g.RENDERER) })()"))
    p.mouse.move(1000, 500); p.evaluate(f'window.__m = ({FRAMES})(2500)')
    for i in range(24): p.mouse.wheel(0, -90 if i < 14 else 120); p.wait_for_timeout(90)
    print('  zooming, time per frame in ms:', p.evaluate('window.__m'))
    print('  recolouring in ms (key press to new colours on the graphics card):', p.evaluate("""async () => { const G = WebGL2RenderingContext.prototype, o = G.drawArrays, w = []; for (const k of ['ArrowLeft', 'ArrowLeft', 'ArrowRight', 'ArrowRight', 'ArrowLeft', 'ArrowRight']) { let done; const p = new Promise(r => { done = r }); const u = G.texImage2D; let up = false; G.texImage2D = function (...x) { up = true; return u.apply(this, x) }; G.drawArrays = function (...x) { const r = o.apply(this, x); if (up) done(performance.now()); return r }; const t = performance.now(); dispatchEvent(new KeyboardEvent('keydown', { key: k, bubbles: true })); document.body.dispatchEvent(new KeyboardEvent('keydown', { key: k, bubbles: true })); w.push(+((await Promise.race([p, new Promise(r => setTimeout(() => r(t + 9999), 3000))])) - t).toFixed(1)); G.texImage2D = u; G.drawArrays = o; await new Promise(r => setTimeout(r, 500)) } return w }"""))
    p.goto(a.url + '/?mock=local#/tables?a=r-0110&b=r-0111'); p.wait_for_selector('.drow'); p.wait_for_function("!document.querySelector('.tbar .busy')"); p.wait_for_timeout(2500)
    print('  table:', p.locator('.cnt').inner_text(), 'rows,', p.locator('.ghead button').count(), 'columns; scrolling, time per frame in ms:', p.evaluate(f"""async () => {{ const g = document.querySelector('.dgrid'); let on = true; const s = () => {{ g.scrollTop += 97; if (on) requestAnimationFrame(s) }}; s(); const r = await ({FRAMES})(2500); on = false; return r }}"""))


with sync_playwright() as pw:
    b = pw.chromium.launch(args=HARD if a.gpu else SOFT)
    for f in TESTS:
        if a.only and a.only not in f.__name__: continue
        print(f.__name__); c = b.new_context(viewport={'width': 1920, 'height': 1080}); p = c.new_page(); bad = []
        p.on('console', lambda m: bad.append(m.text[:300]) if m.type in ('error', 'warning') and 'GPU stall' not in m.text else None); p.on('pageerror', lambda e: bad.append(f'page error: {e}'))
        try: f(p)
        except Exception as e: ok(False, f'{f.__name__}: {str(e)[:400]}')
        ok(not bad, 'no console errors' + ''.join(f'\n          {x}' for x in dict.fromkeys(bad))); c.close()
    b.close()
print('failed: ' + ', '.join(FAILED) if FAILED else 'all fine'); sys.exit(bool(FAILED))
