# Changelog

## v0.3 (branch `v0.3`, Dec 2026) — not merged into `main` yet

`main` is still the mid-term version, and it is what the live demo runs. Merging `v0.3` will redeploy the demo.

### What changed for a doctor using the app
- **Editable draft.** The note opens as a draft. The doctor can fix medicines, findings, allergies, age, weight and pregnancy status. Safety checks rerun on every edit. Nothing is saved to the patient's history until the doctor clicks **Confirm and save**.
- **Patient summary** in Hindi (Devanagari) and Roman Hinglish: what to take, how often, for how long, the allergy reminder and the follow-up date. It restates the note and adds no new advice.
- **Privacy.** Names, phone numbers, 12-digit ID numbers and emails are removed from the transcript before the note is written. The app says what kind of item was hidden.
- **Record or upload audio** (experimental, off on the hosted demo). Uses Whisper with drug-name hints.

### New safety checks (all listed in `docs/safety_rules.md` for doctor review)
- The same ingredient in two medicines (Dolo + Sinarest), two NSAIDs together, and daily totals above the usual adult maximum (paracetamol over 4 g is critical).
- Pregnancy: ARBs (critical); statins, tetracyclines, fluoroquinolones and NSAIDs (major); low-dose aspirin (confirm).
- Children: paracetamol and ibuprofen per kg (tablets, and syrups when the strength is said), aspirin under 16, tramadol under 12, fluoroquinolones, and tetracyclines under 8.

### Vocabulary and codes
- Drug list grew from 28 to 64 drugs (244 names), including Indian brands and combination products with their ingredients.
- Every SNOMED code was checked on public SNOMED browsers: 54 of 64 drugs and 40 of 40 concepts. Metformin was using a product code and now uses the substance code. Ten combinations and ORS are left uncoded on purpose. A final check against the SNOMED CT India release is still needed.

### Evaluation
- `results/v0.3/`: all mid-term experiments rerun with the bigger lexicon. E1 is unchanged, E2/E3 move by about 1%, and FHIR coded share rose from 97.9% to 98.6%. The new features change nothing on existing data (tested).
- Kit for consults written by people outside the team (`docs/outside_consult_kit.md`), with a converter that reports unknown terms as lexicon gaps.
- Whisper drug hints, with a fallback when hints make Whisper drop a turn. They cut critical errors per consult by 35% on 16 consults (1.25 → 0.81, p = 0.03). On held-out v2 the cut was 21% (1.17 → 0.92), which is not significant. The new failure is hinted turns turning into garbage. A stronger fallback and an extractor fix for "pichli baar … diya tha" look good on v2, but they were built after seeing it, so they need new audio. Details in the README v0.3 section.

### Still needs people (see `ROADMAP.md`)
Outside consults, doctor ratings of harm weights and safety rules, role-play recordings, other ASR models downloaded on a laptop, LLM API credentials, a time-saved pilot, and the SNOMED CT India check.
