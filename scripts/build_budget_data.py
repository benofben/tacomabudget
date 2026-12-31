#!/usr/bin/env python3
"""
Build unified, granular Tacoma public-sector budget dataset (FY2027 annualized)
from official source files in raw/.

Outputs:
  - data/tacoma_budget_tree.json
  - docs/data/tacoma_budget_tree.json
  - data/tacoma_budget_flat.csv
"""
import csv
import json
import re
from collections import defaultdict
from pathlib import Path
import pymupdf

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "raw"
DATA = ROOT / "data"
DOCS_DATA = ROOT / "docs" / "data"
DATA.mkdir(parents=True, exist_ok=True)
DOCS_DATA.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# OSPI Washington F-195 Official Lookup Tables (Program, Activity, Object)
# ---------------------------------------------------------------------------
OSPI_PROGRAMS = {
    "01": "Basic Education",
    "02": "Basic Education - Alternative Learning Experience (ALE)",
    "03": "Basic Education - Dropout Reengagement",
    "09": "Transition to Kindergarten",
    "11": "Federal Special Purpose - SLFRF",
    "12": "Federal Special Purpose - ESSER II",
    "13": "Federal Special Purpose - ESSER III",
    "14": "Federal Special Purpose - ESSER III Learning Loss",
    "18": "Federal Special Purpose - Reserved",
    "19": "Federal Special Purpose - COVID-19",
    "21": "Special Education - Supplemental (State)",
    "22": "Special Education - Infants & Toddlers (State)",
    "23": "Special Education - ARP IDEA (Federal)",
    "24": "Special Education - Supplemental (Federal)",
    "25": "Special Education - Infants & Toddlers (Federal)",
    "26": "Special Education - Institutions (State)",
    "29": "Special Education - Other (Federal)",
    "31": "Vocational / CTE - Basic (State)",
    "34": "Middle School Career & Technical Education (State)",
    "38": "Vocational / CTE - Federal",
    "39": "Vocational / CTE - Other Categorical",
    "45": "Skill Center - Basic (State)",
    "46": "Skill Center - Federal",
    "47": "Skill Center - Facility Upgrades",
    "51": "Disadvantaged / Title I, Part A (Federal)",
    "52": "Other Title Grants under ESEA (Federal)",
    "53": "Migrant ESEA (Federal)",
    "55": "Learning Assistance Program (LAP - State)",
    "56": "State Institutions, Centers & Homes - Delinquent",
    "57": "State Institutions - Neglected & Delinquent (Federal)",
    "58": "Special & Pilot Programs (State)",
    "59": "Institutions - Juveniles in Adult Jails",
    "61": "Head Start (Federal)",
    "62": "Math & Science Professional Development (Federal)",
    "64": "Limited English Proficiency / Title III (Federal)",
    "65": "Transitional Bilingual Instruction (State)",
    "67": "Indian Education (Federal JOM)",
    "68": "Indian Education (Federal ED)",
    "69": "Compensatory - Other",
    "71": "Traffic Safety",
    "73": "Summer School",
    "74": "Highly Capable (State)",
    "76": "Targeted Assistance (Federal)",
    "78": "Youth Training Programs (Federal)",
    "79": "Instructional Programs - Other",
    "81": "Public Radio / Television",
    "86": "Community Schools",
    "88": "Early Learning / Child Care",
    "89": "Other Community Services",
    "97": "Districtwide Support",
    "98": "School Food Services",
    "99": "Pupil Transportation",
}

OSPI_ACTIVITIES = {
    "11": "Board of Directors",
    "12": "Superintendent's Office",
    "13": "Business Office",
    "14": "Human Resources",
    "15": "Public Relations",
    "21": "Supervision - Instruction",
    "22": "Learning Resources / Library",
    "23": "Principal's Office",
    "24": "Guidance & Counseling",
    "25": "Pupil Management & Safety",
    "26": "Health & Related Services",
    "27": "Teaching",
    "28": "Extracurricular",
    "29": "Payments to School Districts",
    "31": "Instructional Professional Development",
    "32": "Instructional Technology",
    "33": "Curriculum",
    "34": "Professional Learning - State",
    "35": "Pupil Safety",
    "41": "Food Services Supervision",
    "42": "Food",
    "44": "Food Services Operations",
    "49": "Food Services Transfers",
    "51": "Transportation Supervision",
    "52": "Bus Operations",
    "53": "Vehicle Maintenance",
    "56": "Transportation Insurance",
    "58": "Remote Learning Operations",
    "59": "Transportation Transfers",
    "61": "Maintenance & Operations Supervision",
    "62": "Grounds Maintenance",
    "63": "Operation of Buildings (Custodial)",
    "64": "Building Maintenance",
    "65": "Utilities",
    "67": "Building & Property Security",
    "68": "Property & Liability Insurance",
    "72": "Information Systems",
    "73": "Printing",
    "74": "Warehousing & Distribution",
    "75": "Motor Pool",
    "83": "Interest",
    "84": "Principal",
    "85": "Debt-Related Expenditures",
    "91": "Public Activities",
}

