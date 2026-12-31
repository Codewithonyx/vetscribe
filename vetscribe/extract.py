"""Transcript -> ClinicalContent, using an LLM, then deterministic verification."""

from __future__ import annotations

import json
from typing import List

from .encounter import ClinicalContent, TranscriptLine
from .llm import LLM
from .omi_adapter import render_transcript
from .verify import verify

SYSTEM_PROMPT = """You are a clinical scribe for a veterinary consultation.
You extract facts. You do not diagnose, recommend, or fill gaps.

Rules:
- Only record what was actually said in the transcript. If something was not said, leave it out
  and, if a complete veterinary record would need it, add a short note to "missing_information".
- Every fact, measurement and medication must cite the transcript lines that support it in
  evidence.segment_ids (for example ["S3", "S4"]) and may include a short quote.
- Set "source" to "consultation" for everything. Never use "reference" or "vet".
- Medications: copy name, dose, unit, route, frequency and duration exactly as stated.
  If any of these was not stated, leave it null. Never calculate or suggest a dose.
- The conversation may be in English, Hindi, Marathi, Hinglish or a mix. Write the extracted
  text in clear clinical English, but keep drug names and numbers exactly as spoken.
- Speakers: "VET (device wearer)" or "VET" is the veterinarian; others are usually the pet parent.
  If speakers are "Speaker ?" (unknown), work out who is talking from what is said, and only
  record as the vet's assessment or plan what clearly comes from the vet.
- Reply with ONE JSON object matching the schema. No prose, no markdown fences.
"""


def build_user_prompt(transcript: List[TranscriptLine]) -> str:
    schema = json.dumps(ClinicalContent.model_json_schema(), separators=(",", ":"))
    return f"JSON schema to follow:\n{schema}\n\nTranscript:\n{render_transcript(transcript)}"


def _strip_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        if text.rstrip().endswith("```"):
            text = text.rstrip()[:-3]
    return text.strip()


class ExtractionError(Exception):
    pass


def extract_clinical(llm: LLM, transcript: List[TranscriptLine]) -> ClinicalContent:
    if not transcript:
        raise ExtractionError("empty transcript")
    raw = llm.complete_json(SYSTEM_PROMPT, build_user_prompt(transcript))
    try:
        clinical = ClinicalContent.model_validate_json(_strip_fences(raw))
    except ValueError as exc:  # pydantic ValidationError and JSON errors are ValueErrors
        raise ExtractionError(f"LLM reply did not match the Encounter schema: {exc}") from exc
    return verify(clinical, transcript)
