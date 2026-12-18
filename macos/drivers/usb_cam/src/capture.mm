#include "usb_cam/capture.hpp"
#include "convert.hpp"
#import <AVFoundation/AVFoundation.h>
#include <algorithm>
#include <atomic>
#include <cmath>
#include <ctime>
#include <stdexcept>

using usb_cam::Frame;

@interface UsbCamSink : NSObject <AVCaptureVideoDataOutputSampleBufferDelegate>
@property(nonatomic, copy) void (^handler)(CMSampleBufferRef);
@end
@implementation UsbCamSink
- (void)captureOutput:(AVCaptureOutput *)output
  didOutputSampleBuffer:(CMSampleBufferRef)sample
  fromConnection:(AVCaptureConnection *)connection
{
  (void)output; (void)connection;
  if (self.handler) {self.handler(sample);}
}
@end

namespace usb_cam
{
namespace
{

int rank(AVCaptureDevice * d)
{
  if (d.isContinuityCamera) {return 2;}
  return [d.deviceType isEqualToString:AVCaptureDeviceTypeBuiltInWideAngleCamera] ? 0 : 1;
}

NSArray<AVCaptureDevice *> * devices()
{
  AVCaptureDeviceDiscoverySession * found = [AVCaptureDeviceDiscoverySession
    discoverySessionWithDeviceTypes:@[AVCaptureDeviceTypeBuiltInWideAngleCamera,
      AVCaptureDeviceTypeExternal, AVCaptureDeviceTypeContinuityCamera]
    mediaType:AVMediaTypeVideo position:AVCaptureDevicePositionUnspecified];
  return [found.devices sortedArrayWithOptions:NSSortStable
    usingComparator:^NSComparisonResult(AVCaptureDevice * a, AVCaptureDevice * b) {
      const int ra = rank(a), rb = rank(b);
      if (ra != rb) {return ra < rb ? NSOrderedAscending : NSOrderedDescending;}
      return [a.uniqueID compare:b.uniqueID];
    }];
}

// Accepts "/dev/video1", "1", a unique id, or part of the camera's name.
AVCaptureDevice * find_device(const std::string & wanted)
{
  NSArray<AVCaptureDevice *> * all = devices();
  NSString * text = @(wanted.c_str());
  for (AVCaptureDevice * d in all) {
    if ([d.uniqueID isEqualToString:text]) {return d;}
  }
  const std::string prefix = "/dev/video";
  const std::string number =
    wanted.rfind(prefix, 0) == 0 ? wanted.substr(prefix.size()) : wanted;
  if (!number.empty() && number.size() < 4 &&
    std::all_of(number.begin(), number.end(), [](unsigned char c) {return std::isdigit(c);}))
  {
    const size_t index = std::stoul(number);
    return index < all.count ? all[index] : nil;
  }
  if (text.length == 0) {return nil;}
  for (AVCaptureDevice * d in all) {
    if ([d.localizedName localizedCaseInsensitiveContainsString:text]) {return d;}
  }
  return nil;
}

void require_permission()
{
  AVAuthorizationStatus status =
    [AVCaptureDevice authorizationStatusForMediaType:AVMediaTypeVideo];
  if (status == AVAuthorizationStatusNotDetermined) {
    dispatch_semaphore_t answered = dispatch_semaphore_create(0);
    [AVCaptureDevice requestAccessForMediaType:AVMediaTypeVideo
      completionHandler:^(BOOL) {dispatch_semaphore_signal(answered);}];
    dispatch_semaphore_wait(answered, dispatch_time(DISPATCH_TIME_NOW, 60 * NSEC_PER_SEC));
    status = [AVCaptureDevice authorizationStatusForMediaType:AVMediaTypeVideo];
  }
  if (status != AVAuthorizationStatusAuthorized) {
    throw std::runtime_error(
            "macOS has not allowed camera access. Allow the app you launched this from in "
            "System Settings > Privacy & Security > Camera, then restart that app.");
  }
}

AVFrameRateRange * range_for(AVCaptureDeviceFormat * format, double fps)
{
  AVFrameRateRange * best = nil;
  for (AVFrameRateRange * r in format.videoSupportedFrameRateRanges) {
    if (fps >= r.minFrameRate - 0.01 && fps <= r.maxFrameRate + 0.01) {return r;}
    if (!best || std::abs(r.maxFrameRate - fps) < std::abs(best.maxFrameRate - fps)) {best = r;}
  }
  return best;
}

// Smaller is better: exact size, then same shape and at least as large, then closest.
double cost(AVCaptureDeviceFormat * format, const CaptureConfig & want)
{
  const CMVideoDimensions d = CMVideoFormatDescriptionGetDimensions(format.formatDescription);
  double c = 0;
  if (d.width != want.width || d.height != want.height) {
    const double shape = std::abs(
      static_cast<double>(d.width) / d.height - static_cast<double>(want.width) / want.height);
    c += 1 + shape * 100;
    if (d.width < want.width || d.height < want.height) {c += 50;}
    c += std::abs(static_cast<double>(d.width) * d.height -
        static_cast<double>(want.width) * want.height) / 1e7;
  }
  AVFrameRateRange * r = range_for(format, want.fps);
  if (!r || want.fps > r.maxFrameRate + 0.01) {c += 10;}
  return c;
}

int64_t system_ns()
{
  return static_cast<int64_t>(clock_gettime_nsec_np(CLOCK_REALTIME));
}

// Colour bars with a moving line; shares the conversion path with real cameras.
CVPixelBufferRef make_pattern(const CaptureConfig & c, OSType type, uint64_t n)
{
  CVPixelBufferRef buffer = nullptr;
  NSDictionary * attributes = @{(id)kCVPixelBufferIOSurfacePropertiesKey: @{}};
  if (CVPixelBufferCreate(nullptr, c.width, c.height, type,
      (__bridge CFDictionaryRef)attributes, &buffer) != kCVReturnSuccess) {return nullptr;}
  CVPixelBufferLockBaseAddress(buffer, 0);
  const bool planar = CVPixelBufferIsPlanar(buffer);
  auto * base = static_cast<uint8_t *>(
    planar ? CVPixelBufferGetBaseAddressOfPlane(buffer, 0) : CVPixelBufferGetBaseAddress(buffer));
  const size_t stride =
    planar ? CVPixelBufferGetBytesPerRowOfPlane(buffer, 0) : CVPixelBufferGetBytesPerRow(buffer);
  const int line = static_cast<int>(n * 4 % c.width);
  for (int y = 0; y < c.height; ++y) {
    uint8_t * row = base + y * stride;
    for (int x = 0; x < c.width; ++x) {
      const int bar = 7 - x * 8 / c.width;
      const bool lit = x >= line && x < line + 4;
      if (type == kCVPixelFormatType_32BGRA) {
        row[4 * x + 0] = lit || (bar & 1) ? 255 : 0;
        row[4 * x + 1] = lit || (bar & 4) ? 255 : 0;
        row[4 * x + 2] = lit || (bar & 2) ? 255 : 0;
        row[4 * x + 3] = 255;
      } else {
        const uint8_t luma = lit ? 235 : static_cast<uint8_t>(16 + bar * 28);
        if (planar) {row[x] = luma;
        } else {
          const int y_at = type == kCVPixelFormatType_422YpCbCr8_yuvs ? 0 : 1;
          row[2 * x + y_at] = luma;
          row[2 * x + 1 - y_at] = 128;
        }
      }
    }
  }
  CVPixelBufferUnlockBaseAddress(buffer, 0);
  return buffer;
}

}  // namespace

std::vector<CameraDevice> list_cameras()
{
  @autoreleasepool {
    std::vector<CameraDevice> out;
    for (AVCaptureDevice * d in devices()) {
      static const char * kinds[] = {"built-in", "external", "iphone"};
      CameraDevice info{d.uniqueID.UTF8String, d.localizedName.UTF8String, kinds[rank(d)], {}};
      for (AVCaptureDeviceFormat * f in d.formats) {
        const CMVideoDimensions s = CMVideoFormatDescriptionGetDimensions(f.formatDescription);
        for (AVFrameRateRange * r in f.videoSupportedFrameRateRanges) {
          std::string text = [NSString stringWithFormat:@"%dx%d @ %g-%g fps", s.width, s.height,
            round(r.minFrameRate * 100) / 100, round(r.maxFrameRate * 100) / 100].UTF8String;
          if (std::find(info.formats.begin(), info.formats.end(), text) == info.formats.end()) {
            info.formats.push_back(text);
          }
        }
      }
      out.push_back(std::move(info));
    }
    return out;
  }
}

struct Capture::Impl
{
  CaptureConfig config;
  std::string encoding;
  FrameCallback on_frame;
  LogCallback on_warning;
  std::string description;
  std::atomic<bool> running{false};
  dispatch_queue_t queue = dispatch_queue_create("usb_cam.frames", DISPATCH_QUEUE_SERIAL);

