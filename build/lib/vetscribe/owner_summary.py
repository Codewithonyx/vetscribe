"""Approved Encounter -> pet-parent summary with a to-do list.

Plain code, no LLM, and only from an APPROVED encounter: this is the document
that leaves the clinic, so it may only contain what the vet signed off.
"""

from __future__ import annotations

from typing import List

from .encounter import Encounter, EncounterStatus, Medication, local_time

ROUTE_WORDS = {
    "po": "by mouth",
    "oral": "by mouth",
    "sc": "injection under the skin",
    "sq": "injection under the skin",
    "im": "injection into the muscle",
    "iv": "injection into the vein",
    "topical": "on the skin",
    "ocular": "in the eye",
    "otic": "in the ear",
}

FREQUENCY_WORDS = {
    "sid": "once a day",
    "od": "once a day",
    "bid": "twice a day",
    "bd": "twice a day",
    "tid": "three times a day",
    "qid": "four times a day",
    "q8h": "every 8 hours",
    "q12h": "every 12 hours",
    "q24h": "once a day",
    "prn": "only when needed",
}


class NotApproved(Exception):
    pass


def _plain(value: str | None, table: dict[str, str]) -> str | None:
    if not value:
        return None
    return table.get(value.strip().lower().rstrip("."), value)


def _med_sentence(m: Medication) -> str:
    parts = [m.name]
    if m.dose:
        parts.append(f"{m.dose} {m.dose_unit or ''}".strip())
    route = _plain(m.route, ROUTE_WORDS)
    if route:
        parts.append(route)
    freq = _plain(m.frequency, FREQUENCY_WORDS)
    if freq:
        parts.append(freq)
    if m.duration:
        # "for 5 days", but "single dose" stays as it is
        parts.append(f"for {m.duration}" if m.duration.strip()[:1].isdigit() else m.duration)
    line = ", ".join(parts)
    if m.notes:
        line += f". {m.notes}"
    return line


def _is_home_med(m: Medication) -> bool:
    route = (m.route or "").strip().lower()
    freq = (m.frequency or "").lower()
    return route not in ("iv", "im") and "in clinic" not in freq and "single dose" not in (m.duration or "").lower()


def render_owner_summary(enc: Encounter) -> str:
    if enc.status != EncounterStatus.approved:
        raise NotApproved("The pet-parent summary is only available after the vet approves the record.")
    c = enc.clinical
    pet = c.patient.name or "your pet"
    out: List[str] = [f"# Visit summary for {pet}", ""]
    if enc.started_at:
        out.append(f"Date of visit: {local_time(enc.started_at):%d %b %Y}")
    if enc.approved_by:
        out.append(f"Veterinarian: {enc.approved_by}")
    out.append("")

    if c.presenting_complaint:
        out.append("## Why you came in")
        out += [f"- {f.text}" for f in c.presenting_complaint]
        out.append("")
    if c.assessment:
        out.append("## What the doctor found")
        out += [f"- {f.text}" for f in c.assessment]
        out.append("")
    if c.diagnostics_planned:
        out.append("## Tests")
        out += [f"- {f.text}" for f in c.diagnostics_planned]
        out.append("")

    given = [m for m in c.medications if not _is_home_med(m)]
    home = [m for m in c.medications if _is_home_med(m)]
    if given:
        out.append("## Given at the clinic today")
        out += [f"- {_med_sentence(m)}" for m in given]
        out.append("")
    if home:
        out.append("## Medicines to give at home")
        out += [f"- {_med_sentence(m)}" for m in home]
        out.append("")
    if c.owner_instructions:
        out.append("## Care at home")
        out += [f"- {f.text}" for f in c.owner_instructions]
        out.append("")

    todos = [f"Give {_med_sentence(m)}" for m in home] + [f.text for f in c.owner_instructions] + [
        f.text for f in c.follow_up
    ]
    if todos:
        out.append("## Your to-do list")
        out += [f"- [ ] {t}" for t in todos]
        out.append("")

    out.append("Call the clinic straight away if your pet gets worse, stops eating or drinking, or you are worried.")
    return "\n".join(out).rstrip() + "\n"
