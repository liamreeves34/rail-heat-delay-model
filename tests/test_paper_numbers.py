"""Every number, figure and table of the paper, checked at the precision the paper prints it.

Paper: "Where the Rules Apply: The Cost of Heat Slow Orders on U.S. Freight Rail".
128 tests: one per paper item (123 items), plus five supporting values the paper does not print
(X4, X5, X6, X8, X9). Each test name starts with the item's inventory id, and the docstring gives
the paper location. Run from the repository root, after notebooks 01-04 have run:

    pytest tests/ -v

Where the numbers come from, in order of preference:

1. The tables the notebooks write to outputs/ (CSVs, figures). Where a number is only printed,
   the test recomputes it from those tables with the notebook's own arithmetic (the notebook
   cell is named in the comment).
2. Otherwise (the number needs the raw daily temperatures or the raw Form 54 / Form 71 files),
   the test reads the printed output of the executed notebook. The executed copies are looked
   for in outputs/executed/ first, then in notebooks/ (after `jupyter nbconvert --execute
   --inplace`). These tests say "printed output" in their comment.

Only the §IV-B check reads a raw file: the small BTS Table 4-17 spreadsheet
(raw_files.bts_table_4_17), whose yearly values it averages. No other test reads raw data. The expected values are the ones printed in the paper (for example
Fig. 1's "others" count 176,753 and Table I's CSX total 24,961,341).
"""
from __future__ import annotations

import json
import re
import struct
import sys
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from raildelay import load_config  # noqa: E402

CFG = load_config(ROOT)
OUT = CFG["paths"]["outputs_dir"]
FIG = CFG["paths"]["figures_dir"]
RULES = ["UP", "CSX", "BNSF", "BNSF_upper"]
NOT_CONUS = ("02", "15", "11")        # Alaska, Hawaii, District of Columbia (not in nClimGrid-Daily)


# ---- helpers ---------------------------------------------------------------------------------

def rounded(value: float, decimals: int) -> Decimal:
    """value rounded half-up to `decimals` places (the way a printed number is read)."""
    q = Decimal(1).scaleb(-decimals)
    return Decimal(repr(float(value))).quantize(q, rounding=ROUND_HALF_UP)


def assert_printed(value: float, printed: str, what: str = "") -> None:
    """Assert that `value` prints as `printed` (e.g. "24,961,341", "16.6", "0.709") at the
    number of decimals `printed` shows. Scale the value first (millions, percent) as needed."""
    s = printed.replace(",", "").replace("−", "-").strip()
    decimals = len(s.split(".")[1]) if "." in s else 0
    got = rounded(value, decimals)
    assert got == Decimal(s), f"{what}: {value!r} prints as {got}, paper prints {printed}"


def csv(name: str, **kw) -> pd.DataFrame:
    p = OUT / name
    assert p.is_file(), f"{p.relative_to(ROOT)} missing: run notebooks 01-04 first"
    return pd.read_csv(p, **kw)


@lru_cache(maxsize=None)
def printed_text(nb_key: str) -> str:
    """All printed (stdout) output of an executed notebook, e.g. nb_key "04"."""
    for folder in (OUT / "executed", ROOT / "notebooks"):
        for p in sorted(folder.glob(f"{nb_key}_*.ipynb")):
            nb = json.loads(p.read_text(encoding="utf-8"))
            chunks = []
            for c in nb["cells"]:
                for o in c.get("outputs", []):
                    assert o.get("output_type") != "error", f"{p.name} has an error output: {o.get('ename')}"
                    if o.get("output_type") == "stream" and o.get("name") == "stdout":
                        chunks.append("".join(o["text"]))
                    elif "data" in o and "text/plain" in o["data"]:
                        chunks.append("".join(o["data"]["text/plain"]))

            if chunks:
                return "\n".join(chunks)

    raise AssertionError(f"no executed copy of notebook {nb_key} with outputs in outputs/executed/ or notebooks/")


def grab(nb_key: str, pattern: str, group: int | str = 1) -> str:
    m = re.search(pattern, printed_text(nb_key))
    assert m, f"notebook {nb_key}: printed output has no match for {pattern!r}"
    return m.group(group)


def num(s: str) -> float:
    return float(s.replace(",", "").replace("−", "-"))


# ---- tables the notebooks write, loaded once ---------------------------------------------------

@lru_cache(maxsize=None)
def proxy() -> pd.DataFrame:
    """County exposure layer (notebook 02); FIPS already remapped in 02."""
    return csv("county_traffic_proxy.csv", dtype={"FIPS Code": str}).set_index("FIPS Code")


@lru_cache(maxsize=None)
def dm() -> pd.DataFrame:
    """Per-county annual delay-minutes, central H_d/H_o, one column per rule (04 cell 6)."""
    return csv("L1_county_delay_minutes.csv", dtype={"fips": str}).set_index("fips")


@lru_cache(maxsize=None)
def core() -> pd.DataFrame:
    """The analysis universe of 04 cell 3: the delay table's counties, with N_c, L_c, S_o from the proxy."""
    p = proxy().loc[dm().index]
    return pd.DataFrame({"N_c": p["mean_freight_day"], "L_c": p["rail_miles_main"], "S_o": p["median_timetable_speed"]})


@lru_cache(maxsize=None)
def summary() -> pd.DataFrame:
    return csv("L1_regime_summary.csv", index_col=0)


@lru_cache(maxsize=None)
def decomposition() -> pd.DataFrame:
    return csv("L1_regime_decomposition.csv", index_col=0)


@lru_cache(maxsize=None)
def rho() -> pd.DataFrame:
    """Table I Spearman rho, all analysed counties (04 cell 6: dm.corr(method="spearman"))."""
    return dm()[RULES].corr(method="spearman")


@lru_cache(maxsize=None)
def fig1_frame() -> pd.DataFrame:
    """The rows Fig. 1 plots: notebook 01 writes its Fig. 1 frame (after the temperature cleaning
    and the trespasser exclusion) as Incident-Data-Processed.csv; Fig. 1 keeps valid temperatures."""
    inc = csv("Incident-Data-Processed.csv", usecols=["Primary Accident Cause Code", "Temperature", "Year"],
              dtype={"Primary Accident Cause Code": str})
    return inc


@lru_cache(maxsize=None)
def fig1_stats() -> dict:
    """01 cell 28: T109 vs all other causes, Mann-Whitney U and r = 2U/(n1 n2) - 1."""
    f = fig1_frame()
    f = f[f["Temperature"].notna()]

    is_t109 = f["Primary Accident Cause Code"].isin(CFG["incidents"]["heat_cause_codes"])
    grp, other = f.loc[is_t109, "Temperature"], f.loc[~is_t109, "Temperature"]

    u, p = stats.mannwhitneyu(grp, other, alternative="two-sided")
    return dict(n_t109=len(grp), n_other=len(other), med_t109=grp.median(), med_other=other.median(),
                r=2 * u / (len(grp) * len(other)) - 1, p=p, share=len(grp) / (len(grp) + len(other)))


def dollars_per_hour() -> tuple[float, float]:
    """04 cell 6d: Lovett et al. $/train-hour, dollar_year -> report_year with the GDP deflator."""
    c = CFG["cost"]
    k = c["gdp_deflator"][c["report_year"]] / c["gdp_deflator"][c["dollar_year"]]
    return c["per_train_hour_low"] * k, c["per_train_hour_high"] * k


def annual_dollars(rule: str) -> tuple[float, float]:
    """04 cell 6d: central delay-hours x low and high $/train-hour."""
    h = summary().loc[rule, "annual_DM_c_central"] / 60.0
    lo, hi = dollars_per_hour()
    return h * lo, h * hi


