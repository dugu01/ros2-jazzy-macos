// Copyright 2015 Open Source Robotics Foundation, Inc.
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.

#ifndef PENDULUM_CONTROL__PENDULUM_MOTOR_HPP_
#define PENDULUM_CONTROL__PENDULUM_MOTOR_HPP_

// Needed for M_PI on Windows
#ifdef _MSC_VER
#ifndef _USE_MATH_DEFINES
#define _USE_MATH_DEFINES
#endif
#endif

#ifdef __APPLE__
#include <pthread.h>

#include <atomic>
#include <cerrno>
#include <cstdio>
#include <mutex>
#include <system_error>
#endif
#include <chrono>
#include <cmath>
#include <memory>

#include "rttest/rttest.h"
#include "rttest/utils.hpp"

#include "pendulum_msgs/msg/joint_command.hpp"
#include "pendulum_msgs/msg/joint_state.hpp"

#ifndef GRAVITY
#define GRAVITY 9.80665
#endif

namespace pendulum_control
{

/// Struct representing the physical properties of the pendulum.
struct PendulumProperties
{
  /// Mass of the weight on the end of the pendulum in kilograms
  double mass = 0.01;
  /// Length of the pendulum in meters
  double length = 0.5;
};

/// Struct representing the dynamic/kinematic state of the pendulum.
struct PendulumState
{
  /// Angle from the ground in radians
  double position = 0;
  /// Angular velocity in radians/sec
  double velocity = 0;
  /// Angular acceleration in radians/sec^2
  double acceleration = 0;
  /// Torque on the joint (currently unused)
  double torque = 0;
};

/// Represents the physical state of the pendulum, the controlling motor, and the position sensor.
class PendulumMotor
{
public:
  /// Default constructor.
  /**
   * \param[in] period Time between sending messages.
   * \param[in] properties Physical properties of the pendulum.
   */
  PendulumMotor(std::chrono::nanoseconds period, PendulumProperties properties)
  : publish_period_(period), properties_(properties),
    physics_update_period_(std::chrono::nanoseconds(1000000)),
    message_ready_(false), done_(false)
  {
    // Calculate physics engine timestep.
    dt_ = physics_update_period_.count() / (1000.0 * 1000.0 * 1000.0);
    uint64_to_timespec(physics_update_period_.count(), &physics_update_timespec_);

    // Initialize a separate high-priority thread to run the physics update loop.
#ifdef __APPLE__
    const int status = pthread_create(
      &physics_update_thread_, nullptr, &PendulumMotor::physics_update_wrapper, this);
    if (status) {
      throw std::system_error(status, std::generic_category(), "Pendulum physics thread");
    }
#else
    pthread_attr_init(&thread_attr_);
    sched_param thread_param;
    thread_param.sched_priority = 90;
    pthread_attr_setschedparam(&thread_attr_, &thread_param);
    pthread_attr_setschedpolicy(&thread_attr_, SCHED_RR);
    pthread_create(
      &physics_update_thread_, &thread_attr_,
      &pendulum_control::PendulumMotor::physics_update_wrapper, this);
#endif
  }

#ifdef __APPLE__
  ~PendulumMotor()
  {
    set_done(true);
    pthread_join(physics_update_thread_, nullptr);
  }
#endif

  /// Update the position of motor based on the command.
  // \param[in] msg Received command.
  void on_command_message(pendulum_msgs::msg::JointCommand::ConstSharedPtr msg)
  {
#ifdef __APPLE__
    std::lock_guard<std::mutex> lock(state_mutex_);
#endif
    ++messages_received;
    // Assume direct, instantaneous position control
    // (It would be more realistic to simulate a motor model)
    state_.position = msg->position;

    // Enforce position limits
    if (state_.position > M_PI) {
      state_.position = M_PI;
    } else if (state_.position < 0) {
      state_.position = 0;
    }

    if (std::isnan(state_.position)) {
      throw std::runtime_error("Tried to set state to NaN in on_command_message callback");
    }
  }

  /// Return the next sensor message calculated by the physics engine.
  // \return The sensor message
  const pendulum_msgs::msg::JointState & get_next_sensor_message() const
  {
#ifdef __APPLE__
    // The single executor reads a stable snapshot while physics advances.
    std::lock_guard<std::mutex> lock(state_mutex_);
    sensor_snapshot_ = sensor_message_;
    return sensor_snapshot_;
#else
    return sensor_message_;
#endif
  }

  /// Get the status of the next message
  // \return True if the message is ready to be published.
  bool next_message_ready() const
  {
    return message_ready_;
  }

  /// Set the boolean to signal that the physics engine should finish.
  // \param[in] done True if the physics engine should stop.
  void set_done(bool done)
  {
    done_ = done;
  }

  /// Get the status of the physics engine.
  // \return True if the physics engine is running, false otherwise.
  bool done() const
  {
    return done_;
  }

