#!/usr/bin/env bash
# Finish a successful recovery rehearsal as a portable public release package.
set -euo pipefail
eco=$(realpath "${1:?EcoCollect checkout}")
dossier=$(realpath "${2:?Accepted dossier}")
output=$(realpath "${3:?Completed service rehearsal directory}")
ci_run=${4:?CI run URL or local rehearsal identifier}
scripts=$(dirname "$0")

python3 "$scripts/execution_receipts.py" "$dossier/execution-receipt.json" "$output/recovery/service-recovery.json"
stage=$(mktemp -d "$output/.package-XXXXXX")
trap 'rm -rf "$stage"' EXIT
python3 "$scripts/describe-ecocollect-release.py" --eco "$eco" --dossier "$dossier" \
    --recovery "$output/recovery" --ci-run "$ci_run" --output "$stage/release.json"
revision=$(git -C "$eco" rev-parse HEAD)
docker image save "ecocollect-public:$revision" | gzip -1 > "$stage/application.tar.gz"
cp "$dossier/execution-receipt.json" "$output/execution-receipt.json"
mv "$stage/application.tar.gz" "$output/application.tar.gz"
mv "$stage/release.json" "$output/release.json"