@lru_cache(maxsize=None)
def owner() -> dict:
    """04 cell 6g, recomputed: shares from data/derived/county_owner_route_miles.csv, DM from the delay table."""
    own = pd.read_csv(CFG["derived_files"]["owner_route_miles"], dtype={"FIPS Code": str})
    remap = {str(k): str(v) for k, v in CFG["fips_remap"].items()}
    own["fips"] = own["FIPS Code"].str.zfill(5).replace(remap)

    cc = core()
    share = (own.pivot_table(index="fips", columns="owner", values="share", aggfunc="sum", fill_value=0.0)
                .reindex(cc.index, fill_value=0.0))
    rules = {o: dict(r) for o, r in CFG["owner_rules"].items()}
    D = dm()
    tm = cc["N_c"] * cc["L_c"]
    cov = share[list(rules)].sum(axis=1)

    def total(bound):
        return sum(share[o] * D[r[bound]] for o, r in rules.items()).sum()

    lo, hi = total("low"), total("high")
    one = {k: (cov * D[k]).sum() for k in RULES}
    terr = pd.DataFrame({o: {k: (share[o] * D[k]).sum() for k in RULES} for o in rules}).T
    others = share.drop(columns=list(rules)).mul(cc["L_c"], axis=0).sum().sort_values(ascending=False)
    own_tot = own.groupby("fips")["miles"].sum().reindex(cc.index)

    return dict(lo=lo, hi=hi, one=one, terr=terr, others=others, share=share,
                cov_rm=(cov * cc["L_c"]).sum() / cc["L_c"].sum(), cov_tm=(cov * tm).sum() / tm.sum(),
                miles_gap=((own_tot - cc["L_c"]).abs() / cc["L_c"]).max())


def cell5(rule: str) -> tuple[int, int]:
    """04 cell 5 printed output: in-force and non-binding county-days for a rule."""
    m = re.search(rf"^{rule}\s+in-force cty-days\s+([\d,]+) \| non-binding\s+([\d,]+)", printed_text("04"), re.M)
    assert m, f"cell 5 line for {rule} not found"
    return int(num(m.group(1))), int(num(m.group(2)))


def table_row(nb_key: str, header_pat: str, row_label: str) -> list:
    """A row of a printed pandas table: its numbers as text, in column order, found after the line matching header_pat."""
    lines = printed_text(nb_key).splitlines()
    i = next(i for i, l in enumerate(lines) if re.search(header_pat, l))
    for l in lines[i:]:
        if l.startswith(row_label):
            vals = re.findall(r"-?[\d,]+\.\d+|-?\d[\d,]*", l[len(row_label):])
            return vals
    raise AssertionError(f"row {row_label!r} not found after {header_pat!r}")


def row_6h(name: str) -> dict:
    """04 cell 6h printed table, one base-speed convention row (values printed to 2 dp)."""
    cols = ["tm_S_o", "CSX", "BNSF_lo", "BNSF_up", "UP", "CSX/UP", "BNSF$lo", "BNSF$hi", "own_lo", "own_hi"]
    vals = table_row("04", r"train-mile-weighted S_o", name)
    return dict(zip(cols, (num(v) for v in vals)))


def row_6j(speed: str) -> dict:
    """04 cell 6j printed table (values printed to 3 dp)."""
    cols = ["UP", "CSX", "BNSF", "BNSF_upper", "CSX/UP", "BNSF_upper/CSX", "nonbinding"]
    vals = table_row("04", r"UP \(M\)\s+CSX \(M\)", speed)
    return dict(zip(cols, (num(v) for v in vals)))


# =============================================================================================
# Abstract, Introduction, Conclusion
# =============================================================================================

def test_A1_counties_in_exposure_layer():
    """Abstract, Table I caption, §IV-C, §V-B: 2,573 counties."""
    assert len(dm()) == 2573


def test_A2_county_days_2016_2025():
    """Abstract, §V-B: 11.3 million county-days of maximum temperature, 2016-2025 (printed output, 04 cell 1)."""
    v = num(grab("04", r"county-days in the complete years: ([\d,]+)"))
    assert_printed(v / 1e6, "11.3", "county-days, millions")


def test_A3_buckling_share():
    """Abstract, §V-A: buckling incidents are 1.3% of FRA incidents since 1975 (Fig. 1 frame)."""
    assert_printed(fig1_stats()["share"] * 100, "1.3", "T109 share, %")


def test_A4_csx_up_fold_range():
    """Abstract, §VI: CSX's and UP's rules differ 6- to 85-fold. 85: 04 cell 6b (median base speed);
    6: 04 cell 6j at a uniform 79 mph (printed output)."""
    d = decomposition()["DM_total"]
    assert_printed(d["CSX"] / d["UP"], "85", "CSX/UP, median base speed")
    assert_printed(row_6j("79.0")["CSX/UP"], "6", "CSX/UP at 79 mph")


def test_A5_train_mile_share_with_rule():
    """Abstract, §V-C: the track BNSF, CSX and UP govern carries 61% of freight train-miles (04 cell 6g)."""
    assert_printed(owner()["cov_tm"] * 100, "61", "covered train-miles, %")
    assert_printed(owner()["cov_tm"] * 100, "61.1", "covered train-miles, % (04 cell 6g)")


def test_A6_owner_assigned_delay():
    """Abstract, §V-C: 3.5 to 4.5 million delay-minutes a year (04 cell 6g)."""
    assert_printed(owner()["lo"] / 1e6, "3.5", "owner-assigned low, M")
    assert_printed(owner()["hi"] / 1e6, "4.5", "owner-assigned high, M")


def test_A7_owner_assigned_cost():
    """Abstract, §V-C: $65 to $244 million (04 cell 6g: low delay x low cost, high delay x high cost)."""
    lo_c, hi_c = dollars_per_hour()
    assert_printed(owner()["lo"] / 60 * lo_c / 1e6, "65", "owner-assigned $M low")
    assert_printed(owner()["hi"] / 60 * hi_c / 1e6, "244", "owner-assigned $M high")


def test_A8_single_rule_misstatement():
    """Abstract: using CSX's or UP's rule for all of that track misstates the cost 3- to 17-fold (04 cell 6g)."""
    o = owner()
    assert_printed(o["one"]["CSX"] / o["hi"], "3", "CSX overstatement, low end")
    assert_printed(o["hi"] / o["one"]["UP"], "17", "UP understatement, high end")


def test_K1_fifty_years_of_records():
    """§I: "50 years of FRA incident reports"; §VII: "five decades of federal incident reports" (incident span
    1975-2026, to the nearest ten years)."""
    y = fig1_frame()["Year"]
    assert round((y.max() - y.min()) / 10) * 10 == 50


def test_K2_unpriced_train_miles():
    """§VII: the remaining 39% of freight train-miles (100% - 61%, 04 cell 6g)."""
    assert_printed((1 - owner()["cov_tm"]) * 100, "39", "unpriced train-miles, %")


# =============================================================================================
# §III Data
# =============================================================================================

def test_D1_form54_full_forms():
    """§III: 224,514 Form 54 forms (printed output, 01 cell 4)."""
    assert grab("01", r"full Form 54 file:\s+([\d,]+) forms") == "224,514"


def test_D2_unique_accidents():
    """§III: 182,197 unique accidents (printed output, 01 cell 4)."""
    assert grab("01", r"unique-accident file: ([\d,]+) accidents") == "182,197"


def test_D3_incident_span():
    """§III: incidents spanning 1975 to 2026 (01 cell 31; the processed incident file)."""
    y = fig1_frame()["Year"]
    assert (int(y.min()), int(y.max())) == (1975, 2026)
    assert grab("01", r"Study window: (\d{4}.\d{4})") == "1975–2026"


