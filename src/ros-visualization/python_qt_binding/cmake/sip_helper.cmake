if(__PYTHON_QT_BINDING_SIP_HELPER_INCLUDED)
  return()
endif()
set(__PYTHON_QT_BINDING_SIP_HELPER_INCLUDED TRUE)

set(__PYTHON_QT_BINDING_SIP_HELPER_DIR ${CMAKE_CURRENT_LIST_DIR})

# By default, without the settings below, find_package(Python3) will attempt
# to find the newest python version it can, and additionally will find the
# most specific version.  For instance, on a system that has
# /usr/bin/python3.10, /usr/bin/python3.11, and /usr/bin/python3, it will find
# /usr/bin/python3.11, even if /usr/bin/python3 points to /usr/bin/python3.10.
# The behavior we want is to prefer the "system" installed version unless the
# user specifically tells us othewise through the Python3_EXECUTABLE hint.
# Setting CMP0094 to NEW means that the search will stop after the first
# python version is found.  Setting Python3_FIND_UNVERSIONED_NAMES means that
# the search will prefer /usr/bin/python3 over /usr/bin/python3.11.  And that
# latter functionality is only available in CMake 3.20 or later, so we need
# at least that version.
cmake_minimum_required(VERSION 3.20)
cmake_policy(SET CMP0094 NEW)
set(Python3_FIND_UNVERSIONED_NAMES FIRST)

find_package(Python3 ${Python3_VERSION} REQUIRED COMPONENTS Interpreter Development)

execute_process(
  COMMAND ${Python3_EXECUTABLE} -c "import sipconfig; print(sipconfig.Configuration().sip_bin)"
  OUTPUT_VARIABLE PYTHON_SIP_EXECUTABLE
  ERROR_QUIET)

if(PYTHON_SIP_EXECUTABLE)
  string(STRIP ${PYTHON_SIP_EXECUTABLE} SIP_EXECUTABLE)
else()
  find_program(SIP_EXECUTABLE sip)
endif()

# Modern macOS PyQt5 distributions provide sipbuild in the Python
# environment instead of the legacy sipconfig module and sip executable.
if(APPLE AND NOT SIP_EXECUTABLE)
  execute_process(
    COMMAND "${Python3_EXECUTABLE}" -m sipbuild.tools.build --version
    OUTPUT_VARIABLE sip_helper_VERSION OUTPUT_STRIP_TRAILING_WHITESPACE
    RESULT_VARIABLE _sip_result ERROR_VARIABLE _sip_error)
  if(_sip_result EQUAL 0 AND sip_helper_VERSION MATCHES "^6[.]")
    # The default ABI of a newer generator may exceed the installed PyQt5.sip ABI.
    execute_process(
      COMMAND "${Python3_EXECUTABLE}" -c
        "from PyQt5 import sip; a = sip.SIP_ABI_VERSION; print(f'{a >> 16}.{(a >> 8) & 255}')"
      OUTPUT_VARIABLE sip_helper_ABI OUTPUT_STRIP_TRAILING_WHITESPACE
      RESULT_VARIABLE _abi_result ERROR_VARIABLE _sip_error)
    if(_abi_result EQUAL 0)
      set(sip_helper_SIP6 TRUE)
    endif()
  endif()
endif()

if(sip_helper_SIP6)
  message(STATUS "Found SIP ${sip_helper_VERSION} for PyQt5.sip ABI ${sip_helper_ABI}")
  set(sip_helper_FOUND TRUE)
elseif(SIP_EXECUTABLE)
  message(STATUS "SIP binding generator available at: ${SIP_EXECUTABLE}")
  set(sip_helper_FOUND TRUE)
else()
  message(STATUS "SIP binding generator NOT available. ${_sip_error}")
  set(sip_helper_NOTFOUND TRUE)
endif()

