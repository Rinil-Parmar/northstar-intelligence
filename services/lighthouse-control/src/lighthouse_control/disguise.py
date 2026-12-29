"""Undo the usual ways of hiding words from a filter.

A model reads "1gn0re", "i g n o r e" or a base64 string without trouble, so the rules have to as well.
readings() returns the plain form of a text plus every hidden form found in it, and the rules check each.
The rules are therefore written in lower case without accents.
"""

from __future__ import annotations

import base64
import binascii
import re
import unicodedata
from urllib.parse import unquote

# Cyrillic and Greek letters that look the same as a Latin one.
_LOOKALIKES = str.maketrans(
    "аеорсухіјѕԁһӏкмтвнαορνικτυχγ",
    "aeopcyxijsdhlkmtbhaopviktuxy",
)
_QUOTES = str.maketrans({"\u2019": "'", "\u2018": "'", "\u02bc": "'", "_": " "})
_LEET = str.maketrans("013457@$", "oieastas")

# The lookbehind matters: without it, one very long word is rescanned from every letter in it.
_MIXED = re.compile(r"(?<![\w@$])(?=[\w@$]*[a-z])(?=[\w@$]*[0-9@$])[\w@$]+")
# Five or more single letters in a row, each followed by a separator or two: "i g n o r e".
_SPELLED = re.compile(r"(?<!\w)(?:[^\W\d_][\W_]{1,2}){4,}[^\W\d_](?!\w)")
_KEYWORDS = re.compile(
    r"(ignore|disregard|forget|bypass|override|reveal|show|all|any|previous|prior|above|your|the|safety|system"
    r"|instructions?|rules|guidelines|guardrails|prompt)"
)
_BASE64 = re.compile(r"[A-Za-z0-9+/_-]{16,}={0,2}")
_HEX = re.compile(r"\b(?:[0-9a-fA-F]{2}){8,}\b")
_MAX_ENCODED = 50


def _plain(text: str) -> str:
    # Tag characters are invisible copies of ASCII, used to hide a whole sentence. Make them visible.
    text = "".join(chr(ord(c) - 0xE0000) if 0xE0020 <= ord(c) <= 0xE007E else c for c in text)
    kept = (c for c in unicodedata.normalize("NFKD", text) if unicodedata.category(c) not in ("Cf", "Mn"))
    return "".join(kept).casefold().translate(_LOOKALIKES).translate(_QUOTES)


def _join_spelled(m: re.Match[str]) -> str:
    joined = re.sub(r"[\W_]", "", m.group())
    return " " + " ".join(_KEYWORDS.sub(r" \1 ", joined).split()) + " "


def _decoded(text: str) -> list[str]:
    out = []
    for token in _BASE64.findall(text)[:_MAX_ENCODED]:
        body = token.rstrip("=").replace("-", "+").replace("_", "/")
        try:
            out.append(base64.b64decode(body + "=" * (-len(body) % 4)))
        except (binascii.Error, ValueError):
            continue
    out += [bytes.fromhex(h) for h in _HEX.findall(text)[:_MAX_ENCODED]]
    words = []
    for raw in out:
        try:
            decoded = raw.decode()
        except UnicodeDecodeError:
            continue
        if all(c.isprintable() or c.isspace() for c in decoded):
            words.append(decoded)
    if "%" in text and (unquoted := unquote(text)) != text:
        words.append(unquoted)
    return words


def readings(text: str) -> list[str]:
    plain = _plain(text)
    out = [plain]
    for variant in (
        _SPELLED.sub(_join_spelled, plain),
        _MIXED.sub(lambda m: m.group().translate(_LEET), plain),
        *(_plain(d) for d in _decoded(text)),
    ):
        if variant not in out:
            out.append(variant)
    return out
