# Role-play recordings and the time-saved study

Real patient audio needs ethics approval we don't have yet. These two studies use **consented volunteers acting out scripted consults**. That gives real voices, accents, noise and interruptions, with no patient data.

Before starting, confirm with the course instructor (and the IIIT-Delhi ethics committee if they say so) that this counts as minimal-risk volunteer work.

## Part A · Role-play recordings

**Goal:** 30–60 recorded consults with real Indian voices. This replaces our single synthetic Mac voice, which made our speech results optimistic.

**Who:**
- **Pairs of volunteers:** one plays the doctor, one the patient (sometimes add a third as an attendant).
- **Mix:** men and women, different home regions and accents, fast and slow speakers.

**Scripts:** use the consults from `docs/outside_consult_kit.md`, or our held-out v2 set. People may paraphrase naturally. We transcribe what was actually said afterwards, so paraphrasing is fine.

**Where:** record in a mix of places, and log which one was used for each consult:
- a quiet room;
- a corridor or canteen, for background chatter;
- next to a fan or AC.

**How:**
- Use one phone placed on the table between the speakers, the way a clinic would.
- Record WAV or the phone's default format, 16 kHz or higher.
- One file per consult.
- Name the file `RP-<id>_<place>.wav` (place = quiet / corridor / fan).

**Afterwards:**
1. Write the exact transcript of what was said, with D:/P:/A: labels.
2. Keep the original answer key; update it only where the speakers changed a fact.

**Storage:** keep recordings in a private team drive, **not** in the public GitHub repo. Publish only aggregate results. Delete raw audio at the end of the course unless every speaker agreed to longer keeping.

### Consent (read aloud or give to each volunteer, and keep the signed copy)

> **English.** This is a student project at IIIT-Delhi. You will act out a made-up doctor–patient conversation. It will be audio-recorded to test speech-recognition software. Do not say your real name or any real medical details. Your voice recording will be stored privately and used only by the project team. It will be deleted by [date]. Only summary results will be published. You may stop at any time and ask for your recording to be deleted, with no reason needed.
>
> **हिंदी.** यह आईआईआईटी-दिल्ली का एक छात्र प्रोजेक्ट है। आप डॉक्टर-मरीज़ की एक बनावटी बातचीत का अभिनय करेंगे। इसे रिकॉर्ड किया जाएगा ताकि बोलने को लिखने वाले सॉफ़्टवेयर की जाँच हो सके। अपना असली नाम या कोई असली बीमारी की जानकारी न बोलें। आपकी रिकॉर्डिंग सुरक्षित रखी जाएगी, सिर्फ़ प्रोजेक्ट टीम इस्तेमाल करेगी, और [तारीख] तक मिटा दी जाएगी। सिर्फ़ कुल नतीजे प्रकाशित होंगे। आप कभी भी रुक सकते हैं और अपनी रिकॉर्डिंग मिटाने को कह सकते हैं, कोई कारण बताने की ज़रूरत नहीं।
>
> Name / नाम: ________ Signature / हस्ताक्षर: ________ Date / तारीख: ________ ☐ I agree my recording may be kept until the course ends / मैं सहमत हूँ कि रिकॉर्डिंग कोर्स ख़त्म होने तक रखी जाए

## Part B · Time-saved study (does the scribe actually help?)

**Goal:** measure what hospitals care about: minutes per note, and how many errors end up in the final note.

**Who:** 3–5 doctors or interns (a short commitment of about 45 minutes each).

**Design** (each doctor does both, in random order, so learning effects cancel out):
1. **By hand:** they listen to 5 recorded role-play consults and write each note themselves.
2. **With the scribe:** for 5 *different* consults, they review and correct the scribe's draft in the app ("Review the draft" → "Confirm and save").

**Measure for each note:**
- minutes taken (stopwatch);
- errors left in the final note, scored against the answer key with our clinical error score (critical / major / minor);
- a 1–5 rating: "How much would you trust this draft?"

**Report:**
- median minutes, by hand vs with the scribe;
- errors per note in each condition;
- how many critical errors the doctors **missed** in the scribe's drafts. This is the honest safety number: a scribe that saves time but slips errors past tired doctors is not a win.

With 3–5 doctors this is a pilot, not proof. Say so in the report.
