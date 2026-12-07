"""Fetch the raw federal inputs into data/raw/ (or the raw_dir set in config).

Usage (from the repository root):
    python data/download_data.py              # fetch everything that can be fetched
    python data/download_data.py --dry-run    # list what would be fetched, download nothing
    python data/download_data.py --only nclimgrid form71
    python data/download_data.py --force      # re-download files that already exist

Every file present after the run (downloaded now or already there) is hashed and recorded
in <raw_dir>/MANIFEST.csv with its SHA-256, size, source URL, how it got there (downloaded,
copied, or already present) and, for downloads, the UTC download date. matches_paper_copy
is True when the file's SHA-256 equals one of the copies the paper used
(data/checksums_paper.csv), False otherwise.

Fresh downloads of the dated, living datasets (Form 54 full and unique, Form 71) are saved
under their download date, e.g. Crossing_Inventory_Data_(Form_71)_-_Current_20261117.csv,
never under the name of the paper's copy. The script records those names in
<raw_dir>/raw_files.yaml, which the notebooks read through src/raildelay/config.py, so no
config change is needed. Files that already exist (the paper's copies, or an earlier
download) are kept unless --force is given.

Some sources cannot be fetched automatically; for those the script prints exact manual
instructions. The NCEI state crosswalk has no stable URL and is copied from data/derived/. It never fails silently: the exit code is non-zero if any file is missing
at the end. Several sources are living datasets that the publisher updates (Form 54,
Form 71, NARN); a fresh download will usually NOT match the paper's copy, and the
paper's numbers then cannot be expected to reproduce exactly. MANIFEST.csv says which
files match.

Standard library only, plus PyYAML through src/raildelay/config.py.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import re
import shutil
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from raildelay import load_config  # noqa: E402

SOCRATA = "https://data.transportation.gov/api/views/{id}/rows.csv?accessType=DOWNLOAD"
NCLIMGRID = "https://www.ncei.noaa.gov/data/nclimgrid-daily/access/averages/{y}/tmax-{y}{m:02d}-cty-scaled.csv"

# nClimGrid-Daily months the paper used (Jan 2016 - Jul 2026; notebook 04 uses complete years only).
NCLIMGRID_FIRST, NCLIMGRID_LAST = (2016, 1), (2026, 7)
USER_AGENT = "rail-heat-delay-model data downloader (research code)"

# Living datasets whose file names carry a date: fresh copies get the download date.
DATED = ("form54_full", "form54_unique", "form71")
RAW_FILES_NAME = "raw_files.yaml"


def dated_name(path: Path, day: str) -> Path:
    """The paper's dated file name with its date replaced by `day` (YYYYMMDD)."""
    stem = re.sub(r"_\d{8}$", "", path.stem)
    return path.with_name(f"{stem}_{day}{path.suffix}")


