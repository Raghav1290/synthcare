"""
llm_routes.py — LLM-powered endpoints.

GET  /patients/<id>/summary  — plain-language clinical summary via Ollama
POST /query                  — NL question → structured filter → NL answer

Prompt design choices (interview-ready):
- Low temperature (0.2) for the filter-extraction call: we want the most
  deterministic JSON output possible, not creative variation.
- Higher temperature (0.4) for the summary and answer calls: natural prose
  benefits from some variation.
- System prompts set the role and hard constraints before the user prompt,
  keeping the instruction/content boundary clear — consistent with
  OpenAI/Anthropic best practices and easy to audit.
- We parse the filter JSON in Python (not via eval), then re-summarise results
  with a second LLM call — so the LLM *never* picks which patients match.
  That's done deterministically by query_engine.py.
"""

import requests as _requests
from flask import Blueprint, current_app, jsonify, request

from app.fhir_client import get_fhir_client
from app.llm import extract_json, generate
from app.normalizer import (
    normalize_condition,
    normalize_encounter,
    normalize_medication_request,
    normalize_observation,
    normalize_patient,
)
from app.query_engine import apply_filters

llm_bp = Blueprint("llm", __name__)


# ── Prompts ───────────────────────────────────────────────────────────────────

SUMMARY_SYSTEM = """\
You are a clinical informatics assistant that generates plain-language patient \
summaries for healthcare professionals reviewing electronic health records.

HARD CONSTRAINTS — follow these without exception:
1. SUMMARISATION ONLY. Do not suggest diagnoses, recommend treatments, or make \
   clinical judgements.
2. Always begin your response with the exact disclaimer line:
   ⚠ SYNTHETIC DATA — This summary is generated from Synthea-simulated data. \
No real patient information is used. Not for clinical use.
3. Keep the summary factual: demographics, listed conditions, listed medications, \
   recent encounters, and notable observation values only.
4. Write in plain English suitable for a non-specialist reader.
5. Maximum 400 words.
"""

SUMMARY_PROMPT_TEMPLATE = """\
Generate a plain-language clinical summary for the following patient.

Demographics: {name}, DOB {dob}, Gender {gender}
Address: {address}

Conditions:
{conditions}

Medications:
{medications}

Recent encounters:
{encounters}

Recent observations:
{observations}
"""

FILTER_SYSTEM = (
    "You are a clinical data query translator. Convert a natural-language clinical "
    "question into a JSON filter specification. Respond with ONLY valid JSON - no "
    "prose, no markdown, no explanation.\n\n"
    "Available filter types:\n\n"
    "1. resource_match - match a string field in a resource list:\n"
    '   {"type":"resource_match","resource":"conditions|medications|encounters|observations",'
    '"field":"display|status","operator":"contains|equals|starts_with","value":"<string>"}\n\n'
    "2. resource_count - compare count of items in a list:\n"
    '   {"type":"resource_count","resource":"conditions|medications|encounters|observations",'
    '"operator":"gt|lt|gte|lte|eq","value":<number>}\n\n'
    "3. observation_value - filter on a numeric observation value:\n"
    '   {"type":"observation_value","observation_display":"<substring>",'
    '"operator":"gt|lt|gte|lte|eq","value":<number>}\n\n'
    "4. demographic - match a top-level patient field:\n"
    '   {"type":"demographic","field":"gender","operator":"equals","value":"male|female"}\n\n'
    'Wrap in: {"filters":[...],"logic":"AND|OR"}\n\n'
    "Examples:\n"
    '  "patients with diabetes" ->\n'
    '    {"filters":[{"type":"resource_match","resource":"conditions",'
    '"field":"display","operator":"contains","value":"diabetes"}],"logic":"AND"}\n'
    '  "more than 2 medications" ->\n'
    '    {"filters":[{"type":"resource_count","resource":"medications",'
    '"operator":"gt","value":2}],"logic":"AND"}\n'
    '  "HbA1c above 7.5" ->\n'
    '    {"filters":[{"type":"observation_value","observation_display":"hemoglobin a1c",'
    '"operator":"gt","value":7.5}],"logic":"AND"}'
)

