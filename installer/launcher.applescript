set root to "/opt/ros/jazzy"
set choice to button returned of (display dialog "ROS 2 Jazzy" & return & return & "Open a Terminal with ROS ready, or start RViz." buttons {"Cancel", "RViz", "Terminal"} default button "Terminal" cancel button "Cancel" with title "ROS 2 Jazzy")
if choice is "Terminal" then
	do shell script "/usr/bin/open -a Terminal " & quoted form of (root & "/terminal.command")
else
	do shell script "/bin/bash -c 'source " & root & "/setup.bash; cd ~; exec rviz2' >/dev/null 2>&1 &"
end if
