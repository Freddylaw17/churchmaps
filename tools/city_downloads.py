"""Render the data landing pages from the same snapshot as the public catalogue."""
import json
import re
from html import escape as esc
from brand_shell import brand, snippet

def render(city, record):
    slug = city['slug']
    path = slug + '/data/index.html'
    url = city['map_url'] + 'data/'
    ds = city['dataset']
    name = esc(city['name'])
    public = city['coverage'] == 'public'
    unit = 'public church buildings' if public else 'church listings'
    coverage = 'Public buildings only' if public else city['coverage'].capitalize() + ' coverage'
    warning = ('Only publicly recognised church buildings are shown. Do not rank this city against other maps.' if public
               else 'The map includes entries with a public source. Gaps can reflect missing records. Check local sources before drawing conclusions.')
    intro = f"{city['listings']:,} {unit} in the {name} dataset. {coverage}. Download the files, check their sources and cite this edition."
    files = []
    for f in ds['downloads']:
        href = esc(f['url'])
        filename = href.split('/')[-1]
        title = esc(f['name'])
        if title == filename:
            title = filename.rsplit('.',1)[0].removeprefix(slug.replace('-','_')+'_').replace('_',' ').capitalize()
        kind = {'application/geo+json':'GeoJSON','text/csv':'CSV','application/json':'JSON'}.get(f['format'],filename.split('.')[-1].upper())
        title = title.removesuffix(' ('+kind+')')
        files.append(f'<li><a download href="{href}"><span>{title}<small>{filename}</small></span><strong>{kind} ↓</strong></a></li>')
    version = (' · Version '+esc(str(ds['version']))) if ds['version'] else ''
    doi = f'<a href="https://doi.org/{esc(ds["doi"])}">Zenodo record · {esc(ds["doi"])}</a>' if ds['doi'] else ''
    ld = dict(record,url=url,creator={'@type':'Person','name':'Freddy Law','@id':'https://churchmaps.org/about/#freddy-law'})
    schema = json.dumps({'@context':'https://schema.org',**ld},ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
    rate = '' if public else f'<p><b>{city["card_rate"]} per 10,000 residents.</b> {esc(city["card_basis"].rstrip("."))}.</p>'
    if slug=='london':
        rate += '<p>Counting all 5,090 directory entries gives 5.78 per 10,000. Use the confirmed venue figure for comparisons of physical locations. <a href="/insights/counting-churches/">How the two counts differ</a></p>'
    source = esc(city['residents_source'] or 'See key facts')
    image = 'https://churchmaps.org/' + ('tokyo/preview.png' if slug == 'tokyo' else f'previews/{slug}.png')
    page = f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{name} church data and downloads | ChurchMaps</title>
<meta name="description" content="{intro}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="ChurchMaps">
<meta property="og:title" content="{name} church data and downloads | ChurchMaps">
<meta property="og:description" content="{intro}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{image}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="{image}">
<link rel="canonical" href="{url}">
<script type="application/ld+json">{schema}</script>
<style>
main{{max-width:940px;margin:auto;padding:32px 5% 72px;overflow-wrap:anywhere}}
.kicker,small{{color:var(--muted);font-size:.9rem}}.kicker{{margin:36px 0 6px;letter-spacing:.06em;text-transform:uppercase}}
.stats,article{{display:grid;grid-template-columns:1fr 1fr;gap:24px}}
.stats{{background:var(--cm-mist);padding:22px 5%;border-left:4px solid var(--cm-marine);margin:24px 0 0}}
.stats strong{{display:block;font:400 clamp(22px,4vw,36px)/1.3 var(--display)}}
ul{{padding:0;list-style:none}}li a{{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:14px 6px;border-top:1px solid var(--line)}}
li a:hover{{background:var(--cm-mist)}}li strong{{white-space:nowrap;font-size:.86rem}}small{{display:block}}
footer{{margin-top:32px;border-top:1px solid var(--line)}}@media(max-width:680px){{article{{display:block}}.stats{{gap:12px;padding:16px}}}}
</style>
</head><body>
<main id="main">
<nav aria-label="Breadcrumb"><a href="/research/#every-city">All datasets</a> / <a href="/{slug}/">{name} map</a></nav>
<p class="kicker">{esc(city['country'])} · {coverage}</p>
<h1>{name} church data</h1>
<p>Updated {esc(ds['dateModified'])}{version}</p>
<div class="stats"><div><strong>{city['listings']:,}</strong>{unit}</div><div><strong>{city['residents']:,}</strong>residents<small>{source}</small></div></div>
<article><section><h2>Download files</h2><ul>{''.join(files)}</ul></section>
<section><h2>Reading the figures</h2>{rate}<p>{warning}</p>
<a href="/{slug}/facts/">Key facts and sources for {name}</a> · <a href="/methods/">Methods</a></section></article>
<footer><h2>Cite this dataset</h2><p>{esc(city['citation'])}</p>{doi}
<p><a href="{esc(ds['license'])}">Database licence</a> · Census and boundary data retain their original licences.</p></footer>
</main></body></html>
'''
    return path, brand(path,page,snippet('fonts.snippet'),snippet('header.snippet'))

def add_pages(out):
    records = {x['url']:x for x in json.loads(out['data/catalog.json'])['dataset']}
    links = []
    for c in json.loads(out['data/cities.json'])['cities']:
        path, page = render(c,records[c['map_url']])
        out[path] = page
        date = max('2026-12-28',c['dataset']['dateModified'][:10])
        links.append(f'  <url><loc>{c["map_url"]}data/</loc><lastmod>{date}</lastmod></url>')
    xml = re.sub(r'  <!-- downloads:start -->.*?<!-- downloads:end -->\n','',out['sitemap.xml'],flags=re.S)
    block = '  <!-- downloads:start -->\n'+'\n'.join(links)+'\n  <!-- downloads:end -->\n'
    out['sitemap.xml'] = xml.replace('</urlset>',block+'</urlset>')
