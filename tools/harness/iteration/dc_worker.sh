#!/bin/bash
set -eo pipefail
cd /slot/ram
mkdir tmp
export TMPDIR=/slot/ram/tmp TMP=/slot/ram/tmp TEMP=/slot/ram/tmp
test "$(git -C /opt/toolchains/dc/kos rev-parse HEAD)" = "$EXPECTED_KOS"
export KOS_BASE=/opt/toolchains/dc/kos-built
source /opt/toolchains/dc/kos-built/environ.sh
tar xf /slot/source.tar
mkdir -p out
build() {
    make -j4 -f dc_iteration.mk MODE=Authored BUILD_ROOT=out OBJ_ROOT=out/obj \
       PACKAGE_OBJ_ROOT=out/package GENERATED_CORE_ROOT=generated CONTENT_ROOT=content CATALOG_ROOT=catalog "$@"
}
if [ "$1" = prepare ]; then
    build fixed > /slot/fixed.log 2>&1
    if grep -E 'generated/(HarnessSceneComponent|HarnessState)\.(cpp|hpp)' $(find out -name '*.d'); then
        echo 'A reusable object depends on a mutable Harness source' >&2
        exit 2
    fi
    tar cf /slot/fixed.tar -T out/objects.txt out/objects.txt out/romdisk.img
    exit 0
fi
tar xf /slot/fixed.tar
echo ready
while read -r index; do
    [[ "$index" =~ ^[0-9]+$ ]] || exit 2
    cp /slot/input/*.cpp /slot/input/*.hpp generated/
    build gameplay > log 2>&1 || { cp log /slot/; exit 1; }
    sha256sum out/helengine_dc.runtime.elf generated/HarnessSceneComponent.{cpp,hpp} generated/HarnessState.{cpp,hpp} > hashes
    cp out/helengine_dc.runtime.elf log phases hashes /slot/
    if [ "$DEBUG_PRODUCTS" = 1 ]; then
        cp out/helengine_dc.elf out/helengine_dc.map /slot/
    fi
    echo "$index"
done
