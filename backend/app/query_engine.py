"""
query_engine.py — executes structured filter specs against normalised patient records.

The LLM produces a filter spec (JSON); this module applies it in pure Python.
Keeping filter execution deterministic means the LLM can't hallucinate results —
it only decides *what* to look for, not *which patients* match.

Filter spec schema:
{
  "filters": [
    // Match a string field within a resource list
    {"type": "resource_match",
     "resource": "conditions|medications|encounters|observations",
     "field": "display|status|code",
     "operator": "contains|equals|starts_with",
     "value": "string"},

    // Compare the COUNT of items in a resource list
    {"type": "resource_count",
     "resource": "conditions|medications|encounters|observations",
     "operator": "gt|lt|gte|lte|eq",
     "value": <number>},

    // Compare a numeric observation value (finds observations whose display
    // contains observation_display, then checks the value)
    {"type": "observation_value",
     "observation_display": "<substring to match>",
     "operator": "gt|lt|gte|lte|eq",
     "value": <number>},

    // Match top-level patient demographics (gender, dob)
    {"type": "demographic",
     "field": "gender|dob",
     "operator": "equals|contains",
     "value": "string"}
  ],
  "logic": "AND|OR"   // default AND
}
"""

from __future__ import annotations


def apply_filters(patients: list[dict], filter_spec: dict) -> list[dict]:
    """Return the subset of patients that match the filter spec."""
    filters = filter_spec.get("filters", [])
    logic = filter_spec.get("logic", "AND").upper()

    if not filters:
        return patients

    results = []
    for patient in patients:
        matches = [_apply_one(patient, f) for f in filters]
        if logic == "OR":
            if any(matches):
                results.append(patient)
        else:  # AND
            if all(matches):
                results.append(patient)
    return results


def _apply_one(patient: dict, f: dict) -> bool:
    ftype = f.get("type", "resource_match")

    if ftype == "resource_match":
        return _resource_match(patient, f)
    if ftype == "resource_count":
        return _resource_count(patient, f)
    if ftype == "observation_value":
        return _observation_value(patient, f)
    if ftype == "demographic":
        return _demographic(patient, f)
    return False


def _resource_match(patient: dict, f: dict) -> bool:
    resource_list = patient.get(f.get("resource", ""), [])
    field = f.get("field", "display")
    operator = f.get("operator", "contains").lower()
    target = str(f.get("value", "")).lower()

    for item in resource_list:
        raw = item.get(field)
        if raw is None:
            continue
        val = str(raw).lower()
        if operator == "contains" and target in val:
            return True
        if operator == "equals" and val == target:
            return True
        if operator == "starts_with" and val.startswith(target):
            return True
    return False


def _resource_count(patient: dict, f: dict) -> bool:
    resource_list = patient.get(f.get("resource", ""), [])
    count = len(resource_list)
    operator = f.get("operator", "gt").lower()
    target = int(f.get("value", 0))
    return _compare(count, operator, target)


def _observation_value(patient: dict, f: dict) -> bool:
    obs_display = str(f.get("observation_display", "")).lower()
    operator = f.get("operator", "gt").lower()
    target = float(f.get("value", 0))

    for obs in patient.get("observations", []):
        display = str(obs.get("display", "")).lower()
        if obs_display and obs_display not in display:
            continue
        raw_value = obs.get("value")
        if isinstance(raw_value, (int, float)):
            if _compare(float(raw_value), operator, target):
                return True
    return False


def _demographic(patient: dict, f: dict) -> bool:
    field = f.get("field", "gender")
    operator = f.get("operator", "equals").lower()
    target = str(f.get("value", "")).lower()
    val = str(patient.get(field, "")).lower()

    if operator == "equals":
        return val == target
    if operator == "contains":
        return target in val
    return False


def _compare(actual, operator: str, target) -> bool:
    if operator in ("gt", ">"):
        return actual > target
    if operator in ("lt", "<"):
        return actual < target
    if operator in ("gte", ">="):
        return actual >= target
    if operator in ("lte", "<="):
        return actual <= target
    if operator in ("eq", "equals", "="):
        return actual == target
    return False
