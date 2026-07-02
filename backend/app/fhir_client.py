import requests
from flask import current_app


class FHIRClient:
    """Thin wrapper around the HAPI FHIR REST API."""

    HEADERS = {
        "Accept": "application/fhir+json",
        "Content-Type": "application/fhir+json",
    }

    def __init__(self, base_url: str, timeout: int = 15):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def search(self, resource_type: str, params: dict | None = None) -> dict:
        r = requests.get(
            f"{self.base_url}/{resource_type}",
            headers=self.HEADERS,
            params=params,
            timeout=self.timeout,
        )
        r.raise_for_status()
        return r.json()

    def get(self, resource_type: str, resource_id: str) -> dict:
        r = requests.get(
            f"{self.base_url}/{resource_type}/{resource_id}",
            headers=self.HEADERS,
            timeout=self.timeout,
        )
        r.raise_for_status()
        return r.json()

    def post_bundle(self, bundle: dict) -> dict:
        r = requests.post(
            self.base_url,
            json=bundle,
            headers=self.HEADERS,
            timeout=60,
        )
        r.raise_for_status()
        return r.json()


def get_fhir_client() -> FHIRClient:
    return FHIRClient(
        base_url=current_app.config["FHIR_BASE_URL"],
        timeout=current_app.config["FHIR_TIMEOUT"],
    )
