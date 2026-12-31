# Roadmap

## Phase 0: Foundations ✅ (Dec 2026)

- [x] Project vision, pipeline and decision register
- [x] Study Omi monorepo; set up Flutter + Android toolchain on Windows
- [x] Find the integration boundary in Omi's source (conversation webhook)
- [x] Encounter JSON schema with provenance and evidence
- [x] Omi webhook receiver (FastAPI) with token check and idempotent storage
- [x] LLM extraction (Grok) with strict schema validation
- [x] Deterministic safety verifier
- [x] SOAP note renderer
- [x] Test suite (12 tests) and a fictional demo consultation

## Phase 1a: Working demo ✅ (Jan 2027)

- [x] Web app served by the service (no build step): new consultation, review, SOAP note, pet-parent summary
- [x] Three intake paths: Omi webhook, pasted transcript, uploaded audio (Whisper-compatible API)
- [x] Built-in demo consultation that runs without any API key
- [x] Vet review: edit, add, remove, confirm; edited items marked as coming from the vet; flags recomputed on save
- [x] Approval blocked while items are flagged; approved records locked
- [x] Pet-parent summary with a to-do list, plain code, approved records only
- [x] New safety rule: per-kg dose with no body weight is flagged
- [x] Any OpenAI-compatible LLM provider (Grok, Groq, OpenAI, ...)
- [x] Dockerfile; 21 tests

## Phase 1b: First real end-to-end run

- [ ] Run VetScribe with a public HTTPS URL (tunnel for development, then a small cloud deploy)
- [ ] Create a private Omi app with the Memory Creation webhook pointing at VetScribe
- [ ] Record mock consultations (English, Hindi, Hinglish) and get a real SOAP draft
- [ ] Build an evaluation set of 10+ mock consults with expected Encounters; measure missed and invented facts
- [ ] Tune the extraction prompt on that set

## Phase 2: Clinic-ready outputs

- [x] Review screen, approval, pet-parent summary, print (done in Phase 1a)
- [ ] Prescription printout in the clinic's format, with weight-based dose calculation shown for the vet to confirm
- [ ] Pet-parent summary in Hindi and Marathi
- [ ] Login and per-clinic data
- [ ] Share the summary on WhatsApp

## Phase 3: Grounded suggestions (RAG)

- [ ] Start with clinic-written protocols; add licensed or open references
- [ ] Chunk, embed, store in PostgreSQL + pgvector
- [ ] Suggestions carry `source: reference` with citations; vet accepts or rejects each one

## Phase 4: Own the capture pipeline

Reverse-engineering track (running in parallel, learning Dart/Flutter along the way):

- [ ] App startup (`main.dart`) and initialisation
- [ ] Routing and first screen
- [ ] Authentication (Firebase) and how to replace it
- [ ] Omi device and Bluetooth audio
- [ ] Recording and audio upload
- [ ] Backend communication (`/v4/listen` websocket, REST API)
- [ ] Transcription and AI processing

Then:

- [ ] Forked, vet-focused Flutter app (consult start/stop, patient tagging)
- [ ] Whisper transcription; evaluate speaker separation for Hinglish
- [ ] Own auth (Supabase) and data storage; consent capture

## Phase 5: Clinic integration

- [ ] Export to clinic software (PIMS/EMR)
- [ ] Multi-vet, multi-clinic accounts

## Progress log

| Date | Work |
|---|---|
| 2027-01-01 | v0.2 working demo: web app, paste/audio/demo intake, vet review and approval, pet-parent summary, per-kg dose check, provider-agnostic LLM, Dockerfile. Found and fixed: stale "not stated" notes stayed after the vet filled the gap. |
| 2026-12-01 | Repo created. Verified Omi's webhook boundary in source. Built Encounter schema, webhook service, extraction, safety verifier, SOAP renderer, tests and docs. |
