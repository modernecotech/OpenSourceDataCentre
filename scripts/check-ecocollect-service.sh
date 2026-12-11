#!/usr/bin/env bash
# Build the application checkout and exercise this checkout's deployment profile.
set -euo pipefail
if [[ $# -lt 3 || $# -gt 4 ]]; then
    echo "Usage: $0 ECOCOLLECT_CHECKOUT DOSSIER NEW_EVIDENCE_DIR [--check-case-page]" >&2
    exit 2
fi
eco=$(realpath "$1")
dossier=$(realpath "$2")
output=$(realpath -m "$3")
shift 3
osdc=$(cd "$(dirname "$0")/.." && pwd)
revision=$(git -C "$eco" rev-parse HEAD)
image="ecocollect-public:$revision"
profile="$osdc/examples/developer-platform/ecocollect-public/compose.yaml"

mkdir "$output"
exec > >(tee "$output/rehearsal.log") 2>&1
docker build --label "org.opencontainers.image.revision=$revision" -t "$image" "$eco"

# Resolve the exact database image from the profile. Compose only reads the
# service definitions here. The rehearsal creates its own temporary credentials.
export ECOCOLLECT_IMAGE="$image"
export OSDC_ADMIN_PASSWORD_FILE=/dev/null OSDC_READER_PASSWORD_FILE=/dev/null
database_image=$(docker compose -f "$profile" config --images db)
docker pull "$database_image"
python3 "$osdc/scripts/rehearse-ecocollect-recovery.py" --dossier "$dossier" \
    --image "$image" --output "$output/recovery" "$@"
