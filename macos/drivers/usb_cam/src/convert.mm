#include "convert.hpp"
#import <Accelerate/Accelerate.h>
#import <CoreImage/CoreImage.h>
#import <Foundation/Foundation.h>
#include <cstring>
#include <map>
#include <stdexcept>

namespace usb_cam
{

std::string encoding_for(const std::string & pixel_format)
{
  // macOS decodes whatever the camera sends, so the Linux names only decide
  // what is published, not what travels over USB.
  static const std::map<std::string, std::string> names{
    {"rgb8", "rgb8"}, {"yuyv2rgb", "rgb8"}, {"uyvy2rgb", "rgb8"},
    {"mjpeg2rgb", "rgb8"}, {"m4202rgb", "rgb8"}, {"bgr8", "bgr8"},
    {"yuyv", "yuv422_yuy2"}, {"uyvy", "yuv422"}, {"mono8", "mono8"},
    {"mjpeg", "jpeg"}};
  auto it = names.find(pixel_format);
  if (it == names.end()) {
    std::string all;
    for (const auto & n : names) {all += (all.empty() ? "" : ", ") + n.first;}
    throw std::invalid_argument(
            "pixel_format '" + pixel_format + "' is not supported; use one of: " + all);
  }
  return it->second;
}

OSType capture_format_for(const std::string & encoding)
{
  if (encoding == "yuv422_yuy2") {return kCVPixelFormatType_422YpCbCr8_yuvs;}
  if (encoding == "yuv422") {return kCVPixelFormatType_422YpCbCr8;}
  if (encoding == "mono8") {return kCVPixelFormatType_420YpCbCr8BiPlanarFullRange;}
  return kCVPixelFormatType_32BGRA;
}

static bool to_jpeg(CVPixelBufferRef buffer, Frame & out)
{
  static CIContext * context = [CIContext contextWithOptions:nil];
  static CGColorSpaceRef srgb = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
  CIImage * image = [CIImage imageWithCVPixelBuffer:buffer];
  NSData * jpeg = [context JPEGRepresentationOfImage:image colorSpace:srgb options:@{}];
  if (!jpeg) {return false;}
  const auto * p = static_cast<const uint8_t *>(jpeg.bytes);
  out.data.assign(p, p + jpeg.length);
  out.step = 0;
  return true;
}

bool convert(CVPixelBufferRef buffer, const std::string & encoding, Frame & out)
{
  if (CVPixelBufferGetPixelFormatType(buffer) != capture_format_for(encoding)) {return false;}
  out.encoding = encoding;
  out.width = static_cast<uint32_t>(CVPixelBufferGetWidth(buffer));
  out.height = static_cast<uint32_t>(CVPixelBufferGetHeight(buffer));
  if (encoding == "jpeg") {return to_jpeg(buffer, out);}

  if (CVPixelBufferLockBaseAddress(buffer, kCVPixelBufferLock_ReadOnly) != kCVReturnSuccess) {
    return false;
  }
  const bool planar = CVPixelBufferIsPlanar(buffer);
  auto * base = static_cast<uint8_t *>(
    planar ? CVPixelBufferGetBaseAddressOfPlane(buffer, 0) : CVPixelBufferGetBaseAddress(buffer));
  const size_t stride =
    planar ? CVPixelBufferGetBytesPerRowOfPlane(buffer, 0) : CVPixelBufferGetBytesPerRow(buffer);
  const bool color = encoding == "rgb8" || encoding == "bgr8";
  out.step = out.width * (color ? 3 : encoding == "mono8" ? 1 : 2);
  out.data.resize(static_cast<size_t>(out.step) * out.height);

  bool ok = true;
  if (color) {
    vImage_Buffer src{base, out.height, out.width, stride};
    vImage_Buffer dst{out.data.data(), out.height, out.width, out.step};
    // The XXXA variant drops the last channel and keeps the order: BGRA to BGR.
    ok = (encoding == "rgb8" ?
      vImageConvert_BGRA8888toRGB888(&src, &dst, kvImageNoFlags) :
      vImageConvert_RGBA8888toRGB888(&src, &dst, kvImageNoFlags)) == kvImageNoError;
  } else {
    for (uint32_t y = 0; y < out.height; ++y) {
      std::memcpy(out.data.data() + static_cast<size_t>(y) * out.step, base + y * stride, out.step);
    }
  }
  CVPixelBufferUnlockBaseAddress(buffer, kCVPixelBufferLock_ReadOnly);
  return ok;
}

}  // namespace usb_cam
