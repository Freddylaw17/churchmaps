#!/usr/bin/env node
/* Map layout check (28 Dec 2026). Opens the map on a phone and a desktop screen and fails if:
   - phone: the map is under about half the screen, anything covers it at the start, the one-line colour key is missing,
     a card is not a full-width panel at the bottom, or a control in the main panels is under 44 px;
   - desktop: the legend or an open card hides part of London, or the search box is not above the filters;
   - the list does not start in name order, or an old shared link with its own order stops working;
   - church card details are downloaded before a card is opened, do not arrive after, or a failed download gives no message.
   Run from london/: node tests/map_layout_check.js   (needs: npm i --no-save playwright) */
const {chromium, devices} = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const ROOT = path.resolve(__dirname, '..');
const T = {html: 'text/html; charset=utf-8', js: 'text/javascript', json: 'application/json', css: 'text/css'};
const srv = http.createServer((q, r) => { let p = decodeURIComponent(q.url.split('?')[0]); if (p.endsWith('/')) p += 'index.html';
  const f = path.join(ROOT, p); if (!f.startsWith(ROOT) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); return r.end(); }
  r.writeHead(200, {'content-type': T[f.split('.').pop()] || 'application/octet-stream'}); fs.createReadStream(f).pipe(r); });
let fails = 0; const check = (ok, t) => { console.log((ok ? '  ok   ' : '  FAIL ') + t); if (!ok) fails++; };

