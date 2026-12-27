cmake_minimum_required(VERSION 3.16)
project(TREGameLauncher LANGUAGES CXX)
if(NOT WIN32 OR NOT MSVC OR NOT CMAKE_SIZEOF_VOID_P EQUAL 8)
    message(FATAL_ERROR "The TRE game launcher requires the 64-bit Windows MSVC toolchain.")
endif()
add_executable(tre-game-launcher launcher.cpp)
target_compile_features(tre-game-launcher PRIVATE cxx_std_17)
target_compile_definitions(tre-game-launcher PRIVATE UNICODE _UNICODE WIN32_LEAN_AND_MEAN NOMINMAX)
# A tiny native launcher should not itself add a dependency on the dynamic CRT.
set_property(TARGET tre-game-launcher PROPERTY MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
target_compile_options(tre-game-launcher PRIVATE /utf-8 /W4)
target_link_options(tre-game-launcher PRIVATE /Brepro /INCREMENTAL:NO)

target_link_options(tre-game-launcher PRIVATE "/MANIFEST:EMBED" "/MANIFESTINPUT:${CMAKE_CURRENT_SOURCE_DIR}/longpaths.manifest")
