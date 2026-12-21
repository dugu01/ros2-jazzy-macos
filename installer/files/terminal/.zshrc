unset ZDOTDIR
HISTFILE=$HOME/.zsh_history
[[ -f $HOME/.zshrc ]] && source "$HOME/.zshrc"
source /opt/ros/jazzy/setup.zsh
print 'ROS 2 Jazzy is ready. Try: ros2 run demo_nodes_cpp talker'
