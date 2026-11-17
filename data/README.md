# Data

All inputs are public U.S. federal data. Raw files are **not** committed: `data/download_data.py`
fetches them into `data/raw/` (git-ignored), or prints manual instructions where a source can't be
fetched by script. Small derived tables are committed in `data/derived/`.

```
python data/download_data.py --dry-run   # see what will be fetched
python data/download_data.py             # fetch; writes data/raw/MANIFEST.csv (SHA-256, size, date, source)
```

To keep the raw files elsewhere, copy `config.local.example.yaml` to `config.local.yaml` and set
`paths.raw_dir`, or set the environment variable `RAILDELAY_RAW_DIR`.

## Reproducing the paper exactly

Form 54, Form 71 and NARN are living datasets that their publishers update. A fresh download will
usually differ from the copy the paper used, and the paper's numbers will then move slightly (see
"Data versions and reproducibility" in the main README). `data/checksums_paper.csv` lists the
SHA-256 and size of every raw file the paper used.

What `download_data.py` records:
- **File names.** Fresh downloads of the dated datasets (Form 54 full and unique, Form 71) are saved
  under their download date, for example `Crossing_Inventory_Data_(Form_71)_-_Current_20261117.csv`,
  never under the name of the paper's copy. The script lists those names in `data/raw/raw_files.yaml`,
  which the notebooks read automatically (`config.local.yaml` entries still take precedence).
  Existing files are kept unless you pass `--force`.
- **`MANIFEST.csv`**, one row per file: SHA-256, size, `status` (`downloaded`, `copied` or `present`,
  i.e. already there or placed by hand), `downloaded_utc` (only for files this script downloaded),
  source, and `matches_paper_copy` (`True` when the SHA-256 equals one in `checksums_paper.csv`).

Checks tied to the paper's data (for example the 33 trespasser-coded records in the unique Form 54
file, notebook 01) are asserted only when the input is the paper's copy; on other data the count is
printed instead.

## Raw inputs

Paths are relative to `data/raw/` and match `raw_files` in `config.yaml`.

