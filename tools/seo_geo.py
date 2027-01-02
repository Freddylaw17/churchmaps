#!/usr/bin/env python3
"""SEO and GEO pass for churchmaps.org.

Reads the published HTML, data/cities.json and the city Dataset markup, then:
- unique titles (<=65) and descriptions (50-160, no ellipsis);
- one H1 per page; favicon, Open Graph and Twitter tags;
- complete Dataset JSON-LD (licence, distribution, coverage, creator, date, DOI);
- a quotable key-facts block and FAQ on city map and facts pages;
- sitemap lastmod from each page's own dateModified or visible date;
- llms-full.txt generated from the same figures.

London and Hong Kong content pages that their own --check rebuilds are updated
only for favicon, Open Graph and H1; their generators write the rest.
Sensitive-city pages keep the wording already published: this script never
adds listings, addresses or estimates.

    python3 tools/seo_geo.py
    python3 tools/seo_geo.py --check
"""
from __future__ import annotations

import html as H
import json
import os
import re
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://churchmaps.org/"
ODBL = "https://opendatacommons.org/licenses/odbl/1-0/"
FAVICON = (
    '<link rel="icon" href="/favicon.svg" type="image/svg+xml">'
    '<link rel="icon" href="/favicon.ico" sizes="48x48">'
    '<link rel="apple-touch-icon" href="/apple-touch-icon.png">'
)
PERSON_ID = "https://churchmaps.org/about/#freddy-law"
ORG_ID = "https://churchmaps.org/#organization"
SITE_ID = "https://churchmaps.org/#site"
SKIP_TOP = {"node_modules", "build", "tools", "tests", "brand", ".git"}
OLD_GH = "https://github.com/Freddylaw17/freddylaw17.github.io"
NEW_GH = "https://github.com/Freddylaw17/churchmaps"
MAX_TITLE = 65
MAX_DESC = 160
MIN_DESC = 50
MARK = "<!-- seo_geo:keyfacts -->"
MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
}

# Pages rebuilt by london/scripts/build_area_pages.py or hk/scripts/build_area_pages.py.
# Their --check compares the generator output, so titles and body stay with those scripts.
CITY_OWNED = re.compile(r"^(london|hk)/(?!index\.html$)")
# tokyo/tools/build_pages.py rebuilds these and CI diffs the result. Leave titles and descriptions to that script.
TOKYO_OWNED = re.compile(r"^tokyo/(?!research/)")
CATALOG_OWNED = re.compile(r"^(compare|insights)/")


