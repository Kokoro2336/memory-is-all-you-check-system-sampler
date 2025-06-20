cmake_minimum_required(VERSION 3.6)

set(CMAKE_C_COMPILE_OBJECT "$(CC) <DEFINES> <INCLUDES> <FLAGS> -o <OBJECT> -c <SOURCE>")
set(CMAKE_CXX_COMPILE_OBJECT "$(CXX) <DEFINES> <INCLUDES> <FLAGS> -o <OBJECT> -c <SOURCE>")

include(CMakeParseArguments)

# --- 定义一个选项来控制构建模式，默认为OFF ---
option(GENERATE_IR_ONLY "Only generate LLVM IR, skip executables" OFF)
# --- 根据模式决定是否需要LLVM工具 ---
if(GENERATE_IR_ONLY)
    find_program(LLVM_LINK_EXECUTABLE llvm-link REQUIRED)
    find_program(LLVM_DIS_EXECUTABLE llvm-dis REQUIRED)
endif()

get_filename_component(CWE_FOLDER "${CMAKE_SOURCE_DIR}" NAME)
string(REGEX MATCH "^CWE[0-9]+" CWE_NAME "${CWE_FOLDER}")

project("juliet-c-${CWE_NAME}")

set(CMAKE_POSITION_INDEPENDENT_CODE ON)

set(CMAKE_C_FLAGS_RELWITHDEBINFO "-g")
set(CMAKE_C_FLAGS_RELEASE "-g")
set(CMAKE_C_FLAGS_MINSIZEREL "-g")
add_compile_options(-O0)

# --- 统一的函数，根据标志选择行为 ---
function(add_juliet_test target_name)
    set(options "")
    set(oneValueArgs "DEFINITION")
    set(multiValueArgs "SOURCES")
    
    cmake_parse_arguments(ARGS "${options}" "${oneValueArgs}" "${multiValueArgs}" ${ARGN})

    if(GENERATE_IR_ONLY)
        # --- IR-Only 模式的逻辑 ---
        list(APPEND ARGS_SOURCES "${SUPPORT_DIR}/io.c")
        set(ir_output_dir "${CMAKE_BINARY_DIR}/${CWE_NAME}/ir")
        set(final_ll_file "${ir_output_dir}/${target_name}.ll")
        set(linked_bc_file "${CMAKE_CURRENT_BINARY_DIR}/${target_name}_temp.bc")
        file(MAKE_DIRECTORY ${ir_output_dir})

        get_property(include_dirs DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR} PROPERTY INCLUDE_DIRECTORIES)
        set(include_flags "")
        foreach(dir ${include_dirs})
            list(APPEND include_flags "-I${dir}")
        endforeach()
        set(compile_flags ${CMAKE_C_FLAGS} ${include_flags} -D${ARGS_DEFINITION})
        list(APPEND compile_flags "-DINCLUDEMAIN")

        set(commands "")
        set(bc_files "")
        foreach(source_file ${ARGS_SOURCES})
            get_filename_component(source_name ${source_file} NAME_WE)
            set(bc_file "${CMAKE_CURRENT_BINARY_DIR}/${target_name}_${source_name}.bc")
            list(APPEND bc_files ${bc_file})
            list(APPEND commands COMMAND ${CMAKE_C_COMPILER} ${compile_flags} -c -emit-llvm -o ${bc_file} ${source_file})
        endforeach()
        list(APPEND commands COMMAND ${LLVM_LINK_EXECUTABLE} -o ${linked_bc_file} ${bc_files})
        list(APPEND commands COMMAND ${LLVM_DIS_EXECUTABLE} -o ${final_ll_file} ${linked_bc_file})
        list(APPEND commands COMMAND ${CMAKE_COMMAND} -E rm ${bc_files} ${linked_bc_file})

        add_custom_target(${target_name}_ir ALL ${commands} DEPENDS ${ARGS_SOURCES} COMMENT "Generating LLVM IR for ${target_name}" VERBATIM)
    else()
        # --- 默认模式：生成可执行文件 ---
        add_executable(${target_name} ${ARGS_SOURCES})
        target_link_libraries(${target_name} PRIVATE support)
        set_target_properties(${target_name} PROPERTIES COMPILE_DEFINITIONS ${ARGS_DEFINITION})
        target_compile_definitions(${target_name} PRIVATE INCLUDEMAIN)
    endif()
endfunction()
# --- 函数定义结束 ---

