#!/usr/bin/env python3
"""Rehearse the Baghdad API locally or restore its recorded backup on a clean host."""

import argparse
from datetime import datetime, timezone
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import secrets
import subprocess
import tempfile
import time
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener


from public_image import config_sha256


ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / "examples/developer-platform/ecocollect-public/compose.yaml"
ADMIN = ("-h", "127.0.0.1", "-U", "ecocollect_owner", "-d", "ecocollect")
READER = ("-h", "127.0.0.1", "-U", "ecocollect_reader", "-d", "ecocollect")
PSQL = ("psql", "-XAt", "-v", "ON_ERROR_STOP=1", "-v", "VERBOSITY=verbose")
HTTP = build_opener(ProxyHandler({}))


def command(*args, **kwargs):
    return subprocess.run(args, check=True, timeout=180, **kwargs).stdout


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def wait_for(probe, label):
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        try:
            return probe()
        except (URLError, OSError, subprocess.CalledProcessError):
            time.sleep(0.5)
    raise RuntimeError(f"{label} did not become ready")


class Stack:
    def __init__(self, name, image, storage):
        self.name = name
        self.reader = secrets.token_hex(32)
        self.admin_file = storage / "admin"
        reader_file = storage / "reader"
        storage.mkdir(mode=0o700)
        for path, value in ((self.admin_file, secrets.token_hex(32)), (reader_file, self.reader)):
            path.write_text(value + "\n", encoding="ascii")
            path.chmod(0o444)
        self.env = {
            **os.environ,
            "ECOCOLLECT_IMAGE": image,
            "OSDC_PUBLIC_PORT": "0",
            "OSDC_ADMIN_PASSWORD_FILE": str(self.admin_file),
            "OSDC_READER_PASSWORD_FILE": str(reader_file),
        }
        self.base = ("docker", "compose", "-p", name, "-f", str(PROFILE))
        self.started = False

    def run(self, *args, **kwargs):
        return command(*self.base, *args, env=self.env, **kwargs)

    def start_database(self):
        self.started = True
        self.run("up", "-d", "db", stdout=subprocess.DEVNULL)
        wait_for(
            lambda: self.run("exec", "-T", "db", "pg_isready", *ADMIN, "-q",
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL),
            f"{self.name} PostgreSQL",
        )

    def owner(self, *args, **kwargs):
        return self.run(
            "exec", "-T", "db", "sh", "-ec",
            'export PGPASSWORD="$(cat /run/secrets/admin_password)"; exec "$@"', "db-owner",
            *args, **kwargs,
        )

    def load(self, dossier):
        self.run(
            "run", "-T", "--rm", "--no-deps",
            "-e", "DB_USER=ecocollect_owner", "-e", "DB_PASSWORD_FILE=/run/loader-password",
            "-v", f"{self.admin_file}:/run/loader-password:ro",
            "-v", f"{dossier}:/dossier:ro", "api", "load", "/dossier",
        )

    def provision_reader(self):
        sql = f"""
            BEGIN;
            CREATE ROLE ecocollect_reader LOGIN PASSWORD '{self.reader}';
            REVOKE CONNECT ON DATABASE ecocollect FROM PUBLIC;
            GRANT CONNECT ON DATABASE ecocollect TO ecocollect_reader;
            REVOKE ALL ON SCHEMA evidence FROM PUBLIC;
            GRANT USAGE ON SCHEMA evidence TO ecocollect_reader;
            GRANT SELECT ON evidence.baghdad_snapshot TO ecocollect_reader;
            COMMIT;
        """
        self.owner(*PSQL, *ADMIN, input=sql, text=True, stdout=subprocess.DEVNULL)

    def reader_query(self, password, sql):
        return subprocess.run(
            (*self.base, "exec", "-T", "db", "sh", "-ec",
             'IFS= read -r PGPASSWORD; export PGPASSWORD; exec "$@"', "db-reader",
             *PSQL, *READER, "-c", sql),
            env=self.env, input=password + "\n", text=True, capture_output=True, timeout=30,
        )

    def start_api(self, bundle_sha256):
        self.run("up", "-d", "--no-deps", "api", stdout=subprocess.DEVNULL)
        address = self.run("port", "api", "8080", text=True, stdout=subprocess.PIPE).strip()
        host, _, port = address.partition(":")
        if host != "127.0.0.1" or not port.isdigit():
            raise ValueError("expected a loopback-only API port")
        self.api_url = f"http://{address}"

        health = json.loads(wait_for(lambda: self.get("/healthz"), f"{self.name} API"))
        if health != {"status": "ready", "bundle_sha256": bundle_sha256}:
            raise ValueError("API is serving an unexpected evidence bundle")
        return self.get("/api/v1/baghdad/evidence")

    def get(self, path):
        with HTTP.open(self.api_url + path, timeout=3) as response:
            return response.read()

    def verify_reader(self, bundle_sha256):
        read = self.reader_query(self.reader, "SELECT bundle_sha256 FROM evidence.baghdad_snapshot")
        if read.returncode != 0 or read.stdout.strip() != bundle_sha256:
            raise ValueError("the service identity could not read the expected snapshot")
        update = self.reader_query(
            self.reader, "BEGIN; UPDATE evidence.baghdad_snapshot SET payload = payload WHERE false; ROLLBACK;"
        )
        if update.returncode == 0 or "42501" not in update.stderr:
            raise ValueError("expected PostgreSQL to deny writes by the service identity")

    def close(self):
        if self.started:
            self.run("down", "--volumes", stdout=subprocess.DEVNULL)
            self.started = False