  AVCaptureDevice * device = nil;
  AVCaptureDeviceFormat * format = nil;
  CMTime frame_duration = kCMTimeInvalid;
  AVCaptureSession * session = nil;
  UsbCamSink * sink = nil;
  id error_observer = nil;

  dispatch_source_t pattern_timer = nil;
  uint64_t pattern_count = 0;
  int64_t next_due_ns = 0;

  void deliver(CVPixelBufferRef buffer, int64_t stamp_ns)
  {
    if (!running) {return;}
    Frame frame;
    frame.stamp_ns = stamp_ns;
    if (convert(buffer, encoding, frame)) {
      on_frame(std::move(frame));
    } else {
      on_warning("Dropped a frame that could not be converted");
    }
  }

  // Some cameras cannot run as slowly as asked; thin their frames out.
  bool due(int64_t stamp_ns)
  {
    const auto period = static_cast<int64_t>(1e9 / config.fps);
    if (stamp_ns < next_due_ns - period / 4) {return false;}
    next_due_ns = std::max(next_due_ns + period, stamp_ns + period / 2);
    return true;
  }

  void open_device()
  {
    device = find_device(config.device);
    if (!device) {
      std::string message = "No camera matches video_device '" + config.device + "'. Available:";
      size_t i = 0;
      for (const auto & d : list_cameras()) {
        message += "\n  /dev/video" + std::to_string(i++) + "  " + d.name + " (" + d.kind + ")";
      }
      if (i == 0) {message += " none";}
      throw std::runtime_error(message);
    }
    require_permission();

    for (AVCaptureDeviceFormat * f in device.formats) {
      if (!format || cost(f, config) < cost(format, config)) {format = f;}
    }
    if (!format) {throw std::runtime_error("The camera reports no video formats");}
    AVFrameRateRange * r = range_for(format, config.fps);
    if (r && config.fps >= r.maxFrameRate) {frame_duration = r.minFrameDuration;
    } else if (r && config.fps <= r.minFrameRate) {frame_duration = r.maxFrameDuration;
    } else {frame_duration = CMTimeMakeWithSeconds(1.0 / config.fps, 600000);}
    const double actual = 1.0 / CMTimeGetSeconds(frame_duration);
    if (actual < config.fps - 0.5) {
      on_warning("The camera's fastest rate at this size is " + std::to_string(actual) + " fps");
    }
    const CMVideoDimensions d = CMVideoFormatDescriptionGetDimensions(format.formatDescription);
    if (std::abs(static_cast<double>(d.width) / d.height -
      static_cast<double>(config.width) / config.height) > 0.02)
    {
      on_warning("The camera has no mode shaped like " + std::to_string(config.width) + "x" +
        std::to_string(config.height) + "; the image is stretched from " +
        std::to_string(d.width) + "x" + std::to_string(d.height));
    }

    NSError * error = nil;
    AVCaptureDeviceInput * input = [AVCaptureDeviceInput deviceInputWithDevice:device error:&error];
    if (!input) {
      throw std::runtime_error(
              std::string("Cannot open the camera: ") + error.localizedDescription.UTF8String);
    }
    session = [[AVCaptureSession alloc] init];
    AVCaptureVideoDataOutput * output = [[AVCaptureVideoDataOutput alloc] init];
    output.alwaysDiscardsLateVideoFrames = YES;
    output.videoSettings = @{
      (id)kCVPixelBufferPixelFormatTypeKey: @(capture_format_for(encoding)),
      (id)kCVPixelBufferWidthKey: @(config.width),
      (id)kCVPixelBufferHeightKey: @(config.height)};
    sink = [[UsbCamSink alloc] init];
    Impl * self = this;
    sink.handler = ^(CMSampleBufferRef sample) {
      CVPixelBufferRef buffer = CMSampleBufferGetImageBuffer(sample);
      if (!buffer) {return;}
      // Frame times are on the session clock; move them onto the system clock.
      CMClockRef clock = self->session.synchronizationClock ?: CMClockGetHostTimeClock();
      const CMTime age =
        CMTimeSubtract(CMClockGetTime(clock), CMSampleBufferGetPresentationTimeStamp(sample));
      const int64_t stamp = system_ns() - static_cast<int64_t>(CMTimeGetSeconds(age) * 1e9);
      if (self->due(stamp)) {self->deliver(buffer, stamp);}
    };
    [output setSampleBufferDelegate:sink queue:queue];
    [session beginConfiguration];
    const bool ok = [session canAddInput:input] && [session canAddOutput:output];
    if (ok) {[session addInput:input]; [session addOutput:output];}
    [session commitConfiguration];
    if (!ok) {throw std::runtime_error("The camera cannot be used for video capture");}
    error_observer = [NSNotificationCenter.defaultCenter
      addObserverForName:AVCaptureSessionRuntimeErrorNotification object:session queue:nil
      usingBlock:^(NSNotification * note) {
        NSError * e = note.userInfo[AVCaptureSessionErrorKey];
        self->on_warning(std::string("Camera error: ") + e.localizedDescription.UTF8String);
      }];
    description = std::string(device.localizedName.UTF8String) + ", sensor mode " +
      std::to_string(d.width) + "x" + std::to_string(d.height);
  }
};

Capture::Capture(const CaptureConfig & config, FrameCallback on_frame, LogCallback on_warning)
: impl_(std::make_unique<Impl>())
{
  @autoreleasepool {
    if (config.width < 2 || config.height < 2 || config.width % 2 || config.height % 2 ||
      !(config.fps > 0) || config.fps > 1000)
    {
      throw std::runtime_error("image size must be positive and even, and framerate 0-1000");
    }
    impl_->config = config;
    impl_->encoding = encoding_for(config.pixel_format);
    impl_->on_frame = std::move(on_frame);
    impl_->on_warning = std::move(on_warning);
    if (config.device == "test_pattern") {
      impl_->description = "generated test pattern, no camera";
    } else {
      impl_->open_device();
    }
  }
}

Capture::~Capture()
{
  stop();
  if (impl_->error_observer) {
    [NSNotificationCenter.defaultCenter removeObserver:impl_->error_observer];
  }
}

void Capture::start()
{
  if (impl_->running.exchange(true)) {return;}
  @autoreleasepool {
    Impl * self = impl_.get();
    self->next_due_ns = 0;
    if (self->session) {
      // Held across startRunning: otherwise the session resets the format.
      NSError * error = nil;
      if (![self->device lockForConfiguration:&error]) {
        self->running = false;
        throw std::runtime_error(
                std::string("Cannot configure the camera: ") +
                error.localizedDescription.UTF8String);
      }
      self->device.activeFormat = self->format;
      self->device.activeVideoMinFrameDuration = self->frame_duration;
      self->device.activeVideoMaxFrameDuration = self->frame_duration;
      [self->session startRunning];
      [self->device unlockForConfiguration];
      if (!self->session.running) {
        self->running = false;
        throw std::runtime_error("The camera did not start; another app may be using it");
      }
      return;
    }
    self->pattern_timer =
      dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER, 0, 0, self->queue);
    dispatch_source_set_timer(self->pattern_timer, DISPATCH_TIME_NOW,
      static_cast<uint64_t>(NSEC_PER_SEC / self->config.fps), NSEC_PER_MSEC);
    dispatch_source_set_event_handler(self->pattern_timer, ^{
      CVPixelBufferRef buffer = make_pattern(
        self->config, capture_format_for(self->encoding), self->pattern_count++);
      if (!buffer) {return;}
      self->deliver(buffer, system_ns());
      CVPixelBufferRelease(buffer);
    });
    dispatch_resume(self->pattern_timer);
  }
}

