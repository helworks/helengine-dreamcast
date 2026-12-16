#!/usr/bin/env bash
# Linux, from helworks-emu. Use a new output directory on every invocation.
# bash /path/to/tuning/build/build.sh builds/helengine-dc/tuning-20261216
set -euo pipefail
tuning=$(realpath "$(dirname "$0")/..")
base=$(realpath -e build/flycast-build/work)
rev=d1d301c50dc96e7478019b0605a7b956d0dd5779
image=emucap-consoles:v1
out=$(realpath -m "${1:?pass a new build directory}")
cache=$(sed -n 's/^CMAKE_HOME_DIRECTORY:INTERNAL=//p' "$base/build/CMakeCache.txt")
[[ "$cache" = /* && "$cache" != / && "$out/" != "$base/"* ]]
grep -q emucap_controlled_start_requested "$base/core/hw/aica/aica_if.cpp"
grep -q emucap_park "$base/core/hw/sh4/interpr/sh4_interpreter.cpp"
mkdir -p "$(dirname "$out")"
mkdir "$out"
src=$out/work
cp -a --reflink=auto "$base" "$src"
git -C emucap archive "$rev" adapters/flycast adapters/_common | tar -x -C "$out"
for file in "$out"/adapters/flycast/{emucap.cpp,emucap.h,emucap_input.h,emucap_pacing.h,emucap_failure.cpp,emucap_failure.h,emucap_state.h,emucap_render_fence.h} \
            "$out"/adapters/_common/{emucap_pattern.h,emucap_front_auth.h,emucap_atomic_file.h,emucap_native_failure.cpp,emucap_native_failure.h}; do
    target=$src/core/${file##*/}
    cmp -s "$file" "$target" || cp "$file" "$target"
done
cd "$tuning"
sha256sum {trace,clocks,ram,media}/{apply.py,*.h} > "$out/patches.sha256"
for module in trace clocks ram media; do
    python3 -B "$module/apply.py" "$src"
done
digest=$(sha256sum "$out/patches.sha256" | cut -c1-16)
grep -q '@flycast-5aa091fde632+' "$src/core/emucap_build.h"
sed -i -E "s/\"[^\"]+@flycast-/\"${rev:0:7}+helworks-$digest@flycast-/" "$src/core/emucap_build.h"
# Keep the absolute paths embedded in CMake's dependency files inside Docker.
docker image inspect --format '{{.Id}}' "$image" > "$out/image.id"
docker run --rm --network none --user "$(id -u):$(id -g)" \
    -v "$src:$cache" -w "$cache" "$image" \
    cmake --build build --target flycast -j"${JOBS:-8}" 2>&1 | tee "$out/build.log"
cd "$out"
install -m755 work/build/flycast flycast
# The native server lacks libzip.so.5. Add "$out/lib" to LD_LIBRARY_PATH.
mkdir lib
docker run --rm --network none --user "$(id -u):$(id -g)" \
    -v "$out/lib:/export" "$image" cp -L /usr/lib/x86_64-linux-gnu/libzip.so.5 /export/
sha256sum flycast lib/libzip.so.5 > flycast.sha256
