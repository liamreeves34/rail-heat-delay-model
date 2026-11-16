"""County base-speed conventions rebuilt from the Form 71 crossing records (paper §IV-B, §VI).

The paper's base speed S_o is the county median of crossing maximum timetable speeds, built by
notebook 02. Notebook 04 cell 6h (and ``base_speed.convention: maximum`` in config.yaml) rebuild
other conventions from the same file, most importantly the county maximum used by Chinowsky
et al. (2019).
"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pandas as pd

# Every convention this module can build. "median (paper)" is the reference and is always returned.
CONVENTIONS = ("median (paper)", "90th percentile", "maximum (Chinowsky)", "train-weighted median")

_NEED = ["Crossing ID", "Revision Date", "State Code", "County Code", "Maximum Timetable Speed",
         "Total Daylight Thru Trains", "Total Nighttime Thru Trains", "Reason Description", "Crossing Position"]


def _wmedian(d: pd.DataFrame) -> float:
    """Train-weighted median speed of one county's crossings (mph); NaN if no crossing has trains."""
    d = d[d["trains"] > 0].sort_values("speed")
    if d.empty:
        return np.nan
    c = d["trains"].cumsum()
    return d["speed"].iloc[int(np.searchsorted(c.to_numpy(), c.iloc[-1] / 2))]


def county_speed_conventions(f71_path, era_fips: dict, S_o_median: pd.Series, conventions) -> dict:
    """Rebuild county base speeds under several conventions from the Form 71 file.

    Steps: latest revision per crossing; open crossings (no "closed" reason); the crossing set
    (open / at grade / highway / with trains) whose county median best reproduces the paper's
    S_o is used for every convention, so only the statistic changes. Zero speeds are excluded
    from the rebuilt conventions (they are kept in the paper's median, see README limitations).

    Args:
        f71_path: the Form 71 CSV (config ``raw_files.form71``).
        era_fips: retired -> current county FIPS remap (config ``fips_remap``).
        S_o_median: the paper's county median speed, mph, indexed by 5-digit FIPS (the analysis
            universe of notebook 04).
        conventions: names from CONVENTIONS to build besides "median (paper)".

    Returns:
        dict convention -> Series of mph indexed like S_o_median. A county with no usable
        crossing for a convention falls back to its median (counts printed); every value is
        clipped below at the smallest median in the universe.
    """
    unknown = [c for c in conventions if c not in CONVENTIONS]
    assert not unknown, f"unknown base-speed conventions {unknown}; choose from {CONVENTIONS}"
    f71_path = Path(f71_path)
    assert f71_path.is_file(), f"Form 71 file not found: {f71_path} (see data/README.md)"
    print(f"Form 71 file: {f71_path.name} ({f71_path.stat().st_size / 1e6:,.0f} MB); reading ...", flush=True)
    hdr = [c.strip() for c in pd.read_csv(f71_path, nrows=0).columns]
    missing = [c for c in _NEED if c not in hdr]
    assert not missing, f"not found: {missing} | similar: {[c for c in hdr if any(w in c for w in ('Speed', 'Thru', 'Reason', 'Position'))]}"
    t0 = time.time()
    x = pd.read_csv(f71_path, dtype=str, usecols=lambda c: c.strip() in _NEED + ["Crossing Purpose"])
    print(f"read {len(x):,} rows in {time.time() - t0:.0f} s", flush=True)
    x.columns = x.columns.str.strip()
    num = lambda c: pd.to_numeric(x[c], errors="coerce")
    # County Code is already state + county; codes that are not numbers become "<NA>" and match no county
    x["fips"] = num("County Code").astype("Int64").astype(str).str.zfill(5).replace(era_fips)
    x["speed"] = num("Maximum Timetable Speed")
    # Missing thru-train fields count as 0 trains: they only route crossings into the "with trains"
    # sets and weight the train-weighted median.
    x["trains"] = num("Total Daylight Thru Trains").fillna(0) + num("Total Nighttime Thru Trains").fillna(0)
    x["rev"] = pd.to_datetime(x["Revision Date"], errors="coerce")
    # Latest revision per crossing; on a tied date keep the filing that comes first in the file
    # (the same fixed rule as notebook 02).
    x["_file_row"] = np.arange(len(x))
    x = (x.sort_values(["rev", "_file_row"], ascending=[True, False])
          .drop_duplicates("Crossing ID", keep="last").drop(columns="_file_row"))
    open_ = ~x["Reason Description"].fillna("").str.contains("clos", case=False)
    grade = x["Crossing Position"].fillna("").str.contains("grade", case=False)

    # Which crossing set reproduces the paper's median? Use that set for every convention.
    sets = {"open": open_, "open, at grade": open_ & grade,
            "open, with trains": open_ & (x["trains"] > 0), "open, at grade, with trains": open_ & grade & (x["trains"] > 0)}
    if "Crossing Purpose" in x:   # the proxy's notes describe "open highway crossings"
        hwy = x["Crossing Purpose"].fillna("").str.contains("highway", case=False)
        sets.update({"open highway": open_ & hwy, "open highway, at grade": open_ & hwy & grade,
                     "open highway, with trains": open_ & hwy & (x["trains"] > 0)})
    idx = S_o_median.index
    match = {k: (x[m].groupby("fips")["speed"].median().reindex(idx) - S_o_median).abs().le(0.5).mean()
             for k, m in sets.items()}
    best = max(match, key=match.get)
    print("rebuilt median matches the proxy's in:", {k: f"{v:.1%}" for k, v in match.items()}, "-> using", repr(best))
    if match[best] < 0.9:
        print("!! under 90% match: the proxy used a different crossing set; send this output before using the numbers")
    xs = x[sets[best]]
    g = xs[xs["speed"] > 0].groupby("fips")
    build = {"90th percentile": lambda: g["speed"].quantile(0.9).reindex(idx),
             "maximum (Chinowsky)": lambda: g["speed"].max().reindex(idx),
             "train-weighted median": lambda: g[["speed", "trains"]].apply(_wmedian).reindex(idx)}
    conv = {"median (paper)": S_o_median}
    for k in CONVENTIONS[1:]:
        if k in conventions:
            conv[k] = build[k]()
    for k in list(conv)[1:]:
        print(f"  {k:22s}: {int(conv[k].isna().sum())} counties fall back to the median")
        conv[k] = conv[k].fillna(S_o_median).clip(lower=S_o_median.min())
    return conv
