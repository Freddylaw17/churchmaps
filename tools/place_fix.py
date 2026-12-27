#!/usr/bin/env python3
"""Show on the map which church points are only approximate (27 Dec 2026).

A sample audit (26 Dec 2026) found that about three points in ten in Mumbai sit at the centre of a
locality, not at the church, and nothing on the map said so: the card's "Placed" line was the only
hint. This tool adds one <script id="placefix-js"> to every template city page that has such points:

 1. An approximate point is drawn as a faint dot: a thin ring in its own colour with a pale fill.
    A precise point stays a solid dot. Nothing else about the dot changes (size, colour, selection).
 2. The legend gains one key, "approximate place", in the page language.

Which points are approximate is read from the city's own wording: the page's PLACED table says how
each kind of point was placed, and a kind counts as approximate when the English text says so
("approximate", "middle of", "centre of its area", "a kilometre or more"). The language versions
of a city use the same kinds as its English page. A point taken from an online listing or a
register address is not marked: the card already says it may be an office or a rented hall.

Not changed: the downloadable PNG still draws every dot solid, and Sao Paulo, which has no such table.

Idempotent. Run it after tools/mission_fix.py, tools/inclusion_fix.py and tools/phone_fix.py:

    python3 tools/place_fix.py            # every city
    python3 tools/place_fix.py --check    # exit 1 if a page is out of date
"""
import glob, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APX = re.compile(r"approximat|middle of|centre of (its|the|nearby)|at the centre|several kilometres|kilometre or more|not at its own", re.I)
T = {"en": "approximate place", "fr": "position approximative", "es": "ubicación aproximada", "pt": "localização aproximada",
     "nl": "locatie bij benadering", "de": "ungefähre Lage", "tr": "yaklaşık konum", "th": "ตำแหน่งโดยประมาณ",
     "ar": "موقع تقريبي", "he": "מיקום משוער"}

JS = r'''<script id="placefix-js">
(function(){
 if(typeof D==='undefined'||!D.cong||typeof drawPts!=='function'||typeof legend!=='function')return;
 var A=__KEYS__,T=__T__,lang=(document.documentElement.lang||'en').toLowerCase(),t=T[lang]||T[lang.split('-')[0]]||T.en,n=0;
 D.cong.forEach(function(c){if(!c.mk||A.indexOf(c.p)<0)return;n++;c.__apx=true;var s=c.mk.setStyle;
  c.mk.setStyle=function(o){o=Object.assign({},o);var sel=o.weight>=3;if(!sel)o.color=o.fillColor;o.fillOpacity=.22;o.weight=sel?3:1.6;return s.call(this,o)}});
 window.__placefix={n:n,keys:A};
 if(!n)return;
 var ol=legend;legend=function(){var r=ol.apply(this,arguments),k=document.querySelector('#wlegend .keys');
  if(k&&!k.querySelector('.pf-apx')){var sp=document.createElement('span');sp.className='pf-apx';
   sp.innerHTML='<i style="background:rgba(23,25,42,.22);border:1.6px solid #17192a;box-sizing:border-box"></i>';sp.appendChild(document.createTextNode(t));k.appendChild(sp)}
  return r};
 drawPts();legend();
})();
</script>'''


def keys_of(html):
    """The kinds of point this city's own wording calls approximate."""
    m = re.search(r"const PLACED=\{(.*?)\};\n", html, re.S)
    if not m:
        return None
    kv = re.findall(r"(?:^|,)\s*'?([\w ]+?)'?:\s*'((?:[^'\\]|\\.)*)'", m.group(1))
    return sorted(k for k, v in kv if APX.search(v) and not v.startswith('not placed'))


def has_points(city, keys):
    src = open(os.path.join(ROOT, city, 'index.html'), encoding='utf-8').read()
    dj = os.path.join(ROOT, city, 'd.js')
    if os.path.exists(dj):
        src += open(dj, encoding='utf-8').read()
    return any(re.search(r'"p":\s*"%s"' % re.escape(k), src) for k in keys)


def pages():
    """(page path, keys) for every template page of a city that has approximate points."""
    out = []
    for f in sorted(glob.glob(os.path.join(ROOT, '*', 'index.html'))):
        city = os.path.basename(os.path.dirname(f))
        html = open(f, encoding='utf-8').read()
        keys = keys_of(html) if 'function drawPts(' in html else None
        if not keys or not has_points(city, keys):
            continue
        for g in [f] + sorted(glob.glob(os.path.join(ROOT, city, '*', 'index.html'))):
            h = open(g, encoding='utf-8').read()
            if 'function drawPts(' in h and 'const PLACED=' in h:
                out.append((g, keys))
    return out


def patched(html, keys):
    html = re.sub(r'<script id="placefix-js">.*?</script>\s*', '', html, flags=re.S)
    js = JS.replace('__KEYS__', json.dumps(keys)).replace('__T__', json.dumps(T, ensure_ascii=False))
    i = html.rfind('</body>')
    return html[:i] + js + '\n' + html[i:]


if __name__ == '__main__':
    check, stale, done = '--check' in sys.argv, [], pages()
    want = {p for p, _ in done}
    for p, keys in done:
        old = open(p, encoding='utf-8').read()
        new = patched(old, keys)
        if new != old:
            stale.append(os.path.relpath(p, ROOT))
            if not check:
                open(p, 'w', encoding='utf-8', newline='').write(new)
    for f in glob.glob(os.path.join(ROOT, '*', 'index.html')) + glob.glob(os.path.join(ROOT, '*', '*', 'index.html')):
        if f not in want and 'id="placefix-js"' in open(f, encoding='utf-8').read():   # a city that lost its approximate points
            stale.append(os.path.relpath(f, ROOT))
            if not check:
                h = open(f, encoding='utf-8').read()
                open(f, 'w', encoding='utf-8', newline='').write(re.sub(r'<script id="placefix-js">.*?</script>\s*', '', h, flags=re.S))
    if check and stale:
        sys.exit('place_fix: %d page(s) out of date (run: python3 tools/place_fix.py): %s' % (len(stale), ', '.join(stale[:8])))
    print('place_fix: %d pages in %d cities carry the approximate-place mark%s' % (
        len(done), len({os.path.dirname(os.path.relpath(p, ROOT)).split(os.sep)[0] for p, _ in done}), '' if check else '; %d written' % len(stale)))
