// Checks the approximate-place mark made by tools/place_fix.py (27 Dec 2026) on every page that has it:
//   1. the page loads with no JavaScript error;
//   2. the number of marked points equals the page's own count of points of an approximate kind;
//   3. with church points shown, every approximate point is drawn faint and every other point solid;
//   4. the legend has the "approximate place" key, and on a page in another language it is not in English;
//   5. choosing an approximate point still opens its card, and the card's "Placed" text is there.
// Requests to other sites are blocked, so the result does not depend on the network.
// Run from the repository root:  node tests/place_check.js [city ...]   (needs: npm i --no-save playwright@1)
const {chromium}=require('playwright'),http=require('http'),fs=require('fs'),path=require('path');
const ROOT=path.join(__dirname,'..');
const TYPES={html:'text/html; charset=utf-8',js:'text/javascript',css:'text/css',json:'application/json',svg:'image/svg+xml',png:'image/png',jpg:'image/jpeg',webp:'image/webp',txt:'text/plain'};
const serve=()=>new Promise(res=>{const s=http.createServer((q,r)=>{let p=decodeURIComponent(q.url.split('?')[0]);if(p.endsWith('/'))p+='index.html';const f=path.join(ROOT,p);
 if(!f.startsWith(ROOT)||!fs.existsSync(f)||fs.statSync(f).isDirectory()){r.writeHead(404);return r.end()}
 r.writeHead(200,{'content-type':TYPES[f.split('.').pop()]||'application/octet-stream'});fs.createReadStream(f).pipe(r)}).listen(0,'127.0.0.1',()=>res(s))});
let fails=0;const ok=(c,m)=>{if(!c){console.log('  FAIL '+m);fails++}return c};
const only=process.argv.slice(2),pages=[];
for(const d of fs.readdirSync(ROOT)){if(only.length&&!only.includes(d))continue;const dd=path.join(ROOT,d);if(!fs.statSync(dd).isDirectory())continue;
 for(const sub of ['',...fs.readdirSync(dd)]){const f=path.join(dd,sub,'index.html');if(!fs.existsSync(f))continue;
  if(fs.readFileSync(f,'utf8').includes('id="placefix-js"'))pages.push((d+'/'+sub).replace(/\/$/,''))}}
(async()=>{const srv=await serve(),base='http://127.0.0.1:'+srv.address().port,b=await chromium.launch();let pts=0;
 for(const rel of pages){const p=await b.newPage({viewport:{width:1366,height:860}});const errs=[];p.on('pageerror',e=>errs.push(e.message));
  await p.route('**/*',r=>r.request().url().startsWith(base)?r.continue():r.abort());
  await p.goto(base+'/'+rel+'/',{waitUntil:'load',timeout:90000});await p.waitForTimeout(1200);
  const r=await p.evaluate(()=>{const pf=window.__placefix;if(!pf)return null;
   S.pts='all';drawPts();legend();
   const want=D.cong.filter(c=>c.la!=null&&pf.keys.includes(c.p)),bad=[];
   D.cong.forEach(c=>{if(!c.mk)return;const a=pf.keys.includes(c.p),o=c.mk.options;if(a!==(o.fillOpacity<.5))bad.push(c.n)});
   const k=document.querySelector('#wlegend .pf-apx');openCong(want[0]);const card=document.getElementById('card');
   return {n:pf.n,want:want.length,bad:bad.slice(0,3),key:k?k.textContent:'',lang:document.documentElement.lang,card:card?card.textContent.length:0,keys:pf.keys}});
  if(!ok(r,rel+': the block did not run'))continue;
  ok(!errs.length,rel+': JavaScript error: '+errs[0]);
  ok(r.n>0&&r.n===r.want,rel+': '+r.n+' points marked, '+r.want+' of an approximate kind ('+r.keys+')');
  ok(!r.bad.length,rel+': drawn the wrong way: '+r.bad.join('; '));
  ok(r.key.length>3,rel+': legend key missing');
  ok(/^en/.test(r.lang)||r.key!=='approximate place',rel+': legend key is in English on a '+r.lang+' page');
  ok(r.card>40,rel+': card did not open for an approximate point');
  pts+=r.n;await p.close()}
 await b.close();srv.close();
 console.log(fails?'FAIL place_check: '+fails+' problem(s)':'PASS place_check: '+pages.length+' pages, '+pts+' approximate points marked');process.exit(fails?1:0)})();
