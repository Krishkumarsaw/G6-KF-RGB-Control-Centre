#!/usr/bin/env bash
# Run the engine test suite.
#
# The Tk tray regression test (engine/tests/test_ui_app_regression.py) creates a
# real Tk root window, so it needs an X display. Use Xvfb automatically when no
# display is available so the suite is runnable on headless CI too.
set -euo pipefail

cd "$(dirname "$0")/.."

if [ -z "${DISPLAY:-}" ] && command -v xvfb-run >/dev/null 2>&1; then
    exec xvfb-run -a python3 -m pytest engine/tests "$@"
fi

exec python3 -m pytest engine/tests "$@"
