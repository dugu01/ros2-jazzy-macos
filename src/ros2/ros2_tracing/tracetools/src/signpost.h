// Copyright 2026 Apple ROS contributors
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


#ifndef SIGNPOST_H_
#define SIGNPOST_H_

#include <os/signpost.h>
#include <pthread.h>

// One subsystem per process. Cache it without a race on first use.
static os_log_t ros_log;
static pthread_once_t ros_log_once = PTHREAD_ONCE_INIT;

static void init_ros_log(void)
{
  ros_log = os_log_create("org.ros2.tracetools", "ros2");
}

static os_log_t ros_signpost_log(void)
{
  pthread_once(&ros_log_once, init_ros_log);
  return ros_log;
}

// Keep statically named events for Instruments. Pointers and strings are private.
// The GID argument is an opaque buffer, never interpret it as a C string.
#define ROS_SIGNPOST(...) ROS_SIGNPOST_IMPL(__VA_ARGS__, 0)
#define ROS_SIGNPOST_IMPL(name, ...) \
  os_signpost_event_emit(ros_signpost_log(), OS_SIGNPOST_ID_EXCLUSIVE, #name, \
    ROS_FORMAT_ ## name(__VA_ARGS__))

#define ROS_FORMAT_rclcpp_executor_get_next_ready(...) ""
#define ROS_FORMAT_rcl_init(context_handle, ...) \
  "context_handle=%{private}p", \
  context_handle
#define ROS_FORMAT_rcl_node_init(node_handle, rmw_handle, node_name, node_namespace, ...) \
  "node_handle=%{private}p rmw_handle=%{private}p node_name=%{private}s " \
  "node_namespace=%{private}s", \
  node_handle, rmw_handle, node_name, node_namespace
#define ROS_FORMAT_rmw_publisher_init(rmw_publisher_handle, gid, ...) \
  "rmw_publisher_handle=%{private}p gid=%{private}p", \
  rmw_publisher_handle, gid
#define ROS_FORMAT_rcl_publisher_init( \
    publisher_handle, node_handle, rmw_publisher_handle, topic_name, queue_depth, ...) \
  "publisher_handle=%{private}p node_handle=%{private}p rmw_publisher_handle=%{private}p " \
  "topic_name=%{private}s queue_depth=%zu", \
  publisher_handle, node_handle, rmw_publisher_handle, topic_name, queue_depth
#define ROS_FORMAT_rclcpp_publish(message, ...) \
  "message=%{private}p", \
  message
#define ROS_FORMAT_rclcpp_intra_publish(publisher_handle, message, ...) \
  "publisher_handle=%{private}p message=%{private}p", \
  publisher_handle, message
#define ROS_FORMAT_rcl_publish(publisher_handle, message, ...) \
  "publisher_handle=%{private}p message=%{private}p", \
  publisher_handle, message
#define ROS_FORMAT_rmw_publish(rmw_publisher_handle, message, timestamp, ...) \
  "rmw_publisher_handle=%{private}p message=%{private}p timestamp=%lld", \
  rmw_publisher_handle, message, timestamp
#define ROS_FORMAT_rmw_subscription_init(rmw_subscription_handle, gid, ...) \
  "rmw_subscription_handle=%{private}p gid=%{private}p", \
  rmw_subscription_handle, gid
#define ROS_FORMAT_rcl_subscription_init( \
    subscription_handle, node_handle, rmw_subscription_handle, topic_name, queue_depth, ...) \
  "subscription_handle=%{private}p node_handle=%{private}p rmw_subscription_handle=%{private}p " \
  "topic_name=%{private}s queue_depth=%zu", \
  subscription_handle, node_handle, rmw_subscription_handle, topic_name, queue_depth
#define ROS_FORMAT_rclcpp_subscription_init(subscription_handle, subscription, ...) \
  "subscription_handle=%{private}p subscription=%{private}p", \
  subscription_handle, subscription
#define ROS_FORMAT_rclcpp_subscription_callback_added(subscription, callback, ...) \
  "subscription=%{private}p callback=%{private}p", \
  subscription, callback
