"""Tests for cross-script normalisation, dosing notation and metric calibration."""
from opdscribe.crossscript import preprocess, skeleton
from opdscribe.extract import extract
from opdscribe.metrics import cs_wer
from opdscribe.metrics.calibrate import agreement, fit_weights
from opdscribe.normalize import romanize, tokenize
from opdscribe.schema import Turn


def T(*pairs):
    return [Turn(s, t) for s, t in pairs]


def test_hindi_number_words():
    assert preprocess("डोलो साढ़े छह सौ") == "dolo 650"
    assert preprocess("बीपी एक सौ पचास बाई छियानवे") == "bp 150 by 96"
    assert preprocess("दवाई दो") == "दवाई दो"  # "do" = give, not 2


def test_devanagari_drug_names_match_by_skeleton():
    for dev, lat in [("पैरासिटामोल", "paracetamol"), ("मेटफॉर्मिन", "metformin"), ("अमोक्सिसिलिन", "amoxicillin")]:
        assert skeleton(romanize(dev)) == skeleton(lat)


def test_fully_devanagari_consult():
    n = extract(T(("patient", "तीन दिन से बुखार है।"), ("doctor", "पैरासिटामोल साढ़े छह सौ दिन में तीन बार, तीन दिन के लिए।")))
    assert [(f.concept_id, f.duration_days) for f in n.findings] == [("fever", 3.0)]
    m = n.medications[0]
    assert (m.drug_id, m.dose_value, m.frequency, m.duration_days) == ("paracetamol", 650, "TDS", 3)


def test_indian_dosing_notation():
    n = extract(T(("doctor", "Glycomet 500 mg 1-0-1 khane ke baad, ek mahine.")))
    m = n.medications[0]
    assert (m.frequency, m.duration_days) == ("BD", 30)


def test_dose_per_day_is_not_course_length():
    n = extract(T(("doctor", "Sirf paracetamol 650 din mein teen baar lijiye.")))
    assert n.medications[0].duration_days is None


def test_intensifier_inside_phrase_and_qa_with_other_concepts():
    n = extract(T(("patient", "Gala bahut kharab hai."), ("doctor", "Saans phool rahi hai?"),
                  ("patient", "Haan, do hafte se. Mujhe dama hai.")))
    f = {x.concept_id: x for x in n.findings}
    assert f["sore_throat"].present and f["breathlessness"].duration_days == 14 and "asthma" in f


def test_calibration_agreement_and_fit():
    items = [{"item_id": f"R{i}", "category": c} for i, c in enumerate(["DRUG", "DRUG", "FILLER", "FILLER", "NEGATION", "OTHER"])]
    a = {"R0": 4, "R1": 4, "R2": 0, "R3": 0, "R4": 4, "R5": 1}
    b = {"R0": 4, "R1": 3, "R2": 0, "R3": 1, "R4": 4, "R5": 1}
    ag = agreement({"a": a, "b": b})
    assert ag["alpha"] > 0.8 and ag["weighted_kappa"] > 0.8
    w = fit_weights(items, {"a": a, "b": b})
    assert w["NEGATION"] == 5.0 and w["FILLER"] < w["OTHER"] < w["DRUG"]
    ref = tokenize("antibiotic ki zarurat nahi hai")
    assert cs_wer(ref, tokenize("antibiotic ki zarurat hai"), weights=w)["cs_wer"] > 0.3


# ---------------- v0.3 safety: duplicates and daily-dose ceilings ----------------

def _meds(*meds):
    from opdscribe.schema import ClinicalNote, Medication
    return ClinicalNote("P", "E", "2026-12-09", medications=[Medication(*m) for m in meds])


def test_duplicate_paracetamol_across_brand_and_combination():
    from opdscribe.safety import check
    note = _meds(("paracetamol", 650, "mg", "TDS"), ("sinarest", None, None, "TDS"))
    kinds = {f.kind for f in check(note)}
    assert "duplicate_ingredient" in kinds
    # 650*3 + 500*3 = 3450 mg: duplicate, but under 4 g
    assert "dose_above_max" not in kinds


