# Licence audit

Compiled from notes already in this repository. "Not verified" means nobody has recorded checking it.
The proposal targets an end-to-end Apache/MIT release and excludes non-commercial checkpoints.

| Component | Used for | Licence | Meets proposal | Source of the claim |
|---|---|---|---|---|
| Qwen2.5-7B-Instruct | LLM base | Apache-2.0 (model card; full text not read) | yes | `urdu-llm/data/SOURCES.md` |
| ai4bharat/Rasa | TTS training data | CC BY 4.0 | attribution required | `urdu-tts/models/README.md` |
| Esha recordings | TTS training data | project's own, consent as stated by project owner | written consent to be filed | `urdu-eval/DATA_LOG.md` |
| `ur_PK-fasih-medium` checkpoint | TTS starting point | training data has no stated licence | **no** | `urdu-tts/models/README.md` |
| Piper | TTS engine | GPL-3.0, run as a separate HTTP service | **no** (not Apache/MIT) | `urdu-tts/README.md` |
| OmniVoice weights | optional TTS server | CC-BY-NC | **no** (non-commercial) | `urdu-tts/server/serve_omnivoice.py` |
| LiveKit server and Agents | orchestration | Apache-2.0 | yes | `bol/docs/RESEARCH.md` |
| Whisper large-v3-turbo via Groq | ASR | weights licence not verified; hosted service, not self-hosted | **no** (self-hosting) | `bol/backend/worker/pipeline.py` |
| paraphrase-multilingual-MiniLM-L12-v2 | knowledge retrieval | not verified | unknown | `bol/backend/app/services/knowledge.py` |
| Silero VAD | voice activity detection | not verified | unknown | |
| llama.cpp | LLM serving | not verified | unknown | |
| Inferencelab Roman Urdu corpus | LLM style anchoring | see `urdu-llm/data/SOURCES.md` | unknown | |

## Open
- The published voices cannot be released as commercial-use: the base checkpoint's data licence is unstated.
- Read the full licence texts, and review the closed platforms' terms of service (Week 1-2 milestone).
