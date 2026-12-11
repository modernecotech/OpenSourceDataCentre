#!/usr/bin/env bash
# Finish a successful recovery rehearsal as a portable public release package.
set -euo pipefail
eco=$(realpath "${1:?EcoCollect checkout}")
dossier=$(realpath "${2:?Accepted dossier}")
output=$(realpath "${3:?Completed service rehearsal directory}")
ci_run=${4:?CI run URL or local rehearsal identifier}
scripts=$(dirname "$0")

python3 -m execution_receipts "$dossier/execution-receipt.json" "$output/recovery/service-recovery.json"
stage=$(mktemp -d "$output/.package-XXXXXX")
trap 'rm -rf "$stage"' EXIT
revision=$(git -C "$eco" rev-parse HEAD)
docker image save "ecocollect-public:$revision" | gzip -1 > "$stage/application.tar.gz"
python3 "$scripts/describe-ecocollect-release.py" --eco "$eco" --dossier "$dossier" \
    --recovery "$output/recovery" --image-archive "$stage/application.tar.gz" --ci-run "$ci_run" --output "$stage/release.json"
cp "$dossier/execution-receipt.json" "$output/execution-receipt.json"
mv "$stage/application.tar.gz" "$output/application.tar.gz"
mv "$stage/release.json" "$output/release.json"
