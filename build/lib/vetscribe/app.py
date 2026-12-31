"""FastAPI service: consultations in (Omi webhook, pasted transcript, uploaded audio), vet records out.

Run:  uvicorn vetscribe.app:app --reload     then open http://127.0.0.1:8000
For Omi, register  https://<your-public-url>/omi/conversation?token=<OMI_WEBHOOK_TOKEN>
as the "Memory Creation Webhook" of a private Omi app.
"""

from __future__ import annotations

import hmac
import logging
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel, Field

from .encounter import ClinicalContent, Encounter, EncounterStatus, TranscriptLine
from .extract import extract_clinical
from .llm import LLM, FakeLLM, llm_from_env
from .omi_adapter import OmiConversation, to_transcript
from .owner_summary import NotApproved, render_owner_summary
from .intake import parse_pasted_transcript
from .soap import render_soap
from .store import EncounterStore
from .stt import STT, stt_from_env
from .verify import verify

load_dotenv()  # read .env if present
logger = logging.getLogger("vetscribe")

STATIC = Path(__file__).resolve().parent / "static"
DEMO = Path(__file__).resolve().parent / "demo"
MAX_AUDIO_BYTES = 25 * 1024 * 1024  # Whisper APIs (Groq, OpenAI) cap uploads at 25 MB
MAX_TRANSCRIPT_CHARS = 60_000


class PastedTranscript(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_TRANSCRIPT_CHARS)
    title: Optional[str] = Field(default=None, max_length=120)


class Approval(BaseModel):
    vet_name: str = Field(min_length=2, max_length=80)


