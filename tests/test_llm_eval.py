"""Offline check of scripts/llm_eval.py with a fake LLM that returns the gold note."""
import importlib.util
import json
from pathlib import Path

from opdscribe.sim.gold import gold_note, turns_of

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("llm_eval", ROOT / "scripts/llm_eval.py")
llm_eval = importlib.util.module_from_spec(spec)
spec.loader.exec_module(llm_eval)


def fake_llm_for(c):
    g, ev = gold_note(c), turns_of(c)[0].text  # any real utterance passes the evidence check
    return lambda prompt: json.dumps({
        "findings": [{"concept_id": f.concept_id, "present": f.present, "duration_days": f.duration_days,
                      "is_diagnosis": f.is_diagnosis, "evidence": ev} for f in g.findings],
        "allergies": [{"concept_id": a.concept_id, "evidence": ev} for a in g.allergies],
        "medications": [{"drug_id": m.drug_id, "dose_value": m.dose_value, "dose_unit": m.dose_unit,
                         "frequency": m.frequency, "duration_days": m.duration_days, "evidence": ev} for m in g.medications],
        "vitals": [{"name": v.name, "value": v.value, "value2": v.value2, "evidence": ev} for v in g.vitals]})


def test_llm_eval_offline():
    c = json.loads((ROOT / "data/heldout/heldout.jsonl").read_text(encoding="utf-8").splitlines()[0])
    r = llm_eval.evaluate([c], fake_llm_for(c))
    assert not r["failures"]
    s = r["summary"]
    assert set(s) == {"rules", "llm", "hybrid"}
    assert s["llm"]["critical_per_consult"] == 0 and s["llm"]["missed_meds_per_consult"] == 0
    assert "| llm |" in llm_eval.table("x", s)


def test_llm_eval_records_failures():
    c = json.loads((ROOT / "data/heldout/heldout.jsonl").read_text(encoding="utf-8").splitlines()[0])

    def broken(prompt):
        raise RuntimeError("Gemini HTTP 429")

    r = llm_eval.evaluate([c], broken)
    assert r["failures"][0]["consult_id"] == c["consult_id"] and r["summary"] == {}


def test_gemini_needs_key(monkeypatch):
    import pytest

    from opdscribe.llm_extract import gemini_complete

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(RuntimeError):
        gemini_complete()
