"""Deterministic safety checks run on every note before it is shown.

These are guardrails, not clinical decision support: each flag tells the
doctor *why* it fired and points at the evidence. Rules are intentionally
few and conservative.
"""
from __future__ import annotations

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
