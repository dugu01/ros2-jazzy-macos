// Checks pixel conversion on buffers with padded rows, as cameras deliver them.
#include <cassert>
#include <cstdio>
#include "../src/convert.hpp"

static CVPixelBufferRef make(OSType type, size_t w, size_t h)
{
  CVPixelBufferRef b = nullptr;
  NSDictionary * a = @{(id)kCVPixelBufferBytesPerRowAlignmentKey: @256,
    (id)kCVPixelBufferIOSurfacePropertiesKey: @{}};
  assert(CVPixelBufferCreate(nullptr, w, h, type, (__bridge CFDictionaryRef)a, &b) == 0);
  return b;
}

int main()
{
  using namespace usb_cam;
  for (const char * name : {"rgb8", "bgr8", "yuyv", "uyvy", "mono8"}) {
    const std::string encoding = encoding_for(name);
    CVPixelBufferRef b = make(capture_format_for(encoding), 6, 4);
    CVPixelBufferLockBaseAddress(b, 0);
    const bool planar = CVPixelBufferIsPlanar(b);
    auto * p = static_cast<uint8_t *>(
      planar ? CVPixelBufferGetBaseAddressOfPlane(b, 0) : CVPixelBufferGetBaseAddress(b));
    const size_t stride =
      planar ? CVPixelBufferGetBytesPerRowOfPlane(b, 0) : CVPixelBufferGetBytesPerRow(b);
    const bool color = encoding == "rgb8" || encoding == "bgr8";
    const size_t bytes = color ? 4 : planar ? 1 : 2;
    assert(stride > 6 * bytes);
    for (size_t y = 0; y < 4; ++y) {
      for (size_t i = 0; i < 6 * bytes; ++i) {p[y * stride + i] = static_cast<uint8_t>(y * 40 + i);}
    }
    CVPixelBufferUnlockBaseAddress(b, 0);
    Frame f;
    assert(convert(b, encoding, f));
    assert(f.width == 6 && f.height == 4 && f.encoding == encoding);
    const size_t out = color ? 3 : bytes;
    assert(f.step == 6 * out && f.data.size() == f.step * 4);
    for (size_t y = 0; y < 4; ++y) {
      for (size_t x = 0; x < 6; ++x) {
        for (size_t c = 0; c < out; ++c) {
          const size_t from = encoding == "rgb8" ? 2 - c : c;
          assert(f.data[y * f.step + x * out + c] == y * 40 + x * bytes + from);
        }
      }
    }
    CVPixelBufferRelease(b);
    std::printf("ok %s\n", name);
  }
  CVPixelBufferRef b = make(kCVPixelFormatType_32BGRA, 64, 48);
  Frame f;
  assert(convert(b, encoding_for("mjpeg"), f));
  assert(f.data.size() > 4 && f.data[0] == 0xff && f.data[1] == 0xd8);
  assert(!convert(b, "mono8", f));   // wrong buffer type is refused
  CVPixelBufferRelease(b);
  bool threw = false;
  try {encoding_for("nonsense");} catch (const std::invalid_argument &) {threw = true;}
  assert(threw);
  std::puts("ok jpeg and refusals");
}