def test_paracetamol_over_4g_is_critical():
    from opdscribe.safety import check
    note = _meds(("paracetamol", 1000, "mg", "QID"), ("combiflam", None, None, "TDS"))
    flags = [f for f in check(note) if f.kind == "dose_above_max"]
    assert flags and flags[0].severity == "critical" and "4975" in flags[0].message


def test_two_nsaids_and_ceiling_for_single_drug():
    from opdscribe.safety import check
    note = _meds(("diclofenac", 100, "mg", "BD"), ("combiflam", None, None, "BD"))
    kinds = [f.kind for f in check(note)]
    assert "two_nsaids" in kinds and "dose_above_max" in kinds  # diclofenac 200 mg/day > 150


def test_no_false_alarm_on_normal_prescription():
    from opdscribe.safety import check
    note = _meds(("paracetamol", 650, "mg", "TDS"), ("cetirizine", 10, "mg", "OD"), ("pantoprazole", 40, "mg", "OD"))
    assert check(note) == []


def test_extracts_indian_brands_and_combos():
    from opdscribe.extract import extract
    from opdscribe.schema import Turn
    note = extract([Turn("patient", "Do din se sar dard aur zukaam hai."),
                    Turn("doctor", "Sinarest din mein teen baar teen din ke liye, aur Pan D subah khali pet. Dolo 650 bhi din mein teen baar.")],
                   "P", "E", "2026-12-09")
    ids = {m.drug_id for m in note.medications}
    assert {"sinarest", "pan_d", "paracetamol"} <= ids


# ---------------- v0.3: patient summary and doctor edits ----------------

def test_patient_summary_hindi_and_roman():
    from opdscribe import patient_summary as P
    from opdscribe.memory import PatientMemory
    from opdscribe.pipeline import Scribe
    from opdscribe.schema import Turn
    r = Scribe(PatientMemory(":memory:")).run(
        [Turn("patient", "Mujhe penicillin se allergy hai. Teen din se bukhar."),
         Turn("doctor", "Viral fever hai. Dolo 650 din mein teen baar teen din ke liye. 5 din baad dobara aaiye.")],
        "P", "E", "2026-12-09", save=False)
    hi, ro = P.summary(r.note, True), P.summary(r.note, False)
    assert "Dolo 650 (Paracetamol 650 mg)" in hi and "दिन में 3 बार" in hi and "3 दिन तक" in hi
    assert "penicillin" in hi.lower() and "5 दिन बाद" in hi
    assert "din mein 3 baar" in ro and "Dobara dikhayein" in ro


def test_doctor_edit_reruns_safety_checks():
    import copy
    from opdscribe.memory import PatientMemory
    from opdscribe.pipeline import Scribe
    from opdscribe.schema import Medication, Turn
    s = Scribe(PatientMemory(":memory:"))
    r = s.run([Turn("doctor", "Dolo 650 din mein teen baar teen din ke liye.")], "P", "E", "2026-12-09", save=False)
    assert not r.note.safety_flags
    edited = copy.deepcopy(r.note)
    edited.medications[0].dose_value, edited.medications[0].frequency = 1000, "QID"
    edited.medications.append(Medication("sinarest", None, None, "TDS", 3))
    kinds = {f.kind for f in s.finalize(edited).note.safety_flags}
    assert {"dose_above_max", "duplicate_ingredient"} <= kinds
    assert s.memory.visits() == []  # nothing saved until the doctor confirms


