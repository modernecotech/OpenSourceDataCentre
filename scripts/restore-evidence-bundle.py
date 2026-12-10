#!/usr/bin/env python3
"""Prove a local restore of a public evidence bundle against its manifest."""

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import tempfile
import zipfile


MAX_BUNDLE_BYTES = 64 * 1024 * 1024
MANIFEST_NAME = "bundle.json"
PATH_COMPONENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def read_bundle(manifest):
    if manifest.name != MANIFEST_NAME or manifest.is_symlink():
        raise ValueError(f"expected a regular {MANIFEST_NAME} manifest")
    manifest = manifest.resolve(strict=True)
    if manifest.stat().st_size > MAX_BUNDLE_BYTES:
        raise ValueError("bundle exceeds 64 MiB")
    manifest_bytes = manifest.read_bytes()
    index = json.loads(manifest_bytes)
    if not isinstance(index, dict):
        raise ValueError("expected a bundle manifest object")
    case_id = index.get("case_id")
    if (
        index.get("schema") != "ecocollect.bundle.v1"
        or index.get("data_class") != "public"
        or not isinstance(case_id, str)
        or not PATH_COMPONENT.fullmatch(case_id)
    ):
        raise ValueError("expected a public ecocollect.bundle.v1 case")
    entries = index.get("files")
    if not isinstance(entries, list) or not entries:
        raise ValueError("bundle manifest has no files")

    files = {MANIFEST_NAME: manifest_bytes}
    size = len(manifest_bytes)
    for item in entries:
        if not isinstance(item, dict) or not isinstance(item.get("path"), str):
            raise ValueError("expected a path and SHA-256 for each bundle member")
        name = item["path"]
        parts = name.split("/")
        if any(not PATH_COMPONENT.fullmatch(part) for part in parts) or name in files:
            raise ValueError(f"invalid or duplicate bundle path {name!r}")
        source = manifest.parent.joinpath(*parts)
        if source.resolve(strict=True) != source or not source.is_file():
            raise ValueError(f"expected a regular bundle member {name!r}")
        size += source.stat().st_size
        if size > MAX_BUNDLE_BYTES:
            raise ValueError("bundle exceeds 64 MiB")
        content = source.read_bytes()
        if sha256(content) != item.get("sha256"):
            raise ValueError(f"source checksum mismatch for {name}")
        files[name] = content
    return case_id, files


def verify_restore(archive, target, expected):
    with zipfile.ZipFile(archive) as backup:
        if backup.namelist() != sorted(expected):
            raise ValueError("backup inventory differs from the manifest")
        for name, content in expected.items():
            destination = target / PurePosixPath(name)
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(backup.read(name))
            if sha256(destination.read_bytes()) != sha256(content):
                raise ValueError(f"restore checksum mismatch for {name}")


def restore_evidence(manifest, output):
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"output already exists: {output}")
    case_id, files = read_bundle(manifest)
    with tempfile.TemporaryDirectory(prefix=".osdc-restore-", dir=output.parent) as temp:
        staged_output = Path(temp) / "output"
        staged_output.mkdir()
        archive_path = staged_output / "public-dossier.zip"
        with zipfile.ZipFile(archive_path, "w") as archive:
            for name in sorted(files):
                member = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                archive.writestr(member, files[name], compress_type=zipfile.ZIP_DEFLATED)

        verify_restore(archive_path, Path(temp) / "restored", files)
        receipt = {
            "schema": "deployment.evidence.v1",
            "case_id": case_id,
            "environment": "local_existing_host",
            "scope": "public_evidence_bundle",
            "control_id": "COM_BACKUP",
            "status": "restore_verified",
            "bundle_sha256": sha256(files[MANIFEST_NAME]),
            "backup_sha256": sha256(archive_path.read_bytes()),
            "verified_files": len(files),
        }
        (staged_output / "deployment-evidence.json").write_text(
            json.dumps(receipt, indent=2) + "\n", encoding="utf-8"
        )
        staged_output.rename(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        restore_evidence(args.manifest, args.output)
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as error:
        parser.exit(1, f"OSDC restore: {error}\n")


if __name__ == "__main__":
    main()
