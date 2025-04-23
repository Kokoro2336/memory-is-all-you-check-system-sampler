cmake_minimum_required(VERSION 3.10)
project(OSProject248)

# 启用 compile_commands.json 的生成
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

# 设置 C++ 标准
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(LLVM REQUIRED CONFIG)

message(STATUS "Found LLVM ${LLVM_PACKAGE_VERSION}")
message(STATUS "Using LLVMConfig.cmake in: ${LLVM_DIR}")

add_compile_options(-Wall -Wextra -g -lz3)

# 添加头文件搜索路径
include_directories(${CMAKE_SOURCE_DIR}/static/include)
include_directories(${CMAKE_SOURCE_DIR}/utils)

# 添加 LLVM 头文件搜索路径
include_directories(${LLVM_INCLUDE_DIRS})
add_definitions(${LLVM_DEFINITIONS})

# 全局链接器选项，添加 -rdynamic
set(CMAKE_EXE_LINKER_FLAGS "${CMAKE_EXE_LINKER_FLAGS} -rdynamic")

# 查找源代码文件
file(GLOB_RECURSE SRC_FILES ${CMAKE_SOURCE_DIR}/static/src/*.cpp)

# 构建静态库
add_library(MyStaticLib STATIC ${SRC_FILES})
set_target_properties(MyStaticLib PROPERTIES
    ARCHIVE_OUTPUT_DIRECTORY ${CMAKE_SOURCE_DIR}/static/bin
)

llvm_map_components_to_libnames(llvm_libs bitreader core support irreader)

target_link_libraries(MyStaticLib
    ${llvm_libs}
    z3
)

file(GLOB_RECURSE TEST_FILES ${CMAKE_SOURCE_DIR}/static/test/*.cpp)
add_executable(RunTests ${TEST_FILES})
target_link_libraries(RunTests PRIVATE MyStaticLib ${llvm_libs} z3)
set_target_properties(RunTests PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY ${CMAKE_SOURCE_DIR}/static/bin
)

# main file
file(GLOB_RECURSE MAIN_FILES ${CMAKE_SOURCE_DIR}/static/main.cpp)
add_executable(OSProject248 ${MAIN_FILES})
target_link_libraries(OSProject248 PRIVATE MyStaticLib ${llvm_libs} z3)
set_target_properties(OSProject248 PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY ${CMAKE_SOURCE_DIR}/static
)