# key in config.yaml raw_files -> how to get it
SOURCES = {
    "form54_full": dict(
        how="http", url=SOCRATA.format(id="85tf-25kj"),
        page="https://data.transportation.gov/Railroads/Rail-Equipment-Accident-Incident-Data-Form-54-/85tf-25kj",
        note="FRA Form 6180.54, all forms (living dataset, updated daily)."),
    "form54_unique": dict(
        how="http", url=SOCRATA.format(id="byy5-w977"),
        page="https://data.transportation.gov/d/byy5-w977",
        note="FRA Form 6180.54 subset: unique train accidents, not at grade crossings (living dataset)."),
    "form71": dict(
        how="http", url=SOCRATA.format(id="m2f8-22s6"),
        page="https://data.transportation.gov/Railroads/Crossing-Inventory-Data-Form-71-Current/m2f8-22s6/about_data",
        note="FRA Form 6180.71 crossing inventory, current (living dataset; ~606 MB)."),
    "fips2020": dict(
        how="http", url="https://www2.census.gov/geo/docs/reference/codes2020/national_county2020.txt",
        page="https://www.census.gov/library/reference/code-lists/ansi.html#cou",
        note="Census 2020 county FIPS codes (pipe-delimited), saved as fips2020.txt."),
    "county_shapes": dict(
        how="http", url="https://www2.census.gov/geo/tiger/GENZ2018/shp/cb_2018_us_county_5m.zip",
        page="https://www.census.gov/geographies/mapping-files/time-series/geo/cartographic-boundary.2018.html",
        note="Census 2018 cartographic boundary file, counties, 1:5,000,000."),
    "nclimgrid_dir": dict(
        how="nclimgrid", url=NCLIMGRID,
        page="https://www.ncei.noaa.gov/products/land-based-station/nclimgrid-daily",
        note="NOAA nClimGrid-Daily county-average daily TMAX, 'scaled' (final) monthly files."),
    "narn_zip": dict(
        how="manual",
        page="https://data-usdot.opendata.arcgis.com/ (search 'North American Rail Network Lines'; "
             "item e143f436d4774402aa8cca1e663b1d24)",
        note="BTS NTAD North American Rail Network lines. The paper used the download dated 2025-07-01 "
             "(a zip holding one .geojson). The dataset has been updated since.",
        steps=["Open the page above and choose Download > GeoJSON (or the zipped download, if offered).",
               "Save the file as {dest} (keep the .zip; geopandas reads the zipped GeoJSON directly).",
               "If you save it under another name or format, set raw_files.narn_zip in config.local.yaml."]),
    "cause_codes": dict(
        how="manual",
        page="https://railroads.dot.gov/forms-guides-publications/guides/train-accident-cause-codes",
        note="FRA Guide, Appendix C: Train Accident Cause Codes. Published as an .xls; the notebooks read a CSV "
             "with columns Code, Description, Category, Title. (The page blocks scripted downloads.)",
        steps=["Download 'Appendix C - Train Accident Cause Codes.xls' from the page above in a browser.",
               "Open it in a spreadsheet program and save the cause-code sheet as CSV (UTF-8) to {dest}.",
               "Check the header row reads: Code, Description, Category, Title (notebook 01 cell 'CAUSE_PATH')."]),
    "bts_table_4_17": dict(
        how="manual",
        page="https://www.bts.gov/content/class-i-rail-freight-fuel-consumption-and-travel",
        note="BTS National Transportation Statistics, Table 4-17: Class I Rail Freight Fuel Consumption and "
             "Travel (.xlsx). Read only by tests/ for the paper's §IV-B check; the paper used table_04_17_072726.xlsx.",
        steps=["Open the page above and download the table as an Excel file.",
               "Save it as {dest}. A newer edition can revise recent years; data/checksums_paper.csv identifies "
               "the paper's copy."]),
    "ncei_fips_crosswalk": dict(
        how="committed", committed="data/derived/us-state-codes_ncei-to-fips.csv",
        page="committed in this repository (data/derived/); no stable public URL exists",
        note="NCEI state number -> Census state FIPS crosswalk (972 bytes; columns state_name, postal_code, "
             "NCEI_code, FIPS_code). Copied from the committed file."),
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f, length=1 << 20)
    tmp.replace(dest)


