#!/bin/bash
# Installs the package on this Mac, tries it like a new user and removes it again.
# Needs sudo without a password, so it is meant for the Macs of GitHub.
# Usage: test.sh FILE.pkg. PARTIAL=1 is for a package with only some of the ROS packages.
# ONLY=PATTERN runs only the steps whose names match it, such as ONLY='TurtleBot|Gazebo window'.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd); project=$(dirname "$here"); package=$1; work=$(mktemp -d "${RUNNER_TEMP:-/tmp}/try.XXXXXX")
work=$(cd "$work" && pwd -P); failed=()
step() {
  local name=$1; shift
  # ONLY=PATTERN tries again only the steps whose names match, with what they need.
  case $name in Install|'Copy of the project for the robots'|Uninstall) ;; *)
    if [[ -n ${ONLY:-} && ! $name =~ $ONLY ]]; then echo "SKIP $name"; return; fi;; esac
  echo "::group::$name"; if "$@"; then echo "::endgroup::"; echo "PASS $name"; else echo "::endgroup::"; echo "FAIL $name"; failed+=("$name"); fi
}
# A terminal as a new user has it, without Homebrew or settings of the build.
clean() { env -i HOME="$work/home" USER="$USER" TMPDIR="$work" TERM=xterm-256color PATH=/usr/bin:/bin:/usr/sbin:/sbin "$@"; }
ros() { clean ROS_DOMAIN_ID=61 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST /bin/bash -c "source /opt/ros/jazzy/setup.bash; cd '$work'; $1"; }
mkdir -p "$work/home" "$work/copy"; cp -R "$project/tests" "$project/checks" "$work/copy/"; ln -s /opt/ros/jazzy/install "$work/copy/install"; mkdir "$work/copy/results"
[[ ! -e /opt/ros ]] || { echo '/opt/ros already exists on this Mac' >&2; exit 2; }

# Gazebo and the robot tools are a choice of the installer. Older packages and quick tries do not have them.
choices=$(installer -pkg "$package" -target / -showChoicesXML 2>/dev/null); [[ $choices == *'<string>robots</string>'* ]] && robots=1 || robots=

