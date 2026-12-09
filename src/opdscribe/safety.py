"""Deterministic safety checks run on every note before it is shown.

These are guardrails, not clinical decision support: each flag tells the
doctor *why* it fired and points at the evidence. Rules are intentionally
few and conservative.
"""
from __future__ import annotations

import re

from .lexicon import drugs
from .schema import ClinicalNote, SafetyFlag

VIRAL_DX = {"viral_urti", "viral_fever"}
BACTERIAL_DX = {"uti", "typhoid", "pharyngitis"}

# allergy concept -> drug classes that conflict (critical) or need caution (major)
ALLERGY_CONFLICTS = {
    "penicillin_allergy": ({"penicillin"}, {"cephalosporin"}),
    "sulfonamide_allergy": ({"sulfonamide"}, set()),
    "aspirin_allergy": ({"nsaid"}, set()),
}


def check(note: ClinicalNote, known_allergies: set[str] | None = None) -> list[SafetyFlag]:
    """`known_allergies` comes from longitudinal memory (past visits)."""
    db = drugs()
    flags: list[SafetyFlag] = []
    allergies = {a.concept_id for a in note.allergies} | set(known_allergies or set())
    dx = {f.concept_id for f in note.diagnoses()}

    for med in note.medications:
        d = db[med.drug_id]
        for allergy in allergies:
            hard, soft = ALLERGY_CONFLICTS.get(allergy, (set(), set()))
            source = "mentioned today" if allergy in {a.concept_id for a in note.allergies} else "recorded at a previous visit"
            if d.drug_class in hard:
                flags.append(SafetyFlag("allergy_conflict", "critical",
                                        f"{d.generic} prescribed but patient has {allergy.replace('_', ' ')} ({source})."))
            elif d.drug_class in soft:
                flags.append(SafetyFlag("allergy_caution", "major",
                                        f"{d.generic}: possible cross-reactivity with {allergy.replace('_', ' ')} ({source})."))

    abx = [m for m in note.medications if db[m.drug_id].is_antibiotic]
    if abx and dx & VIRAL_DX and not dx & BACTERIAL_DX:
        names = ", ".join(f"{db[m.drug_id].generic} ({db[m.drug_id].aware_group})" for m in abx)
        flags.append(SafetyFlag("antibiotic_for_viral", "critical",
                                f"Antibiotic prescribed for a diagnosis recorded as viral: {names}. Antibiotics do not treat viral infections."))
    for m in abx:
        if db[m.drug_id].aware_group == "Watch":
            flags.append(SafetyFlag("watch_antibiotic", "minor",
                                    f"{db[m.drug_id].generic} is a WHO AWaRe 'Watch' antibiotic; confirm indication."))
        if m.duration_days is None:
            flags.append(SafetyFlag("antibiotic_no_duration", "major",
                                    f"{db[m.drug_id].generic}: no course duration captured."))

    nsaid_meds = [m for m in note.medications if _has_class(db, m.drug_id, "nsaid")]
    if "dengue" in dx and nsaid_meds:
        flags.append(SafetyFlag("nsaid_in_dengue", "critical", "NSAID prescribed with suspected dengue (bleeding risk)."))

    flags += _duplicates(note, db)
    flags += _daily_dose(note, db)
    flags += _pregnancy(note, db)
    flags += _child(note, db)
    return flags


# ---------------- duplicate therapy and daily-dose ceilings ----------------
# Both work at ingredient level, so "Dolo 650" + "Sinarest" is seen as two
# sources of paracetamol. Ceilings are usual adult maxima: a prompt to check,
# not a dosing rule (children, renal or hepatic disease need lower limits).

PER_DAY = {"OD": 1, "HS": 1, "BD": 2, "TDS": 3, "QID": 4}  # SOS: unknown, not counted
UNIT_MG = {"mg": 1.0, "g": 1000.0, "mcg": 0.001}
CRITICAL_OVERDOSE = {"paracetamol"}  # liver toxicity above the ceiling


def _has_class(db, drug_id: str, cls: str) -> bool:
    d = db[drug_id]
    return d.drug_class == cls or any(i in db and db[i].drug_class == cls for i, _ in d.ingredients)


def _label(db, drug_id: str) -> str:
    d = db[drug_id]
    brand = d.surface_forms[0] if d.ingredients and d.surface_forms else ""
    return f"{brand.title()} ({d.generic})" if brand else d.generic


