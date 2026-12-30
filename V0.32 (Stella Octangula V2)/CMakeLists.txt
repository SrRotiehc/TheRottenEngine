cmake_minimum_required(VERSION 3.26)
project(TheRottenEngine LANGUAGES C CXX)

set(TRE_PYTHON_TARGET "3.11" CACHE STRING
    "Python target: 3.11 for a version-specific module, or 3.12 for abi3")
set_property(CACHE TRE_PYTHON_TARGET PROPERTY STRINGS "3.11" "3.12")

if(TRE_PYTHON_TARGET STREQUAL "3.11")
    find_package(Python 3.11 EXACT REQUIRED
        COMPONENTS Interpreter Development.Module)
    set(TRE_STABLE_ABI OFF)
elseif(TRE_PYTHON_TARGET STREQUAL "3.12")
    find_package(Python 3.12 EXACT REQUIRED
        COMPONENTS Interpreter Development.Module
        OPTIONAL_COMPONENTS Development.SABIModule)
    if(NOT Python_Development.SABIModule_FOUND)
        message(FATAL_ERROR
            "Python 3.12 Stable ABI development files were not found. "
            "Install the Python 3.12 development package.")
    endif()
    set(TRE_STABLE_ABI ON)
else()
    message(FATAL_ERROR
        "Unsupported TRE_PYTHON_TARGET=${TRE_PYTHON_TARGET}. "
        "Use 3.11 or 3.12.")
endif()

find_package(nanobind CONFIG REQUIRED)
if(WIN32)
    find_path(SDL_INCLUDE SDL2/SDL.h REQUIRED)
    find_library(SDL_LIB NAMES SDL2 REQUIRED)
    add_library(SDL2::SDL2 UNKNOWN IMPORTED)
    set_target_properties(SDL2::SDL2 PROPERTIES IMPORTED_LOCATION "${SDL_LIB}"
        INTERFACE_INCLUDE_DIRECTORIES "${SDL_INCLUDE}")
else()
    find_package(PkgConfig REQUIRED)
    pkg_check_modules(SDL2 REQUIRED IMPORTED_TARGET sdl2>=2.0.16)
    add_library(SDL2::SDL2 ALIAS PkgConfig::SDL2)
endif()
find_package(OpenGL REQUIRED)
find_package(Threads REQUIRED)

find_package(ZLIB REQUIRED)
find_path(ASSIMP_HEADERS assimp/Importer.hpp REQUIRED)
find_library(ASSIMP_LIB NAMES assimp REQUIRED)
find_path(WEBP_HEADERS webp/decode.h REQUIRED)
find_library(WEBP_LIB NAMES webpdecoder webp REQUIRED)
find_path(TURBOJPEG_INCLUDE_DIR turbojpeg.h REQUIRED)
# Distribution archives may lack PIC. Opt in only with a PIC build.
option(TRE_STATIC_JPEG "Link libturbojpeg.a into each extension" OFF)
if(TRE_STATIC_JPEG)
    find_library(TURBOJPEG_ARCHIVE NAMES libturbojpeg.a REQUIRED)
    set(JPEG_CODEC "${TURBOJPEG_ARCHIVE}")
else()
    find_library(TURBOJPEG_LIBRARY NAMES turbojpeg REQUIRED)
    set(JPEG_CODEC "${TURBOJPEG_LIBRARY}")
endif()

include(cmake/AudioCodecs.cmake)
# Bundle a 64 px copy of TRE_logo.png. A standalone module needs no asset path.
set(TRE_ICON "${CMAKE_CURRENT_SOURCE_DIR}/src/tre-icon.png")
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${TRE_ICON}")
file(READ "${TRE_ICON}" TRE_ICON_BYTES HEX)
string(REGEX REPLACE "(..)" "0x\\1," TRE_ICON_BYTES "${TRE_ICON_BYTES}")
file(CONFIGURE OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/TreIcon.h"
    CONTENT "constexpr unsigned char treIcon[] = {@TRE_ICON_BYTES@};\n" @ONLY)

set(TRE_HANA "${CMAKE_CURRENT_SOURCE_DIR}/src/Hana.py")
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${TRE_HANA}")
file(READ "${TRE_HANA}" TRE_HANA_BYTES HEX)
string(REGEX REPLACE "(..)" "0x\\1," TRE_HANA_BYTES "${TRE_HANA_BYTES}")
# Compile the desktop networking helper alongside Hana. Imports stay lazy
# so local rendering does not initialize sockets, threads or OpenSSL.
set(TRE_NET "${CMAKE_CURRENT_SOURCE_DIR}/tools/networking/tre_net.py")
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${TRE_NET}")
file(READ "${TRE_NET}" TRE_NET_BYTES HEX)
string(REGEX REPLACE "(..)" "0x\\1," TRE_NET_BYTES "${TRE_NET_BYTES}")
file(CONFIGURE OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/HanaSource.h"
    CONTENT "#define TRE_EMBED_NET 1\nconstexpr unsigned char treNetSource[] = {@TRE_NET_BYTES@0};\nconstexpr unsigned char hanaSource[] = {@TRE_HANA_BYTES@0};\n" @ONLY)

