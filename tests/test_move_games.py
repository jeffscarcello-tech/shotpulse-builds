"""Browser test: Move games to another team (v98 / hotfix25). A second copy of a team (like Leslie's own U11 team) moves its finished
games onto the real team: duplicates (same day + opponent) left unticked, goalies remapped, same-named opponents merged, stats add up,
empty copy can be deleted. Usage: python3 -I test_move_games.py BUNDLE.json [more]"""
import json, sys, urllib.parse
from playwright.sync_api import sync_playwright

SETUP = """(acct) => { const X = window.__shotTracker, S = X.S; if (acct) S.settings.acct = { plans: [{ state: 'active', tid: null }] };
  S.teams = []; S.games = [];
  const mk = (name, mine, sport) => { const t = X.newTeam({ name, mine, sport: sport || 'hockey' }); S.teams.push(t); return t; };
  const T = mk('Royals U11', true), C = mk('Royals U11 Leslie', true), B = mk('Hoops', true, 'basketball');
  T.goalies = [{ id: 'gT', name: 'Sam', num: '30' }]; C.goalies = [{ id: 'gC', name: 'Sam', num: '30' }, { id: 'gC2', name: 'Ava', num: '1' }];
  C.roster = [{ n: '9', name: 'Leo' }];
  const lz1 = mk('Lazers', false), rg1 = mk('Regents', false), lz2 = mk('Lazers', false), rg2 = mk('Regents', false), nw = mk('Wolves', false);
  const game = (A, O, date, goals, gl) => { const g = X.newGame({ a: A.id, b: O.id, sport: 'hockey' }); g.date = date; if (!S.games.includes(g)) S.games.unshift(g);
    for (let i = 0; i < goals; i++) { const e = X.addEvent(g, 'a', 'g'); } const e2 = X.addEvent(g, 'b', 'g'); e2.gl = gl; g.net.a = gl; g.played.a = [gl]; X.endGame(g); return g; };
  game(T, lz1, '2026-11-22T15:00:00.000Z', 2, 'gT'); game(T, rg1, '2026-11-01T15:00:00.000Z', 1, 'gT');
  window.__dup = game(C, lz2, '2026-11-22T15:00:00.000Z', 2, 'gC').id;
  window.__m1 = game(C, rg2, '2026-11-29T15:00:00.000Z', 3, 'gC').id;
  window.__m2 = game(C, nw, '2026-11-30T15:00:00.000Z', 1, 'gC2').id;
  window.__T = T.id; window.__C = C.id; X.go('team', C.id); }"""