def _duplicates(note: ClinicalNote, db) -> list[SafetyFlag]:
    out: list[SafetyFlag] = []
    by_ing: dict[str, list[str]] = {}
    for m in note.medications:
        for ing, _ in db[m.drug_id].components():
            by_ing.setdefault(ing, [])
            if m.drug_id not in by_ing[ing]:
                by_ing[ing].append(m.drug_id)
    for ing, srcs in by_ing.items():
        if len(srcs) > 1 and ing in db:
            names = " and ".join(_label(db, s) for s in srcs)
            out.append(SafetyFlag("duplicate_ingredient", "major",
                                  f"{db[ing].generic} is in more than one prescribed medicine: {names}. Check this is intended."))
    nsaids = {i for m in note.medications for i, _ in db[m.drug_id].components() if i in db and db[i].drug_class == "nsaid"}
    if len(nsaids) > 1:
        out.append(SafetyFlag("two_nsaids", "major",
                              "Two different NSAIDs prescribed together (" + ", ".join(sorted(db[i].generic for i in nsaids))
                              + "): more stomach-bleeding and kidney risk, usually no extra benefit."))
    return out


def _daily_dose(note: ClinicalNote, db) -> list[SafetyFlag]:
    total: dict[str, float] = {}
    for m in note.medications:
        n = PER_DAY.get(m.frequency or "")
        if not n:
            continue
        d = db[m.drug_id]
        if d.ingredients:  # combination: assume one tablet per dose unless a tablet count was captured
            tabs = m.dose_value if (m.dose_unit or "").startswith("tab") and m.dose_value else 1.0
            for ing, mg in d.ingredients:
                if mg:
                    total[ing] = total.get(ing, 0.0) + mg * tabs * n
        elif m.dose_value and (m.dose_unit or "mg") in UNIT_MG:
            total[m.drug_id] = total.get(m.drug_id, 0.0) + m.dose_value * UNIT_MG[m.dose_unit or "mg"] * n
    out = []
    for ing, mg in total.items():
        cap = db[ing].max_daily_mg if ing in db else None
        if cap and mg > cap + 1e-6:
            sev = "critical" if ing in CRITICAL_OVERDOSE else "major"
            out.append(SafetyFlag("dose_above_max", sev,
                                  f"{db[ing].generic}: {mg:g} mg a day across the prescription, above the usual adult maximum of {cap:g} mg/day."))
    return out


# ---------------- pregnancy and children (v0.3) ----------------
# Need age / weight / pregnancy on the note (said in the consult or set by the
# doctor in the draft). Wording says "usually avoided" on purpose: these are
# prompts to double-check, and the rule list must be reviewed by doctors.

PREGNANCY_AVOID = {  # drug class -> (severity, why)
    "arb": ("critical", "ARBs can harm the baby's kidneys and are not used in pregnancy"),
    "statin": ("major", "statins are usually stopped during pregnancy"),
    "tetracycline": ("major", "tetracyclines can affect the baby's teeth and bones"),
    "fluoroquinolone": ("major", "fluoroquinolones are usually avoided in pregnancy"),
    "nsaid": ("major", "NSAIDs are usually avoided in pregnancy, especially after 20 weeks"),
}
LOW_DOSE_ASPIRIN_MG = 150
CHILD_AGE = 12  # below this, weight-based dosing applies
PAED_MG_PER_KG = {"paracetamol": (15, 60), "ibuprofen": (10, 40)}  # (per dose, per day), usual maxima


_STRENGTH = [  # applied to the text right after the medicine's name
    (re.compile(r"(\d+(?:\.\d+)?)\s*mg\s*(?:/|per|in)\s*(\d+(?:\.\d+)?)\s*ml", re.I), lambda m: float(m[1]) / float(m[2])),
    (re.compile(r"^\W*(\d{2,3})\s*(?:/\s*5\s*(?:ml)?\s*)?(?:syrup|syp|syr|suspension|susp)\b", re.I), lambda m: float(m[1]) / 5),
]


def liquid_strength(m, db) -> float | None:
    """mg per ml of a syrup, only when it was said ("Calpol 250 syrup" = 250 mg/5 ml, "120 mg/5 ml")."""
    text = (m.evidence or "").lower()
    for form in sorted(db[m.drug_id].surface_forms, key=len, reverse=True):
        i = re.search(r"\b" + re.escape(form.lower()) + r"\b", text)
        if i:
            window = re.split(r"[.;\n]", text[i.end(): i.end() + 40])[0]
            for rx, f in _STRENGTH:
                hit = rx.search(window)
                if hit:
                    return f(hit)
            return None
    return None


def _per_dose_mg(m, db) -> dict[str, float]:
    """mg of each active ingredient in one dose (empty when it can't be worked out, e.g. syrup of unknown strength)."""
    d = db[m.drug_id]
    if m.dose_unit == "ml" and not d.ingredients:
        k = liquid_strength(m, db)
        return {m.drug_id: m.dose_value * k} if k and m.dose_value else {}
    if d.ingredients:
        tabs = m.dose_value if (m.dose_unit or "").startswith("tab") and m.dose_value else 1.0
        return {ing: mg * tabs for ing, mg in d.ingredients if mg}
    if m.dose_value and (m.dose_unit or "mg") in UNIT_MG:
        return {m.drug_id: m.dose_value * UNIT_MG[m.dose_unit or "mg"]}
    return {}


