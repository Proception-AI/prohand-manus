cmake_minimum_required(VERSION 3.16)
project(manus_bridge LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type" FORCE)
endif()

if(NOT "$ENV{MANUS_SDK_DIR}" STREQUAL "")
  set(default_manus_sdk_dir "$ENV{MANUS_SDK_DIR}")
else()
  get_filename_component(default_manus_sdk_dir
    "${CMAKE_CURRENT_SOURCE_DIR}/../../../third-party/manus-sdk/linux/C++/SDKClient/ManusSDK" ABSOLUTE)
endif()
set(MANUS_SDK_DIR "${default_manus_sdk_dir}" CACHE PATH
  "MANUS SDK 3.2.1 ManusSDK folder that holds include/, lib/amd64/ and lib/aarch64/")

if(CMAKE_SYSTEM_PROCESSOR MATCHES "^(x86_64|AMD64|amd64)$")
  set(MANUS_SDK_ARCH amd64)
elseif(CMAKE_SYSTEM_PROCESSOR MATCHES "^(aarch64|arm64|ARM64)$")
  set(MANUS_SDK_ARCH aarch64)
else()
  message(FATAL_ERROR "manus-bridge builds for x86_64 and aarch64 only, not '${CMAKE_SYSTEM_PROCESSOR}'.")
endif()

set(MANUS_SDK_LIB "${MANUS_SDK_DIR}/lib/${MANUS_SDK_ARCH}/libManusSDK-${MANUS_SDK_ARCH}.so")
if(NOT EXISTS "${MANUS_SDK_DIR}/include/ManusSDK.h" OR NOT EXISTS "${MANUS_SDK_LIB}")
  message(FATAL_ERROR
    "MANUS_SDK_DIR must be the MANUS SDK 3.2.1 ManusSDK folder with include/ManusSDK.h "
    "and lib/${MANUS_SDK_ARCH}/libManusSDK-${MANUS_SDK_ARCH}.so (now: '${MANUS_SDK_DIR}').")
endif()

set(BRIDGE_LIB_DIR "${CMAKE_CURRENT_BINARY_DIR}/lib")
file(MAKE_DIRECTORY "${BRIDGE_LIB_DIR}")
file(CREATE_LINK "${MANUS_SDK_LIB}" "${BRIDGE_LIB_DIR}/libManusSDK.so" SYMBOLIC)

add_library(ManusSDK SHARED IMPORTED)
set_target_properties(ManusSDK PROPERTIES
  IMPORTED_LOCATION "${BRIDGE_LIB_DIR}/libManusSDK.so"
  IMPORTED_NO_SONAME TRUE
  INTERFACE_INCLUDE_DIRECTORIES "${MANUS_SDK_DIR}/include")

find_package(Threads REQUIRED)

add_executable(manus-bridge src/main.cpp)
target_compile_options(manus-bridge PRIVATE -Wall -Wextra)
target_link_libraries(manus-bridge PRIVATE ManusSDK Threads::Threads)
target_link_options(manus-bridge PRIVATE "LINKER:--disable-new-dtags")
set_target_properties(manus-bridge PROPERTIES
  RUNTIME_OUTPUT_DIRECTORY "${CMAKE_CURRENT_BINARY_DIR}/bin"
  BUILD_WITH_INSTALL_RPATH TRUE
  INSTALL_RPATH "$ORIGIN/../lib")

install(TARGETS manus-bridge RUNTIME DESTINATION bin)
install(FILES "${MANUS_SDK_LIB}" DESTINATION lib RENAME libManusSDK.so)

set(NOTICE_DIR share/doc/manus-bridge)
install(FILES NOTICE LICENSE ../THIRD_PARTY_NOTICES.md DESTINATION ${NOTICE_DIR})
