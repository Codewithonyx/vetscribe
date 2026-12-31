# VetScribe

**Turns a veterinary consultation into a SOAP note, a prescription and a pet-parent summary. The AI drafts, the vet approves.**

A vet records the consultation (Omi wearable, Omi app, or any audio recorder) and the conversation is often a mix of English, Hindi and Marathi. VetScribe drafts a structured clinical record from it in which **every fact points back to the transcript lines it came from**. Gaps such as a missing dose or duration are flagged, never guessed. Nothing reaches the pet parent until the vet has checked and approved it.

Goal: save each vet 3 to 5 minutes of typing per patient without lowering the quality or safety of the record.

> Status: **working demo (v0.2).** Not a medical device. Every output is a draft for a qualified veterinarian to review.

![Review screen: flagged medications and the transcript lines they came from](docs/screenshots/2-review-flags.png)

## Try it in 2 minutes

Requires Python 3.11+.

```powershell
git clone https://github.com/Codewithonyx/vetscribe.git
cd vetscribe
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
uvicorn vetscribe.app:app --reload
```

Open http://127.0.0.1:8000 and click **Load demo consultation**. The demo is a fictional Hinglish consult about a Labrador that ate chicken bones. It uses a recorded AI reply, so it needs no API key.

What to look at in the demo:

1. Two medications are flagged. **Ondansetron 0.5 mg/kg** has no body weight on record, so nobody can check the actual amount given. **Pantoprazole** has no duration. Click a line to highlight the transcript lines it came from.
2. Add the weight under Vitals, fill in the duration, save. The flags clear.
3. Approve with your name. The record locks, and the **SOAP note** and **pet-parent summary** (with a to-do list) are ready to print or copy.

To use your own consultations, copy `.env.example` to `.env` and add an AI key (any OpenAI-compatible API: Grok, Groq, OpenAI...). Add a Whisper key too to upload recordings.

Or with Docker: `docker build -t vetscribe . && docker run -p 8000:8000 --env-file .env vetscribe`

## How it works

```mermaid
flowchart LR
    A[Consultation] --> B{Intake}
    B -- "Omi webhook" --> D
    B -- "Upload audio<br/>(Whisper)" --> D
    B -- "Paste transcript" --> D
    D[Transcript<br/>lines S1, S2...] --> E[AI extraction<br/>strict schema + citations]
    E --> F[Safety checks<br/>plain code]
    F --> G[(Encounter record)]
    G --> H[Vet review:<br/>edit, fill gaps, confirm]
    H --> F
    H --> I[Approve + lock]
    I --> J[SOAP note]
    I --> K[Pet-parent summary<br/>+ to-dos]
```

1. **Intake.** Omi already captures and transcribes conversations and can post each finished one to a webhook, so VetScribe needs no changes to Omi's code. Uploaded recordings go through a Whisper API, and pasted transcripts work too.
2. **AI extraction** fills a strict schema. The model may only record what was said, must cite transcript lines for every fact, and lists what is missing.
3. **Safety checks** are ordinary code, not AI. They flag facts with no evidence or made-up evidence, medications with unstated fields, and per-kg doses without a body weight. Flags are recalculated on every save.
4. **The Encounter record** is the single source of truth. Edits the vet makes are marked as coming from the vet.
5. **Approval** is blocked while anything is flagged. After approval the record is locked.
6. **The SOAP note and pet-parent summary** are generated from the record by plain code, so they can't contain anything the vet didn't sign off.

## Screenshots

| New consultation | SOAP note | Pet-parent summary |
|---|---|---|
| ![](docs/screenshots/1-new-consultation.png) | ![](docs/screenshots/3-soap-note.png) | ![](docs/screenshots/4-pet-parent-summary.png) |

## Clinical safety principles

- **The AI organises, it does not invent.** No protocols, doses or diagnoses from the model's own knowledge.
- **Every fact has provenance:** said in the consultation (with cited lines), entered by the vet, or (planned) retrieved from a trusted reference with a citation.
- **Gaps are shown, not filled.**
- **The vet approves everything,** and approved records are locked.

Each rule and the test that enforces it: [`docs/SAFETY.md`](docs/SAFETY.md)

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | Web app |
| POST | `/omi/conversation?uid=&token=` | Omi "Memory Creation" webhook |
| POST | `/encounters/transcript` | Create from pasted text `{text, title}` |
| POST | `/encounters/audio` | Create from an audio file (multipart, up to 25 MB) |
| POST | `/demo` | Create the demo consultation |
| GET | `/encounters`, `/encounters/{id}` | List / read records |
| PUT | `/encounters/{id}/clinical` | Save the vet's edits (re-checked) |
| POST | `/encounters/{id}/approve` | Approve `{vet_name}` (blocked while items are flagged) |
| GET | `/encounters/{id}/soap` | SOAP note (Markdown) |
| GET | `/encounters/{id}/summary` | Pet-parent summary (approved records only) |
| GET | `/health` | Which AI and speech-to-text providers are configured |

Interactive docs at `/docs` when the server is running.

## Project docs

| Doc | What's in it |
|---|---|
| [Architecture](docs/ARCHITECTURE.md) | Pipeline, Encounter record, the boundary with Omi, target stack |
| [Roadmap](docs/ROADMAP.md) | Phases, milestones and progress log |
| [Decisions](docs/DECISIONS.md) | Decision register with reasons |
| [Safety](docs/SAFETY.md) | Clinical safety rules and how each is enforced |
| [Omi notes](docs/OMI_NOTES.md) | What I verified in the Omi codebase, with file paths |

## Repository layout

```text
vetscribe/
  app.py            FastAPI service and endpoints
  encounter.py      Encounter schema (the canonical clinical record)
  omi_adapter.py    Omi webhook payload -> transcript
  intake.py         pasted transcript -> transcript
  stt.py            Whisper-compatible speech-to-text
  extract.py        AI extraction prompt + schema validation
  verify.py         deterministic safety checks
  soap.py           record -> SOAP note
  owner_summary.py  approved record -> pet-parent summary
  llm.py            OpenAI-compatible LLM client (FakeLLM for tests and the demo)
  store.py          SQLite storage
  static/index.html the web app (no build step)
  demo/             fictional demo consultation and its recorded AI reply
tests/              21 tests: pipeline, safety checks, API, review flow
docs/               architecture, roadmap, decisions, safety, Omi notes, screenshots
```

## Limitations (honest list)

- The prompt has not yet been evaluated on a set of real recorded consultations. That's the next milestone.
- Uploaded audio is not split by speaker. Omi recordings are.
- No user accounts yet: run it on your own machine or behind a login.
- Pet-parent summaries are in English only for now.

## Author

**Deneb Shah** ([@Codewithonyx](https://github.com/Codewithonyx)). Works in veterinary diagnostics and imaging in Mumbai and runs community Animal Birth Control camps. B.Tech in IoT, focused on backend and ML systems.

## License

MIT. Built to work alongside [Omi](https://github.com/BasedHardware/omi), which is also MIT licensed.