void Capture::stop()
{
  if (!impl_->running.exchange(false)) {return;}
  if (impl_->session) {[impl_->session stopRunning];}
  if (impl_->pattern_timer) {
    dispatch_source_cancel(impl_->pattern_timer);
    impl_->pattern_timer = nil;
  }
  dispatch_sync(impl_->queue, ^{});  // let a frame in progress finish
}

bool Capture::running() const {return impl_->running;}
std::string Capture::description() const {return impl_->description;}

std::vector<std::string> Capture::apply(const Controls & controls)
{
  std::vector<std::string> refused;
  // A camera without these modes adjusts itself, so only "off" can be refused.
  AVCaptureDevice * d = impl_->device;
  if (!d) {return refused;}
  if (![d lockForConfiguration:nil]) {return {"all controls (the camera is busy)"};}
  const auto exposure = controls.auto_exposure ?
    AVCaptureExposureModeContinuousAutoExposure : AVCaptureExposureModeLocked;
  if ([d isExposureModeSupported:exposure]) {d.exposureMode = exposure;
  } else if (!controls.auto_exposure) {refused.push_back("autoexposure off");}
  const auto white = controls.auto_white_balance ?
    AVCaptureWhiteBalanceModeContinuousAutoWhiteBalance : AVCaptureWhiteBalanceModeLocked;
  if ([d isWhiteBalanceModeSupported:white]) {d.whiteBalanceMode = white;
  } else if (!controls.auto_white_balance) {refused.push_back("auto_white_balance off");}
  const auto focus = controls.auto_focus ?
    AVCaptureFocusModeContinuousAutoFocus : AVCaptureFocusModeLocked;
  if ([d isFocusModeSupported:focus]) {d.focusMode = focus;
  } else if (controls.auto_focus) {refused.push_back("autofocus on");}
  [d unlockForConfiguration];
  return refused;
}

}  // namespace usb_cam
