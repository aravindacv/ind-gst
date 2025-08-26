# global_registry.py
# Country registry for VAT/Tax ID format checks (regex-based), plus router helpers.
# Flat-import version (no packages); compatible with Streamlit single-folder apps.

from __future__ import annotations
import re
import typing as t
import pandas as pd
from base import clean_series, normalize_id

Rule = t.Dict[str, t.Any]
Registry = t.Dict[str, Rule]

# Minimal-yet-practical baseline patterns (expandable).
# Keys are ISO-2 country codes in UPPERCASE.
REGISTRY: Registry = {
    # --- India (handled specially in app via in_gstin.py for checksum) ---
    "IN": {
        "name": "India GSTIN",
        "pattern": re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]Z[0-9A-Z]$"),
        "note": "Use dedicated GSTIN validator with checksum.",
    },

    # --- EU / EEA examples ---
    "DE": {"name": "Germany VAT", "pattern": re.compile(r"^DE[0-9]{9}$"), "note": "DE + 9 digits"},
    "FR": {"name": "France VAT",  "pattern": re.compile(r"^FR[A-HJ-NP-Z0-9]{2}[0-9]{9}$"), "note": "FR + 2-key + 9 digits"},
    "GB": {"name": "UK VAT",      "pattern": re.compile(r"^GB([0-9]{9}|[0-9]{12}|(GD|HA)[0-9]{3})$"), "note": "GB + 9/12 digits or GD/HA + 3"},
    "IE": {"name": "Ireland VAT", "pattern": re.compile(r"^IE[0-9]{7}[A-W][A-I]?$"), "note": "IE + 7 digits + 1–2 letters"},
    "IT": {"name": "Italy VAT",   "pattern": re.compile(r"^IT[0-9]{11}$"), "note": "IT + 11 digits"},
    "ES": {"name": "Spain VAT",   "pattern": re.compile(r"^ES[A-Z0-9][0-9]{7}[A-Z0-9]$"), "note": "ES + mixed 9 chars"},
    "NL": {"name": "Netherlands VAT", "pattern": re.compile(r"^NL[0-9]{9}B[0-9]{2}$"), "note": "NL + 9 digits + B + 2 digits"},
    "PL": {"name": "Poland VAT (NIP)", "pattern": re.compile(r"^PL[0-9]{10}$"), "note": "PL + 10 digits"},
    "PT": {"name": "Portugal VAT", "pattern": re.compile(r"^PT[0-9]{9}$"), "note": "PT + 9 digits"},
    "SE": {"name": "Sweden VAT",   "pattern": re.compile(r"^SE[0-9]{10}01$"), "note": "SE + 12 digits ending 01"},
    "DK": {"name": "Denmark VAT",  "pattern": re.compile(r"^DK[0-9]{8}$"), "note": "DK + 8 digits"},
    "NO": {"name": "Norway VAT",   "pattern": re.compile(r"^NO[0-9]{9}MVA$"), "note": "NO + 9 digits + MVA"},
    "FI": {"name": "Finland VAT",  "pattern": re.compile(r"^FI[0-9]{8}$"), "note": "FI + 8 digits"},
    "AT": {"name": "Austria VAT",  "pattern": re.compile(r"^ATU[0-9]{8}$"), "note": "ATU + 8 digits"},
    "BE": {"name": "Belgium VAT",  "pattern": re.compile(r"^BE0?[0-9]{9}$"), "note": "BE + 10 digits (often leading 0)"},
    "LU": {"name": "Luxembourg VAT", "pattern": re.compile(r"^LU[0-9]{8}$"), "note": "LU + 8 digits"},
    "CZ": {"name": "Czech VAT",    "pattern": re.compile(r"^CZ[0-9]{8,10}$"), "note": "CZ + 8–10 digits"},
    "SK": {"name": "Slovakia VAT", "pattern": re.compile(r"^SK[0-9]{10}$"), "note": "SK + 10 digits"},
    "HU": {"name": "Hungary VAT",  "pattern": re.compile(r"^HU[0-9]{8}$"), "note": "HU + 8 digits"},
    "RO": {"name": "Romania VAT",  "pattern": re.compile(r"^RO[0-9]{2,10}$"), "note": "RO + 2–10 digits"},
    "BG": {"name": "Bulgaria VAT", "pattern": re.compile(r"^BG[0-9]{9,10}$"), "note": "BG + 9/10 digits"},
    "GR": {"name": "Greece VAT",   "pattern": re.compile(r"^(EL|GR)[0-9]{9}$"), "note": "EL/GR + 9 digits"},
    "LT": {"name": "Lithuania VAT","pattern": re.compile(r"^LT([0-9]{9}|[0-9]{12})$"), "note": "LT + 9 or 12 digits"},
    "LV": {"name": "Latvia VAT",   "pattern": re.compile(r"^LV[0-9]{11}$"), "note": "LV + 11 digits"},
    "EE": {"name": "Estonia VAT",  "pattern": re.compile(r"^EE[0-9]{9}$"), "note": "EE + 9 digits"},

    # --- Others ---
    "CH": {"name": "Switzerland VAT", "pattern": re.compile(r"^CHE[0-9]{9}(?:TVA|MWST|IVA)?$"), "note": "CHE + 9 digits (+ TVA/MWST/IVA)"},
    "AU": {"name": "Australia ABN",   "pattern": re.compile(r"^[0-9]{11}$"), "note": "11 digits (ABN)"},
    "CA": {"name": "Canada BN",       "pattern": re.compile(r"^[0-9]{9}(?:RT[0-9]{4})?$"), "note": "9 digits (+ RT0001)"},
    "US": {"name": "US EIN",          "pattern": re.compile(r"^[0-9]{2}-[0-9]{7}$"), "note": "EIN format 12-3456789"},
}

