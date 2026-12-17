#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
mkdir -p "$out/rcutils"
r=src/ros2/rcutils
p=src/ros2/rcpputils
t=src/ros2/tlsf/tlsf
python -c 'import em,sys; em.invoke(sys.argv[1:])' -o "$out/rcutils/logging_macros.h" -D "rcutils_module_path=\"$PWD/$r\"" "$r/resource/logging_macros.h.em"
for src in "$r"/src/*.c "$r"/src/testing/fault_injection.c "$p"/src/*.cpp "$t"/src/tlsf.c checks/allocator.cpp; do
  case "$src" in
  */time_win32.c) continue ;;
  *.cpp) opts=(c++ -std=c++17) ;;
  *) opts=(cc -std=gnu11) ;;
  esac
  python -m ziglang "${opts[@]}" -target aarch64-macos.14.0 -DRCUTILS_ENABLE_FAULT_INJECTION -I"$out" -I"$r/include" -I"$p/include" -I"$t/include" -I"$t/include/tlsf" -Isrc/ros2/realtime_support/tlsf_cpp/include -c "$src" -o "$out/${src##*/}.o"
done
mkdir "$out/ros"
mv "$out/tlsf.c.o" "$out/ros/"
python -m ziglang cc -target aarch64-macos.14.0 -shared "$out"/*.c.o -Wl,-install_name,@rpath/librcutils.dylib -o "$out/librcutils.dylib"
mv "$out/ros/tlsf.c.o" "$out/"
file "$out/librcutils.dylib" | sed "s|$out/||g"
file "$out"/*.o | sed "s|$out/||g"