#
# Run the SIP generator and compile the generated code into a library.
#
# .. note:: The target lib${PROJECT_NAME} is created.
#
# :param PROJECT_NAME: The name of the sip project
# :type PROJECT_NAME: string
# :param SIP_FILE: the SIP file to be processed
# :type SIP_FILE: string
#
# The following options can be used to override the default behavior:
#   SIP_CONFIGURE: the used configure script for SIP
#     (default: sip_configure.py in the same folder as this file)
#   SOURCE_DIR: the source dir (default: ${PROJECT_SOURCE_DIR}/src)
#   LIBRARY_DIR: the library dir (default: ${PROJECT_SOURCE_DIR}/src)
#   BINARY_DIR: the binary dir (default: ${PROJECT_BINARY_DIR})
#
# The following keywords arguments can be used to specify:
#   DEPENDS: depends for the custom command
#     (should list all sip and header files)
#   DEPENDENCIES: target dependencies
#     (should list the library for which SIP generates the bindings)
#
function(build_sip_binding PROJECT_NAME SIP_FILE)
    cmake_parse_arguments(sip "" "SIP_CONFIGURE;SOURCE_DIR;LIBRARY_DIR;BINARY_DIR" "DEPENDS;DEPENDENCIES" ${ARGN})
    if(sip_UNPARSED_ARGUMENTS)
        message(WARNING "build_sip_binding(${PROJECT_NAME}) called with unused arguments: ${sip_UNPARSED_ARGUMENTS}")
    endif()

    # set default values for optional arguments
    if(NOT sip_SIP_CONFIGURE)
        # default to sip_configure.py in this directory
        set(sip_SIP_CONFIGURE ${__PYTHON_QT_BINDING_SIP_HELPER_DIR}/sip_configure.py)
    endif()
    if(NOT sip_SOURCE_DIR)
        set(sip_SOURCE_DIR ${PROJECT_SOURCE_DIR}/src)
    endif()
    if(NOT sip_LIBRARY_DIR)
        set(sip_LIBRARY_DIR ${PROJECT_SOURCE_DIR}/lib)
    endif()
    if(NOT sip_BINARY_DIR)
        set(sip_BINARY_DIR ${PROJECT_BINARY_DIR})
    endif()

    set(SIP_BUILD_DIR ${sip_BINARY_DIR}/sip/${PROJECT_NAME})

    set(INCLUDE_DIRS ${${PROJECT_NAME}_INCLUDE_DIRS} ${Python3_INCLUDE_DIRS})
    set(LIBRARIES ${${PROJECT_NAME}_LIBRARIES})
    set(LIBRARY_DIRS ${${PROJECT_NAME}_LIBRARY_DIRS})
    set(LDFLAGS_OTHER ${${PROJECT_NAME}_LDFLAGS_OTHER})

    if(sip_helper_SIP6)
        # Generate one C++ translation unit. Let CMake handle target dependencies,
        # deployment settings, the Python extension suffix and Darwin module linkage.
        set(_config "${SIP_BUILD_DIR}/pyproject.toml")
        configure_file("${__PYTHON_QT_BINDING_SIP_HELPER_DIR}/sip6.toml.in" "${_config}" @ONLY)
        set(_output "${SIP_BUILD_DIR}/build/lib${PROJECT_NAME}")
        set(_source "${_output}/siplib${PROJECT_NAME}part0.cpp")
        add_custom_command(
            OUTPUT "${_source}"
            BYPRODUCTS "${SIP_BUILD_DIR}/build/sip.h" "${_output}/sipAPIlib${PROJECT_NAME}.h"
            COMMAND "${Python3_EXECUTABLE}" -m sipbuild.tools.build
              --no-compile --abi-version "${sip_helper_ABI}"
            DEPENDS "${_config}" "${sip_SOURCE_DIR}/${SIP_FILE}" ${sip_DEPENDS}
            WORKING_DIRECTORY "${SIP_BUILD_DIR}"
            COMMENT "Generating SIP 6 bindings for ${PROJECT_NAME}"
            VERBATIM)
        python3_add_library(lib${PROJECT_NAME} MODULE WITH_SOABI "${_source}")
        set_target_properties(lib${PROJECT_NAME} PROPERTIES
          LIBRARY_OUTPUT_DIRECTORY "${sip_LIBRARY_DIR}")
        target_include_directories(lib${PROJECT_NAME} PRIVATE
          "${SIP_BUILD_DIR}/build" ${INCLUDE_DIRS})
        target_link_directories(lib${PROJECT_NAME} PRIVATE ${LIBRARY_DIRS})
        target_link_libraries(lib${PROJECT_NAME} PRIVATE ${LIBRARIES})
        target_link_options(lib${PROJECT_NAME} PRIVATE ${LDFLAGS_OTHER})
        if(sip_DEPENDENCIES)
            add_dependencies(lib${PROJECT_NAME} ${sip_DEPENDENCIES})
        endif()
        return()
    endif()

    add_custom_command(
        OUTPUT ${SIP_BUILD_DIR}/Makefile
        COMMAND ${Python3_EXECUTABLE} ${sip_SIP_CONFIGURE} ${SIP_BUILD_DIR} ${SIP_FILE} ${sip_LIBRARY_DIR}
          \"${INCLUDE_DIRS}\" \"${LIBRARIES}\" \"${LIBRARY_DIRS}\" \"${LDFLAGS_OTHER}\"
        DEPENDS ${sip_SIP_CONFIGURE} ${SIP_FILE} ${sip_DEPENDS}
        WORKING_DIRECTORY ${sip_SOURCE_DIR}
        COMMENT "Running SIP generator for ${PROJECT_NAME} Python bindings..."
    )

    if(NOT EXISTS "${sip_LIBRARY_DIR}")
        file(MAKE_DIRECTORY ${sip_LIBRARY_DIR})
    endif()

    if(WIN32)
      set(MAKE_EXECUTABLE NMake.exe)
    else()
      find_program(MAKE_PROGRAM NAMES make)
      message(STATUS "Found required make: ${MAKE_PROGRAM}")
      set(MAKE_EXECUTABLE ${MAKE_PROGRAM})
    endif()

    add_custom_command(
        OUTPUT ${sip_LIBRARY_DIR}/lib${PROJECT_NAME}${CMAKE_SHARED_LIBRARY_SUFFIX}
        COMMAND ${MAKE_EXECUTABLE}
        DEPENDS ${SIP_BUILD_DIR}/Makefile
        WORKING_DIRECTORY ${SIP_BUILD_DIR}
        COMMENT "Compiling generated code for ${PROJECT_NAME} Python bindings..."
    )

    add_custom_target(lib${PROJECT_NAME} ALL
        DEPENDS ${sip_LIBRARY_DIR}/lib${PROJECT_NAME}${CMAKE_SHARED_LIBRARY_SUFFIX}
        COMMENT "Meta target for ${PROJECT_NAME} Python bindings..."
    )
    add_dependencies(lib${PROJECT_NAME} ${sip_DEPENDENCIES})
endfunction()
