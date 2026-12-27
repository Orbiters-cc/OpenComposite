#!/bin/bash
# vrclient_x64.dll with GCC for Windows (mingw-w64, UCRT, posix threads), on macOS or Linux.
#   scripts/mingw/build.sh <build folder> [jobs]
# Needs cmake, ninja, python3 and x86_64-w64-mingw32-g++, and the submodules libs/glm, libs/openxr-sdk and libs/vulkan-headers.
# The names of the folders it was built in and the time do not get into the DLL. Beside it: link.map, what was linked. package.py makes a download of it.
set -euo pipefail
S=$(cd "$(dirname "$0")/../.." && pwd)
mkdir -p "$1"
B=$(cd "$1" && pwd)
MAP="-ffile-prefix-map=$S=opencomposite -ffile-prefix-map=$B=build"
cmake -S "$S" -B "$B" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_TOOLCHAIN_FILE="$S/scripts/mingw/toolchain.cmake" \
	-DCMAKE_C_FLAGS="$MAP" -DCMAKE_CXX_FLAGS="$MAP" \
	-DCMAKE_SHARED_LINKER_FLAGS="-Wl,-Map=$B/link.map -Wl,--no-insert-timestamp -s" -DOC_VERSION="${OC_VERSION:-$(git -C "$S" describe --always --abbrev=12 --dirty --exclude '*')}"
cmake --build "$B" -j "${2:-2}"
