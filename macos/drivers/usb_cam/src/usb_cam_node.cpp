// The usb_cam node for macOS: image_raw, camera_info and set_capture.
#include <functional>
#include <memory>
#include <mutex>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

#include "camera_info_manager/camera_info_manager.hpp"
#include "image_transport/image_transport.hpp"
#include "rclcpp/rclcpp.hpp"
#include "rclcpp_components/register_node_macro.hpp"
#include "sensor_msgs/msg/camera_info.hpp"
#include "sensor_msgs/msg/compressed_image.hpp"
#include "sensor_msgs/msg/image.hpp"
#include "std_srvs/srv/set_bool.hpp"
#include "usb_cam/capture.hpp"

namespace usb_cam
{

class UsbCamNode : public rclcpp::Node
{
public:
  explicit UsbCamNode(const rclcpp::NodeOptions & options)
  : Node("usb_cam", options)
  {
    CaptureConfig config;
    config.device = declare_parameter("video_device", "/dev/video0");
    config.width = static_cast<int>(declare_parameter("image_width", 640));
    config.height = static_cast<int>(declare_parameter("image_height", 480));
    config.fps = declare_parameter("framerate", 30.0);
    config.pixel_format = declare_parameter("pixel_format", "rgb8");
    frame_id_ = declare_parameter("frame_id", "default_cam");
    const auto name = declare_parameter("camera_name", "default_cam");
    const auto url = declare_parameter("camera_info_url", "");
    controls_.auto_exposure = declare_parameter("autoexposure", true);
    controls_.auto_white_balance = declare_parameter("auto_white_balance", true);
    controls_.auto_focus = declare_parameter("autofocus", false);

    // Accepted so that Linux parameter files load; macOS offers no such control.
    for (const char * p : {"brightness", "contrast", "saturation", "sharpness", "gain", "focus"}) {
      if (declare_parameter(p, -1) >= 0) {
        RCLCPP_WARN(get_logger(), "'%s' is ignored: macOS does not expose it", p);
      }
    }
    const int white = static_cast<int>(declare_parameter("white_balance", 4000));
    const int exposure = static_cast<int>(declare_parameter("exposure", 100));
    if ((!controls_.auto_white_balance && white != 4000) ||
      (!controls_.auto_exposure && exposure != 100))
    {
      RCLCPP_WARN(get_logger(), "Manual white_balance and exposure values are ignored: macOS "
        "can only lock them at their current level");
    }
    declare_parameter("io_method", "mmap");
    declare_parameter("av_device_format", "YUV422P");
    declare_parameter("skip_device_check", false);

    info_ = std::make_unique<camera_info_manager::CameraInfoManager>(
      get_node_base_interface(), get_node_services_interface(), get_node_logging_interface(),
      name, url, rmw_qos_profile_system_default);
    if (!info_->isCalibrated()) {
      sensor_msgs::msg::CameraInfo blank;
      blank.width = config.width;
      blank.height = config.height;
      info_->setCameraInfo(blank);
    }

    compressed_ = encoding_for(config.pixel_format) == "jpeg";
    if (compressed_) {
      jpeg_pub_ = create_publisher<sensor_msgs::msg::CompressedImage>("image_raw/compressed", 10);
      info_pub_ = create_publisher<sensor_msgs::msg::CameraInfo>("camera_info", 10);
    } else {
      image_pub_ = image_transport::create_camera_publisher(this, "image_raw", rclcpp::QoS(10).get_rmw_qos_profile());
    }

    capture_ = std::make_unique<Capture>(
      config, [this](Frame && f) {publish(std::move(f));},
      [this](const std::string & m) {
        RCLCPP_WARN_THROTTLE(get_logger(), *get_clock(), 2000, "%s", m.c_str());
      });
    capture_->start();
    apply_controls();
    RCLCPP_INFO(
      get_logger(), "Publishing %dx%d %s at up to %g fps from %s", config.width, config.height,
      encoding_for(config.pixel_format).c_str(), config.fps, capture_->description().c_str());

    service_ = create_service<std_srvs::srv::SetBool>(
      "set_capture",
      [this](const std_srvs::srv::SetBool::Request::SharedPtr request,
      std_srvs::srv::SetBool::Response::SharedPtr response) {
        try {
          if (request->data) {capture_->start(); apply_controls();} else {capture_->stop();}
          response->success = true;
          response->message = request->data ? "Start Capturing" : "Stop Capturing";
        } catch (const std::exception & e) {
          response->success = false;
          response->message = e.what();
        }
      });
    on_set_ = add_on_set_parameters_callback(
      [](const std::vector<rclcpp::Parameter> & parameters) {
        rcl_interfaces::msg::SetParametersResult result;
        result.successful = true;
        for (const auto & p : parameters) {
          const auto & n = p.get_name();
          if (n == "video_device" || n == "image_width" || n == "image_height" ||
            n == "framerate" || n == "pixel_format" || n == "frame_id" || n == "camera_name" ||
            n == "camera_info_url")
          {
            result.successful = false;
            result.reason = n + " can only be set when the node starts";
          }
        }
        return result;
      });
    after_set_ = add_post_set_parameters_callback(
      [this](const std::vector<rclcpp::Parameter> & parameters) {
        bool changed = false;
        for (const auto & p : parameters) {
          const auto & n = p.get_name();
          if (n == "autoexposure") {controls_.auto_exposure = p.as_bool(); changed = true;}
          if (n == "auto_white_balance") {
            controls_.auto_white_balance = p.as_bool(); changed = true;
          }
          if (n == "autofocus") {controls_.auto_focus = p.as_bool(); changed = true;}
        }
        if (changed) {apply_controls();}
      });
  }

