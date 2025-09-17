#!/usr/bin/env bash
set -euo pipefail

# Ensure SSH directory exists with correct permissions
mkdir -p ~/.ssh
chmod 700 ~/.ssh || true

# Trust your server host key automatically (avoids interactive prompt)
if ! ssh-keygen -F 84.247.184.208 >/dev/null 2>&1; then
    ssh-keyscan -H 84.247.184.208 >> ~/.ssh/known_hosts 2>/dev/null || true
fi

# If keys/config are mounted, make sure perms are correct
chmod 600 ~/.ssh/* 2>/dev/null || true
exec "$@"
