"""
generate_test_data.py — creates minimal but realistic FHIR R4 transaction
bundles in synthea-output/fhir/ for development/testing without running Synthea.

Generates 3 synthetic patients with conditions, medications, encounters, and
observations that exercise every normalizer path in Phase 1.

Usage:
    python generate_test_data.py [--output-dir ../synthea-output/fhir]
"""

import argparse
import json
import uuid
from pathlib import Path


def make_uuid() -> str:
    return str(uuid.uuid4())


def patient_bundle(patient_id: str, given: str, family: str, dob: str,
                   gender: str, city: str) -> dict:
    """Build a minimal FHIR R4 transaction bundle for one patient."""
    cond_id_1 = make_uuid()
    cond_id_2 = make_uuid()
    med_id_1 = make_uuid()
    med_id_2 = make_uuid()
    enc_id_1 = make_uuid()
    enc_id_2 = make_uuid()
    obs_id_1 = make_uuid()
    obs_id_2 = make_uuid()
    obs_id_3 = make_uuid()

    patient_ref = f"urn:uuid:{patient_id}"

    def entry(resource_id: str, resource: dict) -> dict:
        return {
            "fullUrl": f"urn:uuid:{resource_id}",
            "resource": resource,
            "request": {
                "method": "POST",
                "url": resource["resourceType"],
            },
        }

    patient = {
        "resourceType": "Patient",
        "id": patient_id,
        "name": [{"use": "official", "family": family, "given": [given]}],
        "birthDate": dob,
        "gender": gender,
        "address": [
            {"line": [f"{hash(patient_id) % 999 + 1} Main Street"],
             "city": city, "country": "NZ"}
        ],
        "telecom": [
            {"system": "phone", "value": f"02{hash(patient_id) % 10}-{hash(given) % 10000000:07d}"}
        ],
        "communication": [
            {"language": {"coding": [{"system": "urn:ietf:bcp:47", "code": "en"}]}}
        ],
    }

    condition_1 = {
        "resourceType": "Condition",
        "id": cond_id_1,
        "subject": {"reference": patient_ref},
        "code": {"coding": [{"system": "http://snomed.info/sct",
                              "code": "44054006", "display": "Diabetes mellitus type 2"}]},
        "clinicalStatus": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/condition-clinical",
                                       "code": "active"}]},
        "onsetDateTime": "2018-03-10",
        "recordedDate": "2018-03-15",
    }

    condition_2 = {
        "resourceType": "Condition",
        "id": cond_id_2,
        "subject": {"reference": patient_ref},
        "code": {"coding": [{"system": "http://snomed.info/sct",
                              "code": "38341003", "display": "Hypertensive disorder"}]},
        "clinicalStatus": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/condition-clinical",
                                       "code": "active"}]},
        "onsetDateTime": "2019-07-22",
        "recordedDate": "2019-07-22",
    }

    med_1 = {
        "resourceType": "MedicationRequest",
        "id": med_id_1,
        "subject": {"reference": patient_ref},
        "status": "active",
        "intent": "order",
        "medicationCodeableConcept": {
            "coding": [{"system": "http://www.nlm.nih.gov/research/umls/rxnorm",
                        "code": "860975", "display": "Metformin 500 MG Oral Tablet"}]
        },
        "authoredOn": "2018-04-01",
        "dosageInstruction": [{"text": "Take 1 tablet twice daily with meals"}],
    }

    med_2 = {
        "resourceType": "MedicationRequest",
        "id": med_id_2,
        "subject": {"reference": patient_ref},
        "status": "active",
        "intent": "order",
        "medicationCodeableConcept": {
            "coding": [{"system": "http://www.nlm.nih.gov/research/umls/rxnorm",
                        "code": "29046", "display": "Lisinopril 10 MG Oral Tablet"}]
        },
        "authoredOn": "2019-08-01",
        "dosageInstruction": [{"text": "Take 1 tablet once daily"}],
    }

    encounter_1 = {
        "resourceType": "Encounter",
        "id": enc_id_1,
        "subject": {"reference": patient_ref},
        "status": "finished",
        "class": {"system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
                  "code": "AMB", "display": "ambulatory"},
        "type": [{"coding": [{"display": "General examination of patient (procedure)"}]}],
        "period": {"start": "2023-06-01T09:00:00+12:00", "end": "2023-06-01T09:30:00+12:00"},
        "reasonCode": [{"coding": [{"display": "Diabetes mellitus type 2 review"}]}],
    }

    encounter_2 = {
        "resourceType": "Encounter",
        "id": enc_id_2,
        "subject": {"reference": patient_ref},
        "status": "finished",
        "class": {"system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
                  "code": "AMB", "display": "ambulatory"},
        "type": [{"coding": [{"display": "Follow-up visit"}]}],
        "period": {"start": "2024-01-15T10:00:00+13:00", "end": "2024-01-15T10:20:00+13:00"},
    }

    obs_bp = {
        "resourceType": "Observation",
        "id": obs_id_1,
        "subject": {"reference": patient_ref},
        "status": "final",
        "category": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/observation-category",
                                   "code": "vital-signs"}]}],
        "code": {"coding": [{"system": "http://loinc.org", "code": "55284-4",
                              "display": "Blood pressure panel with all children optional"}]},
        "effectiveDateTime": "2023-06-01T09:15:00+12:00",
        "component": [
            {"code": {"coding": [{"system": "http://loinc.org", "code": "8480-6",
                                   "display": "Systolic blood pressure"}]},
             "valueQuantity": {"value": 128, "unit": "mmHg", "system": "http://unitsofmeasure.org"}},
            {"code": {"coding": [{"system": "http://loinc.org", "code": "8462-4",
                                   "display": "Diastolic blood pressure"}]},
             "valueQuantity": {"value": 84, "unit": "mmHg", "system": "http://unitsofmeasure.org"}},
        ],
    }

    obs_hba1c = {
        "resourceType": "Observation",
        "id": obs_id_2,
        "subject": {"reference": patient_ref},
        "status": "final",
        "category": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/observation-category",
                                   "code": "laboratory"}]}],
        "code": {"coding": [{"system": "http://loinc.org", "code": "4548-4",
                              "display": "Hemoglobin A1c/Hemoglobin.total in Blood"}]},
        "effectiveDateTime": "2023-06-01T09:20:00+12:00",
        "valueQuantity": {"value": 7.8, "unit": "%", "system": "http://unitsofmeasure.org"},
    }

    obs_bmi = {
        "resourceType": "Observation",
        "id": obs_id_3,
        "subject": {"reference": patient_ref},
        "status": "final",
        "category": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/observation-category",
                                   "code": "vital-signs"}]}],
        "code": {"coding": [{"system": "http://loinc.org", "code": "39156-5",
                              "display": "Body mass index (BMI) [Ratio]"}]},
        "effectiveDateTime": "2023-06-01T09:10:00+12:00",
        "valueQuantity": {"value": 27.4, "unit": "kg/m2", "system": "http://unitsofmeasure.org"},
    }

    return {
        "resourceType": "Bundle",
        "type": "transaction",
        "entry": [
            entry(patient_id, patient),
            entry(cond_id_1, condition_1),
            entry(cond_id_2, condition_2),
            entry(med_id_1, med_1),
            entry(med_id_2, med_2),
            entry(enc_id_1, encounter_1),
            entry(enc_id_2, encounter_2),
            entry(obs_id_1, obs_bp),
            entry(obs_id_2, obs_hba1c),
            entry(obs_id_3, obs_bmi),
        ],
    }


PATIENTS = [
    ("aroha", "Aroha", "Ngata", "1978-04-22", "female", "Auckland"),
    ("james", "James", "Wilson", "1955-11-03", "male", "Wellington"),
    ("mei", "Mei", "Chen", "1990-07-14", "female", "Christchurch"),
]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", default="../synthea-output/fhir")
    args = parser.parse_args()

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    for slug, given, family, dob, gender, city in PATIENTS:
        patient_id = make_uuid()
        bundle = patient_bundle(patient_id, given, family, dob, gender, city)
        out_path = out_dir / f"{slug}_{patient_id[:8]}.json"
        out_path.write_text(json.dumps(bundle, indent=2), encoding="utf-8")
        print(f"Created {out_path.name}  (Patient ID: {patient_id})")

    print(f"\n{len(PATIENTS)} test bundle(s) written to {out_dir.resolve()}")


if __name__ == "__main__":
    main()
