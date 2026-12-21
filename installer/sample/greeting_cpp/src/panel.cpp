#include <rviz_common/panel.hpp>

class SamplePanel : public rviz_common::Panel
{
public:
  using rviz_common::Panel::Panel;
};

rviz_common::Panel * make_panel() {return new SamplePanel();}
