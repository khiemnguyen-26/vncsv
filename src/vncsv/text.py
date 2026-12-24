"""Detect and convert legacy Vietnamese text (TCVN3, VNI, mojibake) to Unicode."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

_TCVN3 = str.maketrans(
    "µ¸¶·¹¨»¾¼½Æ©ÇÊÈÉË®ÌÐÎÏÑªÒÕÓÔÖ×ÝØÜÞßãáâä«åèæçé¬êíëìîïóñòô\u00adõøö÷ùúýûüþ¡¢§£¤¥¦",
    "àáảãạăằắẳẵặâầấẩẫậđèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵĂÂĐÊÔƠƯ",
)


def _vni_table() -> dict[str, str]:
    tones = dict(zip("ùøûõï", "\u0301\u0300\u0309\u0303\u0323"))
    circumflex = dict(zip("âáàåãä", ["", "\u0301", "\u0300", "\u0309", "\u0303", "\u0323"]))
    breve = dict(zip("êéèúüë", ["", "\u0301", "\u0300", "\u0309", "\u0303", "\u0323"]))
    table = {"ñ": "đ", "ô": "ơ", "ö": "ư", "æ": "ỉ", "ó": "ĩ", "ò": "ị", "î": "ỵ"}
    for base, target in zip("aeouyôö", "aeouyơư"):
        for mark, tone in tones.items():
            table[base + mark] = target + tone
    for base, target in zip("aeo", "âêô"):
        for mark, tone in circumflex.items():
            table[base + mark] = target + tone
    for mark, tone in breve.items():
        table["a" + mark] = "ă" + tone
    table = {k: unicodedata.normalize("NFC", v) for k, v in table.items()}
    for key, value in list(table.items()):
        table[key.upper()] = value.upper()
        if len(key) == 2:  # some typists mix a capital letter with a lowercase mark
            table[key[0].upper() + key[1]] = value.upper()
    return table


_VNI = _vni_table()
_VNI_RE = re.compile("|".join(sorted(map(re.escape, _VNI), key=len, reverse=True)))

# A word is a run of ASCII letters and non-ASCII characters.
_WORD = re.compile(r"[A-Za-z\u0080-\U0010ffff]+")


def from_tcvn3(text: str) -> str:
    """Convert TCVN3 (ABC / .VnTime fonts) text to Unicode.

    TCVN3 has no toned capitals, so "HÀ NỘI" is stored as "Hµ NéI". Capitals are
    restored for words that have at least two plain capitals and no plain lowercase
    letters, and for one-capital words standing next to such words.
    """
    words = _WORD.findall(text)
    plain = [re.sub(r"[^A-Za-z]", "", w) for w in words]
    # A word such as "§KKD" (ĐKKD) has nothing to restore, so it says nothing about the rest.
    capital = [
        len(p) > 1 and p.isupper() and not w.translate(_TCVN3).isupper()
        for w, p in zip(words, plain)
    ]
    shouting = any(capital) and not any(re.search("[a-z]", p) for p in plain)
    flags = iter([c or (shouting and p.isupper()) for c, p in zip(capital, plain)])

    def convert(match: re.Match[str]) -> str:
        out = match.group().translate(_TCVN3)
        return out.upper() if next(flags) else out

    return _WORD.sub(convert, text)


def from_vni(text: str) -> str:
    """Convert VNI-Windows (VNI-Times fonts) text to Unicode."""
    return _VNI_RE.sub(lambda m: _VNI[m.group()], text)


def from_mojibake(text: str) -> str:
    """Repair UTF-8 text that was decoded as Windows-1252. Return it unchanged if it was not."""
    raw = bytearray()
    for char in text:
        try:
            raw += char.encode("cp1252")
        except UnicodeEncodeError:
            if ord(char) > 0xFF:
                return text
            raw.append(ord(char))  # bytes that cp1252 leaves undefined
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return text


CONVERTERS = {"tcvn3": from_tcvn3, "vni": from_vni, "mojibake": from_mojibake}

_ONSETS = sorted(
    "ngh ng nh gh gi kh ph th tr ch qu b c d đ g h k l m n p r s t v x".split(),
    key=len, reverse=True,
)
_RIMES = """
a ac ach ai am an ang anh ao ap at au ay ăc ăm ăn ăng ăp ăt âc âm ân âng âp ât âu ây
e ec em en eng eo ep et ê êch êm ên ênh êp êt êu
i ia ich im in inh ip it iu iêc iêm iên iêng iêp iêt iêu
o oa oac oach oai oam oan oang oanh oao oap oat oay oăc oăm oăn oăng oăt oc oe oen oeo oet
oi om on ong op ot ooc oong ô ôc ôi ôm ôn ông ôp ôt ơ ơi ơm ơn ơp ơt
u ua uc ui um un ung up ut uân uâng uât uây uê uêch uênh uêt uy uya uych uyên uyêt uynh uyt uyu
uơ uôc uôi uôm uôn uông uôt uyp ư ưa ưc ưi ưm ưng ưt ưu ươc ươi ươm ươn ương ươp ươt ươu
y yêm yên yêng yêt yêu ych ynh yt
""".split()
_SYLLABLE = re.compile(f"(?:{'|'.join(_ONSETS)})?(?:{'|'.join(_RIMES)})")
# Spellings found in place names (Đắk Lắk, Krông Búk) and abbreviations (ĐVT, QĐ). They are
# too loose to detect an encoding with, but fine for cells of a file already known to be legacy.
_PLACE = re.compile(
    f"(?:{'|'.join(_ONSETS)}|br|bl|dr|gr|kr|pl)?(?:{'|'.join(_RIMES)}|[aăâeêioôơuư]k)"
)
_ABBREVIATION = re.compile("[bcdghklmnpqrstvx]*đ[bcdđghklmnpqrstvx]*")
_TONES = "\u0300\u0301\u0303\u0309\u0323"


def is_syllable(word: str, loose: bool = False) -> bool:
    """Whether a word is a well-formed Vietnamese syllable (not whether it exists).

    With loose, also accept place names such as Đắk and abbreviations such as ĐVT.
    """
    marks = unicodedata.normalize("NFD", word.lower())
    tones = [c for c in marks if c in _TONES]
    bare = unicodedata.normalize("NFC", "".join(c for c in marks if c not in _TONES))
    if loose and not tones and _ABBREVIATION.fullmatch(bare):
        return True
    if len(tones) > 1 or not (_PLACE if loose else _SYLLABLE).fullmatch(bare):
        return False
    # Syllables that end in a stop only take the sắc or nặng tone.
    return not bare.endswith(("p", "t", "c", "ch", "k")) or tones in (["\u0301"], ["\u0323"])


def _score(texts: Iterable[str], loose: bool = False) -> tuple[int, int]:
    good = total = 0
    for text in texts:
        text = re.sub("[\u2010-\u2027\u00a0]", " ", unicodedata.normalize("NFC", text))
        for word in _WORD.findall(text):
            if not word.isascii():
                total += 1
                good += is_syllable(word, loose)
    return good, total


def share_valid(texts: Iterable[str], loose: bool = False) -> float:
    """Share of words with non-ASCII characters that are well-formed syllables."""
    good, total = _score(texts, loose)
    return good / total if total else 0.0


def is_unicode(text: str) -> bool:
    """Whether a text has Vietnamese letters that TCVN3, VNI and mojibake never contain."""
    return re.search("[ĂăĐđĨĩŨũƠơƯưẠ-ỹ]", unicodedata.normalize("NFC", text)) is not None


def detect(texts: Iterable[str]) -> str:
    """Return "tcvn3", "vni", "mojibake" or "unicode" for a collection of strings."""
    sample = list(dict.fromkeys(t for t in texts if not t.isascii()))[:5000]
    best, best_share = "unicode", share_valid(sample) + 0.2
    for name, convert in CONVERTERS.items():
        converted = [text if is_unicode(text) else convert(text) for text in sample]
        good, total = _score(converted)
        # Abbreviations and place names are no evidence either way.
        total -= _score(converted, loose=True)[0] - good
        # Fewer than three good words is too little evidence to rewrite a file.
        if good >= 3 and good / total >= 0.6 and good / total > best_share:
            best, best_share = name, good / total
    return best


def convert_cell(text: str, kind: str) -> str:
    """Convert one cell, leaving it alone when the result would not look Vietnamese."""
    if kind == "unicode" or text.isascii() or is_unicode(text):
        return text
    out = CONVERTERS[kind](text)
    if out == text or kind == "mojibake":  # text that decodes as strict UTF-8 is no accident
        return out
    after = share_valid([out], loose=True)
    return out if after > 0 and after >= share_valid([text], loose=True) else text