def test_D4_open_crossings():
    """§III: FRA Form 6180.71, 237,690 open (highway) crossings (printed output, 02 cell 7)."""
    assert grab("02", r"Universe: ([\d,]+) open Highway-purpose crossings") == "237,690"


def test_D5_narn_main_route_miles():
    """§III: NARN main-network route-miles, 132,151 miles (03 rebuild; also 02 and 01)."""
    reb = csv("county_owner_route_miles_rebuild.csv", dtype={"FIPS Code": str})
    assert_printed(reb["miles"].sum(), "132,151", "NARN main miles (03)")
    assert_printed(proxy()["rail_miles_main"].sum(), "132,151", "NARN main miles (02)")
    assert grab("01", r"main-network route-miles total ([\d,]+)") == "132,151"


def test_D6_narn_main_network_counties():
    """§III: "132,151 miles across 2,640 counties" (inventory M1: the paper's 2,670 is the active-trackage
    count; the author corrects the text to the main-network count, 2,640)."""
    reb = csv("county_owner_route_miles_rebuild.csv", dtype={"FIPS Code": str})
    assert reb["FIPS Code"].nunique() == 2640
    assert int(proxy()["rail_miles_main"].notna().sum()) == 2640


def test_D7_temperature_counties():
    """§III, §V-B: nClimGrid-Daily, 3,107 counties (printed output, 04 cell 1)."""
    assert grab("04", r"counties: (\d+)\s+county-days") == "3107"


def test_D8_annualization_window():
    """§III: annualized quantities use 2016-2025, ten complete years (printed output, 04 cell 1)."""
    m = re.search(r"n_years=(\d+)\): \[([\d, ]+)\]", printed_text("04"))
    assert m and m.group(1) == "10"
    assert [int(y) for y in m.group(2).split(",")] == list(range(2016, 2026))


def test_D9_ncei_state_numbers_remapped_to_fips():
    """§III: NCEI state numbers remapped to FIPS through NOAA's crosswalk (data/derived crosswalk;
    04 cell 1 asserts every state maps and every county code is 5-digit FIPS)."""
    xw = pd.read_csv(CFG["paths"]["derived_dir"] / "us-state-codes_ncei-to-fips.csv", dtype=str)
    assert {"NCEI_code", "FIPS_code"} <= set(xw.columns)
    assert xw["NCEI_code"].is_unique and xw["FIPS_code"].is_unique
    assert len(xw) >= 48                                   # the contiguous states (plus DC/AK where listed)
    assert grab("04", r"counties: (\d+)") == "3107"         # the remapped layer has its 3,107 counties


# =============================================================================================
# §IV Methods
# =============================================================================================

def _cause_line():
    return re.search(r"(\d+) codes not in Appendix C = (\d+) legacy \+ (\d+) trespasser \| trespasser forms: (\d+)",
                     printed_text("01"))


def test_P1_codes_missing_from_appendix_c():
    """§IV-A: eleven codes were not present in Appendix C (printed output, 01 cell 10)."""
    assert _cause_line().group(1) == "11"


def test_P2_legacy_codes_kept():
    """§IV-A: seven legacy codes, identified by their code-family prefix (01 cell 10; config.yaml)."""
    assert _cause_line().group(2) == "7" and len(CFG["incidents"]["legacy_codes"]) == 7


def test_P3_trespasser_codes_excluded():
    """§IV-A: four out-of-scope trespasser codes excluded (01 cell 10; config.yaml)."""
    assert _cause_line().group(3) == "4" and len(CFG["incidents"]["trespasser_codes"]) == 4
    f = fig1_frame()
    assert not f["Primary Accident Cause Code"].isin(CFG["incidents"]["trespasser_codes"]).any()


def test_P4_trespasser_records_removed():
    """§IV-A: removal of 42 records (full file, printed output, 01 cells 10 and 13)."""
    assert _cause_line().group(4) == "42"
    assert re.search(r"dropped 42 of [\d,]+ rows: trespasser cause codes", printed_text("01"))


def test_P5_fips_codes_remapped():
    """§IV-A: four FIPS codes were remapped to modern FIPS codes (printed output, 01 cell 21)."""
    old = grab("01", r"remapped [\d,]+ records: (\{[^}]*\})")
    assert len(re.findall(r"'(\d{5})'", old)) == 4


def test_P6_spearman_train_miles_vs_route_miles():
    """§IV-B: train-mile figures vs route-miles alone, rho = 0.637 (02 cell 17, from the proxy table)."""
    p = proxy()
    have = p["mean_trains_day"].notna() & p["rail_miles_main"].notna() & p["daily_train_miles_freight"].notna()
    r = stats.spearmanr(p.loc[have, "daily_train_miles_freight"], p.loc[have, "rail_miles_main"])[0]

    assert_printed(r, "0.637", "rho (from the 4-dp table)")
    assert grab("02", r"vs route-miles alone: ([\d.]+)") == "0.637"


def test_P7_rho_squared():
    """§IV-B: route-miles alone explain about 40% of the variation (rho^2 ~ 0.41)."""
    r = num(grab("02", r"vs route-miles alone: ([\d.]+)"))

    p = proxy()
    have = p["mean_trains_day"].notna() & p["rail_miles_main"].notna() & p["daily_train_miles_freight"].notna()
    r_full = stats.spearmanr(p.loc[have, "daily_train_miles_freight"], p.loc[have, "rail_miles_main"])[0]

    assert_printed(r_full ** 2, "0.41", "rho^2")
    assert round(r ** 2 * 10) * 10 == 40


def test_P8_base_speed_is_county_median():
    """§IV-B: base speed per county S_o = median crossing timetable speed (02 cell 15; config; 04 cell 3)."""
    assert CFG["base_speed"]["convention"] == "median"
    assert "median_timetable_speed" in proxy().columns
    assert "base speed convention: median" in printed_text("04")


def test_P9_counties_with_low_base_speed():
    """§IV-C: 603 of 2,573 counties have S_o <= 20 (04 cell 3)."""
    assert int((core()["S_o"] <= 20).sum()) == 603 and len(core()) == 2573


def test_P10_speed_floor():
    """§IV-C: the floor F is set to 10 mph (config.yaml delay.F_floor; 04 cell 0)."""
    assert CFG["delay"]["F_floor"] == 10.0
    assert re.search(r"config ok: .* F = 10\.0", printed_text("04"))


def test_P11_complete_years():
    """§IV-C Eq. (6): n_yr = 10 complete years (printed output, 04 cell 1)."""
    assert grab("04", r"n_years=(\d+)") == "10"


def test_P12_restricted_hours_fraction():
    """§IV-C, Table I: H_d/H_o = 6/24 central, 4/24 and 8/24 sweep (config.yaml; Table I columns scale exactly)."""
    d = CFG["delay"]
    assert (d["H_o"], d["H_d"]["low"], d["H_d"]["central"], d["H_d"]["high"]) == (24, 4, 6, 8)

    s = summary()
    assert np.allclose(s["annual_DM_c_low"] / s["annual_DM_c_central"], 4 / 6, rtol=1e-12)
    assert np.allclose(s["annual_DM_c_high"] / s["annual_DM_c_central"], 8 / 6, rtol=1e-12)


