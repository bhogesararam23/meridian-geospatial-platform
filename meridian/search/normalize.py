"""Meridian multilingual text normalization (GEO-0007 / M5, Workstream E).

Deterministic, stdlib-only (unicodedata). No ICU/unidecode dependency —
that keeps the normalizer reproducible and testable; ICU can be added
behind this interface later if measured quality demands it.

Representations kept distinct (never conflated):

- ``original``  — exact source string, preserved untouched.
- ``norm``      — NFC + casefold + punctuation->space + whitespace
  collapse. The primary match form.
- ``fold``      — norm + compatibility decomposition with nonspacing
  marks (Mn) removed. Diacritic-insensitive fallback for matching.
  Never replaces ``norm``; stored alongside it.
- ``roman``     — deterministic romanization, ONLY for scripts with a
  defined table below (cyrl, grek). ``None`` otherwise — unsupported
  scripts degrade safely rather than producing meaningless Latin.

Script detection is by Unicode block ranges; language tags are BCP-47
where the source provides them, else derived from script as 'und'
(explicitly undetermined) — never invented.
"""
from __future__ import annotations

import re
import unicodedata

NORMALIZATION_VERSION = "1.0"

# ---------------------------------------------------------------- scripts

# (lo, hi, script) — coarse block coverage, ordered; first match wins.
_RANGES = [
    (0x0041, 0x024F, "latn"), (0x1E00, 0x1EFF, "latn"),
    (0x0370, 0x03FF, "grek"), (0x0400, 0x052F, "cyrl"),
    (0x0530, 0x058F, "armn"), (0x0590, 0x05FF, "hebr"),
    (0x0600, 0x06FF, "arab"), (0x0750, 0x077F, "arab"),
    (0x0900, 0x097F, "deva"), (0x0980, 0x09FF, "beng"),
    (0x0A00, 0x0A7F, "guru"), (0x0A80, 0x0AFF, "gujr"),
    (0x0B00, 0x0B7F, "orya"), (0x0B80, 0x0BFF, "taml"),
    (0x0C00, 0x0C7F, "telu"), (0x0C80, 0x0CFF, "knda"),
    (0x0D00, 0x0D7F, "mlym"), (0x0D80, 0x0DFF, "sinh"),
    (0x0E00, 0x0E7F, "thai"), (0x0E80, 0x0EFF, "lao"),
    (0x0F00, 0x0FFF, "tibt"), (0x1000, 0x109F, "mymr"),
    (0x10A0, 0x10FF, "geor"), (0x1100, 0x11FF, "hang"),
    (0x3040, 0x309F, "hira"), (0x30A0, 0x30FF, "kana"),
    (0x4E00, 0x9FFF, "hani"), (0xAC00, 0xD7AF, "hang"),
    (0x1200, 0x137F, "ethi"), (0x1780, 0x17FF, "khmr"),
]

# script -> likely BCP-47 language subtag (only when unambiguous;
# otherwise 'und' — we never guess a specific language)
_SCRIPT_LANG = {
    "latn": "und", "cyrl": "und", "grek": "und", "arab": "und",
    "deva": "hi", "gujr": "gu", "guru": "pa", "beng": "bn",
    "taml": "ta", "telu": "te", "knda": "kn", "mlym": "ml",
    "sinh": "si", "orya": "or", "thai": "th", "lao": "lo",
    "tibt": "bo", "mymr": "my", "geor": "ka", "armn": "hy",
    "hebr": "he", "ethi": "am", "khmr": "km", "hang": "ko",
    "hira": "ja", "kana": "ja", "hani": "zh",
}


def script_of(text: str) -> str:
    """Dominant script of the first strongly-scripted char; 'latn' for
    ASCII/Latin, 'zyyy' (common) for digits/punct-only, 'zzzz' mixed."""
    counts: dict[str, int] = {}
    for ch in text:
        o = ord(ch)
        if o < 0x80:
            if ch.isalpha():
                counts["latn"] = counts.get("latn", 0) + 1
            continue
        cat = unicodedata.category(ch)
        if cat.startswith(("M", "P", "S", "Z", "C")):
            continue
        for lo, hi, s in _RANGES:
            if lo <= o <= hi:
                counts[s] = counts.get(s, 0) + 1
                break
    if not counts:
        return "zyyy"
    best = max(counts, key=counts.__getitem__)
    # mixed-script names: report the dominant one; 'zzzz' only if tie-ish
    total = sum(counts.values())
    if counts[best] < total * 0.6 and len(counts) > 1:
        return "zzzz"
    return best


_PUNCT = re.compile(r"[\W_]+", re.UNICODE)


