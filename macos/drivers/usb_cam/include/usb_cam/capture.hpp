// macOS camera capture behind a plain C++ interface.
#pragma once
#include <cstdint>
#include <functional>
#include <memory>
#include <string>
#include <vector>

namespace usb_cam
{

struct CameraDevice
{
  std::string id;     // stable across reboots and ports where the camera allows it
  std::string name;
  std::string kind;   // "built-in", "external" or "iphone"
  std::vector<std::string> formats;  // "1280x720 @ 1-30 fps"
};

struct Frame
{
  uint32_t width = 0;
  uint32_t height = 0;
  uint32_t step = 0;            // 0 for jpeg
  std::string encoding;         // a ROS image encoding, or "jpeg"
  int64_t stamp_ns = 0;         // capture time, system clock
  std::vector<uint8_t> data;
};

struct CaptureConfig
{
  std::string device = "/dev/video0";
  int width = 640;
  int height = 480;
  double fps = 30.0;
  std::string pixel_format = "rgb8";
};

struct Controls
{
  bool auto_exposure = true;
  bool auto_white_balance = true;
  bool auto_focus = false;
};

// Built-in first, then USB, then iPhone, so an index never lands on a phone
// unless it is the only camera left.
std::vector<CameraDevice> list_cameras();

// Maps a usb_cam pixel_format name to the encoding published for it.
// Throws std::invalid_argument for a name that is not supported.
std::string encoding_for(const std::string & pixel_format);

class Capture
{
public:
  using FrameCallback = std::function<void (Frame &&)>;
  using LogCallback = std::function<void (const std::string &)>;

  // Throws std::runtime_error with a message meant for the user.
  Capture(const CaptureConfig & config, FrameCallback on_frame, LogCallback on_warning);
  ~Capture();

  void start();
  void stop();    // no callback runs after this returns
  bool running() const;
  // Returns what the device could not do; empty when all was applied.
  std::vector<std::string> apply(const Controls & controls);
  std::string description() const;

private:
  struct Impl;
  std::unique_ptr<Impl> impl_;
};

}  // namespace usb_cam