| Input | File (under `data/raw/`) | Source | Export or version date | Accessed | Size | Read by |
|---|---|---|---|---|---|---|
| FRA Form 6180.54 rail equipment accident/incident data, all forms | `Incident-Data/Rail_Equipment_Accident_Incident_Data_(Form_54)_20260615.csv` | data.transportation.gov dataset `85tf-25kj` ([Form 54 downloads](https://data.transportation.gov/stories/s/Form-54-Data-Downloads/pk4v-772c/); paper ref. [10]) | export of 2026-06-15; 224,514 rows | Jun. 2026 (ref. [10]) | 303.7 MB | 01 |
| FRA Form 6180.54, subset: unique train accidents (not at grade crossings) | `Incident-Data/Rail_Equipment_Accident_Incident_Data_(Form_54)_Subset_-_Unique_Train_Accidents_(Not_at_Grade_Crossings)_20260622.csv` | data.transportation.gov dataset `byy5-w977` (paper ref. [10]) | export of 2026-06-22; 182,197 rows | Jun. 2026 (ref. [10]) | 250.3 MB | 01 |
| FRA Appendix C, train accident cause codes | `Incident-Data/Appendix C - Train Accident Cause Codes.csv` | [FRA guide, Appendix C](https://railroads.dot.gov/forms-guides-publications/guides/train-accident-cause-codes) (paper ref. [14]); published as `.xls`, saved as CSV by hand (**manual**) | `.xls` as published; CSV saved 2026-06-26 | Jun. 2026 (ref. [14]) | 44 KB | 01 |
| Census 2020 county FIPS codes | `Incident-Data/fips2020.txt` | [Census `national_county2020.txt`](https://www2.census.gov/geo/docs/reference/codes2020/national_county2020.txt) ([code lists](https://www.census.gov/library/reference/code-lists/ansi.html#cou); paper ref. [15]) | 2020 vintage | file dated 2026-06-28 | 127 KB | 01 |
| FRA Form 6180.71 highway-rail crossing inventory, current | `Grade-Crossing-Data/Crossing_Inventory_Data_(Form_71)_-_Current_20260630.csv` | [data.transportation.gov dataset `m2f8-22s6`](https://data.transportation.gov/Railroads/Crossing-Inventory-Data-Form-71-Current/m2f8-22s6/about_data) (paper ref. [11]) | export of 2026-06-30; 438,665 rows × 263 columns | Aug. 2026 (ref. [11]) | 606.4 MB | 02, 04 (cell 6h) |
| BTS NTAD North American Rail Network (NARN) lines | `NARN/NTAD_North_American_Rail_Network_Lines_-536904749999911422.zip` (one GeoJSON inside) | [USDOT open data hub](https://data-usdot.opendata.arcgis.com/), item `e143f436d4774402aa8cca1e663b1d24` (paper ref. [12]) (**manual**) | dataset version 2025-07-01 (the GeoJSON inside the zip) | Jul. 2026 (ref. [12]) | 66.0 MB | 01, 02, 03 |
| NOAA nClimGrid-Daily, county-average daily maximum temperature | `nClimGrid/tmax-YYYYMM-cty-scaled.csv`, 201601 to 202607 (127 files) | [NCEI nClimGrid-Daily](https://www.ncei.noaa.gov/products/land-based-station/nclimgrid-daily) (paper ref. [13]); files at `https://www.ncei.noaa.gov/data/nclimgrid-daily/access/averages/YYYY/` | "scaled" (final) monthly files, 2016-01 to 2026-07 | Aug. 2026 (ref. [13]) | 138.9 MB | 04 |
| NCEI state number → Census state FIPS crosswalk | `NCEI/us-state-codes_ncei-to-fips.csv` | **committed** as `data/derived/us-state-codes_ncei-to-fips.csv`; `download_data.py` copies it into `data/raw/`. Built by the authors from NOAA NCEI's state numbering for nClimGrid (CONUS states 01 Alabama … 48 Wyoming) and Census state FIPS codes; no stable public URL exists | built Aug. 2026 | (committed) | 1 KB | 04 |
| Census 2018 cartographic boundary file, counties, 1:5M | `Census/cb_2018_us_county_5m.zip` | [Census GENZ2018](https://www2.census.gov/geo/tiger/GENZ2018/shp/cb_2018_us_county_5m.zip) | 2018 vintage | file dated 2026-06-10 | 2.8 MB | 02 (spot check), 04 (Fig. 2) |

Constants (no file; set in `config.yaml` under `cost`, read by notebook 04): GDP price deflator (BEA via FRED, series A191RD3A086NBEA:
2012 = 93.185, 2024 = 125.587); freight train delay cost of $834 and $2,411 per train-hour in 2012 dollars
(Lovett et al. 2015, Table 11; paper ref. [17]); Chinowsky et al. baseline of $73.03B (paper ref. [2]).

"Export or version date" is the date the publisher's file carries (in the file name for Form 54 and
Form 71); "Accessed" is when the paper's copy was downloaded, as in the paper's references. Where the
paper gives no access date, the local file date is shown.

**Terms.**
- **Code:** MIT (`LICENSE`; holder line pending confirmation).
- **Federal data:** the raw inputs above, except the NCEI crosswalk, are U.S. federal government data
  (FRA, BTS, NOAA NCEI, Census Bureau), in the public domain in the United States. Cite the sources as
  in the paper's references.
- **The NCEI crosswalk and the tables in `data/derived/`:** CC BY 4.0 (pending confirmation).

## Derived tables (`data/derived/`, committed)

Reference copies of tables the notebooks write to `outputs/`, so results can be checked without the
~1.4 GB of raw files. Each is regenerated by the notebooks. Since the shared retired-FIPS remap (`fips_remap` in `config.yaml`) was applied to the crossing data, `county_traffic_proxy.csv` pools Dade (12025) into Miami-Dade (12086), Bedford city (51515) into Bedford County (51019) and South Boston (51780) into Halifax County (51083), which changes those three counties and the L1 tables slightly from the paper's run; the concordance table drops the FRA narrative column.

| File | Written by | Contents |
|---|---|---|
| `county_traffic_proxy.csv` | 02 | county exposure layer: `mean_freight_day` (N_c), `rail_miles_main` (L_c), `median_timetable_speed` (S_o), crossing counts and quality columns |
| `county_owner_route_miles.csv` | 03 (the original producer was not preserved; 03's rebuild is byte-identical to the copy the paper used) | NARN main-network route-miles and share per county × first-listed owner; read by 04 cell 6g |
| `L1_county_delay_minutes.csv` | 04 cell 6 | annual delay-minutes per county under each rule (central H_d/H_o) |
| `L1_regime_summary.csv` | 04 cell 6 | annual totals per rule at H_d/H_o = 4/24, 6/24, 8/24; counties with delay |
| `L1_regime_decomposition.csv` | 04 cell 6b | F × B × D decomposition of each rule's total |
| `L1_8a_heat_incident_concordance.csv` | 04 cell 8a | the 147 T109 incidents of 2016–2026 matched to their county-day temperature (FRA `Narrative` column removed) |
| `us-state-codes_ncei-to-fips.csv` | (input, not an output) | NCEI state number → Census state FIPS crosswalk read by 04 (see Raw inputs) |

`Incident-Data-Processed.csv` (written by 01, read by 04) is about 230 MB and is not committed.
