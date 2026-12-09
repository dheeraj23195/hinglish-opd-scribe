"""Age / weight / pregnancy extraction and the checks that use them."""
import json
from pathlib import Path

from opdscribe import fhir
from opdscribe.patient_context import extract_context
from opdscribe.pipeline import Scribe
from opdscribe.schema import Turn

ROOT = Path(__file__).resolve().parents[1]
T = Turn


def ctx(*lines):
    return extract_context([T(s, t) for s, t in lines])


def test_age_weight_and_not_durations():
    assert ctx(("patient", "Main 45 saal ka hoon, 3 din se bukhar"))["age_years"] == 45
    assert ctx(("patient", "10 saal ki diabetes hai, 5 saal se BP"))["age_years"] is None  # durations, not age
    assert ctx(("doctor", "Aapki umar kya hai?"), ("patient", "52"))["age_years"] == 52
    c = ctx(("attendant", "Ye 5 saal ki bachchi hai, wajan 18 kilo"))
    assert (c["age_years"], c["weight_kg"]) == (5, 18)
    assert ctx(("attendant", "8 mahine ka baby hai, weight 7.5 kg"))["age_years"] == 0.67
    assert ctx(("patient", "Dolo 650, BP 130/80, pulse 102, sugar 180")) == {"age_years": None, "weight_kg": None, "pregnant": None}


def test_pregnancy_statements_questions_and_doctor_remarks():
    assert ctx(("patient", "Main pregnant hoon, teen mahine"))["pregnant"] is True
    assert ctx(("patient", "मैं पेट से हूँ"))["pregnant"] is True
    assert ctx(("patient", "pregnant nahi hoon"))["pregnant"] is False
    assert ctx(("doctor", "Aap pregnant to nahi?"), ("patient", "nahi"))["pregnant"] is False
    assert ctx(("doctor", "Koi chance hai pregnancy ka?"), ("patient", "haan ho sakta hai"))["pregnant"] is True
    assert ctx(("doctor", "Pregnancy mein ye dawai nahi dete"))["pregnant"] is None  # general remark
    assert ctx(("doctor", "pregnancy test karwa lo"))["pregnant"] is None


def test_no_context_found_in_existing_consults():
    from opdscribe.sim.gold import turns_of

    for f in ("data/synthetic/consults.jsonl", "data/heldout/heldout.jsonl", "data/heldout/heldout_v2.jsonl"):
        for line in (ROOT / f).read_text(encoding="utf-8").splitlines():
            c = json.loads(line)
            assert extract_context(turns_of(c)) == {"age_years": None, "weight_kg": None, "pregnant": None}, c["consult_id"]


def run(*lines):
    return Scribe().run([T(s, t) for s, t in lines], "Z", "Z1", "2026-12-09", save=False)


def kinds(r):
    return {(f.kind, f.severity) for f in r.note.safety_flags}


def test_child_paracetamol_per_kg():
    r = run(("attendant", "Ye 5 saal ki bachchi hai, wajan 18 kilo, 2 din se bukhar"), ("doctor", "Dolo 650 din mein teen baar, teen din."))
    assert {("child_dose_per_kg", "major"), ("child_daily_per_kg", "critical")} <= kinds(r)
    ok = run(("attendant", "Ye 5 saal ki bachchi hai, wajan 18 kilo"), ("doctor", "Calpol 250 mg din mein teen baar."))
    assert not {k for k, _ in kinds(ok)} & {"child_dose_per_kg", "child_daily_per_kg"}  # 13.9 mg/kg, 42 mg/kg/day
    no_wt = run(("attendant", "Ye 5 saal ka bachcha hai"), ("doctor", "Calpol 250 mg din mein teen baar."))
    assert ("child_no_weight", "minor") in kinds(no_wt)


def test_child_drug_classes():
    assert ("child_fluoroquinolone", "major") in kinds(run(("attendant", "10 saal ka beta hai, wajan 30 kilo"), ("doctor", "Ciplox 250 din mein do baar paanch din")))
    assert ("child_tramadol", "critical") in kinds(run(("attendant", "9 saal ka beta hai"), ("doctor", "Ultracet din mein do baar")))


def test_pregnancy_flags_and_low_dose_aspirin():
    r = run(("patient", "Main pregnant hoon, teen mahine"), ("doctor", "Telma 40 roz ek baar, aur Combiflam SOS."))
    assert {("pregnancy_caution", "critical"), ("pregnancy_caution", "major")} <= kinds(r)
    a = run(("patient", "main pregnant hoon"), ("doctor", "Ecosprin 75 raat ko ek."))
    assert kinds(a) == {("pregnancy_low_dose_aspirin", "minor")}
    adult = run(("patient", "Main 40 saal ka hoon"), ("doctor", "Telma 40 roz ek baar."))
    assert not {k for k, _ in kinds(adult)} & {"pregnancy_caution", "child_dose_per_kg"}


def test_context_reaches_note_and_valid_fhir():
    r = run(("attendant", "Ye 5 saal ki bachchi hai, wajan 18 kilo"), ("patient", "pregnant nahi"), ("doctor", "Calpol 250 mg TDS"))
    fhir.validate(r.fhir_bundle)
    codes = {e["resource"].get("code", {}).get("coding", [{}])[0].get("code") for e in r.fhir_bundle["entry"]}
    assert {"29463-7", "82810-3"} <= codes
    assert "Patient: 5 y, 18 kg, not pregnant" in r.markdown


def test_doctor_edit_sets_context():
    s = Scribe()
    r = s.run([T("doctor", "Dolo 650 din mein teen baar")], "Z", "Z2", "2026-12-09", save=False)
    assert not any(f.kind.startswith("child") for f in r.note.safety_flags)
    r.note.age_years, r.note.weight_kg = 4, 15
    assert any(f.kind == "child_daily_per_kg" for f in s.finalize(r.note).note.safety_flags)


def test_child_syrup_strength_from_brand_number():
    kid = ("attendant", "4 saal ka bachcha hai, wajan 15 kilo")
    hi = run(kid, ("doctor", "Calpol 250 syrup 7.5 ml din mein teen baar"))  # 375 mg = 25 mg/kg
    assert {("child_dose_per_kg", "major"), ("child_daily_per_kg", "critical")} <= kinds(hi)
    unknown = run(kid, ("doctor", "Calpol syrup 5 ml din mein teen baar"))
    assert ("child_syrup_strength_unknown", "minor") in kinds(unknown)
    ok = run(kid, ("doctor", "Calpol 250 syrup 4 ml din mein teen baar"))  # 200 mg = 13 mg/kg, 40 mg/kg/day
    assert not {k for k, _ in kinds(ok)} & {"child_dose_per_kg", "child_daily_per_kg", "child_syrup_strength_unknown"}


def test_syrup_strength_said_before_volume():
    from opdscribe.extract import extract

    m = extract([T("doctor", "Crocin 120 mg/5 ml syrup 10 ml TDS")]).medications[0]
    assert (m.dose_value, m.dose_unit) == (10.0, "ml")
    r = run(("attendant", "4 saal ka bachcha hai, wajan 15 kilo"), ("doctor", "Crocin 120 mg/5 ml syrup 10 ml TDS"))
    assert ("child_dose_per_kg", "major") in kinds(r)  # 240 mg = 16 mg/kg
