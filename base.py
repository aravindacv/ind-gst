# validators/base.py
# Core normalization and quality-signal utilities (DB-agnostic, pure Python).

from __future__ import annotations
import re
import typing as t
import pandas as pd

ALPHANUM = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
CHAR_TO_VAL = {c: i for i, c in enumerate(ALPHANUM)}

_WORD = re.compile(r"\S+")

def normalize_id(value: t.Any) -> str:
    """
    Convert to string, strip leading/trailing spaces, remove internal whitespace,
    and uppercase. Returns "" for None / NaN-like inputs.
    """
    if value is None:
        return ""
    s = str(value)
    if s.strip() == "" or s.lower() == "nan":
        return ""
    # remove all whitespace sequences
    s = "".join(_WORD.findall(s))
    return s.upper()

def clean_series(series: pd.Series) -> pd.Series:
    """Vectorized normalization for a Series of IDs."""
    return series.apply(normalize_id)

def has_adjacent_repetition(s: str, min_run: int = 3) -> bool:
    """True if any character repeats consecutively at least min_run times."""
    if not s or min_run <= 1:
        return False
    run = 1
    for i in range(1, len(s)):
        if s[i] == s[i - 1]:
            run += 1
            if run >= min_run:
                return True
        else:
            run = 1
    return False

def _has_sequential_run(seq: str, min_run: int = 3, alphabet: str = ALPHANUM, casefold: bool = True) -> bool:
    """Generic ascending/descending sequential run detector over a given alphabet."""
    if casefold:
        seq = seq.upper()
    if len(seq) < min_run:
        return False
    idx = {c: i for i, c in enumerate(alphabet)}
    # walk contiguous positions
    run_up = run_down = 1
    for i in range(1, len(seq)):
        if seq[i] not in idx or seq[i - 1] not in idx:
            run_up = run_down = 1
            continue
        cur, prev = idx[seq[i]], idx[seq[i - 1]]
        if cur == prev + 1:
            run_up += 1
            run_down = 1
        elif cur == prev - 1:
            run_down += 1
            run_up = 1
        else:
            run_up = run_down = 1
        if run_up >= min_run or run_down >= min_run:
            return True
    return False

def has_sequential_letters(s: str, min_run: int = 3) -> bool:
    """True if a letters-only subsequence has ascending/descending runs of length >= min_run."""
    letters = "".join(ch for ch in s.upper() if "A" <= ch <= "Z")
    return _has_sequential_run(letters, min_run=min_run, alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZ")

def has_sequential_digits(s: str, min_run: int = 3) -> bool:
    """True if a digits-only subsequence has ascending/descending runs of length >= min_run."""
    digits = "".join(ch for ch in s if ch.isdigit())
    return _has_sequential_run(digits, min_run=min_run, alphabet="0123456789", casefold=False)

def primary_category(
    is_missing: bool,
    format_ok: bool,
    checksum_ok: t.Optional[bool],
    rep: bool,
    seq: bool,
) -> str:
    """
    Choose a single category with precedence:
    MISSING → INVALID_FORMAT → CHECKSUM_FAIL → SUSPICIOUS_REPETITION → SUSPICIOUS_SEQUENCE → VALID
    """
    if is_missing:
        return "MISSING"
    if not format_ok:
        return "INVALID_FORMAT"
    if checksum_ok is False:
        return "CHECKSUM_FAIL"
    if rep:
        return "SUSPICIOUS_REPETITION"
    if seq:
        return "SUSPICIOUS_SEQUENCE"
    return "VALID"

def add_quality_flags(df: pd.DataFrame, col_clean: str, prefix: str = "q_") -> pd.DataFrame:
    """
    Add boolean quality flags: adjacent repetition and sequential runs, using column col_clean.
    Returns a new DataFrame (copy).
    """
    out = df.copy()
    out[f"{prefix}adjacent_repetition"] = out[col_clean].astype(str).apply(has_adjacent_repetition)
    out[f"{prefix}sequential_letters"] = out[col_clean].astype(str).apply(has_sequential_letters)
    out[f"{prefix}sequential_digits"] = out[col_clean].astype(str).apply(has_sequential_digits)
    # convenience OR
    out[f"{prefix}sequential_any"] = out[f"{prefix}sequential_letters"] | out[f"{prefix}sequential_digits"]
    return out
