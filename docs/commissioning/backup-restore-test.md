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

## Baghdad public API recovery

The public evidence API loads the accepted EcoCollect dossier into PostgreSQL and serves the municipal baseline, geographic release, civic-work review and public leads. The rehearsal runs on a local Docker Engine with Compose. Prepare the [accepted Baghdad dossier](https://github.com/modernecotech/EcoCollect/blob/main/docs/Baghdad_Reference_Run.md) and keep the EcoCollect checkout beside OpenSourceDataCentre for these commands.

```bash
ecocollect_checkout="$(realpath ../EcoCollect)"
revision="$(git -C "$ecocollect_checkout" rev-parse HEAD)"
image="ecocollect-public:$revision"
git -C "$ecocollect_checkout" archive "$revision" |
  docker build --label "org.opencontainers.image.revision=$revision" -t "$image" -
docker pull postgres:18.7-bookworm@sha256:e742a2668255221388004f3a42b6150a2103f5054ab3a4a93ae9e4f01e551c35
python3 scripts/rehearse-ecocollect-recovery.py \
  --dossier "$ecocollect_checkout/build/baghdad" \
  --image "$image" --output target/ecocollect-recovery
```

The [Compose profile](../../examples/developer-platform/ecocollect-public/compose.yaml) publishes the HTTP API on an ephemeral loopback port. PostgreSQL stays on the project network. The runner loads the accepted dossier, assigns a read-only PostgreSQL identity, checks that writes are denied, and takes a logical backup. It removes the source project before restoring into a fresh volume under a second Compose project. The restored API must return the same bytes, serve with its new reader credential and reject the source credential.

The output contains the PostgreSQL archive and `service-recovery.json`. The receipt records the recovery point, measured time from fresh project creation to verified HTTP response, source revisions, digests and checks. Both projects are removed after the exercise. The archive contains the public snapshot. Production-site recovery, restricted tenant workloads and approved recovery objectives remain commissioning gates.

The recorded Baghdad rehearsal restored the first verified API response in about five seconds. The receipt identifies the exact application and deployment revisions used in the drill. [Recorded recovery evidence](evidence/baghdad-public-api-recovery.json)

### Restore on a clean Linux host

Run the source rehearsal with the current tool to record the source boot and Docker Engine fingerprints. Transfer only its `baghdad-postgres.dump` and `service-recovery.json` to the recovery host through your approved channel. Stage the identical EcoCollect image there with `docker image save` and `docker image load`. Use the recorded OpenSourceDataCentre revision and stage the PostgreSQL image pinned by the Compose profile.

```bash
python3 scripts/rehearse-ecocollect-recovery.py \
  --restore-from /path/to/trusted-source-evidence \
  --image "$image" --output target/ecocollect-clean-host
```

The command checks the source archive digest and the application image and Compose revisions. It requires a distinct Linux boot and Docker Engine. It provisions a new reader credential, measures restore through the first verified response, compares that response with the source digest and verifies the target database refuses writes by the reader. The `cross-host-recovery.json` receipt records both host fingerprints and the source receipt digest. Staging images and transferring the backup take place before the timed restore.

The recorded clean-host drill used a freshly booted Debian 12 KVM guest on the same physical machine as the source. It returned the verified API response in 3.8 seconds after staging, with separate Docker Engine and boot fingerprints. [Source receipt](evidence/baghdad-clean-host-source.json) · [Clean-host recovery receipt](evidence/baghdad-clean-host-recovery.json)

### Regular integration check

The **Baghdad API and recovery** job runs for pull requests and pushes to the delivery branch. It builds the EcoCollect checkout, stages the database image named in the Compose profile and uses fresh source and recovery volumes. It compares all four published JSON sections with the accepted dossier, checks both reader identities and compares the HTTP responses before and after restore. For releases with the resident page, pass `--check-case-page` to check its bundle reference and restored bytes too.

Run the job locally with a prepared dossier and a fresh directory under an existing parent:

```bash
scripts/check-ecocollect-service.sh ../EcoCollect ../EcoCollect/build/ci-dossier \
  target/baghdad-service-check --check-case-page
```

CI retains the rehearsal log and, on success, the recovery receipt. The job exercises a fresh volume on one runner. The clean-host drill above remains a separate commissioning exercise.

### Publish a Baghdad snapshot and return to the previous release

The service job packages the exact tested image, public PostgreSQL dump, native replay and recovery receipts, and `release.json`. The descriptor identifies the accepted dossier, API schema, image ID, deployment commit and profile digest, both receipt digests, tested page and JSON digests, and originating CI run and attempt. Check the run conclusion and artifact origin before accepting a package. Keep both accepted release packages and their originating dossiers in the operator's release store.

Both projects use the [v1 execution-receipt contract](https://github.com/modernecotech/platform-automation/tree/v1.0.0). Install `examples/developer-platform/ecocollect-public/requirements-release.txt` and run `python3 -m execution_receipts FILE...` to validate either producer's receipt. The release packager additionally checks acceptance, recovery checks, revisions and matching data. Both consumers pin the same shared repository commit. Domain checks stay with their producers.

To rehearse a publication change, unpack the two trusted CI service artifacts in separate directories. Stage the database image pinned by the profile and use a checkout with the profile digest recorded in both releases. The current rehearsal covers a data and application change under one deployment profile.

```bash
docker image load -i previous/application.tar.gz
docker image load -i proposed/application.tar.gz
python3 scripts/rehearse-ecocollect-recovery.py --switch-releases previous proposed \
  --output target/publication-switch
```

The rehearsal restores each release into its own database, tests both endpoints before switching, then binds the proposed API to the previous loopback port. It checks health, public JSON, the resident page and reader permissions. It switches the port back to the previous API and repeats those checks. The port switch includes a short interruption. The rehearsal tears down its temporary services and records the verified sequence. For a commissioned site, use the site's ingress to switch between the two healthy backends and retain the previous database and image until the rollback window closes. An unexpected digest, failed health probe or complaint about the published evidence is a reason for the release owner to pause or revert.

The December 2026 switch used the downloaded image archives and public database dumps from two successful hosted CI runs. On a local Docker Engine, the previous, promoted and restored previous snapshots all served the expected JSON and case page on the same loopback port. The new snapshot changed the Rail exporter pin while preserving the missing field evidence. The release check accounts for engines that identify the same image by its configuration digest or its manifest digest. [Previous release](evidence/baghdad-publication/previous.json) · [Promoted release](evidence/baghdad-publication/promoted.json) · [Switch receipt](evidence/baghdad-publication/switch.json)