  // Frames arrive on their own thread, so stop them before members go away.
  ~UsbCamNode() override {capture_.reset();}

private:
  void apply_controls()
  {
    for (const auto & what : capture_->apply(controls_)) {
      RCLCPP_WARN(get_logger(), "This camera does not support: %s", what.c_str());
    }
  }

  void publish(Frame && frame)
  {
    if (!rclcpp::ok()) {return;}
    std_msgs::msg::Header header;
    header.frame_id = frame_id_;
    header.stamp = rclcpp::Time(frame.stamp_ns);
    auto info = std::make_shared<sensor_msgs::msg::CameraInfo>(info_->getCameraInfo());
    info->header = header;
    if (compressed_) {
      auto message = std::make_unique<sensor_msgs::msg::CompressedImage>();
      message->header = header;
      message->format = "jpeg";
      message->data = std::move(frame.data);
      jpeg_pub_->publish(std::move(message));
      info_pub_->publish(*info);
      return;
    }
    auto message = std::make_shared<sensor_msgs::msg::Image>();
    message->header = header;
    message->width = frame.width;
    message->height = frame.height;
    message->step = frame.step;
    message->encoding = frame.encoding;
    message->is_bigendian = 0;
    message->data = std::move(frame.data);
    image_pub_.publish(message, info);
  }

  std::string frame_id_;
  Controls controls_;
  bool compressed_ = false;
  std::unique_ptr<camera_info_manager::CameraInfoManager> info_;
  image_transport::CameraPublisher image_pub_;
  rclcpp::Publisher<sensor_msgs::msg::CompressedImage>::SharedPtr jpeg_pub_;
  rclcpp::Publisher<sensor_msgs::msg::CameraInfo>::SharedPtr info_pub_;
  rclcpp::Service<std_srvs::srv::SetBool>::SharedPtr service_;
  rclcpp::node_interfaces::OnSetParametersCallbackHandle::SharedPtr on_set_;
  rclcpp::node_interfaces::PostSetParametersCallbackHandle::SharedPtr after_set_;
  std::unique_ptr<Capture> capture_;
};

std::shared_ptr<rclcpp::Node> make_node(const rclcpp::NodeOptions & options)
{
  return std::make_shared<UsbCamNode>(options);
}

}  // namespace usb_cam

RCLCPP_COMPONENTS_REGISTER_NODE(usb_cam::UsbCamNode)
