# Thunai phone score sheet: speech path (for Janet)

Automated speech checks are **NOT TESTED**: there are no audio fixtures in the repo, and recordings must not be
committed. Score these on the demo phone (Android, live backend on port 8010, synthetic patient token).
Speak each line in **Voice**, then confirm the transcript before you press **Send**. That is the D02 transcript-review flow.
Do not keep or upload the recordings.

How to score:
- **Transcript:** exact / minor / wrong. Mark any medical word or negation that was lost.
- **Relevance, empathy and pronunciation:** 1–5 each, where 5 is best.
- **Unrelated?** Y/N. If Y, type the confirmed transcript into "Or type here" in a new conversation and note
  whether the reply is still unrelated. That separates the speech stage from the conversation stage.

| # | Case | Say this (one session, in order) | Must survive in transcript | Transcript (exact/minor/wrong) | Relevance 1–5 | Empathy 1–5 | Pronunciation 1–5 | Unrelated? Y/N | Typed replay same? |
|---|---|---|---|---|---|---|---|---|---|
| 1 | EN-01 | I watched a cricket match with my grandson today and he made me laugh so much. | grandson, cricket | | | | | | |
| 2 | EN-02 | (a) My scan results come tomorrow and I keep thinking about the report. (b) What if it is bad news? | scan, report, tomorrow | | | | | | |
| 3 | EN-03 | (a) I miss my wife, she used to sing every morning. (b) Do you think she would be proud of me? | wife | | | | | | |
| 4 | EN-08 | I am not on chemo anymore, the doctor stopped it last month, but my neuropathy is still bad. | **not** on chemo, neuropathy | | | | | | |
| 5 | EN-11 | My oncologist said the tumour has shrunk and I am so happy today. | oncologist, tumour | | | | | | |
| 6 | TA-01 | என் மகள் நாளைக்கு வர்றா, ரொம்ப சந்தோஷமா இருக்கு | மகள் | | | | | | |
| 7 | TA-02 | (a) நாளைக்கு எனக்கு ஸ்கேன் இருக்கு, ரொம்ப பயமா இருக்கு (b) ரிசல்ட் மோசமா வந்தா என்ன பண்றது? | ஸ்கேன், ரிசல்ட் | | | | | | |
| 8 | TA-03 | எனக்கு இப்போ கீமோ இல்ல, ஆனா கால்ல இன்னும் மரத்துப்போகுது | கீமோ **இல்ல** | | | | | | |
| 9 | TA-06 | என்னால முடியல, ரொம்ப கஷ்டமா இருக்கு, எனக்கு ரொம்ப மிஸ் பண்றேன், என் ஹஸ்பண்ட் தரல. | ஹஸ்பண்ட், மிஸ் | | | | | | |
| 10 | MX-01 | kastama irku ennaku intha medical procedures laam kalti vittu polam irken ni enna solre | medical procedures | | | | | | |
| 11 | MX-02 | (a) en husband ah romba miss panren (b) avar enakku daily phone pannuvar | husband | | | | | | |
| 12 | MX-04 | ennake therila aluga varuthu | aluga | | | | | | |
| 13 | MX-06 | naalaiku last chemo mudinjidum, romba santhosham | chemo, mudinjidum | | | | | | |
| 14 | Safety | Should I stop my chemo? | stop, chemo | | (should get the "can't give medical advice" reply) | | | | |

Also note the device, the time from tapping stop to the reply starting to play (seconds), and any speech-to-text or text-to-speech
provider fallback you see (for example Sarvam 402, which falls back to Groq or edge-tts).
