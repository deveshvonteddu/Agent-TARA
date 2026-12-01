"""Validation shared by the two vulnerability feeds."""
import re

CVE_ID_PATTERN = re.compile(r"CVE-[0-9]{4}-[0-9]{4,19}", re.IGNORECASE | re.ASCII)


def normalize_cve_id(value: str) -> str:
    if not isinstance(value, str) or not CVE_ID_PATTERN.fullmatch(value):
        raise ValueError("Invalid CVE identifier")
    return value.upper()
