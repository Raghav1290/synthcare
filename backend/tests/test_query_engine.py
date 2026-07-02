"""
Unit tests for app/query_engine.py — pure Python, no network, no LLM.
"""

import pytest
from app.query_engine import apply_filters


@pytest.fixture
def patients():
    return [
        {
            "id": "p1",
            "name": "Aroha Ngata",
            "dob": "1978-04-22",
            "gender": "female",
            "conditions": [
                {"display": "Diabetes mellitus type 2", "status": "active"},
                {"display": "Hypertensive disorder", "status": "active"},
            ],
            "medications": [
                {"display": "Metformin 500 MG Oral Tablet", "status": "active"},
                {"display": "Lisinopril 10 MG Oral Tablet", "status": "active"},
            ],
            "encounters": [{"type": "General examination"}],
            "observations": [
                {"display": "Hemoglobin A1c/Hemoglobin.total in Blood", "value": 7.8, "unit": "%"},
                {"display": "Body mass index (BMI) [Ratio]", "value": 27.4, "unit": "kg/m2"},
            ],
        },
        {
            "id": "p2",
            "name": "James Wilson",
            "dob": "1955-11-03",
            "gender": "male",
            "conditions": [
                {"display": "Diabetes mellitus type 2", "status": "active"},
                {"display": "Hypertensive disorder", "status": "active"},
            ],
            "medications": [
                {"display": "Metformin 500 MG Oral Tablet", "status": "active"},
                {"display": "Lisinopril 10 MG Oral Tablet", "status": "active"},
            ],
            "encounters": [{"type": "Follow-up visit"}, {"type": "Emergency visit"}],
            "observations": [
                {"display": "Hemoglobin A1c/Hemoglobin.total in Blood", "value": 8.9, "unit": "%"},
                {"display": "Body mass index (BMI) [Ratio]", "value": 31.2, "unit": "kg/m2"},
            ],
        },
        {
            "id": "p3",
            "name": "Mei Chen",
            "dob": "1990-07-14",
            "gender": "female",
            "conditions": [
                {"display": "Hypertensive disorder", "status": "active"},
            ],
            "medications": [
                {"display": "Lisinopril 10 MG Oral Tablet", "status": "active"},
            ],
            "encounters": [],
            "observations": [
                {"display": "Hemoglobin A1c/Hemoglobin.total in Blood", "value": 5.4, "unit": "%"},
                {"display": "Body mass index (BMI) [Ratio]", "value": 22.1, "unit": "kg/m2"},
            ],
        },
    ]


class TestResourceMatch:
    def test_conditions_contains(self, patients):
        spec = {
            "filters": [
                {
                    "type": "resource_match",
                    "resource": "conditions",
                    "field": "display",
                    "operator": "contains",
                    "value": "diabetes",
                }
            ]
        }
        result = apply_filters(patients, spec)
        assert len(result) == 2
        assert {p["id"] for p in result} == {"p1", "p2"}

    def test_conditions_equals_case_insensitive(self, patients):
        spec = {
            "filters": [
                {
                    "type": "resource_match",
                    "resource": "conditions",
                    "field": "display",
                    "operator": "equals",
                    "value": "Hypertensive disorder",
                }
            ]
        }
        result = apply_filters(patients, spec)
        assert len(result) == 3

    def test_medications_contains(self, patients):
        spec = {
            "filters": [
                {
                    "type": "resource_match",
                    "resource": "medications",
                    "field": "display",
                    "operator": "contains",
                    "value": "metformin",
                }
            ]
        }
        result = apply_filters(patients, spec)
        assert len(result) == 2

    def test_no_match_returns_empty(self, patients):
        spec = {
            "filters": [
                {
                    "type": "resource_match",
                    "resource": "conditions",
                    "field": "display",
                    "operator": "contains",
                    "value": "asthma",
                }
            ]
        }
        result = apply_filters(patients, spec)
        assert result == []

    def test_starts_with(self, patients):
        spec = {
            "filters": [
                {
                    "type": "resource_match",
                    "resource": "conditions",
                    "field": "display",
                    "operator": "starts_with",
                    "value": "hypert",
                }
            ]
        }
        result = apply_filters(patients, spec)
        assert len(result) == 3


