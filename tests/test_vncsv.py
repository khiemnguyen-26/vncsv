import unicodedata

import pytest

from vncsv import clean_rows, detect, fix_file, from_mojibake, from_tcvn3, from_vni, read_rows
from vncsv.cli import main
from vncsv.text import _TCVN3, _VNI, is_syllable
from vncsv.values import fix_dates, fix_numbers

WORDS = ["Hà Nội", "Đà Nẵng", "Nguyễn Văn Thưởng", "Thừa Thiên Huế", "quý khách", "giếng nước"]
LOWER = {unicodedata.normalize("NFC", v + t)
         for v in "aăâeêioôơuưy" for t in ["", *"\u0300\u0301\u0309\u0303\u0323"]}
ACCENTED = {c for c in LOWER if not c.isascii()} | {"đ"}


def to_tcvn3(text):
    return text.translate({v: k for k, v in _TCVN3.items()})


def to_vni(text):
    back = {}
    for key, value in _VNI.items():
        back.setdefault(value, key)
    return "".join(back.get(c, c) for c in text)


def test_tables_cover_every_letter():
    assert set(_TCVN3.values()) >= {ord(c) for c in ACCENTED}
    # í and ì are the same character in VNI and Unicode.
    assert set(_VNI.values()) >= ACCENTED - {"í", "ì"}


@pytest.mark.parametrize("raw, expected", [
    ("Céng hßa x· héi chñ nghÜa ViÖt Nam", "Cộng hòa xã hội chủ nghĩa Việt Nam"),
    ("Hµ NéI", "HÀ NỘI"),
    ("Lª Tó", "Lê Tú"),
])
def test_tcvn3(raw, expected):
    assert from_tcvn3(raw) == expected


@pytest.mark.parametrize("raw, expected", [
    ("Coäng hoøa xaõ hoäi chuû nghóa Vieät Nam", "Cộng hòa xã hội chủ nghĩa Việt Nam"),
    ("HAØ NOÄI", "HÀ NỘI"),
    ("Ñöôøng Nguyeãn Hueä", "Đường Nguyễn Huệ"),
])
def test_vni(raw, expected):
    assert from_vni(raw) == expected


def test_mojibake():
    broken = "Đà Nẵng".encode().decode("latin-1")
    assert from_mojibake(broken) == "Đà Nẵng"
    assert from_mojibake("Viá»‡t") == "Việt"
    assert from_mojibake("Việt") == "Việt"


def test_detect():
    assert detect(WORDS) == "unicode"
    assert detect(map(to_tcvn3, WORDS)) == "tcvn3"
    assert detect(map(to_vni, WORDS)) == "vni"
    assert detect(w.encode().decode("latin-1") for w in WORDS) == "mojibake"
    assert detect(["café", "naïve", "Müller", "señor", "São Paulo", "crème brûlée"]) == "unicode"


def test_syllables():
    assert all(is_syllable(w) for w in "nghiêng khuỷu quốc giữa yếu ướt".split())
    assert not any(is_syllable(w) for w in "Viöt cafộ hoàt xyz".split())


def test_unicode_and_foreign_cells_survive_in_a_legacy_file():
    rows = [["a"], *[[to_tcvn3(w)] for w in WORDS], ["Huế"], ["café"]]
    out, report = clean_rows(rows)
    assert report.text == "tcvn3"
    assert [r[0] for r in out[1:]] == [*WORDS, "Huế", "café"]


@pytest.mark.parametrize("values, expected, status", [
    (["1.234.567,89", "12", ""], ["1234567.89", "12", ""], "converted"),
    (["1,234,567.89", "5"], ["1234567.89", "5"], "converted"),
    (["7,5", "1.234"], ["7.5", "1234"], "converted"),
    (["0,125"], ["0.125"], "converted"),
    (["1.500.000 đ", "200.000đ"], ["1500000", "200000"], "converted"),
    (["1.234", "5.678"], ["1.234", "5.678"], "ambiguous"),
    (["1.5", "1.234"], ["1.5", "1.234"], ""),
    (["012.345.678"], ["012.345.678"], ""),
    (["0912345678"], ["0912345678"], ""),
    (["1", "2"], ["1", "2"], ""),
    (["1.234,5", "n/a"], ["1.234,5", "n/a"], ""),
])
def test_numbers(values, expected, status):
    assert fix_numbers(values) == (expected, status)


