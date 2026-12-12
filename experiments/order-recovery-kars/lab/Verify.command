#!/bin/bash
set -euo pipefail
cd -P "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
unset NODE_OPTIONS NODE_PATH
/usr/bin/shasum -a 256 -c --quiet KIT.sha256
if [[ -f RECORD.sha256 ]]; then /usr/bin/shasum -a 256 -c --quiet RECORD.sha256; fi
exec node kit/check.mjs "$@"
