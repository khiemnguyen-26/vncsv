"""Command line interface."""

from __future__ import annotations

import argparse
import csv
import sys

from . import __version__
from .core import Report, clean_rows, fix_file, read_rows


def _print(report: Report) -> None:
    print(f"encoding:  {report.encoding}")
    print(f"text:      {report.text} ({report.cells_changed} cells to convert)")
    print(f"numbers:   {', '.join(report.numbers) or '-'}")
    print(f"dates:     {', '.join(report.dates) or '-'}")
    for warning in report.warnings:
        print(f"warning:   {warning}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vncsv", description="Clean Vietnamese CSV files.")
    parser.add_argument("--version", action="version", version=__version__)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("input")
    common.add_argument("-d", "--delimiter", help="input delimiter (default: detect)")
    common.add_argument("--no-header", action="store_true", help="the first row is data")
    common.add_argument("--no-numbers", action="store_true", help="leave numbers alone")
    common.add_argument("--no-dates", action="store_true", help="leave dates alone")
    common.add_argument("--text", choices=["unicode", "tcvn3", "vni", "mojibake"],
                        help="skip detection and use this text encoding")
    common.add_argument("--assume-vn", action="store_true",
                        help="read ambiguous values as Vietnamese: 1.234 = 1234, 01/02 = 1 Feb")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", parents=[common],
                        help="report problems without writing; exit code 1 if there are any")
    fix = commands.add_parser("fix", parents=[common], help="write a cleaned copy")
    fix.add_argument("output")
    fix.add_argument("--excel", action="store_true", help="add a BOM so Excel reads UTF-8")
    fix.add_argument("--force", action="store_true", help="overwrite the output file")
    args = parser.parse_args(argv)

    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    options = dict(header=not args.no_header, assume_vn=args.assume_vn, text=args.text,
                   numbers=not args.no_numbers, dates=not args.no_dates)
    delimiter = "\t" if args.delimiter == r"\t" else args.delimiter
    try:
        if args.command == "check":
            rows, encoding = read_rows(args.input, delimiter)
            _, report = clean_rows(rows, **options)
            report.encoding = encoding
            _print(report)
            return int(report.has_findings)
        _print(fix_file(args.input, args.output, delimiter=delimiter, excel=args.excel,
                        overwrite=args.force, **options))
        return 0
    except (OSError, UnicodeError, ValueError, TypeError, csv.Error) as error:
        print(f"vncsv: {error}", file=sys.stderr)
        return 2
