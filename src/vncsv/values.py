"""Normalise number and date columns. Ambiguous columns are reported, never guessed."""

from __future__ import annotations

import re
from datetime import date

_CURRENCY = re.compile(r"\s*(?:₫|đ|vnđ|vnd|đồng)$", re.IGNORECASE)
_PLAIN = re.compile(r"[+-]?\d+")
_DATE = re.compile(r"(\d{1,2})([/.-])(\d{1,2})\2(\d{4})")


def _number_re(group: str, decimal: str) -> re.Pattern[str]:
    g, d = re.escape(group), re.escape(decimal)
    # A grouped number cannot start with 0, which keeps IDs such as 012.345.678 as text.
    return re.compile(rf"[+-]?(?:[1-9]\d{{0,2}}(?:{g}\d{{3}})+|\d+)(?:{d}\d+)?")


_VN, _EN = _number_re(".", ","), _number_re(",", ".")
_AMBIGUOUS = re.compile(r"[+-]?[1-9]\d{0,2}[.,]\d{3}")
_MISSING = {"", "-", "–", "—", "n/a", "#n/a", "na", "nan", "null", "none"}
# Dotted IP addresses and +84 phone numbers can look exactly like grouped numbers.
_IDENTIFIER = re.compile(r"[12]?\d?\d(?:\.(?:1\d\d|2[0-4]\d|25[0-5])){3}|84\.[35789]\d\d\.\d{3}\.\d{3}")


def _is_missing(value: str) -> bool:
    return value.strip().lower() in _MISSING


def _to_plain(value: str, group: str, decimal: str) -> str:
    return value.replace(group, "").replace(decimal, ".")


def fix_numbers(values: list[str], assume_vn: bool = False) -> tuple[list[str], str]:
    """Return (values, status).

    status is "" (nothing to do), "converted", "ambiguous", "identifier" or "mixed" (most
    cells are numbers that need converting, but some cells do not fit).
    """
    cells = ["" if _is_missing(v) else _CURRENCY.sub("", v.strip()) for v in values]
    filled = [c for c in cells if c]
    if not filled or any(len(c) > 1 and c.isdigit() and c[0] == "0" for c in filled):
        return values, ""  # leading zeros mean codes, not quantities
    vn = all(_VN.fullmatch(c) for c in filled)
    en = all(_EN.fullmatch(c) for c in filled)
    if all(_IDENTIFIER.fullmatch(c) for c in filled) and not assume_vn:
        return values, "identifier"
    if vn and en:
        unclear = [c for c in filled if _AMBIGUOUS.fullmatch(c)]
        if unclear:
            # The dong has no decimals in practice, so in "1.234 đ" the mark groups thousands.
            dong = any(c and _CURRENCY.search(v.strip()) for c, v in zip(cells, values))
            marks = {mark for c in unclear for mark in ".," if mark in c}
            if dong and len(marks) == 1:
                vn = marks == {"."}
            elif not assume_vn:
                return values, "ambiguous"
        elif not all(_PLAIN.fullmatch(c) for c in filled):
            return values, ""
    if not vn and not en:
        good = [c for c in filled if _VN.fullmatch(c) or _EN.fullmatch(c)]
        if len(good) == len(filled):
            return values, "mixed"  # both 1.234,5 and 1,234.5 style numbers
        if 2 * len(good) > len(filled) and fix_numbers(good)[1]:
            return values, "mixed"
        return values, ""
    out = [_to_plain(c, ".", ",") if vn else _to_plain(c, ",", ".") for c in cells]
    out = [o if o else v for o, v in zip(out, values)]
    return (out, "converted") if out != values else (values, "")


def fix_dates(values: list[str], assume_vn: bool = False) -> tuple[list[str], str]:
    """Rewrite d/m/yyyy (or clearly m/d/yyyy) columns as ISO dates."""
    matches = [_DATE.fullmatch(v.strip()) for v in values]
    if not any(matches):
        return values, ""
    odd = sum(not m and not _is_missing(v) for v, m in zip(values, matches))
    if odd:
        return values, "mixed" if odd < sum(map(bool, matches)) else ""
    pairs = [(int(m[1]), int(m[3])) for m in matches if m]
    day_first = any(a > 12 for a, _ in pairs)
    month_first = any(b > 12 for _, b in pairs)
    if day_first and month_first:
        return values, "ambiguous"
    if not day_first and not month_first:
        if not assume_vn and any(a != b for a, b in pairs):
            return values, "ambiguous"
    out = []
    for value, m in zip(values, matches):
        if not m:
            out.append(value)
            continue
        day, month = (m[3], m[1]) if month_first else (m[1], m[3])
        try:
            out.append(date(int(m[4]), int(month), int(day)).isoformat())
        except ValueError:  # e.g. 31/02/2024: leave the whole column for a human
            return values, "invalid"
    return out, "converted"
