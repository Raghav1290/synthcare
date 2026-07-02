"""
Unit tests for app/normalizer.py.
All tests are pure Python — no FHIR server or network required.
"""

from app.normalizer import (
    normalize_patient,
    normalize_condition,
    normalize_medication_request,
    normalize_encounter,
    normalize_observation,
)


class TestNormalizePatient:
    def test_basic_fields(self, fhir_patient):
        result = normalize_patient(fhir_patient)
        assert result["id"] == "test-patient-001"
        assert result["name"] == "John Michael Smith"
        assert result["given_name"] == "John Michael"
        assert result["family_name"] == "Smith"
        assert result["dob"] == "1975-06-15"
        assert result["gender"] == "male"

    def test_address_formatted(self, fhir_patient):
        result = normalize_patient(fhir_patient)
        assert result["address"] == "123 Test Street, Wellington, Wellington, 6011, NZ"

    def test_phone_extracted(self, fhir_patient):
        result = normalize_patient(fhir_patient)
        assert result["phone"] == "021-123-4567"

    def test_language_extracted(self, fhir_patient):
        result = normalize_patient(fhir_patient)
        assert result["language"] == "en"

    def test_empty_lists_initialised(self, fhir_patient):
        result = normalize_patient(fhir_patient)
        assert result["conditions"] == []
        assert result["medications"] == []
        assert result["encounters"] == []
        assert result["observations"] == []

    def test_missing_optional_fields(self):
        minimal = {
            "resourceType": "Patient",
            "id": "min-001",
            "name": [{"family": "Doe"}],
            "birthDate": "2000-01-01",
            "gender": "unknown",
        }
        result = normalize_patient(minimal)
        assert result["name"] == "Doe"
        assert result["phone"] is None
        assert result["address"] is None
        assert result["language"] is None
        assert result["deceased"] is None

    def test_deceased_datetime(self):
        resource = {
            "resourceType": "Patient",
            "id": "deceased-001",
            "name": [{"family": "Doe"}],
            "deceasedDateTime": "2020-05-10",
        }
        result = normalize_patient(resource)
        assert result["deceased"] == "2020-05-10"

    def test_no_phone_when_only_email(self):
        resource = {
            "resourceType": "Patient",
            "id": "p-001",
            "name": [{"family": "Test"}],
            "telecom": [{"system": "email", "value": "test@example.com"}],
        }
        result = normalize_patient(resource)
        assert result["phone"] is None


class TestNormalizeCondition:
    def test_basic_fields(self, fhir_condition):
        result = normalize_condition(fhir_condition)
        assert result["id"] == "cond-001"
        assert result["code"] == "44054006"
        assert result["system"] == "http://snomed.info/sct"
        assert result["display"] == "Diabetes mellitus type 2"
        assert result["status"] == "active"

    def test_dates(self, fhir_condition):
        result = normalize_condition(fhir_condition)
        assert result["onset"] == "2018-03-10"
        assert result["recorded"] == "2018-03-15"
        assert result["abatement"] is None

    def test_onset_from_period(self):
        resource = {
            "resourceType": "Condition",
            "id": "cond-002",
            "code": {"coding": [{"code": "99999", "display": "Test"}]},
            "clinicalStatus": {"coding": [{"code": "resolved"}]},
            "onsetPeriod": {"start": "2015-01-01", "end": "2015-06-01"},
        }
        result = normalize_condition(resource)
        assert result["onset"] == "2015-01-01"
        assert result["status"] == "resolved"

    def test_display_falls_back_to_text(self):
        resource = {
            "resourceType": "Condition",
            "id": "cond-003",
            "code": {"coding": [{}], "text": "Some condition"},
            "clinicalStatus": {"coding": [{"code": "active"}]},
        }
        result = normalize_condition(resource)
        assert result["display"] == "Some condition"


