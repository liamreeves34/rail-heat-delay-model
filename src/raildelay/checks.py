"""Small fail-loudly helpers for the notebooks: every dropped row is counted and printed."""

from __future__ import annotations

import csv
import hashlib
from functools import lru_cache
from pathlib import Path

import pandas as pd


def check_fips5(s: pd.Series, what: str, allow_missing: bool = False) -> None:
    """Assert that county codes are five-character, zero-padded digit strings.

    Args:
        s: county FIPS codes (state + county), as strings.
        what: label for the error message.
        allow_missing: if True, missing values are skipped (and counted in the message).

    Raises:
        AssertionError naming up to five offending values.
    """
    if not allow_missing:
        assert not s.isna().any(), f"{what}: {int(s.isna().sum())} missing FIPS codes"
    v = s.dropna().astype(str)
    bad = v[~v.str.fullmatch(r"\d{5}")]
    assert bad.empty, f"{what}: {len(bad)} FIPS codes are not 5-digit strings, e.g. {bad.unique()[:5].tolist()}"


def drop_rows(df: pd.DataFrame, mask, reason: str) -> pd.DataFrame:
    """Drop the rows where ``mask`` is True, printing how many and why.

    Args:
        df: the frame.
        mask: boolean Series aligned with df (True = drop).
        reason: printed explanation.

    Returns:
        df without those rows (a copy).
    """
    mask = pd.Series(mask, index=df.index).astype(bool)
    print(f"  dropped {int(mask.sum()):,} of {len(df):,} rows: {reason}")
    return df[~mask].copy()


@lru_cache(maxsize=None)
def _paper_checksums(root: str) -> frozenset:
    with open(Path(root) / "data" / "checksums_paper.csv", encoding="utf-8") as f:
        return frozenset(r["sha256"] for r in csv.DictReader(f))


def sha256_file(path) -> str:
    """SHA-256 of a file, read in 1 MB chunks."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def matches_paper_copy(path, cfg: dict) -> bool:
    """True if the file at ``path`` is byte-identical to one of the copies the paper used
    (``data/checksums_paper.csv``). Checks tied to the paper's data vintage run only then."""
    return sha256_file(path) in _paper_checksums(str(cfg["root"]))
