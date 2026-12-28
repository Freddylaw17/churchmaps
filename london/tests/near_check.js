// Finding churches near a place: postcode search, "Churches near me", whole-district matching and privacy.
// Run from london/: node tests/near_check.js [desktop|phone]   (no word: both, one after the other)
const http = require('http'), fs = require('fs'), path = require('path');
const { chromium } = require('playwright');
const ROOT = path.resolve(__dirname, '..');
const TYPE = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.json': 'application/json', '.css': 'text/css' };
const index = JSON.parse(fs.readFileSync(ROOT + '/data/postcodes/index.json', 'utf8'));
let fail = 0; const ok = (c, m) => { console.log((c ? 'ok   ' : 'FAIL ') + m); if (!c) fail++; };

// 1. the postcode files
let n = 0; for (const d of index.districts) for (const [k, v] of Object.entries(JSON.parse(fs.readFileSync(`${ROOT}/data/postcodes/${d}.json`, 'utf8')))) {
  n++; if (!/^\d[A-Z]{2}$/.test(k) || !(v[0] > 512000 && v[0] < 518000 && v[1] > -6000 && v[1] < 4000)) { ok(false, `bad entry ${d} ${k}`); break; } }
ok(n === index.postcodes && n > 150000, `${n.toLocaleString()} postcodes in ${index.districts.length} files, as the index says`);
const dist = (a, b, c, d) => { const r = Math.PI / 180; const h = Math.sin((c - a) * r / 2) ** 2 + Math.cos(a * r) * Math.cos(c * r) * Math.sin((d - b) * r / 2) ** 2; return 12742000 * Math.asin(Math.sqrt(h)); };

