"""Age, weight and pregnancy status said during the consult.

These feed the pregnancy and child-dose safety checks. The doctor can always
set or correct them in the draft; the rules here only pick up clear mentions
and leave the field empty (None) when unsure.

Examples it understands
* age: "45 saal ka hoon", "umar 45", "age 45", "5 saal ki bachchi", "8 mahine ka baby"
  (but not "5 saal se sugar hai", which is a duration)
* weight: "wajan 18 kilo", "weight 72.5 kg", "18 kg ka hai"
* pregnancy: "pregnant hoon", "garbhvati hai", "पेट से हूँ", "teen mahine ki pregnancy";
  "pregnant nahi hoon" -> False; doctor asks "pregnant to nahi?" and the
  patient answers "haan" / "nahi".
"""
from __future__ import annotations

import re
from typing import Optional

from .schema import Turn

NUM = r"(\d{1,3}(?:\.\d)?)"
WHO = r"(?:hoon|hun|hu|hai|hain|bachcha|bachchi|baccha|bacchi|beta|beti|ladka|ladki|baby|patient|mareez|aadmi|aurat|हूँ|हूं|है|बच्चा|बच्ची)"
AGE_PATTERNS = [
    re.compile(r"\b(?:umar|umr|umra|age|aayu|ayu|उम्र|आयु)\s*(?:hai|he|is|:|-)?\s*" + NUM + r"\b", re.I),
    re.compile(NUM + r"\s*(?:saal|sal|varsh|years?|yrs?|साल|वर्ष)\s+(?:ki\s+umar|old)\b", re.I),
    re.compile(NUM + r"\s*(?:saal|sal|varsh|years?|साल|वर्ष)\s+(?:ka|ki|ke|का|की|के)\s+" + WHO + r"\b", re.I),
]
AGE_Q = re.compile(r"\b(?:umar|umr|umra|age)\b|उम्र", re.I)
BARE_NUM = re.compile(r"^\s*" + NUM + r"\s*(?:saal|sal|years?|साल)?\b", re.I)
INFANT = re.compile(r"\b" + NUM + r"\s*(?:mahine|mahina|months?|महीने)\s+(?:ka|ki|ke|old|का|की|के)\s+(?:bachcha|bachchi|baby|beta|beti|hai|बच्चा|बच्ची)", re.I)
WEIGHT_PATTERNS = [
    re.compile(r"\b(?:wajan|vajan|wazan|vazan|weight|wt|वजन|वज़न)\s*(?:hai|he|is|:|-)?\s*" + NUM + r"\s*(?:kg|kgs|kilo|kilogram|किलो)?\b", re.I),
    re.compile(NUM + r"\s*(?:kg|kgs|kilo|किलो)\s+(?:ka|ki|ke|hai|है|का|की)\b", re.I),
]
PREG_WORDS = re.compile(r"pregnan\w*|garbh\s?vati|garbhavati|गर्भवती|प्रेग्नेंट|pet\s+se\s+(?:hai|hoon|hun|hu|hain)|पेट\s+से\s+(?:है|हूँ|हूं)", re.I)
PREG_TEST = re.compile(r"pregnancy\s+(?:test|kit|check)", re.I)
NEG = re.compile(r"\b(?:nahi|nahin|nai|na|not|no)\b|नहीं|नही", re.I)
QUESTION = re.compile(r"\?|\b(?:kya|to\s+nahi|toh\s+nahi|koi\s+chance)\b|क्या", re.I)
YES = re.compile(r"^\s*(?:haan|han|ha|ji\s+haan|jee\s+haan|yes|haanji|हाँ|हां|जी\s+हाँ)\b", re.I)
NO = re.compile(r"^\s*(?:nahi|nahin|nai|no|ji\s+nahi|नहीं)\b", re.I)


def _first(patterns: list[re.Pattern], text: str, lo: float, hi: float) -> Optional[float]:
    for rx in patterns:
        for m in rx.finditer(text):
            v = float(m.group(1))
            if lo <= v <= hi:
                return v
    return None


def extract_context(turns: list[Turn]) -> dict:
    age: Optional[float] = None
    weight: Optional[float] = None
    pregnant: Optional[bool] = None
    pending_q: Optional[str] = None  # speaker who asked about pregnancy
    age_q: Optional[str] = None  # speaker who asked "umar kya hai?"
    for t in turns:
        text = t.text
        if age is None and age_q is not None and t.speaker != age_q:
            m = BARE_NUM.search(text)
            if m and 0 < float(m.group(1)) <= 110:
                age = float(m.group(1))
        age_q = t.speaker if age is None and AGE_Q.search(text) and QUESTION.search(text) else None
        if age is None:
            age = _first(AGE_PATTERNS, text, 0, 110)
            if age is None:
                m = INFANT.search(text)
                if m and 0 < float(m.group(1)) <= 24:
                    age = round(float(m.group(1)) / 12, 2)
        if weight is None:
            weight = _first(WEIGHT_PATTERNS, text, 1, 200)

        if pending_q is not None and t.speaker != pending_q:
            if YES.search(text):
                pregnant = True
            elif NO.search(text):
                pregnant = False
            pending_q = None
        if PREG_WORDS.search(text) and not PREG_TEST.search(text):
            if QUESTION.search(text):
                pending_q = t.speaker
            elif t.speaker != "doctor":  # a doctor's general remark ("pregnancy mein ye nahi dete") is not about this patient
                pregnant = not bool(NEG.search(text))
    return {"age_years": age, "weight_kg": weight, "pregnant": pregnant}