def create_app(
    store: Optional[EncounterStore] = None,
    llm: Optional[LLM] = None,
    webhook_token: Optional[str] = None,
    stt: Optional[STT] = None,
    use_env: bool = True,
) -> FastAPI:
    """use_env=False (tests) ignores .env so only the passed-in providers are used."""
    store = store or EncounterStore(os.getenv("VETSCRIBE_DB", "vetscribe.db"))
    if llm is None and use_env:
        llm = llm_from_env()
    if stt is None and use_env:
        stt = stt_from_env()
    if webhook_token is None:
        webhook_token = os.getenv("OMI_WEBHOOK_TOKEN", "") if use_env else ""

    app = FastAPI(title="VetScribe", version="0.2.0")

    # ---------- helpers ----------

    def run_extraction(encounter_id: str, model: Optional[LLM]) -> None:
        enc = store.get(encounter_id)
        if enc is None or model is None:
            return
        try:
            enc.clinical = extract_clinical(model, enc.transcript)
            enc.status = EncounterStatus.draft
            enc.extraction_error = None
            enc.extracted_by = model.name
        except Exception as exc:  # ExtractionError, network errors, ...: keep the transcript regardless
            logger.warning("extraction failed for %s: %s", encounter_id, type(exc).__name__)
            enc.status = EncounterStatus.pending_extraction
            enc.extraction_error = str(exc)[:500]
        store.save(enc)

    def start(enc: Encounter, background: BackgroundTasks, model: Optional[LLM]) -> dict:
        if model is not None:
            enc.status = EncounterStatus.extracting
        store.save(enc)
        background.add_task(run_extraction, enc.id, model)
        return {"encounter_id": enc.id, "status": enc.status.value}

    def load(encounter_id: str) -> Encounter:
        enc = store.get(encounter_id)
        if not enc:
            raise HTTPException(status_code=404, detail="not found")
        return enc

    def new_encounter(intake: str, transcript: List[TranscriptLine], title: Optional[str] = None) -> Encounter:
        now = datetime.now(timezone.utc)
        return Encounter(
            id=uuid.uuid4().hex,
            omi_conversation_id=f"{intake}-{uuid.uuid4().hex}",
            intake=intake,
            title=title,
            started_at=now,
            transcript=transcript,
        )

    # ---------- UI + status ----------

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC / "index.html")

    @app.get("/health")
    def health() -> dict:
        return {
            "ok": True,
            "llm": llm.name if llm else None,
            "speech_to_text": stt.name if stt else None,
            "omi_webhook_protected": bool(webhook_token),
        }

    # ---------- intake ----------

    @app.post("/omi/conversation")
    def omi_conversation(
        conv: OmiConversation,
        background: BackgroundTasks,
        uid: Optional[str] = Query(default=None),
        token: str = Query(default=""),
    ) -> dict:
        # Omi keeps any query string on the webhook URL, so a secret token there keeps strangers out.
        if webhook_token and not hmac.compare_digest(token, webhook_token):
            raise HTTPException(status_code=401, detail="bad token")
        if conv.discarded:
            return {"skipped": "discarded"}
        transcript = to_transcript(conv)
        if not transcript:
            return {"skipped": "empty transcript"}

        existing = store.get_by_conversation(conv.id)
        if existing and existing.status == EncounterStatus.approved:
            return {"encounter_id": existing.id, "skipped": "already approved"}

        enc = Encounter(
            id=existing.id if existing else uuid.uuid4().hex,
            omi_conversation_id=conv.id,
            intake="omi",
            title=conv.structured.title or None,
            omi_uid=uid,
            started_at=conv.started_at,
            finished_at=conv.finished_at,
            language=conv.language,
            transcript=transcript,
        )
        # Reply fast; Omi tracks webhook health and disables slow/failing ones.
        return start(enc, background, llm)

    @app.post("/encounters/transcript")
    def from_transcript(body: PastedTranscript, background: BackgroundTasks) -> dict:
        transcript = parse_pasted_transcript(body.text)
        if not transcript:
            raise HTTPException(status_code=422, detail="transcript is empty")
        return start(new_encounter("paste", transcript, body.title), background, llm)

    @app.post("/encounters/audio")
    def from_audio(
        background: BackgroundTasks,
        file: UploadFile = File(...),
        language: Optional[str] = Form(default=None),
        title: Optional[str] = Form(default=None),
    ) -> dict:
        if stt is None:
            raise HTTPException(status_code=503, detail="speech-to-text is not configured (set STT_* in .env)")
        data = file.file.read(MAX_AUDIO_BYTES + 1)
        if len(data) > MAX_AUDIO_BYTES:
            raise HTTPException(status_code=413, detail="audio file is larger than 25 MB")
        if not data:
            raise HTTPException(status_code=422, detail="audio file is empty")
        try:
            transcript = stt.transcribe(file.filename or "audio", data, language or None)
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"transcription failed: {type(exc).__name__}") from exc
        if not transcript:
            raise HTTPException(status_code=422, detail="no speech found in the recording")
        enc = new_encounter("audio", transcript, title or file.filename)
        enc.language = language or None
        return start(enc, background, llm)

    @app.post("/demo")
    def demo(background: BackgroundTasks) -> dict:
        """Fictional consultation + a recorded AI reply, so the full flow works without API keys."""
        conv = OmiConversation.model_validate_json((DEMO / "consultation.json").read_text(encoding="utf-8"))
        enc = new_encounter("demo", to_transcript(conv), "Demo: Bruno, vomiting")
        enc.language = conv.language
        return start(enc, background, FakeLLM((DEMO / "ai_reply.json").read_text(encoding="utf-8")))

    # ---------- read ----------

    @app.get("/encounters")
    def list_encounters(limit: int = 50) -> list[dict]:
        return [
            {
                "id": e.id,
                "title": e.title,
                "intake": e.intake,
                "received_at": e.received_at,
                "status": e.status,
                "patient": e.clinical.patient.name,
                "open_flags": len(e.open_flags()),
            }
            for e in store.list(limit)
        ]

    @app.get("/encounters/{encounter_id}")
    def get_encounter(encounter_id: str) -> dict:
        enc = load(encounter_id)
        return {**enc.model_dump(mode="json"), "open_flags": enc.open_flags()}

    @app.get("/encounters/{encounter_id}/soap", response_class=PlainTextResponse)
    def get_soap(encounter_id: str) -> str:
        return render_soap(load(encounter_id))

    @app.get("/encounters/{encounter_id}/summary", response_class=PlainTextResponse)
    def get_summary(encounter_id: str) -> str:
        try:
            return render_owner_summary(load(encounter_id))
        except NotApproved as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    # ---------- review ----------

    @app.put("/encounters/{encounter_id}/clinical")
    def save_review(encounter_id: str, clinical: ClinicalContent) -> dict:
        """Save the vet's edits. Items the vet wrote or confirmed carry source 'vet'.
        Everything else is re-checked exactly like an AI extraction."""
        enc = load(encounter_id)
        if enc.status == EncounterStatus.approved:
            raise HTTPException(status_code=409, detail="record is approved and locked")
        if enc.status == EncounterStatus.extracting:
            raise HTTPException(status_code=409, detail="AI extraction still running")
        enc.clinical = verify(clinical, enc.transcript, allow_vet=True)
        enc.status = EncounterStatus.draft
        store.save(enc)
        return {**enc.model_dump(mode="json"), "open_flags": enc.open_flags()}

    @app.post("/encounters/{encounter_id}/approve")
    def approve(encounter_id: str, body: Approval) -> dict:
        enc = load(encounter_id)
        if enc.status == EncounterStatus.approved:
            raise HTTPException(status_code=409, detail="already approved")
        if enc.status != EncounterStatus.draft:
            raise HTTPException(status_code=409, detail="nothing to approve yet")
        flags = enc.open_flags()
        if flags:
            raise HTTPException(
                status_code=409, detail={"message": "resolve flagged items before approving", "open_flags": flags}
            )
        enc.status = EncounterStatus.approved
        enc.approved_by = body.vet_name.strip()
        enc.approved_at = datetime.now(timezone.utc)
        store.save(enc)
        return {**enc.model_dump(mode="json"), "open_flags": []}

    @app.delete("/encounters/{encounter_id}")
    def delete_encounter(encounter_id: str) -> dict:
        if not store.delete(encounter_id):
            raise HTTPException(status_code=404, detail="not found")
        return {"deleted": encounter_id}

    return app


app = create_app()
