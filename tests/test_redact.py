"""Redaction removes direct identifiers but never medical content."""
import json
from pathlib import Path

from opdscribe.pipeline import Scribe
from opdscribe.redact import redact_text, redact_turns
from opdscribe.schema import Turn

ROOT = Path(__file__).resolve().parents[1]


def test_names_phones_ids_are_hidden():
    assert redact_text("Mera naam Ramesh Kumar hai, 45 saal")[0] == "Mera naam [NAME] hai, 45 saal"
    assert redact_text("my name is Sunita Devi. bukhar hai")[0] == "my name is [NAME]. bukhar hai"
    assert redact_text("मेरा नाम सुनीता है")[0] == "मेरा नाम [NAME] है"
    for phone in ("98765 43210", "+91-9876543210", "09876543210", "987-654-3210"):
        assert redact_text(f"number {phone} hai")[0] == "number [PHONE] hai"
    assert redact_text("aadhaar 1234 5678 9012")[0] == "aadhaar [ID]"
    assert redact_text("mail ramesh@gmail.com")[0] == "mail [EMAIL]"


def test_medical_content_is_never_touched():
    for s in ("Dolo 650 teen baar, BP 130/80, pulse 102", "temp 101.2, sugar 1800", "dawai ka naam Dolo hai",
              "mera naam kya likhoge", "Dolo 650 1-0-1 5 din"):
        assert redact_text(s) == (s, [])


def test_reply_to_name_question():
    turns = [Turn("doctor", "Aapka naam kya hai?"), Turn("patient", "Ramesh Kumar"),
             Turn("doctor", "aapka naam?"), Turn("patient", "haan ji"),
             Turn("doctor", "aapka naam?"), Turn("patient", "bukhar hai")]
    out, found = redact_turns(turns)
    assert [t.text for t in out][1::2] == ["[NAME]", "haan ji", "bukhar hai"]
    assert found == [("NAME", "Ramesh Kumar")]


def test_pipeline_hides_identifiers_from_note_and_fhir():
    turns = [Turn("patient", "Mera naam Ramesh Kumar hai, number 9876543210. Teen din se bukhar hai."),
             Turn("doctor", "Dolo 650 din mein teen baar, paanch din.")]
    r = Scribe().run(turns, "X9", "X9-1", "2026-12-09", save=False)
    blob = json.dumps(r.fhir_bundle, ensure_ascii=False) + r.markdown
    assert "Ramesh" not in blob and "9876543210" not in blob
    assert {k for k, _ in r.redactions} == {"NAME", "PHONE"}
    assert any(m.drug_id for m in r.note.medications) and any(f.concept_id == "fever" for f in r.note.findings)


def test_no_change_on_existing_consults():
    """None of our 91+ synthetic/held-out consults contains an identifier, so redaction must be a no-op."""
    from opdscribe.sim.gold import turns_of

    n = 0
    for f in ("data/synthetic/consults.jsonl", "data/heldout/heldout.jsonl", "data/heldout/heldout_v2.jsonl"):
        for line in (ROOT / f).read_text(encoding="utf-8").splitlines():
            turns = turns_of(json.loads(line))
            out, found = redact_turns(turns)
            assert found == [] and [t.text for t in out] == [t.text for t in turns], (f, found)
            n += 1
    assert n > 90
