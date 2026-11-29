# Project report — *AI Secret-Knock Recognition*

**Team:** Hammad Khalid, Jawad Nazar

## What it does

Our project investigates whether a small, locally running model can distinguish a secret knocking pattern from other sounds. The device listens through a six-microphone HAT, records three seconds after a loud sound, and classifies the recording as `secret` or `other`. It prints a score, saves every classified attempt as a WAV file, and shows red for locked/rejected or green for accepted/unlocked. The prototype does not operate a servo or a physical lock.

## How it works

**ReSpeaker microphones → loud-sound trigger → three-second recording → strongest microphone selected by RMS → 24 log-mel bands pooled into 48 time bins → StandardScaler + MLPClassifier → accept/reject → saved WAV and LED indication.**

The Raspberry Pi 5 performs capture, feature extraction, inference, and GPIO control locally. Each recording becomes 1,152 input values, and the model has one hidden layer of 24 neurons. A secret score of at least 0.80 produces the accepted/unlocked indication; a lower score is rejected.

## Data

Hammad recorded the examples on the project Raspberry Pi using `collect_knock_data.py`. The final dataset contains **20 secret-pattern recordings** and **59 other-sound recordings**, giving **79 three-second WAV files** in total. Recordings were captured at 16 kHz from the eight-slot ReSpeaker stream; slots 0–1 were loopback, while slots 2–7 contained the six microphones. The software selected the strongest microphone for each example.

Our original plan changed during implementation: we stopped pursuing the servo/ESP32 direction and concentrated on obtaining a working microphone-only classifier. The dataset is therefore real but small and imbalanced, with approximately 25% secret and 75% other examples.

## Results

The stratified 75/25 split produced 20 held-out test recordings. The model achieved **80% accuracy (16/20)**.

| Actual → predicted | other | secret |
| --- | ---: | ---: |
| other | 11 | **4** |
| secret | 0 | **5** |

The model detected **5/5 secret recordings** and rejected **11/15 other recordings**. Its main weakness is the **four false accepts**: unrelated or incorrect sounds were scored as secret. Only five secrets appeared in the test split, so the perfect secret recall is based on very little evidence. The small secret class, limited variety of difficult wrong rhythms, and the decision to lower the acceptance threshold from 0.98 to 0.80 help explain this weakness. The score is used as a decision score, not as a calibrated probability.

## The two sentences

- **Platform:** we use **Raspberry Pi 5** because **the components required for our original ESP32 approach were unavailable, and the Pi supports the ReSpeaker HAT and local Python/scikit-learn inference**.
- **Threat model:** asset **the integrity of the locked/unlocked decision** · threat **an incorrect or deliberately imitated sound being accepted as the secret knock** · response **reject scores below the threshold, retain red/locked indication on rejection or error, save attempts for review, and improve training with harder negative examples**.

## What was hard, and what you'd do next

The hardest technical problem was making the ReSpeaker work on the Pi 5: the stock driver did not provide the required audio path, so we used a community driver, matched the kernel headers, and verified both ALSA cards and the codec heartbeat. We also lost time because `hammad.local` identified the Windows laptop rather than the Pi. With another week, we would collect more varied secret examples and similar wrong-rhythm negatives, then test in the final mounting position before tuning the threshold. From the start, we would separate driver validation, data collection, and model evaluation into smaller tests and keep a larger held-out set.

## Who did what

**Hammad and Jawad** both team members worked on Raspberry Pi/ReSpeaker setup, SSH and driver troubleshooting, recording sessions, model training, live testing, LED integration, and documentation.

## AI use

We used **AI**, for **AI-assisted iterative coding (vibe coding)**, code generation and refinement, and code debugging. It also helped troubleshoot SSH, I²C, ALSA, kernel-header, driver, package-installation, and model-label problems. The team connected the hardware, ran and tested the code, recorded the dataset, and verified the reported terminal results. The deployed classifier runs locally and does not call a cloud AI service.
