# 5000 London Churches and London Data

> This folder is `london/` of [Freddylaw17/churchmaps](https://github.com/Freddylaw17/churchmaps) since 26 Dec 2026. It was the repository [Freddylaw17/london](https://github.com/Freddylaw17/london), which keeps the earlier history. Run every command below from inside this folder.

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25258058.svg)](https://doi.org/10.5281/zenodo.25258058)

An interactive map of 4,992 churches in Greater London, set on top of public data
about the people who live around them: faith, deprivation, language, population
growth, transport, schools, house prices and crime, ward by ward (684 wards in
33 boroughs). It includes the Church Presence Gap Index, which ranks wards by how
far church presence falls short of local need.

**Live site:** https://churchmaps.org/london/

The page's About view ("How this ran") explains the method, every source and its
date, and the caveats.

## Research and citations

[Copy a citation, download the area table or report a correction](https://churchmaps.org/research/#london).
For a live map, include the access date and the settings you used. For an area
table, cite the matching revision and edition. Check the rights on each file before archiving. The borough-count archive excludes contact details and ward-level indicators.

The map and an aggregate-only deposit are separate research outputs.
Do not use a whole-repository release to publish an area table.
See the [archive checklist](https://github.com/Freddylaw17/freddylaw17.github.io/tree/main/research).

## The data

The source of truth is the JSON in [`data/`](data/). Each file can be downloaded
and used on its own.

| File | Contents |
|---|---|
| `churches.json` | 4,992 churches, 96 fields: name, denomination, borough, ward, address, coordinates and how they were found (`location_basis`), contacts, service times, languages, finances and five-year history (for registered charities), sources. `n` is the id: the charity number for registered charities, `OS…` for OpenStreetMap, `RC…` for Catholic parishes, `WEB…` for churches found only on their own website. |
| `attendance_reported.json` | Sunday attendance for the 224 churches that publish a figure, with what is counted, the year and the source, keyed by `n`. No estimates. |
| `donation_history.json` | Donation and reserves trends, keyed by `n`. |
| `wards.json` | 684 wards with all ward statistics shown on the map. |
| `ward_boundaries.geojson` | Ward boundaries (2024 wards, `ward24_code`). |
| `boroughs.geojson` | The 33 London boroughs (incl. the City). |
| `ward_languages.json` | Main languages by ward (Census 2021). |
| `about.json` | The About page text. |
| `known_issues.json` | Churches whose point lies outside the borough or ward their record names: open questions, see below. |

Made from those by `scripts/build.py` (do not edit by hand):

| File | Contents |
|---|---|
| `churches.csv` | `churches.json` as one flat table (lists joined with `; `, nested values as JSON). |
| `church_finances.csv` | One row per charity per financial year (`n`, `name`, `fy`, `income`, `spend`). |
| `wards.csv` | `wards.json` as a table. |
| `churches_points.geojson` | Every church as a point, for QGIS, kepler.gl and similar. |
| `js/*.js` | The same JSON wrapped as `const NAME=…;`, which is what the page loads. |

Further map layers live at the repository root because the page loads them from
there: `layers.json` (schools, TfL, Opportunity Areas and others), `streets.json`
(street names, OS Open Roads), `osbase/` (OS Open Zoomstack vector tiles for the
base map), and the add-on scripts `ur7.js`, `act8.js`, `dots8.js`, `bar9.js`,
`sg9.js`.

**Licence:** data under the Open Database License 1.0 ([`data/LICENSE.md`](data/LICENSE.md)),
because part of it comes from OpenStreetMap; code under MIT ([`LICENSE`](LICENSE)).
Sources and their notices: [`NOTICE.md`](NOTICE.md). Citation: [`CITATION.cff`](CITATION.cff).

## Borough pages

`borough/` holds a plain page for each of the 33 boroughs and a ranking page
(https://churchmaps.org/london/borough/), so search engines and AI assistants can
read and quote the figures without running the map. They are built by
`scripts/build_area_pages.py` with the same formulas as the map's borough card:
ward figures averaged, weighted by residents; churches counted by their `borough`
field. GitHub Actions fails if they are out of date.

## Brand look

Every page carries the ChurchMaps brand look (Marine 1.2), applied by `scripts/brand_look.py`:
the shared site header and fonts on the content pages, and a Marine masthead with the ChurchMaps
mark on the map page. The map's colour ramp, legend wording and dark theme are not changed by it.

- `scripts/build_area_pages.py` applies it to every page it writes. After editing any other page
  by hand, run `python3 scripts/brand_look.py`; `--check` fails in CI if a page lacks it.
- `scripts/brand/header.snippet` and `scripts/brand/fonts.snippet` are copies of the files in
  `brand/` of the main repository (freddylaw17.github.io). When the header changes there, copy
  them here again and re-run the script. The stylesheet `/brand/brand.css` is served by the main
  repository, so opening a content page from this folder alone shows it without that stylesheet.

## Reporting a correction

Each church card has a **Suggest a correction or add information** link. It opens a
short [Google Form](https://docs.google.com/forms/d/e/1FAIpQLSdaLDKCJtkuvz92Xxd69RItHqAGXkJtExk556lm7zQhsX7q_A/viewform) with the map, church ID and name filled in; no sign-in
is needed. Corrections are checked against a source before the data changes.
You can also open an issue on GitHub.

## Running it locally

Serve the folder over HTTP (opening `index.html` as a file will not load the base map):

```sh
python3 -m http.server 8000
# then open http://localhost:8000
```

## Changing the data

1. Edit the JSON in `data/`.
2. Run `python3 scripts/build.py` to regenerate the CSV, GeoJSON and `data/js/` copies.
   `data/js/churches.js` holds only what the map, list and filters need; the rest of each church
   card is in `data/js/church/<borough>.js`, which the page fetches when a card is opened.
   `node tests/data_split_check.js` checks that the two parts together equal `churches.json`.
3. Run `python3 scripts/validate.py` to check the data.
4. Run `python3 scripts/build_area_pages.py` to rebuild the borough pages in `borough/`.

All three scripts use only the Python standard library. GitHub Actions runs them on
every push and pull request, and checks that every file the page loads exists.

**Page check.** `node tests/page_check.js` opens the page in a real browser
(Playwright, Chromium), on a phone and a desktop screen, with a slowed-down
processor and a slow line. It fails if the page throws a JavaScript error, if the
markers or ward areas on the map do not match the data, if the markers are drawn
more than once at start-up, if the layout shift (CLS) is over 0.1, or if the tabs,
search, church card or compare table stop working. It also checks that
`vendor/leaflet-1.9.4.js` is the published file. GitHub Actions runs it on every
push. To run it yourself: `npm install --no-save playwright`, then
`npx playwright install chromium`.

**Map layout.** `node tests/map_layout_check.js` checks the phone map height, the colour key, the card
panel, 44 px controls, that no panel hides London on a desktop, and card details on demand.

**Phone layout and accessibility.** `node tests/phone_a11y_check.js` serves the
page at /london/ as churchmaps.org does and opens it on 360 and 390 px phones and a
1366 px laptop, with web fonts blocked (the worst case). It fails if the page is
wider than the phone or scrolls sideways, if a header, tab or map button has its
text cut off or sits off screen, if there is no visible "ChurchMaps" link to the
home page, if axe-core finds any WCAG 2.2 A or AA problem, or if the Google Fonts
stylesheet blocks the first paint. These are the same rules as the city maps in
the main churchmaps.org repository (24 Dec 2026). GitHub Actions runs it on every
push (`.github/workflows/check-phone-a11y.yml`). To run it yourself:
`npm install --no-save playwright axe-core`, then `npx playwright install chromium`.

`validate.py` checks required fields and types, unique ids, that every point is
inside Greater London, that every named borough and ward exists, and that every
point lies inside the borough and the ward its record names.

- **Points checked against postcodes.** Every full postcode was looked up in the
  ONS Postcode Directory (via postcodes.io; `scripts/fetch/postcodes.py`, run
  monthly in GitHub Actions, result in `data/sources/postcodes_io.json`).
  `scripts/apply_postcodes.py` then moved 205 points to their postcode's centre
  (93 that lay inside another borough, 112 more than 500 m from their own
  postcode), only where the postcode lies in the borough the record lists. Each
  move was logged in `data/review/london_point_moves.csv`; 192 of the 205 were later
  corrected or hidden (see "Meeting places" below), and the log now holds the other 13. For records not placed
  on a church building, the distance from point to postcode fell from
  1,117 m to 65 m at the 90th percentile; 3 remain more than 500 m away, listed with
  8 church-building points far from their postcode in
  `data/review/london_postcode_disagree.csv`.
- 10 points still lie more than 100 m inside another borough (all have no full
  postcode). They carry `point_check: "outside_borough"` and `point_borough`,
  and the page says "Map point may be wrong".
- 12 borough, 19 ward and 19 ward-to-borough mismatches lie within 100 m of a
  boundary: the ward and borough layers are drawn at different detail.

Ward-level figures in `data/wards.json` (churches per ward and the measures
built on them), the distance grid and the "churches needed" figures were rebuilt
on 28 December 2026 by `build/london/ward_rebuild.py`, from the moved points and
the merged records below. Its opening note says what the rebuilt method
reproduces exactly and what only closely. `data/review/london_ward_changes_2026_12_28.csv`
gives each ward before and after.

Church accounts: `scripts/fetch/charity_register.py` downloads the Charity Commission extract on the
1st of each month and keeps the lines for our churches in `data/sources/charity_register.json`.
`scripts/apply_charity_register.py --check` says which churches have newer accounts and which charities have
left the register; without `--check` it updates them, renumbers the spending ranks and logs each change in
`data/review/london_accounts_updates.csv`. Then run `scripts/build.py`, `scripts/build_area_pages.py` and
`../build/london/ward_rebuild.py`, and check the totals in `scripts/findings_body.html` and `data/about.json`.
Records whose address is withheld are not looked up. A record with `acc_from` shows an earlier charity's accounts.

Website facts: `data/review/london_website_facts.csv` holds denominations, service times and languages read on
churches' own websites, one line per fact with the words on the page. `scripts/apply_website_facts.py` fills blank
fields from it.

Meeting places: `data/review/london_meeting_places.csv` lists churches placed at the meeting place their own website
gives, with the words and page. `scripts/apply_postcodes.py` had moved most of them to the charity's registered
postcode; `scripts/apply_meeting_places.py` puts them back and corrects links listed in
`data/review/london_website_links.csv`. Both can be checked with `--check`. Addresses that no public
source confirms as a meeting place are listed, without the address, in `data/review/london_address_hidden.csv` and are
shown like the addresses the register withholds.

Corrections from visitors: each one sent through the "Suggest a correction" form is checked on the church's own
website before it is used, and applied by a dated script such as `scripts/migrations/2026_12_30_visitor_corrections.py`.
Who sent it is not stored in this repository.

Duplicate records: `data/review/london_duplicate_check.csv` lists the 144 pairs of
nearby records with the same website or a similar name, with a verdict for each.
101 pairs were the same church listed twice (two charity registrations, or the
register and a building), so 99 records were merged into the fuller one
(`scripts/migrations/2026_12_28b_merge_duplicates.py`,
`data/review/london_merged_records.csv`). The kept record carries the old ids in
`merged_ids`, so old links still open it. Accounts were not added together.
Records whose address is withheld were not searched.

All of them are listed in `data/known_issues.json`. A new mismatch, or a listed
one that no longer occurs, fails the check; after a fix run
`python3 scripts/validate.py --update-known`.

Other fields set by `scripts/migrations/2026_12_09_location_fields.py`:

- `location_precision`: `building` (OpenStreetMap church building), `address`
  (geocoded address), `postcode` (centre of its postcode), or `ward_centroid` (address withheld; the point
  is the centre of its ward). Ward-centre points are drawn as hollow dots, and
  should be left out of distance measures or reported separately.
- `uncertain_tags`: automatic keyword labels for the `uncertain` note (location,
  denomination, match, source, contact, people, status, name, services,
  founding, finance, language, verified, review, other). In hand checks of
  random samples of 50 notes, 6–8% had a wrong or missing tag: use them to
  filter, not to count precisely.

## Known limits

- 1,689 churches give no public address (often a private home); they are shown at
  the centre of their ward.
- Roman Catholic parishes have no money figures: each diocese files one set of
  accounts for all its parishes.
- National bodies report UK-wide figures, not London-only ones; the `scope` field
  says so.
- Attendance is shown only where the church has published a figure (224 churches). Estimates for other churches were removed on 10 December 2026: a wrong figure for a named church is unfair to it, and the error was larger for Pentecostal churches.
- Contact details and service times were correct when collected and will drift.
  Corrections are welcome: see [`CONTRIBUTING.md`](CONTRIBUTING.md).
