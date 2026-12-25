"""Screenshots of the running dev server, with console errors.

    python scripts/shot.py OUT.png URL [--size 1920x1080] [--wait 1500] [--do "click:.sel; key:m; type:text; hover:x,y; wait:500"]
Needs Playwright for Python with Chromium.
"""
import argparse, sys
from playwright.sync_api import sync_playwright

ap = argparse.ArgumentParser()
ap.add_argument('out'); ap.add_argument('url'); ap.add_argument('--size', default='1920x1080'); ap.add_argument('--wait', type=int, default=1500); ap.add_argument('--do', default=''); ap.add_argument('--theme', default='dark'); ap.add_argument('--touch', action='store_true')
a = ap.parse_args()
w, h = map(int, a.size.split('x'))
with sync_playwright() as p:
    b = p.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
    c = b.new_context(viewport={'width': w, 'height': h}, has_touch=a.touch)
    c.add_init_script(f"if (!localStorage.getItem('simmeiou-ui')) localStorage.setItem('simmeiou-ui', JSON.stringify({{theme: '{a.theme}'}}))")
    pg = c.new_page(); bad = []
    pg.on('console', lambda m: bad.append(f'{m.type}: {m.text}') if m.type in ('error', 'warning') and 'GPU stall' not in m.text else None)
    pg.on('pageerror', lambda e: bad.append(f'PAGE ERROR: {e}'))
    pg.on('response', lambda r: bad.append(f'{r.status} {r.url}') if r.status >= 400 else None)
    pg.goto(a.url); pg.wait_for_timeout(a.wait)
    n = 0
    for s in filter(None, (x.strip() for x in a.do.split(';'))):
        k, _, v = s.partition(':')
        if k == 'click': pg.locator(v).first.click()
        elif k == 'at': pg.mouse.click(*map(float, v.split(',')))
        elif k == 'hover': pg.mouse.move(*map(float, v.split(',')))
        elif k == 'key': pg.keyboard.press(v)
        elif k == 'type': pg.keyboard.type(v)
        elif k == 'fill': sel, t = v.split('=>'); pg.locator(sel).first.fill(t)
        elif k == 'select': sel, t = v.split('=>'); pg.locator(sel).first.select_option(t)
        elif k == 'wait': pg.wait_for_timeout(int(v))
        elif k == 'eval': print(pg.evaluate(v))
        elif k == 'shot': n += 1; pg.screenshot(path=a.out.replace('.png', f'-{n}.png'))
    pg.screenshot(path=a.out)
    print('\n'.join(dict.fromkeys(bad)) or 'console clean')
    b.close()
