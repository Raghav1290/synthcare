"""
normalizer.py — converts raw FHIR R4 resources into a flat internal schema.

Design choice: we flatten FHIR's deeply nested coding arrays into single
display strings and ISO dates, making the data easy to template in the LLM
prompt (Phase 2) and easy to filter in the NL query endpoint.
"""

from __future__ import annotations

# ── Patient ──────────────────────────────────────────────────────────────────


def normalize_patient(resource: dict) -> dict:
    name_obj = resource.get("name", [{}])[0]
    given = " ".join(name_obj.get("given", []))
    family = name_obj.get("family", "")

    address_obj = resource.get("address", [{}])[0]

    return {
        "id": resource.get("id", ""),
        "name": f"{given} {family}".strip(),
        "given_name": given,
        "family_name": family,
        "dob": resource.get("birthDate"),
        "gender": resource.get("gender"),
        "address": _format_address(address_obj),
        "phone": _extract_phone(resource.get("telecom", [])),
        "deceased": resource.get("deceasedDateTime") or resource.get("deceasedBoolean"),
        "language": _extract_language(resource.get("communication", [])),
        "conditions": [],
        "medications": [],
        "encounters": [],
        "observations": [],
    }


def _format_address(addr: dict) -> str | None:
    if not addr:
        return None
    parts = list(addr.get("line", []))
    for key in ("city", "state", "postalCode", "country"):
        if addr.get(key):
            parts.append(addr[key])
    return ", ".join(parts) if parts else None


def _extract_phone(telecom: list) -> str | None:
    for t in telecom:
        if t.get("system") == "phone":
            return t.get("value")
    return None


def _extract_language(communications: list) -> str | None:
    for c in communications:
        lang = c.get("language", {})
        codings = lang.get("coding", [])
        if codings:
            return codings[0].get("code")
        if lang.get("text"):
            return lang["text"]
    return None


# ── Condition ─────────────────────────────────────────────────────────────────


def normalize_condition(resource: dict) -> dict:
    code_obj = resource.get("code", {})
    coding = code_obj.get("coding", [{}])[0]

    onset = resource.get("onsetDateTime") or _period_start(resource.get("onsetPeriod"))
    abatement = resource.get("abatementDateTime") or _period_start(resource.get("abatementPeriod"))

    clinical = resource.get("clinicalStatus", {})
    status_coding = clinical.get("coding", [{}])[0]

    return {
        "id": resource.get("id", ""),
        "code": coding.get("code"),
        "system": coding.get("system"),
        "display": coding.get("display") or code_obj.get("text"),
        "status": status_coding.get("code"),
        "onset": onset,
        "abatement": abatement,
        "recorded": resource.get("recordedDate"),
    }


# ── MedicationRequest ─────────────────────────────────────────────────────────


def normalize_medication_request(resource: dict) -> dict:
    med = resource.get("medicationCodeableConcept", {})
    coding = med.get("coding", [{}])[0]

    return {
        "id": resource.get("id", ""),
        "code": coding.get("code"),
        "system": coding.get("system"),
        "display": coding.get("display") or med.get("text"),
        "status": resource.get("status"),
        "intent": resource.get("intent"),
        "authored": resource.get("authoredOn"),
        "dosage": _extract_dosage(resource.get("dosageInstruction", [])),
    }


def _extract_dosage(dosage_list: list) -> str | None:
    if not dosage_list:
        return None
    d = dosage_list[0]
    return d.get("text") or d.get("patientInstruction")


# ── Encounter ─────────────────────────────────────────────────────────────────


def normalize_encounter(resource: dict) -> dict:
    type_list = resource.get("type", [])
    type_display = None
    if type_list:
        type_codings = type_list[0].get("coding", [])
        type_display = type_codings[0].get("display") if type_codings else type_list[0].get("text")

    class_obj = resource.get("class", {})

    period = resource.get("period", {})

    return {
        "id": resource.get("id", ""),
        "status": resource.get("status"),
        "class": class_obj.get("code") if isinstance(class_obj, dict) else str(class_obj),
        "type": type_display,
        "start": period.get("start"),
        "end": period.get("end"),
        "reason": _extract_reason(resource.get("reasonCode", [])),
    }


def _extract_reason(reason_list: list) -> str | None:
    if not reason_list:
        return None
    codings = reason_list[0].get("coding", [])
    if codings:
        return codings[0].get("display")
    return reason_list[0].get("text")


# ── Observation ───────────────────────────────────────────────────────────────


def normalize_observation(resource: dict) -> dict:
    code_obj = resource.get("code", {})
    coding = code_obj.get("coding", [{}])[0]

    value, unit = _extract_value(resource)

    categories = resource.get("category", [])
    category = None
    if categories:
        cat_codings = categories[0].get("coding", [])
        if cat_codings:
            category = cat_codings[0].get("code")

    effective = resource.get("effectiveDateTime") or _period_start(resource.get("effectivePeriod"))

    return {
        "id": resource.get("id", ""),
        "code": coding.get("code"),
        "system": coding.get("system"),
        "display": coding.get("display") or code_obj.get("text"),
        "status": resource.get("status"),
        "effective": effective,
        "value": value,
        "unit": unit,
        "category": category,
    }


def _extract_value(resource: dict):
    """Return (value, unit) from whichever value[x] variant is present."""
    if "valueQuantity" in resource:
        vq = resource["valueQuantity"]
        return vq.get("value"), vq.get("unit") or vq.get("code")

    if "valueString" in resource:
        return resource["valueString"], None

    if "valueCodeableConcept" in resource:
        vcc = resource["valueCodeableConcept"]
        codings = vcc.get("coding", [])
        val = codings[0].get("display") if codings else vcc.get("text")
        return val, None

    if "component" in resource:
        components = []
        for comp in resource["component"]:
            comp_coding = comp.get("code", {}).get("coding", [{}])[0]
            comp_vq = comp.get("valueQuantity", {})
            components.append(
                {
                    "display": comp_coding.get("display"),
                    "value": comp_vq.get("value"),
                    "unit": comp_vq.get("unit"),
                }
            )
        return components, None

    return None, None


# ── Helpers ───────────────────────────────────────────────────────────────────


def _period_start(period: dict | None) -> str | None:
    if not period:
        return None
    return period.get("start")
