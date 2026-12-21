# Each Gazebo library links its own GoogleTest. Prefer the matching headers
# over any other version contributed by a dependency's system include path.
if(CMAKE_CURRENT_SOURCE_DIR STREQUAL CMAKE_SOURCE_DIR AND BUILD_TESTING AND
   EXISTS "${CMAKE_SOURCE_DIR}/test/gtest_vendor/include/gtest/gtest.h")
  include_directories(BEFORE SYSTEM "${CMAKE_SOURCE_DIR}/test/gtest_vendor/include")
endif()

# Fuel Tools adds the dependency prefix as a normal include directory, which
# precedes every SYSTEM path. Expose only its vendored gtest in a private
# include directory so that Clang cannot merge it with the SYSTEM path.
if(CMAKE_CURRENT_SOURCE_DIR STREQUAL CMAKE_SOURCE_DIR AND BUILD_TESTING AND
   PROJECT_NAME MATCHES "^gz-fuel_tools")
  set(_fuel_headers "${CMAKE_BINARY_DIR}/fuel-test-headers")
  file(MAKE_DIRECTORY "${_fuel_headers}")
  file(CREATE_LINK "${CMAKE_SOURCE_DIR}/test/gtest_vendor/include/gtest"
    "${_fuel_headers}/gtest" SYMBOLIC)
  include_directories(BEFORE "${_fuel_headers}")
endif()

# The Ruby of the support prefix would otherwise be combined with the headers of
# the old Ruby framework in the macOS SDK, which do not compile as C++.
if(PROJECT_NAME MATCHES "^gz-math")
  set(CMAKE_FIND_FRAMEWORK LAST)
endif()