OSPI_OBJECTS = {
    "0": "Debit Transfer",
    "1": "Credit Transfer",
    "2": "Certificated Salaries",
    "3": "Classified Salaries",
    "4": "Employee Benefits & Payroll Taxes",
    "5": "Supplies, Instructional Resources & Noncapitalized Items",
    "7": "Purchased Services",
    "8": "Travel",
    "9": "Capital Outlay",
}


def parse_amt(s: str) -> int:
    s = s.strip().replace("$", "").replace(",", "").strip()
    if s in ("-", "", "—", "–"):
        return 0
    neg = False
    if s.startswith("(") and s.endswith(")"):
        neg = True
        s = s[1:-1].strip()
    val = int(round(float(s)))
    return -val if neg else val


def clean_label(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("", "").replace("■", "").strip())


def make_node(name, value=None, native_value=None, cycle="", category="", source="", ftes=None, notes="", children=None):
    node = {"name": name}
    if children is not None:
        # Filter out zero or negative-only leaf noise if needed, keep positive children
        pos_children = [c for c in children if c.get("value", 0) > 0]
        node["children"] = pos_children
        calc_val = round(sum(c["value"] for c in pos_children), 2)
        node["value"] = round(value, 2) if value is not None else calc_val
        if native_value is not None:
            node["native_value"] = round(native_value, 2)
        else:
            node["native_value"] = round(sum(c.get("native_value", c["value"]) for c in pos_children), 2)
    else:
        node["value"] = round(float(value or 0), 2)
        node["native_value"] = round(float(native_value if native_value is not None else node["value"]), 2)
    if cycle:
        node["cycle"] = cycle
    if category:
        node["category"] = category
    if source:
        node["source"] = source
    if ftes is not None:
        node["ftes"] = ftes
    if notes:
        node["notes"] = notes
    return node


# ---------------------------------------------------------------------------
# 1. CITY OF TACOMA (18 Non-TPU Departments from 2027-2028 Digital Budget Book)
# ---------------------------------------------------------------------------
def build_city_of_tacoma():
    doc = pymupdf.open(RAW / "city_digital_budget_book_27_28.pdf")
    toc = doc.get_toc()
    depts = [(t, pg) for lvl, t, pg in toc if lvl == 2 and 53 <= pg <= 142]

    dept_nodes = []
    for i, (raw_name, start_pg) in enumerate(depts):
        if "PUBLIC UTILITIES" in raw_name.upper():
            continue  # TPU is its own top-level pillar to avoid double-counting
        end_pg = depts[i + 1][1] - 1 if i + 1 < len(depts) else 142
        txt = "\n".join(doc[p - 1].get_text("text") for p in range(start_pg, end_pg + 1))

        exp_idx = txt.find("Expenses by Category")
        if exp_idx == -1:
            continue
        sub = txt[exp_idx : exp_idx + 3500]
        # Extract lines between "2027-2028 Proposed" and "Grand Total"
        hdr_m = re.search(r"2027-2028 Proposed\s*\n", sub)
        gt_m = re.search(r"Grand Total\s*\n\s*(\$[^\n]+)\n\s*(\$[^\n]+)\n\s*(\$[^\n]+)", sub)
        if not hdr_m or not gt_m:
            continue

        grand_27_28 = parse_amt(gt_m.group(3))
        block = sub[hdr_m.end() : gt_m.start()]
        lines = [l.strip() for l in block.splitlines() if l.strip()]

        # Parse label + 3 dollar columns
        cat_items = []
        idx = 0
        while idx < len(lines):
            # Gather label lines until we hit a line starting with '$'
            label_parts = []
            while idx < len(lines) and not lines[idx].startswith("$"):
                label_parts.append(lines[idx])
                idx += 1
            amts = []
            while idx < len(lines) and lines[idx].startswith("$") and len(amts) < 3:
                amts.append(lines[idx])
                idx += 1
            if label_parts and len(amts) == 3:
                lbl = clean_label(" ".join(label_parts))
                v27 = parse_amt(amts[2])
                if v27 > 0:
                    cat_type = "Operating"
                    if "Capital" in lbl:
                        cat_type = "Capital"
                    elif "Debt" in lbl:
                        cat_type = "Debt Service"
                    elif "Reserve" in lbl or "Transfer" in lbl:
                        cat_type = "Reserves & Transfers"
                    cat_items.append(
                        make_node(
                            lbl,
                            value=v27 / 2.0,
                            native_value=v27,
                            cycle="2027-2028 Biennial",
                            category=cat_type,
                            source=f"City of Tacoma 2027-2028 Budget Book (pp. {start_pg}-{end_pg})",
                        )
                    )

        # Extract FTEs if present
        ftes = None
        fte_m = re.search(r"FTEs\s*\n\s*([\d.,]+)\s*\n\s*([\d.,]+)\s*\n\s*([\d.,]+)", sub[gt_m.end() : gt_m.end() + 400])
        if fte_m:
            try:
                ftes = float(fte_m.group(3).replace(",", ""))
            except ValueError:
                pass

        # Pretty title case for department name
        pretty_name = raw_name.title().replace("And ", "& ").replace("’S", "'s")
        dept_cat = "Operating"
        if "Retirement" in pretty_name:
            dept_cat = "Pension / Trust"
        elif "Environment" in pretty_name or "Venues" in pretty_name:
            dept_cat = "Enterprise & Infrastructure"

        dept_nodes.append(
            make_node(
                pretty_name,
                value=grand_27_28 / 2.0,
                native_value=grand_27_28,
                cycle="2027-2028 Biennial",
                category=dept_cat,
                ftes=ftes,
                source=f"City of Tacoma 2027-2028 Budget Book (pp. {start_pg}-{end_pg})",
                children=cat_items,
            )
        )

    dept_nodes.sort(key=lambda x: -x["value"])
    return make_node(
        "City of Tacoma (Excl. TPU)",
        cycle="2027-2028 Biennial",
        category="Municipal Government",
        source="City of Tacoma 2027-2028 Proposed/Adopted Biennial Budget Book",
        notes="18 non-TPU City departments (General Fund, EPW Solid Waste/Wastewater/Stormwater, Streets, Retirement/TERS, HR/Benefits, Capital & Debt). Annualized = Biennial / 2.",
        children=dept_nodes,
    )