def _classes(db, drug_id: str) -> set[str]:
    d = db[drug_id]
    return {d.drug_class} | {db[i].drug_class for i, _ in d.ingredients if i in db}


def _pregnancy(note: ClinicalNote, db) -> list[SafetyFlag]:
    if note.pregnant is not True:
        return []
    out: list[SafetyFlag] = []
    for m in note.medications:
        dose = _per_dose_mg(m, db)
        for cls in sorted(_classes(db, m.drug_id) & PREGNANCY_AVOID.keys()):
            if cls == "nsaid" and set(dose) <= {"aspirin"} and dose.get("aspirin", 0) and dose["aspirin"] <= LOW_DOSE_ASPIRIN_MG:
                out.append(SafetyFlag("pregnancy_low_dose_aspirin", "minor",
                                      f"{_label(db, m.drug_id)} {dose['aspirin']:g} mg in a pregnant patient: low-dose aspirin is sometimes intended; confirm."))
                continue
            sev, why = PREGNANCY_AVOID[cls]
            out.append(SafetyFlag("pregnancy_caution", sev, f"{_label(db, m.drug_id)} prescribed and the patient is pregnant: {why}."))
    return out


def _child(note: ClinicalNote, db) -> list[SafetyFlag]:
    age = note.age_years
    if age is None or age >= 18:
        return []
    out: list[SafetyFlag] = []
    years = f"{age:g}-year-old" if age >= 1 else f"{round(age * 12):g}-month-old"
    for m in note.medications:
        cls = _classes(db, m.drug_id)
        comps = {i for i, _ in db[m.drug_id].components()}
        name = _label(db, m.drug_id)
        if "aspirin" in comps and age < 16:
            out.append(SafetyFlag("child_aspirin", "major", f"{name} for a {years}: aspirin is avoided under 16 (Reye's syndrome)."))
        if "tramadol" in comps and age < 12:
            out.append(SafetyFlag("child_tramadol", "critical", f"{name} for a {years}: tramadol is not used under 12 (breathing risk)."))
        if "fluoroquinolone" in cls:
            out.append(SafetyFlag("child_fluoroquinolone", "major", f"{name} for a {years}: fluoroquinolones are generally avoided in children; confirm indication."))
        if "tetracycline" in cls and age < 8:
            out.append(SafetyFlag("child_tetracycline", "major", f"{name} for a {years}: tetracyclines can stain teeth under 8."))

    if age >= CHILD_AGE:
        return out
    paed = [m for m in note.medications if {i for i, _ in db[m.drug_id].components()} & PAED_MG_PER_KG.keys()]
    if paed and not note.weight_kg:
        out.append(SafetyFlag("child_no_weight", "minor",
                              f"Child ({years}): weight not recorded, so the {', '.join(sorted({_label(db, m.drug_id) for m in paed}))} dose per kg can't be checked."))
        return out
    daily: dict[str, float] = {}
    for m in paed:
        n = PER_DAY.get(m.frequency or "")
        if m.dose_unit == "ml" and not _per_dose_mg(m, db):
            out.append(SafetyFlag("child_syrup_strength_unknown", "minor",
                                  f"{_label(db, m.drug_id)} {m.dose_value or 0:g} ml: syrup strength (mg per 5 ml) not captured, so the dose per kg can't be checked."))
            continue
        for ing, mg in _per_dose_mg(m, db).items():
            if ing not in PAED_MG_PER_KG:
                continue
            per_kg = mg / note.weight_kg
            cap_dose, _ = PAED_MG_PER_KG[ing]
            if per_kg > cap_dose + 1e-6:
                out.append(SafetyFlag("child_dose_per_kg", "major",
                                      f"{_label(db, m.drug_id)}: {mg:g} mg per dose is {per_kg:.0f} mg/kg for a child weighing {note.weight_kg:g} kg; usual maximum is {cap_dose} mg/kg per dose."))
            if n:
                daily[ing] = daily.get(ing, 0.0) + mg * n
    for ing, mg in daily.items():
        per_kg = mg / note.weight_kg
        cap = PAED_MG_PER_KG[ing][1]
        if per_kg > cap + 1e-6:
            out.append(SafetyFlag("child_daily_per_kg", "critical" if ing in CRITICAL_OVERDOSE else "major",
                                  f"{db[ing].generic}: {mg:g} mg a day is {per_kg:.0f} mg/kg/day for a child weighing {note.weight_kg:g} kg; usual maximum is {cap} mg/kg/day."))
    return out
