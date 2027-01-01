"""Render the data landing pages from the same snapshot as the public catalogue."""
import json
import re
from html import escape as esc
from brand_shell import brand, snippet

def render(city, record, ja=False):
    slug = city['slug']
    path = slug + '/data/index.html'
    url = city['map_url'] + 'data/'
    if ja:
        assert slug == 'tokyo'
        path, url = 'tokyo/ja/data/index.html', city['map_url']+'ja/data/'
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
        rate += '<p>Counting all 4,992 directory entries gives 5.67 per 10,000. Use the first figure to compare places where people can go. <a href="/insights/counting-churches/">How the two counts differ</a></p>'
    source = esc(city['residents_source'] or 'See key facts')
    image = 'https://churchmaps.org/' + ('tokyo/preview.png' if slug == 'tokyo' else f'previews/{slug}.png')
    extras = ''
    language_link = ''
    if slug == 'tokyo':
        from analytics import TRACK
        en = city['map_url']+'data/'
        jp = city['map_url']+'ja/data/'
        crumbs = {'@context':'https://schema.org','@type':'BreadcrumbList','itemListElement':[
            {'@type':'ListItem','position':1,'name':'ChurchMaps','item':'https://churchmaps.org/'},
            {'@type':'ListItem','position':2,'name':'東京' if ja else 'Tokyo','item':city['map_url']},
            {'@type':'ListItem','position':3,'name':'データ' if ja else 'Data','item':url}]}
        extras = TRACK + ''.join(f'<link rel="alternate" hreflang="{lang}" href="{href}">' for lang,href in
                                 [('en',en),('ja',jp),('x-default',en)])
        extras += '<script type="application/ld+json">'+json.dumps(crumbs,ensure_ascii=False)+'</script>'
        language_link = '<a href="/tokyo/data/" lang="en">English</a>' if ja else '<a href="/tokyo/ja/data/" lang="ja">日本語</a>'
    if ja:
        intro = f"東京23区の教会データ（掲載数{city['listings']:,}件）。教会の所在地、礼拝、区別統計をダウンロードできます。掲載範囲、出典、引用方法もご確認ください。"
        rate = f'<p>人口1万人当たりの掲載数は{city["card_rate"]}件です。掲載数を人口で割り、1万を掛けて算出しています。</p>'
        warning = '公開資料に基づく部分的な一覧です。すべての教会を網羅していません。所在地は町域の代表点を示す場合があります。'
        source = '住民登録人口（'+esc(city['residents_source'])+'）'
        unit = '掲載件数'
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
<link rel="canonical" href="{url}">{extras}
<link rel="icon" href="/favicon.svg" type="image/svg+xml"><link rel="icon" href="/favicon.ico" sizes="48x48"><link rel="apple-touch-icon" href="/apple-touch-icon.png">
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
<nav aria-label="Breadcrumb"><a href="/research/#every-city">All datasets</a> / <a href="/{slug}/">{name} map</a></nav>{language_link}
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
    if ja:
        translations = {
            '<html lang="en">':'<html lang="ja">', 'Tokyo church data and downloads':'東京23区の教会データとダウンロード',
            'All datasets':'全都市のデータ', 'Tokyo map':'東京の地図', 'Japan · Partial coverage':'日本 · 一部の教会を掲載',
            'Tokyo church data</h1>':'東京23区の教会データ</h1>', 'Updated ':'更新日 ', '>residents<':'>人口<',
            'Download files':'ファイルをダウンロード', 'Reading the figures':'数値の見方',
            '/tokyo/facts/':'/tokyo/ja/facts/', 'Key facts and sources for Tokyo':'東京の基本情報と出典',
            '>Methods<':'>調査方法（英語）<','Cite this dataset':'引用方法','Database licence':'データベースのライセンス',
            'Census and boundary data retain their original licences.':'統計と境界データには各提供元のライセンスが適用されます。',
            '>Tokyo<small>':'>東京の全データ<small>', '>Churches<small>':'>教会一覧<small>',
            '>Services<small>':'>礼拝一覧<small>', '>Wards<small>':'>区別統計<small>'}
        for original, translated in translations.items():
            page = page.replace(original,translated)
    return path, brand(path,page,snippet('fonts.snippet'),snippet('header.snippet'))

def add_pages(out):
    records = {x['url']:x for x in json.loads(out['data/catalog.json'])['dataset']}
    links = []
    for c in json.loads(out['data/cities.json'])['cities']:
        path, page = render(c,records[c['map_url']])
        out[path] = page
        date = max('2026-12-28',c['dataset']['dateModified'][:10])
        links.append(f'  <url><loc>{c["map_url"]}data/</loc><lastmod>{date}</lastmod></url>')
        if c['slug'] == 'tokyo':
            path, page = render(c,records[c['map_url']],ja=True)
            out[path] = page
            links.append(f'  <url><loc>{c["map_url"]}ja/data/</loc><lastmod>{date}</lastmod></url>')
    xml = re.sub(r'  <!-- downloads:start -->.*?<!-- downloads:end -->\n','',out['sitemap.xml'],flags=re.S)
    block = '  <!-- downloads:start -->\n'+'\n'.join(links)+'\n  <!-- downloads:end -->\n'
    out['sitemap.xml'] = xml.replace('</urlset>',block+'</urlset>')