def test_assume_vn():
    assert fix_numbers(["1.234"], assume_vn=True) == (["1234"], "converted")
    assert fix_dates(["01/02/2024"], assume_vn=True) == (["2024-02-01"], "converted")


@pytest.mark.parametrize("values, expected, status", [
    (["25/12/2024", "", "1/2/2024"], ["2024-12-25", "", "2024-02-01"], "converted"),
    (["12/25/2024", "1/2/2024"], ["2024-12-25", "2024-01-02"], "converted"),
    (["01/02/2024"], ["01/02/2024"], "ambiguous"),
    (["25/12/2024", "12/25/2024"], ["25/12/2024", "12/25/2024"], "ambiguous"),
    (["31/02/2024"], ["31/02/2024"], "invalid"),
    (["25/12/2024", "x"], ["25/12/2024", "x"], ""),
])
def test_dates(values, expected, status):
    assert fix_dates(values) == (expected, status)


@pytest.mark.parametrize("encode", [
    lambda s: s.encode("utf-8"),
    lambda s: s.encode("utf-8-sig"),
    lambda s: s.encode("utf-16"),
    lambda s: to_tcvn3(s).encode("cp1252"),
    lambda s: to_vni(s).encode("cp1252"),
    lambda s: s.encode("utf-8").decode("latin-1").encode("utf-8"),
])
def test_files_round_trip(tmp_path, encode):
    source, target = tmp_path / "in.csv", tmp_path / "out.csv"
    source.write_bytes(encode("tỉnh;giá\n" + "".join(f'"{w}";1.234,5\n' for w in WORDS)))
    fix_file(source, target)
    expected = "tỉnh,giá\n" + "".join(f"{w},1234.5\n" for w in WORDS)
    assert target.read_bytes() == expected.encode()


def test_cp1258(tmp_path):
    source = tmp_path / "in.csv"
    # cp1258 stores đ ă â ê ô ơ ư as letters and tones as combining marks.
    source.write_bytes("a\nHa\u0300 Nô\u0323i\nHuê\u0301\n".encode("cp1258"))
    assert read_rows(source) == ([["a"], ["Hà Nội"], ["Huế"]], "cp1258")


def test_never_overwrites(tmp_path):
    source = tmp_path / "in.csv"
    source.write_text("a\n1\n")
    with pytest.raises(FileExistsError):
        fix_file(source, source, overwrite=True)
    other = tmp_path / "other.csv"
    other.write_text("keep")
    assert main(["fix", str(source), str(other)]) == 2
    assert other.read_text() == "keep"
    assert main(["fix", str(source), str(other), "--force"]) == 0


def test_cli_check(tmp_path, capsys):
    clean, dirty = tmp_path / "clean.csv", tmp_path / "dirty.csv"
    clean.write_text("a,b\n1,Huế\n", encoding="utf-8")
    dirty.write_text("a\n01/02/2024\n", encoding="utf-8")
    assert main(["check", str(clean)]) == 0
    assert main(["check", str(dirty)]) == 1
    assert "ambiguous" in capsys.readouterr().out
    assert main(["check", str(tmp_path / "missing.csv")]) == 2


def test_empty_and_ragged(tmp_path):
    empty = tmp_path / "empty.csv"
    empty.write_text("")
    assert main(["check", str(empty)]) == 0
    rows = [["a", "b"], ["1"], [], ["2", "3", "4,5"]]
    assert clean_rows(rows)[0] == [["a", "b"], ["1"], [], ["2", "3", "4.5"]]