set(ENGINE_SOURCES tre.cpp src/MediaPipe.cpp src/Audio.cpp src/AudioDecode.cpp src/Gpu.cpp src/Obj.cpp src/Primitives.cpp src/Physics.cpp src/Animation.cpp src/Scene.cpp src/Image.cpp src/Container.cpp src/Png.cpp src/Jpeg.cpp)
if(TRE_STABLE_ABI)
    nanobind_add_module(tre NOMINSIZE NB_STATIC STABLE_ABI ${ENGINE_SOURCES})
else()
    nanobind_add_module(tre NOMINSIZE NB_STATIC ${ENGINE_SOURCES})
endif()

target_compile_features(tre PRIVATE cxx_std_17)
target_include_directories(tre PRIVATE "${CMAKE_CURRENT_BINARY_DIR}" "${TRE_AUDIO_DIR}" "${TURBOJPEG_INCLUDE_DIR}" "${ASSIMP_HEADERS}" "${WEBP_HEADERS}")
if(WIN32)
    target_compile_definitions(tre PRIVATE NOMINMAX WIN32_LEAN_AND_MEAN SDL_MAIN_HANDLED)
    target_link_libraries(tre PRIVATE dxgi)
    if(MSVC)
        target_compile_options(tre PRIVATE /utf-8 /bigobj /Zc:__cplusplus /MP)
    endif()
    if(TRE_STABLE_ABI)
        set_target_properties(tre PROPERTIES SUFFIX ".pyd")
    endif()
else()
    target_link_options(tre PRIVATE "LINKER:--exclude-libs,libturbojpeg.a:libassimp.a:libwebpdecoder.a")
endif()
target_link_libraries(tre PRIVATE
    "${ASSIMP_LIB}"
    "${WEBP_LIB}"
    "${JPEG_CODEC}"
    ZLIB::ZLIB
    SDL2::SDL2
    $<$<NOT:$<PLATFORM_ID:Windows>>:OpenGL::GL>
    Threads::Threads
)

set_target_properties(tre PROPERTIES
    OUTPUT_NAME "tre"
    CXX_VISIBILITY_PRESET hidden
    VISIBILITY_INLINES_HIDDEN ON
)

message(STATUS "tre Python target: ${TRE_PYTHON_TARGET}")
message(STATUS "tre stable ABI: ${TRE_STABLE_ABI}")
message(STATUS "Python interpreter: ${Python_EXECUTABLE}")

# Keep text usable without a platform-specific font DLL or a Python dependency.
include(FetchContent)
option(TRE_VULKAN_RAYS "Build dynamically loaded Vulkan ray queries" ON)
if(TRE_VULKAN_RAYS)
    # Headers only. Users with no Vulkan loader can still run OpenGL.
    FetchContent_Declare(tre_vk_headers
        URL "https://codeload.github.com/KhronosGroup/Vulkan-Headers/tar.gz/b379292b2ab6df5771ba9870d53cf8b2c9295daf"
        SOURCE_SUBDIR tre-headers-only
        DOWNLOAD_EXTRACT_TIMESTAMP TRUE)
    FetchContent_MakeAvailable(tre_vk_headers)
    set(TRE_QUERY_HEADER "${CMAKE_CURRENT_BINARY_DIR}/TreRayQuery.h")
    add_custom_command(OUTPUT "${TRE_QUERY_HEADER}"
        COMMAND "${Python_EXECUTABLE}" -ISB "${CMAKE_CURRENT_SOURCE_DIR}/tools/ray_shader.py" --header "${TRE_QUERY_HEADER}"
        DEPENDS tools/ray_shader.py src/RayQuery.spv VERBATIM)
    target_sources(tre PRIVATE src/RayVulkan.cpp "${TRE_QUERY_HEADER}")
    target_compile_definitions(tre PRIVATE TRE_VULKAN_RAYS=1)
    target_include_directories(tre PRIVATE "${tre_vk_headers_SOURCE_DIR}/include")
    if(CMAKE_DL_LIBS)
        target_link_libraries(tre PRIVATE "${CMAKE_DL_LIBS}")
    endif()
endif()
set(BUILD_SHARED_LIBS OFF)
set(FT_DISABLE_ZLIB ON CACHE BOOL "" FORCE)
set(FT_DISABLE_BZIP2 ON CACHE BOOL "" FORCE)
set(FT_DISABLE_PNG ON CACHE BOOL "" FORCE)
set(FT_DISABLE_HARFBUZZ ON CACHE BOOL "" FORCE)
set(FT_DISABLE_BROTLI ON CACHE BOOL "" FORCE)
# FreeType 2.15.0, pinned to the release commit.
FetchContent_Declare(tre_freetype
    URL "https://codeload.github.com/freetype/freetype/tar.gz/37515cf56ba3349656049edbed89ffc6f6466f2d"
    DOWNLOAD_EXTRACT_TIMESTAMP TRUE)
FetchContent_MakeAvailable(tre_freetype)
set_target_properties(freetype PROPERTIES POSITION_INDEPENDENT_CODE ON C_VISIBILITY_PRESET hidden)
target_link_libraries(tre PRIVATE freetype)
include(cmake/BindingErrors.cmake)