FILTER_PROMPT_TEMPLATE = """\
Convert this question to a JSON filter spec:
"{question}"
"""

ANSWER_SYSTEM = """\
You are a clinical informatics assistant summarising search results from a \
synthetic patient dataset. Be concise and factual. Do not make clinical \
recommendations or diagnostic suggestions. Always note this is synthetic data.
"""

ANSWER_PROMPT_TEMPLATE = """\
A clinician asked: "{question}"

{match_summary}

Provide a brief (2-3 sentence) plain-language answer to the question based \
solely on the data above. Mention the number of matching patients and the most \
relevant details. End with: "(Synthetic data — Synthea demo only.)"
"""


# ── Helper: fetch full normalised record ──────────────────────────────────────


def _get_normalised_record(patient_id: str) -> dict:
    client = get_fhir_client()
    patient_resource = client.get("Patient", patient_id)
    record = normalize_patient(patient_resource)

    def fetch(rtype, normaliser, params=None):
        p = {"patient": patient_id, "_count": 200, **(params or {})}
        try:
            bundle = client.search(rtype, p)
            return [normaliser(e["resource"]) for e in bundle.get("entry", [])]
        except Exception:
            return []

    record["conditions"] = fetch("Condition", normalize_condition)
    record["medications"] = fetch("MedicationRequest", normalize_medication_request)
    record["encounters"] = fetch("Encounter", normalize_encounter, {"_sort": "-date"})
    record["observations"] = fetch("Observation", normalize_observation, {"_sort": "-date"})
    return record


def _compact_patient_summary(record: dict) -> str:
    """Compact text representation of a patient for the filter-context prompt."""
    obs_parts = [
        "{} {} {}".format(o["display"], o["value"], o.get("unit") or "")
        for o in record["observations"]
        if isinstance(o.get("value"), (int, float))
    ]
    lines = [
        "Patient: {} | DOB: {} | Gender: {}".format(
            record["name"], record["dob"], record["gender"]
        ),
        "  Conditions: {}".format(
            ", ".join(c["display"] for c in record["conditions"] if c.get("display")) or "none"
        ),
        "  Medications ({}): {}".format(
            len(record["medications"]),
            ", ".join(m["display"] for m in record["medications"] if m.get("display")) or "none",
        ),
        "  Observations: {}".format(", ".join(obs_parts)[:200]),
    ]
    return "\n".join(lines)


# ── Endpoints ─────────────────────────────────────────────────────────────────


@llm_bp.get("/patients/<patient_id>/summary")
def patient_summary(patient_id: str):
    """
    Fetch the patient's full FHIR resource set, normalise it, then ask
    Ollama to write a plain-language clinical summary.
    """
    try:
        record = _get_normalised_record(patient_id)
    except _requests.HTTPError as exc:
        status = exc.response.status_code
        if status == 404:
            return jsonify({"error": f"Patient {patient_id} not found"}), 404
        return jsonify({"error": f"FHIR error {status}"}), 502
    except _requests.RequestException as exc:
        return jsonify({"error": f"FHIR server unreachable: {exc}"}), 503

    conditions_text = (
        "\n".join(
            "- {} ({}){}".format(
                c.get("display", "Unknown"),
                c.get("status", "?"),
                " onset {}".format(c["onset"]) if c.get("onset") else "",
            )
            for c in record["conditions"]
        )
        or "None recorded"
    )

    medications_text = (
        "\n".join(
            "- {} [{}]{}".format(
                m.get("display", "Unknown"),
                m.get("status", "?"),
                ": {}".format(m["dosage"]) if m.get("dosage") else "",
            )
            for m in record["medications"]
        )
        or "None recorded"
    )

    encounters_text = (
        "\n".join(
            "- {} on {} ({})".format(
                e.get("type") or e.get("class") or "Encounter",
                (e.get("start") or "")[:10],
                e.get("reason") or "no reason coded",
            )
            for e in record["encounters"][:5]
        )
        or "None recorded"
    )

    observations_text = (
        "\n".join(
            "- {}: {} {}".format(
                o.get("display", "?"),
                o.get("value", "?"),
                o.get("unit") or "",
            )
            for o in record["observations"][:8]
            if isinstance(o.get("value"), (int, float))
        )
        or "None recorded"
    )

    prompt = SUMMARY_PROMPT_TEMPLATE.format(
        name=record["name"],
        dob=record.get("dob", "Unknown"),
        gender=record.get("gender", "Unknown"),
        address=record.get("address") or "Not recorded",
        conditions=conditions_text,
        medications=medications_text,
        encounters=encounters_text,
        observations=observations_text,
    )

    try:
        summary_text = generate(prompt, system=SUMMARY_SYSTEM, temperature=0.4)
    except RuntimeError as exc:
        return jsonify({"error": str(exc)}), 503

    return jsonify(
        {
            "patient_id": patient_id,
            "patient_name": record["name"],
            "summary": summary_text,
        }
    )


