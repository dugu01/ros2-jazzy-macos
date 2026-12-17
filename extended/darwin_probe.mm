// SPDX-License-Identifier: Apache-2.0
// No camera or serial ports are opened. Only a new PTY pair carries bytes.
#import <AVFoundation/AVFoundation.h>
#import <IOKit/IOKitLib.h>
#import <IOKit/serial/IOSerialKeys.h>

#include <algorithm>
#include <array>
#include <cerrno>
#include <chrono>
#include <cstdio>
#include <poll.h>
#include <stdexcept>
#include <system_error>
#include <termios.h>
#include <unistd.h>
#include <util.h>

#ifndef __arm64__
#error Native Apple Silicon is required
#endif

namespace {
using Clock = std::chrono::steady_clock;
using Payload = std::array<unsigned char, 256>;

void check(int result, const char *action) {
    if (result < 0) throw std::system_error(errno, std::generic_category(), action);
}

struct Terminal {
    int master = -1;
    int slave = -1;
    ~Terminal() {
        if (slave >= 0) close(slave);
        if (master >= 0) close(master);
    }
};

void transfer(int from, int to, const Payload &sent) {
    Payload received{};
    const auto deadline = Clock::now() + std::chrono::seconds(2);
    size_t written = 0, copied = 0;
    while (copied < sent.size()) {
        const auto remaining =
            std::chrono::duration_cast<std::chrono::milliseconds>(deadline - Clock::now());
        if (remaining.count() <= 0) throw std::runtime_error("PTY timeout");
        pollfd fds[] = {{written < sent.size() ? from : -1, POLLOUT, 0}, {to, POLLIN, 0}};
        int ready = poll(fds, 2, static_cast<int>(remaining.count()));
        if (ready == -1 && errno == EINTR) continue;
        check(ready, "poll");
        for (auto fd : fds) {
            if (fd.revents & (POLLHUP | POLLERR | POLLNVAL))
                throw std::runtime_error("PTY disconnected");
        }
        if (fds[0].revents & POLLOUT) {
            ssize_t n = write(from, sent.data() + written, sent.size() - written);
            if (n == -1 && errno == EINTR) continue;
            check(static_cast<int>(n), "write");
            written += n;
        }
        if (fds[1].revents & POLLIN) {
            ssize_t n = read(to, received.data() + copied, received.size() - copied);
            if (n == -1 && errno == EINTR) continue;
            check(static_cast<int>(n), "read");
            if (n == 0) throw std::runtime_error("unexpected PTY EOF");
            copied += n;
        }
    }
    if (sent != received) throw std::runtime_error("PTY data mismatch");
}

void loopback() {
    Terminal terminal;
    check(openpty(&terminal.master, &terminal.slave, nullptr, nullptr, nullptr), "openpty");
    termios raw{};
    check(tcgetattr(terminal.slave, &raw), "tcgetattr");
    cfmakeraw(&raw);
    check(cfsetspeed(&raw, B115200), "cfsetspeed");
    check(tcsetattr(terminal.slave, TCSANOW, &raw), "tcsetattr");

    Payload data;
    std::array<double, 256> times{};
    for (size_t seq = 0; seq < times.size(); ++seq) {
        for (size_t i = 0; i < data.size(); ++i)
            data[i] = static_cast<unsigned char>(i + seq);
        auto start = Clock::now();
        transfer(terminal.master, terminal.slave, data);
        transfer(terminal.slave, terminal.master, data);
        times[seq] = std::chrono::duration<double, std::micro>(Clock::now() - start).count();
    }
    std::sort(times.begin(), times.end());
    printf("pty_round_trips=%zu bytes_per_direction=%zu p50_us=%.3f p99_us=%.3f max_us=%.3f\n",
           times.size(), data.size(), times[127], times[253], times.back());
}

unsigned countServices(const char *service) {
    io_iterator_t it = IO_OBJECT_NULL;
    CFMutableDictionaryRef match = IOServiceMatching(service);
    if (match == nullptr) throw std::runtime_error("IOKit service matching failed");
    kern_return_t result = IOServiceGetMatchingServices(kIOMainPortDefault, match, &it);
    if (result != KERN_SUCCESS) throw std::runtime_error("IOKit enumeration failed");
    // IOServiceGetMatchingServices documents success + null as an empty match.
    if (it == IO_OBJECT_NULL) return 0;
    unsigned count = 0;
    while (io_object_t object = IOIteratorNext(it)) {
        IOObjectRelease(object);
        ++count;
    }
    bool valid = IOIteratorIsValid(it);
    IOObjectRelease(it);
    if (!valid) throw std::runtime_error("IOKit inventory changed during enumeration");
    return count;
}

const char *authorization(AVAuthorizationStatus status) {
    switch (status) {
        case AVAuthorizationStatusAuthorized: return "authorized";
        case AVAuthorizationStatusRestricted: return "restricted";
        case AVAuthorizationStatusDenied: return "denied";
        case AVAuthorizationStatusNotDetermined: return "not_determined";
        default: return "unknown";
    }
}
}  // namespace

int main() {
    @autoreleasepool {
        try {
            loopback();
            printf("ioserial_bsd_clients=%u usb_host_devices=%u\n",
                   countServices(kIOSerialBSDServiceValue), countServices("IOUSBHostDevice"));
            AVAuthorizationStatus status = [AVCaptureDevice authorizationStatusForMediaType:AVMediaTypeVideo];
            auto discovery = [AVCaptureDeviceDiscoverySession
                discoverySessionWithDeviceTypes:@[AVCaptureDeviceTypeBuiltInWideAngleCamera, AVCaptureDeviceTypeExternal]
                                      mediaType:AVMediaTypeVideo
                                       position:AVCaptureDevicePositionUnspecified];
            if (!discovery) throw std::runtime_error("AVFoundation discovery unavailable");
            printf("video_authorization=%s visible_camera_count=%lu capture=not_attempted\n",
                   authorization(status), (unsigned long)discovery.devices.count);
        } catch (const std::exception &e) {
            fprintf(stderr, "%s\n", e.what());
            return 1;
        }
    }
}
