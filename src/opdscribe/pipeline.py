"""End-to-end: audio/transcript -> structured note -> safety -> memory -> FHIR."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from . import fhir, safety
from .extract import extract
from .memory import PatientMemory, reconcile
from .patient_context import extract_context
from .redact import redact_turns
from .render import to_markdown
from .schema import ClinicalNote, Turn


@dataclass
class ScribeResult:
    note: ClinicalNote
    fhir_bundle: dict
    markdown: str
    reconciliation: dict
    redactions: list = field(default_factory=list)  # [(kind, original)] hidden before extraction


class Scribe:
    def __init__(self, memory: Optional[PatientMemory] = None, use_memory: bool = True, asr=None, redact: bool = True) -> None:
        self.memory = memory or PatientMemory()
        self.use_memory = use_memory
        self.redact = redact  # strip names, phone numbers, ID numbers before extraction
        self.asr = asr  # any object with .transcribe(path) -> list[Turn]

    def run_audio(self, audio_path: str, patient_id: str, encounter_id: str, date: str) -> ScribeResult:
        if self.asr is None:
            raise RuntimeError("No ASR backend configured; see opdscribe.asr")
        return self.run(self.asr.transcribe(audio_path), patient_id, encounter_id, date)

    def run(self, turns: list[Turn], patient_id: str, encounter_id: str, date: str, save: bool = True) -> ScribeResult:
        hidden: list = []
        if self.redact:
            turns, hidden = redact_turns(turns)
        note = extract(turns, patient_id, encounter_id, date)
        for k, v in extract_context(turns).items():
            if getattr(note, k) is None:
                setattr(note, k, v)
        res = self.finalize(note)
        res.redactions = hidden
        if save:
            self.memory.save(res.note)
        return res

    def finalize(self, note: ClinicalNote) -> ScribeResult:
        """(Re)build safety flags, reconciliation, FHIR and markdown for a note.

        Called after extraction, and again whenever the doctor edits the draft,
        so the safety checks always reflect what will actually be signed."""
        prior = self.memory.prior_context(note.patient_id, before_date=note.date) if self.use_memory else {}
        note.prior_context = prior
        note.safety_flags = safety.check(note, known_allergies=set(prior.get("known_allergies", [])))
        rec = reconcile(note, prior)
        return ScribeResult(note, fhir.to_fhir(note), to_markdown(note, rec), rec)
