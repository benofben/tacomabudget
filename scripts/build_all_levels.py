#!/usr/bin/env python3
"""
Build Pierce County, Washington State, and US Federal budget trees + flat CSVs
from official primary sources in raw/.

Outputs (both data/ and docs/data/):
  - pierce_county_budget_tree.json / .js / pierce_county_budget_flat.csv
  - washington_state_budget_tree.json / .js / washington_state_budget_flat.csv
  - federal_budget_tree.json / .js / federal_budget_flat.csv
"""
import csv
import json
import re
from pathlib import Path
import pymupdf

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "raw"
DATA = ROOT / "data"
DOCS_DATA = ROOT / "docs" / "data"
DATA.mkdir(parents=True, exist_ok=True)
DOCS_DATA.mkdir(parents=True, exist_ok=True)


def make_node(name, value=None, native_value=None, cycle="", category="", source="", notes="", children=None):
    node = {"name": name}
    if children is not None:
        pos = [c for c in children if c.get("value", 0) > 0]
        node["children"] = pos
        calc = round(sum(c["value"] for c in pos), 2)
        node["value"] = round(value, 2) if value is not None else calc
        node["native_value"] = round(native_value, 2) if native_value is not None else round(sum(c.get("native_value", c["value"]) for c in pos), 2)
    else:
        node["value"] = round(float(value or 0), 2)
        node["native_value"] = round(float(native_value if native_value is not None else node["value"]), 2)
    if cycle:
        node["cycle"] = cycle
    if category:
        node["category"] = category
    if source:
        node["source"] = source
    if notes:
        node["notes"] = notes
    return node


def flatten_tree(node, path=None, rows=None):
    if path is None:
        path = []
    if rows is None:
        rows = []
    cur = path + [node["name"]]
    if node.get("children"):
        for c in node["children"]:
            flatten_tree(c, cur, rows)
    else:
        lvls = cur[1:]
        rows.append({
            "level_1": lvls[0] if len(lvls) > 0 else "",
            "level_2": lvls[1] if len(lvls) > 1 else "",
            "level_3": lvls[2] if len(lvls) > 2 else "",
            "level_4": lvls[3] if len(lvls) > 3 else "",
            "category": node.get("category", ""),
            "cycle": node.get("cycle", ""),
            "annualized_usd": round(node["value"], 2),
            "native_usd": round(node.get("native_value", node["value"]), 2),
            "source": node.get("source", ""),
        })
    return rows


