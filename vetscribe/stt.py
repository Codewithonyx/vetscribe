"""Speech to text for recordings uploaded directly (the path that doesn't go through Omi).

Uses the OpenAI-compatible /audio/transcriptions endpoint, which Groq and OpenAI
both serve with Whisper models. Whisper does not separate speakers, so every line
is labelled "Speaker ?" and the extraction prompt is told so.
"""

from __future__ import annotations

import os
from typing import List, Optional, Protocol

import httpx

from .encounter import TranscriptLine

UNKNOWN_SPEAKER = "Speaker ?"


class STT(Protocol):
    name: str

    def transcribe(self, filename: str, data: bytes, language: Optional[str] = None) -> List[TranscriptLine]: ...


def lines_from_segments(segments: list[dict], full_text: str = "") -> List[TranscriptLine]:
    lines: List[TranscriptLine] = []
    for seg in segments:
        text = (seg.get("text") or "").strip()
        if not text:
            continue
        n = len(lines) + 1
        lines.append(
            TranscriptLine(
                segment_id=f"S{n}",
                speaker=UNKNOWN_SPEAKER,
                text=text,
                start=float(seg.get("start") or 0.0),
                end=float(seg.get("end") or 0.0),
            )
        )
    if not lines and full_text.strip():
        lines.append(TranscriptLine(segment_id="S1", speaker=UNKNOWN_SPEAKER, text=full_text.strip(), start=0, end=0))
    return lines


class WhisperAPI:
    def __init__(self, api_key: str, model: str, base_url: str, timeout: float = 300.0):
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.name = f"{model} @ {self.base_url}"

    def transcribe(self, filename: str, data: bytes, language: Optional[str] = None) -> List[TranscriptLine]:
        form = {"model": self.model, "response_format": "verbose_json", "temperature": "0"}
        if language:
            form["language"] = language
        resp = httpx.post(
            f"{self.base_url}/audio/transcriptions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            data=form,
            files={"file": (filename, data)},
            timeout=self.timeout,
        )
        resp.raise_for_status()
        body = resp.json()
        return lines_from_segments(body.get("segments") or [], body.get("text", ""))


class FakeSTT:
    name = "fake"

    def __init__(self, segments: list[dict]):
        self.segments = segments

    def transcribe(self, filename: str, data: bytes, language: Optional[str] = None) -> List[TranscriptLine]:
        return lines_from_segments(self.segments)


def stt_from_env() -> Optional[STT]:
    key = os.getenv("STT_API_KEY")
    model = os.getenv("STT_MODEL")
    base = os.getenv("STT_BASE_URL")
    if not key or not model or not base:
        return None
    return WhisperAPI(api_key=key, model=model, base_url=base)
