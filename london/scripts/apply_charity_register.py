#!/usr/bin/env python3
"""Bring church accounts up to date from data/sources/charity_register.json (offline).

Only charities that have filed a newer year than the one shown are changed. For them: latest year, income,
spending, the last five years, the yearly average (mean of up to three latest years with spending), Part A
and Part B figures, and whether the latest accounts came in on time. Spending ranks are then numbered again.
Each change is logged in data/review/london_accounts_updates.csv. Charities taken off the register are listed,
never removed: a person decides, because a removal is often a move to a new charity number.

A record with `acc_from` shows the accounts of its earlier charity until its own number has spending to show.

  python3 scripts/apply_charity_register.py            apply
  python3 scripts/apply_charity_register.py --check    say what is waiting; fails only if applying would not be repeatable
"""
import copy
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
LOG = DATA / "review/london_accounts_updates.csv"
PART_B = ["inc_donations", "inc_trading", "inc_charitable", "inc_investments", "inc_other", "exp_raising", "exp_charitable",
          "exp_other", "exp_grants", "reserves", "investments", "cash", "funds_unrestricted", "funds_restricted", "funds_total",
          "employees", "pb_total", "pb_fy"]


def update(r, c):
    end, income, spend, due, received = c["years"][-1]
    r["fy_end"], r["income"], r["spend"] = end, income, spend
    r["history"] = [{"fy": y[0], "income": y[1], "spend": y[2]} for y in c["years"]]
    spent = [y for y in c["years"] if y[2] > 0][-3:]
    if spent:
        first, last = spent[0][0][:4], spent[-1][0][:4]
        r["spend3"], r["spend3_n"] = round(sum(y[2] for y in spent) / len(spent)), len(spent)
        r["spend3_yrs"] = first if first == last else f"{first}–{last}"
    if received and due:
        r["on_time"] = received <= due
    for k in PART_B:
        if c.get("b") and (c["b"].get(k) is not None or k in r):
            r[k] = c["b"].get(k)
    a = c.get("a") or {}
    if a.get("volunteers") is not None:
        r["volunteers"] = a["volunteers"]
    if a:
        r["staff_over_60k"] = bool(a["over_60k"])
        r["govt_funding"] = bool(a["gov_contracts"] or a["gov_grants"])


def rank(rows):
    """By average yearly spending; national bodies are not ranked. Equal spending keeps the earlier order."""
    ranked = [r for r in rows if r["src"] == "cc" and r["scope"] != "National body" and (r.get("spend3") or 0) > 0]
    ranked.sort(key=lambda r: (-r["spend3"], r.get("rank") or 10**9, str(r["n"])))
    place = {id(r): i for i, r in enumerate(ranked, 1)}
    for r in rows:
        i = place.get(id(r))
        if i is not None or r.get("rank") is not None:
            r["rank"] = i
        if i is not None and i <= 1000:
            r["rank1000"] = i
        elif r.get("rank1000") is not None:
            r.pop("rank1000")
    return len(ranked)


def apply(rows, reg):
    log, removed = [], []
    for r in rows:
        if r["src"] != "cc" or (r.get("location_basis") or "").startswith("Address withheld"):
            continue
        own, before = reg.get(str(r["n"])), r.get("fy_end")
        if own and own["status"] != "Registered":
            removed.append((r["n"], r["name"], own["removed"]))
        c = own
        if r.get("acc_from"):
            if own and any(y[2] > 0 for y in own["years"]):
                r.pop("acc_from")
            else:
                c = reg.get(str(r["acc_from"]))
        if c and c["years"] and c["years"][-1][0] > (before or ""):
            was = r.get("spend3")
            update(r, c)
            log.append([r["n"], r["name"], before or "", r["fy_end"], was if was is not None else "", r.get("spend3") or ""])
    return log, removed, rank(rows) if log else None


def main():
    src = json.loads((DATA / "sources/charity_register.json").read_text(encoding="utf-8"))
    path = DATA / "churches.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    log, removed, ranked = apply(rows, src["charities"])
    for n, name, when in removed:
        print(f"taken off the register on {when}: {name} ({n}); check for a new charity number")
    if "--check" in sys.argv:
        print(f"{len(log)} churches have newer accounts waiting (register extract {src['extract']})")
        again, _, _ = apply(copy.deepcopy(rows), src["charities"])
        sys.exit("applying twice would change the data again" if again else 0)
    if not log:
        print("accounts are up to date with the register extract of", src["extract"])
        return
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    new = not LOG.exists()
    with open(LOG, "a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        if new:
            w.writerow(["register_extract", "id", "name", "year_before", "year_now", "average_spend_before", "average_spend_now"])
        w.writerows([src["extract"], *x] for x in log)
    print(f"{len(log)} churches updated; {ranked:,} ranked. Next: scripts/build.py and the page generators")


if __name__ == "__main__":
    main()