srv.listen(0, '127.0.0.1', async () => {
  const base = 'http://127.0.0.1:' + srv.address().port + '/', b = await chromium.launch();
  const open = async (opt, hash = '') => { const c = await b.newContext(opt), p = await c.newPage(), errs = [], cards = [];
    await p.route('**/*', r => r.request().url().startsWith('http://127.0.0.1') ? r.continue() : r.abort());
    p.on('pageerror', e => errs.push(String(e))); p.on('request', r => { if (/js\/church\//.test(r.url())) cards.push(r.url()); });
    await p.goto(base + hash); await p.waitForFunction(() => window.UXleg && !__boot); await p.waitForTimeout(1500); return {c, p, errs, cards}; };
  /* does any corner point of a borough lie under this element, or outside the map? */
  const covered = (p, sel) => p.evaluate(sel => { const m = map.getContainer().getBoundingClientRect(), e = sel && document.querySelector(sel), r = e && e.getClientRects().length ? e.getBoundingClientRect() : null;
    let n = 0; EDGE.forEach(x => { const q = map.latLngToContainerPoint(x), X = q.x + m.left, Y = q.y + m.top; if (sel ? r && X > r.left && X < r.right && Y > r.top && Y < r.bottom : X < m.left || X > m.right || Y < m.top || Y > m.bottom) n++; }); return n; }, sel);

  console.log('phone');
  let {c, p, errs, cards} = await open({...devices['iPhone 13'], defaultBrowserType: undefined});
  const m = await p.evaluate(() => { const r = q => document.querySelector(q).getBoundingClientRect(), k = document.querySelector('#ckey'); return {map: r('#map').height / innerHeight, bar: r('#b10bar').bottom <= innerHeight, top: Math.round(r('#map').top), px: Math.round(r('#map').height), vh: innerHeight, zh: getComputedStyle(document.querySelector('.uxzh')).display, key: k.innerText.replace(/\s+/g, ' '), sw: k.querySelectorAll('u').length, kt: r('#ckey').top >= r('#map').bottom, note: document.querySelector('#zoomnote').innerText}; });
  check(m.map >= .48 && m.bar, /* web fonts are blocked here; the wider stand-in font makes the header one line taller than readers see */  `the map takes ${(m.map * 100).toFixed(0)}% of the screen (${m.px} of ${m.vh} px, from ${m.top}) and its buttons still fit under it`);
  check(m.zh === 'none' && /Zoom in/.test(m.note), 'the "zoom in" message is under the map, not on it');
  check(m.kt && m.sw >= 5 && /Church Presence Gap Index Lower Higher/.test(m.key), `one line under the map explains the colours (${m.key})`);
  const small = () => p.evaluate(() => [...document.querySelectorAll('.side button,.side select,.side summary,.side input[type=search],#b10bar button,.views button,#uxcopy,.leaflet-control-zoom a,#card button')].filter(e => { const r = e.getBoundingClientRect(); return r.width > 1 && r.height > 1 && (r.height < 43.5 || r.width < 43.5); }).map(e => (e.id || e.className || e.tagName) + ' ' + (e.textContent || '').trim().slice(0, 20)));
  for (const k of ['c', 'w', 'x']) { await p.evaluate(k => uxPanel(k), k); const s = await small(); check(!s.length, `controls are at least 44 px (panel ${k})` + (s.length ? ': ' + s.slice(0, 4).join('; ') : '')); }
  await p.evaluate(() => { uxPanel('c'); scrollTo(0, 1500); }); await p.waitForTimeout(200);
  const y0 = await p.evaluate(() => scrollY); check(cards.length === 0, 'no card details are downloaded before a card is opened');
  const pick = await p.evaluate(() => { const e = [...document.querySelectorAll('#list .item')].find(e => { const r = e.getBoundingClientRect(); return r.top > 150 && r.bottom < innerHeight; }); return e.dataset.n; });
  await p.locator(`#list .item[data-n="${pick}"]`).click(); await p.waitForTimeout(1500);
  const s = await p.evaluate(() => { const r = document.querySelector('#card').getBoundingClientRect(), t = document.querySelector('.topbar').getBoundingClientRect().bottom, mr = document.querySelector('#map').getBoundingClientRect(), d = DATA.find(x => x.n === S.sel), q = map.latLngToContainerPoint(d._ll || [d.lat, d.lon]);
    return {full: r.left <= 0 && r.right >= innerWidth && Math.abs(r.bottom - innerHeight) < 1, h: r.height / innerHeight, seen: q.y + mr.top > t && q.y + mr.top < r.top, wait: !!document.querySelector('#cardwait'), all: d._full, go: !!document.querySelector('#card .uxgo')}; });
  check(s.full && s.h > .3 && s.h < .6, `a card is a full-width panel at the bottom (${(s.h * 100).toFixed(0)}% of the screen)`);
  check(s.seen, 'the church stays in view above the panel');
  check(cards.length === 1 && s.all && !s.wait && s.go, 'the rest of the card arrives, from one borough file');
  { const x = await small(); check(!x.length, 'controls on the card are at least 44 px' + (x.length ? ': ' + x.slice(0, 4).join('; ') : '')); }
  await p.locator('#card .close').click(); await p.waitForTimeout(300);
  check(Math.abs(await p.evaluate(() => scrollY) - y0) < 5, 'closing the card returns to the same place in the list');
  check(!errs.length, 'no JavaScript errors' + (errs[0] || '')); await c.close();

  for (const vp of [{width: 1440, height: 900}, {width: 1280, height: 720}]) {
    console.log(`desktop ${vp.width}`);
    ({c, p, errs, cards} = await open({viewport: vp}));
    check(await covered(p, '#wlegend') === 0 && await covered(p, '.uxzh') === 0 && await covered(p) === 0, 'all of London is in view, with nothing under the legend');
    const o = await p.evaluate(() => { const t = q => document.querySelector(q).getBoundingClientRect().top; return {q: t('#q') < t('#uxmain'), sort: document.querySelector('#sort').value, first: S.rows.slice(0, 300).map(d => d._az), tab: document.querySelector('#vTable').textContent.trim()}; });
    check(o.q, 'the search box is above the filters');
    check(o.sort === 'name' && o.first.every((x, i) => !i || o.first[i - 1].localeCompare(x, 'en-GB', {numeric: true}) <= 0), `the list starts in name order (${o.first[0]})`);
    check(o.tab === 'Compare table', '"Compare table" has one space');
    await p.evaluate(() => wardCard(WD[0].c)); await p.waitForTimeout(900);
    check(await covered(p) === 0 && await covered(p, '#card') === 0 && await covered(p, '#wlegend') === 0, 'with a card open, all of London is still in view');
    await p.locator('#card .close').click(); await p.waitForTimeout(600);
    check(await covered(p) === 0 && await covered(p, '#wlegend') === 0 && await p.evaluate(() => !document.querySelector('#uxleg').classList.contains('uxleg-off')), 'closing it brings the legend back, clear of London');
    check(!errs.length, 'no JavaScript errors' + (errs[0] || '')); await c.close();
  }

  console.log('data on demand');
  ({c, p, errs, cards} = await open({viewport: {width: 1440, height: 900}, acceptDownloads: true}));
  await p.evaluate(() => { S.f = {bor: 'Croydon'}; update(); });
  const [dl] = await Promise.all([p.waitForEvent('download'), p.locator('.listhead .xbtn[data-x=csv]').click()]);
  const csv = fs.readFileSync(await dl.path(), 'utf8'), src = JSON.parse(fs.readFileSync(path.join(ROOT, 'data/churches.json'))).filter(d => d.borough === 'Croydon');
  const web = src.find(d => d.website && d.phone);
  check(cards.length === 1 && csv.includes(web.website) && csv.includes(web.phone), `CSV of a list holds the full records (${src.length} churches in Croydon)`);
  await p.route('**/js/church/barnet.js*', r => r.abort());
  await p.evaluate(() => select(DATA.find(d => d.borough === 'Barnet').n)); await p.waitForTimeout(600);
  const w = await p.evaluate(() => document.querySelector('#cardwait').innerText); await p.unroute('**/js/church/barnet.js*');
  await p.locator('#cardwait button').click(); await p.waitForTimeout(800);
  check(/did not load/.test(w) && await p.evaluate(() => !document.querySelector('#cardwait') && !!document.querySelector('#card .uxgo')), 'a failed download says so, and "Try again" works');
  await p.evaluate(() => { const s = document.querySelector('#sort'); s.value = 'spend'; s.dispatchEvent(new Event('change', {bubbles: true})); document.querySelector('#card .close').click(); }); await p.waitForFunction(() => location.hash && UX.snap().o === 'spend' && !UX.snap().n && location.hash === '#v-' + UX.enc(JSON.stringify(UX.snap())), null, {timeout: 15000});
  const link = await p.evaluate(() => location.hash); await c.close();
  ({c, p, errs} = await open({viewport: {width: 1440, height: 900}}, link));
  check(await p.evaluate(() => S.sort === 'spend' && S.rows[0].rank === Math.min(...S.rows.map(d => d.rank || 1e9))), 'a shared link keeps its own order'); await c.close();
  await b.close(); srv.close(); console.log(fails ? `\n${fails} check(s) failed` : '\nAll map layout checks passed.'); process.exit(fails ? 1 : 0);
});
