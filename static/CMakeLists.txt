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
)


# 链接LLVM和z3库
target_link_libraries(MyStaticLib PUBLIC
    ${llvm_libs}
    z3
    spdlog::spdlog
    nlohmann_json::nlohmann_json
)

# main程序
file(GLOB_RECURSE MAIN_FILES main.cpp)
add_executable(miayc ${MAIN_FILES}) 
target_link_libraries(miayc PRIVATE MyStaticLib)
set_target_properties(miayc PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}
)

add_executable(countBB tools/countBB.cpp)
target_link_libraries(countBB PRIVATE ${llvm_libs})
set_target_properties(countBB PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}/tools
)

add_custom_target(tool)
add_dependencies(tool countBB)