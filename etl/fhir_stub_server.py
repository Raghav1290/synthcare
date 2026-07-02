"""
fhir_stub_server.py — lightweight FHIR R4 development server.

Speaks the same REST API as HAPI FHIR so the Flask backend needs zero changes.
Uses SQLite for storage. NOT production-grade: no auth, no FHIR validation,
no full search parameter support.  Replace with hapiproject/hapi Docker image
for any real deployment (docker-compose.yml already contains that config).

Run:  python fhir_stub_server.py
      python fhir_stub_server.py --port 8080 --db fhir.db
"""

import argparse
import json
import sqlite3
import uuid as _uuid
from contextlib import contextmanager
from pathlib import Path

from flask import Flask, g, jsonify, request

app = Flask(__name__)
DB_PATH = "fhir_stub.db"


# ── Database helpers ──────────────────────────────────────────────────────────

def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DB_PATH"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("""
            CREATE TABLE IF NOT EXISTS resources (
                resource_type TEXT NOT NULL,
                resource_id   TEXT NOT NULL,
                data          TEXT NOT NULL,
                PRIMARY KEY (resource_type, resource_id)
            )
        """)
        g.db.execute("""
            CREATE TABLE IF NOT EXISTS ref_map (
                full_url      TEXT PRIMARY KEY,
                resource_type TEXT NOT NULL,
                resource_id   TEXT NOT NULL
            )
        """)
        g.db.commit()
    return g.db


@app.teardown_appcontext
def close_db(exc=None):
    db = g.pop("db", None)
    if db:
        db.close()


# ── FHIR endpoints ────────────────────────────────────────────────────────────

@app.get("/fhir/metadata")
def metadata():
    return jsonify({
        "resourceType": "CapabilityStatement",
        "status": "active",
        "fhirVersion": "4.0.1",
        "format": ["application/fhir+json"],
        "rest": [{"mode": "server"}],
    })


@app.post("/fhir")
def transaction():
    """
    Process a FHIR R4 transaction bundle.

    Two-pass algorithm:
      Pass 1 — assign IDs and build fullUrl→ID map.
      Pass 2 — resolve all urn:uuid: cross-references before storing.
    This mirrors what HAPI FHIR does internally.
    """
    bundle = request.get_json(force=True)
    entries = bundle.get("entry", [])
    db = get_db()

    # Pass 1: assign IDs
    id_map: dict[str, tuple[str, str]] = {}  # fullUrl → (resource_type, resource_id)
    for entry in entries:
        resource = entry.get("resource", {})
        rtype = resource.get("resourceType", "")
        rid = resource.get("id") or str(_uuid.uuid4())
        resource["id"] = rid
        full_url = entry.get("fullUrl", "")
        if full_url:
            id_map[full_url] = (rtype, rid)

    def resolve_ref(ref_str: str) -> str:
        if ref_str in id_map:
            rtype, rid = id_map[ref_str]
            return f"{rtype}/{rid}"
        return ref_str

    def resolve_resource(obj):
        """Recursively resolve urn:uuid: references in a resource dict."""
        if isinstance(obj, dict):
            if "reference" in obj and isinstance(obj["reference"], str):
                obj["reference"] = resolve_ref(obj["reference"])
            for v in obj.values():
                resolve_resource(v)
        elif isinstance(obj, list):
            for item in obj:
                resolve_resource(item)

    # Pass 2: resolve and store
    response_entries = []
    for entry in entries:
        resource = entry.get("resource", {})
        resolve_resource(resource)
        rtype = resource["resourceType"]
        rid = resource["id"]
        db.execute(
            "INSERT OR REPLACE INTO resources (resource_type, resource_id, data) VALUES (?, ?, ?)",
            (rtype, rid, json.dumps(resource)),
        )
        full_url = entry.get("fullUrl", "")
        if full_url:
            db.execute(
                "INSERT OR REPLACE INTO ref_map (full_url, resource_type, resource_id) VALUES (?, ?, ?)",
                (full_url, rtype, rid),
            )
        response_entries.append({
            "response": {"status": "201 Created", "location": f"{rtype}/{rid}/_history/1"},
        })

    db.commit()
    return jsonify({
        "resourceType": "Bundle",
        "type": "transaction-response",
        "entry": response_entries,
    }), 200


@app.get("/fhir/<resource_type>")
def search(resource_type: str):
    """FHIR search — supports patient/subject filter, name filter, _count, _getpagesoffset."""
    db = get_db()
    rows = db.execute(
        "SELECT data FROM resources WHERE resource_type = ?", (resource_type,)
    ).fetchall()
    resources = [json.loads(r["data"]) for r in rows]

    # patient / subject filter
    patient_id = request.args.get("patient") or request.args.get("subject")
    if patient_id:
        resources = [r for r in resources if _matches_patient(r, patient_id)]

    # name filter (Patient search only)
    name_q = request.args.get("name", "").lower()
    if name_q:
        resources = [r for r in resources if _matches_name(r, name_q)]

    total = len(resources)
    count = int(request.args.get("_count", 20))
    offset = int(request.args.get("_getpagesoffset", 0))
    page = resources[offset: offset + count]

    return jsonify({
        "resourceType": "Bundle",
        "type": "searchset",
        "total": total,
        "entry": [{"resource": r} for r in page],
    })


@app.get("/fhir/<resource_type>/<resource_id>")
def get_resource(resource_type: str, resource_id: str):
    db = get_db()
    row = db.execute(
        "SELECT data FROM resources WHERE resource_type = ? AND resource_id = ?",
        (resource_type, resource_id),
    ).fetchone()
    if not row:
        return jsonify({
            "resourceType": "OperationOutcome",
            "issue": [{"severity": "error", "code": "not-found",
                       "diagnostics": f"{resource_type}/{resource_id} not found"}],
        }), 404
    return jsonify(json.loads(row["data"]))


# ── Search helpers ────────────────────────────────────────────────────────────

def _matches_patient(resource: dict, patient_id: str) -> bool:
    """Check if a resource belongs to the given patient ID."""
    for field in ("subject", "patient"):
        ref = resource.get(field)
        if isinstance(ref, dict):
            ref_val = ref.get("reference", "")
            # Accept "Patient/ID" or bare "ID"
            if ref_val == f"Patient/{patient_id}" or ref_val == patient_id:
                return True
    return False


def _matches_name(resource: dict, query: str) -> bool:
    for name_obj in resource.get("name", []):
        family = name_obj.get("family", "").lower()
        given = " ".join(name_obj.get("given", [])).lower()
        if query in family or query in given:
            return True
    return False


# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Minimal FHIR R4 dev server")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--db", default="fhir_stub.db")
    args = parser.parse_args()
    app.config["DB_PATH"] = args.db
    print(f"Starting FHIR stub server on http://localhost:{args.port}/fhir")
    print(f"Database: {Path(args.db).resolve()}")
    app.run(host="0.0.0.0", port=args.port, debug=False)


if __name__ == "__main__":
    main()
