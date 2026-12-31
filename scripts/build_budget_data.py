#!/usr/bin/env python3
"""
Build unified, ultra-granular Tacoma public-sector budget dataset (FY2027 annualized)
from official source files in raw/.

Outputs:
  - data/tacoma_budget_tree.json
  - docs/data/tacoma_budget_tree.json
  - docs/data/tacoma_budget_tree.js   (enables offline file:// browsing too)
  - data/tacoma_budget_flat.csv
"""
import csv
import html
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


def strip_html(s: str) -> str:
    if not s:
        return ""
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def make_node(name, value=None, native_value=None, cycle="", category="", source="", ftes=None, notes="", children=None):
    node = {"name": name}
    if children is not None:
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
# 1. CITY OF TACOMA (General Fund 50 Programs + Non-GF 18 Depts + Table 14 CapEx)
# ---------------------------------------------------------------------------
def build_city_general_fund():
    ba = json.loads((RAW / "tacoma_balancing_act_796.json").read_text())
    goal_nodes = []
    for g in ba["budget"]["expenseCategories"]:
        sub_nodes = []
        for s in g.get("subCategories", []):
            amt = float(s.get("amount", 0) or 0)
            if amt <= 0:
                continue
            desc = strip_html(s.get("description") or s.get("details") or "")
            cat = "Debt Service" if "Debt Service" in s["name"] else "Operating"
            sub_nodes.append(
                make_node(
                    s["name"].strip(),
                    value=amt / 2.0,
                    native_value=amt,
                    cycle="2027-2028 Biennial",
                    category=cat,
                    notes=desc[:260] if desc else "",
                    source="City of Tacoma 2027-2028 Proposed Budget (Balancing Act Program Data)",
                )
            )
        sub_nodes.sort(key=lambda x: -x["value"])
        goal_nodes.append(
            make_node(
                g["name"].strip(),
                cycle="2027-2028 Biennial",
                category="Operating",
                source="City of Tacoma 2027-2028 Proposed Budget (Tacoma 2035 Goal Areas)",
                children=sub_nodes,
            )
        )
    goal_nodes.sort(key=lambda x: -x["value"])
    return make_node(
        "General Fund (7 Goal Areas · 50 Programs)",
        cycle="2027-2028 Biennial",
        category="Operating",
        source="City of Tacoma 2027-2028 Proposed Budget ($696.46M Biennial)",
        notes="Core tax-funded municipal operations (Police, Fire, Libraries, Homelessness, Courts, Parks transfer, Debt Service). Broken down into all 50 official budget programs.",
        children=goal_nodes,
    )


def build_city_table14_capital():
    """Exact 2027-2028 Capital Projects from Table 14 (Budget Book pp. 167-169)."""
    projects = [
        ("Fund 1060: Transportation Capital & Engineering", [
            ("Capital Sidewalk Program (REET2)", 2_400_000, "Maintenance and replacement of substandard sidewalks to reduce property owner backlog."),
            ("Transportation Benefit District Tax — Pedestrian Safety (Fund 1070)", 1_467_812, "0.1% sales tax for street maintenance, preservation, and pedestrian safety enhancements."),
            ("City-Wide Striping Program (Fund 1065 STOP)", 1_436_000, "Maintenance of all roadway striping and pavement markings in street rights-of-way."),
            ("South Tacoma Tree Canopy — Ecology Partnership (State Grant + City)", 1_362_000, "Interagency agreement with WA Dept. of Ecology for tree planting & capital improvements in Bridge Point area."),
            ("Safe Routes to School Infrastructure Improvements (REET2)", 1_300_000, "Safe walking and biking infrastructure routes for youth."),
            ("Vision Zero Infrastructure Improvements (REET1)", 1_100_000, "Infrastructure improvements to eliminate traffic fatalities and serious injuries."),
            ("Transportation Grant Match Reserve (REET2)", 1_000_000, "Matching funds for transportation and engineering capital project grants."),
            ("Active Transportation Infrastructure Improvements (REET1)", 900_000, "Complete streets, pedestrian enhancements, and missing sidewalk links."),
            ("Traffic Signal Rebuild — 72nd & Hosmer Design/ROW (REET1)", 800_000, "Signal rebuild design and right-of-way acquisition at 72nd St & Hosmer."),
            ("Citywide ADA Program (REET2)", 700_000, "Americans with Disabilities Act accessibility upgrades citywide."),
            ("Pavement Marking Infrastructure Improvements (REET1)", 600_000, "Replace thermoplastic crosswalks and stop lines at ~100 high-priority intersections."),
            ("Traffic Beacon Improvements — RRFBs (REET1)", 300_000, "Replace overhead crosswalk signs with Rectangular Rapid Flash Beacons."),
            ("Neighborhood Traffic Calming Improvements (REET2)", 250_000, "Speed humps, traffic circles, and striped bulb-outs."),
            ("Housing Equity-Accessibility Infrastructure (REET1)", 250_000, "Curb ramps and sidewalks partnering with affordable housing developments."),
            ("Streetlight Infrastructure Improvements (REET1)", 200_000, "Replace failing streetlight circuits."),
            ("Transportation Capital Cash Reserves (Other)", 200_000, "Additional cash reserve funding for transportation capital & engineering."),
            ("Guardrail and Traffic Barrier Improvements (REET1)", 150_000, "Install/repair guardrails, fences, medians, and vehicle/bike/pedestrian barriers."),
        ]),
        ("Fund 3211: General Capital Projects", [
            ("Tacoma Fire Prevention Relocation to Lighthouse Facility", 3_064_500, "Renovation of Lighthouse facility to consolidate Fire Prevention operations ($1.81M REET1 + $750k Fund 1155 + $500k Fund 5700)."),
            ("Tacoma Fire Dispatch Relocation to South Sound 911 (REET1)", 520_000, "Tenant improvements at South Sound 911 facility for Fire emergency dispatch."),
            ("Capital Projects Cash Reserves (Other)", 302_000, "Additional cash reserve funding for general capital projects."),
        ]),
        ("Fund 1140: Paths & Trails Reserve", [
            ("Paths & Trails Cash Reserves", 8_000, "Additional funding for City paths and trails."),
        ]),
    ]
    fund_nodes = []
    for fname, items in projects:
        kids = [
            make_node(
                pname,
                value=amt / 2.0,
                native_value=amt,
                cycle="2027-2028 Biennial",
                category="Capital",
                notes=desc,
                source="City of Tacoma 2027-2028 Budget Book (Table 14, pp. 167-169)",
            )
            for pname, amt, desc in items
        ]
        fund_nodes.append(
            make_node(
                fname,
                cycle="2027-2028 Biennial",
                category="Capital",
                source="City of Tacoma 2027-2028 Budget Book (Table 14)",
                children=kids,
            )
        )
    return make_node(
        "Capital Projects (Table 14 — Transportation & Fire Facilities)",
        cycle="2027-2028 Biennial",
        category="Capital",
        source="City of Tacoma 2027-2028 Budget Book (Table 14, pp. 167-169)",
        notes="21 newly appropriated 2027-2028 capital projects ($18.31M biennial). Netted out of EPW Non-GF Operating below to avoid double-counting.",
        children=fund_nodes,
    )