def normalize_text(s: str | None) -> str:
    """Primary normalized form: NFC -> casefold -> punctuation/space
    normalization -> whitespace collapse."""
    if not s:
        return ""
    s = unicodedata.normalize("NFC", s).casefold()
    s = _PUNCT.sub(" ", s)
    return " ".join(s.split())


def fold_marks(s: str) -> str:
    """Diacritic-insensitive fold: NFKD, drop nonspacing marks (Mn).

    Applied to the *normalized* form. Safe as a fallback match key —
    the original and norm forms are always kept alongside.
    """
    if not s:
        return ""
    out = []
    for ch in unicodedata.normalize("NFKD", s):
        if unicodedata.category(ch) == "Mn":
            continue
        out.append(ch)
    return "".join(out)


def fold_text(s: str | None) -> str:
    return " ".join(fold_marks(normalize_text(s)).split())


# ------------------------------------------------------- romanization

# Deterministic, table-driven romanization for scripts where a stable
# scholarly mapping exists. Anything else returns None — callers must
# treat None as 'unsupported', never as 'no transliteration needed'.

_CYRL = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e",
    "ё": "yo", "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k",
    "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r",
    "с": "s", "т": "t", "у": "u", "ф": "f", "х": "kh", "ц": "ts",
    "ч": "ch", "ш": "sh", "щ": "shch", "ъ": "", "ы": "y", "ь": "",
    "э": "e", "ю": "yu", "я": "ya",
    "і": "i", "ї": "yi", "є": "ye", "ґ": "g",
    "ў": "u", "ђ": "đ", "ћ": "ć", "ј": "j", "љ": "lj", "њ": "nj",
    "џ": "dzh", "қ": "q", "ғ": "gh", "ҳ": "h", "ң": "ng",
    "ө": "o", "ү": "u",
}
_GREEK = {
    "α": "a", "β": "v", "γ": "g", "δ": "d", "ε": "e", "ζ": "z",
    "η": "i", "θ": "th", "ι": "i", "κ": "k", "λ": "l", "μ": "m",
    "ν": "n", "ξ": "x", "ο": "o", "π": "p", "ρ": "r", "σ": "s",
    "ς": "s", "τ": "t", "υ": "y", "φ": "f", "χ": "ch", "ψ": "ps",
    "ω": "o", "ά": "a", "έ": "e", "ή": "i", "ί": "i", "ό": "o",
    "ύ": "y", "ώ": "o", "ϊ": "i", "ϋ": "y",
}
_ROMAN_TABLES = {"cyrl": _CYRL, "grek": _GREEK}


def romanize(text: str | None) -> str | None:
    """Deterministic romanization for supported scripts only.

    Returns None for unsupported scripts (arab, deva, hani, ...) — the
    caller must record 'unsupported', never emit a fake Latin form.
    Output is normalized like any other searchable form.
    """
    if not text:
        return None
    sc = script_of(text)
    table = _ROMAN_TABLES.get(sc)
    if table is None:
        return None
    low = unicodedata.normalize("NFC", text).casefold()
    out = []
    for ch in low:
        if ch in table:
            out.append(table[ch])
        elif ch.isalpha() and ord(ch) < 0x180:
            out.append(ch)          # already latin-ish char
        elif ch.isspace() or unicodedata.category(ch)[0] in "MPZSC":
            out.append(" ")
        # else: unmapped char in a supported script -> drop silently
        # (documented: table covers modern standard letters)
    return " ".join("".join(out).split())


# ------------------------------------------------------------- model

class NameForm:
    """One searchable representation of a name."""
    __slots__ = ("kind", "text", "norm", "fold", "roman", "script", "lang")

    def __init__(self, kind: str, text: str, *, lang: str | None = None):
        self.kind = kind                    # primary|alt|ascii|translit|...
        self.text = text                    # original, preserved
        self.norm = normalize_text(text)
        self.fold = fold_text(text)
        self.script = script_of(text)
        self.roman = romanize(text)
        self.lang = lang or _SCRIPT_LANG.get(self.script, "und")


def analyze_name(text: str | None, *, lang: str | None = None,
                 kind: str = "primary") -> NameForm | None:
    """Build the searchable representation for one source name.
    Returns None for empty/normalizes-to-empty input."""
    if not text or not normalize_text(text):
        return None
    return NameForm(kind, text, lang=lang)


def token_prefixes(norm: str) -> set[str]:
    """Prefix keys for autocomplete: full-string start + every token's
    first 2 and 3 chars (bounded; shorter tokens contribute themselves)."""
    keys: set[str] = set()
    toks = norm.split()
    if not toks:
        return keys
    for src in [norm] + toks:
        for n in (2, 3):
            if len(src) >= n:
                keys.add(src[:n])
            elif len(src) >= 2:
                keys.add(src)
    return keys