def _safe_match(pattern: re.Pattern, text: str) -> bool:
    """Safe regex match returning False on any unexpected error."""
    try:
        return bool(pattern.match(text))
    except Exception:
        return False

def registry_check(country: str, tax_id: str) -> tuple[str, bool]:
    """
    Quick single-value check using REGISTRY.
    Returns (rule_name, format_ok). For 'IN', this is only a precheck;
    app should use the GSTIN validator (checksum) for final verdict.
    """
    c = (country or "").upper()
    tid = normalize_id(tax_id)
    rule = REGISTRY.get(c)
    if not rule:
        return ("UNKNOWN_PATTERN", False)
    ok = _safe_match(rule["pattern"], tid)
    return (rule["name"], ok)

def format_check_series(country_series: pd.Series, id_series: pd.Series) -> pd.DataFrame:
    """
    Vectorized helper applying registry regex by country.
    Output columns:
      - rule_name: str
      - format_ok: bool
    Note: 'IN' is only a regex precheck; true GSTIN validity needs checksum (handled elsewhere).
    """
    c = country_series.fillna("").astype(str).str.upper()
    t = clean_series(id_series)
    names: list[str] = []
    oks: list[bool] = []
    # iterate lists for predictable order and clear logic
    for cc, tax in zip(c.tolist(), t.tolist()):
        rule = REGISTRY.get(cc)
        if rule is None:
            names.append("UNKNOWN_PATTERN")
            oks.append(False)
        else:
            names.append(rule["name"])
            oks.append(_safe_match(rule["pattern"], tax))
    return pd.DataFrame({"rule_name": names, "format_ok": oks})

# ---------------- Convenience helpers ----------------

def list_supported_countries() -> list[str]:
    """Return a sorted list of ISO-2 country codes present in the registry."""
    return sorted(REGISTRY.keys())

def add_or_update_rule(
    iso2: str,
    pattern: t.Union[str, re.Pattern],
    name: str,
    note: str = "",
) -> None:
    """
    Add or update a country rule at runtime.
    Example:
        add_or_update_rule("NZ", r"^NZ[0-9]{8}$", "New Zealand GST", "8 digits")
    """
    code = (iso2 or "").upper()
    if not code or len(code) != 2:
        raise ValueError("iso2 must be a 2-letter country code")
    pat = re.compile(pattern) if isinstance(pattern, str) else pattern
    REGISTRY[code] = {"name": name, "pattern": pat, "note": note}