def test_outside_consult_import_maps_terms_and_reports_gaps(tmp_path):
    import json
    import subprocess
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    raw = (root / "data/outside/EXAMPLE.txt").read_text(encoding="utf-8")
    raw += "\n===\nid: OX-T2\nD: Kya hua?\nP: Kamar mein dard.\nD: Zentel ek goli raat ko.\n\n[answer]\n" \
           "symptoms: back pain (yes); hiccups (yes)\nmedicines: Zentel | 400 mg | HS | 1 day; Wondercillin | 1 tab | BD | 2 days\nflags: -\n"
    f = tmp_path / "raw.txt"
    f.write_text(raw, encoding="utf-8")
    out = tmp_path / "o.jsonl"
    p = subprocess.run([sys.executable, str(root / "scripts/import_outside_consults.py"), str(f), "--out", str(out)],
                       capture_output=True, text=True, check=True)
    rows = [json.loads(l) for l in out.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 2
    g = rows[0]["gold"]
    assert {"concept_id": "breathlessness", "present": False, "duration_days": None} in g["symptoms"]
    assert [m["drug_id"] for m in g["medications"]] == ["paracetamol", "cetirizine"]
    assert rows[1]["gold"]["medications"][0]["drug_id"] == "albendazole"
    assert "symptom: hiccups" in rows[1]["unmapped"] and "medicine: Wondercillin" in rows[1]["unmapped"]
    assert "lexicon gaps" in p.stdout


def test_no_new_drug_false_hits_in_consults():
    """Every drug name the matcher finds in our consults must be a prescribed drug,
    or one of the known non-prescription mentions (allergies, 'mat lena')."""
    import json
    from pathlib import Path
    from opdscribe.lexicon import Matcher
    from opdscribe.normalize import normalize_text
    root = Path(__file__).resolve().parents[1]
    known = {"aspirin", "disprin", "brufen", "septran", "combiflam", "amoxicillin", "voveran"}  # allergy / "don't take" mentions
    m, bad = Matcher(), set()
    for f in ("data/synthetic/consults.jsonl", "data/heldout/heldout.jsonl", "data/heldout/heldout_v2.jsonl"):
        for line in (root / f).read_text(encoding="utf-8").splitlines():
            c = json.loads(line)
            gold = {x["drug_id"] for x in c["gold"]["medications"]}
            for t in c["turns"]:
                toks = normalize_text(t["text"])
                for x in m.find(toks, {"drug"}):
                    surface = " ".join(toks[x.start:x.end])
                    if x.ref_id not in gold and surface not in known:
                        bad.add((c["consult_id"], surface, x.ref_id))
    assert not bad, bad


def test_hint_collapse_rule():
    from opdscribe.asr.hints import collapsed
    assert collapsed("And", 11.8)                                   # whole prescription lost
    assert collapsed("Seek hai, sectron nahi denge.", 12.3)
    assert not collapsed("Croak Thora Red Hai, Ye Viral Auti Hai, Antibiotic Ki Zaroorat Nahi, Cetirizine 10 mg", 12.4)
    assert not collapsed("Clasizocam", 1.2)                          # short clips are never judged


def test_last_visit_dose_is_not_todays_prescription():
    """ASR often drops the '?' in 'Pichli baar Glycomet 500 diya tha, le rahe ho?' (held-out v2, V2-02)."""
    from opdscribe.extract import extract
    from opdscribe.schema import Turn

    turns = [Turn("doctor", "पिछली बार ग्लाइकमत 500 ग्लाइ था, ले रहे हो।"), Turn("patient", "हाँ"),
             Turn("doctor", "Glycomet 1000 mg, 1-0-1, खाने के बाद, एक महिने")]
    meds = extract(turns).medications
    assert [(m.drug_id, m.dose_value) for m in meds] == [("metformin", 1000.0)]
    # a turn that also changes something now still counts as a prescription
    assert extract([Turn("doctor", "Pehle wali dawai band, Telma 40 roz ek baar")]).medications[0].drug_id == "telmisartan"


def test_negation_stays_in_its_clause():
    """'Halki si khansi hai, balgam nahi' = cough present (the 'nahi' is about phlegm)."""
    from opdscribe.extract import extract
    from opdscribe.schema import Turn

    def f(turns):
        return {x.concept_id: x.present for x in extract(turns).findings}

    assert f([Turn("patient", "Halki si khansi hai, balgam nahi.")]) == {"cough": True}
    assert f([Turn("patient", "khansi nahi hai")]) == {"cough": False}
    assert f([Turn("patient", "bukhar nahi, khansi hai")]) == {"fever": False, "cough": True}
    assert f([Turn("doctor", "Khansi ya ulti?"), Turn("patient", "Nahi, bas bukhar.")])["fever"] is True
