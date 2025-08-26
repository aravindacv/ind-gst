# tests/test_gstin.py
# Minimal unit tests for GSTIN normalization and checksum computation.

from __future__ import annotations
from validators.in_gstin import gstin_expected_check_char, validate_single_gstin
from validators.base import normalize_id

def test_normalize_id():
    assert normalize_id("  ab cd 123 ") == "ABCD123"
    assert normalize_id(None) == ""
    assert normalize_id("   ") == ""

def test_gstin_checksum_roundtrip():
    # Construct a body with:
    #  - state code "27"
    #  - PAN-like "ABCDE1234F" (positions 3..12)
    #  - entity "1" (13th)
    #  - 'Z' (14th)
    body14 = "27ABCDE1234F1Z"
    check = gstin_expected_check_char(body14 + "X")  # trailing char ignored in helper
    candidate = body14 + check
    res = validate_single_gstin(candidate)
    assert res["format_ok"] is True
    assert res["checksum_ok"] is True

def test_gstin_checksum_negative():
    body14 = "27ABCDE1234F1Z"
    check = gstin_expected_check_char(body14 + "X")
    # Flip last char (make it invalid)
    bad_last = "0" if check != "0" else "1"
    bad = body14 + bad_last
    res = validate_single_gstin(bad)
    assert res["format_ok"] in (True, False)  # format may be true
    assert res["checksum_ok"] is False