def test_P13_rule_schedules():
    """§IV-C: UP [(100, cap 40)], CSX [(85, red 20)], BNSF lower [(85, cap 50), (115, cap 40)],
    upper [(85, cap 40)] (config.yaml rules; printed by 04 cell 4)."""
    r = CFG["rules"]
    got = {k: (r[k]["kind"], [list(map(float, t)) for t in r[k]["tiers"]]) for k in RULES}
    assert got == {"UP": ("cap", [[100, 40]]), "CSX": ("red", [[85, 20]]),
                   "BNSF": ("cap", [[85, 50], [115, 40]]), "BNSF_upper": ("cap", [[85, 40]])}

    txt = printed_text("04")
    for line in ("k=cap  tiers=((100.0, 40.0),)", "k=red  tiers=((85.0, 20.0),)",
                 "k=cap  tiers=((85.0, 50.0), (115.0, 40.0))", "k=cap  tiers=((85.0, 40.0),)"):
        assert line in txt


def test_P14_equations_1_to_6():
    """§IV-C Eqs. (1)-(6): the literal (scalar) equations equal the production path for every county (04 cell 5b)."""
    txt = printed_text("04")
    for k in RULES:
        assert re.search(rf"{k}\s*: literal DM_c == production DM_c for all 2573 counties", txt), k
    assert "EQUIVALENCE PROVEN" in txt


def test_P15_owner_share_allocation():
    """§IV-C: route-miles divided by the first-listed owning railroad (03 rebuild equals the committed
    table; shares sum to 1; owner miles equal L_c in every analysed county, 04 cell 6g)."""
    reb = csv("county_owner_route_miles_rebuild.csv", dtype={"FIPS Code": str})
    com = pd.read_csv(CFG["derived_files"]["owner_route_miles"], dtype={"FIPS Code": str})
    key = ["FIPS Code", "owner"]
    j = reb.merge(com, on=key, how="outer", suffixes=("_r", "_c"), indicator=True)

    assert (j["_merge"] == "both").all()
    assert np.allclose(j["miles_r"], j["miles_c"], rtol=0, atol=1e-9)
    assert np.allclose(j["share_r"], j["share_c"], rtol=0, atol=1e-12)

    assert (reb.groupby("FIPS Code")["share"].sum() - 1).abs().max() < 1e-9
    assert owner()["miles_gap"] < 1e-3


# =============================================================================================
# §V-A and Fig. 1
# =============================================================================================

def test_R1_t109_median_temperature():
    """§V-A: T109 incidents occur at a median scene temperature of 88°F."""
    assert_printed(fig1_stats()["med_t109"], "88", "T109 median, °F")


def test_R2_other_causes_median_temperature():
    """§V-A: all other causes have a median of 58°F."""
    assert_printed(fig1_stats()["med_other"], "58", "others median, °F")


def test_R3_rank_biserial():
    """§V-A, Fig. 1 title: rank-biserial effect size 0.709 (unrounded 0.7085109 after the trespasser exclusion)."""
    assert_printed(fig1_stats()["r"], "0.709", "rank-biserial r")


def test_R4_t109_count():
    """§V-A, Fig. 1 legend and caption: 2,242 T109 incidents."""
    assert fig1_stats()["n_t109"] == 2242


def test_R5_other_causes_count():
    """§V-A, Fig. 1 legend and caption: all other incidents, 176,753 (approved trespasser exclusion; was 176,786)."""
    assert fig1_stats()["n_other"] == 176753


def test_R6_mann_whitney_p():
    """Fig. 1 title: p < 0.001 (two-sided Mann-Whitney U)."""
    assert fig1_stats()["p"] < 0.001


def test_R7_fig1_frame():
    """Fig. 1 caption: FRA Form 54 unique accidents with valid temperatures, 1975-2026 (01 cells 24 and 29)."""
    f = fig1_frame()
    t = f["Temperature"].dropna()
    lo, hi = CFG["incidents"]["temperature_plausible_F"]
    assert t.between(lo, hi).all()

    s = fig1_stats()
    assert s["n_t109"] + s["n_other"] == len(t) == 178995

    assert int(f.loc[f["Temperature"].notna(), "Year"].min()) == 1975
    assert int(f.loc[f["Temperature"].notna(), "Year"].max()) == 2026


def _png_size(p: Path) -> tuple[int, int]:
    with open(p, "rb") as f:
        head = f.read(24)
    assert head[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">II", head[16:24])


def _eps_bbox(p: Path) -> list[float]:
    """The EPS HiResBoundingBox, in points (the integer %%BoundingBox is rounded outward)."""
    head = p.read_bytes()[:4000].decode("latin-1")
    m = re.search(r"%%HiResBoundingBox:\s*([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)", head)
    assert m, f"{p.name}: no BoundingBox"
    return [float(v) for v in m.groups()]


def test_F1_fig1_export():
    """Fig. 1: single-panel figure written by 01 cell 28 (243.84 x 192 pt, as the paper's file), with the
    statistics the panel shows (printed output: n, medians, r)."""
    eps, png = FIG / "F2b-temperature-t109.eps", FIG / "F2b-temperature-t109.png"
    assert eps.is_file() and png.is_file()

    x0, y0, x1, y1 = _eps_bbox(eps)
    assert (round(x1 - x0, 2), round(y1 - y0, 2)) == (243.84, 192.0)
    assert _png_size(png) == (1016, 800)                   # 243.84 x 192 pt at 300 dpi

    line = grab("01", r"(Fig\. 1: T109 n=.*)")
    assert "T109 n=2,242 (median 88°F)" in line and "other n=176,753 (median 58°F)" in line
    assert_printed(num(re.search(r"r_rb = ([\d.]+)", line).group(1)), "0.709", "printed r_rb")


# =============================================================================================
# §V-B Heat exposure at county resolution
# =============================================================================================

def _exceedance_row(stat: str) -> dict:
    vals = table_row("04", r"ge85\s+ge95\s+ge100\s+ge115", stat)
    return dict(zip(["ge85", "ge95", "ge100", "ge115"], (num(v) for v in vals)))


def test_B1_heat_layer_span():
    """§V-B: the heat layer spans January 2016 through July 2026 (printed output, 04 cell 1: 127 monthly files)."""
    assert re.search(r"found \d+ files; 127 in window 2016.2026", printed_text("04"))
    yrs = [int(y) for y in grab("04", r"years present: \[([\d, ]+)\]").split(",")]
    assert yrs == list(range(2016, 2027))


def test_B2_mean_days_ge_85():
    """§V-B: exceedance days average 78.3 days a year at >= 85°F (printed output, 04 cell 2)."""
    assert_printed(_exceedance_row("mean")["ge85"], "78.3", "mean days >= 85°F")


def test_B3_mean_days_ge_100():
    """§V-B: 2.7 days at >= 100°F (printed output, 04 cell 2; printed 2.68)."""
    assert_printed(_exceedance_row("mean")["ge100"], "2.7", "mean days >= 100°F")


def test_B4_days_ge_115_effectively_zero():
    """§V-B: effectively zero at 115°F (printed output, 04 cell 2: mean 0.0)."""
    assert _exceedance_row("mean")["ge115"] < 0.05


def test_B5_max_county_ge_115():
    """§V-B: no county averaged more than 4.3 exceedance days a year above 115°F (printed output, 04 cell 2)."""
    assert_printed(_exceedance_row("max")["ge115"], "4.3", "max county days >= 115°F")


def test_B6_counties_with_crossing_traffic():
    """§V-B: crossing-derived traffic exists for 2,704 counties (after the shared FIPS remap incl. South Boston;
    was 2,725 / 2,707; the paper text is updated to 2,704)."""
    assert int(proxy()["n_crossings"].notna().sum()) == 2704
    assert grab("02", r"([\d,]+) counties carry crossing-traffic data") == "2,704"


