# Architecture

## The problem

During a consultation a vet talks to the pet parent, examines the animal, explains the plan and prescribes. Afterwards the same information has to be typed into the record and the prescription, usually from memory. Conversations in Indian clinics switch freely between English, Hindi, Marathi and Hinglish, with more than one speaker.

## Design in one sentence

**Keep what Omi already does well (capture, transcription, speakers) and build the veterinary intelligence as a separate, well-defined layer that talks to Omi only through a clear boundary.**

## Target pipeline

```text
Consultation audio (multilingual, multiple speakers)
  -> Transcription (Omi today; Whisper planned)
  -> Speaker separation and transcript cleaning
  -> Clinical extraction (LLM, strict schema, cited evidence)
  -> Safety verification (plain code)
  -> Canonical Encounter JSON           <- single source of truth
  -> LLM + RAG suggestions (planned, grounded in trusted references only)
  -> Vet review and approval
  -> Outputs: SOAP note, prescription, pet-parent summary, to-dos, follow-up, clinic export
```

## The boundary with Omi

Omi apps can register an external integration webhook. When a conversation is finalised, Omi's backend posts the whole conversation (id, timestamps, language, transcript segments with speaker labels and timings, Omi's own summary) to that URL with `?uid=<user>` appended. Code: `backend/utils/app_integrations.py` -> `trigger_external_integrations` in the Omi repo.

Consequences:

- **Phase 1 needs zero changes to Omi's code.** A private Omi app points its webhook at VetScribe.
- Omi tracks webhook health and auto-disables failing webhooks, so VetScribe answers immediately and does the slow LLM work in the background.
- Omi may deliver the same conversation more than once (it sends an `X-Omi-Idempotency-Key`). VetScribe stores one Encounter per Omi conversation id, so repeats update instead of duplicating.
- Any query string on the webhook URL is kept, so a secret `token` parameter protects the endpoint.

Later phases move capture and transcription under our control (forked Flutter app, Whisper, our own auth), but the Encounter layer does not change, because it only depends on a transcript.

## Encounter JSON

Defined in [`vetscribe/encounter.py`](../vetscribe/encounter.py).

```text
Encounter
  id, omi_conversation_id, omi_uid, started_at, finished_at, language, status
  transcript[]            segment_id (S1..), speaker, text, start, end
  clinical
    patient               name, species, breed, age, sex, neuter_status
    owner_name
    presenting_complaint[]  Fact
    history[]               Fact
    exam_findings[]         Fact
    vitals[]                Measurement (name, value, unit)
    assessment[]            Fact
    diagnostics_planned[]   Fact
    medications[]           Medication (name, dose, dose_unit, route, frequency, duration, notes)
    owner_instructions[]    Fact
    follow_up[]             Fact
    missing_information[]   text

Every Fact / Measurement / Medication also carries:
  source      consultation | reference | vet
  evidence    segment_ids[], quote
  review      ok | needs_review, review_reason
```

Status flow: `extracting` -> `draft` (AI extracted and verified) -> `approved` (vet signed off, locked). `pending_extraction` means the transcript is stored but no AI draft exists (no model configured, or extraction failed; the error is kept).

Why an intermediate record instead of generating the SOAP note directly:

- one checked dataset feeds many outputs (SOAP, owner summary, referral letter, prescription, clinic export)
- the vet corrects facts once, and every output picks up the correction
- validation is possible: you can check a structured record, you cannot reliably check free text

## Components (current)

| Module | Responsibility |
|---|---|
| `omi_adapter.py` | Parse Omi's payload tolerantly, build the transcript with stable ids |
| `intake.py` | Parse a pasted "Speaker: text" transcript |
| `stt.py` | Whisper-compatible speech-to-text for uploaded audio |
| `owner_summary.py` | Pet-parent summary and to-do list from an approved record |
| `static/index.html` | The web app: intake, review, approval, documents |
| `extract.py` | Prompt + JSON schema for the LLM, validate the reply |
| `verify.py` | Deterministic safety checks (see [SAFETY.md](SAFETY.md)) |
| `soap.py` | Render the SOAP note from the Encounter, no LLM |
| `llm.py` | `LLM` interface; OpenAI-compatible client (Grok by default); `FakeLLM` for tests and the demo |
| `store.py` | SQLite store keyed by Omi conversation id |
| `app.py` | FastAPI: webhook, encounter read endpoints, background extraction |

## Target stack

| Layer | MVP | Target |
|---|---|---|
| Capture | Omi device / Omi app | Forked Omi Flutter app |
| Transcription | Omi backend | Whisper (multilingual) |
| Speaker separation | Omi | To be evaluated for Hinglish consults |
| Orchestration | Python + FastAPI | Same |
| LLM | Grok (xAI) behind an interface | Provider chosen on accuracy, cost and data policy |
| Storage | SQLite | PostgreSQL |
| Clinical references | none | RAG over clinic protocols and licensed references, pgvector |
| Auth | Webhook token | Supabase Auth (auth only, not the whole backend) |
| Review UI | Web app served by the service | Same, plus in-app view in the Flutter app |
