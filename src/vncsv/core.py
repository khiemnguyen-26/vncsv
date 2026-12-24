"""Read, clean and write CSV files."""

from __future__ import annotations

import csv
import io
import re
import unicodedata
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from .text import CONVERTERS, convert_cell, detect, is_unicode, share_valid
from .values import fix_dates, fix_numbers

Rows = list[list[str]]


@dataclass
class Report:
    """What was found and changed."""

    encoding: str = "utf-8"
    text: str = "unicode"
    cells_changed: int = 0
    numbers: list[str] = field(default_factory=list)
    dates: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def has_findings(self) -> bool:
        return bool(
            self.encoding not in ("utf-8", "utf-8-sig") or self.cells_changed
            or self.numbers or self.dates or self.warnings
        )


def _utf16_without_bom(data: bytes) -> str | None:
    """Recognise UTF-16 by the zero byte in every ASCII character."""
    if len(data) % 2 or b"\0" not in data:
        return None
    pairs = len(data) / 2
    low, high = data[::2].count(0) / pairs, data[1::2].count(0) / pairs
    for name, zeros, others in (("utf-16-le", high, low), ("utf-16-be", low, high)):
        if zeros >= 0.3 and others <= 0.05:
            try:
                data.decode(name)
                return name
            except UnicodeDecodeError:
                return None
    return None


def decode(data: bytes) -> tuple[str, str]:
    """Decode bytes and return (text, encoding)."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16"), "utf-16"
    if data.startswith(b"\xef\xbb\xbf"):
        return data.decode("utf-8-sig"), "utf-8-sig"
    if encoding := _utf16_without_bom(data):
        return data.decode(encoding), encoding
    try:
        return data.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        pass
    # cp1258 is what Vietnamese Windows calls ANSI. Legacy fonts are cp1252 bytes.
    try:
        text = unicodedata.normalize("NFC", data.decode("cp1258"))
        if share_valid([text]) >= 0.6:
            return text, "cp1258"
    except UnicodeDecodeError:
        pass
    try:
        return data.decode("cp1252"), "cp1252"
    except UnicodeDecodeError:
        return data.decode("latin-1"), "latin-1"


@contextmanager
def _long_fields() -> Iterator[None]:
    """Lift the csv module's limit of 131,072 characters per field."""
    previous = csv.field_size_limit(2**31 - 1)
    try:
        yield
    finally:
        csv.field_size_limit(previous)


def _delimiter(text: str) -> str:
    """Pick the delimiter that splits the first rows into the most consistent columns."""
    def quality(delimiter: str) -> tuple[float, bool, int]:
        reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
        rows = [row for _, row in zip(range(50), reader) if row]
        widths = [len(row) for row in rows]
        prose = all(
            row[1].startswith(" ") or len(row) == 2 and (row[0] + row[1]).lstrip("+-").isdigit()
            for row in rows if len(row) > 1
        )
        wide = Counter(w for w in widths if w > 1)
        if not wide:
            return 0.0, False, 0
        width, count = wide.most_common(1)[0]
        # The file may start with a title line. But a single column of decimals (1,5) or
        # text (12 Lê Lợi, Quận 1) under a one-word header looks the same.
        if widths[0] == 1 and (2 * count < len(widths) or delimiter == "," and prose):
            return 0.0, False, 0
        # On a tie prefer the others: commas also occur in decimals and in text.
        return count / len(widths), delimiter != ",", width

    best = max(",;\t|", key=quality)
    if quality(best)[0]:
        return best
    # A single column: choose a delimiter that leaves every line whole.
    return next((d for d in ";\t|" if d not in text), ",")


def _header_index(rows: Rows) -> int:
    """Index of the header row, which may follow title lines such as "BÁO CÁO"."""
    def filled(row: list[str]) -> list[str]:
        return [cell for cell in row if cell.strip()]

    for i, row in enumerate(rows[:20]):
        names = filled(row)
        if len(names) > 1:
            # Without names in this row, the short first row was the header after all.
            return i if not any(re.match(r"[+-]?\d", name.strip()) for name in names) else 0
    return 0


def read_rows(path: str | Path, delimiter: str | None = None) -> tuple[Rows, str]:
    """Read a CSV file in any supported encoding. Return (rows, encoding)."""
    text, encoding = decode(Path(path).read_bytes())
    if hint := re.match(r"sep=(.)\r?\n", text):  # written by and for Excel
        text = text[hint.end():]
        delimiter = delimiter or hint[1]
    with _long_fields():
        delimiter = delimiter or _delimiter(text)
        return list(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)), encoding


def clean_rows(
    rows: Rows, *, header: bool = True, assume_vn: bool = False,
    numbers: bool = True, dates: bool = True, text: str | None = None,
) -> tuple[Rows, Report]:
    """Return cleaned rows and a report. The input is not modified."""
    report = Report(text=text or detect(cell for row in rows for cell in row))
    out = [
        [unicodedata.normalize("NFC", convert_cell(cell, report.text)) for cell in row]
        for row in rows
    ]
    report.cells_changed = sum(a != b for r, s in zip(rows, out) for a, b in zip(r, s))
    if convert := CONVERTERS.get(report.text):
        kept = [
            a for r, s in zip(rows, out) for a, b in zip(r, s)
            if a == b and not a.isascii() and not is_unicode(a) and convert(a) != a
        ]
        if kept:
            report.warnings.append(
                f"{len(kept)} cell(s) do not look Vietnamese and were left unconverted, "
                f"such as {kept[0][:40]!r}"
            )

    names = out[_header_index(out)] if header and out else []
    body = out[_header_index(out) + 1:] if header else out
    for i in range(max(map(len, out), default=0)):
        name = (i < len(names) and names[i]) or f"column {i + 1}"
        members = [row for row in body if i < len(row)]
        values = [row[i] for row in members]
        fixed, status = fix_dates(values, assume_vn) if dates else (values, "")
        if status == "converted":
            report.dates.append(name)
        elif status == "ambiguous":
            report.warnings.append(f"{name}: day/month order is ambiguous, left unchanged")
        elif status == "invalid":
            report.warnings.append(f"{name}: contains an impossible date, left unchanged")
        elif status == "mixed":
            report.warnings.append(f"{name}: some cells are not dates, left unchanged")
        elif numbers:
            fixed, status = fix_numbers(values, assume_vn)
            if status == "converted":
                report.numbers.append(name)
            elif status == "ambiguous":
                report.warnings.append(
                    f"{name}: values like 1.234 may mean 1234 or 1.234, left unchanged"
                )
            elif status == "identifier":
                report.warnings.append(
                    f"{name}: looks like IP addresses or phone numbers, left unchanged"
                )
            elif status == "mixed":
                report.warnings.append(
                    f"{name}: some cells are not numbers or use another format, left unchanged"
                )
        for row, value in zip(members, fixed):
            row[i] = value
    return out, report


def fix_file(
    source: str | Path, target: str | Path, *, delimiter: str | None = None,
    excel: bool = False, overwrite: bool = False, **options,
) -> Report:
    """Clean source and write it to target as a UTF-8, comma-separated file."""
    source, target = Path(source), Path(target)
    if target.exists() and (not overwrite or target.samefile(source)):
        raise FileExistsError(f"{target} already exists")
    rows, encoding = read_rows(source, delimiter)
    out, report = clean_rows(rows, **options)
    report.encoding = encoding
    with target.open("w", encoding="utf-8-sig" if excel else "utf-8", newline="") as handle:
        csv.writer(handle, lineterminator="\n").writerows(out)
    return report
