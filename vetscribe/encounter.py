"""The canonical Encounter: structured, reusable clinical data for one consultation.

Every downstream output (SOAP note, pet-parent summary, referral letter, clinic
export) is generated FROM an Encounter, never straight from raw audio or a loose
transcript. That keeps one source of truth that a vet can check and correct.

Safety rule baked into the shape: every clinical fact says WHERE it came from
(`source`) and, when it came from the consultation, WHICH transcript segments
support it (`evidence`). Anything we could not find goes in
`missing_information` instead of being guessed.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from enum import Enum
from typing import List, Literal, Optional

from pydantic import BaseModel, Field


def local_time(dt: Optional[datetime]) -> Optional[datetime]:
    """Convert a stored UTC time to the clinic's time zone (VETSCRIBE_TZ, default Asia/Kolkata)."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(ZoneInfo(os.getenv("VETSCRIBE_TZ", "Asia/Kolkata")))


class Source(str, Enum):
    consultation = "consultation"  # said in the recorded consultation
    reference = "reference"  # retrieved from a trusted handbook / clinic protocol (RAG, later)
    vet = "vet"  # added or corrected by the veterinarian during review


class ReviewStatus(str, Enum):
    ok = "ok"
    needs_review = "needs_review"


class Evidence(BaseModel):
    segment_ids: List[str] = Field(default_factory=list, description="Transcript segment ids that support this fact")
    quote: Optional[str] = Field(default=None, description="Short supporting quote from the transcript")


class Fact(BaseModel):
    text: str
    source: Source = Source.consultation
    evidence: Optional[Evidence] = None
    review: ReviewStatus = ReviewStatus.ok
    review_reason: Optional[str] = None


class Measurement(BaseModel):
    name: str  # e.g. "temperature", "heart_rate", "weight"
    value: str  # kept as text: "39.4", "120", "pink and moist"
    unit: Optional[str] = None
    source: Source = Source.consultation
    evidence: Optional[Evidence] = None
    review: ReviewStatus = ReviewStatus.ok
    review_reason: Optional[str] = None


MEDICATION_REQUIRED_FIELDS = ("dose", "dose_unit", "route", "frequency", "duration")


class Medication(BaseModel):
    name: str
    dose: Optional[str] = None
    dose_unit: Optional[str] = None  # "mg/kg", "mg", "ml", "tablet"
    route: Optional[str] = None  # "PO", "SC", "IV", "topical"
    frequency: Optional[str] = None  # "BID", "q8h", "once daily"
    duration: Optional[str] = None  # "5 days"
    notes: Optional[str] = None
    source: Source = Source.consultation
    evidence: Optional[Evidence] = None
    review: ReviewStatus = ReviewStatus.ok
    review_reason: Optional[str] = None

    @property
    def missing_fields(self) -> List[str]:
        """Prescription fields nobody stated. Never auto-filled."""
        return [f for f in MEDICATION_REQUIRED_FIELDS if not getattr(self, f)]


class Patient(BaseModel):
    name: Optional[str] = None
    species: Optional[str] = None
    breed: Optional[str] = None
    age: Optional[str] = None
    sex: Optional[str] = None
    neuter_status: Optional[str] = None


class EncounterStatus(str, Enum):
    pending_extraction = "pending_extraction"  # transcript stored, no clinical extraction (no LLM, or it failed)
    extracting = "extracting"  # AI extraction running
    draft = "draft"  # extracted by AI, not yet reviewed by a vet
    approved = "approved"  # vet reviewed and signed off


class TranscriptLine(BaseModel):
    segment_id: str
    speaker: str
    text: str
    start: float
    end: float


class ClinicalContent(BaseModel):
    """The part of an Encounter the LLM is allowed to fill in."""

    patient: Patient = Field(default_factory=Patient)
    owner_name: Optional[str] = None
    presenting_complaint: List[Fact] = Field(default_factory=list)
    history: List[Fact] = Field(default_factory=list)
    exam_findings: List[Fact] = Field(default_factory=list)
    vitals: List[Measurement] = Field(default_factory=list)
    assessment: List[Fact] = Field(default_factory=list)
    diagnostics_planned: List[Fact] = Field(default_factory=list)
    medications: List[Medication] = Field(default_factory=list)
    owner_instructions: List[Fact] = Field(default_factory=list)
    follow_up: List[Fact] = Field(default_factory=list)
    missing_information: List[str] = Field(
        default_factory=list, description="Things a complete record needs that were not stated"
    )


class Encounter(BaseModel):
    id: str
    # Omi's conversation id for Omi intake; a generated "paste-..."/"audio-..." id otherwise.
    omi_conversation_id: str
    intake: Literal["omi", "paste", "audio", "demo"] = "omi"
    title: Optional[str] = None
    omi_uid: Optional[str] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    language: Optional[str] = None
    received_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    status: EncounterStatus = EncounterStatus.pending_extraction
    transcript: List[TranscriptLine] = Field(default_factory=list)
    clinical: ClinicalContent = Field(default_factory=ClinicalContent)
    extraction_error: Optional[str] = None
    extracted_by: Optional[str] = None  # which model produced the draft
    approved_at: Optional[datetime] = None
    approved_by: Optional[str] = None
    schema_version: Literal[1] = 1

    def open_flags(self) -> List[str]:
        """Human-readable list of items still marked needs_review."""
        c = self.clinical
        out: List[str] = []
        groups = {
            "Presenting complaint": c.presenting_complaint,
            "History": c.history,
            "Examination": c.exam_findings,
            "Vitals": c.vitals,
            "Assessment": c.assessment,
            "Diagnostics": c.diagnostics_planned,
            "Medications": c.medications,
            "Instructions": c.owner_instructions,
            "Follow-up": c.follow_up,
        }
        for label, items in groups.items():
            for item in items:
                if item.review == ReviewStatus.needs_review:
                    name = getattr(item, "text", None) or getattr(item, "name", "")
                    out.append(f"{label}: {name} ({item.review_reason or 'check'})")
        return out
