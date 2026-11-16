"""Small fail-loudly helpers for the notebooks: every dropped row is counted and printed."""
from __future__ import annotations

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
