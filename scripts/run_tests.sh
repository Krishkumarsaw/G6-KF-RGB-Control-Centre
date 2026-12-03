#!/usr/bin/env bash
# Run the engine test suite.
#
# engine/tests/test_ui_app_regression.py builds a real Tk root window, so the
# suite needs an X display. Start a throwaway Xvfb server when no display is
# available so the suite is runnable on headless CI as well.
set -uo pipefail

cd "$(dirname "$0")/.."

xvfb_pid=""

cleanup() {
    if [ -n "$xvfb_pid" ]; then
        kill "$xvfb_pid" 2>/dev/null || true
        wait "$xvfb_pid" 2>/dev/null || true
    fi
}
trap cleanup EXIT

if [ -z "${DISPLAY:-}" ] && command -v Xvfb >/dev/null 2>&1; then
    for n in 99 98 97 96 95; do
        [ -e "/tmp/.X11-unix/X$n" ] && continue
        Xvfb ":$n" -screen 0 1280x1024x24 >/tmp/g6kf-xvfb.log 2>&1 &
        xvfb_pid=$!
        sleep 1
        if kill -0 "$xvfb_pid" 2>/dev/null; then
            export DISPLAY=":$n"
            break
        fi
        xvfb_pid=""
    done
fi

python3 -m pytest engine/tests "$@"
status=$?

if [ -z "${DISPLAY:-}" ]; then
    echo "warning: no X display available; the Tk UI regression test cannot run." >&2
fi

exit "$status"