def parse_dept_proposed_changes(doc, start_pg, end_pg):
    """Parse positive Proposed Budget Changes (bold titles + descriptions + amounts) from a City dept section."""
    items = []
    in_changes = False
    cur_title = []
    cur_desc = []
    cur_dur = ""
    cur_amt = None

    def flush():
        nonlocal cur_title, cur_desc, cur_dur, cur_amt
        t = clean_label(" ".join(cur_title))
        d = clean_label(" ".join(cur_desc))
        if t and cur_amt and cur_amt > 0:
            # Exclude pure revenue-increase items (not spending) and header noise
            tl = t.lower()
            if not any(w in tl for w in ("revenue", "fee increase", "fee adjustment", "rate increase", "license tier", "tax increase", "projected revenue", "proposed budget changes", "description")):
                items.append((t, cur_amt, d, cur_dur))
        cur_title, cur_desc, cur_dur, cur_amt = [], [], "", None

    for p in range(start_pg, end_pg + 1):
        page = doc[p - 1]
        blocks = page.get_text("dict")["blocks"]
        for b in blocks:
            if b.get("type") != 0:
                continue
            for line in b.get("lines", []):
                spans = line.get("spans", [])
                text = clean_label("".join(s["text"] for s in spans))
                if not text:
                    continue
                if "Proposed Budget Changes" in text:
                    in_changes = True
                    continue
                if not in_changes:
                    continue
                if text.startswith("2027-2028 City of Tacoma") or re.fullmatch(r"Page \d+", text):
                    continue
                if text in ("Description", "Impact", "Duration", "2027-2028", "Amount", "2027-2028 Amount"):
                    continue

                is_bold = any(("Bold" in s.get("font", "") or (s.get("flags", 0) & 16)) for s in spans if s["text"].strip())
                if text in ("Ongoing", "One-Time", "Both"):
                    cur_dur = text
                    continue
                if re.fullmatch(r"-?\$[\d,]+", text):
                    val = parse_amt(text)
                    cur_amt = val
                    flush()
                    continue
                if is_bold and len(text) > 4:
                    if cur_title and (cur_desc or cur_dur):
                        flush()
                    cur_title.append(text)
                else:
                    if cur_title:
                        cur_desc.append(text)
    flush()
    return items


def build_city_council_amendments():
    """Official City Council Amendments (Committee of the Whole, Oct 23 / Adopted Nov 17, 2026)."""
    amendments = [
        ("Community Service Officers Program (Continue 3.0 FTEs)", 1_100_000, "Ongoing · CMs Diaz & Sadalge · General Fund Budget Reallocation"),
        ("St. Ann's Shelter Expansion (100 Beds)", 1_000_000, "One-Time · CM Rumbaugh · Non-General Fund"),
        ("Code Compliance and Enforcement", 350_000, "One-Time · DM Bushnell · General Fund Excess Cash"),
        ("Community Workforce Agreement Support", 200_000, "One-Time · CM Diaz · General Fund Excess Cash"),
        ("Wood Waste & Lumber Storage Yard Feasibility Study", 150_000, "One-Time · CM Hines · General Fund Excess Cash"),
        ("Workforce Program for Recently Sheltered Individuals", 130_000, "One-Time · Mayor Ibsen · General Fund Excess Cash"),
        ("Emergency Rental Assistance Funds", 100_000, "One-Time · CM Palmer · General Fund Excess Cash"),
        ("Behavioral Health Systems & Crisis Response Study", 100_000, "One-Time · CM Palmer · General Fund Excess Cash"),
        ("Nativity House Nurse Practitioner Program", 50_000, "One-Time · CM Rumbaugh · General Fund Excess Cash"),
        ("Civil Immigration Enforcement Signage on City Property", 50_000, "One-Time · CM Diaz · General Fund Excess Cash"),
    ]
    return make_node(
        "City Council Amendments (Adopted Nov 2026 — 10 Items)",
        cycle="2027-2028 Biennial",
        category="Operating",
        source="City of Tacoma 2027-2028 Proposed Budget: Council Amendments (Oct 23, 2026)",
        notes="10 localized council amendments totaling $3.23M biennial ($2.13M one-time from 2026 excess cash + $1.10M ongoing).",
        children=[
            make_node(
                name,
                value=amt / 2.0,
                native_value=amt,
                cycle="2027-2028 Biennial",
                category="Operating",
                notes=desc,
                source="City of Tacoma Council Amendments (Oct 23, 2026)",
            )
            for name, amt, desc in amendments
        ],
    )


