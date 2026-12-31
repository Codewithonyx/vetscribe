import json
import os
from pathlib import Path

import pytest

# Importing vetscribe.app builds a default app; keep its database in memory during tests.
os.environ.setdefault("VETSCRIBE_DB", ":memory:")

DEMO = Path(__file__).resolve().parents[1] / "vetscribe" / "demo"


@pytest.fixture
def omi_payload() -> dict:
    return json.loads((DEMO / "consultation.json").read_text(encoding="utf-8"))


@pytest.fixture
def llm_reply() -> str:
    return (DEMO / "ai_reply.json").read_text(encoding="utf-8")
