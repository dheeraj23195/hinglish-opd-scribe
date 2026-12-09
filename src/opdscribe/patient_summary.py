"""Plain-language medicine summary for the patient, in Hindi (Devanagari) and Roman Hinglish.

Many OPD patients cannot read an English prescription. This turns the
doctor-confirmed note into short lines such as

    Dolo 650 (Paracetamol 650 mg) — दिन में 3 बार: सुबह, दोपहर, रात — 3 दिन तक

It only restates what is already in the note (no new clinical advice), and it
is meant to be printed or sent only after the doctor has checked the note.
"""
from __future__ import annotations

import re

from .lexicon import concepts, drugs
from .schema import ClinicalNote, Medication

FREQ_HI = {
    "OD": "दिन में 1 बार",
    "BD": "दिन में 2 बार: सुबह और रात",
    "TDS": "दिन में 3 बार: सुबह, दोपहर, रात",
    "QID": "दिन में 4 बार",
    "HS": "रात को सोने से पहले",
    "SOS": "सिर्फ़ ज़रूरत पड़ने पर",
}
FREQ_ROMAN = {
    "OD": "din mein 1 baar",
    "BD": "din mein 2 baar: subah aur raat",
    "TDS": "din mein 3 baar: subah, dopahar, raat",
    "QID": "din mein 4 baar",
    "HS": "raat ko sone se pehle",
    "SOS": "sirf zarurat padne par",
}


def _days(d: float, hindi: bool) -> str:
    if d >= 7 and d % 7 == 0:
        w = int(d // 7)
        return f"{w} हफ़्ते तक" if hindi else f"{w} hafte tak"
    return f"{d:g} दिन तक" if hindi else f"{d:g} din tak"


def spoken_name(m: Medication) -> str:
    """The name the doctor actually said (e.g. 'Dolo'), found in the evidence; else the generic."""
    d = drugs()[m.drug_id]
    ev = " " + re.sub(r"[^a-z0-9 ]", " ", (m.evidence or "").lower()) + " "
    for sf in sorted(d.surface_forms, key=len, reverse=True):
        if sf.isascii() and f" {sf.lower()} " in ev:
            return sf.upper() if len(sf) <= 3 else sf.title()
    return d.generic


def _med_name(m: Medication) -> str:
    d = drugs()[m.drug_id]
    said = spoken_name(m)
    dose = f" {m.dose_value:g}" if m.dose_value and (m.dose_unit or "mg") == "mg" else ""
    head = f"{said}{dose}"
    if said.lower() != d.generic.lower():
        head += f" ({d.generic}{f' {m.dose_value:g} mg' if dose else ''})"
    elif m.dose_value and m.dose_unit and m.dose_unit != "mg":
        head += f" {m.dose_value:g} {m.dose_unit}"
    elif dose:
        head += " mg"
    return head


def medicine_lines(note: ClinicalNote, hindi: bool = True) -> list[str]:
    freq = FREQ_HI if hindi else FREQ_ROMAN
    out = []
    for m in note.medications:
        parts = [_med_name(m)]
        if m.frequency:
            parts.append(freq.get(m.frequency, m.frequency))
        if m.duration_days:
            parts.append(_days(m.duration_days, hindi))
        line = " — ".join(parts)
        if drugs()[m.drug_id].is_antibiotic:
            line += (" · यह एंटीबायोटिक है: पूरा कोर्स ख़त्म करें, बीच में बंद न करें" if hindi
                     else " · Yeh antibiotic hai: poora course khatam karein, beech mein band na karein")
        out.append(line)
    return out


def summary(note: ClinicalNote, hindi: bool = True) -> str:
    """Markdown summary for the patient. `hindi=False` gives Roman Hinglish."""
    cdb = concepts()
    L: list[str] = []
    L.append("### आपकी दवाइयाँ" if hindi else "### Aapki dawaiyan")
    meds = medicine_lines(note, hindi)
    L += [f"{i}. {x}" for i, x in enumerate(meds, 1)] or ["—"]
    ids = {a.concept_id for a in note.allergies} | set((note.prior_context or {}).get("known_allergies", []))
    allergies = sorted(re.sub(r"^(?:allergy to|allergic to)\s+", "", cdb[i].preferred_term, flags=re.I) for i in ids if i in cdb)
    if allergies:
        L.append("")
        L.append((f"**एलर्जी:** {', '.join(allergies)}. किसी भी नए डॉक्टर या केमिस्ट को यह ज़रूर बताएँ।" if hindi
                  else f"**Allergy:** {', '.join(allergies)}. Kisi bhi naye doctor ya chemist ko yeh zaroor batayein."))
    if note.follow_up_days:
        L.append("")
        L.append((f"**दोबारा दिखाएँ:** {note.follow_up_days:g} दिन बाद।" if hindi
                  else f"**Dobara dikhayein:** {note.follow_up_days:g} din baad."))
    L.append("")
    L.append("तबीयत बिगड़े या कोई नई परेशानी हो तो तुरंत डॉक्टर को दिखाएँ।" if hindi
             else "Tabiyat bigde ya koi nayi pareshani ho to turant doctor ko dikhayein.")
    return "\n".join(L)