refuse() {
  # An installation that is not ours must survive.
  sudo mkdir -p /opt/ros/jazzy && sudo touch /opt/ros/jazzy/mine
  sudo installer -pkg "$package" -target / && return 1
  [[ -f /opt/ros/jazzy/mine && ! -e /opt/ros/jazzy/install ]] && sudo rm -r /opt/ros/jazzy && sudo rmdir /opt/ros
}
install_it() { sudo installer -pkg "$package" -target / || { tail -40 /var/log/install.log; return 1; }; }
without() {
  # The user removes the tick at Gazebo.
  cat > "$work/choices.xml" <<'X'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><array><dict>
  <key>choiceIdentifier</key><string>robots</string><key>choiceAttribute</key><string>selected</string><key>attributeSetting</key><integer>0</integer>
</dict></array></plist>
X
  sudo installer -pkg "$package" -applyChoiceChangesXML "$work/choices.xml" -target / && [[ ! -e /opt/ros/jazzy/extended ]] || return 1
  clean /bin/bash -c '/opt/ros/jazzy/bin/gz sim --versions'; [[ $? == 127 ]] && shells && window
}
window() {
  # A new window of Terminal reads /etc/paths.d and finds the commands without loading ROS.
  echo 'which ros2 rviz2 rqt colcon; ros2 pkg prefix demo_nodes_cpp; colcon --help | head -1; echo "ROS_DISTRO=[$ROS_DISTRO]"' |
    clean /bin/zsh -l 2>&1 | tee "$work/window.txt"
  grep -qx /opt/ros/jazzy/bin/ros2 "$work/window.txt" && grep -qx /opt/ros/jazzy/install "$work/window.txt" && grep -q 'usage: colcon' "$work/window.txt" &&
    grep -qxF 'ROS_DISTRO=[]' "$work/window.txt"
}
gazebo() {
  # What a tutorial does: start a world, connect its clock to ROS and read it there.
  local s
  for s in bash zsh; do clean /bin/$s -c "source /opt/ros/jazzy/setup.$s && gz sim --versions && ros2 pkg prefix ros_gz_bridge && ros2 pkg prefix nav2_bringup && ros2 pkg prefix moveit_ros_move_group" || return 1; done
  echo 'gz sim --versions; echo "ROS_DISTRO=[$ROS_DISTRO]"' | clean /bin/zsh -l | tee "$work/window.txt"; grep -q '^8\.' "$work/window.txt" || return 1
  ros 'python3 -c "import gz.sim8, gz.transport13, gz.msgs10.clock_pb2; print(gz.sim8.__file__)"' || return 1
  # A program that does not end is a failure too: report what is left and what Gazebo said.
  # With job control the programs get Ctrl-C like in a terminal, instead of ignoring it as background programs.
  ros 'set -m; gz sim -v 3 -s -r shapes.sdf > server.txt 2>&1 & sim=$!
    "$(ros2 pkg prefix ros_gz_bridge)/lib/ros_gz_bridge/parameter_bridge" "/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock" & bridge=$!
    perl -e "alarm 60; exec @ARGV" ros2 topic echo --once /clock; code=$?; kill -INT $sim $bridge
    for i in $(seq 20); do sleep 1; kill -0 $sim 2>/dev/null || kill -0 $bridge 2>/dev/null || break; done
    if kill -0 $sim 2>/dev/null || kill -0 $bridge 2>/dev/null; then
      echo "Still running after 20 seconds:"; ps -o pid,stat,etime,command -p $sim,$bridge; code=1
      sample $sim 3 -file sample.txt > /dev/null 2>&1 && grep -m30 -E "Thread|\+" sample.txt
      kill -KILL $sim $bridge
    fi
    wait; [[ $code == 0 ]] || { tail -30 server.txt; pgrep -fl "gz sim|ros2|_ros2_daemon"; ros2 daemon status; }; exit $code'
}
gazebo_window() {
  # "gz sim" starts the server and the window together. Closing one ends the other.
  # Gazebo saves the picture of its 3D view itself: a scene drawn with many colors, not an empty view.
  ros 'mkdir -p shots; gz sim -v 4 shapes.sdf > gazebo.txt 2>&1 & sim=$!
    for i in $(seq 60); do sleep 1; gz service -l 2>/dev/null | grep -q ^/gui/screenshot && break; done
    sleep 10; pgrep -fl "^gz sim"
    gz service -s /gui/screenshot --reqtype gz.msgs.StringMsg --reptype gz.msgs.Boolean --timeout 5000 --req "data: \"$PWD/shots\""
    for j in $(seq 20); do sleep 1; ls shots/*.png > /dev/null 2>&1 && break; done; sleep 1
    screencapture -x gazebo.png; kill -INT $sim; wait $sim; grep -iE "error|Saved image|render" gazebo.txt | tail -20
    sleep 1; ! pgrep -f "^gz sim" && [[ $i -lt 60 ]] && cp shots/*.png scene.png && sips -s format bmp scene.png --out scene.bmp > /dev/null &&
    python3 -c "
import sys
data = open(\"scene.bmp\", \"rb\").read(); start = int.from_bytes(data[10:14], \"little\")
colors = {data[k:k + 3] for k in range(start, len(data) - 3, 3 * 97)}
print(\"Gazebo view:\", len(data) // 1024, \"KB,\", len(colors), \"colors\"); sys.exit(len(colors) < 20)"'
  local code=$?; mkdir -p "$project/logs"; cp "$work"/{gazebo.png,gazebo.txt,scene.png} "$project/logs/" 2>/dev/null; return $code
}
robot() {
  # The simulated robots of the project, with the installed programs: robot [NAME=VALUE...] COMMAND...
  (cd "$work/robots" && clean "$@")
}
prepare_robots() {
  local part; mkdir -p "$work/robots/extended/.cache"; cp -R "$project"/{activate.sh,checks,extended,macos} "$work/robots/"
  ln -s /opt/ros/jazzy/install "$work/robots/install"; ln -s /opt/ros/jazzy/.pixi "$work/robots/.pixi"
  (cd /opt/ros/jazzy/extended && ls -d install */install */.python */.pixi .cache/python) | while read -r part; do
    mkdir -p "$work/robots/extended/$(dirname "$part")" && ln -s "/opt/ros/jazzy/extended/$part" "$work/robots/extended/$part" || return 1
  done
}
owner() { [[ $(stat -f %Su:%Sg /opt/ros/jazzy/install /opt/ros/jazzy/setup.bash | sort -u) == root:wheel ]] && [[ -z $(find /opt/ros/jazzy ! -type l -perm +022 | head -1) ]]; }
shells() {
  local s; for s in bash zsh; do clean /bin/$s -c "source /opt/ros/jazzy/setup.$s && ros2 pkg prefix demo_nodes_cpp && python3 -c 'import rclpy, sys; print(sys.version)'" || return 1; done
}
app() {
  codesign --verify --strict '/Applications/ROS 2 Jazzy.app' &&
  echo 'ros2 pkg prefix rclcpp; print history $HISTFILE; exit' | clean /usr/bin/env TERM_PROGRAM=Apple_Terminal TERM_SESSION_ID=installer-test /opt/ros/jazzy/terminal.command 2>&1 | tee "$work/terminal.txt" &&
  grep -q '/opt/ros/jazzy/install' "$work/terminal.txt" && ! grep -E 'denied|No such file' "$work/terminal.txt"
}
sample() {
  mkdir -p "$work/space" && cp -R "$here/sample" "$work/space/src" &&
  ros 'cd space && colcon build --event-handlers console_direct+' &&
  ros 'source space/install/local_setup.bash; ros2 run greeting_cpp sender & sleep 1; ros2 run greeting_py receiver; code=$?; pkill -INT sender; wait; exit $code'
}
screen() {
  # What the windows had to work with. Helps to tell a fault of the installation from a Mac without a graphics chip.
  system_profiler SPDisplaysDataType | head -30
  cat > "$work/gl.c" <<'C'
#include <OpenGL/OpenGL.h>
#include <OpenGL/gl3.h>
#include <stdio.h>
int main(void)
{
  int kinds[] = {kCGLOGLPVersion_Legacy, kCGLOGLPVersion_GL3_Core, kCGLOGLPVersion_GL4_Core};
  for (int i = 0; i < 3; ++i) {
    for (int hardware = 0; hardware < 2; ++hardware) {
      CGLPixelFormatAttribute want[] = {kCGLPFAOpenGLProfile, kinds[i], hardware ? kCGLPFAAccelerated : 0, 0};
      CGLPixelFormatObj format = NULL; GLint count = 0; CGLContextObj context = NULL;
      CGLError error = CGLChoosePixelFormat(want, &format, &count);
      if (format) {CGLCreateContext(format, NULL, &context);}
      if (context) {CGLSetCurrentContext(context);}
      printf("OpenGL profile %x, hardware only %d: error %d, formats %d, renderer %s, version %s\n", kinds[i], hardware, error, count,
        context ? (const char *)glGetString(GL_RENDERER) : "none", context ? (const char *)glGetString(GL_VERSION) : "none");
    }
  }
}
C
  xcrun clang -w -framework OpenGL -o "$work/gl" "$work/gl.c" && "$work/gl"
  ros 'ros2 run turtlesim turtlesim_node & sleep 4; timeout=8; python3 - <<P
import rclpy, time
from turtlesim.msg import Pose
rclpy.init(); node = rclpy.create_node("rate"); seen = []
node.create_subscription(Pose, "turtle1/pose", lambda m: seen.append(time.monotonic()), 100)
end = time.monotonic() + 8
while time.monotonic() < end: rclpy.spin_once(node, timeout_sec=0.2)
print("turtlesim updates per second:", round(len(seen) / 8, 1), "(62 on a Mac with a screen)")
P
pkill -INT turtlesim_node; wait'
  sleep 5; mkdir -p "$project/logs/crashes"; cp ~/Library/Logs/DiagnosticReports/*.ips "$project/logs/crashes/" 2>/dev/null; ls "$project/logs/crashes"
}
remove() { sudo bash /opt/ros/jazzy/uninstall.sh && [[ ! -e /opt/ros && ! -e '/Applications/ROS 2 Jazzy.app' && ! -e /etc/paths.d/ros2-jazzy ]] && ! pkgutil --pkgs | grep ros2-jazzy; }

sw_vers; xcode-select -p
step 'Keep a foreign installation' refuse
[[ -z $robots ]] || step 'Install without Gazebo' without
step 'Install' install_it
step 'Owner and permissions' owner
step 'Paths and libraries' /opt/ros/jazzy/.pixi/envs/default/bin/python "$here/check.py"
step 'Bash and Zsh' shells
step 'App and its terminal' app
step 'Commands in a new terminal' window
step 'Python modules' ros 'test ! -e /opt/ros/jazzy/install/share/gz_math_vendor || python3 -c "import gz.math; print(gz.math.Vector3d(1, 2, 3))"'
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
  [[ -n ${ONLY:-} ]] || { echo '::group::Screen of this Mac'; screen; echo '::endgroup::'; }
fi
if [[ -n $robots ]]; then
  step 'Gazebo connected to ROS' gazebo
  step 'Gazebo window' gazebo_window
  step 'Copy of the project for the robots' prepare_robots
  step 'Robot with lidar over the bridge' robot SCOUT_ENGINE=dart SCOUT_ROBOT=1 bash extended/workflow/run.sh
  step 'Mapping and navigation' robot bash extended/navigation/route.sh --mapping --detour
  step 'Motors in Gazebo' robot bash extended/control/drive.sh --gazebo
  step 'Arm around an obstacle' robot bash extended/moveit/arm.sh
  step 'TurtleBot with all navigation plugins' robot bash extended/nav2/drive.sh
  step 'Point clouds, serial, UDP and joysticks' robot bash extended/devices/check.sh
  step 'Rendered cameras' robot bash extended/rendering/check.sh
  mkdir -p "$project/logs"; cp -R "$work/robots/extended/reports" "$project/logs/robots" 2>/dev/null
fi
step 'Install again over it' install_it
step 'Bash and Zsh after the second installation' shells
[[ -z $robots ]] || step 'Gazebo after the second installation' gazebo
step 'Uninstall' remove
mkdir -p "$project/logs"; cp -R "$work/copy/logs" "$project/logs/installed" 2>/dev/null; cp -R "$work/space/log" "$project/logs/sample" 2>/dev/null
echo; echo "${#failed[@]} failed: ${failed[*]:-none}"; ((${#failed[@]} == 0))
