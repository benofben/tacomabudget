# Tacoma Budget (`tacomabudget`)

**[Explore the Interactive Budget Graphic (GitHub Pages) →](https://benofben.github.io/tacomabudget/)**

An all-in, apples-to-apples analysis of Tacoma's local public-sector budgets—covering the **City of Tacoma**, **Tacoma Public Utilities (TPU)**, **Tacoma Public Schools (TPS)**, and **Parks Tacoma (Metro Parks)**, including both **Operating (OpEx)** and **Capital (CapEx) / Debt Service**, drilled down to **894 granular line items** from official FY2026–2028 budget books and Washington OSPI F-195 data files.

---

## Combined Top-Line Footprint (All-In, FY2027 Annualized)

Because the City of Tacoma and TPU adopt **biennial** (2-year) budgets while Tacoma Public Schools and Parks Tacoma adopt **annual** (1-year) budgets, all figures below are normalized to a **1-year (FY2027 equivalent)** basis. TPU is broken out separately from the City's all-funds total to avoid double-counting.

| Entity | Native Cycle | Annualized All-In (\$/yr) | Share | Granularity Included |
| :--- | :---: | :---: | :---: | :--- |
| **City of Tacoma (Excl. TPU)** | 2027–2028 Biennial | **\$1,699.5M** | 45.3% | General Fund (7 Goal Areas × **50 official programs** down to \$270/yr) + **21 Table 14 Capital Projects** + 18 Non-GF Enterprise/Trust/Special Depts |
| **Tacoma Public Utilities (TPU)** | 2027–2028 Biennial | **\$979.4M** | 26.1% | Power, Water, Rail, Fleet, Family Need, Self-Insurance — O&M sections, **13 City/State tax lines**, **21 bond/loan debt series**, & **177 individual capital projects** |
| **Tacoma Public Schools (TPS)** | 2026–2027 Annual | **\$904.1M** | 24.1% | OSPI F-195 General Fund (**44 programs × activities × objects**) + Capital Projects + Debt Service + ASB |
| **Parks Tacoma (Metro Parks)** | 2027 Annual | **\$170.1M** | 4.5% | General Fund (3 depts) + Enterprise (Zoo/Trek, Golf, Marina) + 2027 Capital Projects (11 categories × bond/grant source) + UTGO Debt |
| **Combined All-In Total** | — | **\$3.75B / yr** | **100%** | **989 leaf line items** (down to hundreds/thousands of dollars) |

*Notes:*
- *City General Fund (\$348.0M/yr) + City Non-TPU Other (~\$1,425.3M/yr) + TPU (\$876.7M/yr) = \$2.65B/yr (\$5.3B biennial), matching the City's adopted 2027–2028 Operating and Capital Budget with zero double-counting.*
- *Overlapping regional/county taxing districts (Pierce County, Port of Tacoma, Sound Transit, Pierce Transit) are not yet included in this top-line table.*
- *Standard Washington municipal "All-Funds" totals include both bond-funded capital spend and debt service on outstanding bonds in the same year, representing total annual cash appropriations.*

---

## Entity Summaries

### 1. City of Tacoma (2027–2028 Adopted Biennial Budget, Nov 17, 2026)
- **Total All-Funds:** \$5.3B biennial (\$2.65B/yr), up from ~\$4.7B in 2025–2026.
- **General Fund:** \$696.0M biennial (\$348.0M/yr), up from ~\$641.2M in 2025–2026.
  - **Revenues:** Sales Tax (\$154.9M), Property Tax (\$150.3M), Business/B&O Tax (\$141.4M), Utility Tax (\$134.3M), Licenses & Permits (\$47.4M), Miscellaneous (\$26.8M), Intergovernmental (\$25.3M).
  - **Community Safety:** \$424.7M (60.9% of General Fund).
- **Structural Deficit ("Roadmap to Recovery"):** Closed a \$40M biennial General Fund deficit (expenses growing ~4.8%/yr vs. revenues ~2.9%/yr; employee healthcare +41% from 2021–2025) via 100+ position cuts (~14 filled), merging Public Works & Environmental Services into EPW, moving Housing into NCS, and cutting the TFD HOPE team (with \$550k in bridge/study amendments). Forecasts still project an \$18M gap in 2029–2030 and \$40M by 2031–2032.

### 2. Tacoma Public Utilities (2027–2028 Biennial Budget)
- **Total TPU:** \$1,753.4M biennial (\$876.7M/yr, +6.4% vs. 2025–2026):
  - Tacoma Power: \$1,264.5M (72.1%)
  - Tacoma Water: \$367.4M (21.0%)
  - Tacoma Rail: \$90.8M (5.2%)
  - Fleet (\$15.0M), Family Need (\$12.1M), Self-Insurance (\$3.5M): \$30.6M (1.7%)
- Utility gross earnings taxes send \$134.3M/biennium (\$67.2M/yr) into the City General Fund, alongside ~\$70–75M/biennium in shared General Government IT/admin charges.

### 3. Tacoma Public Schools (2026–2027 Adopted Budget, Resolution No. 2183)
- **Total All-Funds:** \$901.09M/yr:
  - General Fund: \$614.74M expenditures (\$624.59M projected revenue; ~72% state, ~16% local levy, ~8% federal; ~85% salaries/benefits).
  - Capital Projects Fund: \$197.82M
  - Debt Service Fund: \$83.39M
  - Associated Student Body (ASB): \$5.14M
- Closed a \$10M shortfall via central office cuts/freezes to rebuild reserves toward ~2%, and joined a December 2026 lawsuit against Washington State over basic education underfunding.

### 4. Parks Tacoma / Metro Parks (2027 Annual Budget + 2026 Bond)
- **Operating & Enterprise (2027):** \$97.0M/yr (General Fund + Point Defiance Zoo & Aquarium, Northwest Trek, Meadow Park Golf, Point Defiance Marina).
- **Capital (2026 \$155M Bond):** Approved by 77% of voters in April 2026; paced over 6 years (~\$25.8M/yr average; legally restricted from funding operating costs).
- **UTGO Debt Service (2027):** \$20.1M/yr (\$12.85M principal + \$7.25M interest; tax rate held flat at \$0.45/\$1,000 AV).
- Shifted from biennial to annual budgeting after a 2025–2026 mid-cycle crunch that required a 21% expense cut, 91 FTE eliminations, and a \$10M LTGO line of credit.

---

## Repository Structure

- `data/top_line_fy2027.csv` — Normalized FY2027 all-in budget summary across all four entities.
- `data/city_general_fund_revenues_2027_2028.csv` — City of Tacoma General Fund revenue breakdown (2027–2028 biennial).

## Primary Sources

- [City of Tacoma Budget Portal](https://www.tacoma.gov/budget) (2027–2028 Adopted Biennial Budget, Nov 17, 2026)
- [Tacoma Public Utilities (MyTPU)](https://www.mytpu.org) (2027–2028 Biennial Budget)
- [Tacoma Public Schools](https://www.tacomaschools.org) (2026–2027 Adopted Budget, Resolution No. 2183)
- [Parks Tacoma](https://www.parkstacoma.gov) (2027 Annual Budget, 2026 \$155M Capital Bond, UTGO Debt Service)
