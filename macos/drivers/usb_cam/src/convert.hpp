#pragma once
#include <CoreVideo/CoreVideo.h>
#include <string>
#include "usb_cam/capture.hpp"

namespace usb_cam
{
// The CoreVideo format to ask the camera for, given the encoding to publish.
OSType capture_format_for(const std::string & encoding);
// Copies a pixel buffer of that format into a tightly packed frame.
bool convert(CVPixelBufferRef buffer, const std::string & encoding, Frame & out);
}
