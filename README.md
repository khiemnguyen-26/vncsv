# vncsv

Clean Vietnamese CSV files so that pandas, R, Stata and Excel can read them.

*[Tiếng Việt](#tiếng-việt)*

| Problem | Before | After |
|---|---|---|
| TCVN3 fonts (.VnTime) | `ViÖt Nam` | `Việt Nam` |
| VNI fonts (VNI-Times) | `Vieät Nam` | `Việt Nam` |
| Mojibake | `Viá»‡t Nam` | `Việt Nam` |
| Windows-1258, UTF-16, decomposed Unicode | | UTF-8, NFC |
| Vietnamese numbers | `1.234.567,89` | `1234567.89` |
| Currency suffixes | `1.500.000 đ` | `1500000` |
| Day-first dates | `25/12/2024` | `2024-12-25` |

No dependencies. Python 3.10 or later.

## Install

From a copy of this repository:

```
pip install .
```

## Use

```
vncsv check examples/sales_tcvn3.csv             # report only; exit code 1 if anything is found
vncsv fix examples/sales_tcvn3.csv clean.csv     # write a cleaned copy
vncsv fix examples/sales_tcvn3.csv clean.csv --excel   # add a BOM so Excel shows Vietnamese
```

The input is never modified, and an existing output file is only replaced with `--force`.

```python
from vncsv import clean_rows, read_rows

rows, encoding = read_rows("examples/sales_tcvn3.csv")
rows, report = clean_rows(rows)
```

## It does not guess

`1.234` can be 1234 or 1.234, and `01/02/2024` can be 1 February or 2 January. vncsv looks at
the whole column for evidence, such as `7,5` or `25/12/2024`. Without any, it leaves the column
alone and prints a warning. If you know the data is Vietnamese, pass `--assume-vn`.

Columns with leading zeros (phone numbers, ID numbers) are never treated as numbers.

Text encoding is detected by trying each conversion and counting how many words become
well-formed Vietnamese syllables.

## Limitations

- One text encoding is assumed per file. Cells that are already correct Unicode are kept.
- Detection needs at least three convertible words. For tiny files, use `--text tcvn3` or similar.
- TCVN3 stores no toned capitals. `Hµ NéI` becomes `HÀ NỘI`, but a lone `Hµ` becomes `Hà`.
  Text typed in all-capital fonts such as .VnTimeH comes out in lowercase.
- A few TCVN3 and VNI words are also valid Unicode words, so review the output of important data.
- Files are read into memory. `.xlsx` is not supported; export to CSV first.

## Contributing

Bug reports with a short sample of the broken text are the most useful contribution.
Please remove personal data first. To run the tests:

```
pip install -e .[dev]
pytest
```

## Tiếng Việt

vncsv làm sạch file CSV tiếng Việt để pandas, R, Stata và Excel đọc được: chuyển font TCVN3 và
VNI sang Unicode, sửa lỗi encoding, đổi số `1.234.567,89` thành `1234567.89` và ngày
`25/12/2024` thành `2024-12-25`.

```
vncsv check du_lieu.csv
vncsv fix du_lieu.csv sach.csv --excel
```

File gốc không bao giờ bị sửa. Khi một cột mơ hồ (ví dụ chỉ có `1.234` hoặc `01/02/2024`), công cụ
giữ nguyên và cảnh báo. Thêm `--assume-vn` nếu bạn chắc chắn dữ liệu viết theo kiểu Việt Nam.

## License

MIT