(async () => {
  const srv = http.createServer((q, r) => { const f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0]).replace(/\/$/, '/index.html')); if (!f.startsWith(ROOT) || !fs.existsSync(f)) { r.writeHead(404); return r.end(); } r.writeHead(200, { 'content-type': TYPE[path.extname(f)] || 'application/octet-stream' }); fs.createReadStream(f).pipe(r); }).listen(0);
  const base = `http://127.0.0.1:${srv.address().port}/`; const b = await chromium.launch();
  const open = async o => { const c = await b.newContext({ viewport: { width: 1280, height: 800 }, ...o }); const p = await c.newPage(); p.sent = []; p.errs = []; p.on('request', r => p.sent.push(r.url())); p.on('pageerror', e => p.errs.push(e.message));
    await p.route(u => !u.href.startsWith(base), r => r.abort()); await p.goto(base); await p.waitForSelector('#nearme'); await p.waitForSelector('#list .item'); return p; };
  const type = async (p, q) => { await p.fill('#q', q); await p.waitForTimeout(350); };
  const near = p => p.evaluate(() => ({ sort: S.sort, on: !!S.geo, rows: S.rows.slice(0, 10).map(d => [d.n, d._gd]), all: S.rows.length, noplace: S.rows.filter(d => !d.pc).length, first: (document.querySelector('#list .item .sub') || {}).innerText, hash: location.hash }));

  const part = process.argv[2], shot = process.env.SHOT;
  if (part !== 'phone') {
  const p = await open();
  // 2. whole districts
  for (const [q, re] of [['SE1', /^SE1( |$)/], ['N1', /^N1( |$)/], ['E2 0', /^E2 0/]]) { await type(p, q);
    const r = await p.evaluate(() => S.rows.map(d => [d.postcode, d._t])); const own = r.filter(x => re.test(x[0] || '')).length; const other = r.filter(x => !re.test(x[0] || '') && !new RegExp('\\b' + q.toLowerCase() + (q.includes(' ') ? '' : '\\b')).test(x[1])).length;
    const want = await p.evaluate(s => DATA.filter(d => new RegExp(s).test(d.postcode || '')).length, re.source);
    ok(own === want && other === 0 && own > 0, `"${q}" finds all ${want} of its churches (${r.length} listed), none from other districts`); }
  await type(p, 'baptist se1'); ok(await p.evaluate(() => S.rows.length > 0 && S.rows.every(d => /\bse1\b/.test(d._t))), '"baptist se1" keeps both words');

  // 3. ten nearest, against a separate calculation, for postcodes across London
  const pick = ['SE1 9DA', 'EN4 9HE']; let i = 0;
  for (const d of index.districts) if (i++ % 80 === 7) { const f = JSON.parse(fs.readFileSync(`${ROOT}/data/postcodes/${d}.json`)); const k = Object.keys(f); pick.push(d + ' ' + k[k.length >> 1]); }
  let good = 0, tried = 0, slow = 0; for (const q of pick) { const [o, u] = q.split(' '); const f = `${ROOT}/data/postcodes/${o}.json`; const c = fs.existsSync(f) && JSON.parse(fs.readFileSync(f))[u]; if (!c) { console.log('     (not a live postcode, skipped: ' + q + ')'); continue; } tried++;
    await type(p, q.toLowerCase().replace(' ', tried % 2 ? '' : ' ')); const t0 = Date.now(); await p.press('#q', 'Enter'); await p.waitForFunction(l => S.geo && S.geo.label === l, q, { timeout: 5000 }).catch(() => {}); slow = Math.max(slow, Date.now() - t0);
    const got = await near(p); const want = await p.evaluate(() => DATA.filter(d => d.pc).map(d => [d.n, d.lat, d.lon])); const w = want.map(x => dist(c[0] / 1e4, c[1] / 1e4, x[1], x[2])).sort((a, z) => a - z).slice(0, 10);
    if (got.on && got.rows.length === 10 && got.noplace === 0 && got.rows.every((r, j) => Math.abs(r[1] - w[j]) < 1 + w[j] * .002)) good++; else console.log('     ', q, JSON.stringify(got.rows.slice(0, 3)), w.slice(0, 3)); }
  ok(tried > 4 && good === tried, `${good} of ${tried} postcodes list the ten nearest churches in the right order (slowest ${slow} ms)`);
  const st = await near(p); ok(/^\d[\d.]* k?m ·/.test(st.first), `distance shown first on each row ("${st.first}")`);
  const marks = () => p.evaluate(() => [...document.querySelectorAll('.sg9no')].map(e => e.title).join('; ').split(/; (?=\d+\. )/).length);
  ok(await marks() === 10, 'the ten nearest are numbered on the map');
  await p.evaluate(() => { S.f.dg = ''; const f = [...document.querySelectorAll('#fgroups select')].find(s => [...s.options].some(o => o.value === 'Baptist')); f.value = 'Baptist'; f.dispatchEvent(new Event('change', { bubbles: true })); });
  const bap = await p.evaluate(() => ({ on: !!S.geo, order: S.rows.every((d, i, a) => !i || a[i - 1]._gd <= d._gd), n: S.rows.length })); ok(bap.on && bap.order && bap.n > 100 && bap.n < 600 && await marks() === 10, `"near" works with a filter: ${bap.n} Baptist churches, nearest first`);
  const menu = await p.evaluate(async () => { const s = document.querySelector('#fgroups select[data-f="bor"]'), sum = () => [...s.options].reduce((n, o) => n + (+(o.textContent.match(/\((\d+)\)$/) || [])[1] || 0), 0); const d = document.querySelector('#filters'); d.open = false; await new Promise(r => setTimeout(r, 50)); update(); d.open = true; await new Promise(r => setTimeout(r, 100)); const n = sum(); d.open = false; return [n, S.rows.length]; });
  ok(menu[0] === menu[1], `menus are up to date when "More filters" is opened (${menu})`);
  await p.evaluate(() => document.querySelector('[data-sg9x]').click()); await p.waitForTimeout(200); ok(await p.evaluate(() => !S.geo && S.sort === 'name' && !document.querySelector('#sort [value=near]')), '"All London" goes back to the full list in name order');
  await type(p, 'SE1 9ZZ'); await p.press('#q', 'Enter'); await p.waitForTimeout(400); ok(/not a current London postcode/.test(await p.innerText('.sg9toast')), 'an unknown postcode says so');
  await type(p, 'SE1 9DA'); await p.waitForTimeout(2200); await type(p, 'se19da'); await p.waitForTimeout(2200); await type(p, 'baptist'); await p.waitForTimeout(2200);
  const stats = await p.evaluate(() => (window.dataLayer || []).map(a => JSON.stringify([...a])).filter(x => /"search"/.test(x)).join(' '));
  ok(/"SE1"/i.test(stats) && /baptist/.test(stats) && !/9DA/i.test(stats), 'visitor statistics get the district only, not the full postcode');
  ok(!p.sent.some(u => /9DA/i.test(u)), 'a full postcode is never sent in a request'); ok(!p.errs.length, 'no script errors ' + p.errs.join(' | '));
  if (shot) { await type(p, 'SE1 9DA'); await p.screenshot({ path: shot + '/near_type.png' }); await p.press('#q', 'Enter'); await p.waitForTimeout(1500); await p.screenshot({ path: shot + '/near_desktop.png' }); }
  }
  if (part !== 'desktop') {

  // 4. near me, on a phone
  const phone = { viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true };
  const here = { latitude: 51.4613, longitude: -0.1156, accuracy: 30 };
  const m = await open({ ...phone, geolocation: here, permissions: ['geolocation'] });
  const box = await (await m.$('#nearme')).boundingBox(); ok(box.height >= 44 && box.x >= 0 && box.x + box.width <= 390, `button is ${Math.round(box.width)} by ${Math.round(box.height)} px on a phone`);
  await m.tap('#nearme'); await m.waitForFunction(() => S.geo, null, { timeout: 5000 }); await m.waitForTimeout(600); if (shot) { await m.waitForTimeout(900); await m.screenshot({ path: shot + '/near_phone.png' }); } const g = await near(m);
  ok(g.rows.length === 10 && g.rows[0][1] < 1500, `near me: nearest church ${Math.round(g.rows[0][1])} m away`);
  await m.evaluate(() => { map.getContainer().dispatchEvent(new Event('pointerdown')); map.panBy([40, 40], { animate: false }); }); await m.waitForTimeout(500);
  const v = await m.evaluate(() => { const h = location.hash; if (!h) return ''; const AL = '0123456789abcdefghijklmnopqrstuv'; let o = '', v = 0, n = 0; for (const c of h.slice(3)) { v = (v << 5) | AL.indexOf(c); n += 5; if (n >= 8) { o += String.fromCharCode((v >>> (n - 8)) & 255); n -= 8; v &= (1 << n) - 1; } } return o; });
  ok(!/"m"|near|51\.4|your location/.test(v), 'the visitor\'s place is not kept in the page link' + (v ? ' ' + v : ''));
  ok(!m.sent.some(u => /51\.46|0\.115/.test(u)), 'the visitor\'s location is not sent in a request'); ok(!m.errs.length, 'no script errors on a phone ' + m.errs.join(' | '));
  const far = await open({ ...phone, geolocation: { latitude: 53.48, longitude: -2.24 }, permissions: ['geolocation'] }); await far.tap('#nearme'); await far.waitForTimeout(500); ok(/outside London/.test(await far.innerText('.sg9toast')), 'a visitor outside London is told so');
  const no = await open({ ...phone, permissions: [] }); await no.tap('#nearme'); await no.waitForSelector('.sg9toast', { timeout: 14000 }); ok(/Type your postcode/.test(await no.innerText('.sg9toast')), 'refusing location offers the postcode instead');
  }
  await b.close(); srv.close(); console.log(fail ? `${fail} failed` : 'near search: all checks passed'); process.exit(fail ? 1 : 0);
})();
