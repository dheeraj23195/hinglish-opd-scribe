"""Turn consults written by outside writers (plain-text kit) into our gold JSONL.

    python scripts/import_outside_consults.py data/outside/raw/*.txt --out data/outside/outside_v1.jsonl

Writers use plain words ("body ache", "Dolo 650", "1-0-1", "3 days"); this maps
them to our concept and drug ids. Anything it cannot map is NOT dropped: it is
listed under "unmapped" in the output and printed as a lexicon gap, because a
term our lexicon does not know is exactly the kind of error the test should
expose. See docs/outside_consult_kit.md for the writer's format.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from opdscribe.lexicon import concepts, drugs  # noqa: E402

# plain-English synonyms writers are likely to use (kept small and explicit)
SYNONYMS = {
    "body ache": "body_ache", "bodyache": "body_ache", "myalgia": "body_ache", "sore throat": "sore_throat",
    "throat pain": "sore_throat", "running nose": "runny_nose", "runny nose": "runny_nose", "cold": "runny_nose",
    "loose motions": "diarrhoea", "loose motion": "diarrhoea", "diarrhea": "diarrhoea", "stomach pain": "abdominal_pain",
    "pain abdomen": "abdominal_pain", "breathlessness": "breathlessness", "shortness of breath": "breathlessness",
    "burning urination": "dysuria", "burning micturition": "dysuria", "weakness": "fatigue", "tiredness": "fatigue",
    "acidity": "heartburn", "poor appetite": "loss_of_appetite", "no appetite": "loss_of_appetite", "giddiness": "dizziness",
    "diabetes": "t2dm", "type 2 diabetes": "t2dm", "sugar": "t2dm", "high bp": "hypertension", "bp": "hypertension",
    "high blood pressure": "hypertension", "thyroid": "hypothyroidism", "viral fever": "viral_fever",
    "common cold": "viral_urti", "urti": "viral_urti", "viral urti": "viral_urti", "acute gastroenteritis": "gastroenteritis",
    "age": "gastroenteritis", "uti": "uti", "urine infection": "uti", "enteric fever": "typhoid", "sore throat infection": "pharyngitis",
    "penicillin": "penicillin_allergy", "sulfa": "sulfonamide_allergy", "sulpha": "sulfonamide_allergy",
    "sulfonamide": "sulfonamide_allergy", "aspirin": "aspirin_allergy", "nkda": "no_known_allergy", "none": "no_known_allergy",
}
FREQ = {"od": "OD", "once": "OD", "once a day": "OD", "1-0-0": "OD", "0-0-1": "HS", "0-1-0": "OD", "bd": "BD", "bid": "BD",
        "twice": "BD", "twice a day": "BD", "1-0-1": "BD", "1-1-0": "BD", "0-1-1": "BD", "tds": "TDS", "tid": "TDS",
        "thrice": "TDS", "three times a day": "TDS", "1-1-1": "TDS", "qid": "QID", "four times a day": "QID",
        "hs": "HS", "at night": "HS", "bedtime": "HS", "sos": "SOS", "as needed": "SOS", "if needed": "SOS"}
VITALS = {"temperature": "temperature", "temp": "temperature", "bp": "bp", "blood pressure": "bp", "pulse": "pulse",
          "spo2": "spo2", "oxygen": "spo2", "fasting sugar": "fasting_glucose", "fbs": "fasting_glucose"}
FLAGS = {"antibiotic for viral": "antibiotic_for_viral", "allergy conflict": "allergy_conflict",
         "nsaid in dengue": "nsaid_in_dengue", "duplicate": "duplicate_ingredient", "duplicate drug": "duplicate_ingredient",
         "dose above max": "dose_above_max", "overdose": "dose_above_max", "two nsaids": "two_nsaids"}


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9/ +-]", " ", s.lower())).strip()


def concept_id(term: str, cats: set[str]) -> str | None:
    t = _norm(term)
    if t in SYNONYMS and concepts()[SYNONYMS[t]].category in cats:
        return SYNONYMS[t]
    for cid, c in concepts().items():
        if c.category not in cats:
            continue
        names = {cid.replace("_", " "), _norm(c.preferred_term)} | {_norm(s) for s in c.surface_forms}
        if t in names:
            return cid
    return None


def drug_id(term: str) -> str | None:
    t = _norm(term)
    t2 = re.sub(r"\s+\d+(\.\d+)?\s*(mg|ml|g|mcg)?$", "", t)  # "Dolo 650" -> "dolo"
    for did, d in drugs().items():
        names = {did.replace("_", " "), _norm(d.generic)} | {_norm(s) for s in d.surface_forms}
        if t in names or t2 in names:
            return did
    return None


def days(s: str) -> float | None:
    m = re.search(r"(\d+(?:\.\d+)?)\s*(day|days|d|week|weeks|w|month|months)\b", s.lower())
    if not m:
        return None
    n, u = float(m.group(1)), m.group(2)
    return n * (7 if u.startswith("w") else 30 if u.startswith("m") else 1)


def parse_block(text: str, unmapped: list[str]) -> tuple[dict, list[dict], dict]:
    head, _, rest = text.partition("[answer]")
    meta, turns = {}, []
    for line in head.splitlines():
        line = line.strip()
        if not line:
            continue
        k, sep, v = line.partition(":")
        key = k.strip().lower()
        if sep and key in {"id", "writer", "date", "scenario", "patient id", "visit"}:
            meta[key] = v.strip()
        elif sep and key in {"d", "doctor"}:
            turns.append({"speaker": "doctor", "text": v.strip()})
        elif sep and key in {"p", "patient", "a", "attendant"}:
            turns.append({"speaker": "patient", "text": v.strip()})
        elif turns:
            turns[-1]["text"] += " " + line
    ans = {}
    for line in rest.splitlines():
        k, sep, v = line.partition(":")
        if sep:
            ans[k.strip().lower()] = v.strip()

    def items(key):
        return [x.strip() for x in re.split(r";", ans.get(key, "")) if x.strip() and x.strip() != "-"]

    g = {"symptoms": [], "history": [], "diagnoses": [], "allergies": [], "medications": [], "vitals": [],
         "follow_up_days": days(ans.get("follow-up", ans.get("follow up", ""))), "expected_flags": []}
    for it in items("symptoms"):
        m = re.match(r"(.+?)\s*\((.*)\)\s*$", it)
        name, info = (m.group(1), m.group(2)) if m else (it, "yes")
        cid = concept_id(name, {"symptom"})
        if cid is None:
            unmapped.append(f"symptom: {name}")
            continue
        present = not re.match(r"\s*(no|denies|absent|-)\b", info.lower())
        g["symptoms"].append({"concept_id": cid, "present": present, "duration_days": days(info)})
    for key, field_, cats in (("history", "history", {"condition"}), ("diagnosis", "diagnoses", {"condition"})):
        for it in items(key):
            cid = concept_id(it, cats)
            (g[field_].append(cid) if cid else unmapped.append(f"{key}: {it}"))
    for it in items("allergies"):
        cid = concept_id(it, {"allergy"}) or concept_id(it + " allergy", {"allergy"})
        (g["allergies"].append(cid) if cid else unmapped.append(f"allergy: {it}"))
    for it in items("medicines"):
        parts = [p.strip() for p in it.split("|")]
        did = drug_id(parts[0])
        if did is None:
            unmapped.append(f"medicine: {parts[0]}")
            continue
        dose = re.search(r"(\d+(?:\.\d+)?)\s*(mg|ml|g|mcg|tab|tablet|puff)s?\b", parts[1].lower()) if len(parts) > 1 else None
        if dose is None:  # "Dolo 650" carries the dose in the name
            dm = re.search(r"\b(\d{2,4})\b", parts[0])
            dose_v, dose_u = (float(dm.group(1)), "mg") if dm else (None, None)
        else:
            dose_v, dose_u = float(dose.group(1)), dose.group(2).replace("tablet", "tab")
        freq = FREQ.get(_norm(parts[2])) if len(parts) > 2 else None
        if len(parts) > 2 and parts[2] and freq is None:
            unmapped.append(f"frequency: {parts[2]}")
        g["medications"].append({"drug_id": did, "dose_value": dose_v, "dose_unit": dose_u, "frequency": freq,
                                 "duration_days": days(parts[3]) if len(parts) > 3 else None})
    for it in items("vitals"):
        m = re.match(r"([a-z0-9 ]+?)\s*[:=]?\s*(\d+(?:\.\d+)?)(?:\s*/\s*(\d+))?", it.lower())
        if not m or _norm(m.group(1)) not in VITALS:
            unmapped.append(f"vital: {it}")
            continue
        g["vitals"].append({"name": VITALS[_norm(m.group(1))], "value": float(m.group(2)),
                            "value2": float(m.group(3)) if m.group(3) else None})
    for it in items("flags"):
        f = FLAGS.get(_norm(it))
        (g["expected_flags"].append(f) if f else unmapped.append(f"flag: {it}"))
    return meta, turns, g


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out, gaps = [], {}
    for f in a.files:
        for block in re.split(r"^={3,}\s*$", Path(f).read_text(encoding="utf-8"), flags=re.M):
            if "[answer]" not in block:
                continue
            unmapped: list[str] = []
            meta, turns, g = parse_block(block, unmapped)
            cid = meta.get("id") or f"OX-{len(out) + 1:03d}"
            out.append({"consult_id": cid, "patient_id": meta.get("patient id", cid), "visit_no": int(meta.get("visit", 1) or 1),
                        "date": meta.get("date", ""), "scenario": meta.get("scenario", ""), "writer": meta.get("writer", ""),
                        "source": "outside", "turns": turns, "gold": g, "unmapped": unmapped})
            for u in unmapped:
                gaps[u] = gaps.get(u, 0) + 1
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in out), encoding="utf-8")
    print(f"{len(out)} consults -> {a.out}")
    if gaps:
        print("Terms our lexicon does not know yet (lexicon gaps, kept as unmapped):")
        for k, v in sorted(gaps.items(), key=lambda x: -x[1]):
            print(f"  {v:3d}  {k}")


if __name__ == "__main__":
    main()
