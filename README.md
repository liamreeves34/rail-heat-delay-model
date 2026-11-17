# rail-heat-delay-model

Code for the paper *Where the Rules Apply: The Cost of Heat Slow Orders on U.S. Freight Rail*
(L. Reeves, S. Chuprov, G. Ali, G. Gutierrez, K. Lopez and C. Tarawneh; submitted to IEEE INNOVARail 2027).

Class I railroads protect continuous welded rail from heat buckling with heat slow orders, so the
cost of heat is paid mostly as train delay rather than as damage. This repository generalizes the
delay-minute method of Chinowsky et al. (2019) to any slow-order rule, written as temperature
thresholds and the speed response at each one (a speed cap or a reduction), and prices that rule as
annual train delay-minutes and dollars for every county on the U.S. freight network. All inputs come
from public federal data: FRA accident (Form 6180.54) and crossing-inventory (Form 6180.71) records,
the BTS North American Rail Network (NARN), and NOAA nClimGrid-Daily county maximum temperatures. The
notebooks build a county freight-exposure layer (2,573 counties), 11.3 million county-days of
temperature (2016–2025), and the paper's results: CSX's and UP's published rules differ 6- to 85-fold
in annual delay on the same network, and priced on each owner's own track the rules produce 3.5 to
4.5 million delay-minutes a year ($65–244 million). The rules, speeds, hours and dollar costs are
all set in `config.yaml`.

**Citation** (see also `CITATION.cff`):

> L. Reeves, S. Chuprov, G. Ali, G. Gutierrez, K. Lopez, and C. Tarawneh, "Where the Rules Apply:
> The Cost of Heat Slow Orders on U.S. Freight Rail," submitted to IEEE INNOVARail 2027.

> **Two approved corrections since the paper's original run.** The committed derived tables in
> `data/derived/` reflect them, and so do the notebooks:
> 1. The four trespasser cause codes are also excluded from Fig. 1 and its rank-biserial test (§IV-A).
>    The "others" count is 176,753 (was 176,786). r = 0.709, the medians and 1.3% do not change.
> 2. The shared retired-FIPS remap (`fips_remap` in `config.yaml`) is applied to the crossing
>    inventory before grouping by county, so Dade's crossings reach Miami-Dade, Bedford city's reach
>    Bedford County and South Boston's reach Halifax County. Table I CSX is 24,961,341 delay-minutes a
>    year (was 24,963,269), and 2,704 counties have crossing traffic (was 2,707). Every other Table I
>    entry is unchanged.

## Quick start

```bash
# 1. Environment (pinned versions; the full Windows lock file is environment-lock-win.yml)
conda env create -f environment.yml
conda activate raildelay      # in every new shell, before any step below

# 2. Raw data (~1.4 GB) into data/raw/. Some sources must be saved by hand: the script prints how.
python data/download_data.py --dry-run
python data/download_data.py

# 3. Run the notebooks in order, from the notebooks/ folder
cd notebooks
jupyter nbconvert --to notebook --execute --inplace 01_incident_analysis.ipynb
jupyter nbconvert --to notebook --execute --inplace 02_traffic_proxy.ipynb
jupyter nbconvert --to notebook --execute --inplace 03_owner_route_miles.ipynb
jupyter nbconvert --to notebook --execute --inplace 04_heat_delay_model.ipynb

# 4. Check every paper number at its printed precision (from the repository root)
cd ..
pytest tests/ -v
```

If you will commit changes, run `nbstripout --install` once in your clone, so that notebook outputs
are stripped before they are committed (the `.gitattributes` filter needs it).

Activate the environment before every step: calling its Python directly, without `conda activate`,
leaves the GDAL settings unset, and pyogrio then prints a warning with your local paths into the
notebook outputs (the numbers are the same).

To keep the raw files somewhere else, copy `config.local.example.yaml` to `config.local.yaml` (git-ignored)
and set `paths.raw_dir`, or set the environment variable `RAILDELAY_RAW_DIR`.

Expected run times on a laptop (Windows, Python 3.13):

| Notebook | Time | Notes |
|---|---|---|
| `01_incident_analysis` | ~30 s | reads both Form 54 files (~550 MB) and NARN |
| `02_traffic_proxy` | ~30 s | the Form 71 read (606 MB) takes a few seconds |
| `03_owner_route_miles` | ~20 s | NARN read and the owner-share check |
| `04_heat_delay_model` | ~1 min | 127 monthly nClimGrid files; cell 5b (literal-equation check) and 6h (~10 s) are the slowest |

