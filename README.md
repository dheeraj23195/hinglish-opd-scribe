# hinglish-opd-scribe

**An open-source Hindi–English (Hinglish) OPD scribe that turns a consult into a
SNOMED-coded, FHIR-formatted note, remembers past visits, and is scored on
clinical severity instead of plain word error rate.**

Computing for Medicine (IIIT-Delhi) course project, aligned with the AMR Voice
Clinical / VoiceScribe direction: multilingual, evidence-linked clinical
documentation for noisy Indian OPDs, with antimicrobial-stewardship checks.

> ⚠️ Research prototype. Notes are drafts (`status: preliminary`) that a doctor
> must review. No real patient data is used. SNOMED codes must be validated
> against the SNOMED CT India release before any clinical use.

## What it does

```
audio ──ASR──▶ diarised turns ──▶ Hinglish normalisation ──▶ fact extraction ──▶ safety checks ──▶ FHIR R4 document
 (Whisper / AWS     (doctor/patient     (romanise Devanagari,     (symptoms ± negation,    (allergy × drug,      (Composition, Condition,
  Transcribe,        role assignment)    spelling-variant keys,     durations, history,      antibiotic for viral   AllergyIntolerance,
  ap-south-1)                            number words)              diagnosis, meds,         dx, NSAID in dengue,   Observation, Medication-
                                                                    dose/freq/course,        AWaRe Watch)           Request; SNOMED + LOINC)
                                                                    vitals, allergies)            ▲
                                                         SQLite patient memory ───────────────────┘ (past allergies, chronic
                                                                                                     conditions, med reconciliation)
```

* **Hinglish-aware:** "khansi nahi hai" (Hindi negation after the noun), "No
  sir" (English), bare "Nahi ji" answers linked back to the doctor's question,
  "teen din se", "subah shaam", "zarurat pade toh", brand names (Dolo, Azithral,
  Glycomet), Devanagari words.
* **Evidence-linked:** every fact keeps the utterance it came from.
* **Memory:** an allergy told at visit 1 is checked against the prescription at visit 3.
* **Pertinent negatives survive:** absent symptoms become `Condition` with `verificationStatus = refuted`.

## Quick start

```bash
pip install -e ".[dev]"
pytest -q                                  # 33 tests
streamlit run app/app.py                   # interactive demo
opdscribe run data/examples/consult_hinglish.json --patient DEMO --date 2026-09-01
python scripts/run_experiments.py          # all mid-term results -> results/
```

## Mid-term results (synthetic data + simulated ASR noise)

| Experiment | Result |
|---|---|
| **WER vs clinical harm** (3 simulated ASR systems, 83 consults) | System B has the *best* WER (5%) but the *most* critical errors (1.11 per consult; 70% of consults have ≥1). System A has the *worst* WER (40%) and almost none (0.02). |
| **Metric validity** (80 random ASR error profiles) | Spearman ρ with clinical error score: WER 0.26, **CS-WER 0.83**. With critical errors only: WER 0.11 (n.s.), CS-WER 0.32 (p = 0.004). |
| **Phonetic normalisation ablation** (spelling-noisy ASR) | Clinical error score per consult 13.3 → **3.7** (−72%) |
| **Visit memory** (allergy-conflict prescriptions) | Caught **7/7** with memory vs 4/7 without; 3 were only catchable from history |
| **AMR stewardship flag** (antibiotic for a viral diagnosis) | 6/6 caught, 0 false alarms |
| **FHIR** | 83/83 bundles validate (fhir.resources R4B); 97.9% of coded resources carry a SNOMED code |
| **Held-out hand-written consults** (8, untuned) | 0 critical, 12 major, 5 minor errors over 53 gold facts: mostly paraphrases outside the lexicon |

![systems](results/figures/fig1_systems.png)
![sweep](results/figures/fig2_sweep.png)

**Read these honestly.** The ASR errors are simulated, and the rule-based
extractor shares vocabulary with the synthetic generator (hence 0 errors on
clean synthetic text). The held-out set and real audio are the real tests.
See [docs/metric.md](docs/metric.md) and [docs/data_card.md](docs/data_card.md).

## After the mid-term (v0.2)

