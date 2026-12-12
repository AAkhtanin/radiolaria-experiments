#!/bin/bash
# Walker's developer smoke test. Only for your own trusted clean installation.
# Default = static preflight. No downloads, updates, service calls or removal.
set -euo pipefail
umask 077
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
unset CDPATH ENV BASH_ENV PERL5OPT PERL5LIB PERLLIB || true
die() { printf '%s\n' "STOP: $1" >&2; exit 1; }
[[ $# -eq 1 || $# -eq 2 ]] || die 'usage: /bin/bash run_local_pair.sh /absolute/path/to/installed/candidate [--run]'
[[ $# -eq 1 || "$2" == "--run" ]] || die 'unknown option'
[[ $(uname -s) == Darwin && $(uname -m) == arm64 ]] || die 'Apple Silicon Mac in native mode required'
[[ "$1" == /* && -d "$1" && ! -L "$1" ]] || die 'expected an absolute, real directory'
kit=$(cd -P "$(dirname "$0")" && pwd -P)
cd -P "$1"
code=$(pwd -P)
[[ "$code" == "$1" ]] || die 'pass the canonical directory, with no trailing slash or symlinks'
[[ "$kit/" != "$code/"* ]] || die 'keep the kit outside the installed candidate'
[[ -f "$kit/check_green_pair.py" && ! -L "$kit/check_green_pair.py" ]] || die 'checker missing'
verify() {
  [[ -f "$1" && ! -L "$1" ]] || die "$1 missing or linked"
  actual=$(/usr/bin/shasum -a 256 "$1" | /usr/bin/awk '{print $1}')
  [[ "$actual" == "$2" ]] || die "$1 pin mismatch"
}
verify 'BUILD.json' 'f184ecd64a8310d5b7b5cb71c356148aed15334a31faf1647f5db42251b64365'
verify 'REVIEW.json' '5068ba009ed60e9149fc9f5b86d47fbdc85edcac1c83be3d211eab4570de9d4e'
verify 'app/fulfillment_customer.py' '113e2eb46d38c26c161aa4f2e8dedc3afe2e06447066bea9243fdb3a51d0f780'
verify 'app/fulfillment_supervisor.py' 'c21466ef39aecdf1e9e47f53b7f0304cb407df521e34da64be81d105b2f36803'
verify 'app/game_history.py' 'f4c145951ed4673466cca273c97202723da421d8f1f06972d9ce7d93433ab94a'
verify 'app/world_service.py' '6d3f2f0ed20970470a31c7f374c470c508b1eeb09b261f4df842774d01e1abe7'
verify 'config/pilot_cli.py' '4be76c99aec78d2eafa7e31b7e1cf9af6aefb9d1f69ca27d79d4686c3b4f3f2e'
verify 'config/pilot_dependencies.py' '5ebc64f4357eb6b5f59cb81753cec2d30df70a6416b90effb8b3b04cf56ed551'
verify 'config/world_cli.py' 'a643e988391fbbf38f471ffd2db882721ff37f4ec3fd2f7b1f4960cf510dff49'
verify 'support/runtime_profile.json' 'cbf116144d432ba1e2354bc7b1d22fb66d99eb78386daa80c058d99e2358c5d9'
py="$code/.venv-pilot/bin/python"
[[ -x "$py" && -f "$py" && ! -L "$py" ]] || die 'need a previously installed runtime with a regular Python launcher'
launcher=$(/usr/bin/plutil -extract base_launcher_ref.sha256 raw -o - support/runtime_profile.json)
[[ "$launcher" =~ ^[0-9a-f]{64}$ ]] || die 'launcher reference missing'
verify '.venv-pilot/bin/python' "$launcher"
printf '%s\n' 'Selected static pins match. Native source and runtime verification still required.'
[[ $# -eq 2 ]] || exit 0
[[ -n "$HOME" && "$HOME" == /* && "$HOME" != / && "$HOME/" != "$code/"* ]] || die 'choose a private home outside code'
parent=$(cd -P "$HOME" && pwd -P)
[[ "$parent" == "$HOME" && -O "$parent" ]] || die 'need your own canonical home directory'
run=$(mktemp -d "$parent/Radiolaria-Lab.XXXXXXXX")
mkdir "$run/home" "$run/temp"
printf 'Private output: %s\n' "$run"
printf '%s\n' 'One local, controlled pair. No automatic retry. Keep this directory private.'
run_python() {
  /usr/bin/env -i PATH="$PATH" HOME="$run/home" TMPDIR="$run/temp" LANG=en_US.UTF-8 "$py" -I -S -B "$@"
}
run_python "$code/config/world_cli.py" --controlled "$run/pair" >"$run/pair.out" 2>"$run/pair.err" || die 'native pair failed. Review pair.err locally'
[[ -f "$run/pair/lifecycle_result.json" && ! -L "$run/pair/lifecycle_result.json" ]] || die 'missing summary'
set -- "$run"/pair/game_*
[[ $# -eq 2 ]] || die 'exactly two games required'
n=0
for game in "$@"; do
  [[ -d "$game" && ! -L "$game" && "$(basename "$game")" =~ ^game_[a-f0-9]{32}$ ]] || die 'unexpected game directory'
  n=$((n + 1))
  run_python "$code/config/world_cli.py" --history-read "$game" >"$run/history-$n.out" 2>"$run/history-$n.err" || die 'native history failed'
  [[ -s "$run/history-$n.out" ]] || die 'empty history'
done
run_python "$kit/check_green_pair.py" --brief "$run/pair" >"$run/brief.partial" || die 'local JSON cross-check failed'
mv "$run/brief.partial" "$run/brief.json"
printf '%s\n' 'Native pair and both history readers exited successfully. JSON records consistent.'
printf 'Open the Your run tab and select %s\n' "$run/brief.json"

