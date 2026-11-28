#!/usr/bin/env bash
# Host tests for GigBuddy's pure C modules (no ESP-IDF needed except cJSON sources).
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
out="$(mktemp -d "${TMPDIR:-/tmp}/gigbuddy-test.XXXXXX")"
trap 'rm -rf "$out"' EXIT
cd "$root"
cc="${CC:-clang}"
flags=(-std=c11 -Wall -Wextra -Werror -g -Itests/host/stubs -Imain)
# ASan hangs at startup on some macOS builds; opt in with SANITIZE=1
[[ "${SANITIZE:-0}" == 1 ]] && flags+=(-fsanitize=address,undefined -fno-omit-frame-pointer)

"$cc" "${flags[@]}" tests/host/test_fall_detect.c main/fall_detect.c -lm -o "$out/test_fall_detect"
"$out/test_fall_detect"

"$cc" -Itests/ui/stubs "${flags[@]}" tests/host/test_gigbuddy_session.c -o "$out/session"
"$out/session"

cjson="$(ls -d managed_components/espressif__cjson/cJSON 2>/dev/null || true)"
if [[ -n "$cjson" ]]; then
    "$cc" "${flags[@]}" -I"$cjson" tests/host/test_views_logic.c main/views_logic.c "$cjson/cJSON.c" -o "$out/views"
    "$out/views"
    for t in screen_protocol signature gigbuddy_client; do
        srcs=(main/screen_protocol.c)
        [[ "$t" == signature ]] && srcs=(main/signature.c)
        "$cc" "${flags[@]}" -I"$cjson" "tests/host/test_$t.c" "${srcs[@]}" "$cjson/cJSON.c" -lm -o "$out/test_$t"
        "$out/test_$t"
    done
else
    echo "SKIP: cJSON not fetched yet (run scripts/idf.sh build once)"
fi
