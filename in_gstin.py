# in_gstin.py (flat import version)
from __future__ import annotations
import re
import typing as t
import pandas as pd
from base import ALPHANUM, CHAR_TO_VAL, clean_series, normalize_id

"""
Public API (unchanged):
- STATE_CODE_MAP (dict)
- GSTIN_REGEX (re.Pattern)
- gstin_expected_check_char(gstin: str) -> str
- validate_single_gstin(gstin: str) -> dict
- validate_gstin_series(series: pd.Series) -> pd.DataFrame

Additions:
- VALID_STATE_CODES (set[str])
- compute_check_char(body14: str) -> str   # alias for checksum helper
- pan_slice(gstin: str) -> dict            # convenience: returns PAN parts from positions 3..12
"""

# Strict precheck for structure; checksum is verified separately.
GSTIN_REGEX = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]Z[0-9A-Z]$")

# State codes (includes 97 Other Territory, 38 Ladakh)
STATE_CODE_MAP: dict[str, str] = {
    "01": "Jammu & Kashmir",
    "02": "Himachal Pradesh",
    "03": "Punjab",
    "04": "Chandigarh",
    "05": "Uttarakhand",
    "06": "Haryana",
    "07": "Delhi",
    "08": "Rajasthan",
    "09": "Uttar Pradesh",
    "10": "Bihar",
    "11": "Sikkim",
    "12": "Arunachal Pradesh",
    "13": "Nagaland",
    "14": "Manipur",
    "15": "Mizoram",
    "16": "Tripura",
    "17": "Meghalaya",
    "18": "Assam",
    "19": "West Bengal",
    "20": "Jharkhand",
    "21": "Odisha",
    "22": "Chhattisgarh",
    "23": "Madhya Pradesh",
    "24": "Gujarat",
    "25": "Daman & Diu",
    "26": "Dadra & Nagar Haveli and Daman & Diu",
    "27": "Maharashtra",
    "28": "Andhra Pradesh (Old)",
    "29": "Karnataka",
    "30": "Goa",
    "31": "Lakshadweep",
    "32": "Kerala",
    "33": "Tamil Nadu",
    "34": "Puducherry",
    "35": "Andaman & Nicobar Islands",
    "36": "Telangana",
    "37": "Andhra Pradesh",
    "38": "Ladakh",
    "97": "Other Territory",
}
VALID_STATE_CODES: set[str] = set(STATE_CODE_MAP.keys())

# ---------- Helpers ----------

def _luhn_mod36_check_char(body14: str) -> str:
    """
    Compute GSTIN check character for the first 14 chars using Luhn mod-36.
    - Map 0-9,A-Z -> 0..35
    - Multiply alternating by 1,2 (left→right)
    - Sum base-36 “digits”: (v // 36) + (v % 36)
    - check = (36 - (sum % 36)) % 36
    """
    assert len(body14) == 14, "GSTIN body must be 14 characters"
    s = body14.upper()
    total = 0
    for i, ch in enumerate(s):
        val = CHAR_TO_VAL.get(ch, 0)  # unknown chars treated as 0 → will fail checksum
        factor = 1 if (i % 2 == 0) else 2
        addend = val * factor
        addend = (addend // 36) + (addend % 36)
        total += addend
    remainder = total % 36
    check_val = (36 - remainder) % 36
    return ALPHANUM[check_val]

def compute_check_char(body14: str) -> str:
    """Public alias for the checksum helper (useful in tests or tooling)."""
    return _luhn_mod36_check_char(body14)

def gstin_expected_check_char(gstin: str) -> str:
    """
    Return the expected 15th character for a GSTIN candidate after normalization.
    If input has <14 chars post-clean, returns "".
    """
    s = normalize_id(gstin)
    if len(s) < 14:
        return ""
    return _luhn_mod36_check_char(s[:14])

def pan_slice(gstin: str) -> dict:
    """
    Return the embedded PAN parts from a normalized GSTIN (positions 3..12):
      - pan5: 5 letters
      - pan_num4: 4 digits
      - pan_last: 1 letter
    If GSTIN is too short, returns empty strings.
    """
    s = normalize_id(gstin)
    if len(s) < 12:
        return {"pan5": "", "pan_num4": "", "pan_last": ""}
    return {
        "pan5": s[2:7],
        "pan_num4": s[7:11],
        "pan_last": s[11:12],
    }

# ---------- Validation ----------

def validate_single_gstin(gstin: str) -> dict:
    """
    Validate a single GSTIN, returning a structured dict:
    {
      'gstin': str (normalized),
      'format_ok': bool,
      'checksum_ok': bool | None,
      'state_code': str,
      'state_name': str,
      'entity_code': str,
      'reason': str  # '', or one of: MISSING | REGEX_FAIL | STATE_CODE_INVALID | CHECKSUM_MISMATCH
    }
    """
    norm = normalize_id(gstin)
    out: dict[str, t.Any] = {
        "gstin": norm,
        "format_ok": False,
        "checksum_ok": None,
        "state_code": "",
        "state_name": "",
        "entity_code": "",
        "reason": "",
    }

    if norm == "":
        out["reason"] = "MISSING"
        return out

    # Structure precheck (length/char classes & mandatory 'Z' at 14th)
    if not GSTIN_REGEX.match(norm):
        out["reason"] = "REGEX_FAIL"
        return out

    # State validation
    stc = norm[:2]
    out["state_code"] = stc
    out["state_name"] = STATE_CODE_MAP.get(stc, "")
    if stc not in VALID_STATE_CODES:
        out["reason"] = "STATE_CODE_INVALID"
        return out

    # Entity code (13th)
    out["entity_code"] = norm[12]
    out["format_ok"] = True

    # Checksum (15th)
    expected = _luhn_mod36_check_char(norm[:14])
    actual = norm[14]
    out["checksum_ok"] = (expected == actual)
    if not out["checksum_ok"]:
        out["reason"] = "CHECKSUM_MISMATCH"

    return out

def validate_gstin_series(series: pd.Series) -> pd.DataFrame:
    """
    Vectorized validation over a Series of GSTIN-like values.
    Returns a DataFrame with columns:
      ['gstin','format_ok','checksum_ok','state_code','state_name','entity_code','reason']
    """
    s = clean_series(series)
    rows = [validate_single_gstin(x) for x in s.tolist()]
    return pd.DataFrame(rows)
