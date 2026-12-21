# Shared by setup.bash, setup.zsh and setup.sh. The installation has this fixed place.
export CONDA_PREFIX=/opt/ros/jazzy/.pixi/envs/default
export QT_PLUGIN_PATH="$CONDA_PREFIX/plugins" GVBINDIR="$CONDA_PREFIX/lib/graphviz"
export PATH="$CONDA_PREFIX/bin:$PATH" PYTHONNOUSERSITE=1
export CMAKE_PREFIX_PATH="$CONDA_PREFIX${CMAKE_PREFIX_PATH:+:$CMAKE_PREFIX_PATH}"
