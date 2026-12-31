"""Intake paths (paste, audio, demo) and the vet review -> approve -> summary flow."""

from fastapi.testclient import TestClient

from vetscribe.app import create_app
from vetscribe.intake import parse_pasted_transcript
from vetscribe.llm import FakeLLM
from vetscribe.store import EncounterStore
from vetscribe.stt import FakeSTT


def client(llm=None, stt=None):
    return TestClient(create_app(store=EncounterStore(":memory:"), llm=llm, stt=stt, use_env=False))


def demo_encounter(c):
    enc_id = c.post("/demo").json()["encounter_id"]
    return enc_id, c.get(f"/encounters/{enc_id}").json()


def test_parse_pasted_transcript():
    lines = parse_pasted_transcript("Vet: Hello\nOwner: He is vomiting since\nyesterday.\n\nDr Shah: Temp 39.4")
    assert [(l.segment_id, l.speaker) for l in lines] == [("S1", "VET"), ("S2", "Owner"), ("S3", "VET")]
    assert lines[1].text == "He is vomiting since yesterday."


def test_demo_runs_without_any_keys():
    c = client()
    assert c.get("/health").json()["llm"] is None
    _, enc = demo_encounter(c)
    assert enc["status"] == "draft"
    assert enc["intake"] == "demo"
    assert any("Pantoprazole" in f for f in enc["open_flags"])


def test_paste_uses_configured_llm(llm_reply):
    llm = FakeLLM(llm_reply)
    c = client(llm=llm)
    r = c.post("/encounters/transcript", json={"text": "Vet: What happened?\nOwner: Ulti ho rahi hai", "title": "t"})
    enc = c.get(f"/encounters/{r.json()['encounter_id']}").json()
    assert enc["intake"] == "paste"
    assert "[S2] Owner: Ulti ho rahi hai" in llm.calls[0][1]
    # The canned reply cites S3..S8, which this 2-line transcript doesn't have, so those facts get flagged.
    assert enc["status"] == "draft" and len(enc["open_flags"]) > 1


def test_paste_without_llm_keeps_transcript():
    c = client()
    r = c.post("/encounters/transcript", json={"text": "Vet: hi"})
    assert r.json()["status"] == "pending_extraction"


def test_audio_needs_stt_and_uses_it(llm_reply):
    assert client().post("/encounters/audio", files={"file": ("a.mp3", b"x")}).status_code == 503
    stt = FakeSTT([{"text": "Doctor he is vomiting", "start": 0, "end": 2}, {"text": " ", "start": 2, "end": 3}])
    c = client(llm=FakeLLM(llm_reply), stt=stt)
    r = c.post("/encounters/audio", files={"file": ("consult.mp3", b"fake-audio")}, data={"language": "hi"})
    assert r.status_code == 200
    enc = c.get(f"/encounters/{r.json()['encounter_id']}").json()
    assert enc["intake"] == "audio" and len(enc["transcript"]) == 1
    assert enc["transcript"][0]["speaker"] == "Speaker ?"


def test_review_then_approve_then_summary():
    c = client()
    enc_id, enc = demo_encounter(c)

    # Can't approve or summarise while items are flagged.
    r = c.post(f"/encounters/{enc_id}/approve", json={"vet_name": "Dr Shah"})
    assert r.status_code == 409 and r.json()["detail"]["open_flags"]
    assert c.get(f"/encounters/{enc_id}/summary").status_code == 409

    clinical = enc["clinical"]
    panto = next(m for m in clinical["medications"] if m["name"] == "Pantoprazole")
    panto["duration"] = "5 days"
    panto["source"] = "vet"  # the vet filled the gap
    clinical["vitals"].append({"name": "weight", "value": "28", "unit": "kg", "source": "vet"})  # needed for mg/kg
    clinical["history"].append({"text": "AI-looking fact with no evidence", "source": "consultation"})
    saved = c.put(f"/encounters/{enc_id}/clinical", json=clinical).json()
    assert saved["open_flags"] == ["History: AI-looking fact with no evidence (no transcript evidence cited)"]

    clinical["history"].pop()
    saved = c.put(f"/encounters/{enc_id}/clinical", json=clinical).json()
    assert saved["open_flags"] == []

    approved = c.post(f"/encounters/{enc_id}/approve", json={"vet_name": "Dr Shah"}).json()
    assert approved["status"] == "approved" and approved["approved_by"] == "Dr Shah"
    soap = c.get(f"/encounters/{enc_id}/soap").text
    assert "**APPROVED** by Dr Shah" in soap
    assert "Pantoprazole: duration not stated" not in soap  # gap note cleared once the vet filled it
    assert "Body weight not recorded" in soap

    summary = c.get(f"/encounters/{enc_id}/summary").text
    assert "# Visit summary for Bruno" in summary
    assert "Pantoprazole, 20 mg, by mouth, once daily, for 5 days" in summary
    assert "Ondansetron, 0.5 mg/kg, injection into the vein, once, in clinic, single dose" in summary
    assert "## Given at the clinic today" in summary and "Ondansetron" in summary
    assert "- [ ] Recheck tomorrow" in summary

    # Approved records are locked.
    assert c.put(f"/encounters/{enc_id}/clinical", json=clinical).status_code == 409


def test_vet_source_items_need_no_evidence_but_meds_still_need_fields():
    c = client()
    enc_id, enc = demo_encounter(c)
    clinical = enc["clinical"]
    clinical["medications"].append({"name": "Metronidazole", "dose": "15", "dose_unit": "mg/kg", "source": "vet"})
    clinical["exam_findings"].append({"text": "Mild dehydration", "source": "vet"})
    flags = c.put(f"/encounters/{enc_id}/clinical", json=clinical).json()["open_flags"]
    assert not any("dehydration" in f for f in flags)
    assert any("Metronidazole" in f and "route, frequency, duration" in f for f in flags)


def test_delete():
    c = client()
    enc_id, _ = demo_encounter(c)
    assert c.delete(f"/encounters/{enc_id}").status_code == 200
    assert c.get(f"/encounters/{enc_id}").status_code == 404
