// Stand-alone executable: reports start-up problems instead of aborting.
#include <exception>
#include <memory>

#include "rclcpp/rclcpp.hpp"

namespace usb_cam
{
std::shared_ptr<rclcpp::Node> make_node(const rclcpp::NodeOptions & options);
}

int main(int argc, char ** argv)
{
  rclcpp::init(argc, argv);
  int status = 0;
  try {
    rclcpp::spin(usb_cam::make_node(rclcpp::NodeOptions()));
  } catch (const std::exception & e) {
    RCLCPP_FATAL(rclcpp::get_logger("usb_cam"), "%s", e.what());
    status = 1;
  }
  rclcpp::shutdown();
  return status;
}
