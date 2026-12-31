"""Turn a pasted transcript into transcript lines.

Accepts lines like "Vet: ...", "Dr Shah: ...", "Owner: ...". A line without a
recognisable speaker label continues the previous speaker's turn.
"""

from __future__ import annotations

import re
from typing import List

from .encounter import TranscriptLine

# "Label: text" where the label is one to three words with no digits.
_LABEL = re.compile(r"^\s*([A-Za-z][A-Za-z.'_-]*(?: [A-Za-z][A-Za-z.'_-]*){0,2})\s*:\s*(.+)$")
_VET_WORDS = ("vet", "doctor", "dr")


def _normalise_speaker(label: str) -> str:
    low = label.strip().lower().rstrip(".")
    if low in _VET_WORDS or low.startswith(("dr ", "dr.", "doctor ")):
        return "VET"
    return label.strip()


def parse_pasted_transcript(text: str) -> List[TranscriptLine]:
    turns: list[list[str]] = []  # [speaker, text]
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        m = _LABEL.match(line)
        if m:
            turns.append([_normalise_speaker(m.group(1)), m.group(2).strip()])
        elif turns:
            turns[-1][1] += " " + line
        else:
            turns.append(["Speaker ?", line])
    return [
        TranscriptLine(segment_id=f"S{i}", speaker=speaker, text=body, start=0.0, end=0.0)
        for i, (speaker, body) in enumerate(turns, start=1)
    ]