Each notebook reads only `data/`, `config.yaml` and the outputs of earlier notebooks, and runs top to
bottom in a fresh kernel. Each one fails with an assertion (not a silent fill or drop) when an input
is missing, a join loses rows, or a check fails; every dropped row is counted in the printed output.
The publishers update Form 54, Form 71 and NARN, so a fresh download can move the numbers slightly;
`data/checksums_paper.csv` identifies the exact copies the paper used (see `data/README.md`).

## Layout

```
config.yaml                 every user-set input (rules, floor, hours, base speed, costs, window, filters) and relative paths
data/README.md              every data source, version, size and terms
data/download_data.py       fetches the raw federal data into data/raw/ (git-ignored)
data/derived/               small committed tables (exposure layer, per-county delay, summaries)
notebooks/01_incident_analysis.ipynb    Form 54 cleaning, cause codes, FIPS key, Fig. 1
notebooks/02_traffic_proxy.ipynb        Form 71 county exposure layer (N_c, S_o) and NARN route-miles (L_c)
notebooks/03_owner_route_miles.ipynb    route-miles by county and first-listed owner (checked against data/derived)
notebooks/04_heat_delay_model.ipynb     delay model, Table I, Fig. 2, owner-assigned pricing, sweeps, validation
src/raildelay/              config loader; the delay equations (model.py); base-speed conventions (speeds.py); checks
outputs/                    everything the notebooks write (git-ignored)
environment.yml, requirements.txt       the environment the results were produced in
```

## Outputs and the paper

Notebook cells are labelled by their first comment line (for example `# %% 6g`). Files are in `outputs/`
unless a `data/derived/` copy is named.

| Paper item | Produced by | File |
|---|---|---|
| §III counts: 224,514 forms, 182,197 unique accidents, 1975–2026; 132,151 NARN miles | 01 | printed |
| §III 237,690 open highway crossings; §IV-B ρ = 0.637 (train-miles vs route-miles) | 02 | printed |
| County exposure layer N_c, L_c, S_o (§IV-B) | 02 | `county_traffic_proxy.csv` (copy in `data/derived/`) |
| §IV-A 11 codes missing from Appendix C, 42 trespasser forms, 4 FIPS remaps | 01 | printed |
| **Fig. 1**, §V-A medians 88 / 58°F, r = 0.709, 1.3% | 01, Fig. 1 cell | `figures/F2b-temperature-t109.eps`, `.png` |
| Owner route-miles and shares (§IV-C, §V-C) | 03 | `county_owner_route_miles_rebuild.csv` (committed copy `data/derived/county_owner_route_miles.csv`) |
| §III 3,107 temperature counties; §V-B 11.3M county-days, 78.3 / 2.7 / 4.3 exceedance days | 04 cells 1–2 | printed |
| §V-B 2,573 counties, 130,380 route-miles, 30 zero-speed counties; §IV-C 603 counties with S_o ≤ 20 | 04 cell 3 | printed |
| 338 million freight train-miles a year | 04 cell 3b | printed |
| **Table I**: annual delay per rule at H_d/H_o = 4/24, 6/24, 8/24; counties with and without delay | 04 cells 5, 6 | `L1_regime_summary.csv` (copy in `data/derived/`) |
| Table I Spearman ρ (all counties, zero-delay counties tied) | 04 cell 6 | printed; per-county delays in `L1_county_delay_minutes.csv` |
| §V-C Spearman ρ over counties with delay under both rules (CSX–UP 0.64; CSX–BNSF 0.77–0.79) | 04 cell 6k | `spearman_both_with_delay.csv` |
| **Fig. 2** | 04 cell 6i | `figures/L1_4_DM_pair.eps` |
| §V-C dollars ($1,124–3,249 per train-hour; $0.47–1.35B, $35–267M, $6–16M) | 04 cell 6d | printed |
| §V-C decomposition 17.5 × 1.47 × 3.29 (1.427 and 0.434 min per bound train-mile) | 04 cell 6b | `L1_regime_decomposition.csv` (copy in `data/derived/`) |
| §V-C binding shares 84%, 38%, 76% non-binding | 04 cell 5 | printed |
| §V-C 85% of train-miles at or below 60 mph | 04 cell 6f | printed |
| §V-C coverage 50% / 61%; owner-assigned 3.5–4.5M ($65–244M); 3.1–4.0× and 13–17×; 14-fold and ~10-fold | 04 cell 6g | printed |
| §V-D floor sweep +110% / −33% | 04 cell 6h | printed |
| §V-D uniform 60 and 79 mph runs (17.5×, 6×, 2.9×) | 04 cell 6j | printed |
| §V-D 147 incidents, 99 on days ≥ 85°F, 30.6 expected, p < 10⁻³³; r = 0.78 | 04 cells 8a, 8b | `L1_8a_heat_incident_concordance.csv` (copy in `data/derived/`, FRA narrative removed) |
| §VI county-maximum speed ($111–605M; CSX/UP = 12×; owner-assigned −11 to −24%); $2.4B a year | 04 cell 6h | printed |

