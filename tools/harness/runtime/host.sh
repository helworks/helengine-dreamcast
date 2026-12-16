#!/bin/sh
set -eu
test "$DISPLAY" = :97
test -S /tmp/.X11-unix/X97
test "$SDL_AUDIODRIVER" = dummy
kill -0 "$HELWORKS_XVFB_PID"
d=$HELWORKS_DC_BIN/deps
export LIBGL_DRIVERS_PATH="$d/dri"
export MESA_LOADER_DRIVER_OVERRIDE=swrast
exec "$d/ld-linux-x86-64.so.2" --library-path "$d:$d/pulseaudio" "$HELWORKS_DC_BIN/flycast" "$@"
