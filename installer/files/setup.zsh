# Prepares this terminal for ROS 2 Jazzy: source /opt/ros/jazzy/setup.zsh
. /opt/ros/jazzy/environment.sh
. /opt/ros/jazzy/install/local_setup.zsh
if [ -f /opt/ros/jazzy/extended/environment.sh ]; then
  . /opt/ros/jazzy/extended/install/local_setup.zsh
  . /opt/ros/jazzy/extended/environment.sh
fi