#define ROS_FORMAT_rmw_take(rmw_subscription_handle, message, source_timestamp, taken, ...) \
  "rmw_subscription_handle=%{private}p message=%{private}p source_timestamp=%lld taken=%d", \
  rmw_subscription_handle, message, source_timestamp, taken
#define ROS_FORMAT_rcl_take(message, ...) \
  "message=%{private}p", \
  message
#define ROS_FORMAT_rclcpp_take(message, ...) \
  "message=%{private}p", \
  message
#define ROS_FORMAT_rcl_service_init( \
    service_handle, node_handle, rmw_service_handle, service_name, ...) \
  "service_handle=%{private}p node_handle=%{private}p rmw_service_handle=%{private}p " \
  "service_name=%{private}s", \
  service_handle, node_handle, rmw_service_handle, service_name
#define ROS_FORMAT_rclcpp_service_callback_added(service_handle, callback, ...) \
  "service_handle=%{private}p callback=%{private}p", \
  service_handle, callback
#define ROS_FORMAT_rcl_client_init( \
    client_handle, node_handle, rmw_client_handle, service_name, ...) \
  "client_handle=%{private}p node_handle=%{private}p rmw_client_handle=%{private}p " \
  "service_name=%{private}s", \
  client_handle, node_handle, rmw_client_handle, service_name
#define ROS_FORMAT_rcl_timer_init(timer_handle, period, ...) \
  "timer_handle=%{private}p period=%lld", \
  timer_handle, period
#define ROS_FORMAT_rclcpp_timer_callback_added(timer_handle, callback, ...) \
  "timer_handle=%{private}p callback=%{private}p", \
  timer_handle, callback
#define ROS_FORMAT_rclcpp_timer_link_node(timer_handle, node_handle, ...) \
  "timer_handle=%{private}p node_handle=%{private}p", \
  timer_handle, node_handle
#define ROS_FORMAT_rclcpp_callback_register(callback, function_symbol, ...) \
  "callback=%{private}p function_symbol=%{private}s", \
  callback, function_symbol
#define ROS_FORMAT_callback_start(callback, is_intra_process, ...) \
  "callback=%{private}p is_intra_process=%d", \
  callback, is_intra_process
#define ROS_FORMAT_callback_end(callback, ...) \
  "callback=%{private}p", \
  callback
#define ROS_FORMAT_rcl_lifecycle_state_machine_init(node_handle, state_machine, ...) \
  "node_handle=%{private}p state_machine=%{private}p", \
  node_handle, state_machine
#define ROS_FORMAT_rcl_lifecycle_transition(state_machine, start_label, goal_label, ...) \
  "state_machine=%{private}p start_label=%{private}s goal_label=%{private}s", \
  state_machine, start_label, goal_label
#define ROS_FORMAT_rclcpp_executor_wait_for_work(timeout, ...) \
  "timeout=%lld", \
  timeout
#define ROS_FORMAT_rclcpp_executor_execute(handle, ...) \
  "handle=%{private}p", \
  handle
#define ROS_FORMAT_rclcpp_ipb_to_subscription(ipb, subscription, ...) \
  "ipb=%{private}p subscription=%{private}p", \
  ipb, subscription
#define ROS_FORMAT_rclcpp_buffer_to_ipb(buffer, ipb, ...) \
  "buffer=%{private}p ipb=%{private}p", \
  buffer, ipb
#define ROS_FORMAT_rclcpp_construct_ring_buffer(buffer, capacity, ...) \
  "buffer=%{private}p capacity=%llu", \
  buffer, capacity
#define ROS_FORMAT_rclcpp_ring_buffer_enqueue(buffer, index, size, overwritten, ...) \
  "buffer=%{private}p index=%llu size=%llu overwritten=%d", \
  buffer, index, size, overwritten
#define ROS_FORMAT_rclcpp_ring_buffer_dequeue(buffer, index, size, ...) \
  "buffer=%{private}p index=%llu size=%llu", \
  buffer, index, size
#define ROS_FORMAT_rclcpp_ring_buffer_clear(buffer, ...) \
  "buffer=%{private}p", \
  buffer

#endif  // SIGNPOST_H_
