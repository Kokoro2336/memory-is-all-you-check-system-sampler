#!/usr/bin/env python3
import os
import glob
import re
import sys

def inject_code_to_c_files(base_dir, cwe_number):
    """在指定CWE的所有C文件中插入代码"""
    pattern = os.path.join(base_dir, "testcases", f"CWE{cwe_number}_*", "**", "*.c")
    c_files = glob.glob(pattern, recursive=True)
    
    print(f"Found {len(c_files)} C files for CWE{cwe_number}")
    
    for c_file in c_files:
        inject_code_to_file(c_file)

def inject_code_to_file(file_path):
    """在单个C文件中插入代码"""
    try:
        with open(file_path, 'r') as f:
            content = f.read()
        
        # 检查是否已经注入过代码（避免重复注入）
        if "/* INJECTED INCLUDES START */" in content:
            print(f"Code already injected in {file_path}, skipping...")
            return
        
        modified_content = content
        
        # 1. 插入#include语句到最后一个#include后面
        modified_content = inject_includes(modified_content)
        
        # 2. 插入INJECTED_CODE宏到main函数的开头
        modified_content = inject_main_code(modified_content)
        
        # 写入修改后的文件
        with open(file_path, 'w') as f:
            f.write(modified_content)
        
        print(f"Code injected into {file_path}")
        
    except Exception as e:
        print(f"Error processing {file_path}: {e}")

def inject_includes(content):
    """在最后一个#include后面插入sampler.hpp包含语句"""
    # 找到所有#include语句
    include_pattern = r'(#include\s*[<"][^>"]*[>"])'
    matches = list(re.finditer(include_pattern, content))
    
    # 要注入的include语句
    injected_include = '#include "sampler.h"'
    
    if not matches:
        print("No #include found, inserting at the beginning")
        injected_includes = f"/* INJECTED INCLUDES START */\n{injected_include}\n/* INJECTED INCLUDES END */\n\n"
        return injected_includes + content
    
    # 找到最后一个#include的位置
    last_match = matches[-1]
    insert_pos = last_match.end()
    
    # 构造要插入的#include代码
    injected_includes = f"\n\n/* INJECTED INCLUDES START */\n{injected_include}\n/* INJECTED INCLUDES END */"
    
    # 插入代码
    new_content = content[:insert_pos] + injected_includes + content[insert_pos:]
    
    return new_content

def inject_main_code(content):
    """在main函数的开头插入INJECTED_CODE宏"""
    # 查找main函数的多种可能形式
    main_patterns = [
        r'(int\s+main\s*\([^)]*\)\s*{)',
        r'(void\s+main\s*\([^)]*\)\s*{)',
        r'(main\s*\([^)]*\)\s*{)',
    ]
    
    for pattern in main_patterns:
        matches = list(re.finditer(pattern, content, re.MULTILINE))
        
        if matches:
            # 使用第一个匹配的main函数
            match = matches[0]
            insert_pos = match.end()
            
            # 构造要插入的INJECTED_CODE宏
            injected_code = f"\n    /* INJECTED MAIN CODE START */\n    INJECTED_CODE;\n    /* INJECTED MAIN CODE END */\n"
            
            # 插入代码
            new_content = content[:insert_pos] + injected_code + content[insert_pos:]
            return new_content
    
    print("No main function found, cannot inject main code")
    return content

if __name__ == "__main__":
    print("Starting code injection script...")
    print(f"Arguments received: {sys.argv}")
    
    if len(sys.argv) < 3:
        print("Usage: python3 injected_code.py <BASE_DIR> <CWE_NUMBER>")
        print("Example: python3 injected_code.py juliet-test-suite-c 121")
        sys.exit(1)
    
    base_dir = sys.argv[1]
    cwe_number = int(sys.argv[2])
    
    print(f"Base directory: {base_dir}")
    print(f"CWE number: {cwe_number}")
    
    # 检查基础目录是否存在
    if not os.path.exists(base_dir):
        print(f"Error: Base directory {base_dir} not found")
        sys.exit(1)
    
    inject_code_to_c_files(base_dir, cwe_number)
    print(f"Code injection completed for CWE{cwe_number}")
