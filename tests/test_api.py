from fastapi.testclient import TestClient

from vetscribe.app import create_app
from vetscribe.llm import FakeLLM
from vetscribe.store import EncounterStore


def make_client(llm=None, token="", stt=None):
    app = create_app(store=EncounterStore(":memory:"), llm=llm, webhook_token=token, stt=stt, use_env=False)
    return TestClient(app)


def test_webhook_creates_draft_and_soap(omi_payload, llm_reply):
    client = make_client(FakeLLM(llm_reply))
    r = client.post("/omi/conversation?uid=vet1", json=omi_payload)
    assert r.status_code == 200
    enc_id = r.json()["encounter_id"]
    enc = client.get(f"/encounters/{enc_id}").json()  # background task already ran in TestClient
    assert enc["status"] == "draft"
    assert enc["omi_uid"] == "vet1"
    soap = client.get(f"/encounters/{enc_id}/soap").text
    assert "Bruno" in soap


def test_repeat_delivery_updates_same_encounter(omi_payload, llm_reply):
    client = make_client(FakeLLM(llm_reply))
    first = client.post("/omi/conversation", json=omi_payload).json()["encounter_id"]
    second = client.post("/omi/conversation", json=omi_payload).json()["encounter_id"]
    assert first == second
    assert len(client.get("/encounters").json()) == 1


def test_without_llm_transcript_is_kept(omi_payload):
    client = make_client(llm=None)
    enc_id = client.post("/omi/conversation", json=omi_payload).json()["encounter_id"]
    enc = client.get(f"/encounters/{enc_id}").json()
    assert enc["status"] == "pending_extraction"
    assert len(enc["transcript"]) == 8


def test_bad_llm_reply_keeps_transcript_and_records_error(omi_payload):
    client = make_client(FakeLLM("not json"))
    enc_id = client.post("/omi/conversation", json=omi_payload).json()["encounter_id"]
    enc = client.get(f"/encounters/{enc_id}").json()
    assert enc["status"] == "pending_extraction"
    assert "did not match" in enc["extraction_error"]


def test_token_is_enforced(omi_payload):
    client = make_client(token="s3cret")
    assert client.post("/omi/conversation", json=omi_payload).status_code == 401
    assert client.post("/omi/conversation?token=s3cret", json=omi_payload).status_code == 200


def test_discarded_and_empty_are_skipped(omi_payload):
    client = make_client()
    assert client.post("/omi/conversation", json={**omi_payload, "discarded": True}).json() == {"skipped": "discarded"}
    assert client.post("/omi/conversation", json={**omi_payload, "transcript_segments": []}).json() == {
        "skipped": "empty transcript"
    }
