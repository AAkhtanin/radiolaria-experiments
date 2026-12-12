#!/bin/bash
# Optional one-time preparation for a source checkout. No program is installed.
set -euo pipefail
umask 077
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
unset CDPATH ENV BASH_ENV PERL5OPT PERL5LIB PERLLIB || true
cd -P "$(dirname "$0")"
[[ -d Kit && ! -L Kit ]] || { echo 'Missing or linked Kit directory.' >&2; exit 1; }
file=Kit/r05.tar.gz
pin=e0951e3b126fc5f8517dcf99bab7cefa35b46f415eab3aa564fdb1dd592055ca
url=https://github.com/AAkhtanin/radiolaria-radik/releases/download/online-pizzeria-21.3/Radik_Online_Pizzeria_21.3-r05_Mac_arm64.tar.gz
verify() {
  [[ -f "$1" && ! -L "$1" && "$(wc -c < "$1" | tr -d '[:space:]')" = 38108950 ]] &&
  [[ "$(shasum -a 256 "$1" | awk '{print $1}')" = "$pin" ]]
}
if [[ -e "$file" || -L "$file" ]]; then
  verify "$file" || { echo 'The existing archive did not verify. Nothing overwritten.' >&2; exit 1; }
  echo 'Verified the local Green 21.3-r05 archive. No download needed.'
  exit 0
fi
echo 'Downloading the pinned Green 21.3-r05 archive from GitHub (38 MB).'
tmp=$(mktemp Kit/r05-download.XXXXXXXX)
trap 'rm -f "$tmp"' EXIT
/usr/bin/curl -q --fail --location --show-error --proto '=https' --proto-redir '=https' --connect-timeout 15 --max-time 240 --max-filesize 38108950 --output "$tmp" "$url"
verify "$tmp" || { echo 'Download did not match the expected size and SHA-256.' >&2; exit 1; }
ln "$tmp" "$file"
verify "$file"
echo 'Verified Green 21.3-r05. Run Start.command on an Apple silicon Mac.'
