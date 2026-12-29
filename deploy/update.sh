#!/bin/bash
# Runs ON THE SERVER (started by deploy.sh, with sudo): loads the new image and restarts the web service.
# Usage: update.sh <archive folder> <stack folder>
set -euo pipefail

DIR="${1:?archive folder missing}"
STACK_DIR="${2:?stack folder missing}"

echo "→ Loading the image"
docker load -i "$DIR/secondbrain-web.tar"

echo "→ Restarting the web service (the API and its data stay untouched)"
cd "$STACK_DIR"
docker compose up -d --force-recreate web

docker image prune -f >/dev/null
rm -f "$DIR/secondbrain-web.tar"
echo "→ Done."
