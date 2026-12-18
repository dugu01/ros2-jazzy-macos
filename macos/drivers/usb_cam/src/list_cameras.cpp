// Lists cameras and their modes. Does not switch any camera on.
#include <cstdio>
#include "usb_cam/capture.hpp"

int main()
{
  const auto cameras = usb_cam::list_cameras();
  if (cameras.empty()) {std::puts("No cameras found."); return 1;}
  for (size_t i = 0; i < cameras.size(); ++i) {
    const auto & c = cameras[i];
    std::printf("/dev/video%zu  %s (%s)\n  id: %s\n", i, c.name.c_str(), c.kind.c_str(), c.id.c_str());
    for (const auto & f : c.formats) {std::printf("  %s\n", f.c_str());}
  }
}
