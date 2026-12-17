# Native Jazzy development log

## 2026-12-17 • Baseline

- Working copy under outputs/apple-ros. Downloads/apple-ros is unchanged. Tag `supplied-baseline` preserves the extracted sources, revision pins, lock, reports and original scripts (including the three pre-applied changes). Reverse application of apple-arm64.patch checked cleanly. 108 repository pins and 369 manifests. The unrelated Downloads/ros2-macos targets Lyrical and is not an underlay.
- Host MacBook Air Mac15,13, Apple M3 (4 performance + 4 efficiency cores, 10 GPU cores, Metal 4), 8 GiB unified memory. Initial available storage about 50 GiB. macOS 27.3 (26C62), arm64 Darwin 27.3.0. Command Line Tools selected, SDK 27.3 and Apple clang 21.0.0. No full Xcode detected in Applications. Homebrew 7.0.21, Python 3.14.6, MacPorts CMake 3.31.7 and Git 2.50.1, Miniconda 25.7.0. Avoid mixing their headers or Python packages with Pixi. No SIP changes.
- Official Jazzy development instructions reviewed in ros2/ros2_documentation, source release release-jazzy-20260618 (a38203a7) checked separately. The supplied branch snapshots are the build target, not substitutions from the release. Reference the manifests and revisions, not the upstream branch heads, for reproduction.
- Started original build with checksum-verified project-local Pixi 0.87.0. Apple clang produced a native arm64 TLSF executable and its assertions passed. This is not verification of real-time guarantees. See logs/original.log and log/ for local run evidence.
- Open work includes full build and tests, runtime and performance comparisons, feature gates, cross-host and physical device verification. No release approval or production claim.
