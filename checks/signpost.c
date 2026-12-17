// SPDX-License-Identifier: Apache-2.0
#include "tracetools/tracetools.h"
#include <assert.h>
#include <stdio.h>
#include <time.h>

int main(void)
{
  assert(ros_trace_compile_status());
  int context = 0;
  TRACETOOLS_TRACEPOINT(rcl_init, &context);
  TRACETOOLS_TRACEPOINT(rcl_node_init, &context, &context, "trace_probe", "/");
  TRACETOOLS_TRACEPOINT(rclcpp_executor_get_next_ready);
  bool enabled = TRACETOOLS_TRACEPOINT_ENABLED(rclcpp_executor_wait_for_work);
  unsigned count = enabled ? 100 : 100000;
  uint64_t start = clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW);
  for (unsigned i = 0; i < count; i++) {
    TRACETOOLS_TRACEPOINT(rclcpp_executor_wait_for_work, 1000000);
  }
  uint64_t elapsed = clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW) - start;
  printf("os_signpost_enabled=%d calls=%u ns_per_call=%.2f\n",
    enabled, count, (double)elapsed / count);
  return 0;
}
