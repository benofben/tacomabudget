#!/usr/bin/env python3
"""Inspect City of Tacoma 2027-2028 Digital Budget Book department tables."""
import re
import pymupdf

doc = pymupdf.open("/Users/ben/antigravity/politics/tacomabudget/raw/city_digital_budget_book_27_28.pdf")
toc = doc.get_toc()
depts = [(t, pg) for lvl, t, pg in toc if lvl == 2 and 53 <= pg <= 142]

def parse_amt(s):
    s = s.strip().replace("$", "").replace(",", "").strip()
    if s in ("-", "", "—"):
        return 0
    neg = False
    if s.startswith("(") and s.endswith(")"):
        neg = True
        s = s[1:-1]
    val = int(s)
    return -val if neg else val

grand_sum = 0
non_tpu_sum = 0
for i, (name, start_pg) in enumerate(depts):
    end_pg = depts[i+1][1] - 1 if i+1 < len(depts) else 142
    txt = "\n".join(doc[p-1].get_text("text") for p in range(start_pg, end_pg+1))
    exp_idx = txt.find("Expenses by Category")
    if exp_idx == -1:
        print(f"MISSING EXPENSES: {name}")
        continue
    sub = txt[exp_idx:exp_idx+3000]
    m = re.search(r"Grand Total\s*\n\s*(\$[^\n]+)\n\s*(\$[^\n]+)\n\s*(\$[^\n]+)", sub)
    if m:
        v27 = parse_amt(m.group(3))
        grand_sum += v27
        if "PUBLIC UTILITIES" not in name.upper():
            non_tpu_sum += v27
        print(f"{name:40s}  27-28=${v27:>14,d}")
    else:
        print(f"NO MATCH: {name} -> {sub[:300]!r}")

print(f"\nALL 19 DEPTS SUM (27-28):     ${grand_sum:>15,d}")
print(f"NON-TPU 18 DEPTS SUM (27-28): ${non_tpu_sum:>15,d}")
