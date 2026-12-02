# This Viewer uses bundled Volk to load the installed graphics driver and Slang
# for its shaders. Only the Vulkan headers are needed from the SDK at build time.
set(_rev d277a0a3cda9c682708c93279f0c72cd6b0ae3f3)
set(_dir "${CMAKE_BINARY_DIR}/_deps/khronos")
set(_archive "${_dir}/Vulkan-Headers-${_rev}.zip")
set(Vulkan_INCLUDE_DIRS "${_dir}/Vulkan-Headers-${_rev}/include")
file(MAKE_DIRECTORY "${_dir}")
if(NOT EXISTS "${Vulkan_INCLUDE_DIRS}/vulkan/vulkan_core.h")
  file(DOWNLOAD "https://codeload.github.com/KhronosGroup/Vulkan-Headers/zip/${_rev}"
       "${_archive}" TLS_VERIFY ON
       EXPECTED_HASH SHA256=72d63f4f67cb8fa21627be3abaa0c1174229c66d702f48ff310f5a654ffc3efd)
  file(ARCHIVE_EXTRACT INPUT "${_archive}" DESTINATION "${_dir}")
endif()
file(DOWNLOAD
  "https://raw.githubusercontent.com/KhronosGroup/Vulkan-Utility-Libraries/92ff93e94cbf0244336720ed98cbfdc2c84d5350/include/vulkan/vk_enum_string_helper.h"
  "${Vulkan_INCLUDE_DIRS}/vulkan/vk_enum_string_helper.h" TLS_VERIFY ON
  EXPECTED_HASH SHA256=db0226a7e6c89a2de2bf7576b144a721f2b9af9862e6f3fd1c824df8445b1f4f)
set(VulkanExtra_FOUND TRUE)
message(STATUS "Viewer Vulkan headers: ${Vulkan_INCLUDE_DIRS} (bundled Volk loader)")
