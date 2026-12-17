#!/bin/bash
# Exercise the real motor/PID headers and ROSIDL messages before the RMW is built.
set -euo pipefail
cd "$(dirname "$0")/../.."
[[ "$(uname -sm)" == "Darwin arm64" ]] || { echo "Native arm64 macOS required" >&2; exit 2; }
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
"${PYTHON:-.pixi/envs/default/bin/python}" -B - "$out" <<'PY'
import json
from pathlib import Path
import sys

out = Path(sys.argv[1]).resolve()
rosidl = Path('src/ros2/rosidl').resolve()
for name in ('rosidl_adapter', 'rosidl_parser', 'rosidl_generator_cpp', 'rosidl_pycommon'):
    sys.path.insert(0, str(rosidl / name))
from rosidl_adapter import convert_to_idl
from rosidl_generator_cpp import generate_cpp

pkg = Path('src/ros2/demos/pendulum_msgs').resolve()
directory = out / 'idl' / pkg.name
idl = [convert_to_idl(pkg, pkg.name, Path(f'msg/{name}.msg'), directory)
       for name in ('JointCommand', 'JointState')]
args = out / 'args.json'
args.write_text(json.dumps({
    'package_name': pkg.name,
    'output_dir': str(out / pkg.name),
    'template_dir': str(rosidl / 'rosidl_generator_cpp/resource'),
    'idl_tuples': [f'{directory}:{file.relative_to(directory)}' for file in idl],
    'target_dependencies': [str(file) for file in idl],
}))
generate_cpp(args)
visibility = 'rosidl_generator_cpp__visibility_control.hpp'
template = (rosidl / 'rosidl_generator_cpp/resource' / (visibility + '.in')).read_text()
(out / pkg.name / 'msg' / visibility).write_text(
    template.replace('@PROJECT_NAME@', pkg.name).replace('@PROJECT_NAME_UPPER@', pkg.name.upper()))
PY

flags=(-std=c++17 -arch arm64 -mmacosx-version-min=14.0 -O2 -g)
if [[ -n "${SANITIZE:-}" ]]; then
  flags+=("-fsanitize=$SANITIZE" -fno-sanitize-recover=all -fno-omit-frame-pointer)
fi
/usr/bin/clang++ "${flags[@]}" -Wall -Wextra -Wpedantic -I"$out" \
  -Isrc/ros2/rosidl/rosidl_runtime_cpp/include -Isrc/ros2/rosidl/rosidl_runtime_c/include \
  -Isrc/ros2/rosidl/rosidl_typesupport_interface/include -Isrc/ros2/rcutils/include \
  -Isrc/ros2/demos/pendulum_control/include -Isrc/ros2/realtime_support/rttest/include \
  src/ros2/realtime_support/rttest/src/rttest.cpp checks/darwin/pendulum_probe.cpp -o "$out/motor"
file "$out/motor"
"$out/motor"
