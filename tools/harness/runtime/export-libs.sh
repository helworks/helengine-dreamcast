#!/usr/bin/env bash
# Run on the source host. Stream the exact Linux libraries to stdout.
set -euo pipefail
image=emucap-consoles:v1
test "$(docker image inspect "$image" --format '{{.Id}}')" = sha256:1fac92db848c620015ff96c6f6c03f634ae2f1f6c7ff4fd68cdc3c9127315d2e
pinned=${1:?path to the verified Replay pinned directory}
test -f "$pinned/flycast"
docker run --pull=never --rm --network none --read-only -i -v "$pinned:/dc:ro" "$image" bash -se <<'LIBS'
cd /usr/lib/x86_64-linux-gnu
files=(ld-linux-x86-64.so.2 libGL.so.1 libGLX.so.0 libGLX_mesa.so.0 libEGL.so.1 libEGL_mesa.so.0 dri/swrast_dri.so libSDL2-2.0.so.0 libX*.so.[0-9] libxkbcommon.so.0)
{ printf '%s\n' "${files[@]}"; ldd /dc/flycast "${files[@]}" | awk '$2=="=>" && $3~/^\// {print $3}' | sed 's,^/usr/lib/x86_64-linux-gnu/,,;s,^/lib/x86_64-linux-gnu/,,'; } | LC_ALL=C sort -u | tar chzf - -T -
LIBS
