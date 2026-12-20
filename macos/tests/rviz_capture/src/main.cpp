// rviz_capture <seconds> <output prefix> [rviz arguments]
// Saves each 3D view as <prefix>-view<N>.png, then closes RViz.
#include <QApplication>
#include <QTimer>
#include <QWidget>
#include <cstdio>
#include <cstdlib>
#include <memory>
#include <string>
#include <vector>

#include "rclcpp/utilities.hpp"
#include "rviz_common/render_panel.hpp"
#include "rviz_common/ros_integration/ros_client_abstraction.hpp"
#include "rviz_common/visualizer_app.hpp"
#include "rviz_rendering/render_window.hpp"

int main(int argc, char ** argv)
{
  if (argc < 3) {std::fprintf(stderr, "usage: rviz_capture seconds prefix [args]\n"); return 2;}
  const int seconds = std::atoi(argv[1]);
  const std::string prefix = argv[2];
  argv[2] = argv[0];
  argv += 2;
  argc -= 2;
  // Qt does not know the ROS arguments. The vector has to outlive the application.
  std::vector<std::string> arguments = rclcpp::remove_ros_arguments(argc, argv);
  std::vector<char *> qt_argv;
  for (auto & argument : arguments) {qt_argv.push_back(argument.data());}
  int qt_argc = static_cast<int>(qt_argv.size());
  qt_argv.push_back(nullptr);
  QApplication qapp(qt_argc, qt_argv.data());
  rviz_common::VisualizerApp app(
    std::make_unique<rviz_common::ros_integration::RosClientAbstraction>());
  app.setApp(&qapp);
  if (!app.init(argc, argv)) {return 1;}
  int saved = 0;
  QTimer::singleShot(seconds * 1000, [&]() {
      for (QWidget * w : QApplication::allWidgets()) {
        auto * panel = dynamic_cast<rviz_common::RenderPanel *>(w);
        if (!panel || !panel->isVisible()) {continue;}
        const std::string file = prefix + "-view" + std::to_string(saved++) + ".png";
        panel->getRenderWindow()->captureScreenShot(file);
        std::printf("saved %s\n", file.c_str());
      }
      for (QWidget * w : QApplication::topLevelWidgets()) {w->setWindowModified(false);}
      QApplication::closeAllWindows();
    });
  const int status = qapp.exec();
  return status ? status : (saved ? 0 : 3);
}
