# Qt 5 and C++ plugin bindings on macOS

The Jazzy binding selector now tries PyQt5 when PySide2 is absent on Darwin. PySide2 retains its original priority. Explicit Python binding and ordering overrides remain available.

The legacy `sipconfig` build remains available. When that generator is absent on macOS, `python_qt_binding/cmake/sip_helper.cmake` checks for SIP 6 in the selected Python interpreter. It queries the installed `PyQt5.sip` runtime for its ABI, configures a private `pyproject.toml` and generates one C++ source file with `python -m sipbuild.tools.build --no-compile`. This step uses the environment's installed PyQt5 definitions without invoking pip or fetching any build dependencies. The SIP 6.17.3 generator on this Mac defaulted to ABI 12.20 while PyQt5.sip supported 12.17. Passing the measured ABI explicitly prevents incompatibility.

CMake compiles the extension with the same toolchain, architecture and deployment target as the C++ plugin library. `python3_add_library(... MODULE WITH_SOABI)` provides the extension suffix and Python module linkage. CMake keeps the Qt, pluginlib and TinyXML2 target interfaces, including transitive dependencies. The running Python interpreter resolves Python symbols. When installation paths are provided, the module links with those paths up front to prevent duplicate edits on repeated CMake installs. The existing import test now checks for the actual target created by the helper.

## Repeat the checks

After building and sourcing this workspace with the project Python active, run from the project root in Bash.

```bash
ctest --test-dir build/python_qt_binding --output-on-failure
ctest --test-dir build/qt_gui_cpp --output-on-failure
python checks/qt/bridge.py -v
```

The standalone check selects PyQt5 and defaults to the Qt offscreen platform. It verifies arm64 and dynamic library dependencies, creates a C++ plugin context from Python, round-trips Unicode arguments, dispatches C++ calls to Python slots, checks widget identity, clicks a button and obtains a nonempty widget rendering. For an additional native platform check from a logged-in desktop session, run `QT_QPA_PLATFORM=cocoa python checks/qt/bridge.py -v`.

## Development results

On 2026-12-17 the M3 host built these packages in an isolated staging prefix with Apple Clang, Python 3.11.18, Qt 5.15.15 and PyQt5 5.15.11. All five registered Python binding CTest checks passed, including four Python import cases and four lint checks. The C++ SIP import test passed. The bridge test passed with both the offscreen and native Cocoa platform plugins. A repeat installation produced no linker path diagnostics and `codesign --verify` validated the resulting arm64 bundle. Local staging logs are under `checks/qt/.artifacts/`. These checks do not establish full rqt plugin behavior, interactive rendering, PySide2 functionality, or the legacy SIP build. Revalidate the generated code when changing the SIP major version. PyQt5's imported SIP specifications emitted deprecation warnings for SIP 7.

The RoboStack Qt patches were consulted during design. The repository retains the RoboStack MIT notice in `licenses/RoboStack-MIT.txt`.
