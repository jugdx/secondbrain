#!/bin/bash
set -euo pipefail

# Copies the server code (only the files it needs to run) to the server and restarts the api container.
# The notes (vault) and the web app are not touched. Settings: deploy/deploy.env (see deploy.env.example).

cd "$(dirname "$0")"
if [ ! -f deploy.env ]; then
    echo "deploy.env not found: copy deploy.env.example to deploy.env and fill it in." >&2
    exit 1
fi
# shellcheck disable=SC1091
source ./deploy.env
: "${NAS_HOST:?NAS_HOST is missing in deploy.env}" "${APP_DIR:?APP_DIR is missing in deploy.env}"
API_CONTAINER="${API_CONTAINER:-secondbrain-api}"

# The files the server needs to run: nothing of the demo data, the evaluation corpus or the tests.
FILES=(graph_server.py graph_store.py graph_brain.py schema.py ollama.py lang_fr.py accounts.py themes.json)
for f in "${FILES[@]}"; do
    [ -f "../server/$f" ] || { echo "missing ../server/$f" >&2; exit 1; }
done

echo "📦 1/2: sending the server code to $NAS_HOST:$APP_DIR"
(cd ../server && scp "${FILES[@]}" "$NAS_HOST:$APP_DIR/")

echo "🔄 2/2: restarting $API_CONTAINER"
read -r -s -p "🔑 sudo password of the server: " SUDO_PASS
echo ""
if printf '%s\n' "$SUDO_PASS" | ssh "$NAS_HOST" "sudo -S -p '' docker restart '$API_CONTAINER' >/dev/null"; then
    echo "🎉 Done: the API runs the new code."
else
    echo "⚠️  Code copied, but $API_CONTAINER could not be restarted (first deployment? the stack may not exist yet)."
fi
