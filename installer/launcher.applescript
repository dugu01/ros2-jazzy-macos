set root to "/opt/ros/jazzy"
set load to "/bin/bash -c 'source " & root & "/setup.bash; cd ~; exec "
set names to {"Terminal with ROS 2", "RViz"}
try
	do shell script "test -f " & root & "/extended/environment.sh"
	set end of names to "Gazebo"
end try
set choice to choose from list names with title "ROS 2 Jazzy" with prompt "What do you want to open?" default items {"Terminal with ROS 2"} OK button name "Open"
if choice is false then return
set choice to item 1 of choice
if choice is "RViz" then
	do shell script load & "rviz2' >/dev/null 2>&1 &"
else if choice is "Gazebo" then
	do shell script load & "gz sim -r shapes.sdf' >/dev/null 2>&1 &"
else
	do shell script "/usr/bin/open -a Terminal " & quoted form of (root & "/terminal.command")
end if
