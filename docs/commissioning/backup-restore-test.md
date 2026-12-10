# Backup-Restore Test

## Purpose

Prove that critical services and tenant data can be restored under local control.

## Scope

At minimum, test restore for:

- Identity and access configuration.
- Portal/API configuration.
- Kubernetes or OpenStack control data.
- Ceph object, block, or file data sample.
- Tenant workload sample.
- Logs or audit sample.

## Procedure

1. Select backup set and restore target.
2. Verify keys, credentials, and offline recovery instructions are available.
3. Restore into the approved test environment.
4. Confirm service starts and data integrity checks pass.
5. Record elapsed time, missing dependencies, operator steps, and defects.

## Pass Criteria

- Restore completes without unapproved external dependency.
- Data integrity checks pass.
- Recovery time and recovery point are recorded.
- Owner accepts or records corrective action.

## Baghdad public evidence restore

The EcoCollect Baghdad reference run implements a bounded file recovery exercise for the public dossier. It archives the files declared in `ecocollect.bundle.v1`, restores them into an empty directory and checks each file against its SHA-256 digest. The resulting `deployment.evidence.v1` receipt records the archive and manifest digests and the count of verified files under `COM_BACKUP`.

```bash
python3 scripts/restore-evidence-bundle.py /path/to/bundle.json --output /path/to/new-output
```

The output contains `public-dossier.zip` and `deployment-evidence.json`. Use an existing parent directory and a fresh output path. This step covers a local file restore of approved public evidence. Encrypted tenant backups, clean-environment service startup, recovery time objectives and owner sign-off are separate commissioning steps.
