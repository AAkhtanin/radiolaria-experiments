#!/bin/bash
set -euo pipefail
umask 077
cd -P "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.docker/bin:/usr/bin:/bin:/usr/sbin:/sbin"
unset PYTHONPATH PYTHONHOME NODE_OPTIONS NODE_PATH DOCKER_CONTEXT KUBECONFIG
/usr/bin/shasum -a 256 -c --quiet KIT.sha256
exec python3 -IB kit/main.py cleanup
