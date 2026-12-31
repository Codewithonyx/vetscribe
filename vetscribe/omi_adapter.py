"""Boundary with Omi: turn Omi's conversation webhook payload into our own types.

Omi posts the whole conversation to an app's "Memory Creation Webhook" when a
conversation finishes (see backend/utils/app_integrations.py ->
trigger_external_integrations in the Omi repo). We only read the fields we need
and ignore the rest, so changes elsewhere in Omi's payload don't break us.
"""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field

from .encounter import TranscriptLine


class OmiSegment(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: Optional[str] = None
    text: str = ""
    speaker: Optional[str] = "SPEAKER_00"
    is_user: bool = False
    start: float = 0.0
    end: float = 0.0


class OmiStructured(BaseModel):
    model_config = ConfigDict(extra="ignore")

    title: str = ""
    overview: str = ""


class OmiConversation(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    created_at: Optional[datetime] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    language: Optional[str] = None
    discarded: bool = False
    structured: OmiStructured = Field(default_factory=OmiStructured)
    transcript_segments: List[OmiSegment] = Field(default_factory=list)


def to_transcript(conv: OmiConversation) -> List[TranscriptLine]:
    """Stable segment ids (S1, S2, ...) so the LLM can cite evidence compactly."""
    lines: List[TranscriptLine] = []
    for i, seg in enumerate(conv.transcript_segments, start=1):
        text = seg.text.strip()
        if not text:
            continue
        speaker = "VET (device wearer)" if seg.is_user else (seg.speaker or "SPEAKER")
        lines.append(
            TranscriptLine(segment_id=f"S{i}", speaker=speaker, text=text, start=seg.start, end=seg.end)
        )
    return lines


def render_transcript(lines: List[TranscriptLine]) -> str:
    return "\n".join(f"[{l.segment_id}] {l.speaker}: {l.text}" for l in lines)