def runtime_metadata(image):
    endpoint = os.environ.get("DOCKER_HOST")
    if os.environ.get("DOCKER_CONTEXT") or not endpoint:
        endpoint = command(
            "docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}",
            text=True, stdout=subprocess.PIPE,
        ).strip()
    if not endpoint.startswith(("unix://", "npipe://")):
        raise ValueError("run recovery on the host that owns the Docker Engine")
    osdc_revision = command("git", "rev-parse", "HEAD", cwd=ROOT, text=True, stdout=subprocess.PIPE).strip()
    osdc_clean = not command("git", "status", "--porcelain", cwd=ROOT, text=True, stdout=subprocess.PIPE).strip()
    docker_version = command("docker", "version", "--format", "{{.Server.Version}}",
                             text=True, stdout=subprocess.PIPE).strip()
    compose_version = command("docker", "compose", "version", "--short",
                              text=True, stdout=subprocess.PIPE).strip()
    engine_id = command("docker", "info", "--format", "{{.ID}}", text=True, stdout=subprocess.PIPE).strip()
    if not engine_id:
        raise ValueError("expected a Docker Engine identity")
    boot_id = Path("/proc/sys/kernel/random/boot_id")
    image_info = json.loads(command("docker", "image", "inspect", image, text=True, stdout=subprocess.PIPE))[0]
    # Engine versions may expose either a manifest or configuration as image ID.
    tags = image_info.get("RepoTags") or []
    tag = image if image in tags else next(iter(tags), None)
    with tempfile.TemporaryDirectory(prefix="ecocollect-image-") as temp:
        archive = Path(temp) / "image.tar"
        command("docker", "image", "save", "-o", str(archive), tag or image)
        configuration = config_sha256(archive, tag)
    return {
        "ecocollect_image_config_sha256": configuration,
        "osdc_revision": osdc_revision,
        "osdc_worktree_clean": osdc_clean,
        "ecocollect_image_id": image_info["Id"],
        "ecocollect_revision": (image_info["Config"].get("Labels") or {}).get("org.opencontainers.image.revision"),
        "docker_engine_version": docker_version,
        "docker_compose_version": compose_version,
        "compose_profile_sha256": digest(PROFILE),
        "host": {
            "boot_sha256": digest(boot_id) if boot_id.is_file() else None,
            "engine_sha256": sha256(engine_id.encode("utf-8")).hexdigest(),
        },
    }


def restore_snapshot(stack, archive, bundle_sha256):
    started = time.monotonic()
    stack.start_database()
    with archive.open("rb") as stream:
        stack.owner("pg_restore", *ADMIN, "--single-transaction", "--no-owner", "--no-acl", stdin=stream)
    stack.provision_reader()
    response = stack.start_api(bundle_sha256)
    elapsed = round(time.monotonic() - started, 3)
    stack.verify_reader(bundle_sha256)
    postgres_version = stack.owner("pg_restore", "--version", text=True, stdout=subprocess.PIPE).strip()
    return response, elapsed, postgres_version


