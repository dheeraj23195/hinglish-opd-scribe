"""Remove direct identifiers from a transcript before it reaches the note.

Conservative by design: it only removes things that look like
* phone numbers (Indian mobiles, with or without +91 / 0),
* 12-digit ID numbers written in groups of four (Aadhaar-style), and emails,
* a name said right after "mera naam ..." / "my name is ..." (Roman or Devanagari),
* a short reply to "aapka naam kya hai?" when it contains no medical words.

It never removes a word that is a drug or symptom name in the lexicon, and it
never touches doses or vitals (those are not 10/12-digit numbers). Every
removal is returned so the app can show what was hidden.
"""
from __future__ import annotations

import re
from dataclasses import replace
from functools import lru_cache

from .schema import Turn

PHONE = re.compile(r"(?<![\d/])(?<!\d\.)(?:\+?91[\s-]?|0)?[6-9](?:\d{4}[\s-]?\d{5}|\d{2}[\s-]?\d{3}[\s-]?\d{4})(?!\d|[/.]\d)")
GOVT_ID = re.compile(r"(?<!\d)\d{4}[\s-]\d{4}[\s-]\d{4}(?!\d)")
EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")

# possessive + naam + (1-3 words) + hai/he/h  |  my name is + (1-3 words)
NAME_ROMAN = re.compile(
    r"\b(?:mera|meri|mere|hamara|humara|hamari|humari)\s+naam\s+((?:[A-Za-z]+\s+){0,2}?[A-Za-z]+)\s+(?:hai|he|h|hain)\b"
    r"|\bmy\s+name\s+is\s+((?:[A-Za-z]+\s+){0,2}?[A-Za-z]+)\b(?=\s*(?:[.,!?]|and|aur|$))",
    re.IGNORECASE,
)
NAME_DEVA = re.compile(r"(?:मेरा|मेरी|हमारा)\s+नाम\s+((?:\S+\s+){0,2}?\S+)\s+(?:है|हैं)")
ASK_NAME = re.compile(r"\b(?:aapka|apka|aap ka|patient ka|unka|inka)\s+(?:poora\s+|pura\s+)?naam\b|\bwhat(?:'s| is) your name\b|आपका\s+नाम", re.IGNORECASE)
NOT_NAMES = {"kya", "kia", "bataiye", "batao", "likho", "likhiye", "nahi", "toh", "to", "ji", "haan", "han",
             "ha", "theek", "thik", "accha", "acha", "ok", "okay", "doctor", "sahab", "sir", "madam", "yes", "no", "hmm"}


@lru_cache(maxsize=1)
def _medical_words() -> frozenset[str]:
    from .lexicon import concepts, drugs

    words: set[str] = set()
    for table in (drugs(), concepts()):
        for item in table.values():
            for form in item.surface_forms:
                words.update(form.lower().split())
    return frozenset(words)


def _is_medical(text: str) -> bool:
    med = _medical_words()
    return any(w.strip(".,!?").lower() in med for w in text.split())


def redact_text(text: str) -> tuple[str, list[tuple[str, str]]]:
    """Return (redacted text, [(kind, original), ...])."""
    found: list[tuple[str, str]] = []

    def sub(rx: re.Pattern, tag: str, s: str) -> str:
        def repl(m: re.Match) -> str:
            found.append((tag, m.group(0)))
            return f"[{tag}]"
        return rx.sub(repl, s)

    text = sub(EMAIL, "EMAIL", text)
    text = sub(GOVT_ID, "ID", text)
    text = sub(PHONE, "PHONE", text)

    for rx in (NAME_ROMAN, NAME_DEVA):
        def name_repl(m: re.Match) -> str:
            gi = next(i for i in range(1, (m.lastindex or 1) + 1) if m.group(i))
            name = m.group(gi)
            if name.lower().split()[0] in NOT_NAMES or _is_medical(name):
                return m.group(0)
            found.append(("NAME", name))
            a, b = m.span(gi)
            return m.group(0)[: a - m.start()] + "[NAME]" + m.group(0)[b - m.start():]
        text = rx.sub(name_repl, text)
    return text, found


def redact_turns(turns: list[Turn]) -> tuple[list[Turn], list[tuple[str, str]]]:
    out: list[Turn] = []
    found: list[tuple[str, str]] = []
    asker = None  # speaker who just asked "aapka naam kya hai?"
    for t in turns:
        text, f = redact_text(t.text)
        words = [w.strip(".,!?").lower() for w in text.split()]
        # a bare short reply from the other person right after the question is the name
        if (asker is not None and t.speaker != asker and not f and 0 < len(words) <= 4
                and not any(w in NOT_NAMES for w in words) and not _is_medical(text)
                and not any(ch.isdigit() for ch in text)):
            f = [("NAME", text.strip())]
            text = "[NAME]"
        asker = t.speaker if ASK_NAME.search(t.text) else None
        found += f
        out.append(replace(t, text=text))
    return out, found
