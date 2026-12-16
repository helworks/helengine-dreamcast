#!/usr/bin/env bash
# Called only inside run.sh's isolated mount and network namespaces.
set -euo pipefail
umask 077
test "$(id -u)" = 0
test "$(readlink /proc/self/ns/mnt)" != "$(readlink /proc/1/ns/mnt)"
test "$(readlink /proc/self/ns/net)" != "$(readlink /proc/1/ns/net)"
test "$(dirname "$HOME")" = "$HELWORKS_SWEET_TEMP"
ip link set lo up
mount -t tmpfs -o size=1536m,mode=0700,nosuid,nodev tmpfs "$HOME"
mkdir -m 700 "$TMPDIR" "$HOME/bin" "$HOME/config" "$HOME/data" "$HOME/cache" "$HOME/run" "$HOME/emu"
mount --bind "$TMPDIR" /tmp
mkdir -m 1777 /tmp/.X11-unix
export XDG_CONFIG_HOME="$HOME/config" XDG_DATA_HOME="$HOME/data" XDG_CACHE_HOME="$HOME/cache"
export XDG_RUNTIME_DIR="$HOME/run" EMUCAP_EMU_HOME="$HOME/emu"
export XAUTHORITY="$HOME/xauth" DISPLAY=:97
dep=$HELWORKS_X_DEPS
loader=$dep/ld-linux-x86-64.so.2
printf '%s\n' '#!/bin/sh' 'd=$HELWORKS_X_DEPS' \
  'exec "$d/ld-linux-x86-64.so.2" --library-path "$d" "$d/xkbcomp" "$@"' >"$HOME/bin/xkbcomp"
chmod 700 "$HOME/bin/xkbcomp"
# Xvfb has an absolute xkbcomp path. Overlay only inside this private namespace.
mount -t overlay overlay -o "ro,lowerdir=$HOME/bin:/usr/bin" /usr/bin
test -x /usr/bin/xkbcomp
touch "$XAUTHORITY"
printf 'add %s MIT-MAGIC-COOKIE-1 %s\n' "$DISPLAY" "$(mcookie)" | xauth -q -f "$XAUTHORITY" source -
mkdir "$HOME/dc"
cp -r "$HELWORKS_DC_BASE"/{flycast,emucap-mcp,deps} "$HOME/dc/"
(cd "$HOME/dc" && sha256sum --quiet -c "$HELWORKS_DC_RUNTIME/pinned.sha256")
export EMUCAP_MCP_BIN="$HOME/dc/emucap-mcp"
export EMUCAP_REPO_ROOT="$(realpath -e "$dep/../pinned/repo-root")"
export FLYCAST_APP="$HELWORKS_DC_RUNTIME/host.sh"
dc=$HOME/dc/deps
"$dc/ld-linux-x86-64.so.2" --library-path "$dc:$dc/pulseaudio" --list "$HOME/dc/flycast" >/dev/null
if [[ $1 == --check ]]; then echo "Dreamcast libraries ready"; exit 0; fi
shift
"$loader" --library-path "$dep" "$dep/Xvfb" "$DISPLAY" -screen 0 1280x800x24 -nolisten tcp \
    -auth "$XAUTHORITY" -noreset >"$HOME/xvfb.log" 2>&1 &
xp=$!
export HELWORKS_XVFB_PID=$xp
trap 'kill "$xp" 2>/dev/null || true; wait "$xp" 2>/dev/null || true' EXIT
for ((i=0; i<200; i++)); do
    if [[ -S /tmp/.X11-unix/X97 ]]; then break; fi
    kill -0 "$xp" 2>/dev/null || { cat "$HOME/xvfb.log" >&2; exit 1; }
    sleep .05
done
[[ -S /tmp/.X11-unix/X97 ]] && kill -0 "$xp" || { cat "$HOME/xvfb.log" >&2; exit 1; }
python3 -B "$@"
