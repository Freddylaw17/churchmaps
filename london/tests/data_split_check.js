#!/usr/bin/env node
/* The map page downloads a short form of each church first and the rest when a card is opened
   (scripts/build.py writes both). This check puts the two parts together again and compares them
   with data/churches.json, field by field, and works out the accounts figures a second way.
   Run from london/: node tests/data_split_check.js   No packages needed. */
const fs = require('fs'), path = require('path'), vm = require('vm');
const ROOT = path.join(__dirname, '..'), read = f => fs.readFileSync(path.join(ROOT, f), 'utf8');
const fails = [], check = (ok, t) => { console.log((ok ? '  ok   ' : '  FAIL ') + t); if (!ok) fails.push(t); };
const src = JSON.parse(read('data/churches.json')), wards = JSON.parse(read('data/wards.json')), html = read('index.html');
const build = read('scripts/build.py');
const hidden = JSON.parse(build.match(/NOT_ON_PAGE = (\[[^\]]*\])/)[1]), flags = JSON.parse(build.match(/FLAGS = (\[[^\]]*\])/)[1]);

const ctx = {window: {}}; vm.createContext(ctx);
vm.runInContext(read('data/js/churches.js') + read('data/js/wards.js') + ';globalThis.D=DATA;globalThis.W=WD;globalThis.P=FHPEER;globalThis.V=DETV;globalThis.U=LDU', ctx);
const first = new Map(ctx.D.map(d => [d.n, d])), rest = new Map(), files = fs.readdirSync(path.join(ROOT, 'data/js/church'));
let where = 0; const slug = b => b.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
const home = new Map(src.map(c => [c.n, slug(c.borough) + '.js']));
for (const f of files) { ctx.LDD = (b, k, w, r) => ctx.U(k, w, r).forEach(x => { rest.set(x.n, x); if (home.get(x.n) !== f) where++; }); vm.runInContext(read('data/js/church/' + f), ctx); }

check(first.size === src.length && rest.size === src.length, `every church is in both parts (${src.length})`);
check(where === 0, `each card is in the file the page looks in (${files.length} files)`);
const bad = [];
for (const c of src) {
  const a = first.get(c.n), b = rest.get(c.n), all = {...a, ...b};
  for (const k in c) if (!hidden.includes(k) && c[k] !== null && JSON.stringify(all[k]) !== JSON.stringify(c[k]) && !(flags.includes(k) && !c[k])) bad.push(c.n + '.' + k);
  for (const k of flags) if (!!a[k] !== !!c[k]) bad.push(c.n + '.' + k + ' flag');
  for (const k in all) if (!(k in c) && !['growth', 'fhb'].includes(k)) bad.push(c.n + '.' + k + ' extra');
}
check(bad.length === 0, 'the two parts together equal data/churches.json' + (bad.length ? ': ' + bad.slice(0, 5).join(', ') : ''));
const flat = a => JSON.stringify(a.map(w => Object.entries(w).sort((x, y) => x[0] < y[0] ? -1 : 1)));
check(flat(ctx.W) === flat(wards), `the ward figures equal data/wards.json (${wards.length})`);

/* the page's own accounts function, run on the full records */
const take = re => { const m = html.match(re); if (!m) throw new Error('not found in index.html: ' + re); return m[0]; };
const calc = vm.runInNewContext(take(/const FHB=.*\n/) + take(/function fhCalc[\s\S]*?\n return [^\n]*\n/) + take(/const BANDS=.*\n/) + take(/const NOACC=.*\n/) + ';({FHB,fhCalc,BANDS,NOACC,ZERO})');
const near = (a, b) => (a == null && b == null) || Math.abs(a - b) <= 1e-9 * Math.max(1, Math.abs(b)), wrong = [], groups = {};
for (const c of src) {
  const h = c.history || [], g = h.length >= 2 && h[0].spend > 0 ? h[h.length - 1].spend / h[0].spend - 1 : null, a = first.get(c.n), f = calc.fhCalc(c);
  if (!near(a.growth, g)) wrong.push(c.n + ' growth');
  const lab = !f || f.m == null ? (c.src === 'cc' ? 'Not enough accounts history' : undefined) : (calc.FHB.find(b => f.m >= b[1] && f.m < b[2]) || calc.FHB[2])[0];
  if (a.fhb !== lab) wrong.push(c.n + ' result');
  const band = c.scope === calc.NOACC ? calc.NOACC : !c.spend ? calc.ZERO : (calc.BANDS.find(b => c.spend >= b[1] && c.spend < b[2]) || [calc.ZERO])[0];
  if (f && f.n >= 3 && f.m != null) (groups[band] = groups[band] || []).push(f);
}
const med = a => { a = a.filter(x => x != null).sort((x, y) => x - y); return a.length ? a[Math.floor(a.length / 2)] : null; };
for (const [b, a] of Object.entries(groups)) { const p = ctx.P[b]; if (!p || p.n !== a.length || !near(p.m, med(a.map(x => x.m))) || !near(p.res, med(a.map(x => x.res))) || p.rn !== a.filter(x => x.res != null).length) wrong.push('peers ' + b); }
check(wrong.length === 0, 'spending trend, five-year result and similar-size figures match the accounts' + (wrong.length ? ': ' + wrong.slice(0, 5).join(', ') : ''));
const size = fs.statSync(path.join(ROOT, 'data/js/churches.js')).size;
check(size < 2e6, `the first church download stays under 2 MB (${(size / 1e6).toFixed(2)} MB)`);
if (fails.length) process.exit(1);
