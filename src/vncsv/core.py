"""Read, clean and write CSV files."""

from __future__ import annotations

import csv
import io
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from .text import convert_cell, detect, share_valid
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


def decode(data: bytes) -> tuple[str, str]:
    """Decode bytes and return (text, encoding)."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16"), "utf-16"
    if data.startswith(b"\xef\xbb\xbf"):
        return data.decode("utf-8-sig"), "utf-8-sig"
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


def _delimiter(text: str) -> str:
    """Pick the delimiter that splits the first rows into the most consistent columns."""
    def quality(delimiter: str) -> tuple[float, int]:
        reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
        widths = [len(row) for _, row in zip(range(50), reader) if row]
        if not widths or widths[0] == 1:
            return 0.0, 0
        return widths.count(widths[0]) / len(widths), widths[0]

    return max(",;\t|", key=quality)


def read_rows(path: str | Path, delimiter: str | None = None) -> tuple[Rows, str]:
    """Read a CSV file in any supported encoding. Return (rows, encoding)."""
    text, encoding = decode(Path(path).read_bytes())
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter or _delimiter(text))
    return list(reader), encoding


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

    body = out[1:] if header else out
    for i in range(max(map(len, out), default=0)):
        named = header and i < len(out[0]) and out[0][i]
        name = named or f"column {i + 1}"
        members = [row for row in body if i < len(row)]
        values = [row[i] for row in members]
        fixed, status = fix_dates(values, assume_vn) if dates else (values, "")
        if status == "converted":
            report.dates.append(name)
        elif status == "ambiguous":
            report.warnings.append(f"{name}: day/month order is ambiguous, left unchanged")
        elif status == "invalid":
            report.warnings.append(f"{name}: contains an impossible date, left unchanged")
        elif numbers:
            fixed, status = fix_numbers(values, assume_vn)
            if status == "converted":
                report.numbers.append(name)
            elif status == "ambiguous":
                report.warnings.append(
                    f"{name}: values like 1.234 may mean 1234 or 1.234, left unchanged"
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