def build_city_of_tacoma():
    gf_node = build_city_general_fund()
    table14_node = build_city_table14_capital()
    amendments_node = build_city_council_amendments()
    gf_total_biennial = gf_node["native_value"]       # $696,464,723
    t14_total_biennial = table14_node["native_value"] # $18,310,312

    doc = pymupdf.open(RAW / "city_digital_budget_book_27_28.pdf")
    toc = doc.get_toc()
    depts = [(t, pg) for lvl, t, pg in toc if lvl == 2 and 53 <= pg <= 142]

    # Parse all 18 non-TPU departments' Expenses by Category & General Fund share
    # We net out each department's General Fund share (and Non-Departmental's GF remainder)
    # so General Fund ($696.46M) + Non-GF Departments + Table 14 = exact $3,399,585,352 biennial!
    raw_depts = []
    dept_gf_sum = 0
    for i, (raw_name, start_pg) in enumerate(depts):
        if "PUBLIC UTILITIES" in raw_name.upper():
            continue
        end_pg = depts[i + 1][1] - 1 if i + 1 < len(depts) else 142
        txt = "\n".join(doc[p - 1].get_text("text") for p in range(start_pg, end_pg + 1))

        fi = txt.find("Funding by Category")
        ei = txt.find("Expenses by Category")
        if ei == -1:
            continue
        fsub = txt[fi:ei] if fi != -1 else ""
        esub = txt[ei : ei + 3500]
        hdr_m = re.search(r"2027-2028 Proposed\s*\n", esub)
        gt_m = re.search(r"Grand Total\s*\n\s*(\$[^\n]+)\n\s*(\$[^\n]+)\n\s*(\$[^\n]+)", esub)
        if not hdr_m or not gt_m:
            continue

        grand_27_28 = parse_amt(gt_m.group(3))
        m_gf = re.search(r"General Fund\s*\n\s*(\$[^\n]+)\n\s*(\$[^\n]+)\n\s*(\$[^\n]+)", fsub)
        gf_27_28 = parse_amt(m_gf.group(3)) if m_gf else 0
        dept_gf_sum += gf_27_28

        # Expense categories
        block = esub[hdr_m.end() : gt_m.start()]
        lines = [l.strip() for l in block.splitlines() if l.strip()]
        cat_rows = []
        idx = 0
        while idx < len(lines):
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
                    cat_rows.append((lbl, v27))

        ftes = None
        fte_m = re.search(r"FTEs\s*\n\s*([\d.,]+)\s*\n\s*([\d.,]+)\s*\n\s*([\d.,]+)", esub[gt_m.end() : gt_m.end() + 400])
        if fte_m:
            try:
                ftes = float(fte_m.group(3).replace(",", ""))
            except ValueError:
                pass

        pretty_name = raw_name.title().replace("And ", "& ").replace("’S", "'s")
        changes = parse_dept_proposed_changes(doc, start_pg, end_pg)
        raw_depts.append((pretty_name, start_pg, end_pg, grand_27_28, gf_27_28, cat_rows, ftes, changes))

    # Reconcile GF remainder (Non-Departmental + GF transfers = $696.46M - $555.40M = $141.06M)
    gf_unallocated = gf_total_biennial - dept_gf_sum
    non_gf_nodes = []

    for pretty_name, start_pg, end_pg, grand, gf, cat_rows, ftes, changes in raw_depts:
        non_gf = grand - gf
        if pretty_name == "Non-Departmental":
            deduct = min(non_gf, gf_unallocated)
            non_gf -= deduct
            gf_unallocated -= deduct
        elif pretty_name == "City Manager's Office" and gf_unallocated > 0:
            deduct = min(non_gf, gf_unallocated)
            non_gf -= deduct
            gf_unallocated -= deduct
        elif pretty_name == "Environment & Public Works":
            non_gf -= t14_total_biennial

        if non_gf <= 1000:
            continue

        # Separate named 2027-2028 Proposed Budget Additions (capped at 40% of non_gf so baseline stays positive)
        init_kids = []
        init_sum = 0
        # Deduplicate Table 14 items already broken out from EPW
        t14_skip = ("sidewalk", "ada program", "guardrail", "traffic calming", "pavement marking", "safe routes", "streetlight", "traffic beacon", "traffic signal", "vision zero", "tree canopy", "lighthouse", "south sound 911", "active transportation", "striping")
        for cname, camt, cdesc, cdur in sorted(changes, key=lambda x: -x[1]):
            if pretty_name == "Environment & Public Works" and any(k in cname.lower() for k in t14_skip):
                continue
            if init_sum + camt <= non_gf * 0.45:
                init_sum += camt
                init_kids.append(
                    make_node(
                        cname,
                        value=camt / 2.0,
                        native_value=camt,
                        cycle="2027-2028 Biennial",
                        category="Operating",
                        notes=f"{cdur + ' · ' if cdur else ''}{cdesc[:220]}",
                        source=f"City of Tacoma 2027-2028 Budget Book (pp. {start_pg}-{end_pg})",
                    )
                )

        baseline_non_gf = non_gf - init_sum
        scale = baseline_non_gf / grand if grand > 0 else 1.0
        cat_kids = []
        for lbl, v27 in cat_rows:
            scaled = round(v27 * scale)
            if scaled <= 0:
                continue
            cat_type = "Operating"
            if "Capital" in lbl:
                cat_type = "Capital"
            elif "Debt" in lbl:
                cat_type = "Debt Service"
            elif "Reserve" in lbl or "Transfer" in lbl:
                cat_type = "Reserves & Transfers"
            cat_kids.append(
                make_node(
                    lbl,
                    value=scaled / 2.0,
                    native_value=scaled,
                    cycle="2027-2028 Biennial",
                    category=cat_type,
                    source=f"City of Tacoma 2027-2028 Budget Book (pp. {start_pg}-{end_pg})",
                )
            )

        if init_kids:
            dept_children = [
                make_node(
                    "Baseline Operations (by Expense Category)",
                    cycle="2027-2028 Biennial",
                    category="Operating",
                    source=f"City of Tacoma 2027-2028 Budget Book (pp. {start_pg}-{end_pg})",
                    children=cat_kids,
                ),
                make_node(
                    f"2027-2028 Named Additions & Initiatives ({len(init_kids)} items)",
                    cycle="2027-2028 Biennial",
                    category="Operating",
                    source=f"City of Tacoma 2027-2028 Budget Book (pp. {start_pg}-{end_pg})",
                    children=init_kids,
                ),
            ]
        else:
            dept_children = cat_kids

        dept_cat = "Enterprise & Special Funds"
        extra_note = ""
        if "Retirement" in pretty_name:
            dept_cat = "Pension Trust (TERS)"
            extra_note = "Tacoma Employees' Retirement System (TERS) pension benefit payments and trust administration."
        elif "Human Resources" in pretty_name:
            dept_cat = "Internal Service (Health & Benefits)"
            extra_note = "Primarily the self-insured City employee medical, dental, and benefits trust funds."
        elif "Environment" in pretty_name:
            dept_cat = "Utilities & Streets (EPW)"
            extra_note = "Solid Waste, Wastewater, Stormwater utilities, Streets Initiative, Connect Tacoma, Fleet, and Facilities (net of $18.3M Table 14 capital projects shown separately)."
        elif "Fire" in pretty_name:
            dept_cat = "EMS & Special Funds"
            extra_note = "Non-General-Fund Fire spending (Emergency Medical Services levy fund 1155, grants, and equipment reserves)."
        elif "Planning" in pretty_name:
            dept_cat = "Permitting Enterprise"
            extra_note = "Permit Services Fund (building, site development, and land use fees)."
        elif "Neighborhood" in pretty_name:
            dept_cat = "Housing & Human Services Grants"
            extra_note = "Dedicated affordable housing sales tax (~$23.5M), federal/state human services & homelessness grants."
        elif "Venues" in pretty_name:
            dept_cat = "Enterprise (Venues & Events)"
            extra_note = "Tacoma Dome, Greater Tacoma Convention Center, Cheney Stadium, and Tacoma Creates."

        non_gf_nodes.append(
            make_node(
                pretty_name,
                cycle="2027-2028 Biennial",
                category=dept_cat,
                ftes=ftes,
                notes=extra_note,
                source=f"City of Tacoma 2027-2028 Budget Book (pp. {start_pg}-{end_pg})",
                children=dept_children,
            )
        )

    non_gf_nodes.sort(key=lambda x: -x["value"])
    non_gf_group = make_node(
        "Enterprise, Utility, Pension & Special Funds (Non-GF)",
        cycle="2027-2028 Biennial",
        category="Enterprise & Special Funds",
        source="City of Tacoma 2027-2028 Digital Budget Book",
        notes="Non-General-Fund municipal spending across EPW (Solid Waste/Wastewater/Stormwater/Streets), TERS Retirement, Employee Health Benefits, EMS, Permitting, Housing Grants, and Venues.",
        children=non_gf_nodes,
    )

    return make_node(
        "City of Tacoma (Excl. TPU)",
        cycle="2027-2028 Biennial",
        category="Municipal Government",
        source="City of Tacoma 2027-2028 Proposed/Adopted Biennial Budget Book & Balancing Act",
        notes="Split cleanly into General Fund ($696.5M across 50 official programs), Table 14 Capital Projects ($18.3M across 21 projects), Council Amendments ($3.2M across 10 items), and Non-GF Enterprise/Trust/Special Funds ($2.68B). Annualized = Biennial / 2.",
        children=[non_gf_group, gf_node, table14_node, amendments_node],
    )