option(PLACE_OUTPUT_IN_TOPLEVEL_DIR "Use TOPLEVEL_DIR/bin as the output for all test binaries" ON)
set(TOPLEVEL_DIR "${CMAKE_SOURCE_DIR}/../..")
if (PLACE_OUTPUT_IN_TOPLEVEL_DIR)
    set(OUTPUT_DIR "bin" CACHE STRING "output directory relative to top-level juliet directory")
    set(CMAKE_BINARY_DIR "${TOPLEVEL_DIR}/${OUTPUT_DIR}")
    set(CMAKE_RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/${CWE_NAME}")
    set(CMAKE_LIBRARY_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/support")
    set(CMAKE_ARCHIVE_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/support")
else()
    set(CMAKE_RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
    set(CMAKE_LIBRARY_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/lib")
    set(CMAKE_ARCHIVE_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/lib")
endif()

set(SUPPORT_DIR "${TOPLEVEL_DIR}/testcasesupport")
add_library(support STATIC "${SUPPORT_DIR}/io.c" "${SUPPORT_DIR}/std_thread.c")
include_directories("${SUPPORT_DIR}")
# link_libraries(support pthread m) # This is better handled by target_link_libraries
add_definitions(-DINCLUDEMAIN)

if(NOT GENERATE_IR_ONLY)
    add_custom_command(OUTPUT "${CMAKE_BINARY_DIR}/juliet-run.sh"
                       COMMAND "${CMAKE_COMMAND}" -E copy "${TOPLEVEL_DIR}/juliet-run.sh" "${CMAKE_BINARY_DIR}/juliet-run.sh"
                       DEPENDS "${TOPLEVEL_DIR}/juliet-run.sh")
    add_custom_target(copy-run-script ALL DEPENDS "${CMAKE_BINARY_DIR}/juliet-run.sh")
endif()

file(GLOB_RECURSE WINDOWS_FILES CWE*w32*.c* CWE*wchar_t*.c* CWE*w32*.h CWE*wchar_t*.h)
file(GLOB_RECURSE SOURCE_FILES CWE*.c CWE*.cpp)
list(REMOVE_ITEM SOURCE_FILES ${WINDOWS_FILES} "")

option(ONLY_C_FILES "Compile only C source files" OFF)

file(GLOB_RECURSE WINDOWS_FILES CWE*w32*.c* CWE*wchar_t*.c* CWE*w32*.h CWE*wchar_t*.h)
if(ONLY_C_FILES)
    message(STATUS "Compiling only C files.")
    file(GLOB_RECURSE SOURCE_FILES CWE*.c)
else()
    file(GLOB_RECURSE SOURCE_FILES CWE*.c CWE*.cpp)
endif()
list(REMOVE_ITEM SOURCE_FILES ${WINDOWS_FILES} "")

foreach(SOURCE_FILE ${SOURCE_FILES})
  get_filename_component(SOURCE_NAME "${SOURCE_FILE}" NAME)
  get_filename_component(SOURCE_DIRECTORY "${SOURCE_FILE}" DIRECTORY)
  string(REGEX MATCH "^CWE[0-9]+_.+__.+_[0-9][0-9]" EXECUTABLE_NAME "${SOURCE_NAME}")

  if(NOT TARGET "${EXECUTABLE_NAME}-good" AND NOT TARGET "${EXECUTABLE_NAME}-good_ir")
    list(FIND SOURCE_FILES "${SOURCE_DIRECTORY}/${EXECUTABLE_NAME}_good1.cpp" CLASS_TEST)
    if(NOT ${CLASS_TEST} EQUAL "-1")
      add_juliet_test("${EXECUTABLE_NAME}-good" SOURCES "${SOURCE_DIRECTORY}/${EXECUTABLE_NAME}_good1.cpp" DEFINITION "OMITBAD")
      add_juliet_test("${EXECUTABLE_NAME}-bad" SOURCES "${SOURCE_DIRECTORY}/${EXECUTABLE_NAME}_bad.cpp" DEFINITION "OMITGOOD")
    else()
      set(EXECUTABLE_SOURCES ${SOURCE_FILES})
      list(FILTER EXECUTABLE_SOURCES INCLUDE REGEX "^${SOURCE_DIRECTORY}/${EXECUTABLE_NAME}")
      add_juliet_test("${EXECUTABLE_NAME}-good" SOURCES ${EXECUTABLE_SOURCES} DEFINITION "OMITBAD")
      add_juliet_test("${EXECUTABLE_NAME}-bad" SOURCES ${EXECUTABLE_SOURCES} DEFINITION "OMITGOOD")
    endif()

    if(NOT GENERATE_IR_ONLY)
        set_target_properties("${EXECUTABLE_NAME}-good" PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_RUNTIME_OUTPUT_DIRECTORY}/good")
        set_target_properties("${EXECUTABLE_NAME}-bad" PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_RUNTIME_OUTPUT_DIRECTORY}/bad")
    endif()
  endif()
endforeach()