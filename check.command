#!/bin/sh
set -eu
cd "$(dirname "$0")"
unset NODE_PATH NODE_OPTIONS PYTHONPATH PYTHONHOME
exec ./runtime/bin/node --test --test-concurrency=3 tests/*.test.mjs
