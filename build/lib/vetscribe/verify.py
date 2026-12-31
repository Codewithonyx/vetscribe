"""Deterministic safety checks run on every AI extraction, before a vet sees it.

The LLM is not trusted to police itself. These checks are plain code:

1. A fact marked as coming from the consultation must cite transcript segments
   that actually exist. No valid evidence -> flagged for review.
2. Nothing may claim to come from a reference source until the RAG layer exists
   and supplies the citation itself. Such facts are flagged.
3. The AI may never claim a fact was entered by the vet. (When the vet saves
   edits, items they wrote or confirmed carry source "vet" and need no citation.)
4. Medications with unstated dose / route / frequency / duration are flagged and
   the gaps are listed. We never fill them in.
5. A per-kg dose (e.g. mg/kg) with no body weight in the vitals is flagged: the
   actual amount given can't be checked without the weight.
"""

from __future__ import annotations

from typing import Iterable, Set

from .encounter import ClinicalContent, Fact, Measurement, Medication, ReviewStatus, Source, TranscriptLine


def _flag(item: Fact | Measurement | Medication, reason: str) -> None:
    item.review = ReviewStatus.needs_review
    item.review_reason = reason if not item.review_reason else f"{item.review_reason}; {reason}"


def _check_item(item: Fact | Measurement | Medication, valid_ids: Set[str], allow_vet: bool) -> None:
    # Flags are always recomputed from scratch, never trusted from the input.
    item.review = ReviewStatus.ok
    item.review_reason = None
    if item.source == Source.vet:
        if allow_vet:
            return  # entered or confirmed by the vet during review: the vet is the evidence
        _flag(item, "AI output cannot be attributed to the vet")
        item.source = Source.consultation
    if item.source == Source.reference:
        _flag(item, "reference claims need a retrieved citation (RAG not enabled yet)")
        return
    cited = set(item.evidence.segment_ids) if item.evidence else set()
    if not cited:
        _flag(item, "no transcript evidence cited")
    elif not cited <= valid_ids:
        bad = sorted(cited - valid_ids)
        _flag(item, f"cites unknown transcript segments {bad}")


def verify(
    clinical: ClinicalContent, transcript: Iterable[TranscriptLine], *, allow_vet: bool = False
) -> ClinicalContent:
    """allow_vet=False for AI extraction; True when saving the vet's own edits."""
    valid_ids = {line.segment_id for line in transcript}
    groups = [
        clinical.presenting_complaint,
        clinical.history,
        clinical.exam_findings,
        clinical.vitals,
        clinical.assessment,
        clinical.diagnostics_planned,
        clinical.medications,
        clinical.owner_instructions,
        clinical.follow_up,
    ]
    for group in groups:
        for item in group:
            _check_item(item, valid_ids, allow_vet)

    # Medication gap notes are generated here, so recompute them: drop any old ones
    # (a gap the vet has since filled must disappear), then add the current ones.
    med_names = {m.name for m in clinical.medications}
    clinical.missing_information = [
        note
        for note in clinical.missing_information
        if not (note.endswith(" not stated") and note.split(":", 1)[0] in med_names)
    ]
    has_weight = any("weight" in v.name.lower() and v.value.strip() for v in clinical.vitals)
    for med in clinical.medications:
        if med.dose_unit and "/kg" in med.dose_unit.replace(" ", "").lower() and not has_weight:
            _flag(med, "per-kg dose but no body weight recorded")
        if med.missing_fields:
            _flag(med, "not stated: " + ", ".join(med.missing_fields))
            note = f"{med.name}: " + ", ".join(med.missing_fields) + " not stated"
            if note not in clinical.missing_information:
                clinical.missing_information.append(note)
    return clinical
