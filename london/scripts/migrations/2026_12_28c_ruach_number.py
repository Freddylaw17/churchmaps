#!/usr/bin/env python3
"""28 Dec 2026: Ruach City Church moves to its present charity number.

The register shows charity 1046218 removed on 15 Dec 2026 ("Transfer of funds"), its assets passing to
charity 1204959, also named Ruach City Church. The record takes the new number; old links still open it.
The new charity has filed only nil accounts so far, so the card keeps the earlier charity's accounts
(`acc_from`) and says so. Idempotent.
"""
import json
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "data"
OLD, NEW = "1046218", "1204959"

path = DATA / "churches.json"
rows = json.loads(path.read_text(encoding="utf-8"))
r = next((r for r in rows if r["n"] == OLD), None)
if r is None:
    raise SystemExit("already done")
c = json.loads((DATA / "sources/charity_register.json").read_text(encoding="utf-8"))["charities"][NEW]
r["n"], r["acc_from"], r["legal_name"], r["reg_date"] = NEW, OLD, c["name"], c["registered"]
r["cio"], r["merged_ids"] = "True", [OLD]
r["register_url"] = r["register_url"].replace(OLD, NEW)
r["remark"] += (f" The church’s charity number changed from {OLD} to {NEW} when the earlier charity passed on its funds on"
                " 15 December 2026. The accounts shown were filed by the earlier charity.")
r["vn"] = [v.replace(f"charity no. {NEW}); merged", f"charity no. {OLD}); merged") for v in r["vn"]]
path.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
for f in ("attendance_reported.json", "donation_history.json"):
    text = (DATA / f).read_text(encoding="utf-8")
    if text.count(f'"{OLD}"') == 1:
        (DATA / f).write_text(text.replace(f'"{OLD}"', f'"{NEW}"'), encoding="utf-8")
print("Ruach City Church is now", NEW)
