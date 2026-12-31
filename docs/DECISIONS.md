# Decision register

| ID | Area | Decision | Why | Status |
|---|---|---|---|---|
| D-01 | Base | Build on Omi instead of from scratch | Capture, transcription, wearable, mobile app and backend already exist (MIT licence) | Decided |
| D-02 | Architecture | Vet intelligence is a separate layer with a clear boundary to Omi | Preserve what works; Omi can be upgraded or replaced without touching clinical logic | Decided |
| D-03 | Data model | Canonical Encounter JSON between transcript and all outputs | One checked record feeds SOAP, owner summary, exports; corrections happen once | Decided |
| D-04 | Safety | LLM extracts and organises; it never invents protocols or doses | Clinical safety; see [SAFETY.md](SAFETY.md) | Decided |
| D-05 | Safety | Provenance + evidence on every fact, checked by plain code | Don't trust the model to police itself | Implemented |
| D-06 | Knowledge | Clinical suggestions only via RAG over trusted, citable sources | Grounded, reviewable suggestions | Decided, not built |
| D-07 | Language | Accept English / Hindi / Marathi / Hinglish input, produce English clinical records | Real Indian clinic conversations | Decided |
| D-08 | Integration | Phase 1 connects through Omi's conversation webhook, no Omi code changes | Fastest end-to-end path; verified in Omi source | Implemented |
| D-09 | Output | SOAP note rendered by code from the Encounter, not by the LLM | Note can't contain anything that isn't in the checked record | Implemented |
| D-10 | Backend | Own Python + FastAPI service controls the clinical pipeline | Full control over prompts, safety and data | Implemented |
| D-11 | LLM | Grok (xAI) first, behind a small `LLM` interface; model name from config | Free/cheap to start; easy to switch on accuracy, cost or data policy | Implemented |
| D-12 | Storage | SQLite for MVP, PostgreSQL (+ pgvector for RAG) as target | Zero setup now; clear migration path | MVP done |
| D-13 | Transcription | Whisper as the target STT | Strong multilingual support; can be self-hosted | Planned |
| D-14 | Auth | Consider Supabase for auth only, not as the whole backend | Keep clinical logic in our own service | Proposed |
| D-15 | Infra | No Redis until a real need appears | Less to run | Decided |
| D-17 | Demo | Web app served by the FastAPI service as one static file, no frontend build | Anyone can run the demo with only Python; nothing extra to maintain | Implemented |
| D-18 | Intake | Accept pasted transcripts and uploaded audio as well as Omi | Demo and testing without an Omi device; Omi stays the main capture path | Implemented |
| D-19 | Review | Approval blocked while any item is flagged; vet edits marked `source: vet` | The record shows exactly what the vet changed or confirmed | Implemented |
| D-20 | LLM | Any OpenAI-compatible provider via `LLM_BASE_URL` | Grok's free tier is not guaranteed; Groq/OpenAI/local models work the same | Implemented |
| D-16 | Mobile | Reverse-engineer Omi's Flutter app before modifying it (startup -> routing -> auth -> BLE -> audio -> API) | Change only what we understand | In progress |

## Open questions

- Which transcription gives the best accuracy on Hinglish consultations with drug names?
- Does Omi's speaker separation hold up in a noisy clinic with two or three people talking?
- Data handling terms of Omi cloud and the LLM provider for client recordings.
- Which veterinary references can legally be used for RAG?
- Review UI: web dashboard or inside the mobile app?
