#!/usr/bin/env python3
"""
Build unified, ultra-granular Tacoma public-sector budget dataset (FY2027 annualized)
from official source files in raw/:
  1. City of Tacoma: Adopted Substitute Ordinance No. 29140 (Nov 17, 2026) — all 52 non-TPU funds,
     50 General Fund programs (Balancing Act), 64 NCS nonprofit grants (26-0805), 12 Exhibit B
     adopted amendments, and 21 Exhibit D capital projects.
  2. Tacoma Public Utilities (TPU): 2027-2028 Proposed Biennium Budget — Power, Water, Rail,
     63 Shared Services & City Chargeback cost centers, 177 individual capital projects,
     21 bond/loan debt lines, and 13 tax lines.
  3. Tacoma Public Schools (TPS): WA OSPI 2026-27 F-195 CSVs (District 27010) — 44 General Fund
     programs x activities x objects, Capital Projects, Debt Service, and ASB.
  4. Parks Tacoma: 2027 Operating & Capital Budget (Hearing #1) — General Fund, Enterprise
     attractions, 2027 Capital Projects (11 categories x funding source), and UTGO Debt Service.
"""
import csv
import html
import json
import re
from collections import defaultdict
from pathlib import Path
import pdfplumber
import pymupdf

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "raw"
DATA = ROOT / "data"
DOCS_DATA = ROOT / "docs" / "data"
DATA.mkdir(parents=True, exist_ok=True)
DOCS_DATA.mkdir(parents=True, exist_ok=True)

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
    s = re.sub(r"\s+", "", s.strip()).replace("$", "").replace(",", "")
    if s in ("-", "", "—", "–"):
        return 0
    neg = False
    if s.startswith("(") and s.endswith(")"):
        neg = True
        s = s[1:-1]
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
# 1. CITY OF TACOMA — Adopted Substitute Ordinance No. 29140 (All 52 Non-TPU Funds)
# ---------------------------------------------------------------------------
def parse_ncs_competitive_grants():
    """Parse all funded 2027-2028 NCS Competitive Human Services nonprofit grants from comp_grants_handout.pdf."""
    cat_names = [
        "BRAYVE (Youth Violence Prevention & Mentoring)",
        "Community Violence Response",
        "Domestic Violence & Intimate Partner Violence (DV/IPV)",
        "Equitable Food Access",
        "Health & Health Care (Behavioral Health & Recovery)",
        "Housing Services & Homelessness Prevention",
        "Inclement Weather Response",
        "Emergency Sheltering",
    ]
    cat_nodes = []
    grand_total = 0
    with pdfplumber.open(RAW / "comp_grants_handout.pdf") as pdf:
        for i, page in enumerate(pdf.pages):
            cname = cat_names[i] if i < len(cat_names) else f"Category {i+1}"
            awards = []
            for t in page.extract_tables():
                for row in t:
                    cells = [clean_label((c or "").replace("\n", " ")) for c in row]
                    if len(cells) >= 5 and cells[0] and not cells[0].startswith(("Agency", "TOTAL", "Total", "Health &", "Housing", "BRAYVE", "Community", "DV/IPV", "Equitable", "Inclement", "Sheltering", "Applicants", "27-28")):
                        alloc_str = re.sub(r"\s+", "", cells[4]).replace("$", "").replace(",", "")
                        try:
                            amt = int(round(float(alloc_str)))
                            if amt > 0:
                                agency = cells[0]
                                prog = cells[1]
                                score = cells[3]
                                awards.append((agency, prog, amt, score))
                                grand_total += amt
                        except ValueError:
                            pass
            if awards:
                awards.sort(key=lambda x: -x[2])
                cat_nodes.append(
                    make_node(
                        cname,
                        cycle="2027-2028 Biennial",
                        category="Human Services Grants",
                        source="City of Tacoma 2027-2028 Competitive Funding Recommendations (File 26-0805)",
                        children=[
                            make_node(
                                f"{agency} — {prog}",
                                value=amt / 2.0,
                                native_value=amt,
                                cycle="2027-2028 Biennial",
                                category="Nonprofit Grant",
                                notes=f"NCS Competitive Grant Award · Score: {score}" if score else "NCS Competitive Grant Award",
                                source=f"File 26-0805 Competitive Funding Handout (p. {i+1})",
                            )
                            for agency, prog, amt, score in awards
                        ],
                    )
                )
    return cat_nodes, grand_total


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
                source="City of Tacoma 2027-2028 Budget (Tacoma 2035 Goal Areas)",
                children=sub_nodes,
            )
        )

    # Final Adopted General Fund Amendments (Substitute Ordinance 29140, Exhibit B, p. 8: net +$763,000)
    gf_amendments = [
        ("Code Compliance and Enforcement (Ord. 29125 Outreach)", 350_000, "Public outreach & education for property maintenance ordinance."),
        ("Community Workforce Agreement Support", 200_000, "Consultant to negotiate Priority Hire CWA with building trades."),
        ("Crisis Response Study (Update 2021 Alternative Response Study)", 150_000, "Independent consultant-led study of crisis services, gaps & costed options."),
        ("Crisis Response Support (General Fund Share)", 133_000, "Case management for behavioral health & substance use crisis outreach (+$267k in Fund 1185)."),
        ("Workforce Program for Recently Sheltered Individuals", 130_000, "Single point of contact connecting recently sheltered individuals to employment."),
        ("Emergency Rental Assistance Funds (Matching)", 100_000, "One-time housing stabilization assistance matched with philanthropic partner."),
        ("Wood Waste & Lumber Storage Yard Feasibility Study", 100_000, "Feasibility study for municipal wood sort yard and lumber storage site."),
        ("Nativity House Nurse Practitioner", 50_000, "Low-barrier healthcare at Nativity House Shelter."),
        ("Civil Immigration Enforcement Signage on City Property", 50_000, "Complete installation of civil immigration enforcement signs."),
    ]
    goal_nodes.append(
        make_node(
            "Adopted Council Amendments (Exhibit B — 9 Items)",
            cycle="2027-2028 Biennial",
            category="Operating",
            source="Substitute Ordinance No. 29140, Exhibit B (p. 8)",
            notes="Adopted Nov 17, 2026 ($1.263M gross additions; -$500k St. Ann's contribution shifted to Fund 1195).",
            children=[
                make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Operating", notes=d, source="Ord. 29140 Exhibit B")
                for n, v, d in gf_amendments
            ],
        )
    )
    goal_nodes.sort(key=lambda x: -x["value"])
    return make_node(
        "Fund 0010: General Fund (50 Programs + 9 Amendments)",
        cycle="2027-2028 Biennial",
        category="Operating",
        source="Substitute Ordinance No. 29140 (Adopted Nov 17, 2026) & Balancing Act",
        notes="Core tax-funded municipal services ($697.23M net adopted). Includes Police, Fire Suppression, Libraries, Homelessness, Courts, Parks transfer, and Council amendments.",
        children=goal_nodes,
    )