def test_B7_non_contiguous_and_dc_dropped():
    """§V-B: 10 non-contiguous counties and Washington, D.C. dropped (not in nClimGrid-Daily)."""
    p = proxy()
    st = p.index[p["n_crossings"].notna()].str[:2]
    assert int(st.isin(["02", "15"]).sum()) == 10 and int((st == "11").sum()) == 1
    assert re.search(r"dropped 11 of [\d,]+ rows: not in the temperature layer", printed_text("04"))


def test_B8_zero_speed_counties_dropped():
    """§V-B: 30 counties with a median timetable speed of zero dropped (04 cell 3, from the proxy table)."""
    assert _chain()["zero_speed"] == 30
    assert re.search(r"EXCLUDED for S_o <= 0 .*: 30 counties", printed_text("04"))


def test_B9_zero_speed_route_miles():
    """§V-B: those 30 counties carry 1,395 route-miles."""
    assert_printed(_chain()["zero_speed_miles"], "1,395", "zero-speed route-miles")
    assert re.search(r"30 counties \| 1,395 route-miles", printed_text("04"))


def test_B10_counties_and_route_miles_kept():
    """§V-B, Table I caption: leaving 2,573 counties and 130,380 route-miles."""
    assert len(core()) == 2573
    assert_printed(core()["L_c"].sum(), "130,380", "route-miles")
    assert re.search(r"L1 analysis universe: 2573 counties \| 130,380 route-miles", printed_text("04"))


@lru_cache(maxsize=None)
def _chain() -> dict:
    """§V-B county chain from the proxy table, in 04 cell 3's order (the temperature layer is CONUS without
    DC, so 'not in the temperature layer' = AK/HI/DC; checked against the printed drops in test_X2)."""
    p = proxy()
    n = {"with_traffic": int(p["n_crossings"].notna().sum())}

    a = p[p["n_crossings"].notna()]
    a = a[~a.index.str[:2].isin(NOT_CONUS)]
    n["in_temperature_layer"] = len(a)

    a = a[a["rail_miles_main"].notna()]
    n["with_main_miles"] = len(a)

    a = a[(a["rail_miles_main"] > 0) & (a["mean_freight_day"] > 0)]
    n["with_freight"] = len(a)

    z = a[a["median_timetable_speed"] <= 0]
    n["zero_speed"], n["zero_speed_miles"] = len(z), z["rail_miles_main"].sum()

    a = a[a["median_timetable_speed"] > 0]
    n["kept"], n["kept_miles"], n["kept_index"] = len(a), a["rail_miles_main"].sum(), a.index
    return n


# =============================================================================================
# §V-C and Table I
# =============================================================================================

def _dm(rule, col="central"):
    return summary().loc[rule, f"annual_DM_c_{col}"]


def _with_delay(rule):
    return int(summary().loc[rule, "counties_with_delay"])


def test_T1_csx_annual_delay():
    """Table I, CSX central: 24,961,341 delay-minutes a year (after the shared FIPS remap; was 24,963,269)."""
    assert_printed(_dm("CSX"), "24,961,341", "CSX central")
    assert_printed(dm()["CSX"].sum(), "24,961,341", "CSX from the per-county table")


def test_T2_csx_sweep():
    """Table I, CSX sweep 16.6M-33.3M (16,640,894 to 33,281,788)."""
    assert_printed(_dm("CSX", "low") / 1e6, "16.6")
    assert_printed(_dm("CSX", "high") / 1e6, "33.3")
    assert_printed(_dm("CSX", "low"), "16,640,894")
    assert_printed(_dm("CSX", "high"), "33,281,788")


def test_T3_csx_counties_with_delay():
    """Table I, CSX: 2,144 counties with delay."""
    assert _with_delay("CSX") == 2144 and int((dm()["CSX"] > 0).sum()) == 2144


def test_T4_csx_no_delay():
    """Table I, CSX: no delay in 429 counties (17%)."""
    n = len(dm()) - _with_delay("CSX")
    assert n == 429
    assert_printed(n / len(dm()) * 100, "17")


def test_T5_csx_rho_vs_up():
    """Table I, CSX vs UP: rho = 0.196 (all counties, zero-delay counties tied)."""
    assert_printed(rho().loc["CSX", "UP"], "0.196")


def test_T6_bnsf_lower_annual_delay():
    """Table I, BNSF lower bound central: 1,879,116."""
    assert_printed(_dm("BNSF"), "1,879,116")


def test_T7_bnsf_lower_sweep():
    """Table I, BNSF lower bound sweep 1.25M-2.51M."""
    assert_printed(_dm("BNSF", "low") / 1e6, "1.25")
    assert_printed(_dm("BNSF", "high") / 1e6, "2.51")


def test_T8_bnsf_lower_counties_with_delay():
    """Table I, BNSF lower bound: 534 counties with delay."""
    assert _with_delay("BNSF") == 534


def test_T9_bnsf_lower_no_delay():
    """Table I, BNSF lower bound: no delay in 2,039 counties (79%)."""
    n = len(dm()) - _with_delay("BNSF")
    assert n == 2039
    assert_printed(n / len(dm()) * 100, "79")


def test_T10_bnsf_lower_rho():
    """Table I, BNSF lower bound: rho 0.100 vs CSX, 0.591 vs UP."""
    assert_printed(rho().loc["BNSF", "CSX"], "0.100")
    assert_printed(rho().loc["BNSF", "UP"], "0.591")


def test_T11_bnsf_upper_annual_delay():
    """Table I, BNSF upper bound central: 4,933,709."""
    assert_printed(_dm("BNSF_upper"), "4,933,709")


def test_T12_bnsf_upper_sweep():
    """Table I, BNSF upper bound sweep 3.29M-6.58M."""
    assert_printed(_dm("BNSF_upper", "low") / 1e6, "3.29")
    assert_printed(_dm("BNSF_upper", "high") / 1e6, "6.58")


def test_T13_bnsf_upper_counties_with_delay():
    """Table I, BNSF upper bound: 875 counties with delay."""
    assert _with_delay("BNSF_upper") == 875


def test_T14_bnsf_upper_no_delay():
    """Table I, BNSF upper bound: no delay in 1,698 counties (66%)."""
    n = len(dm()) - _with_delay("BNSF_upper")
    assert n == 1698
    assert_printed(n / len(dm()) * 100, "66")


def test_T15_bnsf_upper_rho():
    """Table I, BNSF upper bound: rho 0.194 vs CSX, 0.754 vs UP."""
    assert_printed(rho().loc["BNSF_upper", "CSX"], "0.194")
    assert_printed(rho().loc["BNSF_upper", "UP"], "0.754")


def test_T16_up_annual_delay():
    """Table I, UP central: 295,366."""
    assert_printed(_dm("UP"), "295,366")


def test_T17_up_sweep():
    """Table I, UP sweep 0.20M-0.39M."""
    assert_printed(_dm("UP", "low") / 1e6, "0.20")
    assert_printed(_dm("UP", "high") / 1e6, "0.39")


def test_T18_up_counties_with_delay():
    """Table I, UP: 532 counties with delay."""
    assert _with_delay("UP") == 532


def test_T19_up_no_delay():
    """Table I, UP: no delay in 2,041 counties (79%)."""
    n = len(dm()) - _with_delay("UP")
    assert n == 2041
    assert_printed(n / len(dm()) * 100, "79")


def test_T20_up_rho_vs_csx():
    """Table I, UP vs CSX: rho = 0.196."""
    assert_printed(rho().loc["UP", "CSX"], "0.196")


def test_C1_central_totals_in_text():
    """§V-C: CSX ~25.0 million, UP 0.30 million, BNSF 1.9 to 4.9 million a year."""
    assert_printed(_dm("CSX") / 1e6, "25.0")
    assert_printed(_dm("UP") / 1e6, "0.30")
    assert_printed(_dm("BNSF") / 1e6, "1.9")
    assert_printed(_dm("BNSF_upper") / 1e6, "4.9")


