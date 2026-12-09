"""Formulary hints for Whisper (contextual biasing), built only from the drug lexicon."""
from __future__ import annotations

# Spoken names ordered by how commonly they are prescribed in Indian primary care
# (general knowledge, not derived from our consults). Anything not listed follows
# in lexicon order; the list is cut to fit Whisper's short prompt window.
COMMON_FIRST = ["Dolo", "Crocin", "Paracetamol", "Combiflam", "Azithral", "Azithromycin", "Augmentin", "Amoxicillin",
                "Cetirizine", "Montair", "Pantoprazole", "Pan D", "Ondem", "Ondansetron", "Domperidone", "Metformin",
                "Glycomet", "Telma", "Telmisartan", "Amlodipine", "Atorvastatin", "Cefixime", "Ciprofloxacin",
                "Ofloxacin", "Metronidazole", "Sinarest", "Levocetirizine", "Ibuprofen", "Diclofenac", "Thyronorm",
                "Salbutamol", "Asthalin", "ORS", "Doxycycline", "Nitrofurantoin", "Omeprazole", "Glimepiride",
                "Losartan", "Rosuvastatin", "Meftal Spas", "Zerodol", "Albendazole", "Calpol", "Brufen", "Voveran"]


def drug_hotwords(max_tokens: int = 200, tokenizer=None) -> str:
    """Formulary hint for Whisper, built ONLY from the drug lexicon and a general
    prescribing-frequency order (never from consult text), as a deployed scribe
    would know its clinic's formulary. Trimmed to fit Whisper's prompt window
    (faster-whisper keeps only the last ~223 prompt tokens)."""
    from ..lexicon import drugs

    known = {sf.lower() for d in drugs().values() for sf in d.surface_forms} | {d.generic.lower() for d in drugs().values()}
    words = [w for w in COMMON_FIRST if w.lower() in known or w == "ORS"]
    for d in drugs().values():
        if not d.ingredients and d.generic not in words:
            words.append(d.generic)
    text = ", ".join(words)
    if tokenizer is not None:
        while len(tokenizer.encode(" " + text).ids) > max_tokens and words:
            words.pop()
            text = ", ".join(words)
    return text


# Hints sometimes make Whisper collapse a long turn into a word or two ("And"),
# deleting the whole prescription. A hinted transcript far too short for its
# audio is treated as collapsed and redone without hints. The cut-off sits below
# the 1st percentile (5.5 chars/s) of *unhinted* transcripts of >= 3 s clips in
# held-out v1 + synthetic; fixed before held-out v2 was transcribed with hints.
COLLAPSE_MIN_SECONDS = 3.0
COLLAPSE_CHARS_PER_S = 5.0


def collapsed(text: str, seconds: float) -> bool:
    return seconds >= COLLAPSE_MIN_SECONDS and len(text.replace(" ", "")) / seconds < COLLAPSE_CHARS_PER_S