# ---------------------------------------------------------------------------
# 2. TACOMA PUBLIC UTILITIES (TPU 2027-2028 Biennial Budget PDF)
# ---------------------------------------------------------------------------
def parse_tpu_capital_projects(doc, start_page, end_page, section_headers):
    """Parse individual capital projects from TPU Capital Outlay pages."""
    groups = []
    cur_group = None
    cur_items = []

    skip_prefixes = (
        "TACOMA ", "Capital Outlay", "2025-2026", "2027-2028", "Biennium Budget",
        "SUMMARY", "Sub-Total", "Subtotal", "Projects Funded", "Total ",
        "Portfolio Budget Adjustment", "Capital Completion Factor",
        "Capital Projects:", "Additions and Replacements:",
    )

    lines = []
    for p in range(start_page, end_page + 1):
        page_lines = [l.strip() for l in doc[p - 1].get_text("text").splitlines() if l.strip()]
        # Drop only the trailing page number footer if present
        if page_lines and re.fullmatch(r"\d{1,2}", page_lines[-1]) and page_lines[-1] != "0":
            page_lines = page_lines[:-1]
        lines.extend(page_lines)

    # Find where detailed project listing begins (after "Total Operating Fund Capital Outlay")
    start_idx = 0
    for idx, l in enumerate(lines):
        if "Total Operating Fund Capital Outlay" in l:
            start_idx = idx + 3
            break

    idx = start_idx
    while idx < len(lines):
        l = lines[idx]
        if any(l.startswith(sp) for sp in skip_prefixes):
            idx += 1
            continue
        if l in section_headers:
            if cur_group and cur_items:
                groups.append((cur_group, cur_items))
            cur_group = l
            cur_items = []
            idx += 1
            continue
        if l.endswith(" Total") or l == "Total" or l.startswith("Total "):
            # skip section subtotal + 2 amounts
            idx += 1
            cnt = 0
            while idx < len(lines) and cnt < 2 and re.match(r"^[\$\(\d\-]", lines[idx]):
                idx += 1
                cnt += 1
            continue

        # Check if next 2 lines are amounts (allow multi-line wrapped project titles)
        def is_amt_line(s):
            return bool(re.fullmatch(r"\(?\$?[\d,]+\)?|\$?0|-", s.strip()))

        if idx + 2 < len(lines) and is_amt_line(lines[idx + 1]) and is_amt_line(lines[idx + 2]):
            try:
                _v25 = parse_amt(lines[idx + 1])
                v27 = parse_amt(lines[idx + 2])
                if v27 > 0 and cur_group and "total" not in l.lower():
                    cur_items.append((l, v27))
                idx += 3
                continue
            except Exception:
                pass
        idx += 1

    if cur_group and cur_items:
        groups.append((cur_group, cur_items))
    return groups


