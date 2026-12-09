# Terminology: SNOMED CT, LOINC, FHIR

* **SNOMED CT** codes clinical concepts (symptoms, diagnoses, allergies,
  drug substances). India has been a SNOMED International member since 2014;
  NRCeS (C-DAC Pune) issues free affiliate licences for use within India.
  The full release, India Reference Sets and the India Drug Extension are
  downloaded from MLDS after registration.
* **LOINC** codes vital signs (8310-5 body temperature, 85354-9 BP panel with
  8480-6 / 8462-4, 8867-4 heart rate, 59408-5 SpO2, 1558-6 fasting glucose).
* **FHIR R4** document Bundle shaped like the ABDM *OPConsultRecord*:
  Composition type SNOMED 371530004 "Clinical consultation report",
  `status = preliminary` until a doctor signs.

## Lexicon status

`src/opdscribe/lexicon/*.tsv` has a `code_status` column:

* `verified-web`: checked against a public SNOMED browser / FHIR IG value set
* `recalled`: compiled by the team, not yet checked against the release
* `unverified` with an empty code: concept kept as text only (FHIR allows an
  uncoded CodeableConcept), e.g. amoxicillin+clavulanate, cefixime, ORS

**Before any clinical use, every code must be validated against the SNOMED CT
India release.** Drug substance codes should move to India Drug Extension
product codes.

Pertinent negatives ("khansi nahi hai") are kept as `Condition` resources with
`verificationStatus = refuted`, so "patient denies cough" survives into the
record instead of silently disappearing.


## v0.3 drug lexicon

`drugs.tsv` now has 64 drugs and 247 surface forms: common Indian brands and combination products. Combinations list their ingredients and per-tablet strengths in the `ingredients` column (e.g. `ibuprofen:400|paracetamol:325` for Combiflam). `max_daily_mg` holds the usual adult maximum per day, used only to prompt a review.

**Drug codes checked on the web (Dec 2026).** 46 of the 64 drugs now have `code_status = verified-web`. Each substance code was read from the "Has active ingredient" attribute on findacode.com's SNOMED CT pages (International and US editions), and NHS dm+d was used as a cross-check where available. The batch:
- **26 new single-ingredient drugs:** all now coded.
- **3 combinations** (Pan-D, Montair-LC, Telma-H): coded with SNOMED's "*X and Y* only product" medicinal-product codes.
- **3 mid-term gaps filled:** cefixime, nitrofurantoin and levothyroxine.
- **13 mid-term codes confirmed unchanged.**
- **1 mid-term error fixed:** metformin was 109081006, which is "Metformin-containing *product*"; the substance is 372567009.

**Still uncoded:** 10 entries, mostly combinations with no exact "only product" concept (Combiflam, Sinarest and others), plus ORS. **Still `recalled`, not yet checked:** 8 mid-term codes (aspirin, amoxicillin, ciprofloxacin, doxycycline, ondansetron, omeprazole, losartan, salbutamol). These sources are not the SNOMED CT India release: a final check against that release and the India Drug Extension is still needed before clinical use. We deliberately did not type codes in from memory.

Brand names that clashed with everyday words were removed after a false-hit scan over all consults: Rablet matched "tablet", Reactin matched "reaction", and Mucolite matched "ji machlata". Rerun that scan (see `tests/`) whenever names are added.
