#!/bin/bash
set -euo pipefail

# Builds the web image for the server (amd64) with Docker/OrbStack, sends it and restarts the web service.
# One-time prerequisites: see docs/DEPLOYMENT.md.
# Settings specific to your installation live in deploy/deploy.env (ignored by git): copy deploy.env.example.

cd "$(dirname "$0")"
if [ ! -f deploy.env ]; then
    echo "deploy.env not found: copy deploy.env.example to deploy.env and fill it in." >&2
    exit 1
fi
# shellcheck disable=SC1091
source ./deploy.env
: "${NAS_HOST:?NAS_HOST is missing in deploy.env}" "${NAS_DIR:?NAS_DIR is missing in deploy.env}"
: "${STACK_DIR:?STACK_DIR is missing in deploy.env}" "${IMAGE:?IMAGE is missing in deploy.env}"

# ==========================================
# 1. sudo password of the server (never written to disk)
# ==========================================
MAX_RETRIES=3
RETRY_COUNT=0
AUTH_SUCCESS=false

echo "🔒 Connecting to $NAS_HOST"

while [ $RETRY_COUNT -lt $MAX_RETRIES ]; do
    read -r -s -p "🔑 sudo password of the server: " SUDO_PASS
    echo ""
    echo "⏳ Checking..."

    # The password goes through ssh's standard input: it appears in no command line.
    if printf '%s\n' "$SUDO_PASS" | ssh "$NAS_HOST" "sudo -S -p '' id >/dev/null 2>&1"; then
        echo "✅ Password accepted."
        AUTH_SUCCESS=true
        break
    else
        RETRY_COUNT=$((RETRY_COUNT+1))
        echo "❌ Wrong password. Attempt $RETRY_COUNT/$MAX_RETRIES."
    fi
done

if [ "$AUTH_SUCCESS" = false ]; then
    echo "🚨 Could not authenticate after $MAX_RETRIES attempts. Deployment cancelled."
    exit 1
fi
echo ""

# ==========================================
# 2. Build, send, restart
# ==========================================
echo "🛠️  1/4: building the amd64 image..."
docker buildx build --platform linux/amd64 -t "$IMAGE" --load ../web

echo "📦 2/4: creating the archive..."
docker save "$IMAGE" > secondbrain-web.tar

echo "🌐 3/4: sending to the server..."
scp secondbrain-web.tar update.sh "$NAS_HOST:$NAS_DIR/"

echo "🔄 4/4: updating on the server..."
printf '%s\n' "$SUDO_PASS" | ssh "$NAS_HOST" "sudo -S -p '' bash '$NAS_DIR/update.sh' '$NAS_DIR' '$STACK_DIR'"

rm -f secondbrain-web.tar
echo "🎉 Done: the app is deployed and restarted."