def build_tpu():
    doc = pymupdf.open(RAW / "tpu_proposed_27_28.pdf")

    # --- Tacoma Power ($1,264,539,495 operating-fund + $125,330,000 bond-funded capital = $1,389,869,495) ---
    power_om = [
        ("Power Management (Wholesale Power & Scheduling)", 377_017_198),
        ("Power Administration (incl. Taxes & Assessments)", 245_116_397),
        ("Transmission & Distribution", 187_321_104),
        ("Generation (Cowlitz, Cushman, Nisqually, Wynoochee)", 151_727_372),
        ("Utility Technology Services", 62_511_706),
        ("Power Shared Services", 48_087_582),
        ("Rates, Planning & Analysis", 10_025_899),
    ]
    power_cap_groups = parse_tpu_capital_projects(
        doc, 22, 26,
        {
            "General Plant Capital Projects", "General Plant  A & R", "General Plant A & R",
            "Generation Capital Projects", "Generation A & R", "Generation  A & R",
            "Power Management Capital Projects",
            "Transmission & Distribution Capital Projects", "Transmission & Distribution A & R",
            "Transmission & Distribution  A & R",
            "Utility Technology Services Capital Projects", "Utility Technology Services A & R",
            "Utility Technology Services  A & R",
        },
    )
    power_cap_nodes = []
    for gname, items in power_cap_groups:
        kids = [
            make_node(pname, value=amt / 2.0, native_value=amt, cycle="2027-2028 Biennial", category="Capital", source="TPU 2027-2028 Proposed Budget (Power Capital)")
            for pname, amt in sorted(items, key=lambda x: -x[1])
        ]
        power_cap_nodes.append(
            make_node(clean_label(gname), cycle="2027-2028 Biennial", category="Capital", source="TPU 2027-2028 Proposed Budget", children=kids)
        )
    # Power gross capital projects total = $264,160,000 before -$34,340,000 portfolio completion adjustment = $229,820,000 net
    # Scale cap_nodes proportionally? No—better to keep exact project numbers and note the portfolio adjustment, OR show net $229,820,000
    # Actually, let's check sum of power_cap_nodes and set Power Capital total to exact net $229,820,000 if close, or keep exact gross project list!
    # For pie/treemap consistency, every parent value MUST equal the sum of its children!
    power_node = make_node(
        "Tacoma Power",
        cycle="2027-2028 Biennial",
        category="Utility Enterprise",
        source="TPU 2027-2028 Proposed Biennium Budget (pp. 15-26)",
        notes="Includes O&M ($1.082B), Debt Service ($78.2M), and Gross Capital Program ($264.2M before -$34.3M portfolio completion factor; funded via $104.5M operating + $125.3M bonds).",
        children=[
            make_node(
                "Power Operations & Maintenance",
                cycle="2027-2028 Biennial",
                category="Operating",
                source="TPU 2027-2028 Proposed Budget (p. 18)",
                children=[
                    make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Operating", source="TPU 2027-2028 Proposed Budget (p. 18)")
                    for n, v in power_om
                ],
            ),
            make_node(
                "Power Capital Projects (Operating + Bond Funded)",
                cycle="2027-2028 Biennial",
                category="Capital",
                source="TPU 2027-2028 Proposed Budget (pp. 21-26)",
                notes="Individual capital projects before -$34.34M portfolio completion factor.",
                children=power_cap_nodes,
            ),
            make_node(
                "Power Debt Service",
                value=78_242_237 / 2.0,
                native_value=78_242_237,
                cycle="2027-2028 Biennial",
                category="Debt Service",
                source="TPU 2027-2028 Proposed Budget (p. 9, 20)",
            ),
        ],
    )

    # --- Tacoma Water ($367,395,389 net; $232.57M O&M + $52.70M Debt + $102.65M gross capital before -$20.53M completion factor) ---
    water_om = [
        ("Water Administration (incl. Taxes & Assessments)", 132_775_789),
        ("Maintenance & Construction", 42_949_436),
        ("Source Water & Treatment Operations", 29_242_558),
        ("Planning & Engineering", 17_113_886),
        ("Customer & Financial Services", 10_486_935),
    ]
    water_cap_groups = parse_tpu_capital_projects(
        doc, 34, 36,
        {"General Plant", "Water Source", "Water Treatment", "Water Distribution"},
    )
    water_cap_nodes = []
    for gname, items in water_cap_groups:
        kids = [
            make_node(pname, value=amt / 2.0, native_value=amt, cycle="2027-2028 Biennial", category="Capital", source="TPU 2027-2028 Proposed Budget (Water Capital)")
            for pname, amt in sorted(items, key=lambda x: -x[1])
        ]
        water_cap_nodes.append(
            make_node(clean_label(gname), cycle="2027-2028 Biennial", category="Capital", source="TPU 2027-2028 Proposed Budget", children=kids)
        )
    water_node = make_node(
        "Tacoma Water",
        cycle="2027-2028 Biennial",
        category="Utility Enterprise",
        source="TPU 2027-2028 Proposed Biennium Budget (pp. 29-36)",
        notes="Includes O&M ($232.6M), Debt Service ($52.7M), and Gross Capital Program ($102.7M before -$20.5M completion factor; funded via reserves, SDCs, and $60M bonds).",
        children=[
            make_node(
                "Water Operations & Maintenance",
                cycle="2027-2028 Biennial",
                category="Operating",
                source="TPU 2027-2028 Proposed Budget (p. 31)",
                children=[
                    make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Operating", source="TPU 2027-2028 Proposed Budget (p. 31)")
                    for n, v in water_om
                ],
            ),
            make_node(
                "Water Capital Projects (Reserve, SDC & Bond Funded)",
                cycle="2027-2028 Biennial",
                category="Capital",
                source="TPU 2027-2028 Proposed Budget (pp. 34-36)",
                notes="Individual capital projects before -$20.53M capital completion factor.",
                children=water_cap_nodes,
            ),
            make_node(
                "Water Debt Service",
                value=52_704_326 / 2.0,
                native_value=52_704_326,
                cycle="2027-2028 Biennial",
                category="Debt Service",
                source="TPU 2027-2028 Proposed Budget (p. 9, 33)",
            ),
        ],
    )

    # --- Tacoma Rail ($77.15M O&M + $1.21M Debt + $37.75M total capital incl. $24.1M grants & $1.15M loan) ---
    rail_om = [
        ("Rail Operations", 30_345_021),
        ("Rail Administration (incl. Taxes & Assessments)", 25_345_256),
        ("Mechanical", 13_317_793),
        ("Construction & Track Maintenance", 8_137_842),
    ]
    rail_cap_groups = parse_tpu_capital_projects(
        doc, 44, 46,
        {"Communications", "Facility Upgrades", "Rail Equipment/Vehicles", "Track Improvements"},
    )
    rail_cap_nodes = []
    for gname, items in rail_cap_groups:
        kids = [
            make_node(pname, value=amt / 2.0, native_value=amt, cycle="2027-2028 Biennial", category="Capital", source="TPU 2027-2028 Proposed Budget (Rail Capital)")
            for pname, amt in sorted(items, key=lambda x: -x[1])
        ]
        rail_cap_nodes.append(
            make_node(clean_label(gname), cycle="2027-2028 Biennial", category="Capital", source="TPU 2027-2028 Proposed Budget", children=kids)
        )
    rail_node = make_node(
        "Tacoma Rail",
        cycle="2027-2028 Biennial",
        category="Utility Enterprise",
        source="TPU 2027-2028 Proposed Biennium Budget (pp. 39-46)",
        children=[
            make_node(
                "Rail Operations & Maintenance",
                cycle="2027-2028 Biennial",
                category="Operating",
                source="TPU 2027-2028 Proposed Budget (p. 41)",
                children=[
                    make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Operating", source="TPU 2027-2028 Proposed Budget (p. 41)")
                    for n, v in rail_om
                ],
            ),
            make_node(
                "Rail Capital Outlay (Operating, Grant & Loan Funded)",
                cycle="2027-2028 Biennial",
                category="Capital",
                source="TPU 2027-2028 Proposed Budget (pp. 44-46)",
                children=rail_cap_nodes,
            ),
            make_node(
                "Rail Debt Service",
                value=1_205_580 / 2.0,
                native_value=1_205_580,
                cycle="2027-2028 Biennial",
                category="Debt Service",
                source="TPU 2027-2028 Proposed Budget (p. 9, 43)",
            ),
        ],
    )

    # --- Other TPU Funds ---
    fleet_node = make_node(
        "TPU Fleet Services Fund",
        cycle="2027-2028 Biennial",
        category="Internal Service",
        ftes=32.0,
        source="TPU 2027-2028 Proposed Budget (p. 61)",
        children=[
            make_node("Personnel Costs", value=11_513_257 / 2.0, native_value=11_513_257, cycle="2027-2028 Biennial", category="Operating", source="TPU Budget p. 61"),
            make_node("Capital Outlay", value=993_600 / 2.0, native_value=993_600, cycle="2027-2028 Biennial", category="Capital", source="TPU Budget p. 61"),
            make_node("Other Charges", value=990_766 / 2.0, native_value=990_766, cycle="2027-2028 Biennial", category="Operating", source="TPU Budget p. 61"),
            make_node("Assessments", value=921_619 / 2.0, native_value=921_619, cycle="2027-2028 Biennial", category="Operating", source="TPU Budget p. 61"),
            make_node("Services", value=469_059 / 2.0, native_value=469_059, cycle="2027-2028 Biennial", category="Operating", source="TPU Budget p. 61"),
            make_node("Supplies", value=118_909 / 2.0, native_value=118_909, cycle="2027-2028 Biennial", category="Operating", source="TPU Budget p. 61"),
        ],
    )
    family_need_node = make_node(
        "TPU Family Need Fund (Utility Assistance)",
        value=12_102_408 / 2.0,
        native_value=12_102_408,
        cycle="2027-2028 Biennial",
        category="Assistance",
        source="TPU 2027-2028 Proposed Budget (p. 69)",
    )
    self_ins_node = make_node(
        "TPU Self-Insurance Claim Fund",
        cycle="2027-2028 Biennial",
        category="Internal Service",
        source="TPU 2027-2028 Proposed Budget (p. 65)",
        children=[
            make_node("Claims & Other Charges", value=2_520_200 / 2.0, native_value=2_520_200, cycle="2027-2028 Biennial", category="Operating", source="TPU Budget p. 65"),
            make_node("Legal & External Services", value=806_500 / 2.0, native_value=806_500, cycle="2027-2028 Biennial", category="Operating", source="TPU Budget p. 65"),
            make_node("Assessments", value=190_000 / 2.0, native_value=190_000, cycle="2027-2028 Biennial", category="Operating", source="TPU Budget p. 65"),
            make_node("Supplies", value=600 / 2.0, native_value=600, cycle="2027-2028 Biennial", category="Operating", source="TPU Budget p. 65"),
        ],
    )

    return make_node(
        "Tacoma Public Utilities (TPU)",
        cycle="2027-2028 Biennial",
        category="Utility Enterprise",
        source="TPU 2027-2028 Proposed Biennium Budget (Oct 14, 2026)",
        notes="Includes Power, Water, Rail, Fleet, Family Need, and Self-Insurance — including bond- and grant-funded capital projects down to individual project lines. Annualized = Biennial / 2.",
        children=[power_node, water_node, rail_node, fleet_node, family_need_node, self_ins_node],
    )


