"""Clean Vietnamese CSV files: legacy fonts, encodings, numbers and dates."""

from .core import Report, clean_rows, fix_file, read_rows
from .text import detect, from_mojibake, from_tcvn3, from_vni

__version__ = "0.1.0"
__all__ = [
    "Report", "clean_rows", "detect", "fix_file", "from_mojibake",
    "from_tcvn3", "from_vni", "read_rows",
]
