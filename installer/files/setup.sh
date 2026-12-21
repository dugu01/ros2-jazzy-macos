# Prepares this terminal for ROS 2 Jazzy: source /opt/ros/jazzy/setup.sh
. /opt/ros/jazzy/environment.sh
. /opt/ros/jazzy/install/local_setup.sh
if [ -f /opt/ros/jazzy/extended/environment.sh ]; then
  . /opt/ros/jazzy/extended/install/local_setup.sh
  . /opt/ros/jazzy/extended/environment.sh
fi
