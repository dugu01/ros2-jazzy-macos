#!/bin/bash
# Run the package tests and the simulated robots of everything setup.sh builds, one after the other. Takes hours.
# Leave the computer alone meanwhile, since robots drive in real time. A repeated call runs only what has not passed yet:
# failed steps again, and within them only the failed package tests.
# Pass names to repeat them, such as "nav2" for all steps that begin with it or "nav2-drive" for one.
kind=test
source "$(dirname "$0")/steps.sh"
prefix="$PWD/.pixi/envs/default"
fast=rmw_fastrtps_cpp
cyclone=rmw_cyclonedds_cpp
lab=extended/navigation/evidence/lab/lab.yaml
route=extended/navigation/route.sh
office=extended/navigation/large.sh

drive_office() {
  local map=extended/navigation/evidence/office/office.yaml
  bash $office map &&
    bash $office graph --map "$(ls -td extended/reports/route.*/office.yaml | head -1)" &&
    bash $office relocate --map $map &&
    bash $office patrol --map $map --minutes "${PATROL_MINUTES:-10}"
}

step gazebo "$prefix/bin/python" extended/harmonic_tests.py
step dart env PATH="$prefix/bin:$PATH" ctest --test-dir extended/dart/build/native -j1 --output-on-failure
step bridge bash extended/workflow/check-bridge.sh
step cv_bridge bash extended/focused.sh cv_bridge
step scout-fast env SCOUT_ENGINE=dart SCOUT_ROBOT=1 RMW_IMPLEMENTATION=$fast bash extended/workflow/run.sh
step scout-cyclone env SCOUT_ENGINE=dart SCOUT_ROBOT=1 RMW_IMPLEMENTATION=$cyclone bash extended/workflow/run.sh
step navigation-packages bash extended/navigation/test.sh
step navigation-priority bash extended/navigation/priority.sh
step navigation-map bash extended/navigation/map.sh
step navigation-mapping bash $route --mapping --detour
step navigation-cancel bash $route --mapping --cancel
step navigation-blocked bash $route --blocked
step navigation-dynamic bash $route --dynamic
step navigation-recover bash $route --recover
step navigation-laps bash $route --laps 5 --detour --localize $lab
step navigation-window bash $route --gui --detour --localize $lab
step navigation-office drive_office
step navigation-bigmap bash extended/navigation/bigmap.sh
step control-packages bash extended/control/test.sh
step control-drive bash extended/control/drive.sh
step control-gazebo bash extended/control/drive.sh --gazebo
step moveit-packages bash extended/moveit/test.sh
step moveit-arm bash extended/moveit/arm.sh
step devices-packages bash extended/devices/test.sh
step devices-check bash extended/devices/check.sh
step nav2-packages bash extended/nav2/test.sh
step nav2-drive with $fast bash extended/nav2/drive.sh
step nav2-composed with $cyclone bash extended/nav2/drive.sh --composed
step nav2-loopback bash extended/nav2/drive.sh --loopback
step nav2-reset bash extended/nav2/reset.sh
step rendering-packages bash extended/rendering/test.sh
step rendering-check with $cyclone bash extended/rendering/check.sh
step rendering-fast with $fast bash extended/rendering/check.sh
step rendering-drive bash extended/rendering/drive.sh
step rendering-blind bash extended/rendering/drive.sh --blind
if [[ ${#failed[@]} == 0 ]]; then echo "All steps passed."; else echo "Failed: ${failed[*]}" >&2; exit 1; fi