def build_city_of_tacoma():
    gf_node = build_city_general_fund()
    ncs_grant_cats, ncs_grants_total = parse_ncs_competitive_grants()

    # Fund 1185: Human Services Grants, City Dedicated Revenues ($56,284,352 adopted)
    f1185_cso = 1_750_000
    f1185_crisis = 267_000
    f1185_other = 56_284_352 - ncs_grants_total - f1185_cso - f1185_crisis
    fund_1185 = make_node(
        "Fund 1185: Human Services Grants & Dedicated Revenues",
        cycle="2027-2028 Biennial",
        category="Special Revenue",
        source="Substitute Ordinance No. 29140 (pp. 6, 9) & File 26-0805",
        notes="Includes 64 individual nonprofit grants ($15.5M), adopted CSO 5.0 FTE & Crisis Response amendments ($2.02M), and direct NCS staff/contracts/federal-state human services grants.",
        children=[
            make_node(
                "NCS Direct Contracts, Staff & Federal/State Grants (Outside RFP)",
                value=f1185_other / 2.0,
                native_value=f1185_other,
                cycle="2027-2028 Biennial",
                category="Operating",
                notes="Includes non-RFP shelter/DV/health/housing contracts ($7.29M+ outside RFP), NCS staff, and state/federal human services pass-through grants.",
                source="Ord. 29140 & File 26-0805",
            ),
            make_node(
                "NCS Competitive Nonprofit Grants (64 Awarded Programs)",
                cycle="2027-2028 Biennial",
                category="Human Services Grants",
                source="File 26-0805 Competitive Funding Recommendations",
                children=ncs_grant_cats,
            ),
            make_node(
                "Adopted Amendment: Community Service Officers (5.0 FTEs)",
                value=f1185_cso / 2.0,
                native_value=f1185_cso,
                cycle="2027-2028 Biennial",
                category="Operating",
                notes="Continuation of CSO program with 5.0 FTEs and operating expenses through 2028.",
                source="Ord. 29140 Exhibit B (p. 9)",
            ),
            make_node(
                "Adopted Amendment: Behavioral Health Crisis Response Support",
                value=f1185_crisis / 2.0,
                native_value=f1185_crisis,
                cycle="2027-2028 Biennial",
                category="Operating",
                notes="Case management for behavioral health, substance use & co-occurring crisis response (+$133k in GF = $400k total).",
                source="Ord. 29140 Exhibit B (p. 9)",
            ),
        ],
    )

    # Fund 1195: CED Grants, Housing, and Tacoma Creates ($52,500,462 adopted)
    fund_1195 = make_node(
        "Fund 1195: CED Grants, Housing & Tacoma Creates",
        cycle="2027-2028 Biennial",
        category="Special Revenue",
        source="Substitute Ordinance No. 29140 (pp. 6, 9)",
        children=[
            make_node("Affordable Housing Sales Tax, CED Grants & Tacoma Creates", value=51_000_462 / 2.0, native_value=51_000_462, cycle="2027-2028 Biennial", category="Operating", notes="Includes ~$23.5M dedicated affordable housing sales tax, Tacoma Creates cultural access tax, and CDBG/HOME grants.", source="Ord. 29140 p. 6"),
            make_node("Adopted Amendment: St. Ann's Expansion (100 Mental Health Beds)", value=1_500_000 / 2.0, native_value=1_500_000, cycle="2027-2028 Biennial", category="Capital", notes="Contribution to Trouvés Health Care Corp for 100 full-time mental health care beds at St. Ann's.", source="Ord. 29140 Exhibit B (p. 9)"),
        ],
    )

    # All 19 Special Revenue Funds ($462,501,034 adopted, Ord. 29140 p. 6)
    other_special_rev = [
        ("Fund 1155: Emergency Medical Services (EMS)", 112_051_613, "Voter-approved EMS levy funding paramedic, ambulance & emergency medical response."),
        ("Fund 1065: Streets Operation, Engineering & Transportation", 92_996_782, "Street maintenance, traffic engineering, signs, signals, and roadway operations."),
        ("Fund 1085: Voted Streets Initiative", 83_982_266, "Voter-approved street paving, arterial preservation, and residential street repair."),
        ("Fund 1070: Transportation Benefit District (TBD)", 26_557_020, "0.1% sales tax & vehicle license fee for street preservation and pedestrian safety."),
        ("Fund 1180: Tourism and Lodging Tax", 11_051_000, "Hotel/motel lodging tax funding tourism promotion and convention marketing."),
        ("Fund 1650: Traffic Enforcement, Engineering & Education", 8_503_508, "Red-light and school-zone speed camera revenues dedicated to traffic safety."),
        ("Fund 1267: Police Grants", 7_272_404, "State and federal law enforcement grants."),
        ("Fund 1090: Fire Grants", 2_484_363, "Federal and state fire/rescue equipment and staffing grants."),
        ("Fund 1100: PWF Property Management", 1_980_582, "City-owned real property management and leasing."),
        ("Fund 1020: Municipal Court Grants", 1_225_313, "Therapeutic court and judicial grant programs."),
        ("Fund 1431: Municipal Cable TV (TV Tacoma)", 1_178_777, "Cable franchise PEG capital and broadcast support."),
        ("Fund 1236: Small Business Enterprise / Equity in Contracting", 1_079_975, "EIC contracting equity and small business support."),
        ("Fund 1145: Demolition and Building Services", 1_020_499, "Dangerous building abatement and demolition."),
        ("Fund 1200: Library Donations and Grants", 801_500, "Dedicated Tacoma Public Library grants and philanthropic gifts."),
        ("Fund 1500: Local Employment & Apprenticeship (LEAP)", 656_798, "Local hire and apprenticeship compliance on public works."),
        ("Fund 1030: Council Contingency", 586_000, "City Council discretionary one-time contingency fund."),
        ("Fund 1050: Transportation Revenues", 287_820, "Dedicated transportation revenue clearing fund."),
    ]
    special_rev_nodes = [
        make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Special Revenue", notes=d, source="Substitute Ordinance No. 29140 (p. 6)")
        for n, v, d in other_special_rev
    ] + [fund_1185, fund_1195]
    special_rev_nodes.sort(key=lambda x: -x["value"])
    special_rev_group = make_node(
        "Special Revenue Funds (19 Funds · EMS, Streets, Human Services)",
        cycle="2027-2028 Biennial",
        category="Special Revenue",
        source="Substitute Ordinance No. 29140, Exhibit A (p. 6)",
        children=special_rev_nodes,
    )

    # All 10 Non-TPU Enterprise Funds ($916,543,378 adopted, Ord. 29140 p. 7)
    enterprise_funds = [
        ("Fund 4300: Wastewater Utility", 352_640_795, "Sanitary sewer collection, Central & North End treatment plants, Puyallup Ave sewer & trunk mains."),
        ("Fund 4200: Solid Waste Utility", 235_981_147, "Residential/commercial garbage, recycling, food/yard waste, Recovery & Transfer Center, Call-2-Haul & Tidy-Up Tacoma."),
        ("Fund 4301: Surface Water (Stormwater) Utility", 177_554_912, "Stormwater drainage, Puget Sound water quality, green infrastructure, and flood control."),
        ("Fund 4110: Permitting Services", 60_397_268, "Building, site development, and land-use permitting funded by permit fees."),
        ("Fund 4180: Tacoma Dome", 34_270_151, "Operations, event production, and capital upkeep of the Tacoma Dome."),
        ("Fund 4165: Greater Tacoma Convention & Trade Center", 30_524_211, "Convention center operations, events, and debt/facility support."),
        ("Fund 4140: Parking Operating", 14_220_147, "Municipal parking garages, surface lots, and on-street meters."),
        ("Fund 4170: Baseball Park — Cheney Stadium", 5_057_776, "City stadium lease, capital maintenance, and debt support."),
        ("Fund 4190: Performing Arts — Tacoma City Theaters", 4_467_580, "Pantages Theater, Rialto Theater, and Theater on the Square facility operations."),
        ("Fund 4120: Tacoma Rail Mountain Division", 1_429_391, "Mountain Division rail corridor maintenance and operations."),
    ]
    enterprise_group = make_node(
        "Enterprise Funds — Non-TPU (10 Funds · Sewer, Trash, Permits, Venues)",
        cycle="2027-2028 Biennial",
        category="Enterprise",
        source="Substitute Ordinance No. 29140, Exhibit A (p. 7)",
        children=[
            make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Enterprise", notes=d, source="Substitute Ordinance No. 29140 (p. 7)")
            for n, v, d in enterprise_funds
        ],
    )

    # All 10 Trust & Agency Funds ($912,988,867 adopted, Ord. 29140 p. 7)
    trust_funds = [
        ("Fund 6100: Tacoma Employees' Retirement System (TERS)", 586_234_085, "Defined-benefit pension payments and investment administration for City & TPU retirees."),
        ("Fund 6430: Employee Health Care Trust (Self-Insured Medical)", 254_295_665, "Self-insured medical claims and plan administration for City employees (+41% cost surge 2021-2025)."),
        ("Fund 6460: Employee Dental Care Trust", 16_979_033, "City employee dental benefits."),
        ("Fund 6795: Agency — Public Facilities District", 13_243_213, "Regional PFD sales tax pass-through for Greater Tacoma Convention Center."),
        ("Fund 6150: Firefighters LEOFF 1 Relief & Pension", 12_153_310, "Legacy pre-1977 firefighter pension obligations."),
        ("Fund 6120: Police LEOFF 1 Relief & Pension", 10_786_740, "Legacy pre-1977 police pension obligations."),
        ("Fund 6470: Firefighters LEOFF 1 Health Care", 8_413_000, "Lifetime medical & long-term care for LEOFF 1 retired firefighters."),
        ("Fund 6480: Police LEOFF 1 Health Care", 7_983_000, "Lifetime medical & long-term care for LEOFF 1 retired police officers."),
        ("Fund 6440: Employee Group Life Insurance", 2_751_621, "Group life and disability insurance trust."),
        ("Fund 6050: Deferred Compensation", 149_200, "457(b) deferred compensation plan administration."),
    ]
    trust_group = make_node(
        "Pension, Health Care & Trust Funds (10 Funds · TERS & Medical)",
        cycle="2027-2028 Biennial",
        category="Pension & Health Trust",
        source="Substitute Ordinance No. 29140, Exhibit A (p. 7)",
        children=[
            make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Pension & Health Trust", notes=d, source="Substitute Ordinance No. 29140 (p. 7)")
            for n, v, d in trust_funds
        ],
    )

    # All 9 Non-TPU Internal Service Funds ($342,667,574 adopted, Ord. 29140 p. 7)
    internal_funds = [
        ("Fund 5800: General Government Internal Services (IT, Finance, HR, Legal)", 225_374_647, "Centralized IT/SAP/Cybersecurity, Finance, HR, City Attorney Civil Division, and City Manager overhead billed across departments."),
        ("Fund 5400: General Government Fleet Services", 36_790_205, "Municipal vehicle acquisition, fuel, and fleet maintenance (police, fire, streets)."),
        ("Fund 5700: Facilities Maintenance", 23_551_046, "City Hall, municipal buildings, utilities, and custodial/facility upkeep."),
        ("Fund 5570: Workers' Compensation", 21_808_805, "Self-insured workers' compensation claims and safety administration."),
        ("Fund 5550: Third Party Liability Claims", 21_501_146, "Municipal legal settlements, judgments, and liability insurance."),
        ("Fund 5540: Radio Communications", 6_513_007, "Emergency and municipal radio communications systems."),
        ("Fund 5453: Asphalt Plant Operations", 3_222_368, "City-operated asphalt production for street maintenance."),
        ("Fund 5560: Unemployment Compensation", 2_842_979, "Self-insured municipal unemployment benefit claims."),
        ("Fund 5086: Tacoma Training & Employment Program (TTEP)", 1_063_372, "Internal job training and workforce development fund."),
    ]
    internal_group = make_node(
        "Internal Service Funds — Non-TPU (9 Funds · IT, Fleet, Liability)",
        cycle="2027-2028 Biennial",
        category="Internal Service",
        source="Substitute Ordinance No. 29140, Exhibit A (p. 7)",
        children=[
            make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Internal Service", notes=d, source="Substitute Ordinance No. 29140 (p. 7)")
            for n, v, d in internal_funds
        ],
    )

    # Capital Project Funds ($28,618,576 REET + $18,310,520 Exhibit D = $46,929,096 adopted)
    exhibit_d_projects = [
        ("Fund 1060: Transportation Capital & Engineering (17 Projects)", [
            ("PWK-0080: Capital Sidewalk Program", 2_400_208, "Sidewalk replacement backlog (REET2)."),
            ("TBD Tax for Pedestrian Safety", 1_467_812, "0.1% sales tax for street & pedestrian safety (Fund 1070)."),
            ("City-Wide Striping Program", 1_436_000, "Roadway striping and pavement markings (Fund 1065)."),
            ("PWK-0071: South Tacoma Tree Canopy (Ecology Partnership)", 1_362_000, "Tree planting & environmental improvements in Bridge Point area."),
            ("PWK-0080: Safe Routes to School Infrastructure", 1_300_000, "Walking and biking infrastructure for youth (REET2)."),
            ("PWK-0080: Vision Zero Infrastructure Improvements", 1_100_000, "Traffic fatality & serious injury elimination projects (REET1)."),
            ("Transportation Grant Match Reserve", 1_000_000, "Matching funds for transportation capital grants (REET2)."),
            ("PWK-0080: Active Transportation Infrastructure", 900_000, "Complete streets & missing sidewalk links (REET1)."),
            ("PWK-0080: Traffic Signal Rebuild — 72nd & Hosmer", 800_000, "Signal rebuild design and right-of-way (REET1)."),
            ("662000: Citywide ADA Program", 700_000, "ADA curb ramps and accessibility upgrades (REET2)."),
            ("PWK-0080: Pavement Marking Improvements (~100 Intersections)", 600_000, "Thermoplastic crosswalks and stop lines (REET1)."),
            ("PWK-0072: Traffic Beacon Improvements (RRFBs)", 300_000, "Rectangular Rapid Flash Beacons at crosswalks (REET1)."),
            ("PWK-0080: Neighborhood Traffic Calming", 250_000, "Speed humps, traffic circles, bulb-outs (REET2)."),
            ("662000: PWE/PDS Housing Equity-Accessibility Infrastructure", 250_000, "Curb ramps & sidewalks near affordable housing (REET1)."),
            ("PWK-0080: Streetlight Infrastructure Improvements", 200_000, "Replace failing streetlight circuits (REET1)."),
            ("661300: Transportation Capital Reserve", 200_000, "Cash reserve for transportation capital."),
            ("PWK-0080: Guardrail & Traffic Barrier Improvements", 150_000, "Guardrails, medians, and pedestrian/bike barriers (REET1)."),
        ]),
        ("Fund 3211: General Capital Projects (3 Projects)", [
            ("814110: Tacoma Fire Prevention Relocation to Lighthouse Facility", 3_064_500, "Renovation of Lighthouse facility for Fire Prevention consolidation."),
            ("814110: Tacoma Fire Dispatch Relocation to South Sound 911", 520_000, "Tenant improvements at South Sound 911 for Fire dispatch."),
            ("General Capital Reserve", 302_000, "Cash reserve for general capital projects."),
        ]),
        ("Fund 1140: PWE Paths & Trails Reserve", [
            ("668000: Paths & Trails Capital Reserve", 8_000, "Additional paths and trails reserve."),
        ]),
    ]
    capital_group = make_node(
        "Capital Project Funds (REET + 21 Exhibit D Projects)",
        cycle="2027-2028 Biennial",
        category="Capital",
        source="Substitute Ordinance No. 29140, Exhibits A, C & D (pp. 6, 10-11)",
        children=[
            make_node("Fund 3210: Real Estate Excise Tax (REET) & Capital Contributions", value=28_618_576 / 2.0, native_value=28_618_576, cycle="2027-2028 Biennial", category="Capital", notes="REET1 & REET2 real estate transfer taxes funding municipal capital projects.", source="Ord. 29140 p. 6"),
        ] + [
            make_node(
                fname,
                cycle="2027-2028 Biennial",
                category="Capital",
                source="Ord. 29140 Exhibit D (p. 11)",
                children=[
                    make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Capital", notes=d, source="Ord. 29140 Exhibit D")
                    for n, v, d in items
                ],
            )
            for fname, items in exhibit_d_projects
        ],
    )

    # All 5 Debt Service Funds ($25,007,680 adopted, Ord. 29140 p. 6)
    debt_funds = [
        ("Fund 2040: 2009 LTGO Bonds", 13_752_936),
        ("Fund 2041: 2010 LTGO Bonds", 5_638_289),
        ("Fund 2043: 2017 & 2021 Refunding LTGO Bonds", 4_108_330),
        ("Fund 2035: Non-Voted Bonds", 778_125),
        ("Fund 2038: Public Works Trust Fund Loans", 730_000),
    ]
    debt_group = make_node(
        "Debt Service Funds (5 General Government Bond/Loan Series)",
        cycle="2027-2028 Biennial",
        category="Debt Service",
        source="Substitute Ordinance No. 29140, Exhibit A (p. 6)",
        children=[
            make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Debt Service", source="Ord. 29140 p. 6")
            for n, v in debt_funds
        ],
    )

    return make_node(
        "City of Tacoma (Excl. TPU)",
        cycle="2027-2028 Biennial",
        category="Municipal Government",
        source="Adopted Substitute Ordinance No. 29140 (Nov 17, 2026) & File 26-0805",
        notes="All 52 legally adopted non-TPU City funds ($3.40B biennial): General Fund (50 programs + 9 amendments), 19 Special Revenue funds (incl. 64 NCS nonprofit grants), 10 Enterprise funds (Wastewater, Solid Waste, Surface Water, Permits, Dome, Convention Center), 10 Pension/Health Trust funds, 9 Internal Service funds, 5 Debt Service funds, and 21 Capital projects.",
        children=[enterprise_group, trust_group, gf_node, special_rev_group, internal_group, capital_group, debt_group],
    )