def save_dataset(prefix, var_name, root):
    txt = json.dumps(root, indent=2)
    (DATA / f"{prefix}_budget_tree.json").write_text(txt)
    (DOCS_DATA / f"{prefix}_budget_tree.json").write_text(txt)
    (DOCS_DATA / f"{prefix}_budget_tree.js").write_text(f"window.{var_name} = " + json.dumps(root) + ";\n")
    rows = flatten_tree(root)
    with open(DATA / f"{prefix}_budget_flat.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["level_1", "level_2", "level_3", "level_4", "category", "cycle", "annualized_usd", "native_usd", "source"])
        w.writeheader()
        w.writerows(rows)
    return len(rows)


# ---------------------------------------------------------------------------
# 1. PIERCE COUNTY (Adopted 2026-2027 Biennial Budget — Ordinance O2025-562s3)
#    Total Adopted Gross Budget: $3,465,636,090 biennial ($1,732.82M/yr)
# ---------------------------------------------------------------------------
def build_pierce_county():
    cyc = "2026-2027 Biennial"
    src = "Pierce County Adopted Ordinance O2025-562s3 (Nov 25, 2025)"

    # General Fund ($967,400,000 biennial; ~76% Public Safety & Justice)
    gf_known = [
        ("Sheriff — Law Enforcement", 242_200_000, "Patrol, investigations, contract cities, and countywide law enforcement."),
        ("Sheriff — Corrections Bureau (Pierce County Jail)", 164_300_000, "County jail operations, inmate healthcare, and detention services."),
        ("Prosecuting Attorney", 94_100_000, "Criminal prosecution, civil legal counsel, and family support."),
        ("Juvenile Court", 54_900_000, "Juvenile justice, detention, probation, and diversion programs."),
        ("Superior Court", 51_700_000, "Felony trials, civil litigation, family law, and probate courts."),
        ("Department of Assigned Counsel (Public Defense)", 50_300_000, "Indigent criminal and juvenile defense."),
    ]
    gf_other_total = 967_400_000 - sum(v for _, v, _ in gf_known)  # $309.9M: District Court, Clerk, Assessor, Auditor, Med Examiner, Executive, Council, Finance, Parks GF, Emergency Mgmt
    gf_node = make_node(
        "General Fund ($967.4M Biennial)",
        cycle=cyc,
        category="Operating",
        source=src,
        notes="Over 76% dedicated to law, justice, and public safety. Remaining $309.9M covers District Court, Superior Court Clerk, Assessor-Treasurer, Auditor, Medical Examiner, Emergency Mgmt, Parks GF, Executive, Council & Finance.",
        children=[
            make_node(n, value=v / 2.0, native_value=v, cycle=cyc, category="Operating", notes=d, source=src)
            for n, v, d in gf_known
        ] + [
            make_node(
                "Other General Fund Departments (District Court, Clerk, Assessor, Auditor, Medical Examiner, Finance, Council, Executive & Parks GF)",
                value=gf_other_total / 2.0,
                native_value=gf_other_total,
                cycle=cyc,
                category="Operating",
                notes="Includes District Court, Superior Court Clerk, Assessor-Treasurer, Auditor/Elections, Medical Examiner, Emergency Management, Planning/Parks GF, County Council, County Executive, Finance & Miscellaneous Current Expense.",
                source=src,
            )
        ],
    )

    # Enterprise Funds (Exact 11 funds from O2025-562s3 Final Ord = $560,875,240)
    enterprise_items = [
        ("Sewer Utility Fund", 210_288_350, "Regional sanitary sewer collection and Chambers Creek treatment operations."),
        ("Sewer Utility Construction Fund", 101_820_540, "Sewer capital expansion, trunk mains, and treatment plant upgrades."),
        ("Sewer Capital Preservation Reserve Fund", 49_045_640, "Capital preservation reserves for aging sewer infrastructure."),
        ("Sewer Facilities Restricted Reserve Fund", 48_706_700, "Restricted reserve fund for regional sewer capacity and facilities."),
        ("Sewer Revenue Bonds Fund", 42_794_780, "Debt service on Pierce County sewer revenue bonds."),
        ("Chambers Creek Regional Park Fund", 35_316_640, "Chambers Bay Golf Course, Environmental Services Building, and regional park operations."),
        ("Ferry Services Fund", 30_599_040, "Pierce County Ferry operations serving Anderson and Ketron Islands."),
        ("Solid Waste Management Fund", 19_686_130, "Countywide solid waste planning, recycling, and landfill oversight."),
        ("Airport Fund (Thun Field & Tacoma Narrows)", 16_733_680, "Operations and capital improvements at Tacoma Narrows Airport and Thun Field."),
        ("Golf Courses Fund (Lake Spanaway & Fort Steilacoom)", 4_439_890, "County municipal golf course operations."),
        ("Water Utility Fund", 1_443_890, "County water utility system operations."),
    ]
    enterprise_node = make_node(
        "Enterprise Funds (11 Funds · Sewer, Chambers Bay, Ferry, Airport)",
        cycle=cyc,
        category="Enterprise",
        source=src,
        children=[make_node(n, value=v / 2.0, native_value=v, cycle=cyc, category="Enterprise", notes=d, source=src) for n, v, d in enterprise_items],
    )

    # Capital Projects Funds (Exact 9 funds from O2025-562s3 Final Ord = $353,689,440)
    capital_items = [
        ("Public Works Construction Fund", 128_496_460, "County road, bridge, intersection, and corridor construction projects."),
        ("REET Capital Improvement Fund", 95_880_990, "Real Estate Excise Tax capital projects across county facilities and parks."),
        ("Surface Water Management Construction Fund", 69_283_660, "Flood control, levee setbacks, salmon habitat, and stormwater capital."),
        ("Parks Construction Fund", 43_759_090, "Regional parks, trails, and recreation facility capital improvements."),
        ("Conservation Futures Capital Fund", 7_128_500, "Open space, farmland, and habitat land acquisition."),
        ("Government Services Capital Fund", 7_000_000, "County administrative and justice facility capital projects."),
        ("Transportation Facilities Fund", 1_260_000, "Public works maintenance and transportation facility upgrades."),
        ("1% For Arts Construction Fund", 638_820, "Public art integrated into county capital construction."),
        ("Clear Zone Land Acquisition Fund", 241_920, "Safety clear-zone land acquisition near county airports/JBLM."),
    ]
    capital_node = make_node(
        "Capital Projects Funds (9 Funds · Roads, Flood Control, Parks)",
        cycle=cyc,
        category="Capital",
        source=src,
        children=[make_node(n, value=v / 2.0, native_value=v, cycle=cyc, category="Capital", notes=d, source=src) for n, v, d in capital_items],
    )

    # Internal Service Funds (Exact 9 funds from O2025-562s3 Final Ord = $339,134,910)
    internal_items = [
        ("Information Technology Fund", 100_679_010, "Countywide IT infrastructure, ERP, cybersecurity, and software services."),
        ("Facilities Management Fund", 64_525_800, "County-City Building, courthouse, jail, and county facility maintenance."),
        ("Equipment Services Division Fund", 50_040_260, "Heavy road equipment and public works fleet maintenance & replacement."),
        ("Self Insurance Fund", 47_734_000, "Risk management, tort liability claims, and property/casualty insurance."),
        ("Workers Compensation Fund", 32_754_950, "Self-insured employee workers' compensation claims."),
        ("Fleet Rental Fund", 17_666_070, "County passenger vehicles and sheriff patrol vehicle replacement."),
        ("Radio Communications Fund", 13_411_420, "Countywide emergency radio network and maintenance."),
        ("General Services Fund", 9_298_330, "Mail, print, records, and centralized county support services."),
        ("Medical Self Insurance Fund", 3_025_070, "Employee self-insured medical administration and claims."),
    ]
    internal_node = make_node(
        "Internal Service Funds (9 Funds · IT, Facilities, Fleet, Insurance)",
        cycle=cyc,
        category="Internal Service",
        source=src,
        notes="Exact $339,134,910 per O2025-562s3 Final Ordinance. Net county budget excluding internal service transfers is $3,155.85M.",
        children=[make_node(n, value=v / 2.0, native_value=v, cycle=cyc, category="Internal Service", notes=d, source=src) for n, v, d in internal_items],
    )

    # Special Revenue & Debt Service Funds (Total = $3,465,636,090 - GF - Enterprise - Capital - Internal = $1,244,536,500)
    sr_known = [
        ("County Road Fund", 203_922_270, "County Engineer, road maintenance, traffic operations, and rural/unincorporated road upkeep."),
        ("Human Services Fund", 171_600_000, "Aging & disability resources, developmental disabilities, early learning, veterans, and homelessness programs."),
        ("Surface Water Management (SWM) Fund", 84_891_420, "Stormwater operations, flood warning, watershed planning, and river levee maintenance."),
        ("Building and Development Fund", 51_199_680, "Unincorporated Pierce County building permits, inspections, and land use review."),
        ("Housing and Related Services Fund (Maureen Howard Sales Tax)", 50_400_000, "0.1% affordable housing sales tax funding supportive housing, shelter, and behavioral health residential facilities."),
        ("COVID-19 American Rescue Plan (ARPA) Fund", 30_082_990, "Final federal ARPA expenditure deadline (Dec 31, 2026) across community recovery projects."),
        ("Community Action Fund", 24_839_600, "Low-income energy assistance, weatherization, and anti-poverty programs."),
        ("Community Development Fund (CDBG/HOME)", 13_511_080, "Federal housing and community development block grants."),
        ("Conservation Futures Fund", 11_832_980, "Property tax levy for open space, parks, and farmland preservation."),
        ("Blighted Property Maintenance Fund", 7_196_510, "Code enforcement abatement and blighted property cleanup."),
        ("Behavioral Health Partnership Fund", 430_000, "Behavioral health partnership initiatives."),
    ]
    sr_other = 3_465_636_090 - 967_400_000 - sum(v for _, v, _ in enterprise_items) - sum(v for _, v, _ in capital_items) - sum(v for _, v, _ in internal_items) - sum(v for _, v, _ in sr_known)
    sr_node = make_node(
        "Special Revenue & Debt Service Funds ($1.24B Biennial)",
        cycle=cyc,
        category="Special Revenue",
        source=src,
        children=[
            make_node(n, value=v / 2.0, native_value=v, cycle=cyc, category="Special Revenue", notes=d, source=src)
            for n, v, d in sr_known
        ] + [
            make_node(
                "Other Special Revenue & Debt Service Funds (Behavioral Health/BHTC Tax, South Sound 911 Sales Tax, Parks Sales Tax, Criminal Justice, Mental Health, Tourism & LTGO Debt)",
                value=sr_other / 2.0,
                native_value=sr_other,
                cycle=cyc,
                category="Special Revenue",
                notes="Includes Behavioral Health & Therapeutic Courts (BHTC) 0.1% sales tax, Emergency Communications / SS911 sales tax, Parks & Recreation Sales Tax, Criminal Justice Fund, Mental Health Fund, Affordable Housing Document Recording Fee, Tourism Promotion Area, and Limited G.O. Bond Debt Service.",
                source=src,
            )
        ],
    )
    sr_node["children"].sort(key=lambda x: -x["value"])

    return make_node(
        "Pierce County (2026-2027 Adopted · Annualized)",
        cycle=cyc,
        category="County Government",
        source=src,
        notes="Total Adopted 2026-2027 Biennial Budget = $3,465,636,090 ($1,732.82M/yr across ~940,000 Pierce County residents). Annualized = Biennial / 2.",
        children=[sr_node, gf_node, enterprise_node, capital_node, internal_node],
    )


# ---------------------------------------------------------------------------
# 2. WASHINGTON STATE (2025-27 Biennial incl. 2026 Supplemental — 2026LBN.pdf)
#    Total Budgeted Funds: $193,774,049,000 biennial ($96.89B/yr)
# ---------------------------------------------------------------------------
def parse_wsdot_programs():
    """Parse all 24 WSDOT Programs from wa_tr_2026.pdf p. 9 (Dollars in Thousands)."""
    doc = pymupdf.open(RAW / "wa_tr_2026.pdf")
    lines = [l.strip() for l in doc[8].get_text("text").splitlines() if l.strip()]
    progs = []
    i = 0
    while i < len(lines):
        if lines[i].startswith("Program ") and i + 3 < len(lines):
            name = lines[i]
            try:
                rev_k = int(lines[i + 3].replace(",", ""))
                if rev_k > 0:
                    val = rev_k * 1000
                    cat = "Capital" if "Capital" in name or "Improvements" in name or "Preservation" in name else "Operating"
                    progs.append(make_node(name, value=val / 2.0, native_value=val, cycle="2025-2027 Biennial", category=cat, source="WA 2026 Supplemental Transportation LBN (p. T-9)"))
                i += 4
                continue
            except ValueError:
                pass
        i += 1
    progs.sort(key=lambda x: -x["value"])
    return progs


def build_washington_state():
    doc = pymupdf.open(RAW / "wa_lbn_2026LBN.pdf")
    wsdot_progs = parse_wsdot_programs()

    # Pages 4-12 contain EVERY agency grouped into the 10 Functional Areas!
    # Each row: Agency Name, then 6 integer numbers (in thousands):
    # [Omnibus Operating, Transp Operating, Transp Capital, Capital New, Capital Reapprops, Total]
    area_map = {}
    cur_agencies = []
    area_order = []

    is_num = lambda s: bool(re.fullmatch(r"-?[\d,]+", s))
    skip_totals = {"Total Legislative/Judicial", "Total Education", "Statewide Total"}

    for p in range(4, 13):
        lines = [l.strip() for l in doc[p - 1].get_text("text").splitlines() if l.strip()]
        i = 0
        while i < len(lines):
            l = lines[i]
            if l.startswith("2025-27 Washington State") or l in ("Including 2026 Supplemental", "Total Budgeted Funds", "Dollars In Thousands", "Omnibus", "Transportation", "Capital Budget", "Operating", "Budget", "New", "Capital", "Approps", "Reapprops", "Total"):
                i += 1
                continue
            if i + 6 < len(lines) and all(is_num(lines[i + k]) for k in range(1, 7)):
                vals_k = [int(lines[i + k].replace(",", "")) for k in range(1, 7)]
                if l.startswith("Total "):
                    if l not in skip_totals:
                        area_name = l.replace("Total ", "").strip()
                        area_map[area_name] = cur_agencies
                        area_order.append(area_name)
                        cur_agencies = []
                else:
                    cur_agencies.append((l, vals_k))
                i += 7
                continue
            i += 1

    budget_labels = [
        ("Omnibus Operating Budget", "Operating"),
        ("Transportation Operating Budget", "Operating"),
        ("Transportation Capital Budget", "Capital"),
        ("Capital Budget — New Appropriations", "Capital"),
        ("Capital Budget — Reappropriations", "Capital"),
    ]

    area_nodes = []
    for area_name in area_order:
        ag_nodes = []
        for ag_name, vals_k in area_map[area_name]:
            tot_k = vals_k[5]
            if tot_k <= 0:
                continue
            # Special rich drill-down for Department of Transportation (24 WSDOT programs!)
            if ag_name == "Department of Transportation" and wsdot_progs:
                non_tr_kids = []
                if vals_k[0] > 0:
                    non_tr_kids.append(make_node("Omnibus Operating Budget", value=vals_k[0] * 500, native_value=vals_k[0] * 1000, cycle="2025-2027 Biennial", category="Operating", source="WA 2026 LBN"))
                if vals_k[3] > 0:
                    non_tr_kids.append(make_node("Capital Budget — New Appropriations", value=vals_k[3] * 500, native_value=vals_k[3] * 1000, cycle="2025-2027 Biennial", category="Capital", source="WA 2026 LBN"))
                if vals_k[4] > 0:
                    non_tr_kids.append(make_node("Capital Budget — Reappropriations", value=vals_k[4] * 500, native_value=vals_k[4] * 1000, cycle="2025-2027 Biennial", category="Capital", source="WA 2026 LBN"))
                ag_nodes.append(
                    make_node(
                        "Department of Transportation (WSDOT — 24 Programs)",
                        cycle="2025-2027 Biennial",
                        category="Transportation",
                        source="WA 2026 Supplemental Transportation & Omnibus LBN",
                        children=wsdot_progs + non_tr_kids,
                    )
                )
                continue

            sub_kids = []
            for idx, (blbl, bcat) in enumerate(budget_labels):
                if vals_k[idx] > 0:
                    sub_kids.append(
                        make_node(blbl, value=vals_k[idx] * 500.0, native_value=vals_k[idx] * 1000.0, cycle="2025-2027 Biennial", category=bcat, source="WA 2026 LBN (pp. 4-12)")
                    )
            if len(sub_kids) == 1:
                ag_nodes.append(
                    make_node(ag_name, value=sub_kids[0]["value"], native_value=sub_kids[0]["native_value"], cycle="2025-2027 Biennial", category=sub_kids[0]["category"], source="WA 2026 LBN (pp. 4-12)")
                )
            elif len(sub_kids) > 1:
                sub_kids.sort(key=lambda x: -x["value"])
                ag_nodes.append(
                    make_node(ag_name, cycle="2025-2027 Biennial", category="State Agency", source="WA 2026 LBN (pp. 4-12)", children=sub_kids)
                )
        ag_nodes.sort(key=lambda x: -x["value"])
        area_nodes.append(
            make_node(
                area_name,
                cycle="2025-2027 Biennial",
                category="State Functional Area",
                source="WA 2026 LBN (pp. 3-12)",
                children=ag_nodes,
            )
        )

    area_nodes.sort(key=lambda x: -x["value"])
    return make_node(
        "Washington State (2025-27 Enacted + 2026 Supp · Annualized)",
        cycle="2025-2027 Biennial",
        category="State Government",
        source="Washington State Legislative Evaluation & Accountability Program (2026 LBN)",
        notes="Total Budgeted Funds = $193.77B biennial ($96.89B/yr across ~8.0M WA residents): Omnibus Operating ($157.3B), Transportation ($16.8B), and Capital New+Reapprops ($19.7B). Includes federal pass-through funds (e.g. Medicaid, highways) and state K-12 transfers to local districts.",
        children=area_nodes,
    )


# ---------------------------------------------------------------------------
# 3. UNITED STATES FEDERAL GOVERNMENT (US Treasury MTS Table 5 — FY2026 Final)
#    Net Actual Outlays: $7,395,799,983,313 ($7.40 Trillion)
# ---------------------------------------------------------------------------
def build_federal():
    rows = json.load(open(RAW / "federal_mts_table5_fy2026.json"))
    rows.sort(key=lambda r: [int(x) for x in str(r.get("sequence_number_cd", "0")).split(".") if x.isdigit()])

    # Build Dept -> Bureau -> Account hierarchy using sequence_number_cd depth!
    # Top-level departments have sequence_number_cd like "1", "2", ..., "29" (skip "30" Undistributed Offsetting Receipts & "31" Total Outlays)
    dept_names = {}
    dept_net_totals = {}
    bureau_names = {}
    dept_bureaus = {}
    dept_direct = {}

    for r in rows:
        seq = str(r.get("sequence_number_cd", ""))
        parts = seq.split(".")
        if not parts[0].isdigit():
            continue
        d_id = int(parts[0])
        if d_id >= 30:
            continue
        desc = (r.get("classification_desc") or "").strip().rstrip(":")
        amt_str = r.get("current_fytd_net_outly_amt")
        amt = float(amt_str) if amt_str not in (None, "", "null") else None

        if len(parts) == 1:
            dept_names[d_id] = desc
            dept_bureaus.setdefault(d_id, {})
            dept_direct.setdefault(d_id, [])
            continue

        if desc.startswith("Total--"):
            if len(parts) == 2 and amt is not None:
                dept_names[d_id] = desc.replace("Total--", "").strip()
                dept_net_totals[d_id] = amt
            continue

        if amt is None:
            if len(parts) == 2:
                bureau_names[(d_id, parts[1])] = desc
            elif len(parts) == 3 and (d_id, parts[1]) not in bureau_names:
                bureau_names[(d_id, parts[1])] = desc
            continue

        # Skip negative offsetting receipts and pure intragovernmental transfer lines
        if amt <= 0 or "intrabudgetary" in desc.lower() or "payment to the" in desc.lower() or "payments to health care trust" in desc.lower():
            continue

        if len(parts) == 2:
            dept_direct.setdefault(d_id, []).append((desc, amt))
        else:
            b_key = (d_id, parts[1])
            dept_bureaus.setdefault(d_id, {}).setdefault(b_key, []).append((desc, amt))

    dept_nodes = []
    for d_id, dname in dept_names.items():
        net_tot = dept_net_totals.get(d_id, 0)
        if net_tot <= 0:
            continue  # skip net-negative departments like EOP/GSA/FDIC in FY2026

        # Compute raw positive sum inside this department and reconcile to official Treasury net department total
        raw_sum = sum(a for _, a in dept_direct.get(d_id, [])) + sum(
            a for items in dept_bureaus.get(d_id, {}).values() for _, a in items
        )
        scale = (net_tot / raw_sum) if raw_sum > 0 else 1.0

        children = []
        for b_key, items in dept_bureaus.get(d_id, {}).items():
            bname = bureau_names.get(b_key, f"Bureau {b_key[1]}")
            scaled_items = [(n, round(a * scale, 2)) for n, a in items if round(a * scale, 2) > 0]
            scaled_items.sort(key=lambda x: -x[1])
            if len(scaled_items) == 1:
                children.append(make_node(f"{bname}: {scaled_items[0][0]}" if scaled_items[0][0] != bname else bname, value=scaled_items[0][1], native_value=scaled_items[0][1], cycle="FY2026 Actual", category="Federal Account", source="US Treasury MTS Table 5 (FY2026)"))
            elif len(scaled_items) > 1:
                children.append(
                    make_node(
                        bname,
                        cycle="FY2026 Actual",
                        category="Federal Bureau",
                        source="US Treasury MTS Table 5 (FY2026)",
                        children=[
                            make_node(aname, value=aamt, native_value=aamt, cycle="FY2026 Actual", category="Federal Account", source="US Treasury MTS Table 5 (FY2026)")
                            for aname, aamt in scaled_items
                        ],
                    )
                )
        for aname, aamt in dept_direct.get(d_id, []):
            sv = round(aamt * scale, 2)
            if sv > 0:
                children.append(make_node(aname, value=sv, native_value=sv, cycle="FY2026 Actual", category="Federal Account", source="US Treasury MTS Table 5 (FY2026)"))

        if children:
            children.sort(key=lambda x: -x["value"])
            cat = "Federal Department"
            if "Social Security" in dname or "Health and Human Services" in dname or "Veterans" in dname:
                cat = "Entitlements & Health"
            elif "Defense" in dname:
                cat = "National Defense"
            elif "Treasury" in dname:
                cat = "Treasury & Debt Interest"
            dept_nodes.append(
                make_node(dname, cycle="FY2026 Actual", category=cat, source="US Treasury MTS Table 5 (Sept 2026 Final)", children=children)
            )

    dept_nodes.sort(key=lambda x: -x["value"])
    return make_node(
        "U.S. Federal Government (FY2026 Actual Outlays)",
        cycle="FY2026 Annual (Actual)",
        category="Federal Government",
        source="U.S. Treasury Monthly Treasury Statement, Table 5 (FY2026 Final, Sept 30, 2026)",
        notes="Gross positive federal agency outlays across all Treasury accounts (net official FY2026 outlays = $7.40T after -$372.7B undistributed offsetting receipts and intragovernmental offsets). Per-capita based on ~340M U.S. population.",
        children=dept_nodes,
    )


def main():
    pc = build_pierce_county()
    n_pc = save_dataset("pierce_county", "PIERCE_COUNTY_BUDGET_DATA", pc)
    print(f"PIERCE COUNTY:    ${pc['value']:>16,.0f}/yr  ({n_pc:4d} leaf items)  [${pc['value']/940000:,.0f}/res]")

    wa = build_washington_state()
    n_wa = save_dataset("washington_state", "WASHINGTON_STATE_BUDGET_DATA", wa)
    print(f"WASHINGTON STATE: ${wa['value']:>16,.0f}/yr  ({n_wa:4d} leaf items)  [${wa['value']/8000000:,.0f}/res]")

    fed = build_federal()
    n_fed = save_dataset("federal", "FEDERAL_BUDGET_DATA", fed)
    print(f"U.S. FEDERAL:     ${fed['value']:>16,.0f}/yr  ({n_fed:4d} leaf items)  [${fed['value']/340000000:,.0f}/res]")


if __name__ == "__main__":
    main()
