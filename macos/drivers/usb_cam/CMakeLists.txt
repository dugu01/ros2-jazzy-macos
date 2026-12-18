cmake_minimum_required(VERSION 3.20)
project(usb_cam LANGUAGES CXX OBJCXX)
if(NOT APPLE)
  message(FATAL_ERROR "This package is the macOS implementation of usb_cam")
endif()
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_OBJCXX_STANDARD 20)
add_compile_options(-Wall -Wextra)

find_package(ament_cmake REQUIRED)
find_package(rclcpp REQUIRED)
find_package(rclcpp_components REQUIRED)
find_package(sensor_msgs REQUIRED)
find_package(std_srvs REQUIRED)
find_package(image_transport REQUIRED)
find_package(camera_info_manager REQUIRED)

# Capture and pixel conversion: no ROS in here.
add_library(usb_cam_capture STATIC src/capture.mm src/convert.mm)
target_include_directories(usb_cam_capture PUBLIC include)
target_compile_options(usb_cam_capture PRIVATE -fobjc-arc)
set_target_properties(usb_cam_capture PROPERTIES POSITION_INDEPENDENT_CODE ON)
target_link_libraries(usb_cam_capture PUBLIC
  "-framework AVFoundation" "-framework CoreMedia" "-framework CoreVideo"
  "-framework Accelerate" "-framework CoreImage" "-framework CoreGraphics"
  "-framework Foundation")

add_library(usb_cam_node SHARED src/usb_cam_node.cpp)
target_link_libraries(usb_cam_node PRIVATE usb_cam_capture
  rclcpp::rclcpp rclcpp_components::component
  image_transport::image_transport camera_info_manager::camera_info_manager
  ${sensor_msgs_TARGETS} ${std_srvs_TARGETS})
rclcpp_components_register_nodes(usb_cam_node "usb_cam::UsbCamNode")

add_executable(usb_cam_node_exe src/main.cpp)
target_link_libraries(usb_cam_node_exe PRIVATE usb_cam_node rclcpp::rclcpp)

add_executable(list_cameras src/list_cameras.cpp)
target_link_libraries(list_cameras PRIVATE usb_cam_capture)

# macOS shows this text when it asks for camera permission.
foreach(exe usb_cam_node_exe list_cameras)
  target_link_options(${exe} PRIVATE
    "LINKER:-sectcreate,__TEXT,__info_plist,${CMAKE_CURRENT_SOURCE_DIR}/src/Info.plist")
endforeach()

install(TARGETS usb_cam_node LIBRARY DESTINATION lib)
install(TARGETS list_cameras usb_cam_node_exe DESTINATION lib/${PROJECT_NAME})
install(DIRECTORY config launch DESTINATION share/${PROJECT_NAME})

if(BUILD_TESTING)
  add_executable(test_convert test/test_convert.mm)
  target_compile_options(test_convert PRIVATE -fobjc-arc -UNDEBUG)
  target_link_libraries(test_convert PRIVATE usb_cam_capture)
  add_test(NAME test_convert COMMAND test_convert)
endif()
ament_package()
