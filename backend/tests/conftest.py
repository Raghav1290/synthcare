import pytest
from app import create_app


@pytest.fixture
def app():
    app = create_app("testing")
    return app


@pytest.fixture
def client(app):
    return app.test_client()


# ── Minimal FHIR fixture resources ────────────────────────────────────────────


@pytest.fixture
def fhir_patient():
    return {
        "resourceType": "Patient",
        "id": "test-patient-001",
        "name": [{"use": "official", "family": "Smith", "given": ["John", "Michael"]}],
        "birthDate": "1975-06-15",
        "gender": "male",
        "address": [
            {
                "line": ["123 Test Street"],
                "city": "Wellington",
                "state": "Wellington",
                "postalCode": "6011",
                "country": "NZ",
            }
        ],
        "telecom": [{"system": "phone", "value": "021-123-4567"}],
        "communication": [{"language": {"coding": [{"system": "urn:ietf:bcp:47", "code": "en"}]}}],
    }


@pytest.fixture
def fhir_condition():
    return {
        "resourceType": "Condition",
        "id": "cond-001",
        "subject": {"reference": "Patient/test-patient-001"},
        "code": {
            "coding": [
                {
                    "system": "http://snomed.info/sct",
                    "code": "44054006",
                    "display": "Diabetes mellitus type 2",
                }
            ]
        },
        "clinicalStatus": {
            "coding": [
                {
                    "system": "http://terminology.hl7.org/CodeSystem/condition-clinical",
                    "code": "active",
                }
            ]
        },
        "onsetDateTime": "2018-03-10",
        "recordedDate": "2018-03-15",
    }


@pytest.fixture
def fhir_medication_request():
    return {
        "resourceType": "MedicationRequest",
        "id": "med-001",
        "subject": {"reference": "Patient/test-patient-001"},
        "status": "active",
        "intent": "order",
        "medicationCodeableConcept": {
            "coding": [
                {
                    "system": "http://www.nlm.nih.gov/research/umls/rxnorm",
                    "code": "860975",
                    "display": "Metformin 500 MG Oral Tablet",
                }
            ]
        },
        "authoredOn": "2018-04-01",
        "dosageInstruction": [{"text": "Take 1 tablet twice daily with meals"}],
    }


@pytest.fixture
def fhir_encounter():
    return {
        "resourceType": "Encounter",
        "id": "enc-001",
        "subject": {"reference": "Patient/test-patient-001"},
        "status": "finished",
        "class": {
            "system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
            "code": "AMB",
            "display": "ambulatory",
        },
        "type": [{"coding": [{"display": "General examination of patient (procedure)"}]}],
        "period": {
            "start": "2023-06-01T09:00:00+12:00",
            "end": "2023-06-01T09:30:00+12:00",
        },
        "reasonCode": [{"coding": [{"display": "Diabetes mellitus type 2 review"}]}],
    }


@pytest.fixture
def fhir_observation_quantity():
    return {
        "resourceType": "Observation",
        "id": "obs-001",
        "subject": {"reference": "Patient/test-patient-001"},
        "status": "final",
        "category": [
            {
                "coding": [
                    {
                        "system": "http://terminology.hl7.org/CodeSystem/observation-category",
                        "code": "vital-signs",
                    }
                ]
            }
        ],
        "code": {
            "coding": [
                {
                    "system": "http://loinc.org",
                    "code": "8480-6",
                    "display": "Systolic blood pressure",
                }
            ]
        },
        "effectiveDateTime": "2023-06-01T09:15:00+12:00",
        "valueQuantity": {"value": 125, "unit": "mmHg", "system": "http://unitsofmeasure.org"},
    }


@pytest.fixture
def fhir_observation_component():
    """Blood pressure as a component observation (systolic + diastolic)."""
    return {
        "resourceType": "Observation",
        "id": "obs-002",
        "status": "final",
        "category": [{"coding": [{"code": "vital-signs"}]}],
        "code": {
            "coding": [
                {"system": "http://loinc.org", "code": "55284-4", "display": "Blood pressure panel"}
            ]
        },
        "effectiveDateTime": "2023-06-01T09:15:00+12:00",
        "component": [
            {
                "code": {"coding": [{"display": "Systolic BP"}]},
                "valueQuantity": {"value": 125, "unit": "mmHg"},
            },
            {
                "code": {"coding": [{"display": "Diastolic BP"}]},
                "valueQuantity": {"value": 82, "unit": "mmHg"},
            },
        ],
    }