# ---------------------------------------------------------------------------
# 2. TACOMA PUBLIC UTILITIES (TPU 2027-2028 — O&M, Taxes, Bond Series, 63 Cost Centers, 177 CapEx)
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
                children=[make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Operating", source="TPU Budget p. 50") for n, v in tpu_cs_centers],
            ),
            make_node(
                "External Affairs (6 Cost Centers)",
                cycle="2027-2028 Biennial",
                category="Operating",
                source="TPU Budget p. 51",
                children=[make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Operating", source="TPU Budget p. 51") for n, v in tpu_ea_centers],
            ),
            make_node(
                "TPU Support Services (4 Cost Centers)",
                cycle="2027-2028 Biennial",
                category="Operating",
                source="TPU Budget pp. 57-58",
                children=[make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Operating", source="TPU Budget pp. 57-58") for n, v in tpu_support_centers],
            ),
            make_node(
                "TPU Administration (4 Cost Centers)",
                cycle="2027-2028 Biennial",
                category="Operating",
                source="TPU Budget pp. 55-56",
                children=[make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Operating", source="TPU Budget pp. 55-56") for n, v in tpu_admin_centers],
            ),
        ],
    )
    shared_total_biennial = shared_services_node["native_value"]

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
                source="TPU Budget p. 19",
                children=[make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Taxes & Transfers", source="TPU Budget p. 19") for n, v in power_taxes],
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
    power_om_nodes = [make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Operating", source="TPU Budget p. 18") for n, v in power_om_other] + [power_admin_node]
    power_om_nodes.sort(key=lambda x: -x["value"])

    power_cap_groups = parse_tpu_capital_projects(
        doc, 22, 26,
        {
            "General Plant Capital Projects", "General Plant  A & R", "General Plant A & R",
            "Generation Capital Projects", "Generation A & R", "Generation  A & R",
            "Power Management Capital Projects",
            "Transmission & Distribution Capital Projects", "Transmission & Distribution A & R", "Transmission & Distribution  A & R",
            "Utility Technology Services Capital Projects", "Utility Technology Services A & R", "Utility Technology Services  A & R",
        },
    )
    power_cap_nodes = [
        make_node(
            clean_label(gname),
            cycle="2027-2028 Biennial",
            category="Capital",
            source="TPU Budget pp. 21-26",
            children=[make_node(pname, value=amt / 2.0, native_value=amt, cycle="2027-2028 Biennial", category="Capital", source="TPU Budget Power Capital") for pname, amt in sorted(items, key=lambda x: -x[1])],
        )
        for gname, items in power_cap_groups
    ]
    power_cap_nodes.sort(key=lambda x: -x["value"])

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
    power_node = make_node(
        "Fund 4700: Tacoma Power",
        cycle="2027-2028 Biennial",
        category="Utility Enterprise",
        source="TPU 2027-2028 Proposed Biennium Budget (pp. 15-26) & Ord. 29140",
        children=[
            make_node("Power Operations & Maintenance", cycle="2027-2028 Biennial", category="Operating", source="TPU Budget pp. 18-19", children=power_om_nodes),
            make_node("Power Capital Projects (101 Projects)", cycle="2027-2028 Biennial", category="Capital", source="TPU Budget pp. 21-26", children=power_cap_nodes),
            make_node("Power Debt Service (by Bond Series)", cycle="2027-2028 Biennial", category="Debt Service", source="TPU Budget p. 20", children=[make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Debt Service", source="TPU Budget p. 20") for n, v in power_debt_items]),
        ],
    )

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
        source="TPU Budget pp. 31-32",
        children=[
            make_node("Water Direct Administration O&M (Net of Shared Services)", value=water_admin_net / 2.0, native_value=water_admin_net, cycle="2027-2028 Biennial", category="Operating", source="TPU Budget p. 31"),
            make_node("Water Tax Payments (City, State & Franchise)", cycle="2027-2028 Biennial", category="Taxes & Transfers", source="TPU Budget p. 32", children=[make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Taxes & Transfers", source="TPU Budget p. 32") for n, v in water_taxes]),
        ],
    )
    water_om_other = [
        ("Maintenance & Construction", 42_949_436),
        ("Source Water & Treatment Operations", 29_242_558),
        ("Planning & Engineering", 17_113_886),
        ("Customer & Financial Services", 10_486_935),
    ]
    water_om_nodes = [make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Operating", source="TPU Budget p. 31") for n, v in water_om_other] + [water_admin_node]
    water_om_nodes.sort(key=lambda x: -x["value"])

    water_cap_groups = parse_tpu_capital_projects(doc, 34, 36, {"General Plant", "Water Source", "Water Treatment", "Water Distribution"})
    water_cap_nodes = [
        make_node(
            clean_label(gname),
            cycle="2027-2028 Biennial",
            category="Capital",
            source="TPU Budget pp. 34-36",
            children=[make_node(pname, value=amt / 2.0, native_value=amt, cycle="2027-2028 Biennial", category="Capital", source="TPU Budget Water Capital") for pname, amt in sorted(items, key=lambda x: -x[1])],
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
    water_node = make_node(
        "Fund 4600: Tacoma Water",
        cycle="2027-2028 Biennial",
        category="Utility Enterprise",
        source="TPU 2027-2028 Proposed Biennium Budget (pp. 29-36) & Ord. 29140",
        children=[
            make_node("Water Operations & Maintenance", cycle="2027-2028 Biennial", category="Operating", source="TPU Budget pp. 31-32", children=water_om_nodes),
            make_node("Water Capital Projects (66 Projects)", cycle="2027-2028 Biennial", category="Capital", source="TPU Budget pp. 34-36", children=water_cap_nodes),
            make_node("Water Debt Service (by Bond & State Loan Series)", cycle="2027-2028 Biennial", category="Debt Service", source="TPU Budget p. 33", children=[make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Debt Service", source="TPU Budget p. 33") for n, v in water_debt_items]),
        ],
    )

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
            make_node("Rail Tax Payments (City & State)", cycle="2027-2028 Biennial", category="Taxes & Transfers", source="TPU Budget p. 42", children=[make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Taxes & Transfers", source="TPU Budget p. 42") for n, v in rail_taxes if v >= 100]),
        ],
    )
    rail_om_other = [
        ("Rail Operations", 30_345_021),
        ("Mechanical", 13_317_793),
        ("Construction & Track Maintenance", 8_137_842),
    ]
    rail_om_nodes = [make_node(n, value=v / 2.0, native_value=v, cycle="2027-2028 Biennial", category="Operating", source="TPU Budget p. 41") for n, v in rail_om_other] + [rail_admin_node]
    rail_om_nodes.sort(key=lambda x: -x["value"])

    rail_cap_groups = parse_tpu_capital_projects(doc, 44, 46, {"Communications", "Facility Upgrades", "Rail Equipment/Vehicles", "Track Improvements"})
    rail_cap_nodes = [
        make_node(
            clean_label(gname),
            cycle="2027-2028 Biennial",
            category="Capital",
            source="TPU Budget pp. 44-46",
            children=[make_node(pname, value=amt / 2.0, native_value=amt, cycle="2027-2028 Biennial", category="Capital", source="TPU Budget Rail Capital") for pname, amt in sorted(items, key=lambda x: -x[1])],
        )
        for gname, items in rail_cap_groups
    ]
    rail_cap_nodes.sort(key=lambda x: -x["value"])

    rail_node = make_node(
        "Fund 4500: Tacoma Rail",
        cycle="2027-2028 Biennial",
        category="Utility Enterprise",
        source="TPU 2027-2028 Proposed Biennium Budget (pp. 39-46) & Ord. 29140",
        children=[
            make_node("Rail Operations & Maintenance", cycle="2027-2028 Biennial", category="Operating", source="TPU Budget pp. 41-42", children=rail_om_nodes),
            make_node("Rail Capital Outlay (10 Projects)", cycle="2027-2028 Biennial", category="Capital", source="TPU Budget pp. 44-46", children=rail_cap_nodes),
            make_node("Rail Bank Loans — Principal", value=1_205_580 / 2.0, native_value=1_205_580, cycle="2027-2028 Biennial", category="Debt Service", source="TPU Budget p. 43"),
        ],
    )

    fleet_node = make_node(
        "Fund 5050: TPU Fleet Services",
        cycle="2027-2028 Biennial",
        category="Internal Service",
        ftes=32.0,
        source="TPU Budget p. 61 & Ord. 29140",
        children=[
            make_node("Personnel Costs", value=11_513_257 / 2.0, native_value=11_513_257, cycle="2027-2028 Biennial", category="Operating", source="TPU Budget p. 61"),
            make_node("Capital Outlay", value=993_600 / 2.0, native_value=993_600, cycle="2027-2028 Biennial", category="Capital", source="TPU Budget p. 61"),
            make_node("Other Charges", value=990_766 / 2.0, native_value=990_766, cycle="2027-2028 Biennial", category="Operating", source="TPU Budget p. 61"),
            make_node("Assessments", value=921_619 / 2.0, native_value=921_619, cycle="2027-2028 Biennial", category="Operating", source="TPU Budget p. 61"),
            make_node("Services", value=469_059 / 2.0, native_value=469_059, cycle="2027-2028 Biennial", category="Operating", source="TPU Budget p. 61"),
            make_node("Supplies", value=118_909 / 2.0, native_value=118_909, cycle="2027-2028 Biennial", category="Operating", source="TPU Budget p. 61"),
        ],
    )
    family_need_node = make_node("Fund 4805: TPU Low Income Assistance (Family Need)", value=12_102_408 / 2.0, native_value=12_102_408, cycle="2027-2028 Biennial", category="Assistance", source="TPU Budget p. 69 & Ord. 29140")
    self_ins_node = make_node(
        "Fund 4800: TPU Self-Insurance Claims",
        cycle="2027-2028 Biennial",
        category="Internal Service",
        source="TPU Budget p. 65 & Ord. 29140",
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
        source="TPU 2027-2028 Proposed Biennium Budget & Ord. 29140",
        notes="Includes Power, Water, Rail, 63 Shared Services & City Chargeback cost centers, Fleet, Low Income Assistance, and Self-Insurance — drilled down to O&M sections, City/State taxes, 21 bond/loan debt lines, and 177 capital projects.",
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
                    make_node(f"{act_name} ({act})", cycle="2026-2027 Annual", category="Operating", source="WA OSPI 2026-27 F-195 CSV", children=obj_nodes)
                )
        if act_nodes:
            act_nodes.sort(key=lambda x: -x["value"])
            prog_name = OSPI_PROGRAMS.get(prog, f"Program {prog}")
            prog_nodes.append(
                make_node(f"{prog_name} (Prog {prog})", cycle="2026-2027 Annual", category="Operating", source="WA OSPI 2026-27 F-195 CSV", children=act_nodes)
            )
    prog_nodes.sort(key=lambda x: -x["value"])

    gf_node = make_node(
        "General Fund (Operating — 44 Programs)",
        cycle="2026-2027 Annual",
        category="Operating",
        source="WA OSPI 2026-27 F-195 & TPS Resolution No. 2183",
        notes="Revenues $624.59M (~72% State, ~16% Local Levy, ~8% Federal). Net General Fund appropriation is $614,741,729.",
        children=prog_nodes,
    )
    cap_node = make_node(
        "Capital Projects Fund",
        cycle="2026-2027 Annual",
        category="Capital",
        source="WA OSPI 2026-27 F-195 & TPS Resolution No. 2183",
        notes="2024 $650M Bond + 2020 Bond pipeline: Whittier ES replacement, IDEA High School (Gault), The Garage STEM Center, Central Kitchen, CAB renovation, turf & HVAC upgrades.",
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
            c = "Capital" if "Capital" in lbl else ("Debt Service" if "Debt" in lbl else category)
            kids.append(make_node(lbl, value=amt, native_value=amt, cycle="2027 Annual", category=c, source=f"Parks Tacoma 2027 Budget Hearing #1 (Slide {page_num})"))
        return make_node(name, cycle="2027 Annual", category=category, source=f"Parks Tacoma 2027 Budget Hearing #1 (Slide {page_num})", children=kids)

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
        cap_nodes.append(make_node(cname, cycle="2027 Annual", category="Capital", notes=note, source="Parks Tacoma 2027 Budget Slide 29", children=src_kids))

    cap_node = make_node(
        "Parks Capital Projects Fund (2027)",
        cycle="2027 Annual",
        category="Capital",
        source="Parks Tacoma 2027 Budget Hearing #1 (Slide 29)",
        notes="Total 2027 Capital Budget = $53,228,973 ($22.48M 2026 Bond + $10.57M 2014 Bond + $20.18M Grants/Donations/Enterprise).",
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
        notes="Operating & Enterprise ($96.8M) + Capital Projects ($53.2M) + UTGO Debt Service ($20.1M). Excludes $7.8M Internal Service Funds to avoid double-counting department charges.",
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
        notes="Combined all-in annual spending (Operating + Capital + Debt Service) across City of Tacoma (Adopted Substitute Ordinance No. 29140), Tacoma Public Utilities, Tacoma Public Schools (OSPI F-195), and Parks Tacoma. Biennial budgets (City & TPU) are divided by 2.",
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

    print("=== BUILD SUMMARY (ADOPTED ORD. 29140 + 64 NCS GRANTS) ===")
    print(f"Total Annualized All-In: ${root['value']:,.0f}")
    for child in root["children"]:
        pct = child["value"] / root["value"] * 100
        print(f"  {child['name']:35s}  ${child['value']:>14,.0f}/yr  ({pct:5.1f}%)")
        for sub in child.get("children", []):
            print(f"     - {sub['name']:62s}  ${sub['value']:>14,.0f}/yr")
    print(f"Total granular leaf rows: {len(rows):,d}")
    print(f"JSON size: {len(out_json)/1024:,.1f} KB")


if __name__ == "__main__":
    main()
