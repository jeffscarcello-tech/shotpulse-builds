"""Browser test (v99 / hotfix26): shared-team links survive an old copy of the app saving its settings over the newer ones,
come back after a reload from the safety slot (st.shares), are only dropped on purpose (Leave), and a team marked shared
(T.shared) whose link is gone shows "Not connected to the shared team" instead of "Share this team". A small stand-in
answers /api/space. Usage: python3 -I test_share_links.py BUNDLE.json [more]"""
import json, sys, urllib.parse, time
from playwright.sync_api import sync_playwright

SID, KEY = 'MS3P8NPXDZ', 'a' * 32

def run(path, p, w, hgt, mobile):
    d = json.load(open(path, encoding='utf-8')); res = []; acct = 'Acct.statsOpen' in d['html']
    ok = lambda c, m: res.append(('PASS ' if c else 'FAIL ') + m)
    b = p.chromium.launch(args=['--no-sandbox'])
    ctx = b.new_context(viewport={'width': w, 'height': hgt}, is_mobile=mobile, has_touch=mobile, service_workers='block')
    calls = []
    def route(r):
        u = urllib.parse.urlparse(r.request.url)
        if u.path in ('/', '/index.html'): return r.fulfill(status=200, content_type='text/html; charset=utf-8', body=d['html'])
        if u.path == '/sw.js': return r.fulfill(status=200, content_type='text/javascript', body=d['sw'])
        if u.path.startswith('/api/space'):
            calls.append(u.path)
            if u.path == '/api/space': return r.fulfill(status=200, content_type='application/json', body=json.dumps({ 'sid': 'NEWSPACE22', 'key': 'b' * 32 }))
            if u.path.endswith('/sync'):
                body = json.loads(r.request.post_data or '{}'); tid = None
                for c in body.get('changes', []):
                    if c.get('k') == 't' and c.get('d', {}).get('mine'): tid = c['id']
                return r.fulfill(status=200, content_type='application/json', body=json.dumps({ 'role': 'owner', 'seq': 5, 'more': False, 'recs': [] }))
            if u.path.endswith('/leave'): return r.fulfill(status=200, content_type='application/json', body='{"ok":true}')
            if u.path.endswith('/invite'): return r.fulfill(status=200, content_type='application/json', body=json.dumps({ 'code': 'ABCDEFGHJKMNPQRS', 'exp': int(time.time() * 1000) + 6e8, 'role': 'edit', 'uses': 1 }))
            if u.path.endswith('/members'): return r.fulfill(status=200, content_type='application/json', body='{"members":[],"invites":[]}')
            return r.fulfill(status=200, content_type='application/json', body='{}')
        if u.path.startswith('/api/'): return r.fulfill(status=404, content_type='application/json', body='{}')
        return r.fulfill(status=404, body='')
    ctx.route('**/*', route)
    pg = ctx.new_page(); errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto('http://shotpulse.test/'); pg.wait_for_selector('nav.tabs', timeout=15000)
    tid = pg.evaluate("""([sid, key, acct]) => { const X = window.__shotTracker, S = X.S; S.teams = []; S.games = [];
      const t = X.newTeam({ name: 'Thrashers Blue', mine: true, sport: 'hockey' }); S.teams.push(t);
      if (acct) S.settings.acct = { plans: [{ id: 'P1', state: 'active', kind: 'season', tid: t.id, exp: Date.now() + 9e9 }] };
      S.settings.shares = [{ sid, key, tid: t.id, role: 'owner', v2: true, since: 0, hashes: {}, u: {}, ts: 0 }];
      localStorage.setItem('st.teams', JSON.stringify(S.teams)); localStorage.setItem('st.settings', JSON.stringify(S.settings)); return t.id; }""", [SID, KEY, acct])
    pg.reload(); pg.wait_for_selector('nav.tabs', timeout=15000); pg.wait_for_timeout(2500)
    st = pg.evaluate("() => ({ slot: JSON.parse(localStorage.getItem('st.shares') || 'null'), teams: JSON.parse(localStorage.getItem('st.teams') || '[]') })")
    ok(st['slot'] and any(c['sid'] == SID for c in st['slot']['list']), 'the safety slot holds the link after a save')
    ok(any(t.get('shared') == SID for t in st['teams']), 'the team is marked shared (T.shared) so every phone knows')
    # an old copy of the app writes its settings without the links (what happened to Jeff's phone)
    pg.evaluate("() => { const s = JSON.parse(localStorage.getItem('st.settings')); s.shares = []; localStorage.setItem('st.settings', JSON.stringify(s)); }")
    pg.reload(); pg.wait_for_selector('nav.tabs', timeout=15000); pg.wait_for_timeout(800)
    ok(pg.evaluate("sid => (window.__shotTracker.S.settings.shares || []).some(c => c.sid === sid)", SID), 'after an old copy wiped the links, they come back on the next start')
    pg.evaluate("t => window.__shotTracker.go('team', t)", tid); pg.wait_for_timeout(500)
    ok('you are the owner' in pg.locator('[data-sharecard]').inner_text().lower(), 'team page shows "Sharing · you are the owner" again')
    ok(pg.evaluate("sid => JSON.parse(localStorage.getItem('st.settings')).shares.some(c => c.sid === sid)", SID), 'and the settings on the phone have it again')
    # a second open copy (old tab) saves over it while this one is open
    pg2 = ctx.new_page(); pg2.goto('http://shotpulse.test/'); pg2.wait_for_selector('nav.tabs', timeout=15000)
    pg2.evaluate("() => { const s = JSON.parse(localStorage.getItem('st.settings')); s.shares = []; localStorage.setItem('st.settings', JSON.stringify(s)); }")
    pg.wait_for_timeout(600)
    pg.evaluate("() => { const S = window.__shotTracker.S; S.settings.sideways = !S.settings.sideways; window.__shotTracker.render(true); }")
    pg.locator('[data-sharecard]').scroll_into_view_if_needed(); pg.wait_for_timeout(200)
    pg.evaluate("() => window.dispatchEvent(new Event('online'))"); pg.wait_for_timeout(1500)
    ok(pg.evaluate("sid => JSON.parse(localStorage.getItem('st.settings')).shares.some(c => c.sid === sid)", SID), 'an old tab saving over the settings does not lose the link')
    pg2.close()
    # deliberately leaving drops it for good
    pg.evaluate("""([tid, sid]) => { const S = window.__shotTracker.S; S.settings.shares = [{ sid, mid: 'ABCDEFGHJK', tok: 'c'.repeat(32), tid, role: 'edit', v2: true, since: 0, hashes: {}, u: {}, ts: 0 }]; }""", [tid, SID])
    pg.evaluate("t => window.__shotTracker.Share.leave(t)", tid); pg.wait_for_timeout(500)
    pg.reload(); pg.wait_for_selector('nav.tabs', timeout=15000); pg.wait_for_timeout(500)
    ok(not pg.evaluate("sid => (window.__shotTracker.S.settings.shares || []).some(c => c.sid === sid)", SID), 'after Leave the link stays gone (not brought back)')
    pg.evaluate("t => window.__shotTracker.go('team', t)", tid); pg.wait_for_timeout(400)
    card = pg.locator('[data-sharecard]').inner_text()
    ok('Share with parents' in card or 'SHARE WITH PARENTS' in card.upper(), 'after Leave the team is a normal unshared team again (%s)' % card[:40])
    # a team marked shared whose link is gone: warning, not "Share this team"
    pg.evaluate("""t => { const S = window.__shotTracker.S; S.settings.shares = []; localStorage.removeItem('st.shares'); const T = S.teams.find(x => x.id === t); T.shared = 'MS3P8NPXDZ';
      localStorage.setItem('st.teams', JSON.stringify(S.teams)); localStorage.setItem('st.settings', JSON.stringify(S.settings)); }""", tid)
    pg.reload(); pg.wait_for_selector('nav.tabs', timeout=15000); pg.evaluate("t => window.__shotTracker.go('team', t)", tid); pg.wait_for_timeout(500)
    card = pg.locator('[data-sharecard]')
    ok(card.locator('[data-lostlink]').count() == 1 and 'Not connected' in card.inner_text().replace('NOT CONNECTED', 'Not connected'), 'a shared team without its link says "Not connected to the shared team"')
    ok(card.locator('[data-share]').count() == 0, 'it does not offer the plain "Share this team" button')
    card.locator('[data-relink]').click(); pg.wait_for_timeout(400)
    ok(pg.locator('.sheet input[placeholder="Paste the invite link"]').count() == 1, '"I have an invite link" opens the join window')
    pg.keyboard.press('Escape'); pg.evaluate("() => document.querySelectorAll('.scrim').forEach(x => x.remove())")
    pg.locator('[data-sharecard] [data-share-anyway]').click(); pg.get_by_role('button', name='Start new', exact=True).click(); pg.wait_for_timeout(1200)
    ok(pg.evaluate("() => (window.__shotTracker.S.settings.shares || []).some(c => c.sid === 'NEWSPACE22')"), '"Start a separate shared team" (after a warning) still works')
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
