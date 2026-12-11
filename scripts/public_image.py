"""Identify a tagged application by the contents of its saved image configuration."""

from hashlib import sha256
import json
import tarfile


def config_sha256(archive, tag):
    with tarfile.open(archive, "r:*") as image:
        manifest = json.load(image.extractfile("manifest.json"))
        entries = [entry for entry in manifest if tag is None or tag in (entry.get("RepoTags") or [])]
        if len(entries) != 1:
            raise ValueError(f"expected one application configuration for {tag}")
        config = image.extractfile(entries[0]["Config"]).read()
        return sha256(config).hexdigest()
