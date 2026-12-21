#include <chrono>
#include <image_transport/image_transport.hpp>
#include <rclcpp/rclcpp.hpp>
#include <tf2_ros/transform_broadcaster.h>
#include "greeting_msgs/msg/greeting.hpp"

int main(int argc, char ** argv)
{
  rclcpp::init(argc, argv);
  auto node = std::make_shared<rclcpp::Node>("sender");
  tf2_ros::TransformBroadcaster broadcaster(node);
  auto out = node->create_publisher<greeting_msgs::msg::Greeting>("greeting", 10);
  int number = 0;
  auto timer = node->create_wall_timer(std::chrono::milliseconds(200), [&] {
      greeting_msgs::msg::Greeting message;
      message.text = "hello";
      message.number = ++number;
      out->publish(message);
    });
  rclcpp::spin(node);
  rclcpp::shutdown();
}
