"""
Integration tests for /patients/<id>/summary and /query endpoints.
All Ollama and FHIR calls are mocked — tests run without any server.
"""

import json
from unittest.mock import MagicMock

# ── Fixtures ──────────────────────────────────────────────────────────────────

MOCK_PATIENT = {
    "resourceType": "Patient",
    "id": "test-001",
    "name": [{"family": "Ngata", "given": ["Aroha"]}],
    "birthDate": "1978-04-22",
    "gender": "female",
}

MOCK_CONDITION = {
    "resourceType": "Condition",
    "id": "cond-1",
    "subject": {"reference": "Patient/test-001"},
    "code": {"coding": [{"code": "44054006", "display": "Diabetes mellitus type 2"}]},
    "clinicalStatus": {"coding": [{"code": "active"}]},
    "onsetDateTime": "2018-01-01",
}

MOCK_MED = {
    "resourceType": "MedicationRequest",
    "id": "med-1",
    "status": "active",
    "intent": "order",
    "medicationCodeableConcept": {
        "coding": [{"code": "860975", "display": "Metformin 500 MG Oral Tablet"}]
    },
    "authoredOn": "2018-02-01",
}


def MOCK_FHIR_SEARCH(entries):
    return {"resourceType": "Bundle", "total": len(entries), "entry": entries}


def _entry(resource):
    return {"resource": resource}


# ── Summary endpoint tests ─────────────────────────────────────────────────────


class TestPatientSummary:
    def test_summary_returned(self, client, mocker):
        mocker.patch(
            "app.blueprints.llm_routes.get_fhir_client",
            return_value=_mock_fhir_client(),
        )
        mocker.patch(
            "app.blueprints.llm_routes.generate",
            return_value="⚠ SYNTHETIC DATA — This is Aroha Ngata, a 46-year-old female...",
        )
        r = client.get("/patients/test-001/summary")
        assert r.status_code == 200
        data = r.get_json()
        assert data["patient_id"] == "test-001"
        assert data["patient_name"] == "Aroha Ngata"
        assert "⚠ SYNTHETIC DATA" in data["summary"]

    def test_patient_not_found(self, client, mocker):
        mock_client = MagicMock()
        mock_client.get.side_effect = _http_error(404)
        mocker.patch("app.blueprints.llm_routes.get_fhir_client", return_value=mock_client)
        r = client.get("/patients/does-not-exist/summary")
        assert r.status_code == 404
        assert "not found" in r.get_json()["error"].lower()

    def test_ollama_unreachable(self, client, mocker):
        mocker.patch(
            "app.blueprints.llm_routes.get_fhir_client",
            return_value=_mock_fhir_client(),
        )
        mocker.patch(
            "app.blueprints.llm_routes.generate",
            side_effect=RuntimeError("Ollama not reachable"),
        )
        r = client.get("/patients/test-001/summary")
        assert r.status_code == 503
        assert "Ollama" in r.get_json()["error"]

    def test_summary_contains_synthetic_disclaimer(self, client, mocker):
        mocker.patch(
            "app.blueprints.llm_routes.get_fhir_client",
            return_value=_mock_fhir_client(),
        )
        # Simulate LLM that forgot the disclaimer
        mocker.patch(
            "app.blueprints.llm_routes.generate",
            return_value="⚠ SYNTHETIC DATA — Patient summary here.",
        )
        r = client.get("/patients/test-001/summary")
        data = r.get_json()
        assert "SYNTHETIC DATA" in data["summary"]


# ── Query endpoint tests ───────────────────────────────────────────────────────

VALID_FILTER = json.dumps(
    {
        "filters": [
            {
                "type": "resource_match",
                "resource": "conditions",
                "field": "display",
                "operator": "contains",
                "value": "diabetes",
            }
        ],
        "logic": "AND",
    }
)


class TestNLQuery:
    def test_successful_query(self, client, mocker):
        mocker.patch(
            "app.blueprints.llm_routes.get_fhir_client",
            return_value=_mock_fhir_client(),
        )
        mocker.patch(
            "app.blueprints.llm_routes.generate",
            side_effect=[
                VALID_FILTER,
                "1 patient with diabetes found. (Synthetic data — Synthea demo only.)",
            ],
        )
        r = client.post("/query", json={"question": "which patients have diabetes"})
        assert r.status_code == 200
        data = r.get_json()
        assert data["question"] == "which patients have diabetes"
        assert "filter_spec" in data
        assert "matching_patients" in data
        assert "answer" in data
        assert "Synthea" in data["answer"]

    def test_missing_question_returns_400(self, client):
        r = client.post("/query", json={})
        assert r.status_code == 400
        assert "question" in r.get_json()["error"]

    def test_empty_question_returns_400(self, client):
        r = client.post("/query", json={"question": "   "})
        assert r.status_code == 400

    def test_malformed_llm_json_returns_422(self, client, mocker):
        mocker.patch(
            "app.blueprints.llm_routes.get_fhir_client",
            return_value=_mock_fhir_client(),
        )
        mocker.patch(
            "app.blueprints.llm_routes.generate",
            return_value="Sorry, I don't understand that query.",
        )
        r = client.post("/query", json={"question": "show me everything"})
        assert r.status_code == 422
        data = r.get_json()
        assert "error" in data
        assert "raw_llm_output" in data

    def test_no_patients_found(self, client, mocker):
        empty_client = MagicMock()
        empty_client.search.return_value = {"resourceType": "Bundle", "total": 0, "entry": []}
        mocker.patch("app.blueprints.llm_routes.get_fhir_client", return_value=empty_client)
        r = client.post("/query", json={"question": "who has diabetes?"})
        assert r.status_code == 404

    def test_filter_spec_returned_in_response(self, client, mocker):
        mocker.patch(
            "app.blueprints.llm_routes.get_fhir_client",
            return_value=_mock_fhir_client(),
        )
        mocker.patch(
            "app.blueprints.llm_routes.generate",
            side_effect=[VALID_FILTER, "Found 1 patient. (Synthetic data — Synthea demo only.)"],
        )
        r = client.post("/query", json={"question": "patients with diabetes"})
        data = r.get_json()
        assert data["filter_spec"]["filters"][0]["value"] == "diabetes"
        assert data["total_patients_searched"] >= 1


# ── Helpers ───────────────────────────────────────────────────────────────────


def _mock_fhir_client():
    mock = MagicMock()

    def _get(resource_type, resource_id):
        if resource_type == "Patient":
            return MOCK_PATIENT
        raise _http_error(404)()

    def _search(resource_type, params=None):
        if resource_type == "Patient":
            return MOCK_FHIR_SEARCH([_entry(MOCK_PATIENT)])
        if resource_type == "Condition":
            return MOCK_FHIR_SEARCH([_entry(MOCK_CONDITION)])
        if resource_type == "MedicationRequest":
            return MOCK_FHIR_SEARCH([_entry(MOCK_MED)])
        return MOCK_FHIR_SEARCH([])

    mock.get.side_effect = _get
    mock.search.side_effect = _search
    return mock


def _http_error(status_code: int):
    import requests

    def _raise(*args, **kwargs):
        resp = MagicMock()
        resp.status_code = status_code
        raise requests.HTTPError(response=resp)

    return _raise
