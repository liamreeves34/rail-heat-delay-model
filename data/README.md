# Data

All inputs are public data. Raw files are not committed. `data/download_data.py`
fetches them into `data/raw/` (git-ignored) and prints instructions for the three sources that must
be saved by hand. To reproduce the paper exactly, use the copies it was computed from instead:
unzip the Zenodo archive ([doi:10.5281/zenodo.24952958](https://doi.org/10.5281/zenodo.24952958))
into `data/raw/`.

```
python data/download_data.py --dry-run   # see what will be fetched
python data/download_data.py             # fetch; writes data/raw/MANIFEST.csv
```

Fresh downloads are saved under their download date and listed in `data/raw/raw_files.yaml`, which
the notebooks read automatically. `MANIFEST.csv` records each file's SHA-256 and whether it matches
the paper's copy (`data/checksums_paper.csv`). Form 54, Form 71 and NARN are updated by their
publishers, so a fresh download can move the paper's numbers slightly.

## Raw inputs

Paths are relative to `data/raw/`; the keys are the `raw_files` section of `config.yaml`.

| Key | Input | Source | Version the paper used |
|---|---|---|---|
| `form54_full` | FRA Form 6180.54 accident/incident data, all forms | [data.transportation.gov `85tf-25kj`](https://data.transportation.gov/stories/s/Form-54-Data-Downloads/pk4v-772c/) | export of 2026-06-15 |
| `form54_unique` | FRA Form 6180.54, unique train accidents (not at grade crossings) | data.transportation.gov `byy5-w977` | export of 2026-06-22 |
| `cause_codes` | FRA Appendix C, train accident cause codes (**manual**: save the `.xls` as CSV) | [FRA guide, Appendix C](https://railroads.dot.gov/forms-guides-publications/guides/train-accident-cause-codes) | as published, June 2026 |
| `fips2020` | Census 2020 county FIPS codes | [Census `national_county2020.txt`](https://www2.census.gov/geo/docs/reference/codes2020/national_county2020.txt) | 2020 vintage |
| `form71` | FRA Form 6180.71 highway-rail crossing inventory, current | [data.transportation.gov `m2f8-22s6`](https://data.transportation.gov/Railroads/Crossing-Inventory-Data-Form-71-Current/m2f8-22s6/about_data) | export of 2026-06-30 |
| `narn_zip` | BTS North American Rail Network lines (**manual**) | [USDOT open data hub](https://data-usdot.opendata.arcgis.com/), item `e143f436d4774402aa8cca1e663b1d24` | version 2025-07-01 |
| `nclimgrid_dir` | NOAA nClimGrid-Daily county daily maximum temperature | [NCEI nClimGrid-Daily](https://www.ncei.noaa.gov/products/land-based-station/nclimgrid-daily) | "scaled" monthly files, 2016-01 to 2026-07 |
| `ncei_fips_crosswalk` | NCEI state number to Census state FIPS | committed as `data/derived/us-state-codes_ncei-to-fips.csv` (built by the authors; no public URL) | — |
| `county_shapes` | Census 2018 county boundaries, 1:5M | [Census GENZ2018](https://www2.census.gov/geo/tiger/GENZ2018/shp/cb_2018_us_county_5m.zip) | 2018 vintage |
| `bts_table_4_17` | BTS National Transportation Statistics Table 4-17 (**manual**) | [BTS Table 4-17](https://www.bts.gov/content/class-i-rail-freight-fuel-consumption-and-travel) | edition 072726 |

Cost constants (cost per train-hour, GDP deflator) are set in `config.yaml` with their sources.

## Derived tables (`data/derived/`, committed)

Reference copies of tables the notebooks write to `outputs/`, so results can be checked without the
raw data.

| File | Written by | Contents |
|---|---|---|
| `county_traffic_proxy.csv` | 02 | county exposure layer: N_c, L_c, S_o and crossing counts |
| `county_owner_route_miles.csv` | 03 rebuilds it | route-miles per county and first-listed owner; read by 04 cell 6g |
| `L1_county_delay_minutes.csv` | 04 cell 6 | annual delay-minutes per county under each rule |
| `L1_regime_summary.csv` | 04 cell 6 | annual totals per rule (Table I) |
| `L1_regime_decomposition.csv` | 04 cell 6b | decomposition of each rule's total |
| `L1_8a_heat_incident_concordance.csv` | 04 cell 8a | the 147 T109 incidents matched to county-day temperatures (FRA narratives removed) |
| `us-state-codes_ncei-to-fips.csv` | (input) | the NCEI crosswalk above |

## Terms

- **Federal data** (all raw inputs except the NCEI crosswalk): U.S. government data, public domain in
  the United States. Cite the sources as in the paper's references.
- **The NCEI crosswalk and the tables in `data/derived/`:** CC BY 4.0 (`data/derived/LICENSE`).
- **Code:** MIT (`LICENSE`).
