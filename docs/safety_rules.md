# Safety rules (v0.3) — for doctor review

The scribe runs these checks on every draft and again after every edit the doctor makes. They are prompts to double-check, not prescribing rules. **None of them has been reviewed by a doctor yet.** Please mark each rule *keep*, *change* (say how) or *drop*, using the same session as the harm-weight rating in `clinician_rating_protocol.md`.

Code: `src/opdscribe/safety.py`. Patient age, weight and pregnancy come from `src/opdscribe/patient_context.py` (said in the consult) or from the doctor in the draft editor.

| Rule | Fires when | Severity | Review |
|---|---|---|---|
| Allergy conflict | penicillin allergy + penicillin; sulfonamide allergy + sulfonamide; aspirin allergy + NSAID | critical | |
| Allergy caution | penicillin allergy + cephalosporin | major | |
| Antibiotic for viral | antibiotic with only a viral diagnosis recorded (viral fever, viral URTI) | critical | |
| Watch antibiotic | WHO AWaRe "Watch" antibiotic | minor | |
| Antibiotic with no duration | antibiotic without course length | major | |
| NSAID in dengue | NSAID ingredient with suspected dengue | critical | |
| Duplicate ingredient | same ingredient in two medicines (Dolo + Sinarest) | major | |
| Two NSAIDs | two different NSAID ingredients | major | |
| Above daily maximum | ingredient total per day above usual **adult** maximum (`max_daily_mg` in `drugs.tsv`) | critical for paracetamol (> 4 g), else major | |
| Pregnant + ARB | telmisartan, losartan, Telma-AM/H | critical | |
| Pregnant + statin / tetracycline / fluoroquinolone / NSAID | | major | |
| Pregnant + low-dose aspirin | aspirin ≤ 150 mg per dose | minor ("confirm intended") | |
| Child + aspirin | under 16 | major | |
| Child + tramadol | under 12 (Ultracet included) | critical | |
| Child + fluoroquinolone | under 18 | major | |
| Child + tetracycline | under 8 | major | |
| Child dose per kg | under 12, weight known: paracetamol > 15 mg/kg per dose, ibuprofen > 10 mg/kg per dose | major | |
| Child daily dose per kg | under 12, weight known: paracetamol > 60 mg/kg/day (critical), ibuprofen > 40 mg/kg/day (major) | critical / major | |
| Child with no weight | under 12 on paracetamol or ibuprofen, weight not recorded | minor | |
| Child syrup, strength unknown | under 12, syrup in ml with no strength said | minor | |

**Known limits.** Syrup doses in ml are converted to mg only when the strength was said right after the name ("Calpol 250 syrup" is read as 250 mg per 5 ml, the Indian naming convention; "120 mg/5 ml" also works). Otherwise the scribe raises a minor "strength not captured" prompt instead of guessing. When the strength is said as "120 mg/5 ml" before the volume, the extractor currently takes 120 mg as the dose, so that phrasing is not checked. Combination tablets assume one tablet per dose. There are no kidney or liver checks: these need creatinine or eGFR in the note. Pregnancy trimester is not used.
