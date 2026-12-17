// Copyright 2026 Apple ROS contributors
// SPDX-License-Identifier: Apache-2.0

#include <pthread.h>
#include <sys/mman.h>
#include <unistd.h>

#include <algorithm>
#include <array>
#include <cerrno>
#include <cinttypes>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <string>
#include <thread>

#include "rttest/rttest.h"

#define CHECK(condition) \
  do { \
    if (!(condition)) { \
      std::fprintf(stderr, "line %d: %s failed, errno=%d\n", __LINE__, #condition, errno); \
      std::abort(); \
    } \
  } while (false)

namespace
{
void check_wiring()
{
#if __has_feature(address_sanitizer) || __has_feature(thread_sanitizer)
  CHECK(rttest_lock_sample_buffers() == -1 && errno == ENOTSUP);
  std::puts("Instrumentation intercepted mlock. Unwired mapping correctly rejected.");
#else
  CHECK(rttest_lock_sample_buffers() == 0);
#endif
}

void * tick(void * user)
{
  ++*static_cast<size_t *>(user);
  return nullptr;
}

void * stop(void *)
{
  CHECK(rttest_finish() == 0);
  return nullptr;
}

void * touch_pages(void * ptr)
{
  auto pages = static_cast<volatile char *>(ptr);
  for (int i = 0; i < 16; ++i) {
    pages[i * getpagesize()] = 1;
  }
  return nullptr;
}

void check_threads(char * path)
{
  constexpr timespec period{0, 1000000};
  CHECK(rttest_init_new_thread() == -1 && errno == EINVAL);
  CHECK(rttest_init(16, period, SCHED_RR, 31, 65536, 0, path) == 0);
  std::array<std::thread, 4> workers;
  for (auto & thread : workers) {
    thread = std::thread([path]() {
      CHECK(!rttest_running());
      CHECK(rttest_init_new_thread() == 0);
      CHECK(rttest_init_new_thread() == -1 && errno == EALREADY);
      rttest_params params{};
      CHECK(rttest_get_params(&params) == 0);
      CHECK(params.filename != path && std::string(params.filename) == path);
      CHECK(rttest_prefault_stack() == 0);
      check_wiring();
      size_t count = 0;
      CHECK(rttest_spin(tick, &count) == 0 && count == 16);
      CHECK(rttest_finish() == 0 && !rttest_running());
    });
  }
  for (auto & thread : workers) {
    thread.join();
  }
  CHECK(rttest_running());
  CHECK(rttest_finish() == 0);
}

void check_boundaries()
{
  constexpr timespec period{0, 1000000};
  CHECK(rttest_lock_sample_buffers() == -1 && errno == EINVAL);
  CHECK(rttest_init(1, period, SCHED_RR, 31, 65536, 0, nullptr) == 0);
  CHECK(rttest_lock_memory() == -1 && errno == ENOSYS);
  CHECK(rttest_lock_and_prefault_dynamic() == -1 && errno == ENOTSUP);
  check_wiring();
  CHECK(rttest_prefault_stack_size(SIZE_MAX) == -1 && errno == ENOMEM);
  CHECK(rttest_prefault_stack() == 0);
  CHECK(rttest_get_next_rusage(1) == -1 && errno == EINVAL);
  size_t count = 0;
  timespec start{};
  CHECK(clock_gettime(CLOCK_MONOTONIC, &start) == 0);
  CHECK(rttest_spin_once(tick, &count, &start, 1) == -1 && errno == EINVAL);
  const timespec invalid{0, 1000000000};
  CHECK(rttest_spin_once_period(tick, &count, &start, &invalid, 0) == -1 && errno == EINVAL);
  CHECK(count == 0);
  const size_t bytes = 16 * getpagesize();
  void * pages = mmap(nullptr, bytes, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
  CHECK(pages != MAP_FAILED);
  CHECK(rttest_spin(touch_pages, pages) == 0);
  rttest_results results{};
  CHECK(rttest_get_statistics(&results) == 0 && results.minor_pagefaults >= 16);
  CHECK(munmap(pages, bytes) == 0);
  CHECK(rttest_finish() == 0);
  CHECK(rttest_init(0, period, SCHED_RR, 31, 0, 0, nullptr) == 0);
  const timespec huge{INT64_MAX, 0};
  CHECK(rttest_spin_once_period(tick, &count, &start, &huge, 1) == -1 && errno == EOVERFLOW);
  CHECK(rttest_spin(stop, nullptr) == 0 && !rttest_running());
}

void measure(char * path)
{
  constexpr size_t total = 2000;
  constexpr timespec period{0, 1000000};
  int saved_policy;
  sched_param saved{};
  CHECK(pthread_getschedparam(pthread_self(), &saved_policy, &saved) == 0);
  const int priority = sched_get_priority_max(SCHED_RR);
  CHECK(priority > 0);
  CHECK(rttest_set_sched_priority(priority + 1, SCHED_RR) == -1 && errno == EINVAL);
  CHECK(rttest_set_sched_priority(SIZE_MAX, SCHED_FIFO) == -1 && errno == EINVAL);
  CHECK(rttest_set_sched_priority(saved.sched_priority, SCHED_FIFO) == 0);
  CHECK(rttest_init(total, period, SCHED_RR, priority, 65536, 0, path) == 0);
  check_wiring();
  CHECK(rttest_prefault_stack() == 0);
  CHECK(rttest_set_thread_default_priority() == 0);
  size_t count = 0;
  CHECK(rttest_spin(tick, &count) == 0 && count == total);
  CHECK(pthread_setschedparam(pthread_self(), saved_policy, &saved) == 0);
  std::array<int64_t, total> samples{};
  for (size_t i = 0; i < total; ++i) {
    CHECK(rttest_get_sample_at(i, &samples[i]) == 0 && samples[i] >= 0);
  }
  rttest_results results{};
  CHECK(rttest_calculate_statistics(&results) == 0);
  std::sort(samples.begin(), samples.end());
  CHECK(samples.front() == results.min_latency && samples.back() == results.max_latency);
  auto missed = std::count_if(samples.begin(), samples.end(), [](auto ns) {return ns >= 1000000;});
  std::printf(
    "DARWIN n=%zu period_ns=1000000 rr=%d p50_ns=%" PRId64 " p95_ns=%" PRId64
    " p99_ns=%" PRId64 " max_ns=%" PRId64 " late_by_period=%td minor=%zu major=%zu\n",
    total, priority, samples[999], samples[1899], samples[1979], samples.back(),
    missed, results.minor_pagefaults, results.major_pagefaults);
  CHECK(rttest_write_results() == 0);
  std::ifstream report(path);
  std::string line;
  size_t rows = 0;
  while (std::getline(report, line)) {
    ++rows;
  }
  CHECK(rows == total + 1);
  CHECK(rttest_finish() == 0);
}
}  // namespace

int main(int argc, char ** argv)
{
  CHECK(argc == 2);
  check_boundaries();
  check_threads(argv[1]);
  measure(argv[1]);
  std::puts("Darwin rttest probe passed");
}
