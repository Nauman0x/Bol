# Data log

Recordings and ratings are personal data. They live in the project's private database and in `data/` (git-ignored). Never commit them.

| Item | Source | Consent | Use |
|---|---|---|---|
| Ashna (female, 18-24, Lahore), speaker `c96c5c98`, 50 clips | Recorder web app (`eval-recorder`), 2026-11 | Ticked in-app consent. Project owner stated on 2026-11-25 that she is a project collaborator who agreed to her recordings being played to listening-test raters. | ASR benchmark input; human reference in listening test v1; shared with Khadija (project collaborator) through database access for her TTS benchmark, 2026-12-02 |
| Esha (female), 6 h of recordings in total + 80 held-out test recordings | Project recording tool (`urdu-tts/recording`), 2026-11-11 | Project owner stated on 2026-11-25 that Esha has agreed to her recordings being played to raters, and on 2026-12-02 that she agreed to the voice trained on them being published | Training data for the Esha TTS voice (published as `urdu-tts/models/ur_PK-bol_esha-medium.onnx`); her 80 held-out real recordings are the human ceiling in listening test v2 |
| Listening-test raters | `/listen` page | In-app consent; no name, phone or email stored | MOS, A/B preference and accent ratings |

Known issue: clips n01, n02, n04, n05, n06 of `c96c5c98` were recorded before the recorder's right-to-left digit-display fix and are excluded from scoring (flag `invalid_stimulus`).

Correction, 2026-12-02: speaker `c96c5c98` is Ashna, not Esha. The 2026-11-25 entry said they were the same person; the project owner corrected this. Listening test v1 used Ashna's clips as its human reference; listening test v2 uses Esha's own held-out recordings and is unaffected.

The identities and consents above are the project owner's statements, not independently verified. Ashna's recordings live in the Aiven database and in git-ignored `data/` folders only. Esha's recordings live in the training PC's `urdu-tts/data/esha` and on the `dev-esha` branch.

2026-12-02: the project owner stated that Ashna (`c96c5c98`) consents to cloud processing of her benchmark clips. Her 42 scored clips were sent to ElevenLabs Scribe v2 (speech-to-text) for the Arm A comparison; the transcripts are in `data/stt_scribe.tsv` and `results/asr_scribe.tsv`. ElevenLabs output is used for evaluation only, never for training.
