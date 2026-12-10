# Roadmap to an end-semester product (v0.3 onwards)

This roadmap comes from a critique of the mid-term prototype. The idea and the method were sound, but most numbers came from data we wrote ourselves, the vocabulary was tiny, the speech was one clean synthetic voice, and nothing had been checked by doctors.

The three changes that matter most are:
1. **test consults written by people outside the team;**
2. **harm weights set by doctors;**
3. **a much bigger drug list, used to give Whisper hints.**

Status: ✅ done · 🔄 in progress · ⏳ needs people or access · 💡 later.
The owner column follows the contribution split on the mid-term slides.

## 1 · Trustworthy evaluation

| Item | Status | Owner | Notes |
|---|---|---|---|
| Kit and converter for consults written by outsiders | ✅ | Adarsh | `docs/outside_consult_kit.md`, `scripts/import_outside_consults.py`. Unknown terms are reported as lexicon gaps, never dropped |
| Collect at least 50 outside consults from at least 5 writers, then freeze in git | ⏳ | Adarsh, Musaf | Ask medical-student contacts; commit before running the scribe |
| Doctors rate the 114 error items, then refit weights | ⏳ | Tanish, Musaf | `docs/clinician_rating_protocol.md`; at least 3 raters; report agreement |
| Show that the note-level clinical error score agrees with doctors' harm ratings | ⏳ | Tanish | This becomes the headline validity result |

## 2 · Vocabulary and safety

| Item | Status | Owner | Notes |
|---|---|---|---|
| Drug list from 28 to 64 drugs (244 names): Indian brands and combination products with ingredients | ✅ | Sahaj | No regression on either held-out set; clashing brands removed (Rablet vs "tablet", Reactin vs "reaction") |
| Duplicate-ingredient, two-NSAID and daily-dose-ceiling checks | ✅ | Shivansh | Ingredient level, so Dolo + Sinarest counts as two sources of paracetamol; over 4 g a day is critical |
| SNOMED drug and concept codes checked on public SNOMED browsers | ✅ | Rishita, Arnav | Drugs 54/64 `verified-web` (10 combinations/ORS left uncoded on purpose); concepts 40/40 `verified-web`; fixed metformin (product code was used instead of substance). See docs/terminology.md |
| Final check of all codes against the SNOMED CT India release and India Drug Extension | ⏳ | Shivansh, Arnav | Needs the free NRCeS affiliate licence login. Public-browser checks are done; this is the last step before clinical use |
| Grow the concepts list (40 today) from the outside-consult lexicon gaps | ⏳ | Sahaj | Let real gaps decide what to add |
| Pregnancy and child-dose checks | ✅ first version | Shivansh | Age, weight and pregnancy are picked up from the consult (`patient_context.py`) or set by the doctor in the draft; rules listed in `docs/safety_rules.md` for doctors to keep, change or drop. No false hits on any existing consult |
| Kidney and liver dose checks | 💡 | Shivansh | Need creatinine/eGFR in the note |
| Doctors review the safety rule list | ⏳ | Tanish, Rishita | `docs/safety_rules.md`, same session as the harm-weight rating |

## 3 · Speech

| Item | Status | Owner | Notes |
|---|---|---|---|
| Drug hints for Whisper, built only from the lexicon and a general prescribing order (no test sentences) | ✅ | Prakhar | Critical errors −35% on 16 consults (p = 0.03); −21% on held-out v2 (not significant). Hints sometimes make Whisper output garbage; see README v0.3 |
| Confirm "fallback 2" and the past-visit extractor fix on new audio | ⏳ | Prakhar | Both were designed after seeing v2, so they need outside consults or role-play recordings to test |
| OPD-babble noise runs (10 and 5 dB) | ⏳ | Prakhar | Code exists; about 2 h of CPU per condition |
| Compare Whisper large-v3, AI4Bharat Indic models and a commercial hi-IN API | ⏳ | Prakhar | Hugging Face is blocked in the cloud sandbox: download models on a laptop |
| Speaker separation (diarisation), with its effect on note errors measured | 💡 | Prakhar, Arnav | Today we assume speaker turns are given |
| Consented role-play recordings with real voices and noise | ⏳ | Musaf, all | `docs/roleplay_recording_protocol.md` (consent text in English and Hindi) |

## 4 · Product

| Item | Status | Owner | Notes |
|---|---|---|---|
| Editable draft: doctor fixes medicines, findings and allergies; safety reruns live; saved only after "Confirm" | ✅ | Dheeraj | `Scribe.finalize()`; nothing goes to history until confirmed |
| Patient summary in Hindi and Roman Hinglish | ✅ | Dheeraj | `opdscribe.patient_summary`; restates the note only, no new advice |
| Record or upload audio in the app, transcribed with drug hints | ✅ experimental | Dheeraj | Works end to end (`FasterWhisperASR`, ffmpeg decode). Small models drift into English and merge speakers; medium is better but too slow on free hosting. Needs `faster-whisper` installed; off on the hosted demo |
| Time-saved pilot with 3–5 doctors | ⏳ | Musaf, Dheeraj | Protocol in `docs/roleplay_recording_protocol.md` part B |
| Send FHIR to the ABDM sandbox | 💡 | Arnav | Needs sandbox registration |
| Redact names and phone numbers from transcripts | ✅ first version | Musaf | `opdscribe.redact`, on by default: names after "mera naam…"/"my name is…"/"मेरा नाम…" or in reply to "aapka naam?", Indian mobile numbers, 12-digit IDs, emails. Never removes a lexicon word; a no-op on all existing consults (tested). Compare with Sahaj's parallel version and credit it if merged. Addresses and names said mid-sentence are not caught yet |

## 5 · LLM extractor

| Item | Status | Owner | Notes |
|---|---|---|---|
| Rules vs LLM vs hybrid on held-out v2 and the outside set, with an invented-fact rate | 🔄 first run done (Gemini 2.5 Flash, typed held-out v1 and v2; see README). Outside set and invented-fact rate still to do · ⏳ | Rishita | Needs model API credentials set up by the team |