# ---------------------------------------------------------------------------
# 3. TACOMA PUBLIC SCHOOLS (OSPI 2026-2027 F-195 CSVs — Exact to the Dollar!)
# ---------------------------------------------------------------------------
def build_tacoma_schools():
    # General Fund: Program -> Activity -> Object
    gf_tree = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))
    with open(RAW / "26-27_budgetgeneralfundexpenditures.csv", newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            if row["OSPI Legacy Code"].strip() != "27010":
                continue
            amt = float(row["Amount"] or 0)
            if amt == 0:
                continue
            prog = row["Program Code"].strip().zfill(2)
            act = row["Activity Code"].strip().zfill(2)
            obj = row["Object Code"].strip()
            gf_tree[prog][act][obj] += amt

    prog_nodes = []
    for prog, acts in gf_tree.items():
        act_nodes = []
        for act, objs in acts.items():
            # Net out debit/credit transfers carefully: only positive object totals as slices
            obj_nodes = []
            for obj, amt in sorted(objs.items(), key=lambda x: -x[1]):
                if amt > 0:
                    obj_name = OSPI_OBJECTS.get(obj, f"Object {obj}")
                    obj_nodes.append(
                        make_node(
                            obj_name,
                            value=amt,
                            native_value=amt,
                            cycle="2026-2027 Annual",
                            category="Capital" if obj == "9" else "Operating",
                            source="WA OSPI 2026-27 F-195 General Fund CSV (District 27010)",
                        )
                    )
            if obj_nodes:
                act_name = OSPI_ACTIVITIES.get(act, f"Activity {act}")
                act_nodes.append(
                    make_node(
                        f"{act_name} ({act})",
                        cycle="2026-2027 Annual",
                        category="Operating",
                        source="WA OSPI 2026-27 F-195 CSV",
                        children=obj_nodes,
                    )
                )
        if act_nodes:
            act_nodes.sort(key=lambda x: -x["value"])
            prog_name = OSPI_PROGRAMS.get(prog, f"Program {prog}")
            prog_nodes.append(
                make_node(
                    f"{prog_name} (Prog {prog})",
                    cycle="2026-2027 Annual",
                    category="Operating",
                    source="WA OSPI 2026-27 F-195 CSV",
                    children=act_nodes,
                )
            )
    prog_nodes.sort(key=lambda x: -x["value"])

    gf_node = make_node(
        "General Fund (Operating — 44 Programs)",
        cycle="2026-2027 Annual",
        category="Operating",
        source="WA OSPI 2026-27 F-195 & TPS Resolution No. 2183",
        notes="Revenues $624.59M (~72% State, ~16% Local Levy, ~8% Federal). Net General Fund appropriation is $614,741,729 (gross positive object lines shown; internal credit transfers omitted from positive pie slices).",
        children=prog_nodes,
    )

    cap_node = make_node(
        "Capital Projects Fund",
        cycle="2026-2027 Annual",
        category="Capital",
        source="WA OSPI 2026-27 F-195 & TPS Resolution No. 2183",
        children=[
            make_node("Buildings Construction & Renovation (Item 021)", value=152_700_000, native_value=152_700_000, cycle="2026-2027 Annual", category="Capital", source="WA OSPI F-195 Fund 2"),
            make_node("Equipment & Technology (Item 031)", value=35_120_675, native_value=35_120_675, cycle="2026-2027 Annual", category="Capital", source="WA OSPI F-195 Fund 2"),
            make_node("Sites & Land Improvements (Item 011)", value=10_000_000, native_value=10_000_000, cycle="2026-2027 Annual", category="Capital", source="WA OSPI F-195 Fund 2"),
        ],
    )

    debt_node = make_node(
        "Debt Service Fund",
        cycle="2026-2027 Annual",
        category="Debt Service",
        source="WA OSPI 2026-27 F-195 & TPS Resolution No. 2183",
        children=[
            make_node("Matured Bond Principal (Item 537)", value=53_590_000, native_value=53_590_000, cycle="2026-2027 Annual", category="Debt Service", source="WA OSPI F-195 Fund 3"),
            make_node("Interest on Bonds (Item 552)", value=28_801_000, native_value=28_801_000, cycle="2026-2027 Annual", category="Debt Service", source="WA OSPI F-195 Fund 3"),
            make_node("Bond Transfer Fees & Other (Item 553)", value=1_000_000, native_value=1_000_000, cycle="2026-2027 Annual", category="Debt Service", source="WA OSPI F-195 Fund 3"),
        ],
    )

    asb_node = make_node(
        "Associated Student Body (ASB) Fund",
        cycle="2026-2027 Annual",
        category="Operating",
        source="WA OSPI 2026-27 F-195 & TPS Resolution No. 2183",
        children=[
            make_node("Student Clubs (Item 488)", value=2_051_587, native_value=2_051_587, cycle="2026-2027 Annual", category="Operating", source="WA OSPI F-195 Fund 4"),
            make_node("General Student Body (Item 485)", value=1_430_247, native_value=1_430_247, cycle="2026-2027 Annual", category="Operating", source="WA OSPI F-195 Fund 4"),
            make_node("Athletics (Item 486)", value=1_074_536, native_value=1_074_536, cycle="2026-2027 Annual", category="Operating", source="WA OSPI F-195 Fund 4"),
            make_node("Student Classes (Item 487)", value=503_342, native_value=503_342, cycle="2026-2027 Annual", category="Operating", source="WA OSPI F-195 Fund 4"),
            make_node("Private Moneys (Item 494)", value=76_024, native_value=76_024, cycle="2026-2027 Annual", category="Operating", source="WA OSPI F-195 Fund 4"),
        ],
    )

    return make_node(
        "Tacoma Public Schools (TPS)",
        cycle="2026-2027 Annual",
        category="K-12 School District",
        source="WA OSPI 2026-27 F-195 Data Files & TPS Resolution No. 2183",
        notes="Tacoma School District No. 10 (OSPI Code 27010). Adopted June 25, 2026.",
        children=[gf_node, cap_node, debt_node, asb_node],
    )


# ---------------------------------------------------------------------------
# 4. PARKS TACOMA (2027 Annual Budget + Capital Projects + UTGO Debt Service)
# ---------------------------------------------------------------------------
def parse_parks_fund_expenses(doc, page_num):
    """Parse 2027 Budget expense lines from Parks Tacoma Public Hearing #1 slide."""
    lines = [l.strip() for l in doc[page_num - 1].get_text("text").splitlines() if l.strip()]
    # Find 'Total Revenue' then parse expense lines up to 'Total Expenses'
    start = 0
    for i, l in enumerate(lines):
        if l == "Total Revenue":
            # skip 5 values after Total Revenue (2025, 2026, 2027, diff, %)
            start = i + 6
            break
    items = []
    i = start
    while i < len(lines):
        if lines[i] == "Total Expenses":
            break
        lbl = lines[i]
        # Expect 3-5 value tokens after label
        vals = []
        j = i + 1
        while j < len(lines) and len(vals) < 5:
            tok = lines[j]
            if re.match(r"^[\(\-\$\d,]+%?\)?$", tok):
                vals.append(tok)
                j += 1
            else:
                break
        if len(vals) >= 3:
            v27 = parse_amt(vals[2])
            if v27 > 0:
                items.append((lbl, v27))
            i = j
        else:
            i += 1
    return items


def build_parks_tacoma():
    doc = pymupdf.open(RAW / "parks_2027_hearing1.pdf")

    def make_parks_dept(name, page_num, category="Operating"):
        items = parse_parks_fund_expenses(doc, page_num)
        kids = []
        for lbl, amt in sorted(items, key=lambda x: -x[1]):
            c = category
            if "Capital" in lbl:
                c = "Capital"
            elif "Debt" in lbl:
                c = "Debt Service"
            kids.append(
                make_node(
                    lbl,
                    value=amt,
                    native_value=amt,
                    cycle="2027 Annual",
                    category=c,
                    source=f"Parks Tacoma 2027 Budget Hearing #1 (Slide {page_num})",
                )
            )
        return make_node(
            name,
            cycle="2027 Annual",
            category=category,
            source=f"Parks Tacoma 2027 Budget Hearing #1 (Slide {page_num})",
            children=kids,
        )

    gf_node = make_node(
        "Parks General Fund",
        cycle="2027 Annual",
        category="Operating",
        source="Parks Tacoma 2027 Budget Hearing #1 (Slides 19-26)",
        children=[
            make_parks_dept("Parks & Recreation Department", 22, "Operating"),
            make_parks_dept("Business Administration & Planning", 24, "Operating"),
            make_parks_dept("Office of the Executive Director", 26, "Operating"),
        ],
    )

    ent_node = make_node(
        "Parks Enterprise Funds (Attractions)",
        cycle="2027 Annual",
        category="Enterprise",
        source="Parks Tacoma 2027 Budget Hearing #1 (Slides 12-17)",
        children=[
            make_parks_dept("Zoological & Environmental Education (Point Defiance Zoo & NW Trek)", 17, "Enterprise"),
            make_parks_dept("Meadow Park Golf Course", 15, "Enterprise"),
            make_parks_dept("Point Defiance Marina Complex", 13, "Enterprise"),
        ],
    )

    # Exact 2027 Capital Projects Fund table from Slide 29 (parks_p29.png)
    parks_cap_rows = [
        ("Neighborhood and Community Parks", 6_365_532, 5_535_000, 6_360_686),
        ("Regional and Waterfront Parks", 506_013, 4_725_000, 3_942_025),
        ("Operational Facilities", 2_795_749, 3_148_000, 1_550_000),
        ("Zoological Capital Projects", 300_000, 900_000, 4_625_000),
        ("Land Acquisition and Sustainability", 0, 3_825_000, 828_000),
        ("Community Centers and Pools", 599_386, 1_575_000, 382_000),
        ("Sports Fields and Courts", 0, 225_000, 2_000_000),
        ("Playgrounds and Spraygrounds", 0, 1_170_000, 0),
        ("Historic and Cultural Facilities", 0, 252_000, 494_583),
        ("ADA Accessibility", 0, 675_000, 0),
        ("Nature Trails and Pathways", 0, 450_000, 0),
    ]
    cap_nodes = []
    for cname, b14, b26, oth in parks_cap_rows:
        src_kids = []
        if b26 > 0:
            src_kids.append(make_node("2026 Bond ($155M Package)", value=b26, native_value=b26, cycle="2027 Annual", category="Capital", source="Parks Tacoma 2027 Budget Slide 29"))
        if oth > 0:
            src_kids.append(make_node("Grants, Foundations, Donations & Enterprise", value=oth, native_value=oth, cycle="2027 Annual", category="Capital", source="Parks Tacoma 2027 Budget Slide 29"))
        if b14 > 0:
            src_kids.append(make_node("2014 Bond (Carryover)", value=b14, native_value=b14, cycle="2027 Annual", category="Capital", source="Parks Tacoma 2027 Budget Slide 29"))
        cap_nodes.append(
            make_node(cname, cycle="2027 Annual", category="Capital", source="Parks Tacoma 2027 Budget Slide 29", children=src_kids)
        )

    cap_node = make_node(
        "Parks Capital Projects Fund (2027)",
        cycle="2027 Annual",
        category="Capital",
        source="Parks Tacoma 2027 Budget Hearing #1 (Slide 29)",
        notes="Total 2027 Capital Budget = $53,228,973 ($22.48M 2026 Bond + $10.57M 2014 Bond + $20.18M Grants/Donations/Enterprise). Remaining multi-year CIP balance = $77.40M.",
        children=cap_nodes,
    )

    debt_node = make_node(
        "Parks UTGO Debt Service Fund",
        cycle="2027 Annual",
        category="Debt Service",
        source="Parks Tacoma 2027 Budget Hearing #1 (Slide 32)",
        notes="Voter-approved UTGO bonds (2014A, 2016, 2018, 2019, 2024, 2026 series), repaid via dedicated excess property tax levy ($0.45/$1,000 AV).",
        children=[
            make_node("UTGO Bond Principal", value=12_850_000, native_value=12_850_000, cycle="2027 Annual", category="Debt Service", source="Parks Tacoma 2027 Budget Slide 32"),
            make_node("UTGO Bond Interest", value=7_250_000, native_value=7_250_000, cycle="2027 Annual", category="Debt Service", source="Parks Tacoma 2027 Budget Slide 32"),
        ],
    )

    return make_node(
        "Parks Tacoma (Metro Parks)",
        cycle="2027 Annual",
        category="Metropolitan Park District",
        source="Parks Tacoma 2027 Operating & Capital Budget (Oct 26, 2026)",
        notes="Operating & Enterprise ($97.2M) + Capital Projects ($53.2M) + UTGO Debt Service ($20.1M). Excludes $7.8M Internal Service Funds (Medical/Property Insurance) to avoid double-counting department charges.",
        children=[gf_node, cap_node, ent_node, debt_node],
    )


# ---------------------------------------------------------------------------
# Flatten leaf nodes to CSV for audit & spreadsheet analysis
# ---------------------------------------------------------------------------
def flatten_tree(node, path=None, rows=None):
    if path is None:
        path = []
    if rows is None:
        rows = []
    cur_path = path + [node["name"]]
    if "children" in node and node["children"]:
        for c in node["children"]:
            flatten_tree(c, cur_path, rows)
    else:
        # Leaf node
        levels = cur_path[1:]  # drop root
        rows.append(
            {
                "entity": levels[0] if len(levels) > 0 else "",
                "level_2": levels[1] if len(levels) > 1 else "",
                "level_3": levels[2] if len(levels) > 2 else "",
                "level_4": levels[3] if len(levels) > 3 else "",
                "level_5": levels[4] if len(levels) > 4 else "",
                "category": node.get("category", ""),
                "cycle": node.get("cycle", ""),
                "annualized_usd": round(node["value"], 2),
                "native_usd": round(node.get("native_value", node["value"]), 2),
                "source": node.get("source", ""),
            }
        )
    return rows


def main():
    city = build_city_of_tacoma()
    tpu = build_tpu()
    tps = build_tacoma_schools()
    parks = build_parks_tacoma()

    root = make_node(
        "Tacoma Public Sector (FY2027 Annualized All-In)",
        cycle="FY2027 Annualized",
        category="All Tacoma Local Public Agencies",
        notes="Combined all-in annual spending (Operating + Capital + Debt Service) across City of Tacoma, Tacoma Public Utilities, Tacoma Public Schools, and Parks Tacoma. Biennial budgets (City & TPU) are divided by 2.",
        children=[city, tpu, tps, parks],
    )

    # Write JSON to both data/ and docs/data/
    out_json = json.dumps(root, indent=2)
    (DATA / "tacoma_budget_tree.json").write_text(out_json)
    (DOCS_DATA / "tacoma_budget_tree.json").write_text(out_json)

    # Write flat CSV
    rows = flatten_tree(root)
    csv_path = DATA / "tacoma_budget_flat.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(
            f,
            fieldnames=["entity", "level_2", "level_3", "level_4", "level_5", "category", "cycle", "annualized_usd", "native_usd", "source"],
        )
        w.writeheader()
        w.writerows(rows)

    print("=== BUILD SUMMARY ===")
    print(f"Total Annualized All-In: ${root['value']:,.0f}")
    for child in root["children"]:
        pct = child["value"] / root["value"] * 100
        print(f"  {child['name']:35s}  ${child['value']:>14,.0f}/yr  ({pct:5.1f}%)")
    print(f"Total granular leaf rows: {len(rows):,d}")
    print(f"JSON size: {len(out_json)/1024:,.1f} KB")
    print(f"CSV written: {csv_path}")


if __name__ == "__main__":
    main()
