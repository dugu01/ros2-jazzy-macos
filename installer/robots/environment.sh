# Loaded by setup.bash, setup.zsh and setup.sh when Gazebo and the robot tools are installed.
_robots=/opt/ros/jazzy/extended
_gazebo=$_robots/harmonic/install
# Gazebo and the ROS packages first, the other tools and libraries after those of the core.
export PATH="$_gazebo/bin:$PATH:$_robots/support/.pixi/envs/default/bin"
export PYTHONPATH="${PYTHONPATH:+$PYTHONPATH:}$_robots/control/.python:$_robots/nav2/.python:$_robots/rendering/.python:$_gazebo/lib/python:$_robots/.cache/python"
for _name in control nav2 navigation moveit support rendering; do
  CMAKE_PREFIX_PATH="${CMAKE_PREFIX_PATH:+$CMAKE_PREFIX_PATH:}$_robots/$_name/.pixi/envs/default"
done
export CMAKE_PREFIX_PATH="$_gazebo:$CMAKE_PREFIX_PATH"
export GZ_CONFIG_PATH="$_gazebo/share/gz${GZ_CONFIG_PATH:+:$GZ_CONFIG_PATH}"
export GZ_SIM_SYSTEM_PLUGIN_PATH="${GZ_SIM_SYSTEM_PLUGIN_PATH:+$GZ_SIM_SYSTEM_PLUGIN_PATH:}$_robots/install/lib:$_gazebo/lib/gz-sim-8/plugins"
export GZ_SIM_PHYSICS_ENGINE_PATH="${GZ_SIM_PHYSICS_ENGINE_PATH:+$GZ_SIM_PHYSICS_ENGINE_PATH:}$_robots/dart/install/lib/gz-physics-7/engine-plugins"
export GZ_GUI_PLUGIN_PATH="${GZ_GUI_PLUGIN_PATH:+$GZ_GUI_PLUGIN_PATH:}$_gazebo/lib/gz-gui-8/plugins:$_gazebo/lib/gz-sim-8/plugins"
export QML2_IMPORT_PATH="$CONDA_PREFIX/qml${QML2_IMPORT_PATH:+:$QML2_IMPORT_PATH}"
# Gazebo talks only to programs on this Mac. Set GZ_IP to the address of this Mac before loading ROS to change that.
export GZ_IP="${GZ_IP:-127.0.0.1}"
unset _robots _gazebo _name
