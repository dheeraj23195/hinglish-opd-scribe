# Writing test consults for us (kit for outside writers)

**Who this is for:** medical students, interns or doctors who are **not** on the team.
**Why we need you:** our own team wrote both the scribe and its test data, so our scores may flatter us. Consults written by you, in your own words, are the fair test.

## What to write

- **Length:** one short OPD consult, the way it really sounds. 6–15 lines, Hinglish, typed in Roman or Devanagari, whichever is natural.
- **Mix it up.** Make the doctor and patient sound like real people:
  - one-word answers ("Nahi ji");
  - brand names (Dolo, Pan D, Azithral);
  - "1-0-1" doses;
  - an attendant speaking for the patient;
  - small talk.
- **Pick any common OPD case:** fever, cold, cough, loose motions, acidity, BP, sugar, UTI, headache, body pain, skin itch, and so on. Don't look at our code or word lists first.
- **Please also write some cases with a mistake in them** for the scribe to catch, for example:
  - an antibiotic for a viral fever;
  - a painkiller in dengue;
  - two paracetamol brands together;
  - a drug the patient is allergic to.

## Format (copy this, one consult per block, blocks separated by a line of `===`)

```
id: OX-AB-01
writer: your initials, your year or role
date: 2026-12-15
scenario: one line in plain words

D: doctor's line
P: patient's line (use A: for an attendant)
D: ...

[answer]
symptoms: fever (yes, 4 days); cough (no); body ache (yes)
history: diabetes; -
diagnosis: viral fever
allergies: penicillin   (or: none)
medicines: Dolo 650 | 650 mg | TDS | 3 days; Azithral | 500 mg | OD | 3 days
vitals: temperature 101; bp 130/80; pulse 88; spo2 98; fasting sugar 140
follow-up: 5 days
flags: antibiotic for viral   (or: -)
```

Rules for the `[answer]` part:
- **Symptoms:** write *(no)* when the patient **denies** a symptom.
- **Medicines:** use `name | dose | how often | for how long`. How often can be `OD / BD / TDS / QID / HS / SOS`, or `1-0-1`, or "twice a day".
- **Flags:** use any of `antibiotic for viral`, `allergy conflict`, `nsaid in dengue`, `duplicate drug`, `overdose`, `two nsaids`, or `-`.
- **Unknown terms:** if you aren't sure what to call something, write it your way. Our converter lists every term it doesn't know, which tells us what our word lists are missing. That is useful too.

A filled example is in `data/outside/EXAMPLE.txt`. A full one takes about 5 minutes.

## What we do with it

1. **Convert:** `python scripts/import_outside_consults.py data/outside/raw/*.txt --out data/outside/outside_v1.jsonl`.
2. **Freeze:** commit the file to git before running the scribe on it, so nobody can tune the scribe to it afterwards.
3. **Score:** run the scribe on it and report every error, including unknown terms.
4. **Credit:** writers are named in the acknowledgements unless they ask not to be.

**Target:** at least 50 consults from at least 5 different writers, so no single person's style dominates.

**Privacy:** please **make these up**. Don't copy a real patient's consult, name or phone number.
