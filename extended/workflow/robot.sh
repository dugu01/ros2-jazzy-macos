# Source after Jazzy activation and domain selection. Stop only our publisher.
start_scout_publisher() {
  "$core/install/lib/robot_state_publisher/robot_state_publisher" "$PWD/scout.urdf" \
    --ros-args -r joint_states:=/scout/joint_states -p use_sim_time:=true \
    -p publish_frequency:=50.0 >"$1" 2>&1 &
  scout_publisher=$!
  trap 'kill "$scout_publisher" 2>/dev/null || true; wait "$scout_publisher" 2>/dev/null || true' EXIT
}
