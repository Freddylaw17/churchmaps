#!/usr/bin/env python3
"""Download the Charity Commission's daily register extract and keep the lines for our churches.

Source: https://register-of-charities.charitycommission.gov.uk/register/full-register-download
(Open Government Licence v3.0). Four files are read: charity, and the yearly history, Part A and
Part B of the annual returns. Writes data/sources/charity_register.json:
  {"source", "retrieved", "extract", "charities": {number: {"name", "status", "removed", "registered",
   "reporting", "years": [[end, income, spend, due, received], ...], "a": {...}, "b": {...}}}}
Years without filed figures are left out; "a" and "b" hold the latest filed return.

Records whose address is withheld are not looked up, so their accounts are not refreshed.
The file is only rewritten when something changes. Changing churches.json from it is a separate,
offline step that a person reviews: scripts/apply_charity_register.py. Standard library only.
"""
import concurrent.futures as cf
import datetime
import io
import json
import re
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "sources" / "charity_register.json"
BASE = "https://ccewuksprdoneregsadata1.blob.core.windows.net/data/json/publicextract."
PART_A = {"volunteers": "count_volunteers", "over_60k": "employees_salary_over_60k",
          "gov_contracts": "charity_receives_govt_funding_contracts", "gov_grants": "charity_receives_govt_funding_grants"}
PART_B = {"inc_donations": "income_donations_and_legacies", "inc_trading": "income_other_trading_activities",
          "inc_charitable": "income_charitable_activities", "inc_investments": "income_investments", "inc_other": "income_other",
          "exp_raising": "expenditure_raising_funds", "exp_charitable": "expenditure_charitable_expenditure",
          "exp_other": "expenditure_other", "exp_grants": "expenditure_grants_institution", "reserves": "reserves",
          "investments": "assets_long_term_investment", "cash": "assets_cash", "funds_unrestricted": "funds_unrestricted",
          "funds_restricted": "funds_restricted", "funds_total": "funds_total", "employees": "count_employees",
          "pb_total": "income_total_income_and_endowments"}


def wanted(rows):
    """Charity numbers of records with an open address, with the numbers merged into them."""
    ids = set()
    for r in rows:
        if r["src"] == "cc" and not (r.get("location_basis") or "").startswith("Address withheld"):
            ids |= {str(r["n"])} | set(map(str, r.get("merged_ids") or [])) | ({str(r["acc_from"])} if r.get("acc_from") else set())
    return {i for i in ids if re.fullmatch(r"\d{5,7}", i)}


def table(name, ids):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(f"{BASE}{name}.zip", timeout=300) as r:
                blob = r.read()
            break
        except OSError:
            if attempt == 2:
                raise
    z = zipfile.ZipFile(io.BytesIO(blob))
    rows = json.loads(z.read(z.namelist()[0]).decode("utf-8-sig"))
    if len(rows) < 50_000:
        raise SystemExit(f"{name}: only {len(rows)} rows, the download looks incomplete")
    return [r for r in rows if str(r["registered_charity_number"]) in ids and not r.get("linked_charity_number")]


day = lambda v: v[:10] if v else None
num = lambda v: None if v is None else round(v)


def latest(rows):
    rows = sorted(rows, key=lambda r: (bool(r["latest_fin_period_submitted_ind"]), r["fin_period_end_date"]))
    return rows[-1] if rows else None


def main():
    ids = wanted(json.loads((ROOT / "data/churches.json").read_text(encoding="utf-8")))
    with cf.ThreadPoolExecutor(2) as pool:
        base, hist, a, b = pool.map(lambda n: table(n, ids), ["charity", "charity_annual_return_history",
                                                             "charity_annual_return_parta", "charity_annual_return_partb"])
    group = {}
    for key, rows in (("h", hist), ("a", a), ("b", b)):
        for r in rows:
            group.setdefault((key, str(r["registered_charity_number"])), []).append(r)
    out = {}
    for r in base:
        n = str(r["registered_charity_number"])
        years = sorted((x for x in group.get(("h", n), []) if x["total_gross_expenditure"] is not None),
                       key=lambda x: x["fin_period_end_date"])[-5:]
        c = {"name": r["charity_name"], "status": r["charity_registration_status"], "removed": day(r["date_of_removal"]),
             "registered": day(r["date_of_registration"]), "reporting": r["charity_reporting_status"],
             "years": [[day(x["fin_period_end_date"]), num(x["total_gross_income"]), num(x["total_gross_expenditure"]),
                        day(x["reporting_due_date"]), day(x["date_annual_return_received"])] for x in years]}
        pa, pb = latest(group.get(("a", n), [])), latest(group.get(("b", n), []))
        if pa:
            c["a"] = {k: pa[v] for k, v in PART_A.items()}
        if pb:
            c["b"] = {**{k: num(pb[v]) for k, v in PART_B.items()}, "pb_fy": day(pb["fin_period_end_date"])}
        out[n] = c
    missing = sorted(ids - set(out))
    if len(out) < 0.98 * len(ids):
        raise SystemExit(f"only {len(out)} of {len(ids)} charities found")
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    if old.get("charities") == out:
        print(f"{len(out):,} charities, nothing changed since {old['extract']}")
        return
    changed = sum(old.get("charities", {}).get(n) != c for n, c in out.items())
    head = {"source": "Charity Commission for England and Wales, full register extract (Open Government Licence v3.0)",
            "retrieved": datetime.date.today().isoformat(), "extract": day(base[0]["date_of_extract"])}
    lines = ",\n".join(f"{json.dumps(n)}: {json.dumps(out[n], ensure_ascii=False)}" for n in sorted(out, key=int))
    OUT.write_text(json.dumps(head, ensure_ascii=False, indent=1)[:-2] + ',\n "charities": {\n' + lines + "\n}}\n", encoding="utf-8")
    print(f"{len(out):,} charities, {changed:,} changed; not found: {', '.join(missing) or 'none'}")


if __name__ == "__main__":
    main()
