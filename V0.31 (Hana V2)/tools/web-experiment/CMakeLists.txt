cmake_minimum_required(VERSION 3.26)
project(TRE_Web_Experimental LANGUAGES C CXX)
find_package(Python 3.14 EXACT REQUIRED COMPONENTS Interpreter Development.Module)
find_package(nanobind CONFIG REQUIRED)
if(NOT EMSCRIPTEN)
  message(FATAL_ERROR "This experimental package only targets Emscripten.")
endif()
set(ENGINE "${CMAKE_CURRENT_SOURCE_DIR}/../..")
file(READ "${ENGINE}/src/Hana.py" HANA_BYTES HEX)
string(REGEX REPLACE "(..)" "0x\\1," HANA_BYTES "${HANA_BYTES}")
file(CONFIGURE OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/HanaSource.h" CONTENT "constexpr unsigned char hanaSource[]={@HANA_BYTES@0};\n" @ONLY)
file(WRITE "${CMAKE_CURRENT_BINARY_DIR}/TreIcon.h" "constexpr unsigned char treIcon[]={0};\n")
option(TRE_WEB_NATIVE_ASSETS "Compile native model/image/audio codecs for WebGL" ON)
set(TRE_WEB_DEPS "$ENV{TRE_WEB_DEPS}" CACHE PATH "Directory prepared by build-deps.sh")
set(WEB_ASSET_SOURCES)
if(TRE_WEB_NATIVE_ASSETS)
    if(NOT TRE_WEB_DEPS)
        message(FATAL_ERROR "Run build-deps.sh and set TRE_WEB_DEPS to its output; or opt into the minimal subset with -DTRE_WEB_NATIVE_ASSETS=OFF.")
    endif()
    foreach(required
        assimp-build/lib/libassimp.a webp-build/libwebpdecoder.a jpeg-turbo-build/libturbojpeg.a)
        if(NOT EXISTS "${TRE_WEB_DEPS}/${required}")
            message(FATAL_ERROR "Missing native WebAssembly dependency: ${TRE_WEB_DEPS}/${required}")
        endif()
    endforeach()
    set(TRE_AUDIO_DIR "${TRE_WEB_DEPS}/audio-codecs" CACHE PATH "Pinned native audio decoder sources")
    include("${ENGINE}/cmake/AudioCodecs.cmake")
    list(APPEND WEB_ASSET_SOURCES "${ENGINE}/src/Scene.cpp" "${ENGINE}/src/Jpeg.cpp" "${ENGINE}/src/AudioDecode.cpp")
endif()
nanobind_add_module(tre NB_STATIC NOMINSIZE
 ${ENGINE}/tre.cpp ${ENGINE}/src/WebPlatform.cpp ${ENGINE}/src/Audio.cpp ${ENGINE}/src/Obj.cpp ${ENGINE}/src/Primitives.cpp
 ${ENGINE}/src/Physics.cpp ${ENGINE}/src/Animation.cpp ${ENGINE}/src/Image.cpp ${ENGINE}/src/Container.cpp ${ENGINE}/src/Png.cpp
 "$ENV{EMSDK}/upstream/emscripten/system/lib/html5/dom_pk_codes.c" ${WEB_ASSET_SOURCES})
target_compile_features(tre PRIVATE cxx_std_17)
target_compile_definitions(tre PRIVATE TRE_WEB_EXPERIMENT)
target_compile_options(tre PRIVATE -fwasm-exceptions -sSUPPORT_LONGJMP=wasm)
target_compile_options(nanobind-static PRIVATE -fwasm-exceptions -sSUPPORT_LONGJMP=wasm)
target_link_options(tre PRIVATE -fwasm-exceptions -sSUPPORT_LONGJMP=wasm)
set(SYSROOT "$ENV{EMSDK}/upstream/emscripten/cache/sysroot")
set(PIC "${SYSROOT}/lib/wasm32-emscripten/pic")
target_include_directories(tre PRIVATE "${CMAKE_CURRENT_BINARY_DIR}" "${SYSROOT}/include" "${SYSROOT}/include/freetype2")
target_link_libraries(tre PRIVATE "${PIC}/libSDL2.a" "${PIC}/libfreetype.a")
if(TRE_WEB_NATIVE_ASSETS)
    target_compile_definitions(tre PRIVATE TRE_WEB_NATIVE_ASSETS)
    target_include_directories(tre PRIVATE
        "${TRE_WEB_DEPS}/assimp-6.0.6/include" "${TRE_WEB_DEPS}/assimp-build/include"
        "${TRE_WEB_DEPS}/libwebp-1.6.0/src"
        "${TRE_WEB_DEPS}/libjpeg-turbo-3.1.2/src"
        "${TRE_WEB_DEPS}/jpeg-turbo-build" "${TRE_AUDIO_DIR}")
    target_link_libraries(tre PRIVATE
        "${TRE_WEB_DEPS}/assimp-build/lib/libassimp.a"
        "${TRE_WEB_DEPS}/webp-build/libwebpdecoder.a"
        "${TRE_WEB_DEPS}/jpeg-turbo-build/libturbojpeg.a")
endif()
target_link_libraries(tre PRIVATE "${PIC}/libz.a")
install(TARGETS tre LIBRARY DESTINATION .)
