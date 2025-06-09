# test-juliet.py
import os

# 配置
JULIET_DIR = os.path.expanduser("~/2025OS-proj248/static/test/juliet-test")
TESTCASE_DIR = os.path.join(JULIET_DIR, "juliet-test-suite-c/testcases")
SUPPORT_DIR = os.path.join(JULIET_DIR, "juliet-test-suite-c/testcasesupport")
IR_DIR = os.path.join(JULIET_DIR, "ir_files")
ANALYZER = os.path.expanduser("~/2025OS-proj248/static/OSProject248")
OUTPUT_PATH = os.path.join(JULIET_DIR, "output")

# 漏洞类型分类
VULNS = [
    "CWE121_Stack_Based_Buffer_Overflow",
    "CWE122_Heap_Based_Buffer_Overflow",
    "CWE124_Buffer_Underwrite",
    "CWE126_Buffer_Overread",
    "CWE127_Buffer_Underread",
    "CWE415_Double_Free",
    "CWE416_Use_After_Free"
]



# 创建输出目录
os.makedirs(OUTPUT_PATH, exist_ok=True)
os.makedirs(IR_DIR, exist_ok=True)

# 编译支持文件
# clang -c -g -I"$SUPPORT_DIR" "$SUPPORT_DIR/io.c" -o "$SUPPORT_DIR/io.o"
# os.system(f"clang -c -g -I\"{SUPPORT_DIR}\" \"{SUPPORT_DIR}/io.c\" -o \"{SUPPORT_DIR}/io.o\"")

def compileC_to_ir(c_file):
    """编译C文件到IR文件"""
    basename = os.path.basename(c_file)
    ir_file = os.path.join(IR_DIR, f"{basename}.ll")

    """clang -S -emit-llvm -g -O0 -I"$SUPPORT_DIR" \
      -D INCLUDEMAIN \
      "$TEST_FILE" \
      -o "$IR_DIR/test.ll
    """
    print(f"Compiling {c_file} to {ir_file}")
    # 判断是否编译成功
    os.system(f"clang -S -emit-llvm -g -O0 -I\"{SUPPORT_DIR}\" "
              f"-D INCLUDEMAIN \"{c_file}\" -o \"{ir_file}\"")

    if not os.path.exists(ir_file):
        print(f"Error: Compilation failed for {c_file}")
        return None

    return ir_file
    
# 提取出分类的所有.c文件
def get_c_files_by_category(category):
    """获取指定分类下的所有C文件"""
    """category下有诸如s01,s02的文件夹,这些文件夹包含测试c文件"""
    category_dir = os.path.join(TESTCASE_DIR, category)
    c_files = []

    # 检查目录是否存在
    if not os.path.exists(category_dir):
        print(f"Warning: Category directory {category_dir} does not exist")
        return c_files

    for root, dirs, _ in os.walk(category_dir):
        print(f"Searching in {root} for .c files...")
        for dir_name in dirs:
            dir_path = os.path.join(root, dir_name)
            # 遍历目录下的所有.c文件
            for file_name in os.listdir(dir_path):
                if file_name.endswith('.c'):
                    c_file_path = os.path.join(dir_path, file_name)
                    c_files.append(c_file_path)
    return c_files

def analyze_ir(ir_file):
    """分析IR文件"""
    print(f"Analyzing {ir_file}...")
    # 调用分析器进行分析
    # analyzer irfile > output_path/ir_file.out
    os.system(f"{ANALYZER} \"{ir_file}\" > \"{OUTPUT_PATH}/{os.path.basename(ir_file)}.out\"")

def process_c_file(c_file):
    """处理单个C文件"""
    print(f"Processing {c_file}...")
    ir_file = compileC_to_ir(c_file)
    if ir_file:
        # 调用分析器进行分析
        analyze_ir(ir_file)
    else:
        print(f"Skipping {c_file} due to compilation error.")
        return

def process_category(category):
    """处理指定分类下的所有C文件"""
    print(f"Processing category: {category}")
    max = 3
    i = 0

    c_files = get_c_files_by_category(category)
    
    if not c_files:
        print(f"No C files found in category {category}")
        return

    for c_file in c_files:
        if i >= max:
            print(f"Reached maximum limit of {max} files for category {category}. Stopping.")
            break
        i += 1
        process_c_file(c_file)

def main():
    """主函数"""
    print("Starting Juliet Test Suite Analysis...")

    # 遍历所有漏洞类型
    # for vuln in VULNS:
    #     print(f"Processing vulnerability category: {vuln}")
    #     process_category(vuln)
    process_category(VULNS[0])

    print("Juliet Test Suite Analysis completed.")
    
main()