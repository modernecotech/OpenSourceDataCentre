#!/usr/bin/env python3
"""Deploy and restore the accepted Baghdad API in two local Docker projects."""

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
        url = f"http://{address}"

        def get(path):
            with HTTP.open(url + path, timeout=3) as response:
                return response.read()

        health = json.loads(wait_for(lambda: get("/healthz"), f"{self.name} API"))
        if health != {"status": "ready", "bundle_sha256": bundle_sha256}:
            raise ValueError("API is serving an unexpected evidence bundle")
        return get("/api/v1/baghdad/evidence")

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


def rehearse(dossier, image, output):
    if output.exists() or output.is_symlink():
        raise FileExistsError("choose a fresh recovery evidence directory")
    endpoint = os.environ.get("DOCKER_HOST")
    if os.environ.get("DOCKER_CONTEXT") or not endpoint:
        endpoint = command(
            "docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}",
            text=True, stdout=subprocess.PIPE,
        ).strip()
    if not endpoint.startswith(("unix://", "npipe://")):
        raise ValueError("the rehearsal requires a local Docker Engine")
    output.parent.mkdir(parents=True, exist_ok=True)
    bundle_sha256 = digest(dossier / "bundle.json")
    osdc_revision = command("git", "rev-parse", "HEAD", cwd=ROOT, text=True, stdout=subprocess.PIPE).strip()
    osdc_clean = not command("git", "status", "--porcelain", cwd=ROOT, text=True, stdout=subprocess.PIPE).strip()
    docker_version = command("docker", "version", "--format", "{{.Server.Version}}",
                             text=True, stdout=subprocess.PIPE).strip()
    compose_version = command("docker", "compose", "version", "--short",
                              text=True, stdout=subprocess.PIPE).strip()
    image_info = json.loads(command("docker", "image", "inspect", image, text=True, stdout=subprocess.PIPE))[0]
    image_revision = (image_info["Config"].get("Labels") or {}).get("org.opencontainers.image.revision")
    name = f"ecocollect-{secrets.token_hex(6)}"

    with tempfile.TemporaryDirectory(prefix=".osdc-ecocollect-", dir=output.parent) as temp:
        scratch = Path(temp)
        evidence = scratch / "evidence"
        evidence.mkdir()
        source = Stack(f"{name}-source", image, scratch / "source")
        recovered = Stack(f"{name}-recovered", image, scratch / "recovered")
        archive = evidence / "baghdad-postgres.dump"
        try:
            source.start_database()
            source.load(dossier)
            source.provision_reader()
            original = source.start_api(bundle_sha256)
            source.verify_reader(bundle_sha256)
            with archive.open("xb") as stream:
                source.owner("pg_dump", *ADMIN, "--format=custom", "--no-acl", stdout=stream)
            recovery_point = datetime.now(timezone.utc).isoformat(timespec="seconds")
            source.close()

            started = time.monotonic()
            recovered.start_database()
            with archive.open("rb") as stream:
                recovered.owner("pg_restore", *ADMIN, "--single-transaction", "--no-owner", "--no-acl", stdin=stream)
            recovered.provision_reader()
            restored = recovered.start_api(bundle_sha256)
            if original != restored:
                raise ValueError("restored API response differs from the backed-up service")
            elapsed = round(time.monotonic() - started, 3)
            recovered.verify_reader(bundle_sha256)
            old_credential = recovered.reader_query(source.reader, "SELECT 1")
            if old_credential.returncode == 0:
                raise ValueError("the recovered database accepted the source reader credential")
            if "password authentication failed" not in old_credential.stderr:
                raise ValueError("expected the recovered service to reject the source reader credential")
            postgres_version = recovered.owner("pg_restore", "--version", text=True, stdout=subprocess.PIPE).strip()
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
            "osdc_revision": osdc_revision,
            "osdc_worktree_clean": osdc_clean,
            "ecocollect_image_id": image_info["Id"],
            "ecocollect_revision": image_revision,
            "postgres_version": postgres_version,
            "docker_engine_version": docker_version,
            "docker_compose_version": compose_version,
            "compose_profile_sha256": digest(PROFILE),
            "bundle_sha256": bundle_sha256,
            "api_response_sha256": sha256(restored).hexdigest(),
            "backup_sha256": digest(archive),
            "backup_bytes": archive.stat().st_size,
            "recovery_point_utc": recovery_point,
            "restore_to_verified_api_seconds": elapsed,
            "checks": [
                "source_removed_before_restore",
                "postgres_restore_in_fresh_volume",
                "byte_identical_api_response",
                "service_identity_read_verified",
                "service_identity_write_denied",
                "source_reader_credential_rejected",
            ],
        }, indent=2) + "\n", encoding="utf-8")
        evidence.rename(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dossier", type=Path, required=True)
    parser.add_argument("--image", required=True, help="Locally built EcoCollect image")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        rehearse(args.dossier.resolve(strict=True), args.image, args.output.absolute())
    except (OSError, ValueError, RuntimeError, KeyError, subprocess.SubprocessError) as error:
        parser.exit(1, f"EcoCollect recovery rehearsal: {error}\n")
    print(f"Service recovery verified in {args.output}")


if __name__ == "__main__":
    main()