class TestNormalizeMedicationRequest:
    def test_basic_fields(self, fhir_medication_request):
        result = normalize_medication_request(fhir_medication_request)
        assert result["id"] == "med-001"
        assert result["code"] == "860975"
        assert result["display"] == "Metformin 500 MG Oral Tablet"
        assert result["status"] == "active"
        assert result["intent"] == "order"
        assert result["authored"] == "2018-04-01"

    def test_dosage_extracted(self, fhir_medication_request):
        result = normalize_medication_request(fhir_medication_request)
        assert result["dosage"] == "Take 1 tablet twice daily with meals"

    def test_no_dosage_returns_none(self):
        resource = {
            "resourceType": "MedicationRequest",
            "id": "med-002",
            "status": "active",
            "intent": "order",
            "medicationCodeableConcept": {"coding": [{"code": "X", "display": "Drug X"}]},
        }
        result = normalize_medication_request(resource)
        assert result["dosage"] is None


class TestNormalizeEncounter:
    def test_basic_fields(self, fhir_encounter):
        result = normalize_encounter(fhir_encounter)
        assert result["id"] == "enc-001"
        assert result["status"] == "finished"
        assert result["class"] == "AMB"
        assert result["type"] == "General examination of patient (procedure)"

    def test_period(self, fhir_encounter):
        result = normalize_encounter(fhir_encounter)
        assert result["start"] == "2023-06-01T09:00:00+12:00"
        assert result["end"] == "2023-06-01T09:30:00+12:00"

    def test_reason_extracted(self, fhir_encounter):
        result = normalize_encounter(fhir_encounter)
        assert result["reason"] == "Diabetes mellitus type 2 review"

    def test_no_type_or_reason(self):
        resource = {
            "resourceType": "Encounter",
            "id": "enc-002",
            "status": "finished",
            "class": {"code": "IMP"},
            "period": {"start": "2022-01-01"},
        }
        result = normalize_encounter(resource)
        assert result["type"] is None
        assert result["reason"] is None
        assert result["end"] is None


class TestNormalizeObservation:
    def test_quantity_value(self, fhir_observation_quantity):
        result = normalize_observation(fhir_observation_quantity)
        assert result["id"] == "obs-001"
        assert result["code"] == "8480-6"
        assert result["display"] == "Systolic blood pressure"
        assert result["value"] == 125
        assert result["unit"] == "mmHg"
        assert result["category"] == "vital-signs"
        assert result["effective"] == "2023-06-01T09:15:00+12:00"

    def test_component_observation(self, fhir_observation_component):
        result = normalize_observation(fhir_observation_component)
        assert isinstance(result["value"], list)
        assert len(result["value"]) == 2
        assert result["value"][0]["display"] == "Systolic BP"
        assert result["value"][0]["value"] == 125
        assert result["value"][1]["display"] == "Diastolic BP"
        assert result["value"][1]["value"] == 82
        assert result["unit"] is None

    def test_string_value(self):
        resource = {
            "resourceType": "Observation",
            "id": "obs-str",
            "status": "final",
            "code": {"coding": [{"code": "X", "display": "Test obs"}]},
            "effectiveDateTime": "2023-01-01",
            "valueString": "Positive",
        }
        result = normalize_observation(resource)
        assert result["value"] == "Positive"
        assert result["unit"] is None

    def test_codeable_concept_value(self):
        resource = {
            "resourceType": "Observation",
            "id": "obs-cc",
            "status": "final",
            "code": {"coding": [{"code": "Y", "display": "Smoking status"}]},
            "effectiveDateTime": "2023-01-01",
            "valueCodeableConcept": {"coding": [{"display": "Never smoker"}]},
        }
        result = normalize_observation(resource)
        assert result["value"] == "Never smoker"

    def test_effective_from_period(self):
        resource = {
            "resourceType": "Observation",
            "id": "obs-period",
            "status": "final",
            "code": {"coding": [{"code": "Z"}]},
            "effectivePeriod": {"start": "2023-03-01", "end": "2023-03-02"},
        }
        result = normalize_observation(resource)
        assert result["effective"] == "2023-03-01"