def check_api_payload(response, dossier, bundle_sha256):
    expected = {
        "schema": "ecocollect.baghdad-public-service.v1",
        "data_class": "public",
        "bundle_sha256": bundle_sha256,
    }
    for name, path in (
        ("municipal_baseline", "municipal-baseline.json"),
        ("geography_release", "geo/geo-release.json"),
        ("civic_work_review", "civic-work-review.json"),
        ("public_case_leads", "public-case-leads.json"),
    ):
        expected[name] = json.loads((dossier / path).read_text(encoding="utf-8"))
    if json.loads(response) != expected:
        raise ValueError("public API content differs from the accepted dossier")


def rehearse(dossier, image, output, check_case_page=False):
    runtime = runtime_metadata(image)
    bundle_sha256 = digest(dossier / "bundle.json")
    name = f"ecocollect-{secrets.token_hex(6)}"

    with tempfile.TemporaryDirectory(prefix=".osdc-ecocollect-", dir=output.parent) as temp:
        scratch = Path(temp)
        evidence = scratch / "evidence"
        evidence.mkdir()
        source = Stack(f"{name}-source", image, scratch / "source")
        recovered = Stack(f"{name}-recovered", image, scratch / "recovered")
        archive = evidence / "baghdad-postgres.dump"
        try:
            print("Starting source database and loading the accepted dossier", flush=True)
            source.start_database()
            source.load(dossier)
            source.provision_reader()
            original = source.start_api(bundle_sha256)
            check_api_payload(original, dossier, bundle_sha256)
            if check_case_page:
                original_page = source.get("/baghdad")
                if bundle_sha256.encode() not in original_page or b"<main>" not in original_page:
                    raise ValueError("resident page does not identify the served bundle")
            print("Checking source reader permissions and creating logical backup", flush=True)
            source.verify_reader(bundle_sha256)
            with archive.open("xb") as stream:
                source.owner("pg_dump", *ADMIN, "--format=custom", "--no-acl", stdout=stream)
            recovery_point = datetime.now(timezone.utc).isoformat(timespec="seconds")
            source.close()

            print("Restoring backup and checking recovered service", flush=True)
            restored, elapsed, postgres_version = restore_snapshot(recovered, archive, bundle_sha256)
            if check_case_page and recovered.get("/baghdad") != original_page:
                raise ValueError("restored resident page differs from the source")
            if original != restored:
                raise ValueError("restored API response differs from the backed-up service")
            old_credential = recovered.reader_query(source.reader, "SELECT 1")
            if old_credential.returncode == 0:
                raise ValueError("the recovered database accepted the source reader credential")
            if "password authentication failed" not in old_credential.stderr:
                raise ValueError("expected the recovered service to reject the source reader credential")
        finally:
            try:
                recovered.close()
            finally:
                source.close()

        (evidence / "service-recovery.json").write_text(json.dumps({
            "schema": "osdc.ecocollect-service-recovery.v1",
            "scope": "baghdad_public_evidence_api",
            "environment": "separate_docker_projects_on_one_local_host",
            "status": "restore_verified",
            **runtime,
            "postgres_version": postgres_version,
            "bundle_sha256": bundle_sha256,
            "api_response_sha256": sha256(restored).hexdigest(),
            **({"case_page_sha256": sha256(original_page).hexdigest()} if check_case_page else {}),
            "backup_sha256": digest(archive),
            "backup_bytes": archive.stat().st_size,
            "recovery_point_utc": recovery_point,
            "restore_to_verified_api_seconds": elapsed,
            "checks": [
                "api_matches_accepted_dossier",
                *(["byte_identical_case_page"] if check_case_page else []),
                "source_removed_before_restore",
                "postgres_restore_in_fresh_volume",
                "byte_identical_api_response",
                "service_identity_read_verified",
                "service_identity_write_denied",
                "source_reader_credential_rejected",
            ],
        }, indent=2) + "\n", encoding="utf-8")
        evidence.rename(output)


