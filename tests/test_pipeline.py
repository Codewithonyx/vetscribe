import json

from vetscribe.encounter import ClinicalContent, Encounter, EncounterStatus, Measurement, ReviewStatus, Source
from vetscribe.extract import ExtractionError, extract_clinical
from vetscribe.llm import FakeLLM
from vetscribe.omi_adapter import OmiConversation, to_transcript
from vetscribe.soap import render_soap
from vetscribe.verify import verify

import pytest


def test_omi_payload_becomes_transcript_with_stable_ids(omi_payload):
    conv = OmiConversation.model_validate({**omi_payload, "unknown_future_field": 1})
    lines = to_transcript(conv)
    assert [l.segment_id for l in lines][:3] == ["S1", "S2", "S3"]
    assert lines[0].speaker == "VET (device wearer)"
    assert lines[1].speaker == "SPEAKER_01"


def test_blank_segments_are_skipped(omi_payload):
    omi_payload["transcript_segments"].insert(0, {"text": "   ", "is_user": False})
    lines = to_transcript(OmiConversation.model_validate(omi_payload))
    assert lines[0].text.startswith("Hello")


def test_extraction_parses_and_verifies(omi_payload, llm_reply):
    transcript = to_transcript(OmiConversation.model_validate(omi_payload))
    clinical = extract_clinical(FakeLLM("```json\n" + llm_reply + "\n```"), transcript)
    assert clinical.patient.name == "Bruno"
    panto = next(m for m in clinical.medications if m.name == "Pantoprazole")
    assert panto.missing_fields == ["duration"]
    assert panto.review == ReviewStatus.needs_review
    assert "Pantoprazole: duration not stated" in clinical.missing_information
    ondan = next(m for m in clinical.medications if m.name == "Ondansetron")
    assert ondan.missing_fields == []
    # 0.5 mg/kg was stated but no body weight was: the real amount given can't be checked.
    assert ondan.review == ReviewStatus.needs_review
    assert ondan.review_reason == "per-kg dose but no body weight recorded"


def test_invalid_llm_reply_raises(omi_payload):
    transcript = to_transcript(OmiConversation.model_validate(omi_payload))
    with pytest.raises(ExtractionError):
        extract_clinical(FakeLLM("I think the dog has gastritis."), transcript)


def test_verify_flags_missing_or_fake_evidence_and_wrong_sources(omi_payload):
    transcript = to_transcript(OmiConversation.model_validate(omi_payload))
    clinical = ClinicalContent.model_validate(
        {
            "history": [
                {"text": "no evidence"},
                {"text": "made-up segment", "evidence": {"segment_ids": ["S99"]}},
                {"text": "fine", "evidence": {"segment_ids": ["S4"]}},
            ],
            "assessment": [
                {"text": "from a book", "source": "reference", "evidence": {"segment_ids": ["S6"]}},
                {"text": "pretends to be the vet", "source": "vet", "evidence": {"segment_ids": ["S6"]}},
            ],
        }
    )
    verify(clinical, transcript)
    no_ev, fake, fine = clinical.history
    assert no_ev.review == ReviewStatus.needs_review and "no transcript evidence" in no_ev.review_reason
    assert fake.review == ReviewStatus.needs_review and "S99" in fake.review_reason
    assert fine.review == ReviewStatus.ok
    ref, pretend = clinical.assessment
    assert ref.review == ReviewStatus.needs_review
    assert pretend.review == ReviewStatus.needs_review and pretend.source == Source.consultation


def test_per_kg_flag_clears_once_weight_is_recorded(omi_payload, llm_reply):
    transcript = to_transcript(OmiConversation.model_validate(omi_payload))
    clinical = ClinicalContent.model_validate_json(llm_reply)
    clinical.vitals.append(Measurement(name="weight", value="28", unit="kg", source=Source.vet))
    verify(clinical, transcript, allow_vet=True)
    ondan = next(m for m in clinical.medications if m.name == "Ondansetron")
    assert ondan.review == ReviewStatus.ok


def test_soap_render_marks_gaps(omi_payload, llm_reply):
    transcript = to_transcript(OmiConversation.model_validate(omi_payload))
    enc = Encounter(
        id="e1",
        omi_conversation_id="conv_demo_001",
        transcript=transcript,
        clinical=extract_clinical(FakeLLM(llm_reply), transcript),
        status=EncounterStatus.draft,
    )
    note = render_soap(enc)
    assert "## S: Subjective" in note and "## P: Plan" in note
    assert "Pantoprazole | 20 mg | PO | once daily | duration ?" in note
    assert "Body weight not recorded" in note
    assert "AI draft" in note