def test_C2_dollars_per_train_hour():
    """§V-C: $1,124-$3,249 per train-hour across train types (2024 dollars; 04 cell 6d)."""
    lo, hi = dollars_per_hour()
    assert_printed(lo, "1,124")
    assert_printed(hi, "3,249")


def test_C3_csx_dollars():
    """§V-C: $0.47-1.35 billion a year under CSX's rule."""
    lo, hi = annual_dollars("CSX")
    assert_printed(lo / 1e9, "0.47")
    assert_printed(hi / 1e9, "1.35")


def test_C4_bnsf_dollars():
    """§V-C: $35-267 million under BNSF's (lower bound x low cost, upper bound x high cost)."""
    assert_printed(annual_dollars("BNSF")[0] / 1e6, "35")
    assert_printed(annual_dollars("BNSF_upper")[1] / 1e6, "267")


def test_C5_up_dollars():
    """§V-C: $6-16 million under UP's (5.53 rounds to 6)."""
    lo, hi = annual_dollars("UP")
    assert_printed(lo / 1e6, "6")
    assert_printed(hi / 1e6, "16")


def test_C6_extremes_differ_85_fold():
    """§V-C: the extremes between these rules differ 85-fold (CSX/UP = 84.51)."""
    r = _dm("CSX") / _dm("UP")
    assert_printed(r, "85")
    assert_printed(r, "84.51", "unrounded baseline")


def test_C7_train_miles_under_order():
    """§V-C: CSX's 85°F trigger puts 17.5 times more freight train-miles under a slow order (04 cell 6b)."""
    d = decomposition()
    assert_printed(d.loc["CSX", "F_in_force"] / d.loc["UP", "F_in_force"], "17.5")


def test_C8_binding_share_ratio():
    """§V-C: the in-force train-miles bound by CSX's rule is 1.47x that of UP's (04 cell 6b)."""
    d = decomposition()
    assert_printed(d.loc["CSX", "B_binding"] / d.loc["UP", "B_binding"], "1.47")


def test_C9_csx_minutes_per_bound_train_mile():
    """§V-C: each train-mile bound by CSX's rule produces ~1.427 minutes of delay (04 cell 6b)."""
    assert_printed(decomposition().loc["CSX", "D_min_per_bind_tm"], "1.427")


def test_C10_up_minutes_per_bound_train_mile():
    """§V-C: UP's produces ~0.434 minutes (04 cell 6b)."""
    assert_printed(decomposition().loc["UP", "D_min_per_bind_tm"], "0.434")


def test_C11_remaining_ratio():
    """§V-C: which accounts for the rest of the difference (3.29x) (04 cell 6b)."""
    d = decomposition()
    assert_printed(d.loc["CSX", "D_min_per_bind_tm"] / d.loc["UP", "D_min_per_bind_tm"], "3.29")
    prod = np.prod([d.loc["CSX", c] / d.loc["UP", c] for c in ("F_in_force", "B_binding", "D_min_per_bind_tm")])
    assert np.isclose(prod, d.loc["CSX", "DM_total"] / d.loc["UP", "DM_total"], rtol=1e-9)


def test_C12_bnsf_bracket_factor():
    """§V-C: BNSF's bracket spans a factor of 2.6."""
    assert_printed(_dm("BNSF_upper") / _dm("BNSF"), "2.6")


def test_C13_bnsf_upper_a_fifth_of_csx():
    """§V-C: yet its upper bound is a fifth of CSX's total."""
    assert_printed(_dm("CSX") / _dm("BNSF_upper"), "5")


def test_C14_csx_vs_cap_rules_rho():
    """§V-C, §VI: CSX's county ranking correlates with the cap-based rules at only 0.10 to 0.20."""
    r = [rho().loc["CSX", k] for k in ("UP", "BNSF", "BNSF_upper")]
    assert_printed(min(r), "0.10")
    assert_printed(max(r), "0.20")


def test_C15_cap_rules_agree():
    """§V-C: the two cap-based rules agree at 0.59 to 0.75 (UP vs BNSF lower and upper)."""
    assert_printed(rho().loc["UP", "BNSF"], "0.59")
    assert_printed(rho().loc["UP", "BNSF_upper"], "0.75")


def test_C16_bnsf_within_bounds():
    """§V-C: BNSF agrees at 0.785 within its own bounds."""
    assert_printed(rho().loc["BNSF", "BNSF_upper"], "0.785")


def test_C17_median_base_speed():
    """§V-C: the median county base speed is 30 mph."""
    assert_printed(core()["S_o"].median(), "30")


def test_C18_counties_below_50_mph():
    """§V-C: 74% of counties have base speeds below 50 mph."""
    assert_printed((core()["S_o"] < 50).mean() * 100, "74")


def test_C19_bnsf_lower_active_days_non_binding():
    """§V-C: under BNSF's lower bound, 76% of days when a rule is active do not reduce speed (printed output, 04 cell 5)."""
    inf, nb = cell5("BNSF")
    assert_printed(nb / inf * 100, "76")


def test_C20_csx_vs_bnsf_upper_five_fold():
    """§V-C: the five-fold gap between BNSF's upper bound and CSX."""
    assert_printed(_dm("CSX") / _dm("BNSF_upper"), "5")


def test_C21_csx_binds_84_percent():
    """§V-C: on days where rules are in force, CSX's binds on 84% (printed output, 04 cell 5)."""
    inf, nb = cell5("CSX")
    assert_printed((1 - nb / inf) * 100, "84")


def test_C22_bnsf_upper_binds_38_percent():
    """§V-C: BNSF's upper bound binds on only 38% (printed output, 04 cell 5)."""
    inf, nb = cell5("BNSF_upper")
    assert_printed((1 - nb / inf) * 100, "38")


def test_C23_train_miles_at_or_below_60_mph():
    """§V-C: 85% of freight train-miles run at or below 60 mph (04 cell 6f)."""
    c = core()
    tm = c["N_c"] * c["L_c"]
    assert_printed(tm[c["S_o"] <= 60].sum() / tm.sum() * 100, "85")


def test_C24_route_miles_covered():
    """§V-C: the three published rules cover 50% of main-network route-miles (04 cell 6g; 49.6%)."""
    assert_printed(owner()["cov_rm"] * 100, "50")
    assert_printed(owner()["cov_rm"] * 100, "49.6", "covered route-miles, % (04 cell 6g)")


def test_C25_largest_remaining_owner():
    """§V-C: the largest remaining owner, Norfolk Southern, has no published rule (04 cell 6g)."""
    assert owner()["others"].index[0] == "NS"
    assert "NS" not in CFG["owner_rules"]


def test_C26_csx_on_all_covered_track():
    """§V-C: applying CSX's rule to all of it would overstate this 3.1 to 4.0-fold (04 cell 6g)."""
    o = owner()
    assert_printed(o["one"]["CSX"] / o["hi"], "3.1")
    assert_printed(o["one"]["CSX"] / o["lo"], "4.0")


def test_C27_up_on_all_covered_track():
    """§V-C: applying UP's would understate it 13 to 17-fold (04 cell 6g; 13.2 to 17.1)."""
    o = owner()
    assert_printed(o["lo"] / o["one"]["UP"], "13")
    assert_printed(o["hi"] / o["one"]["UP"], "17")


def test_C28_bnsf_upper_inside_range():
    """§V-C: BNSF's upper bound lands within the owner-assigned range (04 cell 6g; 0.85x to 1.10x)."""
    o = owner()
    assert o["lo"] <= o["one"]["BNSF_upper"] <= o["hi"]


