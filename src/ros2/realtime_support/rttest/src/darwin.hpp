// Copyright 2026 Apple ROS contributors
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.

#ifndef DARWIN_HPP_
#define DARWIN_HPP_

#include <alloca.h>
#include <mach/mach.h>
#include <mach/mach_time.h>
#include <mach/mach_vm.h>
#include <pthread.h>
#include <sys/mman.h>
#include <unistd.h>

#include <cerrno>
#include <cstdint>
#include <new>
#include <vector>

namespace rttest_darwin
{

// CLOCK_MONOTONIC and mach_absolute_time() need not share an epoch.
// Re-sample after interrupted/early wakes and always use the original deadline.
inline int wait_for_iteration(
  const timespec & start, const timespec & period, size_t iteration,
  timespec & deadline, timespec & wake)
{
  constexpr uint64_t billion = 1000000000;
  if (start.tv_sec < 0 || start.tv_nsec < 0 || start.tv_nsec >= 1000000000 ||
    period.tv_sec < 0 || period.tv_nsec < 0 || period.tv_nsec >= 1000000000)
  {
    errno = EINVAL;
    return -1;
  }
  // Do not truncate a continuously running loop's iteration count to 32 bits.
  const auto base = static_cast<__uint128_t>(start.tv_sec) * billion + start.tv_nsec;
  const auto step = static_cast<__uint128_t>(period.tv_sec) * billion + period.tv_nsec;
  if (base > INT64_MAX || (iteration && step > (INT64_MAX - base) / iteration)) {
    errno = EOVERFLOW;
    return -1;
  }
  const uint64_t target = base + step * iteration;
  deadline.tv_sec = target / billion;
  deadline.tv_nsec = target % billion;
  mach_timebase_info_data_t scale;
  if (mach_timebase_info(&scale) != KERN_SUCCESS || !scale.numer || !scale.denom) {
    errno = EIO;
    return -1;
  }
  while (true) {
    const uint64_t ticks = mach_absolute_time();
    if (clock_gettime(CLOCK_MONOTONIC, &wake) != 0) {
      return -1;
    }
    const uint64_t now = wake.tv_sec * billion + wake.tv_nsec;
    if (now >= target) {
      return 0;
    }
    const auto delta = (static_cast<__uint128_t>(target - now) * scale.denom +
      scale.numer - 1) / scale.numer;
    if (delta > UINT64_MAX - ticks) {
      errno = EOVERFLOW;
      return -1;
    }
    const auto result = mach_wait_until(ticks + static_cast<uint64_t>(delta));
    if (result != KERN_SUCCESS && result != KERN_ABORTED) {
      errno = EIO;
      return -1;
    }
  }
}

// Keep the sample arrays on private pages. mlock() rounds to page boundaries,
// so wiring a normal heap allocation could affect unrelated allocations.
template<typename T>
struct SampleAllocator
{
  using value_type = T;

  SampleAllocator() = default;

  template<typename U>
  explicit SampleAllocator(const SampleAllocator<U> &) noexcept {}

  T * allocate(size_t count)
  {
    if (count > SIZE_MAX / sizeof(T)) {
      throw std::bad_array_new_length();
    }
    void * ptr = mmap(
      nullptr, count * sizeof(T), PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
    if (ptr == MAP_FAILED) {
      throw std::bad_alloc();
    }
    return static_cast<T *>(ptr);
  }

  void deallocate(T * ptr, size_t count) noexcept
  {
    // Unmapping releases any successful mlock on these pages.
    munmap(ptr, count * sizeof(T));
  }
};

template<typename T, typename U>
bool operator==(const SampleAllocator<T> &, const SampleAllocator<U> &) noexcept
{
  return true;
}

template<typename T, typename U>
bool operator!=(const SampleAllocator<T> &, const SampleAllocator<U> &) noexcept
{
  return false;
}

template<typename T>
using Samples = std::vector<T, SampleAllocator<T>>;

// Check the Mach map as well as mlock's result. Some instrumentation runtimes
// intercept mlock and return zero without ever wiring the requested pages.
inline int lock_pages(void * ptr, size_t length)
{
  if (mlock(ptr, length) != 0) {
    return -1;
  }
  mach_vm_address_t cursor = reinterpret_cast<uintptr_t>(ptr);
  const auto end = cursor + length;
  while (cursor < end) {
    mach_vm_address_t base = cursor;
    mach_vm_size_t size = 0;
    vm_region_basic_info_data_64_t info{};
    mach_msg_type_number_t count = VM_REGION_BASIC_INFO_COUNT_64;
    mach_port_t object = MACH_PORT_NULL;
    auto result = mach_vm_region(
      mach_task_self(), &base, &size, VM_REGION_BASIC_INFO_64,
      reinterpret_cast<vm_region_info_t>(&info), &count, &object);
    if (MACH_PORT_VALID(object)) {
      mach_port_deallocate(mach_task_self(), object);
    }
    if (result != KERN_SUCCESS || base > cursor || base + size <= cursor ||
      !info.user_wired_count)
    {
      munlock(ptr, length);
      errno = result == KERN_SUCCESS ? ENOTSUP : EIO;
      return -1;
    }
    cursor = base + size;
  }
  return 0;
}

inline int prefault_stack(size_t size)
{
  if (!size) {
    return 0;
  }
  const auto high = reinterpret_cast<uintptr_t>(pthread_get_stackaddr_np(pthread_self()));
  const size_t span = pthread_get_stacksize_np(pthread_self());
  const auto here = reinterpret_cast<uintptr_t>(__builtin_frame_address(0));
  const size_t page = getpagesize();
  // Leave space for guard pages, alignment and calls made while probing.
  if (!span || span > high || here < high - span || here > high ||
    here - (high - span) <= 4 * page || size > here - (high - span) - 4 * page)
  {
    errno = ENOMEM;
    return -1;
  }
  volatile auto * stack = static_cast<volatile unsigned char *>(alloca(size));
  for (size_t i = 0; i < size; i += page) {
    stack[i] = 0;
  }
  stack[size - 1] = 0;
  return 0;
}

inline int set_priority(size_t priority, int policy)
{
  if (policy != SCHED_FIFO && policy != SCHED_RR && policy != SCHED_OTHER) {
    errno = EINVAL;
    return -1;
  }
  const int low = sched_get_priority_min(policy);
  const int high = sched_get_priority_max(policy);
  if (low < 0 || high < 0) {
    return -1;
  }
  if (priority < static_cast<size_t>(low) || priority > static_cast<size_t>(high)) {
    errno = EINVAL;
    return -1;
  }
  sched_param param{};
  param.sched_priority = static_cast<int>(priority);
  const int result = pthread_setschedparam(pthread_self(), policy, &param);
  if (result) {
    errno = result;
    return -1;
  }
  int actual;
  const int check = pthread_getschedparam(pthread_self(), &actual, &param);
  if (check || actual != policy || param.sched_priority != static_cast<int>(priority)) {
    errno = check ? check : ENOTSUP;
    return -1;
  }
  return 0;
}
}  // namespace rttest_darwin

#endif  // DARWIN_HPP_
