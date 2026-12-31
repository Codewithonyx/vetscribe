"""Encounter -> SOAP note (Markdown). Plain code, no LLM: the note can only say what the Encounter says."""

from __future__ import annotations

from typing import Iterable, List

from .encounter import Encounter, Fact, Measurement, Medication, ReviewStatus, local_time

REVIEW_MARK = " ⚠ *check*"


def _mark(item: Fact | Measurement | Medication) -> str:
    if item.review == ReviewStatus.needs_review:
        return f"{REVIEW_MARK} ({item.review_reason})" if item.review_reason else REVIEW_MARK
    return ""


def _facts(title: str, facts: Iterable[Fact]) -> List[str]:
    facts = list(facts)
    if not facts:
        return []
    return [f"**{title}**"] + [f"- {f.text}{_mark(f)}" for f in facts] + [""]


def _med_line(m: Medication) -> str:
    dose = f"{m.dose} {m.dose_unit or ''}".strip() if m.dose else "dose ?"
    parts = [m.name, dose, m.route or "route ?", m.frequency or "frequency ?", m.duration or "duration ?"]
    line = " | ".join(parts)
    if m.notes:
        line += f" ({m.notes})"
    return f"- {line}{_mark(m)}"


def render_soap(enc: Encounter) -> str:
    c = enc.clinical
    p = c.patient
    signalment = ", ".join(x for x in [p.name, p.species, p.breed, p.age, p.sex, p.neuter_status] if x)

    out: List[str] = ["# SOAP note", ""]
    if enc.status.value == "approved":
        when = f" on {local_time(enc.approved_at):%d %b %Y, %H:%M}" if enc.approved_at else ""
        out.append(f"Status: **APPROVED** by {enc.approved_by}{when}")
    else:
        out.append(f"Status: **{enc.status.value.upper()}** (AI draft, must be reviewed by the attending vet)")
    if enc.started_at:
        out.append(f"Date: {local_time(enc.started_at):%d %b %Y, %H:%M}")
    if signalment:
        out.append(f"Patient: {signalment}")
    if c.owner_name:
        out.append(f"Owner: {c.owner_name}")
    out.append("")

    out.append("## S: Subjective")
    out += _facts("Presenting complaint", c.presenting_complaint)
    out += _facts("History", c.history)

    out.append("## O: Objective")
    if c.vitals:
        out.append("**Vitals**")
        out += [f"- {v.name}: {v.value}{(' ' + v.unit) if v.unit else ''}{_mark(v)}" for v in c.vitals]
        out.append("")
    out += _facts("Examination", c.exam_findings)

    out.append("## A: Assessment")
    out += _facts("Assessment as stated by the vet", c.assessment) or ["- Not stated", ""]

    out.append("## P: Plan")
    out += _facts("Diagnostics", c.diagnostics_planned)
    if c.medications:
        out.append("**Medications** (drug | dose | route | frequency | duration)")
        out += [_med_line(m) for m in c.medications]
        out.append("")
    out += _facts("Instructions to owner", c.owner_instructions)
    out += _facts("Follow-up", c.follow_up)

    if c.missing_information:
        out.append("## Missing or unclear")
        out += [f"- {m}" for m in c.missing_information]
        out.append("")
    return "\n".join(out).rstrip() + "\n"