def restore_recorded_backup(source, image, output):
    receipt_path = source / "service-recovery.json"
    archive = source / "baghdad-postgres.dump"
    source_receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    runtime = runtime_metadata(image)
    if (
        source_receipt["schema"] != "osdc.ecocollect-service-recovery.v1"
        or source_receipt["scope"] != "baghdad_public_evidence_api"
        or source_receipt["status"] != "restore_verified"
        or source_receipt["backup_sha256"] != digest(archive)
        or source_receipt["backup_bytes"] != archive.stat().st_size
    ):
        raise ValueError("backup and source recovery receipt do not agree")
    if not same_image(runtime, source_receipt["ecocollect_image_id"], source_receipt.get("ecocollect_image_config_sha256")):
        raise ValueError("restore must use the recorded application image")
    for key in ("ecocollect_revision", "compose_profile_sha256"):
        if source_receipt[key] != runtime[key]:
            raise ValueError(f"restore must use the recorded {key}")
    origin, target = source_receipt.get("host", {}), runtime["host"]
    if any(not origin.get(key) or not target[key] or origin[key] == target[key] for key in target):
        raise ValueError("cross-host recovery requires a separate Linux boot and Docker Engine")

    with tempfile.TemporaryDirectory(prefix=".osdc-ecocollect-", dir=output.parent) as temp:
        scratch = Path(temp)
        evidence = scratch / "evidence"
        evidence.mkdir()
        recovered = Stack(f"ecocollect-cross-host-{secrets.token_hex(6)}", image, scratch / "recovered")
        try:
            body, elapsed, postgres_version = restore_snapshot(recovered, archive, source_receipt["bundle_sha256"])
            response_sha256 = sha256(body).hexdigest()
            if response_sha256 != source_receipt["api_response_sha256"]:
                raise ValueError("restored API response differs from the backed-up service")
            invalid_password = recovered.reader_query(secrets.token_hex(32), "SELECT 1")
            if invalid_password.returncode == 0 or "password authentication failed" not in invalid_password.stderr:
                raise ValueError("expected PostgreSQL to reject an incorrect reader credential")
        finally:
            recovered.close()

        (evidence / "cross-host-recovery.json").write_text(json.dumps({
            "schema": "osdc.ecocollect-cross-host-recovery.v1",
            "scope": source_receipt["scope"],
            "status": "restore_verified",
            "source_host": origin,
            "source_receipt_sha256": digest(receipt_path),
            **runtime,
            "postgres_version": postgres_version,
            "bundle_sha256": source_receipt["bundle_sha256"],
            "backup_sha256": source_receipt["backup_sha256"],
            "api_response_sha256": response_sha256,
            "recovery_point_utc": source_receipt["recovery_point_utc"],
            "restore_to_verified_api_seconds": elapsed,
            "checks": [
                "separate_linux_boot_and_docker_engine",
                "source_backup_checksum_verified",
                "postgres_restore_in_fresh_volume",
                "byte_identical_api_response",
                "service_identity_read_verified",
                "service_identity_write_denied",
                "incorrect_reader_credential_rejected",
            ],
        }, indent=2) + "\n", encoding="utf-8")
        evidence.rename(output)


def same_image(runtime, original_id, configuration):
    if configuration is not None:
        return configuration == runtime["ecocollect_image_config_sha256"]
    return original_id in {runtime["ecocollect_image_id"], "sha256:" + runtime["ecocollect_image_config_sha256"]}


def stage_publication(directory, scratch, name):
    release = json.loads((directory / "release.json").read_bytes())
    receipt = directory / "recovery/service-recovery.json"
    archive = directory / "recovery/baghdad-postgres.dump"
    replay = directory / "execution-receipt.json"
    image = "ecocollect-public:" + release["application_revision"]
    runtime = runtime_metadata(image)
    if (
        release["schema"] != "osdc.ecocollect-public-release.v1"
        or release["api_schema"] != "ecocollect.baghdad-public-service.v1"
        or release["recovery_receipt_sha256"] != digest(receipt)
        or release["execution_receipt_sha256"] != digest(replay)
        or release["backup_sha256"] != digest(archive)
        or ("application_archive_sha256" in release
            and release["application_archive_sha256"] != digest(directory / "application.tar.gz"))
        or not same_image(runtime, release["application_image_id"], release.get("application_config_sha256"))
        or release["application_revision"] != runtime["ecocollect_revision"]
        or release["compose_profile_sha256"] != runtime["compose_profile_sha256"]
    ):
        raise ValueError(f"{directory}: release artifacts disagree with the descriptor")
    return Stack(name, image, scratch), release


