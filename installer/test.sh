#!/bin/bash
# Installs the package on this Mac, tries it like a new user and removes it again.
# Needs sudo without a password, so it is meant for the Macs of GitHub.
# Usage: test.sh FILE.pkg. PARTIAL=1 is for a package with only some of the ROS packages.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd); project=$(dirname "$here"); package=$1; work=$(mktemp -d "${RUNNER_TEMP:-/tmp}/try.XXXXXX")
work=$(cd "$work" && pwd -P); failed=()
step() {
  local name=$1; shift
  echo "::group::$name"; if "$@"; then echo "::endgroup::"; echo "PASS $name"; else echo "::endgroup::"; echo "FAIL $name"; failed+=("$name"); fi
}
# A terminal as a new user has it, without Homebrew or settings of the build.
clean() { env -i HOME="$work/home" USER="$USER" TMPDIR="$work" TERM=xterm-256color PATH=/usr/bin:/bin:/usr/sbin:/sbin "$@"; }
ros() { clean ROS_DOMAIN_ID=61 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST /bin/bash -c "source /opt/ros/jazzy/setup.bash; cd '$work'; $1"; }
mkdir -p "$work/home" "$work/copy"; cp -R "$project/tests" "$project/checks" "$work/copy/"; ln -s /opt/ros/jazzy/install "$work/copy/install"; mkdir "$work/copy/results"
[[ ! -e /opt/ros ]] || { echo '/opt/ros already exists on this Mac' >&2; exit 2; }

refuse() {
  # An installation that is not ours must survive.
  sudo mkdir -p /opt/ros/jazzy && sudo touch /opt/ros/jazzy/mine
  sudo installer -pkg "$package" -target / && return 1
  [[ -f /opt/ros/jazzy/mine && ! -e /opt/ros/jazzy/install ]] && sudo rm -r /opt/ros/jazzy && sudo rmdir /opt/ros
}
install_it() { sudo installer -pkg "$package" -target / || { tail -40 /var/log/install.log; return 1; }; }
owner() { [[ $(stat -f %Su:%Sg /opt/ros/jazzy/install /opt/ros/jazzy/setup.bash | sort -u) == root:wheel ]] && [[ -z $(find /opt/ros/jazzy ! -type l -perm +022 | head -1) ]]; }
shells() {
  local s; for s in bash zsh; do clean /bin/$s -c "source /opt/ros/jazzy/setup.$s && ros2 pkg prefix demo_nodes_cpp && python3 -c 'import rclpy, sys; print(sys.version)'" || return 1; done
}
app() {
  codesign --verify --strict '/Applications/ROS 2 Jazzy.app' &&
  echo 'ros2 pkg prefix rclcpp; print history $HISTFILE; exit' | clean /opt/ros/jazzy/terminal.command 2>&1 | tee "$work/terminal.txt" && grep -q '^/opt/ros/jazzy/install' "$work/terminal.txt"
}
sample() {
  mkdir -p "$work/space" && cp -R "$here/sample" "$work/space/src" &&
  ros 'cd space && colcon build --event-handlers console_direct+' &&
  ros 'source space/install/local_setup.bash; ros2 run greeting_cpp sender & sleep 1; ros2 run greeting_py receiver; code=$?; pkill -INT sender; wait; exit $code'
}
remove() { sudo bash /opt/ros/jazzy/uninstall.sh && [[ ! -e /opt/ros && ! -e '/Applications/ROS 2 Jazzy.app' ]] && ! pkgutil --pkg-info io.github.dugu01.ros2-jazzy.core; }

sw_vers; xcode-select -p
step 'Keep a foreign installation' refuse
step 'Install' install_it
step 'Owner and permissions' owner
step 'Paths and libraries' /opt/ros/jazzy/.pixi/envs/default/bin/python "$here/check.py"
step 'Bash and Zsh' shells
step 'App and its terminal' app
if [[ -z ${PARTIAL:-} ]]; then
  step 'Sample project with Xcode' sample
  if [[ -d /Library/Developer/CommandLineTools ]]; then
    old=$(xcode-select -p); sudo xcode-select -s /Library/Developer/CommandLineTools; rm -rf "$work/space"
    step 'Sample project with the Command Line Tools' sample
    sudo xcode-select -s "$old"
  fi
  step 'Python messages' ros 'cd copy && python checks/python_abi.py'
  step 'Talker and listener' ros 'cd copy && python checks/messages.py'
  step 'Communication checks' ros 'cd copy && python tests/integration.py'
  step 'Windows' ros 'cd copy && python tests/integration.py --rmw rmw_fastrtps_cpp --cases turtle rviz rqt'
fi
step 'Install again over it' install_it
step 'Bash and Zsh after the second installation' shells
step 'Uninstall' remove
mkdir -p "$project/logs"; cp -R "$work/copy/logs" "$project/logs/installed" 2>/dev/null; cp -R "$work/space/log" "$project/logs/sample" 2>/dev/null
echo; echo "${#failed[@]} failed: ${failed[*]:-none}"; ((${#failed[@]} == 0))
