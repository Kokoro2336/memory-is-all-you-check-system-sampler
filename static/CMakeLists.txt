# 查找源代码文件
file(GLOB_RECURSE SRC_FILES ${CMAKE_CURRENT_SOURCE_DIR}/src/*.cpp)

# 构建静态库
add_library(MyStaticLib STATIC ${SRC_FILES})
set_target_properties(MyStaticLib PROPERTIES
    ARCHIVE_OUTPUT_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}/bin
)

# 添加头文件路径
target_include_directories(MyStaticLib PUBLIC
    ${CMAKE_CURRENT_SOURCE_DIR}/include
    ${CMAKE_CURRENT_SOURCE_DIR}/utils
    ${CMAKE_CURRENT_SOURCE_DIR}/external/tomlplusplus
)


# 链接LLVM和z3库
target_link_libraries(MyStaticLib PUBLIC
    ${llvm_libs}
    z3
    spdlog::spdlog
)

# main程序
file(GLOB_RECURSE MAIN_FILES ${CMAKE_CURRENT_SOURCE_DIR}/main.cpp)
add_executable(OSProject248 ${MAIN_FILES})
target_link_libraries(OSProject248 PRIVATE MyStaticLib)
set_target_properties(OSProject248 PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}
)