| Experiment | Result |
|---|---|
| **Real ASR** (Whisper medium, offline, on 243 spoken turns from 28 consults; synthetic Hindi TTS voice, clean audio) | WER 48%, CS-WER 41% (after normalisation). The scribe makes 0.04 critical errors per consult from clean text but **1.18 from Whisper output; 82% of consults get ≥1 ASR-induced critical error**. 22 of 33 are medicines the ASR mangled ("Crocin 650" → "क्रासिंट चे सो पचास"), 7 dose errors, 4 missed allergies. |
| **Does a transcript metric predict that harm?** (28 consults) | **No.** Spearman ρ with ASR-added clinical error score: WER −0.20, CS-WER 0.09; with critical errors: 0.25 and 0.27 (all n.s.). A post-hoc critical-word error rate also fails (0.27, n.s.). Harm is concentrated in a few drug-name failures, so **scribes must be scored on the note (concept-level clinical errors), not the transcript**. This narrows H1: the token-weighted proxy worked on simulated noise but not on real ASR. |
| **Extractor on frozen held-out v2** (12 consults written and committed before any tuning) | Major errors **32 → 18**; critical 1 → 1 ("na khoon, na bukhar"). On v1, which guided the changes: 12 → 2 (not a fair test). |
| **Cross-script normalisation** | Devanagari digits, Hindi number words ("साढ़े छह सौ" → 650), clinical loanwords, fused postpositions ("दिन्से"), consonant-skeleton drug matching ("पैरासिटामोल" ↔ paracetamol), Indian 1-0-1 dosing. |
| **New tools** | Streamlit demo (`app/`), clinician calibration kit (114 items + agreement + weight fitting), LLM extractor arm with evidence validation and rule safety net (built, **not yet evaluated**). |

![real ASR](results/figures/fig3_real_asr.png)

Method notes: normaliser changes were guided only by the synthetic (dev) transcripts and frozen (commit 9732678) before scoring held-out ASR output. Speech is one clean synthetic voice, so these are optimistic numbers. Details: [docs/asr_benchmark.md](docs/asr_benchmark.md), `results/asr/asr_analysis.json`, `results/extractor_progress.json`.

## v0.3: drug-name hints for Whisper

Most critical errors from real ASR are medicine names Whisper mangles, so v0.3 gives Whisper a hint list of drug names (`hotwords`, 200 tokens). The list comes only from the lexicon, in a general prescribing order, with no test sentences. Hints sometimes make Whisper drop most of a turn, so a **fallback** goes back to plain decoding when the hinted text is too short for the clip. That rule was frozen (commit 36d1355) before held-out v2 was transcribed. Whisper medium, clean synthetic voice, v0.3 lexicon in every arm:

| Set | Arm | WER | CS-WER | Critical / consult | Missed medicines / consult | Consults with ≥1 critical |
|---|---|---|---|---|---|---|
| v1 + synthetic (16) | no hints | 0.449 | 0.391 | 1.25 | 0.88 | 94% |
| | hints + fallback | 0.447 | 0.364 | **0.81** | 0.56 | 56% |
| **held-out v2 (12)** | no hints | 0.513 | 0.443 | 1.17 | 0.67 | 67% |
| | hints + fallback, scored with the extractor as frozen (**the fair test**) | 0.546 | 0.430 | **0.92** | 0.58 | 58% |
| | hints + fallback, after the past-visit extractor fix (*seen v2*) | 0.546 | 0.430 | 0.83 | 0.58 | 50% |
| | hints + fallback 2, after the fix (*exploratory, seen v2*) | 0.473 | 0.346 | 0.58 | 0.25 | 33% |

**How to read this.**
- On the first 16 consults, hints cut critical errors by about a third: 6 consults improved and none got worse (sign test p = 0.03). WER did not change, which again shows WER misses what matters.
- On held-out v2, the fair test, the frozen rule helped less: −21%, with 5 consults better and 3 worse (p = 0.73, not significant).
- The consults that got worse show a new failure. On some turns the hints made Whisper produce garbage ("ੰ ে �foot … Books and Music", "Gro expiration"). That garbage was long enough to pass the too-short check, so whole prescriptions were lost.
- Two changes came **after looking at v2**, so their v2 numbers are in-sample, not evidence:
  - *Fallback 2* also goes back to plain decoding when the hinted text contains other scripts, or when plain decoding found a medicine that the hinted text lost. It costs two decodes per clip. On the earlier 16 consults it matches the frozen rule.
  - An extractor fix: better ASR exposed a bug where "pichli baar Glycomet 500 diya tha" (last visit) was read as today's dose once Whisper dropped the question mark. The fix changes nothing on any typed consult.
- Both changes must be confirmed on new audio (outside consults, role-play recordings) before anyone relies on them.

Reproduce with `scripts/asr_benchmark.py --drug-bias`, `scripts/hint_fallback.py [--exploratory]`, `scripts/eval_asr_cache.py` and `scripts/compare_asr_arms.py`. Numbers are in `results/v0.3/asr_eval.json`.

## v0.3: rules vs LLM (Gemini 2.5 Flash) on typed held-out consults

