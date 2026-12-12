# Developer Platform Examples

For an exercised deployment, the [EcoCollect public service](ecocollect-public/compose.yaml) defines the containers used in the [Baghdad restore drill](../../docs/commissioning/backup-restore-test.md#baghdad-public-api-recovery). Follow the drill for the image, approved public data and verification steps.

The remaining templates illustrate files the portal could generate for new services.

- `.devcontainer/devcontainer.json` for VS Code Dev Containers.
- `.woodpecker.yml` for CI.
- `deploy/` manifests for GitOps or OpenTofu review.

The proposed promotion process has six steps.

1. Create a Forgejo repository from a template.
2. Open the clone URL in VS Code.
3. Reopen the project in the dev container.
4. Commit and push application changes.
5. Let CI build, test, scan, sign, and publish artifacts.
6. Promote through GitOps after approval.
