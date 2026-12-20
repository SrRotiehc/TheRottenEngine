# Only replace nb_func.cpp in our private static library. The original source
# tree stays read-only and all non-error paths are compiled as supplied.
get_target_property(tre_links tre LINK_LIBRARIES)
foreach(tre_dep IN LISTS tre_links)
    if(tre_dep MATCHES "^nanobind-static")
        set(tre_bindings "${tre_dep}")
    endif()
endforeach()
if(NOT tre_bindings)
    message(FATAL_ERROR "TRE needs static nanobind. Install nanobind==3.1.0.")
endif()
set(dispatch "${NB_DIR}/src/nb_func.cpp")
set(local_dispatch "${CMAKE_CURRENT_BINARY_DIR}/tre_nb_func.cpp")
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
    "${dispatch}" "${CMAKE_CURRENT_LIST_DIR}/BindingErrors.py")
execute_process(
    COMMAND "${Python_EXECUTABLE}" "${CMAKE_CURRENT_LIST_DIR}/BindingErrors.py"
            "${dispatch}" "${local_dispatch}"
    COMMAND_ERROR_IS_FATAL ANY)
get_target_property(tre_sources ${tre_bindings} SOURCES)
list(REMOVE_ITEM tre_sources "${dispatch}")
list(APPEND tre_sources "${local_dispatch}")
set_property(TARGET ${tre_bindings} PROPERTY SOURCES "${tre_sources}")
target_include_directories(${tre_bindings} PRIVATE "${NB_DIR}/src" "${CMAKE_CURRENT_SOURCE_DIR}/src")
target_compile_definitions(tre PRIVATE NB_DOMAIN=tre_v025)
