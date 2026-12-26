#!/usr/bin/env bash
# Build in the same Python environment used by the RMBench simulator.
set -eu
out=${1:-"$(dirname "$0")/libqueue_sync.so"}
out=$(realpath -m "$out")
cd "$(dirname "$0")"
lib=$(python - <<'PY'
from importlib.metadata import distribution
d = distribution("sapien")
if d.version != "3.0.0b1":
    raise SystemExit("This x86-64 shim targets SAPIEN 3.0.0b1 only.")
print(d.locate_file("sapien.libs/libsvulkan2.so").resolve())
PY
)
if [[ $(uname -sm) != "Linux x86_64" || ! -f "$lib" ]]; then
    echo "Expected Linux x86-64 and $lib" >&2
    exit 1
fi
cc -O2 -Wall -Wextra -fPIC -shared -pthread queue_sync.c -ldl -o "$out"
echo "Built $out"