  /// Get the update rate of the publisher.
  // \return The update rate as a std::chrono::duration.
  std::chrono::nanoseconds get_publish_period() const
  {
    return publish_period_;
  }

  /// Get the current position of the pendulum.
  // \return Position of the pendulum.
  double get_position() const
  {
#ifdef __APPLE__
    std::lock_guard<std::mutex> lock(state_mutex_);
#endif
    return state_.position;
  }

  /// Get the current state of the pendulum.
  // \return State of the pendulum.
  PendulumState get_state() const
  {
#ifdef __APPLE__
    std::lock_guard<std::mutex> lock(state_mutex_);
#endif
    return state_;
  }

  /// Set the state of the pendulum.
  // \param[in] state State to set.
  void set_state(const PendulumState & state)
  {
#ifdef __APPLE__
    std::lock_guard<std::mutex> lock(state_mutex_);
#endif
    state_ = state;
  }

  /// Get the physical properties of the pendulum.
  // \return Properties of the pendulum.
  const PendulumProperties & get_properties() const
  {
#ifdef __APPLE__
    std::lock_guard<std::mutex> lock(state_mutex_);
    properties_snapshot_ = properties_;
    return properties_snapshot_;
#else
    return properties_;
#endif
  }

  /// Set the properties of the pendulum.
  // \param[in] properties Properties to set.
  void set_properties(const PendulumProperties & properties)
  {
#ifdef __APPLE__
    std::lock_guard<std::mutex> lock(state_mutex_);
#endif
    properties_ = properties;
  }

  /// Count the number of messages received (number of times the callback fired).
  size_t messages_received = 0;

private:
  static void * physics_update_wrapper(void * args)
  {
    PendulumMotor * motor = static_cast<PendulumMotor *>(args);
    if (!motor) {
      return NULL;
    }
    return motor->physics_update();
  }
  // Set kinematic and dynamic properties of the pendulum based on state inputs
  void * physics_update()
  {
#ifdef __APPLE__
    const int priority = sched_get_priority_max(SCHED_RR);
    if (priority <= 0 || rttest_set_sched_priority(priority - 1, SCHED_RR) != 0) {
      perror("Could not set physics thread priority and policy");
    }
    if (rttest_prefault_stack_size(64 * 1024) != 0) {
      perror("Could not prefault physics thread stack");
    }
#else
    rttest_lock_and_prefault_dynamic();
#endif
    while (!done_) {
      update_physics_state();
      // High resolution sleep outside the state lock.
#ifdef __APPLE__
      timespec remaining = physics_update_timespec_;
      while (nanosleep(&remaining, &remaining) != 0) {
        if (errno != EINTR) {
          perror("Pendulum physics sleep failed");
          set_done(true);
          return nullptr;
        }
      }
#else
      clock_nanosleep(CLOCK_MONOTONIC, 0, &physics_update_timespec_, NULL);
#endif
    }
    return 0;
  }

  void update_physics_state()
  {
#ifdef __APPLE__
    std::lock_guard<std::mutex> lock(state_mutex_);
#endif
    state_.acceleration = GRAVITY * std::sin(state_.position - M_PI / 2.0) / properties_.length +
      state_.torque / (properties_.mass * properties_.length * properties_.length);
    state_.velocity += state_.acceleration * dt_;
    state_.position += state_.velocity * dt_;
    if (state_.position > M_PI) {
      state_.position = M_PI;
    } else if (state_.position < 0) {
      state_.position = 0;
    }

    if (std::isnan(state_.position)) {
      throw std::runtime_error("Tried to set state to NaN in on_command_message callback");
    }

    sensor_message_.velocity = state_.velocity;
    // Simulate a noisy sensor on position
    sensor_message_.position = state_.position;

    message_ready_ = true;
  }

  // motor should publish more frequently than the controller
  std::chrono::nanoseconds publish_period_;

  // Physics should update most frequently, in separate RT thread
  timespec physics_update_timespec_;
  double dt_;

  // Physical qualities of the pendulum
  /*
       M
        \
         \ length
       p  \
     0 ----------- pi
   */

  PendulumProperties properties_;
  PendulumState state_;

  std::chrono::nanoseconds physics_update_period_;
  pendulum_msgs::msg::JointState sensor_message_;
#ifdef __APPLE__
  mutable std::mutex state_mutex_;
  mutable pendulum_msgs::msg::JointState sensor_snapshot_;
  mutable PendulumProperties properties_snapshot_;
  std::atomic<bool> message_ready_;
  std::atomic<bool> done_;
#else
  bool message_ready_;
  bool done_;
  pthread_attr_t thread_attr_;
#endif
  pthread_t physics_update_thread_;
};

}  // namespace pendulum_control

#endif  // PENDULUM_CONTROL__PENDULUM_MOTOR_HPP_
