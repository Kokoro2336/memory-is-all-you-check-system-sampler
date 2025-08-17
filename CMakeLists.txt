cmake_minimum_required(VERSION 3.10)
project(OSProject248)

# 启用 compile_commands.json 的生成
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

# 设置 C++ 标准
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# 查找LLVM
find_package(LLVM 21 REQUIRED CONFIG)
message(STATUS "Found LLVM ${LLVM_VERSION}")
message(STATUS "Using LLVMConfig.cmake in: ${LLVM_DIR}")

find_package(spdlog 1.10 REQUIRED)
message(STATUS "Found spdlog ${spdlog_VERSION}")
message(STATUS "Using spdlogConfig.cmake in: ${spdlog_DIR}")

add_subdirectory(external/json)

# 编译选项
add_compile_options(-Wall -Wextra -O3 -flto -march=native -DNO_LOG -DDFS)

# 添加全局头文件路径
include_directories(${LLVM_INCLUDE_DIRS})
include_directories(    external/tomlplusplus
external/cxxopts/include
)
add_definitions(${LLVM_DEFINITIONS})

# 全局链接器选项
set(CMAKE_EXE_LINKER_FLAGS "${CMAKE_EXE_LINKER_FLAGS} -rdynamic")

# 映射LLVM库
llvm_map_components_to_libnames(llvm_libs bitreader core support irreader analysis)

# 添加static模块
add_subdirectory(static)