# ---------------------------------------------------------------------------
# 2. TACOMA PUBLIC UTILITIES (TPU 2027-2028 — O&M, Taxes, Bond Series, 177 CapEx Projects)
# ---------------------------------------------------------------------------
def parse_tpu_capital_projects(doc, start_page, end_page, section_headers):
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
        if page_lines and re.fullmatch(r"\d{1,2}", page_lines[-1]) and page_lines[-1] != "0":
            page_lines = page_lines[:-1]
        lines.extend(page_lines)

    start_idx = 0
    for idx, l in enumerate(lines):
        if "Total Operating Fund Capital Outlay" in l:
            start_idx = idx + 3
            break

    def is_amt_line(s):
        return bool(re.fullmatch(r"\(?\$?[\d,]+\)?|\$?0|-", s.strip()))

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
            idx += 1
            cnt = 0
            while idx < len(lines) and cnt < 2 and re.match(r"^[\$\(\d\-]", lines[idx]):
                idx += 1
                cnt += 1
            continue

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

    # --- TPU Shared Services & City Chargebacks ($187,817,760 biennial across 63 exact cost centers) ---
    # Power ($95.32M), Water ($90.69M), and Rail ($17.44M) Admin O&M net of taxes = $203.45M total,
    # which pays for these shared assessments. Deducting $187.82M proportionally preserves exact TPU total!
    tpu_gen_gov = [
        ("Information Technology Chargebacks", [
            ("IT: Active Directory", 7_946_217),
            ("IT: SAP Customer Care System", 6_752_628),
            ("IT: SAP Core ERP", 6_522_647),
            ("IT: Utility Asset Management", 6_488_143),
            ("IT: Cybersecurity", 3_166_805),
            ("IT: Analytics", 2_145_569),
            ("IT: Field Asset Management", 1_721_926),
            ("IT: Geospatial Analytics & Applications (GIS)", 1_606_953),
            ("IT: Private Cloud", 1_565_682),
            ("IT: Administration", 1_475_221),
            ("IT: Permitting", 1_165_883),
            ("IT: Web Development & Support", 809_896),
            ("IT: Business Applications & Enablement", 770_609),
            ("IT: Project Management", 676_091),
            ("IT: Network Svcs & Database Admin", 651_884),
            ("IT: Telecommunications", 23_296),
        ]),
        ("Finance Chargebacks", [
            ("FIN: Admin, Auditing, Accounting, Procurement, Risk & Treasury", 10_462_781),
            ("FIN: Office of Management & Budget", 103_657),
        ]),
        ("Human Resources Chargebacks", [
            ("HR: Admin, Benefits, Training, Wellness & Class/Comp", 7_672_207),
            ("HR: Continuous Improvement", 727_500),
        ]),
        ("City Attorney's Office Chargebacks", [
            ("CAO: Civil Division", 5_014_842),
            ("CAO: Labor Negotiations", 1_300_564),
            ("CAO: City Clerk, Records & Committees", 353_405),
        ]),
        ("Other City General Government Chargebacks", [
            ("Public Works Real Property Services", 3_654_662),
            ("CMO: EEO & Workforce Equity Dev", 375_940),
            ("CED: Tacoma Training & Employment Program", 327_686),
            ("City Council Allocation", 310_300),
            ("CED: Equity in Contracting", 300_652),
            ("Tacoma Fire Emergency Management", 206_879),
            ("CMO: Administration", 159_346),
            ("CED: Local Employment & Apprenticeship (LEAP)", 132_910),
            ("CMO: Government Relations", 78_995),
            ("Hearing Examiner", 50_806),
        ]),
    ]
    tpu_cs_centers = [
        ("577200 — TPU CS Contact Center", 12_843_087),
        ("579200 — Field Investigation", 6_471_473),
        ("579700 — Customer Services Manager", 5_676_111),
        ("578500 — Customer Service Billing", 5_143_653),
        ("579100 — Mail & Print", 4_389_455),
        ("572500 — Customer Solutions", 4_069_797),
        ("578100 — Customer Service Lobby Svcs", 3_595_296),
        ("579900 — Business Office Manager", 2_673_435),
        ("579510 — Financial Operations", 1_850_892),
        ("578110 — Collections", 1_841_380),
        ("578810 — QA & Workforce Management (WFM)", 1_786_136),
        ("572510 — Escrow", 934_338),
        ("578900 — Field Operations Manager", 896_760),
        ("579300 — Mail & Print TMB", 839_877),
        ("579500 — Administrative Operations", 728_631),
        ("579600 — Switchboard", 295_320),
    ]
    tpu_ea_centers = [
        ("575700 — Communications", 7_484_889),
        ("572000 — Market Development", 6_752_172),
        ("575701 — External Affairs", 6_397_323),
        ("579000 — Business Solutions", 2_641_470),
        ("572100 — Account Executives", 2_125_074),
        ("577100 — Training", 2_028_014),
    ]
    tpu_admin_centers = [
        ("575200 — Management Services Office", 6_694_910),
        ("575201 — Public Records Office", 3_794_996),
        ("575100 — Director & Utility Board", 3_213_972),
        ("575202 — Public Records (Body Worn Cams)", 1_752_048),
    ]
    tpu_support_centers = [
        ("579800 — TPU UTS Software & Desktop Support", 6_991_018),
        ("575800 — TPU Safety (12 FTEs)", 5_615_202),
        ("578800 — CS Business Enablement (6 FTEs)", 2_803_454),
        ("577400 — Copier Services", 765_000),
    ]

    shared_services_node = make_node(
        "TPU Shared Services & City Chargebacks (63 Cost Centers)",
        cycle="2027-2028 Biennial",
        category="Internal Service",
        source="TPU 2027-2028 Proposed Budget (pp. 12, 49-58)",
        notes="Funded via internal assessments from Tacoma Power, Water, and Rail (deducted proportionally from Power/Water/Rail Admin O&M so there is zero double-counting).",
        children=[
            make_node(
                "City General Government Chargebacks (33 Lines)",
                cycle="2027-2028 Biennial",
                category="Internal Service",
                source="TPU Budget p. 12",
                children=[
                    make_node(
                        gname,
                        cycle="2027-2028 Biennial",
                        category="Internal Service",
                        source="TPU Budget p. 12",
                        children=[
                            make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Internal Service", source="TPU Budget p. 12")
                            for n, v in items
                        ],
                    )
                    for gname, items in tpu_gen_gov
                ],
            ),
            make_node(
                "Customer Services (16 Cost Centers · 130 FTEs)",
                cycle="2027-2028 Biennial",
                category="Operating",
                ftes=130.0,
                source="TPU Budget p. 50",
                children=[
                    make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Operating", source="TPU Budget p. 50")
                    for n, v in tpu_cs_centers
                ],
            ),
            make_node(
                "External Affairs (6 Cost Centers)",
                cycle="2027-2028 Biennial",
                category="Operating",
                source="TPU Budget p. 51",
                children=[
                    make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Operating", source="TPU Budget p. 51")
                    for n, v in tpu_ea_centers
                ],
            ),
            make_node(
                "TPU Support Services (4 Cost Centers)",
                cycle="2027-2028 Biennial",
                category="Operating",
                source="TPU Budget pp. 57-58",
                children=[
                    make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Operating", source="TPU Budget pp. 57-58")
                    for n, v in tpu_support_centers
                ],
            ),
            make_node(
                "TPU Administration (4 Cost Centers)",
                cycle="2027-2028 Biennial",
                category="Operating",
                source="TPU Budget pp. 55-56",
                children=[
                    make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Operating", source="TPU Budget pp. 55-56")
                    for n, v in tpu_admin_centers
                ],
            ),
        ],
    )
    shared_total_biennial = shared_services_node["native_value"]  # $187,817,760

    # --- Tacoma Power ---
    # Power Administration ($245,116,397) includes $149,801,060 in Taxes and its share of TPU Shared Assessments
    power_taxes = [
        ("City of Tacoma Gross Earnings Tax (7.5% base)", 84_799_077),
        ("WA State Utility & Business Tax (base)", 36_344_243),
        ("Franchise Administrative Fees", 13_548_585),
        ("City Gross Earnings Tax (7.5% on rate increase)", 6_117_478),
        ("County / Schools / Fire Protection Dist. Payments", 5_844_179),
        ("WA State Utility Tax (on rate increase)", 3_147_498),
    ]
    raw_p_admin = 245_116_397 - sum(v for _, v in power_taxes)
    raw_w_admin = 132_775_789 - (24_496_253 + 12_898_012 + 2_977_478 + 1_712_728)
    raw_r_admin = 25_345_256 - (6_700_000 + 1_210_000 + 225)
    raw_admin_sum = raw_p_admin + raw_w_admin + raw_r_admin
    admin_remain_ratio = max(0.0, (raw_admin_sum - shared_total_biennial) / raw_admin_sum)

    power_admin_net = round(raw_p_admin * admin_remain_ratio)
    power_admin_node = make_node(
        "Power Administration & Taxes",
        cycle="2027-2028 Biennial",
        category="Operating",
        source="TPU 2027-2028 Proposed Budget (pp. 18-19)",
        children=[
            make_node("Power Direct Administration O&M (Net of Shared Services)", value=power_admin_net / 2.0, native_value=power_admin_net, cycle="2027-2028 Biennial", category="Operating", source="TPU Budget p. 18"),
            make_node(
                "Power Tax Payments (City, State & Franchise)",
                cycle="2027-2028 Biennial",
                category="Taxes & Transfers",
                source="TPU 2027-2028 Proposed Budget (p. 19)",
                children=[
                    make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Taxes & Transfers", source="TPU Budget p. 19")
                    for n, v in power_taxes
                ],
            ),
        ],
    )

    power_om_other = [
        ("Power Management (Wholesale Power & Scheduling)", 377_017_198),
        ("Transmission & Distribution", 187_321_104),
        ("Generation (Cowlitz, Cushman, Nisqually, Wynoochee)", 151_727_372),
        ("Utility Technology Services", 62_511_706),
        ("Power Shared Services", 48_087_582),
        ("Rates, Planning & Analysis", 10_025_899),
    ]
    power_om_nodes = [
        make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Operating", source="TPU Budget p. 18")
        for n, v in power_om_other
    ] + [power_admin_node]
    power_om_nodes.sort(key=lambda x: -x["value"])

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
    power_cap_nodes = [
        make_node(
            clean_label(gname),
            cycle="2027-2028 Biennial",
            category="Capital",
            source="TPU 2027-2028 Proposed Budget (pp. 21-26)",
            children=[
                make_node(pname, value=amt / 2.0, native_value=amt, cycle="2027-2028 Biennial", category="Capital", source="TPU Budget Power Capital")
                for pname, amt in sorted(items, key=lambda x: -x[1])
            ],
        )
        for gname, items in power_cap_groups
    ]
    power_cap_nodes.sort(key=lambda x: -x["value"])

    # Exact Tacoma Power Debt Service by Bond Series (p. 20: $78,242,237 gross before -$8.65M defeasance)
    power_debt_items = [
        ("2025 Revenue Bonds — Interest", 13_678_050),
        ("2021 Bonds — Interest", 9_967_100),
        ("2024A Revenue Bonds — Interest", 9_530_000),
        ("2025B Refunding Bonds — Interest", 9_087_500),
        ("2017 Bonds — Principal", 8_650_000),
        ("2024B Refunding Bonds — Principal", 7_775_000),
        ("2027 Anticipated Revenue Bonds ($145M) — Interest", 6_682_287),
        ("2017 Bonds — Interest", 4_737_350),
        ("2013A Ref & Rev Bonds — Interest", 4_321_200),
        ("2024B Refunding Bonds — Interest", 3_813_750),
    ]
    power_debt_node = make_node(
        "Power Debt Service (by Bond Series)",
        cycle="2027-2028 Biennial",
        category="Debt Service",
        source="TPU 2027-2028 Proposed Budget (p. 20)",
        notes="Gross principal ($16.43M) + interest ($61.82M) = $78.24M before -$8.65M cash defeasance.",
        children=[
            make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Debt Service", source="TPU Budget p. 20")
            for n, v in power_debt_items
        ],
    )

    power_node = make_node(
        "Tacoma Power",
        cycle="2027-2028 Biennial",
        category="Utility Enterprise",
        source="TPU 2027-2028 Proposed Biennium Budget (pp. 15-26)",
        notes="Includes O&M + Taxes ($1.082B), 101 individual Capital Projects ($264.2M gross), and 10 Bond Debt Service lines ($78.2M gross).",
        children=[
            make_node("Power Operations & Maintenance", cycle="2027-2028 Biennial", category="Operating", source="TPU Budget pp. 18-19", children=power_om_nodes),
            make_node("Power Capital Projects (101 Projects)", cycle="2027-2028 Biennial", category="Capital", source="TPU Budget pp. 21-26", children=power_cap_nodes),
            power_debt_node,
        ],
    )

    # --- Tacoma Water ---
    water_taxes = [
        ("City of Tacoma Gross Earnings Tax (8.0% base)", 24_496_253),
        ("WA State Utility & Business Taxes", 12_898_012),
        ("Other Franchise & WA DNR Assessments", 2_977_478),
        ("City Gross Earnings Tax (8.0% on rate increase)", 1_712_728),
    ]
    water_admin_net = round(raw_w_admin * admin_remain_ratio)
    water_admin_node = make_node(
        "Water Administration & Taxes",
        cycle="2027-2028 Biennial",
        category="Operating",
        source="TPU 2027-2028 Proposed Budget (pp. 31-32)",
        children=[
            make_node("Water Direct Administration O&M (Net of Shared Services)", value=water_admin_net / 2.0, native_value=water_admin_net, cycle="2027-2028 Biennial", category="Operating", source="TPU Budget p. 31"),
            make_node(
                "Water Tax Payments (City, State & Franchise)",
                cycle="2027-2028 Biennial",
                category="Taxes & Transfers",
                source="TPU Budget p. 32",
                children=[
                    make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Taxes & Transfers", source="TPU Budget p. 32")
                    for n, v in water_taxes
                ],
            ),
        ],
    )
    water_om_other = [
        ("Maintenance & Construction", 42_949_436),
        ("Source Water & Treatment Operations", 29_242_558),
        ("Planning & Engineering", 17_113_886),
        ("Customer & Financial Services", 10_486_935),
    ]
    water_om_nodes = [
        make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Operating", source="TPU Budget p. 31")
        for n, v in water_om_other
    ] + [water_admin_node]
    water_om_nodes.sort(key=lambda x: -x["value"])

    water_cap_groups = parse_tpu_capital_projects(
        doc, 34, 36,
        {"General Plant", "Water Source", "Water Treatment", "Water Distribution"},
    )
    water_cap_nodes = [
        make_node(
            clean_label(gname),
            cycle="2027-2028 Biennial",
            category="Capital",
            source="TPU Budget pp. 34-36",
            children=[
                make_node(pname, value=amt / 2.0, native_value=amt, cycle="2027-2028 Biennial", category="Capital", source="TPU Budget Water Capital")
                for pname, amt in sorted(items, key=lambda x: -x[1])
            ],
        )
        for gname, items in water_cap_groups
    ]
    water_cap_nodes.sort(key=lambda x: -x["value"])

    water_debt_items = [
        ("2010 Build America Bonds — Principal", 10_380_000),
        ("2009 Build America Bonds — Interest", 8_830_661),
        ("State Drinking Water Fund Loans — Principal", 8_086_609),
        ("2010 Build America Bonds — Interest", 6_909_352),
        ("2024 Bonds — Interest", 6_374_875),
        ("2027 Revenue Bonds ($60M) — Interest", 6_045_529),
        ("Public Works Trust Fund Loans — Principal", 1_929_917),
        ("2027 Revenue Bonds — Principal", 1_879_519),
        ("2024 Bonds — Principal", 1_427_083),
        ("State Drinking Water Fund Loans — Interest", 813_565),
        ("Public Works Trust Fund Loans — Interest", 27_217),
    ]
    water_debt_node = make_node(
        "Water Debt Service (by Bond & State Loan Series)",
        cycle="2027-2028 Biennial",
        category="Debt Service",
        source="TPU 2027-2028 Proposed Budget (p. 33)",
        children=[
            make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Debt Service", source="TPU Budget p. 33")
            for n, v in water_debt_items
        ],
    )

    water_node = make_node(
        "Tacoma Water",
        cycle="2027-2028 Biennial",
        category="Utility Enterprise",
        source="TPU 2027-2028 Proposed Biennium Budget (pp. 29-36)",
        children=[
            make_node("Water Operations & Maintenance", cycle="2027-2028 Biennial", category="Operating", source="TPU Budget pp. 31-32", children=water_om_nodes),
            make_node("Water Capital Projects (66 Projects)", cycle="2027-2028 Biennial", category="Capital", source="TPU Budget pp. 34-36", children=water_cap_nodes),
            water_debt_node,
        ],
    )

    # --- Tacoma Rail ---
    rail_taxes = [
        ("City of Tacoma Gross Earnings Tax (8.0%)", 6_700_000),
        ("WA State Utility & Business Tax", 1_210_000),
        ("Other Taxes", 225),
    ]
    rail_admin_net = round(raw_r_admin * admin_remain_ratio)
    rail_admin_node = make_node(
        "Rail Administration & Taxes",
        cycle="2027-2028 Biennial",
        category="Operating",
        source="TPU Budget pp. 41-42",
        children=[
            make_node("Rail Direct Administration O&M (Net of Shared Services)", value=rail_admin_net / 2.0, native_value=rail_admin_net, cycle="2027-2028 Biennial", category="Operating", source="TPU Budget p. 41"),
            make_node(
                "Rail Tax Payments (City & State)",
                cycle="2027-2028 Biennial",
                category="Taxes & Transfers",
                source="TPU Budget p. 42",
                children=[
                    make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Taxes & Transfers", source="TPU Budget p. 42")
                    for n, v in rail_taxes if v >= 100
                ],
            ),
        ],
    )
    rail_om_other = [
        ("Rail Operations", 30_345_021),
        ("Mechanical", 13_317_793),
        ("Construction & Track Maintenance", 8_137_842),
    ]
    rail_om_nodes = [
        make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Operating", source="TPU Budget p. 41")
        for n, v in rail_om_other
    ] + [rail_admin_node]
    rail_om_nodes.sort(key=lambda x: -x["value"])

    rail_cap_groups = parse_tpu_capital_projects(
        doc, 44, 46,
        {"Communications", "Facility Upgrades", "Rail Equipment/Vehicles", "Track Improvements"},
    )
    rail_cap_nodes = [
        make_node(
            clean_label(gname),
            cycle="2027-2028 Biennial",
            category="Capital",
            source="TPU Budget pp. 44-46",
            children=[
                make_node(pname, value=amt / 2.0, native_value=amt, cycle="2027-2028 Biennial", category="Capital", source="TPU Budget Rail Capital")
                for pname, amt in sorted(items, key=lambda x: -x[1])
            ],
        )
        for gname, items in rail_cap_groups
    ]
    rail_cap_nodes.sort(key=lambda x: -x["value"])

    rail_node = make_node(
        "Tacoma Rail",
        cycle="2027-2028 Biennial",
        category="Utility Enterprise",
        source="TPU 2027-2028 Proposed Biennium Budget (pp. 39-46)",
        children=[
            make_node("Rail Operations & Maintenance", cycle="2027-2028 Biennial", category="Operating", source="TPU Budget pp. 41-42", children=rail_om_nodes),
            make_node("Rail Capital Outlay (10 Projects)", cycle="2027-2028 Biennial", category="Capital", source="TPU Budget pp. 44-46", children=rail_cap_nodes),
            make_node("Rail Bank Loans — Principal", value=1_205_580 / 2.0, native_value=1_205_580, cycle="2027-2028 Biennial", category="Debt Service", source="TPU Budget p. 43"),
        ],
    )

    fleet_node = make_node(
        "TPU Fleet Services Fund",
        cycle="2027-2028 Biennial",
        category="Internal Service",
        ftes=32.0,
        source="TPU Budget p. 61",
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
        source="TPU Budget p. 69",
    )
    self_ins_node = make_node(
        "TPU Self-Insurance Claim Fund",
        cycle="2027-2028 Biennial",
        category="Internal Service",
        source="TPU Budget p. 65",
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
        notes="Includes Power, Water, Rail, 63 Shared Services & City Chargeback cost centers, Fleet, Family Need, and Self-Insurance — drilled down to O&M sections, City/State tax payments, individual bond series, and 177 capital projects. Annualized = Biennial / 2.",
        children=[power_node, water_node, shared_services_node, rail_node, fleet_node, family_need_node, self_ins_node],
    )


