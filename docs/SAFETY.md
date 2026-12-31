# Clinical safety

VetScribe drafts medical records. A wrong dose or an invented finding in a record can harm an animal, so safety is designed in rather than added later.

## Rules

1. **The LLM does not create clinical knowledge.** It extracts what was said and organises it. Protocols, drug choices and doses come from the vet, or (later) from retrieved, citable references.
2. **Every fact has provenance.**
   - `consultation`: said during the recorded consultation, with the transcript lines cited
   - `reference`: retrieved from a trusted handbook or clinic-approved protocol, with the citation (not enabled until the RAG layer exists)
   - `vet`: entered or corrected by the vet during review
3. **Missing means missing.** If a dose, route, frequency, duration or a normally expected record item was not stated, it is shown as missing. It is never filled with a "typical" value.
4. **No silent dose maths.** A per-kg dose with no body weight recorded is flagged. Converting mg/kg to an absolute amount is a planned feature: deterministic code only, shown to the vet to confirm.
5. **The vet approves.** Everything is a draft until reviewed. Approved encounters cannot be overwritten by a later webhook.

## How the rules are enforced today

| Rule | Enforced by | Test |
|---|---|---|
| Facts must cite real transcript lines | `verify.py` flags no evidence or unknown segment ids | `test_verify_flags_missing_or_fake_evidence_and_wrong_sources` |
| No `reference` facts without RAG | `verify.py` flags them | same |
| AI cannot claim to be the vet | `verify.py` flags and resets source | same |
| Missing prescription fields are surfaced | `Medication.missing_fields` + `verify.py` | `test_extraction_parses_and_verifies` |
| SOAP says only what the Encounter says | `soap.py` is plain code, no LLM | `test_soap_render_marks_gaps` |
| Bad LLM output never becomes a record | schema validation; transcript kept, error stored | `test_bad_llm_reply_keeps_transcript_and_records_error` |
| Per-kg dose needs a body weight | `verify.py` flags mg/kg doses when no weight is in the vitals | `test_per_kg_flag_clears_once_weight_is_recorded` |
| Flags can't be cleared by the browser | flags are recomputed on every save; only vet-entered or vet-confirmed items skip the evidence check | `test_vet_source_items_need_no_evidence_but_meds_still_need_fields` |
| No approval while anything is flagged | `/approve` refuses with the list of open flags | `test_review_then_approve_then_summary` |
| Owner documents only from approved records | `/summary` returns 409 before approval | same |
| Approved records stay put | edits and webhooks can't change an approved record | same |

## Known open issues

- **Consent and privacy.** Pet parents should know the consultation is recorded. Audio and transcripts currently pass through Omi's cloud and the LLM provider. Their data handling terms must be checked before real clinic use. Self-hosting is a later phase.
- **Transcription errors in drug names and numbers** ("fifteen" vs "fifty") are the highest-risk failure. Plan: highlight numbers and drug names in the review screen next to the cited audio.
- **Reference licensing.** Veterinary books may not allow their text to be indexed. Start RAG with clinic-written protocols and openly licensed sources.
