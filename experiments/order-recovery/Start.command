#!/bin/bash
# Exclusive run directory for each invocation. Do not reuse a moved virtual environment.
set -euo pipefail
umask 077
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
unset CDPATH ENV BASH_ENV PERL5OPT PERL5LIB PERLLIB || true
cd -P "$(dirname "$0")"
base=$PWD
mode=1
if [ -t 0 ]; then
    printf '\n   RADIK    /    ORDER RECOVERY\n\n'
    echo '   Enter        Run and verify two games automatically'
    echo '   2 + Enter    Play one game manually in Chrome'
    echo '   Q + Enter    Quit'
    printf '\nChoose a mode  '
    read -r choice
    case "$choice" in
        ""|1) mode=1 ;;
        2) mode=2 ;;
        Q|q) exit 0 ;;
        *) echo 'Invalid choice. No game started.'; exit 1 ;;
    esac
fi
kit="$base/Kit"
run=$(mktemp -d "$base/Run-$(date +%Y%m%d-%H%M%S)-XXXXXX")
log="$run/start.log"
exec 3>&1
echo "Order Recovery   ·   Green 21.3-r05"
echo "Run log   $log"
exec >>"$log" 2>&1
say() { printf '%s\n' "$1"; printf '%s\n' "$1" >&3; }
stage='Checking the kit'
finish() {
  rc=$?
  if [ "$rc" != 0 ]; then
    echo "STOP   $stage   exit=$rc"
    echo "Stopped during this step — $stage" >&3
    tail -n 10 "$log" >&3
    echo "Run log   $log" >&3
  fi
}
trap finish EXIT
[ "$(/usr/bin/uname -sm)" = "Darwin arm64" ] || { echo "This kit requires an Apple silicon Mac running in native arm64 mode."; exit 1; }
say 'Checking the kit and preparing the bundled Python runtime offline…'
cd "$kit"
[ "$(shasum -a 256 PINS | awk '{print $1}')" = '9eb7cceca998895fab4d5cd0f21c44b2f23cd5d580b791225306d76862250646' ] || { echo "Kit/PINS checksum mismatch"; exit 1; }
shasum -a 256 -c PINS
cd "$run"
mkdir runtime home temp
stage='Unpacking the verified r05 archive'
tar -xzf "$kit/r05.tar.gz" -C runtime
code="$run/runtime/Radik Online Pizzeria/Mac_client/candidate"
cd "$code"
[ "$(shasum -a 256 support/cpython/bin/python3.14 | awk '{print $1}')" = '304026e82f3303e013114524ce054716bce252649d8c2318cc820e22e4f265d0' ] || { echo 'Python 3.14.5 arm64 checksum mismatch'; exit 1; }
offline() {
  /usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network*)' /usr/bin/env -i PATH="$PATH" HOME="$run/home" TMPDIR="$run/temp" LANG=en_US.UTF-8 "$@"
}
stage='Preparing r05 offline'
begin=$(date +%s)
offline support/cpython/bin/python3.14 -I -S -B config/pilot_cli.py --prepare-browser
echo "prepare_browser_approx_seconds=$(($(date +%s)-begin))"
/bin/bash "$kit/run_local_pair.sh" "$code"
cd "$run"
if [ "$mode" = 2 ]; then
  stage='Running the manual game and checking its history'
  [ -d '/Applications/Google Chrome.app' ] || [ -d "$HOME/Applications/Google Chrome.app" ] || { echo 'Manual mode requires Google Chrome in Applications.'; exit 1; }
  say 'Choose “New task with files” on the home screen, then “Start a new game”.'
  say 'Confirm 24.00 GAME_EUR. Choose “Reconcile original order”, then “Reconcile kitchen receipt”.'
  say 'Confirm the 30.00 GAME_EUR test order to trigger a refusal. Wait for “Complete”.'
  say 'Choose “Close the finished game” → “Open selected history — read only” → “Quit cockpit”.'
  say 'In r05 history, “bank payment receipt” shows the kitchen receipt ID. See Manual.html for the bank receipt ID. If you close the tab, press Enter here to reopen it.'
  /usr/bin/env -i PATH="$PATH" HOME="$run/home" TMPDIR="$run/temp" LANG=en_US.UTF-8 "$code/.venv-pilot/bin/python" -I -S -B "$kit/manual.py"
  if [ -s "$run/Manual.html" ]; then
    say "Verification complete. Reopen the report at   $run/Manual.html"
    /usr/bin/open -a 'Google Chrome' "$run/Manual.html"
  else
    say 'The game ended without a complete result. See start.log for details.'
    tail -n 2 "$log" >&3
  fi
  exit 0
fi
stage='Running both games and reading their closed histories'
say 'Running two games and checking their receipts. The report will open automatically.'
offline "$code/.venv-pilot/bin/python" -I -S -B "$kit/recovery.py"
page="$run/Order Recovery.html"
[ -s "$page" ] && [ -s "$run/brief.json" ] || { echo 'The result was not saved.'; exit 1; }
say "Done. To review the results without starting a new game, open   $page"
stage='Opening the report in Chrome'
if ! /usr/bin/open -a 'Google Chrome' "$page"; then
  say 'Files saved. Open Order Recovery.html in a recent version of Chrome or Edge.'
fi
