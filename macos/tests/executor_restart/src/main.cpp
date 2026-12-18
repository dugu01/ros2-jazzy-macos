// Stop and restart a MultiThreadedExecutor many times, then check that its timer
// still runs. Scenario from https://github.com/ros2/rclcpp/pull/3487.
#include <atomic>
#include <chrono>
#include <cstdio>
#include <memory>
#include <thread>

#include "rclcpp/rclcpp.hpp"

using namespace std::chrono_literals;

int main(int argc, char ** argv)
{
  rclcpp::init(argc, argv);
  auto node = std::make_shared<rclcpp::Node>("executor_restart");
  rclcpp::executors::MultiThreadedExecutor executor(rclcpp::ExecutorOptions(), 0, true);

  auto group = node->create_callback_group(rclcpp::CallbackGroupType::MutuallyExclusive);
  std::atomic_int calls{0};
  auto timer = node->create_wall_timer(100us, [&calls]() {calls++;}, group);
  auto cancel_group = node->create_callback_group(rclcpp::CallbackGroupType::Reentrant);
  auto cancel_timer = node->create_wall_timer(2ms, [&executor]() {executor.cancel();}, cancel_group);
  executor.add_node(node);

  const int rounds = argc > 1 ? std::atoi(argv[1]) : 3000;
  int stuck = -1;
  for (int i = 0; i < rounds && stuck < 0; ++i) {
    executor.spin();
    if (!group->can_be_taken_from().load()) {stuck = i + 1;}
  }
  cancel_timer->cancel();
  const int before = calls;
  std::thread stopper([&executor]() {std::this_thread::sleep_for(1s); executor.cancel();});
  executor.spin();
  stopper.join();
  const int after = calls - before;
  if (stuck > 0) {std::printf("timer group lost at restart %d; ", stuck);}
  std::printf("timer ran %d times in the last second\n", after);
  rclcpp::shutdown();
  return stuck < 0 && after > 0 ? 0 : 1;
}
