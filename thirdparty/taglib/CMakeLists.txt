if(APP_DEPS STREQUAL "vcpkg")
    # From vcpkg.json (APP_DEPS), under `tag`, the from-source target's name.
    find_package(TagLib CONFIG REQUIRED)
    add_library(tag INTERFACE)
    target_link_libraries(tag INTERFACE TagLib::tag)
    return()
endif()

# Build TagLib from external/taglib as a static lib with debug symbols.
# Output target: tag.
set(BUILD_SHARED_LIBS  OFF CACHE BOOL "" FORCE)
set(BUILD_TESTING      OFF CACHE BOOL "" FORCE)
set(BUILD_EXAMPLES     OFF CACHE BOOL "" FORCE)
set(BUILD_BINDINGS     OFF CACHE BOOL "" FORCE)
add_subdirectory(
    ${CMAKE_SOURCE_DIR}/external/taglib
    ${CMAKE_BINARY_DIR}/thirdparty/taglib/build
    EXCLUDE_FROM_ALL)
app_profilable_treatment(tag)