@llm_bp.post("/query")
def nl_query():
    """
    POST body: {"question": "which patients have uncontrolled diabetes"}

    Flow:
      1. Fetch & normalise all patients from FHIR.
      2. LLM call #1: translate question → JSON filter spec.
      3. Python executes filter deterministically (query_engine.py).
      4. LLM call #2: generate NL answer from the matched subset.
    """
    body = request.get_json(force=True, silent=True) or {}
    question = (body.get("question") or "").strip()
    if not question:
        return jsonify({"error": "question is required"}), 400

    # Step 1: fetch all patients
    client = get_fhir_client()
    try:
        bundle = client.search("Patient", {"_count": 500})
    except _requests.RequestException as exc:
        return jsonify({"error": f"FHIR unreachable: {exc}"}), 503

    patient_ids = [e["resource"]["id"] for e in bundle.get("entry", [])]
    all_records = []
    for pid in patient_ids:
        try:
            all_records.append(_get_normalised_record(pid))
        except Exception:
            current_app.logger.warning("Skipping patient %s — could not normalise", pid)

    if not all_records:
        return jsonify({"error": "No patients found in FHIR store"}), 404

    # Step 2: LLM → filter spec
    filter_prompt = FILTER_PROMPT_TEMPLATE.format(question=question)
    try:
        filter_raw = generate(filter_prompt, system=FILTER_SYSTEM, temperature=0.1)
    except RuntimeError as exc:
        return jsonify({"error": str(exc)}), 503

    try:
        filter_spec = extract_json(filter_raw)
        if not isinstance(filter_spec, dict):
            raise ValueError("Expected a JSON object")
    except (ValueError, Exception) as exc:
        current_app.logger.warning(
            "LLM returned unparseable filter: %s — %s", filter_raw[:200], exc
        )
        return (
            jsonify(
                {
                    "error": "Could not parse LLM filter output. Try rephrasing your question.",
                    "raw_llm_output": filter_raw[:500],
                }
            ),
            422,
        )

    # Step 3: deterministic filter execution
    matched = apply_filters(all_records, filter_spec)

    # Step 4: LLM → NL answer
    if matched:
        match_lines = [_compact_patient_summary(p) for p in matched]
        match_summary = f"Found {len(matched)} matching patient(s):\n\n" + "\n\n".join(match_lines)
    else:
        match_summary = "No patients matched the query."

    answer_prompt = ANSWER_PROMPT_TEMPLATE.format(question=question, match_summary=match_summary)
    try:
        nl_answer = generate(answer_prompt, system=ANSWER_SYSTEM, temperature=0.4)
    except RuntimeError as exc:
        nl_answer = f"(Could not generate answer: {exc})"

    return jsonify(
        {
            "question": question,
            "filter_spec": filter_spec,
            "total_patients_searched": len(all_records),
            "matching_patients": [
                {"id": p["id"], "name": p["name"], "dob": p["dob"]} for p in matched
            ],
            "answer": nl_answer,
        }
    )