def verify_publication(stack, release, body):
    if sha256(body).hexdigest() != release["api_response_sha256"]:
        raise ValueError("published API disagrees with the release descriptor")
    if sha256(stack.get("/baghdad")).hexdigest() != release["case_page_sha256"]:
        raise ValueError("published resident page disagrees with the release descriptor")


def rehearse_publication(previous, proposed, output):
    name = f"ecocollect-release-{secrets.token_hex(6)}"
    with tempfile.TemporaryDirectory(prefix=".osdc-publication-", dir=output.parent) as temp:
        scratch = Path(temp)
        old, before = stage_publication(previous, scratch / "old", name + "-old")
        new, after = stage_publication(proposed, scratch / "new", name + "-new")
        if before["bundle_sha256"] == after["bundle_sha256"]:
            raise ValueError("the promotion exercise requires two distinct snapshots")
        try:
            for stack, record, directory in ((old, before, previous), (new, after, proposed)):
                body, _, _ = restore_snapshot(stack, directory / "recovery/baghdad-postgres.dump",
                                              record["bundle_sha256"])
                verify_publication(stack, record, body)
            address = old.api_url
            port = address.rsplit(":", 1)[1]
            for active, target, record in ((old, new, after), (new, old, before)):
                active.run("stop", "api", stdout=subprocess.DEVNULL)
                target.env["OSDC_PUBLIC_PORT"] = port
                body = target.start_api(record["bundle_sha256"])
                if target.api_url != address:
                    raise ValueError("published address changed during switch")
                verify_publication(target, record, body)
                target.verify_reader(record["bundle_sha256"])
        finally:
            try:
                new.close()
            finally:
                old.close()
        result = {
            "schema": "osdc.ecocollect-publication-rehearsal.v1",
            "scope": "one_host_ephemeral_loopback_service",
            "previous_release_sha256": digest(previous / "release.json"),
            "promoted_release_sha256": digest(proposed / "release.json"),
            "verified_bundle_sequence": [before["bundle_sha256"], after["bundle_sha256"], before["bundle_sha256"]],
            "checks": ["separate_restored_databases", "same_http_address", "promoted_api_and_page",
                       "rollback_api_and_page", "reader_permissions_after_switch"],
        }
        output.mkdir()
        (output / "publication-rehearsal.json").write_text(json.dumps(result, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dossier", type=Path, help="Accepted dossier for a local rehearsal")
    mode.add_argument("--restore-from", type=Path, help="Trusted source rehearsal directory for a clean-host restore")
    mode.add_argument("--switch-releases", nargs=2, type=Path, metavar=("PREVIOUS", "PROPOSED"),
                      help="Restore two trusted release packages and rehearse promotion and rollback")
    parser.add_argument("--check-case-page", action="store_true", help="Verify the resident page during a local rehearsal")
    parser.add_argument("--image", help="Locally built EcoCollect image")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.check_case_page and not args.dossier:
        parser.error("--check-case-page requires --dossier")
    if bool(args.image) == bool(args.switch_releases):
        parser.error("--image is required for a single snapshot and is read from each release during a switch")
    try:
        output = args.output.absolute()
        if output.exists() or output.is_symlink():
            raise FileExistsError("choose a fresh recovery evidence directory")
        output.parent.mkdir(parents=True, exist_ok=True)
        if args.switch_releases:
            rehearse_publication(*args.switch_releases, output)
        elif args.restore_from is not None:
            restore_recorded_backup(args.restore_from.resolve(strict=True), args.image, output)
        else:
            rehearse(args.dossier.resolve(strict=True), args.image, output, args.check_case_page)
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, subprocess.SubprocessError) as error:
        parser.exit(1, f"EcoCollect recovery rehearsal: {error}\n")
    print(f"Service recovery verified in {args.output}")


if __name__ == "__main__":
    main()