def test_C29_overcharges_up_territory():
    """§V-C: because it overcharges UP's territory 14-fold (BNSF upper vs UP's rule on UP track, 04 cell 6g)."""
    t = owner()["terr"]
    assert_printed(t.loc["UP", "BNSF_upper"] / t.loc["UP", "UP"], "14")


def test_C30_undercharges_csx_territory():
    """§V-C: and undercharges CSX's nearly 10-fold (CSX's rule vs BNSF upper on CSXT track; 9.7)."""
    t = owner()["terr"]
    r = t.loc["CSXT", "CSX"] / t.loc["CSXT", "BNSF_upper"]
    assert_printed(r, "10")
    assert 9.0 <= r < 10.0                                  # "nearly" 10: just under it


def test_F2_fig2_export():
    """Fig. 2: CSX's and UP's rules on one log10 scale, 2046 x 654 px at 300 dpi (04 cell 6i)."""
    eps = FIG / "L1_4_DM_pair.eps"
    assert eps.is_file()
    x0, y0, x1, y1 = _eps_bbox(eps)
    assert (round(x1 - x0, 2), round(y1 - y0, 2)) == (491.04, 156.96)   # 2046 x 654 px at 300 dpi, in points

    pos = pd.concat([dm()["CSX"], dm()["UP"]])
    pos = pos[pos > 0]

    # The paper's colour bar is labelled -1 to 5: the integer ticks inside [log10 min, log10 max]
    lo, hi = np.log10(pos.min()), np.log10(pos.max())
    assert (int(np.ceil(lo)), int(np.floor(hi))) == (-1, 5), (lo, hi)


# =============================================================================================
# §V-D Validation
# =============================================================================================

def test_V1_floor_sweep():
    """§V-D: moving the speed floor from 5 to 15 mph changes CSX's total by +110% to -33% (printed output, 04 cell 6h)."""
    txt = printed_text("04")
    assert re.search(r"floor F =\s+5 mph:.*\(\+110% vs F = 10\)", txt)
    assert re.search(r"floor F =\s+15 mph:.*\(-33% vs F = 10\)", txt)


def test_V2_uniform_speeds_all_rules_binding():
    """§V-D: at uniform speeds of 60 or 79 mph, all tested rules remain binding whenever active (printed output, 04 cell 6j)."""
    assert row_6j("60.0")["nonbinding"] == 0 and row_6j("79.0")["nonbinding"] == 0


def test_V3_csx_up_at_60_mph():
    """§V-D: the CSX-to-UP ratio decreases to 17.5 at 60 mph (printed output, 04 cell 6j; 17.477)."""
    assert_printed(row_6j("60.0")["CSX/UP"], "17.5")


def test_V4_bnsf_upper_equals_csx_at_60_mph():
    """§V-D: at 60 mph the upper bound for BNSF gives the same delay as CSX (printed output, 04 cell 6j)."""
    r = row_6j("60.0")
    assert r["BNSF_upper/CSX"] == 1.0 and r["BNSF_upper"] == r["CSX"]


def test_V5_bnsf_upper_vs_csx_at_79_mph():
    """§V-D: at 79 mph the BNSF upper bound produces 2.9 times the delay of CSX (printed output, 04 cell 6j)."""
    assert_printed(row_6j("79.0")["BNSF_upper/CSX"], "2.9")


def test_V6_csx_up_at_79_mph():
    """§V-D: the CSX-to-UP ratio falls further to a 6-fold difference at 79 mph (printed output, 04 cell 6j)."""
    assert_printed(row_6j("79.0")["CSX/UP"], "6")


@lru_cache(maxsize=None)
def concordance() -> pd.DataFrame:
    return csv("L1_8a_heat_incident_concordance.csv", low_memory=False)


def test_V7_t109_incidents_matched():
    """§V-D: from January 2016 to July 2026, 147 T109 incidents matched a county-day (04 cell 8a)."""
    m = concordance()
    assert len(m) == 147 and int(m["T_F"].notna().sum()) == 147
    assert (m["Primary Accident Cause Code"].astype(str).str.strip() == "T109").all()

    d = pd.to_datetime(m["date"])
    assert d.min() >= pd.Timestamp("2016-01-01") and d.max() <= pd.Timestamp("2026-07-31")


def test_V8_incidents_on_hot_days():
    """§V-D: 99 of these incidents (67%) occurred on days >= 85°F (04 cell 8a/8b)."""
    m = concordance()
    k = int((m["T_F"] >= CFG["validation"]["hot_day_F"]).sum())
    assert k == 99
    assert_printed(k / len(m) * 100, "67")


def test_V9_expected_hot_day_incidents():
    """§V-D: only 30.6 were expected from each county's proportion of days >= 85°F (printed output, 04 cell 8b)."""
    assert_printed(num(grab("04", r"expected ([\d.]+) \(")), "30.6")


def test_V10_binomial_p():
    """§V-D: one-sided binomial test, p < 10^-33 (printed output, 04 cell 8b: 7.5e-34)."""
    p = num(grab("04", r"one-sided p = ([\d.e+-]+)"))
    assert p < 1e-33

    k, n = 99, 147
    p_bar = num(grab("04", r"expected [\d.]+ \(([\d.]+)%\)")) / 100     # printed to 0.1%
    assert stats.binomtest(k, n, p_bar, alternative="greater").pvalue < 1e-33


def test_V11_reported_vs_gridded_temperature():
    """§V-D: FRA scene temperatures agree with the gridded values at r = 0.78 (04 cell 8a)."""
    m = concordance()
    rep = pd.to_numeric(m["Temperature"], errors="coerce")
    both = pd.DataFrame({"rep": rep, "T_F": m["T_F"]}).dropna()
    assert_printed(both["rep"].corr(both["T_F"]), "0.78")


# =============================================================================================
# §VI Discussion
# =============================================================================================

def test_S2_chinowsky_annuity():
    """§VI: Chinowsky et al.'s $73.03 billion over 2016-2099 at 3% is about $2.4 billion a year (config; 04 cell 6h)."""
    c = CFG["cost"]
    r, n = c["chinowsky_discount_rate"], c["chinowsky_years"]
    assert_printed(c["chinowsky_baseline_billion"] / ((1 - (1 + r) ** -n) / r), "2.4")


def test_S3_bnsf_under_county_max_speed():
    """§VI: county maximum timetable speed raises BNSF's rule to $111-605 million a year (printed output, 04 cell 6h)."""
    r = row_6h("maximum (Chinowsky)")
    assert_printed(r["BNSF$lo"], "111")
    assert_printed(r["BNSF$hi"], "605")


def test_S4_csx_up_under_max_speed():
    """§VI: and brings CSX's rule to 12 times UP's rather than 85 (printed output, 04 cell 6h)."""
    assert_printed(row_6h("maximum (Chinowsky)")["CSX/UP"], "12")
    assert_printed(row_6h("median (paper)")["CSX/UP"], "85")


def test_S5_owner_assigned_under_max_speed():
    """§VI: under maximum speeds the owner-assigned total falls 11 to 24% (printed output, 04 cell 6h,
    full-precision line; author decision F6: the paper's earlier "12" is corrected to "11")."""
    m = re.search(r"owner-assigned total, county maximum vs median: low ([-+][\d.]+)%, high ([-+][\d.]+)%",
                  printed_text("04"))
    assert m, "cell 6h full-precision owner-assigned line not found"
    lo_chg, hi_chg = num(m.group(1)), num(m.group(2))

    assert lo_chg < 0 and hi_chg < 0                        # "falling"
    assert_printed(-lo_chg, "24", "owner-assigned change, low")
    assert_printed(-hi_chg, "11", "owner-assigned change, high")

    # consistent with the 2-dp table above it and the unrounded median totals (6g)
    r, o = row_6h("maximum (Chinowsky)"), owner()
    assert abs((r["own_lo"] / (o["lo"] / 1e6) - 1) * 100 - lo_chg) < 0.2
    assert abs((r["own_hi"] / (o["hi"] / 1e6) - 1) * 100 - hi_chg) < 0.2


