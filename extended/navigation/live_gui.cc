// Launch the installed Gazebo Sim GUI with an explicitly selected OpenGL backend.
#include <gz/sim/gui/Gui.hh>
#include <QQuickWindow>
#include <QTimer>
#include <QFile>
#include <iostream>

int main(int argc, char **argv)
{
  if (argc != 3)
    return 2;
  const std::string config(argv[1]), world(argv[2]);
  argc = 1;
  auto app = gz::sim::gui::createGui(argc, argv, config.c_str(), nullptr, true,
                                     world.c_str(), 0, "ogre", "opengl");
  if (!app)
    return 1;
  QTimer timer;
  QObject::connect(&timer, &QTimer::timeout, [&]() {
    if (QFile::exists("close-gui"))
    {
      app->quit();
      return;
    }
    for (QWindow *window : app->topLevelWindows())
    {
      auto *view = qobject_cast<QQuickWindow *>(window);
      if (!view || !view->isExposed() || view->width() < 400)
        continue;
      if (QFile::exists("capture-gui"))
      {
        const auto frame = view->grabWindow();
        if (!frame.isNull() && frame.save("live.png"))
          QFile::remove("capture-gui");
      }
      if (!QFile::exists("gui-ready"))
      {
        QFile ready("gui-ready");
        ready.open(QIODevice::WriteOnly);
        std::cout << "Gazebo window visible" << std::endl;
      }
      break;
    }
  });
  timer.start(250);
  return app->exec();
}
