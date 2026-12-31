#!/usr/bin/env python3
"""Download official Tacoma public-sector budget source documents into raw/."""
import os
import re
import urllib.request
from pathlib import Path

RAW_DIR = Path(__file__).resolve().parent.parent / "raw"
RAW_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}

URLS = {
    # City of Tacoma
    "city_digital_budget_book_27_28.pdf": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQER7Kpf4P9bd9QnMRNrPtj5ZtG13X-z5k-8CpXCQYy4HaQL3Ko4FVDcRw6CskrWgcWCoQFmF97kOw1-re7tAuQyierVd4L9MrhVZWFi0grJyRZeV8g1by4vRGLEyC01u3cRqWqN8IIGCCojjYky3Y_u28HJmryXi80wQjk_CD_8GVzdSROT_8gFmYSQExedkYV6JD89R6P_64_EcA==",
    "city_proposed_op_cap_27_28.pdf": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFmc5BEl-Mm7GAAh2NEYYmOkr-IrUNGV9-kPYkJj2BmHRbfrL1nB1FNy_VcfNxj1O12b0V8LZWWl6HzU5S2uukZc15IBprkWjh832CJEKh19oCN9Lff057dzcpYcm00TPcWCo0JT9mOVDAObiF6WPWwVxlqMzpGmjH4MeRK0EyM-9OMHt1hSxsE4KHafD10TYxGkjn6o5Ne_RTLCOS37mbQRia5hXoj_Y_urUJqbWVqr7l_LTbs9JVHANW-yqdLMK7vOW9hxN5i9gEZ-G5nfADOf7inchzlxSfl6Y3dL8kV4b4yFQU728i1LFPzC-04m0n_",
    "city_council_amendments_27_28.pdf": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFM4cMBKldwWTgqNsOx1rtFoTHfzctsVTv7XS1khrR5O30b_1oXHQaJkfJXMlhln5Nr7Icq6ExzXtAzSqfEs4Y3ZwrbwxNgT0qK2_dNwMb5htIpcmVE8lJ0ZLM4BN77vCcR5Xi5y5R774Pm6DQjoW10u_QgJsVShp5nrX8trTkJO6tqDdDL-X4P6a8azWN91iRiubpAo6PjsUsX0dPjHdDlbzmiPdfQX7kcVtrDEFu5JpuVd0yPPWX791UmShgqdG9-GGW5qNI=",
    # TPU
    "tpu_proposed_27_28.pdf": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGIMEqM86JTJgW9B0Em5bojcOks_XI_7BJdQq5t00Ffa_8b_ky4N0V6tBQVLInkVxnLDMBVXMsEojUYW_VB63QqeuVPYxBO8hz03U8b2sos6MPFbV3xWmYBt9KfBF0jLsZnC77Su8OCm6C8DBzaEamDLcLHD_W5Ig3bAdSabs0aHRuJEwk=",
    "tpu_power_27_28.pdf": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEYiTychuOOGAe2KuudCfNy7gyW5onqa7uhG96lhAjoCLMS28guDZ2VN58W7o_UQLACEsAKxyo1Cc5d5QIzjpIioN__3Pbd2fCUz4XohbH6wnNnj6N6BLuk1adYpfILhjIHS4w97aQvTMgqyfZDlotbRmN_XyhNIPKO574=",
    "tpu_water_27_28.pdf": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHp72vOymG4rBxEI9EDC7cha1vP_4RfWHcTTNwWrvETQ3GTOB_jJzIpsNJ18SJTh-A2Sx2hwDTVRIwZLSs0TaVmSVqapn309p_N9ZoP-Q9R_MUHtYytKJP4viwzhTdwlugEVx6YTFr_pxL4flyGGByNegxeeUEiWw68wzo=",
    # Tacoma Public Schools
    "tps_res2183_26_27.pdf": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFu7s2Pd90KgGWT627aLr9b6kHqCKE9Up0qKvrGleQhzgJtRJD1JpbIVIxVRGRUvNr65NPnJ6T89cT0WWFFghVMLhfdBbj3Vd1QZLbzBDXVmNtxu8rY-HaRo_FCNsbz8kc-4wLiOA8AryvYujH7JGjRcnvw7pio2tBxpRwuxgR81VhKiQinfM5ATobJ0zEtkZw0Dd0kFywnMSDaT-vt-bUVh7UIBg==",
    # Parks Tacoma
    "parks_2027_prelim_by_fund.pdf": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEQww0wX742vfH8R68wx6x7nqjSLb542ji5rR4h2yg_xvvnt3CT7_GrO4evZFrBqW3wMH1iCi0m-p-Zo_y_fvS5hGyRtAt-F4Qwuyn-d_cRCUqEH0ltNBjClLcGUWAVV4gyL9B5IK9ga8vj7gt07XgsL1j_s38OjwfqMSOKixLDpXkcENq9QUZrinhuvxBiSdfiMkkIKA9BuPhSz0t8FZY6",
    "parks_2027_hearing1.pdf": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGvjk-cUkUj5Vrb4gfkNnNF2du8pb7AWA2UCH7SDwma6zpxTM7Q_tbRde0nNe-hvc76UMnyzMhC3lODbs2kt6JWnY4kGOGFqLyvDA8f81eLlhXgkew8vKYRVoANFgt9dd9wVwVzsIkJ1uFCRKogfRGvnXjS6uxVz74BAMns0mpzqRKw8OdXR_LHOVvqbAw_J5m5CKIA0eGhy5ld77BZ4tzTfAdrGCb7odIsdvGWnvnbYDhBlWPiIWvjNno4JhOtycKo",
    "parks_2027_debt_service.pdf": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQH--qlP9HEsPeWV9RERzAqS_HsZSWrP-WImpO7ZlG6J87_ZxgVq1vWrs2K6_kjYvPLrKmtXWikeEJ6oTJ13ACGAKq8YTXlQlmTotjblNJYW0ntydCQjc1m6iPcRF86vOgYyvx45wGSMEO-ia_2dnKsLvTJEgbGFF0pu0mIWSd2nwJjYhA6CIDQi0okSve2K-Q-zkvreemNlyOscJ7sN5vwtgyLBiylWzmsN22v5u0M7alSJXjfHJ3RoXlCHWSupiQxd",
}

def download(name, url):
    out = RAW_DIR / name
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=30) as resp:
            final_url = resp.geturl()
            ctype = resp.headers.get("Content-Type", "")
            data = resp.read()
            # If HTML instead of PDF, save with .html suffix
            if "html" in ctype.lower() and name.endswith(".pdf"):
                out = RAW_DIR / (name[:-4] + ".html")
            out.write_bytes(data)
            print(f"OK   {out.name:40s} {len(data):10,d} bytes  [{ctype.split(';')[0]}]  -> {final_url[:90]}")
    except Exception as e:
        print(f"FAIL {name:40s} {e}")

if __name__ == "__main__":
    for name, url in URLS.items():
        download(name, url)
    # Also fetch OSPI SAFS Data Files HTML to find 2026-27 F-195 link
    download("ospi_safs_index.html", "https://www.ospi.k12.wa.us/services-operations/school-apportionment-financial-services/safs-data-files")
    download("tacoma_budget_portal.html", "https://www.tacoma.gov/budget")