def test_S6_trigger_frequency_difference():
    """§VI: a 17.5-fold trigger-frequency difference at any base speed (04 cell 6b; 6j at 60 mph)."""
    d = decomposition()
    assert_printed(d.loc["CSX", "F_in_force"] / d.loc["UP", "F_in_force"], "17.5")
    assert_printed(row_6j("60.0")["CSX/UP"], "17.5")


# =============================================================================================
# Items added in the author's last revision (X1-X3, X7), and supporting values the paper does not print
# (X4-X6, X8, X9)
# =============================================================================================

def test_X1_annual_freight_train_miles():
    """§IV-B (P16 / 04 cell 3b): "338 million freight train-miles per year": sum of N_c x L_c over the 2,573 counties x 365 = 338.4 million train-miles a year."""
    c = core()
    v = (c["N_c"] * c["L_c"]).sum() * CFG["train_miles"]["days_per_year"]

    assert_printed(v / 1e6, "338.4")
    assert_printed(v / 1e6, "338")                     # §IV-B prints "338 million"
    assert re.search(r"= 338\.4 million per year", printed_text("04"))


def test_X2_county_chain():
    """§V-B county chain: 2,704 with traffic -> -11 AK/HI/DC -> 2,693 -> -73 no main-network miles -> 2,620
    -> -17 no freight -> 2,603 -> -30 zero median speed (1,395 route-miles) -> 2,573 counties, 130,380 miles."""
    n = _chain()
    assert (n["with_traffic"], n["in_temperature_layer"], n["with_main_miles"], n["with_freight"], n["kept"]) == \
           (2704, 2693, 2620, 2603, 2573)
    assert set(n["kept_index"]) == set(dm().index)
    assert_printed(n["kept_miles"], "130,380")

    txt = printed_text("04")
    for pat in (r"dropped 11 of 2,723 rows", r"dropped 73 of 2,712 rows", r"dropped 17 of 2,620 rows",
                r"30 counties \| 1,395 route-miles"):
        assert re.search(pat, txt), pat


def test_X3_spearman_both_with_delay():
    """§V-C: rho over counties with delay under both rules: CSX-UP 0.64; CSX-BNSF 0.77-0.79."""
    s = csv("spearman_both_with_delay.csv").set_index(["rule_a", "rule_b"])
    want = {("UP", "CSX"): ("0.638", 532), ("CSX", "BNSF"): ("0.789", 534), ("CSX", "BNSF_upper"): ("0.770", 875),
            ("UP", "BNSF"): ("0.666", 342), ("UP", "BNSF_upper"): ("0.766", 532), ("BNSF", "BNSF_upper"): ("0.976", 534)}

    for k, (r, n) in want.items():
        assert_printed(s.loc[k, "rho_both_with_delay"], r, str(k))
        assert int(s.loc[k, "counties_both_with_delay"]) == n, k

    assert_printed(s.loc[("UP", "CSX"), "rho_both_with_delay"], "0.64")
    assert_printed(s.loc[("CSX", "BNSF_upper"), "rho_both_with_delay"], "0.77")
    assert_printed(s.loc[("CSX", "BNSF"), "rho_both_with_delay"], "0.79")

    # recomputed from the per-county table (04 cell 6k)
    D = dm()
    both = (D["UP"] > 0) & (D["CSX"] > 0)
    assert_printed(D.loc[both, ["UP", "CSX"]].corr(method="spearman").iloc[0, 1], "0.638")

    # Table I's all-county rho stays as printed
    assert_printed(s.loc[("UP", "CSX"), "rho_all_counties"], "0.196")


def test_X4_base_speed_band_10_40():
    """Supporting value, not printed in the paper (04 cell 6f): delay under CSX's reduction in the 10-40 mph band, 18,850,337 delay-minutes a year."""
    c = core()
    band = (c["S_o"] > 10) & (c["S_o"] <= 40)

    assert_printed(dm().loc[band, "CSX"].sum(), "18,850,337")
    assert int(band.sum()) == 1271
    assert dm().loc[band, "BNSF_upper"].sum() == 0


def test_X5_csx_at_79_mph():
    """Supporting value for §V-D, not printed in the paper (04 cell 6j): CSX at a uniform 79 mph, 4.784 million delay-minutes a year (printed output)."""
    assert_printed(row_6j("79.0")["CSX"], "4.784")


# ---- §IV-B external check: BTS National Transportation Statistics, Table 4-17 --------------------------
# U.S. Bureau of Transportation Statistics, "Table 4-17: Class I Rail Freight Fuel Consumption and Travel",
# National Transportation Statistics, https://www.bts.gov/content/class-i-rail-freight-fuel-consumption-and-travel
# (accessed Nov. 2026). Row "Freight train-miles", millions; the file is raw_files.bts_table_4_17.

@lru_cache(maxsize=None)
def bts_freight_train_miles() -> pd.Series:
    """Class I freight train-miles (millions) by year, read from BTS Table 4-17."""
    path = CFG["raw"]["bts_table_4_17"]
    assert path.is_file(), f"BTS Table 4-17 not found: {path} (see data/README.md)"

    t = pd.read_excel(path, sheet_name="4-17", header=None)
    years = t.iloc[1, 1:]
    row = t[t[0].astype(str).str.startswith("Freight train-miles")]
    assert len(row) == 1, "BTS Table 4-17: no single 'Freight train-miles' row"

    s = pd.Series(row.iloc[0, 1:].to_numpy(float), index=years.astype(int).to_numpy())
    return s


def _proxy_train_miles_m() -> float:
    c = core()
    return (c["N_c"] * c["L_c"]).sum() * CFG["train_miles"]["days_per_year"] / 1e6


def test_X6_bts_mean_constant():
    """Supporting value, not printed in the paper (§IV-B check): config.yaml's cited constant equals the 2016-2024 mean of BTS Table 4-17 (415.8 million)."""
    m = bts_freight_train_miles().loc[2016:2024]
    assert len(m) == 9
    assert_printed(m.mean(), "415.8", "BTS 2016-2024 mean")
    assert CFG["train_miles"]["bts_class1_mean_2016_2024_millions"] == 415.8


def test_X7_train_miles_share_of_bts():
    """§IV-B: 338 million train-miles a year is approximately 81% of the Class I freight train-miles BTS reports for
    2016-2024 (BTS Table 4-17; 04 cell 3b prints it)."""
    share = _proxy_train_miles_m() / bts_freight_train_miles().loc[2016:2024].mean()
    assert_printed(share * 100, "81")
    assert re.search(r"= 81\.\d% of the Class I freight train-miles BTS reports", printed_text("04"))


def test_X8_train_miles_share_of_bts_2016_2019():
    """Supporting value, not printed in the paper (§IV-B check, 2016-2019): 74% of the 2016-2019 level (BTS Table 4-17)."""
    share = _proxy_train_miles_m() / bts_freight_train_miles().loc[2016:2019].mean()
    assert_printed(share * 100, "74")


def test_X9_train_miles_share_of_bts_2020_2024():
    """Supporting value, not printed in the paper (§IV-B check, 2020-2024): 89% of the 2020-2024 level (BTS Table 4-17)."""
    share = _proxy_train_miles_m() / bts_freight_train_miles().loc[2020:2024].mean()
    assert_printed(share * 100, "89")
