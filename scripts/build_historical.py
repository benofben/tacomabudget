#!/usr/bin/env python3
"""
Build historical spending time-series dataset with official BLS CPI-U (1940-2026)
for all 5 tabs: Overview, Tacoma, Pierce County, Washington State, and U.S. Federal.

Outputs:
  - data/historical_spending.json
  - docs/data/historical_spending.json
  - docs/data/historical_spending.js
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DOCS_DATA = ROOT / "docs" / "data"

# Official BLS CPI-U Annual Averages (1982-84 = 100), 1940-2026
# 2026 average (333.07) fetched directly from BLS Public API (CUUR0000SA0).
CPI_U = {
    1940: 14.0, 1945: 18.0, 1950: 24.1, 1955: 26.8, 1960: 29.6,
    1965: 31.5, 1970: 38.8, 1975: 53.8, 1980: 82.4, 1985: 107.6,
    1990: 130.7, 1995: 152.4, 1999: 166.6, 2000: 172.2, 2001: 177.1,
    2002: 179.9, 2003: 184.0, 2004: 188.9, 2005: 195.3, 2006: 201.6,
    2007: 207.3, 2008: 215.3, 2009: 214.5, 2010: 218.1, 2011: 224.9,
    2012: 229.6, 2013: 233.0, 2014: 236.7, 2015: 237.0, 2016: 240.0,
    2017: 245.1, 2018: 251.1, 2019: 255.7, 2020: 258.8, 2021: 271.0,
    2022: 292.7, 2023: 304.7, 2024: 313.7, 2025: 322.8, 2026: 333.07,
    2027: 333.07,  # baseline in 2026 dollars
}
BASE_CPI = CPI_U[2026]


def real_2026(nominal, year):
    cpi = CPI_U.get(year, BASE_CPI)
    return round(nominal * (BASE_CPI / cpi), 2)


def make_series(points, pop_by_year=None):
    out = []
    for yr, nom, lbl in points:
        r = real_2026(nom, yr)
        pt = {"year": yr, "label": lbl, "nominal": nom, "real_2026": r}
        if pop_by_year and yr in pop_by_year:
            pop = pop_by_year[yr]
            pt["pop"] = pop
            pt["per_cap_nominal"] = round(nom / pop, 2)
            pt["per_cap_real_2026"] = round(r / pop, 2)
        out.append(pt)
    return out


def main():
    # 1. U.S. Federal Outlays (FY1940-FY2026: OMB Historical Table 1.1 + US Treasury MTS Table 5 FY2015-FY2026)
    us_pop = {
        1940: 132.1e6, 1945: 139.9e6, 1950: 152.3e6, 1955: 165.9e6, 1960: 180.7e6,
        1965: 194.3e6, 1970: 205.1e6, 1975: 216.0e6, 1980: 227.2e6, 1985: 237.9e6,
        1990: 249.6e6, 1995: 266.3e6, 2000: 282.2e6, 2005: 295.5e6, 2008: 304.1e6,
        2009: 306.8e6, 2010: 309.3e6, 2011: 311.6e6, 2012: 313.8e6, 2013: 316.0e6,
        2014: 318.3e6, 2015: 320.7e6, 2016: 323.1e6, 2017: 325.1e6, 2018: 326.8e6,
        2019: 328.3e6, 2020: 331.5e6, 2021: 332.0e6, 2022: 333.3e6, 2023: 334.9e6,
        2024: 336.8e6, 2025: 338.5e6, 2026: 340.0e6,
    }
    federal_pts = [
        (1940, 9.47e9, "FY1940"),
        (1945, 92.71e9, "FY1945 (WWII Peak)"),
        (1950, 42.56e9, "FY1950"),
        (1955, 68.44e9, "FY1955"),
        (1960, 92.19e9, "FY1960"),
        (1965, 118.23e9, "FY1965"),
        (1970, 195.65e9, "FY1970"),
        (1975, 332.33e9, "FY1975"),
        (1980, 590.94e9, "FY1980"),
        (1985, 946.40e9, "FY1985"),
        (1990, 1253.00e9, "FY1990"),
        (1995, 1515.75e9, "FY1995"),
        (2000, 1788.95e9, "FY2000"),
        (2005, 2471.96e9, "FY2005"),
        (2008, 2982.54e9, "FY2008"),
        (2009, 3517.68e9, "FY2009 (GFC)"),
        (2010, 3457.08e9, "FY2010"),
        (2011, 3603.06e9, "FY2011"),
        (2012, 3526.56e9, "FY2012"),
        (2013, 3454.88e9, "FY2013"),
        (2014, 3506.28e9, "FY2014"),
        (2015, 3687.60e9, "FY2015"),
        (2016, 3854.10e9, "FY2016"),
        (2017, 3980.60e9, "FY2017"),
        (2018, 4107.70e9, "FY2018"),
        (2019, 4446.60e9, "FY2019"),
        (2020, 6551.90e9, "FY2020 (COVID)"),
        (2021, 6818.20e9, "FY2021 (COVID)"),
        (2022, 6271.50e9, "FY2022"),
        (2023, 6134.40e9, "FY2023"),
        (2024, 6751.60e9, "FY2024"),
        (2025, 7010.00e9, "FY2025"),
        (2026, 7395.80e9, "FY2026"),
    ]

    # 2. Washington State All-Funds Budgeted (Annualized = Biennial / 2, 1999-2027)
    wa_pop = {
        2000: 5.89e6, 2002: 6.05e6, 2004: 6.18e6, 2006: 6.37e6, 2008: 6.56e6,
        2010: 6.72e6, 2012: 6.89e6, 2014: 7.05e6, 2016: 7.28e6, 2018: 7.52e6,
        2020: 7.71e6, 2022: 7.78e6, 2024: 7.88e6, 2026: 8.00e6,
    }
    wa_pts = [
        (2000, 22.63e9, "1999-01"),
        (2002, 25.90e9, "2001-03"),
        (2004, 27.50e9, "2003-05"),
        (2006, 31.45e9, "2005-07"),
        (2008, 35.75e9, "2007-09"),
        (2010, 31.05e9, "2009-11"),
        (2012, 35.37e9, "2011-13"),
        (2014, 40.24e9, "2013-15"),
        (2016, 45.15e9, "2015-17"),
        (2018, 50.37e9, "2017-19"),
        (2020, 59.66e9, "2019-21"),
        (2022, 72.45e9, "2021-23"),
        (2024, 81.59e9, "2023-25"),
        (2026, 96.81e9, "2025-27"),
    ]

    # 3. Pierce County Adopted All-Funds Budget (Annualized, 2010-2027)
    pc_pop = {
        2010: 795000, 2011: 805000, 2014: 832000, 2016: 859000,
        2019: 905000, 2021: 925000, 2023: 928000, 2025: 935000, 2026: 940000,
    }
    pc_pts = [
        (2010, 796.5e6, "2010"),
        (2011, 762.3e6, "2011"),
        (2014, 978.1e6, "2014"),
        (2016, 903.7e6, "2016"),
        (2019, 1089.0e6, "2019"),
        (2021, 1200.0e6, "2020-21"),
        (2023, 1500.0e6, "2022-23"),
        (2025, 1600.0e6, "2024-25"),
        (2026, 1732.8e6, "2026-27"),
    ]

    # 4. City of Tacoma All-Funds (incl. TPU, Annualized = Biennial / 2, 2013-2028)
    tac_pop = {
        2014: 205000, 2016: 211000, 2018: 216000, 2020: 219346,
        2022: 221000, 2024: 223000, 2025: 224000, 2026: 225000,
    }
    tac_pts = [
        (2014, 1386.5e6, "2013-14"),
        (2016, 1550.0e6, "2015-16"),
        (2018, 1650.0e6, "2017-18"),
        (2020, 1750.0e6, "2019-20"),
        (2022, 1850.0e6, "2021-22"),
        (2024, 2150.0e6, "2023-24"),
        (2025, 2350.0e6, "2025-26"),
        (2026, 2681.6e6, "2027-28"),
    ]

    # 5. Overview Combined Per-Person Over Time (2014-2026 — aligned years across all 4 tiers!)
    # Uses City+TPU + Pierce County + WA State + US Federal per resident
    ov_years = [2014, 2016, 2018, 2020, 2022, 2024, 2026]
    fed_map = {p["year"]: p for p in make_series(federal_pts, us_pop)}
    wa_map = {p["year"]: p for p in make_series(wa_pts, wa_pop)}
    pc_series = make_series(pc_pts, pc_pop)
    tac_map = {p["year"]: p for p in make_series(tac_pts, tac_pop)}

    # Helper for nearest PC year
    def pc_for(yr):
        best = min(pc_series, key=lambda x: abs(x["year"] - yr))
        return best

    ov_pts_gross = []
    ov_pts_net_util = []
    ov_pts_net_tax = []
    for yr in ov_years:
        f = fed_map[yr]
        w = wa_map[yr]
        p = pc_for(yr)
        t = tac_map[yr]

        # Gross stacked (raw all-funds / city pop)
        nom_g = round(f["per_cap_nominal"] + w["per_cap_nominal"] + p["per_cap_nominal"] + t["per_cap_nominal"], 2)
        real_g = round(f["per_cap_real_2026"] + w["per_cap_real_2026"] + p["per_cap_real_2026"] + t["per_cap_real_2026"], 2)
        ov_pts_gross.append({
            "year": yr, "label": str(yr), "nominal": nom_g, "real_2026": real_g,
            "federal_nom": f["per_cap_nominal"], "wa_nom": w["per_cap_nominal"],
            "tacoma_nom": t["per_cap_nominal"], "pierce_nom": p["per_cap_nominal"],
            "federal_real": f["per_cap_real_2026"], "wa_real": w["per_cap_real_2026"],
            "tacoma_real": t["per_cap_real_2026"], "pierce_real": p["per_cap_real_2026"],
        })

        # Net Consolidated incl. Utilities (excl. 23% WA federal grants, City/County Internal Service & Trusts, TPU at 380k regional pop)
        w_nu_n, w_nu_r = round(w["per_cap_nominal"] * 0.775, 2), round(w["per_cap_real_2026"] * 0.775, 2)
        t_nu_n, t_nu_r = round(t["per_cap_nominal"] * 0.617, 2), round(t["per_cap_real_2026"] * 0.617, 2)
        p_nu_n, p_nu_r = round(p["per_cap_nominal"] * 0.752, 2), round(p["per_cap_real_2026"] * 0.752, 2)
        ov_pts_net_util.append({
            "year": yr, "label": str(yr),
            "nominal": round(f["per_cap_nominal"] + w_nu_n + t_nu_n + p_nu_n, 2),
            "real_2026": round(f["per_cap_real_2026"] + w_nu_r + t_nu_r + p_nu_r, 2),
            "federal_nom": f["per_cap_nominal"], "wa_nom": w_nu_n,
            "tacoma_nom": t_nu_n, "pierce_nom": p_nu_n,
            "federal_real": f["per_cap_real_2026"], "wa_real": w_nu_r,
            "tacoma_real": t_nu_r, "pierce_real": p_nu_r,
        })

        # Net Tax-Funded Only (also excl. ratepayer utility enterprises: TPU, City Sewer/Trash, County Sewer)
        t_nt_n, t_nt_r = round(t["per_cap_nominal"] * 0.230, 2), round(t["per_cap_real_2026"] * 0.230, 2)
        p_nt_n, p_nt_r = round(p["per_cap_nominal"] * 0.590, 2), round(p["per_cap_real_2026"] * 0.590, 2)
        ov_pts_net_tax.append({
            "year": yr, "label": str(yr),
            "nominal": round(f["per_cap_nominal"] + w_nu_n + t_nt_n + p_nt_n, 2),
            "real_2026": round(f["per_cap_real_2026"] + w_nu_r + t_nt_r + p_nt_r, 2),
            "federal_nom": f["per_cap_nominal"], "wa_nom": w_nu_n,
            "tacoma_nom": t_nt_n, "pierce_nom": p_nt_n,
            "federal_real": f["per_cap_real_2026"], "wa_real": w_nu_r,
            "tacoma_real": t_nt_r, "pierce_real": p_nt_r,
        })

    payload = {
        "cpi_base_year": 2026,
        "cpi_base_value": BASE_CPI,
        "cpi_source": "U.S. Bureau of Labor Statistics CPI-U Annual Averages (CUUR0000SA0)",
        "series": {
            "overview": {
                "title": "Combined Per-Person Spending Over Time (2014–2026)",
                "subtitle": "Annual public spending per Tacoma resident across Federal, WA State, City of Tacoma, and Pierce County (excludes Schools & Parks from historical series; switches with Overview mode above)",
                "unit": "per_person",
                "color": "#14212b",
                "source": "OMB Table 1.1, US Treasury MTS, WA LEAP/OFM, City of Tacoma & Pierce County Adopted Budgets; adjusted via BLS CPI-U",
                "points": ov_pts_net_tax,
                "points_by_mode": {
                    "net_tax": ov_pts_net_tax,
                    "net_util": ov_pts_net_util,
                    "gross": ov_pts_gross,
                },
            },
            "tacoma": {
                "title": "City of Tacoma (+TPU) Annualized Budget Over Time (2013–2028)",
                "subtitle": "Adopted biennial all-funds budget ÷ 2 (excludes Tacoma Public Schools & Parks Tacoma, which add $1.07B/yr in FY2027)",
                "unit": "total",
                "color": "#1d5c8c",
                "source": "City of Tacoma Adopted Biennial Budgets (2013-14 through 2027-28 Ord. 29140); adjusted via BLS CPI-U",
                "points": make_series(tac_pts, tac_pop),
            },
            "pierce": {
                "title": "Pierce County Annualized Budget Over Time (2010–2027)",
                "subtitle": "Adopted annual budgets (2010–2019) and adopted biennial budgets ÷ 2 (2020–2027)",
                "unit": "total",
                "color": "#6d4c9c",
                "source": "Pierce County Adopted Annual & Biennial Budgets (2010 through 2026-27 O2025-562s3); adjusted via BLS CPI-U",
                "points": pc_series,
            },
            "wa": {
                "title": "Washington State Annualized Budget Over Time (1999–2027)",
                "subtitle": "Enacted biennial all-funds budget (Operating + Capital + Transportation) ÷ 2",
                "unit": "total",
                "color": "#2b7a57",
                "source": "WA State LEAP / fiscal.wa.gov Historical Biennial Budgets (1999-01 through 2025-27 + 2026 Supp); adjusted via BLS CPI-U",
                "points": make_series(wa_pts, wa_pop),
            },
            "federal": {
                "title": "U.S. Federal Outlays Over Time (FY1940–FY2026)",
                "subtitle": "87 years of actual federal net outlays — WWII peak, Cold War, Great Recession, COVID-19 surge, and FY2026",
                "unit": "total",
                "color": "#b8433e",
                "source": "OMB Historical Table 1.1 (FY1940–FY2014) & U.S. Treasury MTS Table 5 (FY2015–FY2026 Final); adjusted via BLS CPI-U",
                "points": make_series(federal_pts, us_pop),
            },
        },
    }

    txt = json.dumps(payload, indent=2)
    (DATA / "historical_spending.json").write_text(txt)
    (DOCS_DATA / "historical_spending.json").write_text(txt)
    (DOCS_DATA / "historical_spending.js").write_text("window.HISTORICAL_SPENDING_DATA = " + json.dumps(payload) + ";\n")

    for k, s in payload["series"].items():
        pts = s["points"]
        print(f"{k:10s}: {len(pts):2d} pts ({pts[0]['label']} -> {pts[-1]['label']}) | nom: {pts[0]['nominal']:,.0f} -> {pts[-1]['nominal']:,.0f} | 2026$: {pts[0]['real_2026']:,.0f} -> {pts[-1]['real_2026']:,.0f}")


if __name__ == "__main__":
    main()