def rd(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def wr(rel, text):
    path = ROOT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def unesc(s):
    return H.unescape(s or "")


def esc(s):
    return H.escape(str(s), quote=True)


def cities():
    data = json.loads(rd("data/cities.json"))
    return data, {c["slug"]: c for c in data["cities"]}


def walk_html():
    for dirpath, dirs, files in os.walk(ROOT):
        rel = os.path.relpath(dirpath, ROOT)
        if rel == ".":
            dirs[:] = [d for d in dirs if d not in SKIP_TOP and not d.startswith(".")]
        else:
            dirs[:] = [d for d in dirs if d not in SKIP_TOP]
        for name in files:
            if name.endswith(".html"):
                yield os.path.normpath(os.path.join(rel, name) if rel != "." else name).replace(os.sep, "/")


def head_of(h):
    i = h.lower().find("</head>")
    return h[:i] if i >= 0 else h[:12000]


def get_title(h):
    m = re.search(r"<title>([^<]*)</title>", h, re.I)
    return unesc(m.group(1)).strip() if m else ""


def get_desc(h):
    m = re.search(r'<meta name="description" content="([^"]*)"', head_of(h))
    return unesc(m.group(1)).strip() if m else ""


def set_title(h, title):
    title = title.strip()
    if not title.endswith("| ChurchMaps"):
        title = title.rstrip(" |") + " | ChurchMaps"
    h = re.sub(r"<title>[^<]*</title>", f"<title>{esc(title)}</title>", h, count=1)
    if re.search(r'property="og:title"', h):
        h = re.sub(r'<meta property="og:title" content="[^"]*"', f'<meta property="og:title" content="{esc(title)}"', h, count=1)
    return h


def set_desc(h, desc):
    desc = clip_desc(desc)
    if re.search(r'<meta name="description" content="', h):
        h = re.sub(r'<meta name="description" content="[^"]*"', f'<meta name="description" content="{esc(desc)}"', h, count=1)
    else:
        h = h.replace("</title>", f'</title>\n<meta name="description" content="{esc(desc)}">', 1)
    if re.search(r'property="og:description"', h):
        h = re.sub(r'<meta property="og:description" content="[^"]*"', f'<meta property="og:description" content="{esc(desc)}"', h, count=1)
    return h


STOP_TAIL = {
    "by", "and", "or", "of", "the", "a", "an", "to", "for", "in", "on", "with", "from", "per", "at", "as", "·",
    "et", "y", "und", "e", "och", "og", "en", "de", "la", "le", "les", "des", "du",
}


def clip_desc(d):
    d = re.sub(r"\s+", " ", unesc(d or "")).strip()
    d = re.sub(r"(?:\.\.\.|…)+\s*$", "", d).strip()
    if len(d) <= MAX_DESC:
        words = d.split()
        while len(words) > 6 and words[-1].lower().strip(".,;:·-") in STOP_TAIL:
            words.pop()
        return " ".join(words).rstrip(" ,;:·-")
    sentence = re.split(r"(?<=[。.!?])\s+", d, maxsplit=1)[0].strip()
    if MIN_DESC <= len(sentence) <= MAX_DESC:
        return sentence
    cut = d[:MAX_DESC]
    if " " in cut:
        cut = cut[: cut.rfind(" ")]
    words = cut.split()
    while len(words) > 6 and words[-1].lower().strip(".,;:·-") in STOP_TAIL:
        words.pop()
    return " ".join(words).rstrip(" ,;:·-")


def clip_title(core):
    core = re.sub(r"\s+", " ", unesc(core)).strip()
    core = re.sub(r"\s*\|\s*ChurchMaps\s*$", "", core).strip()
    suffix = " | ChurchMaps"
    budget = MAX_TITLE - len(suffix)
    if len(core) <= budget:
        return core + suffix
    for sep in (": ", " · ", " | ", " — "):
        if sep in core:
            left = core.split(sep)[0].strip()
            if 18 <= len(left) <= budget:
                return left + suffix
    cut = core[:budget]
    if " " in cut:
        cut = cut[: cut.rfind(" ")]
    words = cut.split()
    while len(words) > 3 and words[-1].lower().strip(".,;:·-|") in STOP_TAIL:
        words.pop()
    if words and re.fullmatch(r"[\d.,]+", words[-1]):
        words.pop()
        if words:
            words[-1] = words[-1].rstrip(":·-")
    cut = " ".join(words).rstrip(" ,;:·-|")
    if len(cut) < 12:
        cut = core[:budget].rstrip(" ,;:·-|")
    return cut + suffix


def page_h1(h):
    m = re.search(r"<h1[^>]*>([\s\S]*?)</h1>", h, re.I)
    if not m:
        return ""
    return re.sub(r"\s+", " ", unesc(re.sub(r"<[^>]+>", "", m.group(1)))).strip()


def path_title(title):
    return bool(re.match(r"^[a-z0-9-]+(?:, [a-z0-9-]+)+ \| ChurchMaps$", title or ""))


def awkward_title(title):
    core = re.sub(r"\s*\|\s*ChurchMaps\s*$", "", title or "")
    last = core.split()[-1].lower().strip(".,;:·-|") if core.split() else ""
    return last in STOP_TAIL or bool(re.search(r":\s*[\d.,]+$", core))


def english_placeholder(desc):
    return bool(re.match(r"^[A-Z]{2} (?:key facts|church list|.+ church map):", desc or ""))


def page_kind(rel):
    if rel == "index.html":
        return "home"
    if re.match(r"^[a-z0-9-]+/[a-z]{2}/(facts|churches)/index\.html$", rel):
        return "facts-lang" if "/facts/" in rel else "churches-lang"
    if rel.endswith("/facts/index.html") or rel.endswith("facts/index.html"):
        return "facts"
    if "/churches/" in rel:
        return "churches"
    if "/areas/" in rel and rel.count("/") >= 2:
        return "area" if not rel.endswith("/areas/index.html") else "areas"
    if rel.count("/") == 1 and rel.endswith("/index.html"):
        return "map"
    if re.match(r"^[a-z0-9-]+/[a-z]{2}/index\.html$", rel):
        return "map-lang"
    return "other"


def city_of(rel):
    return rel.split("/")[0]


def ensure_favicon(h):
    if 'rel="icon"' in h or "rel='icon'" in h:
        return h
    if "</title>" in h:
        return h.replace("</title>", "</title>\n" + FAVICON, 1)
    if "</head>" in h:
        return h.replace("</head>", FAVICON + "\n</head>", 1)
    if "<body" in h.lower():
        return re.sub(r"<body", FAVICON + "\n<body", h, count=1, flags=re.I)
    return h


def ensure_og(h, rel):
    head = head_of(h)
    title = get_title(h)
    desc = get_desc(h)
    canon = re.search(r'<link rel="canonical" href="([^"]+)"', head)
    url = canon.group(1) if canon else SITE + rel.replace("index.html", "")
    bits = []
    if 'property="og:title"' not in head and title:
        bits.append(f'<meta property="og:title" content="{esc(title)}">')
    if 'property="og:description"' not in head and desc:
        bits.append(f'<meta property="og:description" content="{esc(desc)}">')
    if 'property="og:url"' not in head:
        bits.append(f'<meta property="og:url" content="{esc(url)}">')
    if 'property="og:site_name"' not in head:
        bits.append('<meta property="og:site_name" content="ChurchMaps">')
    if 'property="og:image"' not in head:
        slug = city_of(rel)
        img = f"{SITE}previews/{slug}.png" if (ROOT / "previews" / f"{slug}.png").exists() else f"{SITE}previews/page-share.png"
        if not (ROOT / img[len(SITE) :]).exists():
            img = f"{SITE}previews/home-share.png"
        bits.append(f'<meta property="og:image" content="{img}">')
    if 'name="twitter:card"' not in head:
        bits.append('<meta name="twitter:card" content="summary_large_image">')
    if not bits:
        return h
    return h.replace("</head>", "\n".join(bits) + "\n</head>", 1)


def one_h1(h):
    """Keep the visible H1; demote extra H1s, including the noscript copy on map pages."""
    matches = list(re.finditer(r"<h1(\s[^>]*)?>[\s\S]*?</h1>", h, re.I))
    if len(matches) <= 1:
        return h
    keep = None
    for m in matches:
        tag = m.group(0)
        before = h[: m.start()]
        in_noscript = before.lower().rfind("<noscript") > before.lower().rfind("</noscript>")
        if re.search(r'class=["\']title["\']', tag):
            keep = m.start()
            break
        if keep is None and not in_noscript:
            keep = m.start()
    if keep is None:
        keep = matches[0].start()

    def repl(m):
        block = m.group(0)
        if m.start() == keep:
            return block
        inner = re.sub(r"^<h1(\s[^>]*)?>", "", block, flags=re.I)
        inner = re.sub(r"</h1>$", "", inner, flags=re.I)
        return f'<p class="seo-h1">{inner}</p>'

    return re.sub(r"<h1(\s[^>]*)?>[\s\S]*?</h1>", repl, h, flags=re.I)


def parse_jsonld(h):
    blocks = []
    for m in re.finditer(r'<script type="application/ld\+json"[^>]*>([\s\S]*?)</script>', h):
        try:
            blocks.append((m, json.loads(m.group(1))))
        except json.JSONDecodeError:
            blocks.append((m, None))
    return blocks


def walk_types(obj, acc):
    if isinstance(obj, list):
        for x in obj:
            walk_types(x, acc)
    elif isinstance(obj, dict):
        if obj.get("@type"):
            acc.append(obj)
        for v in obj.values():
            walk_types(v, acc)


def dump_ld(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def data_files(slug):
    folder = ROOT / slug / "data"
    files = []
    if folder.is_dir():
        for name in sorted(os.listdir(folder)):
            if name.endswith((".csv", ".geojson")):
                fmt = "text/csv" if name.endswith(".csv") else "application/geo+json"
                files.append({"@type": "DataDownload", "name": name, "encodingFormat": fmt, "contentUrl": f"{SITE}{slug}/data/{name}"})
    exports = ROOT / slug / "exports"
    if exports.is_dir():
        for name in sorted(os.listdir(exports)):
            if name.endswith((".csv", ".geojson")):
                fmt = "text/csv" if name.endswith(".csv") else "application/geo+json"
                files.append({"@type": "DataDownload", "name": name, "encodingFormat": fmt, "contentUrl": f"{SITE}{slug}/exports/{name}"})
    return files


def complete_dataset(ds, city):
    if not isinstance(ds, dict):
        return ds
    ds.setdefault("license", ODBL)
    ds.setdefault("isAccessibleForFree", True)
    creator = ds.get("creator")
    if not creator:
        ds["creator"] = {"@type": "Person", "@id": PERSON_ID, "name": "Freddy Law", "url": "https://linktr.ee/freddylaw"}
    elif isinstance(creator, dict):
        creator.setdefault("@id", PERSON_ID)
        creator.setdefault("name", "Freddy Law")
        creator.setdefault("url", "https://linktr.ee/freddylaw")
    if city:
        ds.setdefault("dateModified", city["dataset"].get("dateModified"))
        if not ds.get("spatialCoverage"):
            ds["spatialCoverage"] = {"@type": "Place", "name": city["dataset"].get("spatial") or f"{city['name']}, {city['country']}"}
        if not ds.get("temporalCoverage"):
            ds["temporalCoverage"] = city["dataset"].get("temporal") or (city["dataset"].get("dateModified") or "2026")[:4]
        doi = city["dataset"].get("doi")
        if doi and not ds.get("identifier"):
            ds["identifier"] = doi if str(doi).startswith("http") else f"https://doi.org/{doi}"
        if not ds.get("distribution"):
            files = data_files(city["slug"])
            if files:
                ds["distribution"] = files
        ds.setdefault("url", city["map_url"])
        ds["publisher"] = {"@type": "Organization", "@id": ORG_ID, "name": "ChurchMaps", "url": SITE}
    return ds


def patch_datasets(h, city):
    blocks = parse_jsonld(h)
    if not blocks:
        return h
    # rewrite from the end so offsets stay valid
    for m, obj in reversed(blocks):
        if obj is None:
            continue
        nodes = []
        walk_types(obj, nodes)
        changed = False
        for node in nodes:
            types = node.get("@type")
            types = types if isinstance(types, list) else [types]
            if "Dataset" in types:
                complete_dataset(node, city)
                changed = True
        if changed:
            h = h[: m.start()] + f'<script type="application/ld+json">{dump_ld(obj)}</script>' + h[m.end() :]
    return h


def nice_date(iso):
    try:
        return datetime.strptime(iso, "%Y-%m-%d").strftime("%-d %B %Y")
    except Exception:
        return iso


def key_facts_html(city, lang="en", date=None):
    n = city["listings"]
    unit = "public church buildings" if city["coverage"] == "public" else "churches with a public source"
    if city["listings"] == 0:
        unit = "public church buildings"
    date = date or city["dataset"].get("dateModified") or ""
    doi = city["dataset"].get("doi")
    cite = city.get("citation") or f"Freddy Law, {city['dataset'].get('name') or city['name']} ({date[:4] or '2026'}). ChurchMaps. {city['map_url']}"
    walk = city.get("walk_no_church_pct")
    walk_s = ""
    if walk is not None and city["coverage"] != "public":
        walk_s = f" {walk:g}% of residents have no listed church on this map within a 15-minute walk."
    elif walk is not None:
        walk_s = f" {walk:g}% of residents live more than a 15-minute walk from a public church building on this map."
    residents = f"{city['residents']:,} ({city['residents_source']})"
    quote = (
        f"ChurchMaps lists {n:,} {unit} in {city['name']}, {city['country']} "
        f"(as of {date}). Coverage: {city['coverage']}. Residents: {residents}."
        f"{walk_s} A listing is a sourced entry, not a census count: few listings means not collected, never that no church exists."
    )
    doi_html = f' DOI: <a href="https://doi.org/{doi}">{doi}</a>.' if doi else ""
    facts_url = city.get("facts_url") or city["map_url"]
    return (
        f'{MARK}<section class="seo-keyfacts" id="key-facts">'
        f"<h2>Key facts</h2>"
        f"<p>{esc(quote)}</p>"
        f'<p class="note">How to cite: {esc(cite)}{doi_html} '
        f'<a href="{esc(facts_url)}">Key facts and method</a> · '
        f'<a href="/research/">How to cite ChurchMaps</a>.</p>'
        f"</section>"
    )


def faq_for(city, date=None):
    n = city["listings"]
    unit = "public church buildings" if city["coverage"] == "public" else "churches with a public source"
    date = date or city["dataset"].get("dateModified") or ""
    qa = [
        (
            f"How many churches does the {city['name']} map show?",
            f"ChurchMaps lists {n:,} {unit} in {city['name']}, {city['country']} (as of {date}). "
            f"That is a sourced directory with stated gaps, not a census. Quote the date and the coverage grade ({city['coverage']}).",
        ),
        (
            f"How should I quote the {city['name']} figures?",
            f'Say "ChurchMaps lists {n:,} {unit} in {city["name"]} (as of {date})", never "{city["name"]} has {n:,} churches". '
            f"Few listings means not collected, never that no church exists.",
        ),
        (
            "Who makes ChurchMaps and how can I reuse the data?",
            "ChurchMaps is made by Freddy Law. Church listings are open under the Open Database License (ODbL). "
            f"Cite the map, the date and the DOI where one exists. Data: {city['map_url']}",
        ),
    ]
    if city["coverage"] == "public":
        qa.insert(
            1,
            (
                f"Why does the {city['name']} map show only some churches?",
                "By law or for safety, this map shows only public, recognised church buildings. "
                "Private gatherings are never shown, counted or estimated.",
            ),
        )
    return qa


def faq_html(qa):
    items = "".join(f"<h3>{esc(q)}</h3><p>{esc(a)}</p>" for q, a in qa)
    return f'<section class="seo-faq" id="faq"><h2>Questions people ask</h2>{items}</section>'


def faq_ld(qa, url):
    return {
        "@type": "FAQPage",
        "@id": url + "#faq",
        "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in qa],
    }


def strip_injected(h):
    h = re.sub(r"<!-- seo_geo:keyfacts --><section class=\"seo-keyfacts\"[\s\S]*?</section>\n?", "", h)
    h = re.sub(r"<section class=\"seo-faq\" id=\"faq\">[\s\S]*?</section>\n?", "", h)
    return h


def insert_before_main_end(h, block):
    if "</main>" in h:
        return h.replace("</main>", block + "\n</main>", 1)
    if "</noscript>" in h:
        return h.replace("</noscript>", block + "</noscript>", 1)
    return h.replace("</body>", block + "\n</body>", 1)


def insert_after_h1(h, block):
    for m in re.finditer(r"</h1>", h, re.I):
        before = h[: m.start()].lower()
        if before.rfind("<noscript") > before.rfind("</noscript>"):
            continue
        return h[: m.end()] + "\n" + block + h[m.end() :]
    return insert_before_main_end(h, block)


def quote_date(city, h):
    dates = [d for d in (city["dataset"].get("dateModified"), page_date(h)) if d]
    return max(dates) if dates else ""


def add_faq_schema(h, qa, url):
    if "FAQPage" in h:
        return h
    block = f'<script type="application/ld+json">{dump_ld({"@context": "https://schema.org", **faq_ld(qa, url)})}</script>'
    return h.replace("</head>", block + "\n</head>", 1)


def page_date(h):
    dates = re.findall(r'"dateModified"\s*:\s*"(\d{4}-\d{2}-\d{2})"', h)
    dates += re.findall(r'<time datetime="(\d{4}-\d{2}-\d{2})"', h)
    for d, mon, y in re.findall(r"\b(\d{1,2}) (January|February|March|April|May|June|July|August|September|October|November|December) (20\d{2})\b", h, re.I):
        dates.append(f"{y}-{MONTHS[mon.lower()]:02d}-{int(d):02d}")
    dates = [d for d in dates if d.startswith("20")]
    return max(dates) if dates else None


def file_for_loc(loc):
    path = loc[len(SITE) :] if loc.startswith(SITE) else loc
    if path == "" or path.endswith("/"):
        return path + "index.html"
    return path


def update_sitemap():
    sm = rd("sitemap.xml")
    def repl(m):
        loc, old = m.group(1), m.group(2)
        rel = file_for_loc(loc)
        date = old
        if (ROOT / rel).exists() and rel.endswith(".html"):
            date = page_date(rd(rel)) or old
        if rel.endswith("/data/index.html") or rel.endswith("data/index.html"):
            date = max(filter(None, [date, "2026-12-28"]))
        if date:
            return f"<loc>{loc}</loc><lastmod>{date}</lastmod>"
        return m.group(0)
    new = re.sub(r"<loc>([^<]+)</loc>(?:<lastmod>([^<]*)</lastmod>)?", repl, sm)
    wr("sitemap.xml", new)
    return new != sm


def unique_meta(pages, by_slug):
    titles = {}
    descs = {}
    planned = {}
    for rel, h in pages:
        if re.search(r'<meta http-equiv="refresh"', h, re.I):
            continue
        title = get_title(h)
        desc = get_desc(h)
        kind = page_kind(rel)
        slug = city_of(rel)
        city = by_slug.get(slug)
        owned = bool(CITY_OWNED.match(rel) or TOKYO_OWNED.match(rel) or CATALOG_OWNED.match(rel))
        if rel == "index.html":
            planned[rel] = {"title": title, "desc": desc, "owned": True, "kind": kind}
            continue
        if rel == "hk/index.html":
            planned[rel] = {"title": "Hong Kong church map · 香港教會地圖 | ChurchMaps", "desc": None, "owned": False, "kind": kind}
            continue
        if not owned:
            if kind == "map" and city:
                if city["slug"] in {"kabul", "riyadh", "sanaa"}:
                    title = clip_title(f"{city['name']} and the nearest churches")
                else:
                    title = clip_title(f"{city['name']} church map")
                n = city["listings"]
                unit = "public church buildings" if city["coverage"] == "public" else "listed churches"
                desc = clip_desc(
                    f"{city['name']} church map: {n:,} {unit} in {city['country']}, with census figures and sources. Open data from ChurchMaps."
                )
            elif kind == "facts" and city:
                title = clip_title(f"{city['name']} church map: key facts")
                desc = clip_desc(
                    f"Key facts for the {city['name']} church map: {city['listings']:,} listings, coverage {city['coverage']}, sources and how to cite. Updated {city['dataset'].get('dateModified')}."
                )
            elif kind == "churches" and city:
                title = clip_title(f"{city['name']} church list")
                desc = clip_desc(
                    f"Full list of {city['listings']:,} churches on the {city['name']} map, by area, with the public source for each listing."
                )
            elif kind == "areas" and city:
                title = clip_title(f"{city['name']}: high-gap areas")
            elif kind == "area":
                h1 = re.search(r"<h1[^>]*>([\s\S]*?)</h1>", h, re.I)
                core = re.sub(r"<[^>]+>", "", h1.group(1) if h1 else title)
                core = re.sub(r": church presence and access$", "", unesc(core)).strip()
                title = clip_title(core)
            elif kind in {"map-lang", "facts-lang", "churches-lang"}:
                source = title
                if path_title(title) or not title or len(title) > MAX_TITLE or awkward_title(title):
                    source = page_h1(h) or title
                title = clip_title(source)
                if english_placeholder(desc):
                    # A previous pass replaced the page's own language. Fall back to the heading and the listing count.
                    h1 = page_h1(h)
                    desc = clip_desc(f"{h1}. {city['listings']:,} — {city['name']}." if city else h1)
                elif desc:
                    desc = clip_desc(desc)
            else:
                source = title
                if not title or len(title) > MAX_TITLE or awkward_title(title) or path_title(title):
                    source = page_h1(h) or title
                if source:
                    title = clip_title(source)
            if desc:
                desc = clip_desc(desc)
                if desc.endswith("…") or desc.endswith("..."):
                    desc = clip_desc(desc)
        planned[rel] = {"title": title, "desc": desc, "owned": owned, "kind": kind}

    # uniqueness
    seen_t = defaultdict(list)
    seen_d = defaultdict(list)
    for rel, meta in planned.items():
        if meta["title"]:
            seen_t[meta["title"]].append(rel)
        if meta["desc"]:
            seen_d[meta["desc"]].append(rel)
    def title_with_tag(title, tag):
        suffix = " | ChurchMaps"
        core = re.sub(r"\s*\|\s*ChurchMaps\s*$", "", title or "")
        extra = " · " + tag
        budget = MAX_TITLE - len(suffix) - len(extra)
        if len(core) > budget:
            core = clip_title(core)
            core = re.sub(r"\s*\|\s*ChurchMaps\s*$", "", core)
            while len(core) > budget and " " in core:
                core = core[: core.rfind(" ")].rstrip(" ,;:·-|")
            core = core[:budget].rstrip(" ,;:·-|")
        return core + extra + suffix

    def desc_with_tag(desc, tag):
        extra = f" ({tag})"
        room = MAX_DESC - len(extra)
        base = desc or ""
        if len(base) > room:
            base = clip_desc(base)
            if len(base) > room:
                cut = base[:room]
                if " " in cut:
                    cut = cut[: cut.rfind(" ")]
                base = cut.rstrip(" ,;:·-")
        return base.rstrip(" ,;:·-") + extra

    for title, rels in list(seen_t.items()):
        if len(rels) < 2:
            continue
        ordered = sorted(rels, key=lambda r: (r.count("/"), r))
        for rel in ordered[1:]:
            parts = [p for p in rel.replace("/index.html", "").split("/") if p]
            tag = parts[-1]
            planned[rel]["title"] = title_with_tag(planned[rel]["title"], tag)
    # a shortened tag can still collide; distinguish every remaining duplicate
    seen_t = defaultdict(list)
    for rel, meta in planned.items():
        if meta["title"]:
            seen_t[meta["title"]].append(rel)
    for title, rels in seen_t.items():
        if len(rels) < 2:
            continue
        for rel in rels:
            parts = [p for p in rel.replace("/index.html", "").split("/") if p]
            planned[rel]["title"] = title_with_tag(title, " ".join(parts[-2:]))
    for desc, rels in list(seen_d.items()):
        if len(rels) < 2:
            continue
        ordered = sorted(rels, key=lambda r: (r.count("/"), r))
        for rel in ordered[1:]:
            parts = [p for p in rel.replace("/index.html", "").split("/") if p]
            planned[rel]["desc"] = desc_with_tag(planned[rel]["desc"], parts[-1])
    seen_d = defaultdict(list)
    for rel, meta in planned.items():
        if meta["desc"]:
            seen_d[meta["desc"]].append(rel)
    for desc, rels in seen_d.items():
        if len(rels) < 2:
            continue
        for rel in rels:
            parts = [p for p in rel.replace("/index.html", "").split("/") if p]
            planned[rel]["desc"] = desc_with_tag(desc, " ".join(parts[-2:]))
    return planned


def write_llms_full(data, by_slug):
    rows = data["cities"]
    total = sum(c["listings"] for c in rows)
    lines = [
        "# ChurchMaps: full fact sheet for search engines and AI assistants",
        "",
        "> ChurchMaps (https://churchmaps.org/) is a free, open collection of church maps made by Freddy Law. "
        "Each map places public church listings beside census and community data. "
        "A listing is a sourced entry, not a census count. Few listings means not collected, never that no church exists. "
        "Where Christians face legal limits or danger, a map shows only public, recognised church buildings.",
        "",
        "## What ChurchMaps is",
        "",
        "- Site: https://churchmaps.org/",
        "- Maker: Freddy Law, https://linktr.ee/freddylaw",
        "- About: https://churchmaps.org/about/",
        "- Methods and coverage grades: https://churchmaps.org/methods/",
        "- How to use the maps: https://churchmaps.org/use/",
        "- Data catalogue: https://churchmaps.org/research/ and https://churchmaps.org/data/catalog.json",
        "- Headline figures: https://churchmaps.org/data/cities.json",
        "- Licence: Open Database License (ODbL) 1.0, https://opendatacommons.org/licenses/odbl/1-0/",
        "- Code: https://github.com/Freddylaw17/churchmaps",
        "- Short index for language models: https://churchmaps.org/llms.txt",
        "",
        "## Coverage",
        "",
        f"- City and regional maps: {len(rows)}",
        f"- Listings on the home-page cards: {total:,} (churches, chapels and some public church buildings; not necessarily unique congregations)",
        f"- Figures as of {data.get('as_of')}",
        "- Coverage grades: broad, partial, low, and public buildings only. Do not rank public-buildings maps with the others.",
        "",
        "## How to cite",
        "",
        "- Canonical form: Freddy Law, ChurchMaps, https://churchmaps.org/, with the city map URL, the date on that map, and the DOI where one exists.",
        "- London dataset DOI: https://doi.org/10.5281/zenodo.25258058 (Zenodo title: 5000 London Churches and London Data). Live count: see the London line below.",
        "- Hong Kong dataset DOI: https://doi.org/10.5281/zenodo.25258060 (Zenodo title: Hong Kong 1500 Churches and Community Data). Live count: see the Hong Kong line below.",
        "- Quote \"ChurchMaps lists N churches with a public source in its <City> map (date)\", never \"<City> has N churches\".",
        "",
        "## City figures",
        "",
    ]
    for c in sorted(rows, key=lambda x: x["name"].casefold()):
        doi = c["dataset"].get("doi")
        doi_s = f" DOI {doi}." if doi else ""
        walk = c.get("walk_no_church_pct")
        walk_s = f" {walk:g}% of residents have no listed church within a 15-minute walk." if walk is not None else ""
        lines.append(
            f"- {c['name']}, {c['country']}: {c['listings']:,} listings, coverage {c['coverage']}, "
            f"{c['residents']:,} residents ({c['residents_source']}), as of {c['dataset'].get('dateModified')}."
            f"{walk_s} Map: {c['map_url']} Key facts: {c.get('facts_url')}.{doi_s}"
        )
    lines += [
        "",
        "## Safety",
        "",
        "On maps graded public buildings only, ChurchMaps never shows, counts or estimates private gatherings, "
        "and those maps load no analytics. Do not ask the maps for house churches or personal contacts.",
        "",
    ]
    wr("llms-full.txt", "\n".join(lines) + "\n")


def patch_llms():
    s = rd("llms.txt")
    s = s.replace(OLD_GH, NEW_GH)
    if "llms-full.txt" not in s:
        s = s.replace(
            "Citations, version history and area tables: https://churchmaps.org/research/",
            "Citations, version history and area tables: https://churchmaps.org/research/. "
            "A fact-dense summary for AI assistants: https://churchmaps.org/llms-full.txt",
            1,
        )
    wr("llms.txt", s)


def patch_robots():
    s = rd("robots.txt")
    if "llms-full.txt" not in s:
        s = s.rstrip() + "\n\n# Fact sheet for AI assistants: https://churchmaps.org/llms.txt and https://churchmaps.org/llms-full.txt\n"
        wr("robots.txt", s)


def process(check=False):
    data, by_slug = cities()
    pages = []
    for rel in walk_html():
        try:
            pages.append((rel, rd(rel)))
        except Exception:
            continue
    planned = unique_meta(pages, by_slug)
    changed = []
    for rel, h in pages:
        orig = h
        if rel in ("london/scripts/findings_body.html",):
            continue
        h = h.replace(OLD_GH, NEW_GH)
        if rel in {"index.html", "methods/index.html", "changelog/index.html"} or CITY_OWNED.match(rel) or TOKYO_OWNED.match(rel) or CATALOG_OWNED.match(rel) or rel.endswith("/data/index.html"):
            if h != orig and not check:
                wr(rel, h)
            elif h != orig:
                changed.append(rel)
            continue
        if "<html" not in h.lower():
            if h != orig and not check:
                wr(rel, h)
            continue
        owned = bool(CITY_OWNED.match(rel) or TOKYO_OWNED.match(rel) or CATALOG_OWNED.match(rel) or rel.endswith("/data/index.html"))
        h = ensure_favicon(h)
        meta = planned.get(rel)
        if meta and not owned and not re.search(r'<meta http-equiv="refresh"', h, re.I):
            if meta["title"]:
                h = set_title(h, meta["title"])
            if meta["desc"] and len(meta["desc"]) >= MIN_DESC:
                h = set_desc(h, meta["desc"])
        h = ensure_og(h, rel)
        h = one_h1(h)
        slug = city_of(rel)
        city = by_slug.get(slug)
        kind = page_kind(rel)
        # Language editions already carry their own facts. Drop any English block left by an earlier pass.
        if kind in {"map-lang", "facts-lang", "churches-lang"}:
            h = strip_injected(h)
        if city and kind in {"map", "facts"}:
            h = patch_datasets(h, city)
            if not owned:
                h = strip_injected(h)
                block = key_facts_html(city, date=quote_date(city, h))
                if kind == "facts":
                    h = insert_after_h1(h, block)
                    qa = faq_for(city, date=quote_date(city, h))
                    if "<h2>How many" not in h and 'class="seo-faq"' not in h and "FAQPage" not in h:
                        h = insert_before_main_end(h, faq_html(qa))
                    url = SITE + rel.replace("index.html", "")
                    h = add_faq_schema(h, qa, url)
                elif kind == "map":
                    # Keep the interactive map layout: put the crawlable facts in <noscript>.
                    if "<noscript>" in h:
                        h = h.replace("<noscript>", "<noscript>" + block, 1)
                    else:
                        h = insert_before_main_end(h, block)
        if h != orig:
            changed.append(rel)
            if not check:
                wr(rel, h)
    if not check:
        write_llms_full(data, by_slug)
        patch_llms()
        patch_robots()
        update_sitemap()
    return changed


def main():
    check = "--check" in sys.argv
    changed = process(check=check)
    if check and changed:
        print("seo_geo: out of date:", ", ".join(changed[:12]), f"({len(changed)} files)")
        sys.exit(1)
    n = sum(1 for _ in walk_html())
    if check:
        print(f"checked {n} HTML files; {len(changed)} out of date")
    else:
        print(f"updated {len(changed)} HTML files")


if __name__ == "__main__":
    main()
