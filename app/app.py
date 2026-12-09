"""Interactive demo: streamlit run app/app.py

Tab 1  Scribe: paste a Hinglish consult (or pick an example) -> editable draft
       (medicines, findings, allergies) with live safety checks, SOAP note,
       SNOMED-coded FHIR bundle and a Hindi/Hinglish summary for the patient.
       The note is saved to the patient's history only after the doctor confirms.
Tab 2  Metric playground: what was said vs what ASR heard -> WER, CS-WER
       and the clinical errors it causes in the note.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

# After a hot redeploy Streamlit re-runs this file but keeps already-imported
# opdscribe modules (they live outside app/) and the cached Scribe. Drop both
# if they predate the current code so the app never mixes old and new.
import opdscribe.memory as _mem  # noqa: E402
import opdscribe.pipeline as _pipe  # noqa: E402

if not hasattr(_mem.PatientMemory, "visits") or not hasattr(_pipe.Scribe, "finalize"):
    for _k in [k for k in sys.modules if k == "opdscribe" or k.startswith("opdscribe.")]:
        del sys.modules[_k]
    st.cache_resource.clear()
    st.cache_data.clear()

import copy  # noqa: E402

from opdscribe import fhir  # noqa: E402
from opdscribe import patient_summary  # noqa: E402
from opdscribe.extract import extract  # noqa: E402
from opdscribe.lexicon import concepts, drugs  # noqa: E402
from opdscribe.memory import PatientMemory  # noqa: E402
from opdscribe.metrics import clinical_error_score, compare_notes, cs_wer, wer  # noqa: E402
from opdscribe.normalize import normalize_text  # noqa: E402
from opdscribe.pipeline import Scribe  # noqa: E402
from opdscribe.schema import Allergy, Finding, Medication, Turn  # noqa: E402

st.set_page_config(page_title="Hinglish OPD scribe", page_icon="🩺", layout="wide")


@st.cache_resource
def get_scribe() -> Scribe:
    return Scribe(PatientMemory())  # in-memory: forgotten when the app restarts


@st.cache_data
def examples() -> dict[str, dict]:
    out = {}
    for f in ("data/heldout/heldout.jsonl", "data/heldout/heldout_v2.jsonl", "data/synthetic/consults.jsonl"):
        for line in (ROOT / f).read_text(encoding="utf-8").splitlines()[:12]:
            c = json.loads(line)
            out[f"{c['consult_id']} · {c['scenario']}"] = c
    return out


def parse_transcript(text: str) -> list[Turn]:
    """Lines like 'D: ...' / 'P: ...' (or 'doctor:' / 'patient:'); unlabeled lines alternate."""
    turns, last = [], "patient"
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        head, _, rest = line.partition(":")
        h = head.strip().lower()
        if rest and h in {"d", "dr", "doctor", "doc"}:
            turns.append(Turn("doctor", rest.strip()))
        elif rest and h in {"p", "patient", "pt", "a", "attendant"}:
            turns.append(Turn("patient", rest.strip()))
        elif rest and h.startswith("spk"):
            turns.append(Turn(h, rest.strip()))
        else:
            last = "doctor" if last == "patient" else "patient"
            turns.append(Turn(last, line))
    return turns


def to_text(c: dict) -> str:
    tag = {"doctor": "D", "patient": "P"}
    # Held-out consults use diarisation labels (spk_0/spk_1); keep them so the
    # pipeline infers who is the doctor instead of treating every line as patient.
    return "\n".join(f"{tag.get(t['speaker'], t['speaker'])}: {t['text']}" for t in c["turns"])



FREQS = ["OD", "BD", "TDS", "QID", "HS", "SOS"]


def _drug_labels() -> dict[str, str]:
    return {d.generic: k for k, d in drugs().items()}


def _concept_labels(cats: set[str]) -> dict[str, str]:
    return {c.preferred_term: k for k, c in concepts().items() if c.category in cats}


def edit_draft(note, key: int):
    """Doctor-in-the-loop: every extracted fact is editable before signing."""
    ddb, cdb = drugs(), concepts()
    dl, cl, al = _drug_labels(), _concept_labels({"symptom", "condition"}), _concept_labels({"allergy"})
    st.markdown("**Patient** · used by the pregnancy and child-dose checks; blank means not known")
    c1, c2, c3 = st.columns(3)
    age = c1.number_input("Age (years)", min_value=0.0, max_value=120.0, step=1.0, value=note.age_years, key=f"age{key}")
    weight = c2.number_input("Weight (kg)", min_value=0.0, max_value=250.0, step=0.5, value=note.weight_kg, key=f"wt{key}")
    preg_opts = {"Not known": None, "Pregnant": True, "Not pregnant": False}
    preg = c3.selectbox("Pregnancy", list(preg_opts), index=[None, True, False].index(note.pregnant), key=f"preg{key}")
    st.markdown("**Medicines** · edit, add or delete rows")
    med_df = pd.DataFrame([{"medicine": ddb[m.drug_id].generic, "dose": m.dose_value, "unit": m.dose_unit or "",
                            "how often": m.frequency or "", "days": m.duration_days, "evidence": m.evidence}
                           for m in note.medications],
                          columns=["medicine", "dose", "unit", "how often", "days", "evidence"])
    med_df = st.data_editor(med_df, num_rows="dynamic", hide_index=True, width="stretch", key=f"meds{key}",
                            column_config={
                                "medicine": st.column_config.SelectboxColumn(options=sorted(dl), required=True),
                                "unit": st.column_config.SelectboxColumn(options=["", "mg", "g", "mcg", "ml", "tab", "puff"]),
                                "how often": st.column_config.SelectboxColumn(options=[""] + FREQS),
                                "dose": st.column_config.NumberColumn(min_value=0.0),
                                "days": st.column_config.NumberColumn(min_value=0.0),
                                "evidence": st.column_config.TextColumn(disabled=True)})
    st.markdown("**Symptoms and diagnoses**")
    f_df = pd.DataFrame([{"finding": cdb[f.concept_id].preferred_term, "present": f.present, "diagnosis": f.is_diagnosis,
                          "days": f.duration_days, "evidence": f.evidence} for f in note.findings],
                        columns=["finding", "present", "diagnosis", "days", "evidence"])
    f_df = st.data_editor(f_df, num_rows="dynamic", hide_index=True, width="stretch", key=f"finds{key}",
                          column_config={"finding": st.column_config.SelectboxColumn(options=sorted(cl), required=True),
                                         "evidence": st.column_config.TextColumn(disabled=True)})
    allergies = st.multiselect("Allergies", sorted(al), default=[cdb[a.concept_id].preferred_term for a in note.allergies],
                               key=f"alg{key}")

    old_ev = {(m.drug_id): m.evidence for m in note.medications}
    edited = copy.deepcopy(note)
    edited.age_years, edited.weight_kg, edited.pregnant = age, (weight or None), preg_opts[preg]
    edited.medications = []
    for r in med_df.to_dict("records"):
        if not r.get("medicine") or r["medicine"] not in dl:
            continue
        did = dl[r["medicine"]]
        num = lambda v: None if v is None or pd.isna(v) else float(v)  # noqa: E731
        edited.medications.append(Medication(did, num(r.get("dose")), r.get("unit") or None, r.get("how often") or None,
                                             num(r.get("days")), r.get("evidence") or old_ev.get(did, "added by doctor")))
    edited.findings = []
    for r in f_df.to_dict("records"):
        if not r.get("finding") or r["finding"] not in cl:
            continue
        cid = cl[r["finding"]]
        days = r.get("days")
        edited.findings.append(Finding(cid, cdb[cid].category, bool(r.get("present", True)),
                                       None if days is None or pd.isna(days) else float(days), "doctor" if r.get("diagnosis") else "patient",
                                       bool(r.get("diagnosis")), r.get("evidence") or "added by doctor"))
    prev = {a.concept_id: a for a in note.allergies}
    edited.allergies = [prev.get(al[t]) or Allergy(al[t], "added by doctor") for t in allergies]
    return edited


def show_draft(note, key: int) -> None:
    left, right = st.columns([3, 2])
    with left:
        st.subheader("Review the draft")
        st.caption("Fix anything the scribe got wrong. Safety checks, the note and the patient summary update as you edit.")
        edited = edit_draft(note, key)
    res = get_scribe().finalize(edited)
    with right:
        st.subheader("Safety checks")
        if res.note.safety_flags:
            for f in res.note.safety_flags:
                (st.error if f.severity == "critical" else st.warning if f.severity == "major" else st.info)(f"**{f.severity.upper()}**: {f.message}")
        else:
            st.success("No safety flags")
        if res.reconciliation:
            st.markdown("**Since last visit**")
            st.json(res.reconciliation)
        st.subheader("For the patient")
        hi, ro = st.tabs(["हिंदी", "Hinglish"])
        with hi:
            st.markdown(patient_summary.summary(res.note, hindi=True))
        with ro:
            st.markdown(patient_summary.summary(res.note, hindi=False))
        st.download_button("Download patient summary (.txt)",
                           patient_summary.summary(res.note, True) + "\n\n" + patient_summary.summary(res.note, False),
                           file_name=f"{res.note.encounter_id}-patient.txt")
    st.divider()
    n1, n2 = st.columns([3, 2])
    with n1:
        st.markdown(res.markdown)
    with n2:
        try:
            fhir.validate(res.fhir_bundle)
            st.caption(f"✅ FHIR R4 document bundle validates ({len(res.fhir_bundle['entry'])} resources)")
        except Exception as e:  # pragma: no cover
            st.caption(f"⚠️ FHIR validation: {e}")
        cdb, ddb = concepts(), drugs()
        codes = [{"fact": cdb[f.concept_id].preferred_term, "SNOMED CT": cdb[f.concept_id].snomed_code or "(text only)"} for f in res.note.findings]
        codes += [{"fact": ddb[m.drug_id].generic, "SNOMED CT": ddb[m.drug_id].snomed_code or "(text only)"} for m in res.note.medications]
        st.dataframe(pd.DataFrame(codes), hide_index=True, width="stretch")
        with st.expander("FHIR bundle (JSON)"):
            st.json(res.fhir_bundle)
        st.download_button("Download FHIR JSON", json.dumps(res.fhir_bundle, indent=2, ensure_ascii=False),
                           file_name=f"{res.note.encounter_id}.fhir.json")
        if st.session_state.get("saved") == key:
            st.success("Saved to this patient's history.")
        elif st.button("Confirm and save to patient history", type="primary", key=f"save{key}"):
            get_scribe().memory.save(res.note)
            st.session_state["saved"] = key
            st.success("Saved to this patient's history.")



@st.cache_resource
def get_asr():
    import os

    from opdscribe.asr import FasterWhisperASR

    return FasterWhisperASR(os.environ.get("OPD_WHISPER_MODEL", "small"), drug_hints=True)


def audio_panel() -> None:
    """Record in the browser or upload a file; Whisper (with drug-name hints) fills the transcript box.
    Speakers are guessed from pauses, so check the D:/P: labels before writing the note."""
    try:
        import faster_whisper  # noqa: F401
    except ImportError:
        st.info("Speech-to-text is not installed on this server. Locally: `pip install faster-whisper`, then reload. "
                "Set OPD_WHISPER_MODEL to a model name or folder (default: small).")
        return
    st.caption("Whisper runs on this server's CPU, so a 2-minute consult can take a few minutes. "
               "Speakers are guessed from pauses: check the labels before writing the note.")
    rec = st.audio_input("Record") if hasattr(st, "audio_input") else None
    up = st.file_uploader("…or upload audio", type=["wav", "mp3", "m4a", "ogg", "webm", "flac"])
    src = rec or up
    if src is not None and st.button("Transcribe"):
        with st.spinner("Transcribing…"):
            turns = get_asr().transcribe(src)
        st.session_state["audio_text"] = "\n".join(f"{t.speaker}: {t.text}" for t in turns)
        st.session_state["audio_n"] = st.session_state.get("audio_n", 0) + 1
        st.rerun()
    if st.session_state.get("audio_text") and st.button("Clear audio transcript"):
        st.session_state.pop("audio_text")
        st.session_state["audio_n"] = st.session_state.get("audio_n", 0) + 1
        st.rerun()


st.title("🩺 Hinglish OPD scribe")
st.caption("Research prototype: AI draft notes for clinician review. Synthetic data only; codes pending SNOMED CT India validation.")
tab1, tab2 = st.tabs(["Scribe a consult", "Metric playground"])

with tab1:
    ex = examples()
    c1, c2, c3 = st.columns([2, 1, 1])
    choice = c1.selectbox("Load an example", ["(type your own)"] + list(ex))
    pid = c2.text_input("Patient ID (pseudonym)", value=ex[choice]["patient_id"] if choice in ex else "DEMO-1")
    date = c3.text_input("Visit date", value=ex[choice]["date"] if choice in ex else "2026-11-16")
    default = to_text(ex[choice]) if choice in ex else "P: Teen din se bukhar hai aur khansi bhi.\nD: Saans lene mein dikkat hai kya?\nP: Nahi ji.\nD: Kisi dawai se allergy?\nP: Haan, penicillin se.\nD: Temperature 101 hai. Viral fever lag raha hai. Dolo 650 din mein teen baar, teen din ke liye."
    with st.expander("🎙️ Record or upload the consult instead (experimental)"):
        audio_panel()
    if st.session_state.get("audio_text"):
        default = st.session_state["audio_text"]
    text = st.text_area("Transcript (one turn per line: `D:` doctor, `P:` patient; Roman or Devanagari)", value=default,
                        height=240, key=f"tx{st.session_state.get('audio_n', 0)}-{choice}")
    if st.button("Write the note", type="primary"):
        res0 = get_scribe().run(parse_transcript(text), pid, f"{pid}-{date}", date, save=False)
        st.session_state["draft"] = copy.deepcopy(res0.note)
        st.session_state["draft_id"] = st.session_state.get("draft_id", 0) + 1
        st.session_state["hidden"] = [k for k, _ in res0.redactions]
        st.session_state.pop("saved", None)

    if st.session_state.get("hidden"):
        from collections import Counter
        kinds = {"NAME": "name", "PHONE": "phone number", "ID": "ID number", "EMAIL": "email"}
        parts = [f"{n} {kinds.get(k, k.lower())}{'s' if n > 1 else ''}" for k, n in Counter(st.session_state["hidden"]).items()]
        st.info("🔒 Hidden before writing the note: " + ", ".join(parts) + ". They are not stored in the note, FHIR or history.")

    if "draft" in st.session_state:
        show_draft(st.session_state["draft"], st.session_state["draft_id"])

    with st.expander("Visits remembered this session"):
        mem = get_scribe().memory
        st.write([{"patient": r[0], "date": r[1]} for r in mem.visits()])

with tab2:
    st.markdown("Change one word and compare what **WER** says with what happens to the **note**.")
    a, b = st.columns(2)
    said = a.text_area("What was said", "Antibiotic ki zarurat nahi hai. Dolo 650 din mein teen baar lijiye.", height=120)
    heard = b.text_area("What the ASR heard", "Antibiotic ki zarurat hai. Dolo 65 din mein teen baar lijiye.", height=120)
    rt, ht = normalize_text(said), normalize_text(heard)
    cw = cs_wer(rt, ht)
    E = compare_notes(extract([Turn("doctor", said)]), extract([Turn("doctor", heard)]))
    s = clinical_error_score(E)
    m1, m2, m3 = st.columns(3)
    m1.metric("WER", f"{wer(rt, ht):.0%}")
    m2.metric("CS-WER", f"{cw['cs_wer']:.0%}", help="clinical-severity-weighted; spelling variants forgiven")
    m3.metric("Critical errors in the note", s["critical"])
    if E:
        st.table(pd.DataFrame([{"severity": e.severity, "error": e.kind.replace("_", " "), "detail": e.detail} for e in E]))
    st.caption(f"Spelling variants forgiven by CS-WER: {cw['n_variant_forgiven']}")
