// Exercise the installed library on a disposable thread (the probe's main thread).
#include <pthread.h>
#include <algorithm>
#include <cstdio>
#include <exception>

namespace nav2_util
{
void setSoftRealTimePriority();
}

int main()
{
  try {
    nav2_util::setSoftRealTimePriority();
  } catch (const std::exception & e) {
    std::fprintf(stderr, "%s\n", e.what());
    return 1;
  }
  sched_param settings{};
  int policy;
  if (pthread_getschedparam(pthread_self(), &policy, &settings) != 0) {
    return 2;
  }
  std::printf("FIFO=%d priority=%d\n", policy == SCHED_FIFO, settings.sched_priority);
  return !(policy == SCHED_FIFO &&
         settings.sched_priority == std::min(49, sched_get_priority_max(SCHED_FIFO)));
}
