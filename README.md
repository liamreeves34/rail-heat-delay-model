# rail-heat-delay-model

Code for the paper *Where the Rules Apply: The Cost of Heat Slow Orders on U.S. Freight Rail*
(L. Reeves, S. Chuprov, G. Ali, G. Gutierrez, K. Lopez and C. Tarawneh; submitted to IEEE INNOVARail 2027).

This repository generalizes a delay-minute estimation method developed by Chinowsky et al., allowing for any slow-order rule's price to be estimated (in both delay-minutes and monetary cost). Rules must be written as temperature thresholds and the restriction response (a speed cap or a reduction) for each threshold in a regime. The model prices given rules as annual train delay-minutes (and monetary cost) for every county on the U.S. freight network. 

All inputs come from the following public data sources: FRA accident (Form 6180.54) and crossing-inventory (Form 6180.71) records, the BTS North American Rail Network (NARN), and NOAA nClimGrid-Daily county maximum temperatures. The rules, speeds, hours, and dollar costs are all set in `config.yaml`.

**Citation** (see also `CITATION.cff`):

> L. Reeves, S. Chuprov, G. Ali, G. Gutierrez, K. Lopez, and C. Tarawneh, "Where the Rules Apply:
> The Cost of Heat Slow Orders on U.S. Freight Rail," submitted to IEEE INNOVARail 2027.
>
> Code: <https://github.com/liamreeves34/rail-heat-delay-model>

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

Expected run times on a laptop (Windows, Python 3.13):

| Notebook | Time | Notes |
|---|---|---|
| `01_incident_analysis` | ~30 s | reads both Form 54 files (~550 MB) and NARN |
| `02_traffic_proxy` | ~30 s | the Form 71 read (606 MB) takes a few seconds |
| `03_owner_route_miles` | ~20 s | NARN read and the owner-share check |
| `04_heat_delay_model` | ~1 min | 127 monthly nClimGrid files; cell 5b (literal-equation check) and 6h (~10 s) are the slowest |

Each notebook reads only `data/`, `config.yaml` and the outputs of earlier notebooks. Each one fails with an assertion when an input
is missing, a join loses rows, or a check fails. Every dropped row is counted in the printed output.
The publishers update Form 54, Form 71 and NARN, so a fresh download can move the numbers slightly;
`data/checksums_paper.csv` identifies the exact copies the paper used (see `data/README.md`).

## Layout

```
config.yaml                 every user-set input (rules, floor, hours, base speed, costs, window, filters) and relative paths
data/README.md              data sources, versions and terms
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

## Configuration

Every setting is in `config.yaml`; the defaults reproduce the paper.

| Setting | Controls |
|---|---|
| `rules` | the slow-order rules (see above) |
| `owner_rules` | which rule applies on each owner's track (cell 6g) |
| `delay.H_d`, `delay.H_o` | restricted and operating hours per day, Eq. (6) |
| `delay.F_floor` | the speed floor, mph |
| `base_speed.convention` | `median` (the paper's), `maximum`, or `uniform` with `uniform_mph` |
| `cost` | cost per train-hour, its dollar year, and the GDP deflator |
| `window` | the years read; annual figures use only complete calendar years |
| `paths.raw_dir` | where the raw data is |

For your own settings, copy `config.local.example.yaml` to `config.local.yaml` (git-ignored); its
values override `config.yaml`. The environment variable `RAILDELAY_RAW_DIR` overrides `raw_dir`.

Notebook 04 writes the paper's file names only with the paper's settings: with `output_suffix: auto`,
a non-median base speed or an extra rule adds a suffix. Other changes, such as `delay.H_d` or a paper
rule's tiers, are not detected, so set `output_suffix` yourself (for example `"_Hd8"`) or the run
overwrites the paper's tables. Cells 6f–6j reproduce specific paper analyses and need the four paper
rules and the `median` base speed. Notebook cells are labelled by their first comment line (`# Cell 6g. ...`).

## Data

All inputs are public U.S. federal data. Sources, the versions the paper used, and terms are in
[`data/README.md`](data/README.md).

## Data versions and reproducibility

**Exact reproduction needs the paper's copies of the data.** `data/checksums_paper.csv` lists the
SHA-256 and size of every raw file the paper used, and the files themselves are archived on Zenodo
([doi:10.5281/zenodo.24952958](https://doi.org/10.5281/zenodo.24952958)); unzip the archive into
`data/raw/`. With those copies, every paper number reproduces at its printed precision and
`pytest tests/` passes (128 tests).

**Fresh downloads drift.** The FRA updates Form 71 (crossing inventory) and Form 54 (accident
reports) continuously, and NOAA revises the latest nClimGrid months. `download_data.py` saves fresh
files under their download date and records in `data/raw/MANIFEST.csv`. The notebooks run on fresh data, but the values will change through continuous updates. Table I moves mainly because
of Form 71. The test suite then fails on the moved values by design as it checks the paper's numbers.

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

## License

Code: MIT (see `LICENSE`).
The NCEI crosswalk and the tables in `data/derived/`: CC BY 4.0 (see `data/derived/LICENSE`).
Raw data: U.S. federal public data under its sources' terms (see `data/README.md`).

## Contact

Liam Reeves, liam.reeves01@utrgv.edu
