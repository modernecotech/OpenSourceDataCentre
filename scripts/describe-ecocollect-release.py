"""Bind one accepted dossier and one restored public service to their CI run."""

import argparse
from hashlib import file_digest
import json
import subprocess
from pathlib import Path

from execution_receipts import read_receipt
from public_image import config_sha256


PROFILE_DIR = Path(__file__).resolve().parents[1] / "examples/developer-platform/ecocollect-public"


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def describe(eco, dossier, recovery, image_archive, ci_run):
    replay_path = dossier / "execution-receipt.json"
    recovery_path = recovery / "service-recovery.json"
    reference_path = eco / "data/baghdad/reference-run.json"
    reference = json.loads(reference_path.read_bytes())
    replay = read_receipt(replay_path)
    restore = read_receipt(recovery_path)
    bundle = digest(dossier / "bundle.json")
    required_checks = {"api_matches_accepted_dossier", "byte_identical_case_page",
                       "postgres_restore_in_fresh_volume", "byte_identical_api_response",
                       "service_identity_read_verified", "service_identity_write_denied",
                       "source_reader_credential_rejected", "source_removed_before_restore"}
    revision = subprocess.check_output(["git", "-C", eco, "rev-parse", "HEAD"], text=True).strip()
    if not (
        restore["bundle_sha256"] == replay["accepted_bundle_sha256"] == reference["bundle_sha256"] == bundle
        and replay["outputs"]["bundle.json"] == bundle
        and replay["accepted_reference_sha256"] == digest(reference_path)
        and restore["ecocollect_revision"] == replay["ecocollect_revision"] == revision
        and replay["ecocollect_worktree_clean"] and restore["osdc_worktree_clean"]
        and {"accepted_baseline", "companion_revisions", "public_contracts",
             "dossier_and_restore_integrity"}.issubset(replay["checks"])
        and all(value == "passed" for value in replay["checks"].values())
        and required_checks.issubset(restore["checks"])
        and restore["compose_profile_sha256"] == digest(PROFILE_DIR / "compose.yaml")
        and restore["ecocollect_image_config_sha256"] == config_sha256(image_archive, "ecocollect-public:" + revision)
        and restore["backup_sha256"] == digest(recovery / "baghdad-postgres.dump")
    ):
        raise ValueError("release inputs do not identify the same accepted, restored service")

    return {
        "schema": "osdc.ecocollect-public-release.v1",
        "api_schema": "ecocollect.baghdad-public-service.v1",
        "case_id": reference["case_id"], "bundle_sha256": bundle,
        "application_revision": restore["ecocollect_revision"],
        "application_image_id": restore["ecocollect_image_id"],
        "application_config_sha256": restore["ecocollect_image_config_sha256"],
        "application_archive_sha256": digest(image_archive),
        "deployment_revision": restore["osdc_revision"],
        "compose_profile_sha256": restore["compose_profile_sha256"],
        "execution_receipt_sha256": digest(replay_path),
        "recovery_receipt_sha256": digest(recovery_path),
        "backup_sha256": restore["backup_sha256"],
        "api_response_sha256": restore["api_response_sha256"],
        "case_page_sha256": restore["case_page_sha256"],
        "ci_run": ci_run,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("eco", "dossier", "recovery", "image-archive", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--ci-run", required=True)
    args = parser.parse_args()
    descriptor = describe(args.eco, args.dossier, args.recovery, args.image_archive, args.ci_run)
    with args.output.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(descriptor, indent=2) + "\n")
