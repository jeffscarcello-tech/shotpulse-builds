"""Browser test (v100 / hotfix27): an invite link opened in iPhone Safari (not the Home Screen app) asks where you use ShotPulse
before joining (Copy the link / Join here in Safari); in the Home Screen app, or on Android / a computer, the join window opens
straight away as before. Usage: python3 -I test_join_link.py BUNDLE.json [more]"""
import json, sys, urllib.parse
from playwright.sync_api import sync_playwright
IOS = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1'
AND = 'Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36'
LINK = '/?join=XRDYFXXPER.ABCDEFGHJKMNPQRS'

def run(path, p, w, hgt, mobile):
    d = json.load(open(path, encoding='utf-8')); res = []
    ok = lambda c, m: res.append(('PASS ' if c else 'FAIL ') + m)
    b = p.chromium.launch(args=['--no-sandbox'])
    def page(ua, standalone, teams):
        ctx = b.new_context(viewport={'width': w, 'height': hgt}, is_mobile=mobile, has_touch=mobile, service_workers='block', user_agent=ua)
        ctx.grant_permissions(['clipboard-read', 'clipboard-write'])
        def route(r):
            u = urllib.parse.urlparse(r.request.url)
            if u.path in ('/', '/index.html'): return r.fulfill(status=200, content_type='text/html; charset=utf-8', body=d['html'])
            if u.path == '/sw.js': return r.fulfill(status=200, content_type='text/javascript', body=d['sw'])
            if u.path.startswith('/api/'): return r.fulfill(status=404, content_type='application/json', body='{}')
            return r.fulfill(status=404, body='')
        ctx.route('**/*', route)
        if standalone: ctx.add_init_script("Object.defineProperty(navigator, 'standalone', { get: () => true });")
        if teams: ctx.add_init_script("localStorage.setItem('st.teams', JSON.stringify([{ id: 'tm1', name: 'Royals', mine: true, sport: 'hockey', c1: '#1d4ed8', c2: '#111111', goalies: [], roster: [] }]));")
        pg = ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.goto('http://shotpulse.test' + LINK); pg.wait_for_timeout(1200)
        return ctx, pg, errs
    ctx, pg, errs = page(IOS, False, False)
    ok(pg.locator('[data-copy-join]').count() == 1 and pg.locator('[data-join-here]').count() == 1, 'iPhone Safari: asks before joining (Copy the link / Join here)')
    ok(pg.locator('.sheet input[placeholder="Paste the invite link"]').count() == 0, 'iPhone Safari: does not join straight away')
    ok('no teams here' in pg.locator('.sheet').last.inner_text(), 'with no teams in Safari it says you probably use the Home Screen app')
    ok('primary' in (pg.locator('[data-copy-join]').get_attribute('class') or ''), 'and Copy the link is the main button')
    ok(pg.locator('[data-join-link]').input_value().endswith(LINK), 'the full link is shown to copy')
    pg.locator('[data-copy-join]').click(); pg.wait_for_timeout(300)
    ok('Copied' in pg.locator('[data-copy-join]').inner_text() or 'Press and hold' in pg.locator('[data-copy-join]').inner_text(), 'Copy the link says what to do next')
    pg.locator('[data-join-here]').click(); pg.wait_for_timeout(600)
    inp = pg.locator('.sheet input[placeholder="Paste the invite link"]')
    ok(inp.count() == 1 and 'XRDYFXXPER' in inp.input_value(), 'Join here in Safari opens the join window with the link filled in')
    ok(not errs, 'no page errors (iPhone Safari) %s' % errs[:2]); ctx.close()
    ctx, pg, errs = page(IOS, False, True)
    ok('you have 1 team' in pg.locator('.sheet').last.inner_text(), 'with a team in Safari it says so')
    ok('primary' in (pg.locator('[data-join-here]').get_attribute('class') or ''), 'and Join here is the main button'); ctx.close()
    ctx, pg, errs = page(IOS, True, True)
    ok(pg.locator('[data-copy-join]').count() == 0 and pg.locator('.sheet input[placeholder="Paste the invite link"]').count() == 1, 'iPhone Home Screen app: joins straight away as before'); ctx.close()
    ctx, pg, errs = page(AND, False, False)
    ok(pg.locator('[data-copy-join]').count() == 0 and pg.locator('.sheet input[placeholder="Paste the invite link"]').count() == 1, 'Android: joins straight away as before')
    ok(not errs, 'no page errors %s' % errs[:2]); ctx.close()
    b.close(); return res

if __name__ == '__main__':
    bad = 0
    with sync_playwright() as p:
        for path in sys.argv[1:]:
            for w, hgt, mob in ((390, 844, True), (1280, 800, False)):
                r = run(path, p, w, hgt, mob); f = [x for x in r if x.startswith('FAIL')]; bad += len(f)
                print(path, w, 'pass', len(r) - len(f), 'fail', len(f)); [print('  ' + x) for x in f]
    sys.exit(1 if bad else 0)
