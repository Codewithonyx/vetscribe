# Omi codebase notes

Findings from reading the [Omi](https://github.com/BasedHardware/omi) source. Paths are relative to the Omi repo. Only things checked in the code are listed as verified.

## Repo map

| Folder | Tech | Relevance |
|---|---|---|
| `app/` | Flutter / Dart mobile app | High: capture UI, BLE device, audio streaming |
| `backend/` | Python FastAPI, Firebase/Firestore, Redis | High: transcription pipeline, conversation processing, webhooks |
| `desktop/macos/` | Swift + Rust | Low for now |
| `desktop/windows/` | Electron + React + TypeScript | Possible later (Windows desk recorder) |
| `omi/` | Device firmware (nRF / Zephyr, C) | Only if hardware changes are needed |
| `omiGlass/` | ESP32-S3 firmware | Not needed |
| `web/`, `plugins/`, `sdks/`, `docs/` | Next.js, plugin SDK, docs | Reference |

Agent/contributor rules live in `AGENTS.md`, product principles in `PRODUCT.md`.

## Verified

**Conversation webhook (our phase 1 boundary).**
`backend/utils/app_integrations.py` -> `trigger_external_integrations(uid, conversation, ...)`
- Runs when a conversation is created/finalised; skips discarded or locked conversations.
- For each enabled app whose `external_integration.triggers_on == 'memory_creation'` (`backend/models/app.py`), POSTs `conversation_to_dict(conversation)` to `webhook_url` with `?uid=` appended (keeps an existing query string).
- Sends `X-Omi-Idempotency-Key` when called from finalisation workers.
- Circuit breaker plus health tracking: failing webhooks trigger owner notifications at 24h/48h and auto-disable at 72h.
- Other trigger types: `transcript_processed` (real-time segments) and `audio_bytes` (raw audio stream).
- Docs: `docs/doc/developer/apps/Integrations.mdx`.

**Conversation model.** `backend/models/conversation.py` -> `Conversation`: `id`, `created_at`, `started_at`, `finished_at`, `source`, `language`, `structured`, `transcript_segments`, `apps_results`, `discarded`, `status`, ...

**Transcript segment.** `backend/models/transcript_segment.py` -> `TranscriptSegment`: `text`, `speaker` (`SPEAKER_00`...), `speaker_id`, `is_user` (the device wearer), `person_id`, `start`, `end`, `translations`, `stt_provider`.

**Post-conversation processing.** `backend/utils/conversations/process_conversation.py` -> `process_conversation` builds the structured summary via `get_transcript_structure` and runs "summary apps" via `get_app_result` (`backend/utils/llm/conversation_processing.py`), which apply an app's `memory_prompt` to the transcript. This is a second possible hook (prompt-only Omi app) but it can't enforce our schema or safety checks, so the webhook is preferred.

**Mobile app config.** `app/lib/env/env.dart` and `dev_env.dart` read `API_BASE_URL` (via `envied`), with a runtime override. HTTP client code is in `app/lib/backend/http/` (`api/`, `webhooks.dart`, ...). Live audio goes to the backend's `/v4/listen` websocket (`app/lib/services/capture/conversation_source_for_device.dart`). `FirebaseAuth` is referenced in 6 Dart files under `app/lib`.

**Backend offline harness.** `PROVIDER_MODE=offline make dev-up` (repo root `Makefile`, `scripts/dev-harness/`) runs the backend with fake providers.

## Not yet verified (next in the reverse-engineering track)

- App startup order in `app/lib/main.dart` (473 lines) and `startup_routing.dart`
- How deeply Firebase is used beyond auth (Firestore reads from the app?)
- BLE audio path from device to app (`AUDIO_SYSTEM_DOCUMENTATION.md` is the starting point)
- Which STT provider Omi cloud uses for Hindi / Hinglish and how good it is

## Local clone state (my machine)

- Clone of upstream `main` (at `25d372d31a`, "android: target API level 36").
- `app/pubspec.lock` shows 2,539 lines changed both ways, most likely line endings only (Windows). Leave as is until checked.
- `app/NOTES` is a personal notes file (untracked).