def run(path, p, w, hgt, mobile):
    d = json.load(open(path, encoding='utf-8')); res = []; acct = 'Acct' in d['html'] and 'Acct.statsOpen' in d['html']
    ok = lambda c, m: res.append(('PASS ' if c else 'FAIL ') + m)
    b = p.chromium.launch(args=['--no-sandbox'])
    ctx = b.new_context(viewport={'width': w, 'height': hgt}, is_mobile=mobile, has_touch=mobile, service_workers='block')
    def route(r):
        u = urllib.parse.urlparse(r.request.url)
        if u.path in ('/', '/index.html'): return r.fulfill(status=200, content_type='text/html; charset=utf-8', body=d['html'])
        if u.path == '/sw.js': return r.fulfill(status=200, content_type='text/javascript', body=d['sw'])
        if u.path.startswith('/api/'): return r.fulfill(status=404, content_type='application/json', body='{}')
        return r.fulfill(status=404, body='')
    ctx.route('**/*', route)
    pg = ctx.new_page(); errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto('http://shotpulse.test/'); pg.wait_for_selector('nav.tabs', timeout=15000)
    pg.evaluate(SETUP, acct); pg.wait_for_timeout(400)
    btn = pg.locator('button[data-move-games]'); ok(btn.count() == 1, 'team page has Move games to another team')
    btn.click(); pg.wait_for_selector('[data-move-game]', timeout=5000)
    chips = pg.locator('[data-move-to]'); ok(chips.count() == 1, 'only same-sport teams are offered (1, not the basketball team)')
    ok(pg.locator('[data-move-to].on').count() == 1, 'the only choice is picked for you')
    rows = pg.locator('[data-move-game]'); ok(rows.count() == 3, '3 finished games listed')
    dup = pg.evaluate("window.__dup")
    ok(pg.locator(f'[data-move-game="{dup}"]').get_attribute('aria-pressed') == 'false', 'the game already on Royals U11 (same day, same opponent) is left unticked')
    ok(pg.locator('[data-move-game][aria-pressed="true"]').count() == 2, 'the other two are ticked')
    ok('already tracked' in pg.locator('.sheet').last.inner_text(), 'it says why one is unticked')
    go = pg.locator('button[data-move-go]'); ok('Move 2 games to Royals U11' in go.inner_text(), 'button says Move 2 games to Royals U11')
    go.click(); pg.get_by_role('button', name='Move', exact=True).click(); pg.wait_for_timeout(600)
    r = pg.evaluate("""() => { const X = window.__shotTracker, S = X.S, T = window.__T, C = window.__C;
      const on = id => S.games.filter(g => g.a === id || g.b === id);
      const m1 = S.games.find(g => g.id === window.__m1), m2 = S.games.find(g => g.id === window.__m2), t = S.teams.find(x => x.id === T);
      return { tGames: on(T).length, cGames: on(C).length, regents: S.teams.filter(x => !x.mine && x.name === 'Regents').length,
        lazers: S.teams.filter(x => !x.mine && x.name === 'Lazers').length,
        m1gl: m1.ev.filter(e => e.gl).map(e => e.gl), m1net: m1.net.a, m2gl: m2.ev.filter(e => e.gl).map(e => e.gl),
        goalies: t.goalies.map(g => g.name + '#' + g.num), roster: (t.roster || []).map(r => r.n), gp: X.teamStats(T).gp, hash: location.hash }; }""")
    ok(r['tGames'] == 4 and r['cGames'] == 1, 'Royals U11 now has 4 games, the copy keeps only the unticked one (%s)' % r)
    ok(r['m1gl'] == ['gT'] and r['m1net'] == 'gT', 'Sam #30 on the copy became the same Sam #30 on Royals U11')
    ok(r['m2gl'] == ['gC2'] and 'Ava#1' in r['goalies'] and r['goalies'].count('Sam#30') == 1, 'a goalie only the copy had (Ava #1) came along, no duplicate Sam')
    ok(r['roster'] == ['9'], 'player numbers came along')
    ok(r['regents'] == 1, 'the two Regents opponents became one')
    ok(r['lazers'] == 2, 'the Lazers from the unmoved game stay separate (nothing moved against them)')
    ok(r['gp'] == 4, 'season stats for Royals U11 count 4 games')
    ok(r['hash'].endswith(pg.evaluate('window.__T')), 'it opens Royals U11 afterwards')
    ok(pg.locator('.toast', has_text='Moved 2 games').count() >= 1, 'shows Moved 2 games')
    # move the last one too: the empty copy can be deleted
    pg.evaluate("window.__shotTracker.go('team', window.__C)"); pg.wait_for_timeout(300)
    pg.locator('button[data-move-games]').click(); pg.wait_for_selector('[data-move-game]', timeout=5000)
    pg.locator(f'[data-move-game="{dup}"]').click(); pg.locator('button[data-move-go]').click()
    pg.get_by_role('button', name='Move', exact=True).click(); pg.wait_for_timeout(500)
    ok(pg.get_by_role('button', name='Delete team', exact=True).count() >= 1, 'when the copy is empty it offers to delete it')
    pg.get_by_role('button', name='Delete team', exact=True).last.click(); pg.wait_for_timeout(400)
    ok(pg.evaluate("() => !window.__shotTracker.S.teams.some(t => t.id === window.__C)"), 'the empty copy is deleted')
    ok(pg.evaluate("() => window.__shotTracker.S.games.filter(g => g.a === window.__T || g.b === window.__T).length") == 5, 'all 5 games are on Royals U11')
    tid = pg.evaluate("window.__T"); pg.wait_for_timeout(300); pg.reload(); pg.wait_for_selector('nav.tabs', timeout=15000)
    ok(pg.evaluate("t => window.__shotTracker.S.games.filter(g => g.a === t || g.b === t).length", tid) == 5, 'still 5 after a reload')
    ok(not errs, 'no page errors %s' % errs[:2])
    b.close(); return res

if __name__ == '__main__':
    bad = 0
    with sync_playwright() as p:
        for path in sys.argv[1:]:
            for w, hgt, mob in ((390, 844, True), (1280, 800, False)):
                r = run(path, p, w, hgt, mob); f = [x for x in r if x.startswith('FAIL')]; bad += len(f)
                print(path, w, 'pass', len(r) - len(f), 'fail', len(f)); [print('  ' + x) for x in f]
    sys.exit(1 if bad else 0)