The paper's equations are tagged `# Eq. (n)` in the code: Eq. (1)–(4) (the rule, `j*`, `g`, `S_r` and
`S_eff`) in `src/raildelay/model.py`, and Eq. (5)–(6) (per-train delay and `DM_c`, `C_c`) in notebook 04.

## How to price your own rule

Every rule is data in `config.yaml`, under `rules`. A rule is a list of tiers `[threshold °F, value mph]`
with thresholds strictly ascending, and a kind:

- `cap`: the value is a speed limit (UP: `[[100, 40]]`, a 40 mph cap at 100°F and above);
- `red`: the value is a reduction from the county base speed (CSX: `[[85, 20]]`, 20 mph slower at 85°F and above).

On each county-day the highest tier whose threshold the day's maximum meets or exceeds applies; a
reduction never goes below the floor `delay.F_floor` (10 mph); and a rule never raises a speed.

**Worked example.** A hypothetical two-tier reduction: 10 mph slower from 90°F, 25 mph slower from 100°F.

1. Add it to `config.yaml`:

   ```yaml
   rules:
     # ... the four paper rules stay as they are ...
     MyRule:
       name: example two-tier reduction
       kind: red
       tiers: [[90, 10], [100, 25]]
       source: my railroad's operating rule
   ```

2. Run notebook 04 (notebooks 01–03 only need to have been run once). `MyRule` appears in every
   rule-by-rule result. With the paper's data:

   | Output | MyRule |
   |---|---|
   | annual delay, central H_d/H_o (cell 5; `L1_regime_summary_rules-MyRule.csv`) | 7,125,213 delay-minutes a year (4.75M–9.50M over 4/24–8/24) |
   | counties with delay | 2,131 of 2,573 |
   | dollars (cell 6d) | $133.5M to $385.9M a year (2024 dollars) |
   | Spearman ρ with CSX's county ranking (cell 6) | 0.961 |
   | per-county delay | column `MyRule` of `L1_county_delay_minutes_rules-MyRule.csv` |

3. To price it only on one owner's track, map that owner's NARN reporting mark to it under
   `owner_rules`; for example `NS: {low: MyRule, high: MyRule}` prices Norfolk Southern's track, the
   largest owner without a published rule. Cell 6g then reports 72.9% of freight train-miles covered
   (61.1% before) and an owner-assigned total of 4.0–5.0 million delay-minutes a year ($75–273M).

Other inputs work the same way: `delay.H_d` / `delay.H_o` (restricted hours), `delay.F_floor`,
`cost` (cost per train-hour, its dollar year and the deflator), `window` (years read; annual figures
always use only complete calendar years), and `base_speed.convention` (`median`, the paper's; `maximum`,
each county's maximum timetable speed; or `uniform` with `uniform_mph`). Cells 6f–6j reproduce
specific paper analyses and need the four paper rules and the `median` base speed. Notebook 04
writes its tables and Fig. 2 under the paper's file names only when the settings are the paper's. `output_suffix: auto` in `config.yaml` adds a suffix when the base speed is not `median` or
rules beyond the paper's four are defined (here `_rules-MyRule`). It does not detect other changes,
such as `delay.H_d` or a paper rule's tiers: set `output_suffix` yourself for those runs (for example
`"_Hd8"`), or they overwrite the paper's tables.

## Data

All inputs are public U.S. federal data. Sources, exact files, versions, sizes, terms and which
notebook reads each one are in [`data/README.md`](data/README.md).

## Data versions and reproducibility

**Exact reproduction needs the paper's copies of the data.** `data/checksums_paper.csv` lists the
SHA-256 and size of every raw file the paper used, and the files themselves are archived on Zenodo
[link to be added]. With those copies, every paper number reproduces at its printed precision and
`pytest tests/` passes (125 tests).