# ---------------------------------------------------------------------------
# 3. TACOMA PUBLIC SCHOOLS (OSPI 2026-2027 F-195 CSVs)
# ---------------------------------------------------------------------------
def build_tacoma_schools():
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
        notes="Revenues $624.59M (~72% State, ~16% Local Levy, ~8% Federal). Net General Fund appropriation is $614,741,729 (gross positive object lines shown; internal credit transfers omitted from positive slices).",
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
    lines = [l.strip() for l in doc[page_num - 1].get_text("text").splitlines() if l.strip()]
    start = 0
    for i, l in enumerate(lines):
        if l == "Total Revenue":
            start = i + 6
            break
    items = []
    i = start
    while i < len(lines):
        if lines[i] == "Total Expenses":
            break
        lbl = lines[i]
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

    parks_cap_rows = [
        ("Neighborhood and Community Parks", 6_365_532, 5_535_000, 6_360_686, "Includes Portland Avenue Phase 1, Peck Sports Park Phase 2, South Park Restroom, Ryan's Park."),
        ("Regional and Waterfront Parks", 506_013, 4_725_000, 3_942_025, "Includes Titlow Hidden Beach Bridge & lagoon upgrades, Point Defiance, waterfront trails."),
        ("Operational Facilities", 2_795_749, 3_148_000, 1_550_000, "Maintenance yards, fleet facilities, and park operations infrastructure."),
        ("Zoological Capital Projects", 300_000, 900_000, 4_625_000, "Point Defiance Zoo & Aquarium (elephant barn/yard conversions) & Northwest Trek upgrades."),
        ("Land Acquisition and Sustainability", 0, 3_825_000, 828_000, "Includes Gault Property acquisition and open-space conservation."),
        ("Community Centers and Pools", 599_386, 1_575_000, 382_000, "Includes People's Community Center and neighborhood aquatics/center renewals."),
        ("Sports Fields and Courts", 0, 225_000, 2_000_000, "Athletic fields, lighting, and sports court renovations."),
        ("Playgrounds and Spraygrounds", 0, 1_170_000, 0, "Includes Wapato Park Playground and neighborhood play area replacements."),
        ("Historic and Cultural Facilities", 0, 252_000, 494_583, "Historic buildings, Fort Nisqually, and cultural park assets."),
        ("ADA Accessibility", 0, 675_000, 0, "Districtwide ADA barrier removal and accessible pathways."),
        ("Nature Trails and Pathways", 0, 450_000, 0, "Trail surfacing, boardwalks, and pedestrian connections."),
    ]
    cap_nodes = []
    for cname, b14, b26, oth, note in parks_cap_rows:
        src_kids = []
        if b26 > 0:
            src_kids.append(make_node("2026 Bond ($155M Package)", value=b26, native_value=b26, cycle="2027 Annual", category="Capital", source="Parks Tacoma 2027 Budget Slide 29"))
        if oth > 0:
            src_kids.append(make_node("Grants, Foundations, Donations & Enterprise", value=oth, native_value=oth, cycle="2027 Annual", category="Capital", source="Parks Tacoma 2027 Budget Slide 29"))
        if b14 > 0:
            src_kids.append(make_node("2014 Bond (Carryover)", value=b14, native_value=b14, cycle="2027 Annual", category="Capital", source="Parks Tacoma 2027 Budget Slide 29"))
        cap_nodes.append(
            make_node(cname, cycle="2027 Annual", category="Capital", notes=note, source="Parks Tacoma 2027 Budget Slide 29", children=src_kids)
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
        notes="Operating & Enterprise ($96.8M) + Capital Projects ($53.2M) + UTGO Debt Service ($20.1M). Excludes $7.8M Internal Service Funds (Medical/Property Insurance) to avoid double-counting department charges.",
        children=[gf_node, cap_node, ent_node, debt_node],
    )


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
        levels = cur_path[1:]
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

    out_json = json.dumps(root, indent=2)
    (DATA / "tacoma_budget_tree.json").write_text(out_json)
    (DOCS_DATA / "tacoma_budget_tree.json").write_text(out_json)
    (DOCS_DATA / "tacoma_budget_tree.js").write_text("window.TACOMA_BUDGET_DATA = " + json.dumps(root) + ";\n")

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
        for sub in child.get("children", []):
            print(f"     - {sub['name']:52s}  ${sub['value']:>14,.0f}/yr")
    print(f"Total granular leaf rows: {len(rows):,d}")
    print(f"JSON size: {len(out_json)/1024:,.1f} KB")


if __name__ == "__main__":
    main()
