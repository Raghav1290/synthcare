from flask import Blueprint, jsonify, request, current_app
import requests

from app.fhir_client import get_fhir_client
from app.normalizer import (
    normalize_patient,
    normalize_condition,
    normalize_medication_request,
    normalize_encounter,
    normalize_observation,
)

patients_bp = Blueprint("patients", __name__)


@patients_bp.get("/patients")
def list_patients():
    """
    List patients with basic pagination.
    Query params: _count (default 20), _offset (default 0), name, birthdate.
    """
    client = get_fhir_client()
    params: dict = {
        "_count": request.args.get("_count", 20, type=int),
        "_getpagesoffset": request.args.get("_offset", 0, type=int),
        "_sort": "family",
    }
    if "name" in request.args:
        params["name"] = request.args["name"]
    if "birthdate" in request.args:
        params["birthdate"] = request.args["birthdate"]

    try:
        bundle = client.search("Patient", params)
    except requests.HTTPError as exc:
        return jsonify({"error": f"FHIR server error: {exc.response.status_code}"}), 502
    except requests.RequestException as exc:
        return jsonify({"error": f"FHIR server unreachable: {exc}"}), 503

    patients = []
    for entry in bundle.get("entry", []):
        p = entry["resource"]
        name_obj = p.get("name", [{}])[0]
        given = " ".join(name_obj.get("given", []))
        family = name_obj.get("family", "")
        patients.append(
            {
                "id": p.get("id"),
                "name": f"{given} {family}".strip(),
                "dob": p.get("birthDate"),
                "gender": p.get("gender"),
            }
        )

    return jsonify(
        {
            "total": bundle.get("total", len(patients)),
            "count": len(patients),
            "patients": patients,
        }
    )


@patients_bp.get("/patients/<patient_id>")
def get_patient(patient_id: str):
    """
    Fetch a patient's full resource set from FHIR and return a normalised record.
    Fetches: Patient, Condition, MedicationRequest, Encounter, Observation.
    """
    client = get_fhir_client()

    try:
        patient_resource = client.get("Patient", patient_id)
    except requests.HTTPError as exc:
        status = exc.response.status_code
        if status == 404:
            return jsonify({"error": f"Patient {patient_id} not found"}), 404
        return jsonify({"error": f"FHIR error {status}"}), 502
    except requests.RequestException as exc:
        return jsonify({"error": f"FHIR server unreachable: {exc}"}), 503

    record = normalize_patient(patient_resource)

    record["conditions"] = _fetch_related(
        client,
        "Condition",
        patient_id,
        normalize_condition,
        extra_params={"_count": 200},
    )
    record["medications"] = _fetch_related(
        client,
        "MedicationRequest",
        patient_id,
        normalize_medication_request,
        extra_params={"_count": 200},
    )
    record["encounters"] = _fetch_related(
        client,
        "Encounter",
        patient_id,
        normalize_encounter,
        extra_params={"_count": 100, "_sort": "-date"},
    )
    record["observations"] = _fetch_related(
        client,
        "Observation",
        patient_id,
        normalize_observation,
        extra_params={"_count": 100, "_sort": "-date"},
    )

    return jsonify(record)


def _fetch_related(client, resource_type, patient_id, normalizer_fn, extra_params=None):
    """Fetch a resource type for a patient and apply the normalizer."""
    params = {"patient": patient_id, **(extra_params or {})}
    try:
        bundle = client.search(resource_type, params)
        return [normalizer_fn(e["resource"]) for e in bundle.get("entry", [])]
    except Exception:
        current_app.logger.warning("Failed to fetch %s for patient %s", resource_type, patient_id)
        return []
