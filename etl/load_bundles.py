"""
load_bundles.py — uploads Synthea FHIR R4 transaction bundles to HAPI FHIR.

Usage:
    python load_bundles.py --input-dir ../synthea-output/fhir \
                           --fhir-base http://localhost:8080/fhir

Design: Synthea emits "transaction" bundles which are posted to the FHIR base
URL (not a resource-typed path). HAPI resolves all intra-bundle references
atomically, so resource ordering doesn't matter.

hospitalInformation*.json and practitionerInformation*.json are skipped —
they register Org/Practitioner resources that cause 409 conflicts on re-runs.
"""

import argparse
import json
import sys
import time
from pathlib import Path

import requests
from rich.console import Console
from rich.progress import BarColumn, Progress, SpinnerColumn, TaskProgressColumn, TextColumn

console = Console()

SKIP_PREFIXES = ("hospitalInformation", "practitionerInformation")


def wait_for_server(base_url: str, timeout: int = 180) -> None:
    console.print(f"[cyan]Waiting for HAPI FHIR at {base_url}/metadata ...[/cyan]")
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = requests.get(f"{base_url}/metadata", timeout=5)
            if r.status_code == 200:
                console.print("[green]HAPI FHIR is ready.[/green]")
                return
        except requests.exceptions.ConnectionError:
            pass
        time.sleep(3)
    console.print("[red]Timed out waiting for HAPI FHIR.[/red]")
    sys.exit(1)


def post_bundle(base_url: str, bundle: dict, filename: str, retries: int = 3) -> dict:
    for attempt in range(1, retries + 1):
        try:
            r = requests.post(
                base_url,
                json=bundle,
                headers={"Content-Type": "application/fhir+json"},
                timeout=60,
            )
            if r.status_code in (200, 201):
                return r.json()
            console.print(f"[yellow]  Attempt {attempt}: HTTP {r.status_code} for {filename}[/yellow]")
            if attempt < retries:
                time.sleep(2 ** attempt)
        except requests.exceptions.RequestException as exc:
            console.print(f"[yellow]  Attempt {attempt}: {exc}[/yellow]")
            if attempt < retries:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"Failed to upload {filename} after {retries} attempts")


def extract_patient_id(response_bundle: dict) -> str | None:
    for entry in response_bundle.get("entry", []):
        loc = entry.get("response", {}).get("location", "")
        if loc.startswith("Patient/"):
            return loc.split("/")[1].split("/_")[0]
    return None


def load_bundles(input_dir: Path, base_url: str) -> None:
    bundle_files = sorted(
        f for f in input_dir.glob("*.json")
        if not any(f.name.startswith(p) for p in SKIP_PREFIXES)
    )
    if not bundle_files:
        console.print(f"[red]No bundle JSON files found in {input_dir}[/red]")
        sys.exit(1)

    console.print(f"[bold]Found {len(bundle_files)} bundle(s).[/bold]")
    wait_for_server(base_url)

    success, failed = 0, []

    with Progress(
        SpinnerColumn(), TextColumn("{task.description}"),
        BarColumn(), TaskProgressColumn(), console=console,
    ) as progress:
        task = progress.add_task("Uploading...", total=len(bundle_files))

        for f in bundle_files:
            progress.update(task, description=f"Uploading {f.name}")
            try:
                bundle = json.loads(f.read_text(encoding="utf-8"))
                if bundle.get("resourceType") != "Bundle":
                    console.print(f"[yellow]  Skipping {f.name}: not a Bundle[/yellow]")
                    progress.advance(task)
                    continue
                resp = post_bundle(base_url, bundle, f.name)
                pid = extract_patient_id(resp)
                console.print(
                    f"[green]  OK[/green] {f.name}"
                    + (f" -> Patient/{pid}" if pid else "")
                )
                success += 1
            except Exception as exc:
                console.print(f"[red]  FAILED {f.name}: {exc}[/red]")
                failed.append(f.name)
            finally:
                progress.advance(task)

    console.print(f"\n[bold green]{success} bundle(s) loaded.[/bold green]")
    if failed:
        console.print(f"[bold red]{len(failed)} failed:[/bold red] {', '.join(failed)}")
        sys.exit(1)


def verify(base_url: str) -> None:
    r = requests.get(
        f"{base_url}/Patient",
        headers={"Accept": "application/fhir+json"},
        params={"_summary": "count"},
        timeout=15,
    )
    r.raise_for_status()
    total = r.json().get("total", "?")
    console.print(f"\n[bold cyan]Server reports {total} Patient resource(s).[/bold cyan]")

    r2 = requests.get(
        f"{base_url}/Patient",
        headers={"Accept": "application/fhir+json"},
        params={"_count": 1},
        timeout=15,
    )
    entries = r2.json().get("entry", [])
    if entries:
        p = entries[0]["resource"]
        name = p.get("name", [{}])[0]
        console.print(
            f"Sample: {' '.join(name.get('given', []))} {name.get('family', '')} "
            f"| DOB {p.get('birthDate', '?')} | ID {p.get('id', '?')}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Load Synthea bundles into HAPI FHIR")
    parser.add_argument("--input-dir", required=True)
    parser.add_argument("--fhir-base", default="http://localhost:8080/fhir")
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()

    input_dir = Path(args.input_dir)
    if not args.verify_only:
        if not input_dir.is_dir():
            console.print(f"[red]Directory not found: {input_dir}[/red]")
            sys.exit(1)
        load_bundles(input_dir, args.fhir_base)

    verify(args.fhir_base)


if __name__ == "__main__":
    main()
