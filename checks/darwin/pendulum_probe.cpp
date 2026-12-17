// Copyright 2026 Apple ROS contributors
// SPDX-License-Identifier: Apache-2.0

#include <cassert>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <memory>
#include <stdexcept>
#include <thread>

#include "pendulum_control/pendulum_motor.hpp"
#include "pendulum_control/pendulum_controller.hpp"

using namespace std::chrono_literals;

int main()
{
  using pendulum_msgs::msg::JointCommand;
  using pendulum_msgs::msg::JointState;
  for (int round = 0; round < 10; ++round) {
    pendulum_control::PendulumMotor motor(970us, {});
    pendulum_control::PendulumController controller(960us, {});
    auto deadline = std::chrono::steady_clock::now() + 1s;
    while (!motor.next_message_ready() && std::chrono::steady_clock::now() < deadline) {
      std::this_thread::sleep_for(1ms);
    }
    assert(motor.next_message_ready());
    assert(motor.get_next_sensor_message().velocity < 0);
    for (int i = 0; i < 32; ++i) {
      const double setpoint = i < 16 ? M_PI / 2 : 0.25;
      controller.set_command(setpoint);
      auto sample = std::make_shared<JointState>(motor.get_next_sensor_message());
      assert(std::isfinite(sample->position) && std::isfinite(sample->velocity));
      assert(sample->position >= 0 && sample->position <= M_PI);
      controller.on_sensor_message(sample);
      assert(controller.next_message_ready());
      auto cmd = std::make_shared<JointCommand>(controller.get_next_command_message());
      assert(std::abs(cmd->position - setpoint) < 1e-12);
      motor.on_command_message(cmd);
      std::this_thread::sleep_for(1ms);
    }
    assert(motor.messages_received == 32 && controller.messages_received == 32);
    assert(motor.get_properties().mass == 0.01);
    assert(!motor.done());
    motor.set_done(true);
  }
  std::puts("Pendulum PID and threaded physics passed 320 iterations over 10 lifetimes");
}