class TestResourceCount:
    def test_more_than_one_medication(self, patients):
        spec = {
            "filters": [
                {"type": "resource_count", "resource": "medications", "operator": "gt", "value": 1}
            ]
        }
        result = apply_filters(patients, spec)
        assert len(result) == 2
        assert {p["id"] for p in result} == {"p1", "p2"}

    def test_exactly_one_condition(self, patients):
        spec = {
            "filters": [
                {"type": "resource_count", "resource": "conditions", "operator": "eq", "value": 1}
            ]
        }
        result = apply_filters(patients, spec)
        assert len(result) == 1
        assert result[0]["id"] == "p3"

    def test_zero_encounters(self, patients):
        spec = {
            "filters": [
                {"type": "resource_count", "resource": "encounters", "operator": "lte", "value": 0}
            ]
        }
        result = apply_filters(patients, spec)
        assert len(result) == 1
        assert result[0]["id"] == "p3"

    def test_gte_two_encounters(self, patients):
        spec = {
            "filters": [
                {"type": "resource_count", "resource": "encounters", "operator": "gte", "value": 2}
            ]
        }
        result = apply_filters(patients, spec)
        assert len(result) == 1
        assert result[0]["id"] == "p2"


class TestObservationValue:
    def test_hba1c_above_7(self, patients):
        spec = {
            "filters": [
                {
                    "type": "observation_value",
                    "observation_display": "hemoglobin a1c",
                    "operator": "gt",
                    "value": 7.0,
                }
            ]
        }
        result = apply_filters(patients, spec)
        assert len(result) == 2
        assert {p["id"] for p in result} == {"p1", "p2"}

    def test_hba1c_above_8(self, patients):
        spec = {
            "filters": [
                {
                    "type": "observation_value",
                    "observation_display": "hemoglobin a1c",
                    "operator": "gt",
                    "value": 8.0,
                }
            ]
        }
        result = apply_filters(patients, spec)
        assert len(result) == 1
        assert result[0]["id"] == "p2"

    def test_bmi_below_25(self, patients):
        spec = {
            "filters": [
                {
                    "type": "observation_value",
                    "observation_display": "body mass index",
                    "operator": "lt",
                    "value": 25.0,
                }
            ]
        }
        result = apply_filters(patients, spec)
        assert len(result) == 1
        assert result[0]["id"] == "p3"

    def test_obese_bmi_gte_30(self, patients):
        spec = {
            "filters": [
                {
                    "type": "observation_value",
                    "observation_display": "body mass index",
                    "operator": "gte",
                    "value": 30.0,
                }
            ]
        }
        result = apply_filters(patients, spec)
        assert len(result) == 1
        assert result[0]["id"] == "p2"


class TestDemographic:
    def test_gender_female(self, patients):
        spec = {
            "filters": [
                {"type": "demographic", "field": "gender", "operator": "equals", "value": "female"}
            ]
        }
        result = apply_filters(patients, spec)
        assert len(result) == 2
        assert {p["id"] for p in result} == {"p1", "p3"}

    def test_gender_male(self, patients):
        spec = {
            "filters": [
                {"type": "demographic", "field": "gender", "operator": "equals", "value": "male"}
            ]
        }
        result = apply_filters(patients, spec)
        assert len(result) == 1
        assert result[0]["id"] == "p2"


class TestLogic:
    def test_and_logic(self, patients):
        spec = {
            "logic": "AND",
            "filters": [
                {
                    "type": "resource_match",
                    "resource": "conditions",
                    "field": "display",
                    "operator": "contains",
                    "value": "diabetes",
                },
                {
                    "type": "observation_value",
                    "observation_display": "hemoglobin a1c",
                    "operator": "gt",
                    "value": 8.0,
                },
            ],
        }
        result = apply_filters(patients, spec)
        assert len(result) == 1
        assert result[0]["id"] == "p2"

    def test_or_logic(self, patients):
        spec = {
            "logic": "OR",
            "filters": [
                {
                    "type": "resource_match",
                    "resource": "conditions",
                    "field": "display",
                    "operator": "contains",
                    "value": "diabetes",
                },
                {"type": "demographic", "field": "gender", "operator": "equals", "value": "female"},
            ],
        }
        result = apply_filters(patients, spec)
        assert len(result) == 3  # all match at least one

    def test_empty_filters_returns_all(self, patients):
        result = apply_filters(patients, {"filters": []})
        assert len(result) == 3

    def test_unknown_filter_type_skipped(self, patients):
        spec = {"filters": [{"type": "unsupported_type", "value": "x"}]}
        result = apply_filters(patients, spec)
        assert result == []