Run on 10 Dec 2026 with `scripts/llm_eval.py --provider gemini` (Gemini cannot be reached from the project sandbox, so it ran on a team laptop). Inputs are the typed held-out transcripts, not ASR output. One v2 consult (V2-11) failed at the API and is left out.

| Set | Arm | Critical / consult | Major / consult | Missed medicines / consult | Consults with ≥1 critical |
|---|---|---|---|---|---|
| held-out v1 (8) | rules | 0.00 | 0.25 | 0.00 | 0% |
| | Gemini | 0.38 | 0.25 | 0.12 | 25% |
| | hybrid (rules safety net for drugs and allergies) | 0.25 | 0.25 | 0.00 | 25% |
| held-out v2 (11) | rules | 0.09 | 1.27 | 0.00 | 9% |
| | Gemini | 0.18 | 0.82 | 0.09 | 9% |
| | hybrid | 0.09 | 0.82 | 0.00 | 9% |

- The rules make fewer critical errors.
- Gemini makes fewer major errors on v2, mostly doses and frequencies.
- The hybrid keeps the rules' critical count on v2 and Gemini's lower major count.
- Gemini's extra critical errors:
  - it marked fever present when the patient denied it (H01);
  - it picked the combination Montair LC where the reference note has montelukast (H07, V2-09). The hybrid's safety net catches the missing montelukast but keeps the extra Montair LC.
- These are small sets, so treat this as a first look. Results: `results/v0.3/llm_eval.json`.


## Repository map

| Path | What |
|---|---|
| `src/opdscribe/normalize.py` | tokenise, Devanagari→Roman, phonetic keys, canonicalisation, number words |
| `src/opdscribe/lexicon/*.tsv` | Hinglish surface forms → SNOMED CT (symptoms, conditions, allergies, drugs + WHO AWaRe group) |
| `src/opdscribe/extract.py` | rule-based fact extraction with negation, Q→A linking, roles |
| `src/opdscribe/safety.py` | allergy conflicts, antibiotic-for-viral, NSAID-in-dengue, Watch antibiotics; v0.3: duplicate ingredients, two NSAIDs, daily-dose ceilings, pregnancy and child (per-kg) checks — see [docs/safety_rules.md](docs/safety_rules.md) |
| `src/opdscribe/patient_summary.py` | v0.3: medicine summary for the patient in Hindi and Roman Hinglish |
| `src/opdscribe/patient_context.py` | v0.3: age, weight and pregnancy status said in the consult |
| `src/opdscribe/redact.py` | v0.3: hides names, phone and ID numbers, emails before extraction (on by default) |
| `src/opdscribe/memory.py` | SQLite longitudinal store, prior context, medication reconciliation |
| `src/opdscribe/fhir.py` | FHIR R4 document Bundle (OPConsultRecord-style) |
| `src/opdscribe/metrics/` | WER, CS-WER, concept-level clinical error score |
| `src/opdscribe/crossscript.py` | Devanagari numbers, loanwords, fused words, consonant-skeleton matching for real ASR output |
| `src/opdscribe/llm_extract.py` | LLM extractor arm (closed vocabulary, evidence-validated, hybrid with rules) |
| `src/opdscribe/metrics/calibrate.py` | clinician rating agreement + CS-WER weight fitting |
| `src/opdscribe/asr/` | transcript, faster-whisper, AWS Transcribe (Mumbai) backends |
| `app/app.py` | Streamlit demo |
| `scripts/asr_benchmark.py`, `scripts/analyze_asr.py` | real-ASR benchmark and analysis |
| `src/opdscribe/sim/` | synthetic consult generator, ASR-noise simulator |
| `data/` | synthetic (83), held-out v1 (8) and v2 (12, frozen), example consult, `outside/` (kit example) |
| `scripts/run_experiments.py` | reproduces every number above |
| `scripts/import_outside_consults.py` | v0.3: converts consults written by outside writers ([kit](docs/outside_consult_kit.md)) to gold JSONL, reporting lexicon gaps |
| `scripts/eval_asr_cache.py` | v0.3: re-scores cached Whisper transcripts with the current extractor |
| `ROADMAP.md` | v0.3 plan with status and owners |
| `CHANGELOG.md` | what v0.3 changed, in plain words |

## Roadmap

See [ROADMAP.md](ROADMAP.md): outside-written test consults, doctor-set harm weights, a larger lexicon with Whisper drug hints, real voices, and product work (editable draft, patient summary, time-saved pilot).

## License

Apache-2.0. SNOMED CT content is © SNOMED International; use in India is
covered by the free NRCeS affiliate licence.