**Fresh downloads drift.** The FRA updates Form 71 (crossing inventory) and Form 54 (accident
reports) continuously, and NOAA revises the latest nClimGrid months. `download_data.py` saves fresh
files under their download date and records in `data/raw/MANIFEST.csv` whether each one matches the
paper's copy. The notebooks run on fresh data, but the numbers move. Table I moves mainly because
of Form 71. The test suite then fails on the moved values by design: it checks the paper's numbers.

Fresh download of 2026-11-17 compared with the paper's data (NARN and FRA Appendix C reused, since
they are manual downloads):

| Paper item | Paper's data | Fresh download |
|---|---|---|
| §III Form 54 forms / unique accidents | 224,514 / 182,197 | 225,558 / 182,986 |
| §III open highway crossings (Form 71) | 237,690 | 237,571 |
| §IV-A trespasser forms removed | 42 | 46 |
| Fig. 1: T109 / other causes; rank-biserial r | 2,242 / 176,753; 0.709 | 2,250 / 177,512; 0.707 |
| §V-B counties with crossing traffic | 2,704 | 2,705 |
| §V-B analysis universe | 2,573 counties, 130,380 route-miles | unchanged |
| Freight train-miles a year | 338.4M | 339.4M |
| Table I, CSX (delay-minutes a year, central) | 24,961,341 | 24,999,603 |
| Table I, UP | 295,366 | 296,648 |
| Table I, BNSF lower / upper | 1,879,116 / 4,933,709 | 1,849,526 / 4,878,068 |
| Table I, counties with delay: UP / CSX / BNSF / BNSF upper | 532 / 2,144 / 534 / 875 | 531 / 2,148 / 533 / 875 |
| §V-C CSX/UP ratio | 85 (84.51) | 84 (84.27) |
| §V-C owner-assigned delay; cost | 3.5–4.5M; $65–244M | 3.4–4.4M; $64–241M |
| §V-D T109 incidents; on days ≥ 85°F; expected; p | 147; 99; 30.6; 7.5e-34 | 157 (155 matched); 105; 32.4; 5.0e-36 |
| §VI owner-assigned change under county-maximum speeds | −24% / −11% | −23% / −11% (−10.6%) |
| §III NARN main network; temperature exceedance; ρ = 0.637 | — | unchanged |

In that download, two T109 incidents of August 2026 had no temperature to match: nClimGrid in
`download_data.py` ends in July 2026, the last month the paper used.

## Known limitations

From the paper (§IV-B and §VI):

- Traffic is measured only at grade crossings, and crossing traffic is self-reported by the crossing
  owner. The county mean underrepresents main-line traffic in counties with many low-traffic crossings.
- Aggregating within counties reduces speed and traffic to one value per county. The cap-based rules
  therefore never bind in urban counties with low median speeds, and no rule binds in counties whose
  median is at or below the 10 mph floor.
- **Zero timetable speeds are kept in the county median speed.** Crossings that report 0 mph (often
  an unfiled field) count in the median; missing values are skipped. Counties whose median is 0 are
  dropped (30 counties, 1,395 route-miles), not imputed.
- §VI's county-maximum speeds use a different crossing set than the median speeds (they agree in
  92% of counties).
- The delay model does not include acceleration time or cascading effects on following trains.
- Each rule is applied to all main-network track once triggered, as in Chinowsky et al. (2019), so
  the totals are upper bounds where orders target specific track.
- The rules are as reported in 2006 (Changnon) and may have changed since.
- Timetable speed is an imperfect approximation of line speed, which may understate the cap burden.
- Slow orders are issued on forecast highs, which the observed daily maximum only approximates.
- Temperatures are averaged across each county, so large western counties combine mountain and valley
  cells. This understates how often low-lying track reaches 100°F and likely reduces UP's totals
  relative to CSX's.
- A choice, not an error: the §V-D corroboration test's base rate (30.6 incidents expected on days
  ≥ 85°F) uses every county-day from January 2016 to July 2026, the same window as the incidents,
  including the partial year 2026. The annual delay figures use complete years only; using complete
  years for the base rate as well would give 30.45.

## License

Code: MIT, "Copyright (c) 2026 The authors" (see `LICENSE`; the holder line is pending confirmation).
Raw data: U.S. federal public data under its sources' terms (see `data/README.md`).
The NCEI crosswalk and the tables in `data/derived/`: CC BY 4.0 (pending confirmation).

## AI assistance

Parts of the code were generated with Anthropic's Claude, including the figure code and the data
loading and validation steps; the remaining code was written by the first author or developed
jointly with Claude. All of it was reviewed and verified by the first author.

## Contact

Liam Reeves, liam.reeves01@utrgv.edu