def nclimgrid_months():
    y, m = NCLIMGRID_FIRST
    while (y, m) <= NCLIMGRID_LAST:
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", nargs="*", choices=sorted(SOURCES), help="fetch only these inputs")
    ap.add_argument("--force", action="store_true", help="re-download files that already exist")
    ap.add_argument("--dry-run", action="store_true", help="list actions; download nothing, write nothing")
    args = ap.parse_args()

    cfg = load_config(ROOT)
    raw_dir = cfg["paths"]["raw_dir"]
    with open(ROOT / "data" / "checksums_paper.csv", encoding="utf-8") as f:
        paper_hashes = {row["sha256"] for row in csv.DictReader(f)}

    now = dt.datetime.now(dt.timezone.utc)
    today, stamp = now.strftime("%Y-%m-%d"), now.strftime("%Y%m%d")
    print(f"raw_dir: {raw_dir}  (set by {cfg['raw_dir_source']}; file names from {cfg['raw_files_source']})")

    # (key, destination, url) for every file wanted
    wanted = []
    for key, src in SOURCES.items():
        if args.only and key not in args.only:
            continue
        dest = cfg["raw"][key]
        if key in DATED and (args.force or not dest.exists()):
            dest = dated_name(dest, stamp)           # a fresh copy is named by its download date

        if src["how"] == "nclimgrid":
            wanted += [(key, dest / f"tmax-{y}{m:02d}-cty-scaled.csv", src["url"].format(y=y, m=m))
                       for y, m in nclimgrid_months()]
        else:
            wanted.append((key, dest, src.get("url")))

    failed, manual, how = [], [], {}
    for key, dest, url in wanted:
        src = SOURCES[key]
        if dest.exists() and not args.force:
            print(f"[have]   {dest.name}")
            continue

        if src["how"] == "manual":
            manual.append((key, dest))
            continue

        if src["how"] == "committed":
            print(f"[copy]   {dest.name}  <-  {src['committed']}")
            if not args.dry_run:
                try:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(ROOT / src["committed"], dest)
                    how[dest] = "copied"
                except OSError as e:
                    print(f"[FAILED] {dest.name}: {e}")
                    failed.append((key, dest, src["committed"]))
            continue

        print(f"[get]    {dest.name}  <-  {url}", flush=True)
        if args.dry_run:
            continue
        try:
            fetch(url, dest)
            how[dest] = "downloaded"
        except Exception as e:  # report and carry on; the summary fails loudly
            print(f"[FAILED] {dest.name}: {type(e).__name__}: {e}")
            failed.append((key, dest, url))

    for key, dest in manual:
        src = SOURCES[key]
        print(f"\n[MANUAL] {key}: {src['note']}\n         source: {src['page']}")
        for s in src["steps"]:
            print("         - " + s.format(dest=dest))

    for key, dest, url in failed:
        src = SOURCES[key]
        print(f"\n[MANUAL] {key}: automatic download failed. Download {url}\n"
              f"         (landing page {src['page']}) in a browser and save it as {dest}")

    if args.dry_run:
        print("\ndry run: nothing downloaded, MANIFEST.csv not written")
        return 0

    # Hash every wanted file now present and (re)write the manifest
    manifest = raw_dir / "MANIFEST.csv"
    old = {}
    if manifest.exists():
        with open(manifest, encoding="utf-8") as f:
            old = {r["file"]: r for r in csv.DictReader(f)}

    missing, differs, renamed, seen = [], [], {}, set()
    for key, dest, url in wanted:
        if not dest.exists():
            missing.append(dest)
            continue

        try:
            rel = dest.relative_to(raw_dir).as_posix()
        except ValueError:            # stored outside raw_dir (config.local.yaml override)
            rel = dest.name

        h = sha256(dest)
        prev = old.get(rel, {})
        if dest in how:                                   # fetched or copied in this run
            status, downloaded = how[dest], today if how[dest] == "downloaded" else ""
        elif prev.get("sha256") == h:                     # unchanged since an earlier run
            status, downloaded = prev.get("status") or "present", prev.get("downloaded_utc", "")
        else:                                             # placed by hand or through config.local.yaml
            status, downloaded = "present", ""

        match = h in paper_hashes
        if not match:
            differs.append(rel)
        if key in DATED and dest != cfg["raw"][key] and dest.is_relative_to(raw_dir):
            renamed[key] = rel

        seen.add(rel)
        old[rel] = {"file": rel, "sha256": h, "bytes": dest.stat().st_size, "status": status,
                    "downloaded_utc": downloaded,
                    "source": url or SOURCES[key].get("committed") or SOURCES[key]["page"],
                    "matches_paper_copy": str(match)}

    # rows of earlier runs whose file is gone (renamed or deleted) are dropped
    old = {k: v for k, v in old.items() if k in seen or (raw_dir / k).exists()}

    raw_dir.mkdir(parents=True, exist_ok=True)
    with open(manifest, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["file", "sha256", "bytes", "status", "downloaded_utc", "source",
                                          "matches_paper_copy"], lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(sorted(old.values(), key=lambda r: r["file"]))
    print(f"\nwrote {manifest} ({len(old)} files)")

    if renamed:   # tell the notebooks the download-dated names (src/raildelay/config.py reads this file)
        import yaml
        rf = raw_dir / RAW_FILES_NAME
        listed = {}
        if rf.exists():
            with open(rf, encoding="utf-8") as f:
                listed = (yaml.safe_load(f) or {}).get("raw_files") or {}
        listed.update(renamed)

        with open(rf, "w", encoding="utf-8", newline="") as f:
            f.write("# Written by data/download_data.py: raw inputs saved under their download date.\n"
                    "# src/raildelay/config.py reads it; config.local.yaml entries still take precedence.\n")
            yaml.safe_dump({"raw_files": dict(sorted(listed.items()))}, f, sort_keys=False, allow_unicode=True)
        print(f"wrote {rf} ({', '.join(f'{k} -> {Path(v).name}' for k, v in sorted(renamed.items()))})")

    if differs:
        print(f"!! {len(differs)} file(s) differ from the copy the paper used; results may not match the paper:")
        for r in differs[:20]:
            print("   ", r)

    if missing:
        print(f"!! {len(missing)} file(s) still missing:")
        for p in missing[:20]:
            print("   ", p)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
