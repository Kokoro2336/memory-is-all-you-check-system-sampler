# 简化版 Juliet 测试运行脚本使用说明

## 概述
简化后的 `run_test.py` 脚本专注于核心功能：
1. **代码注入** - 向测试用例注入监控代码
2. **编译测试用例** - 编译指定CWE的所有测试用例
3. **运行测试用例** - 执行编译后的测试程序

## 命令行选项

### 必需参数
- `cwe` - CWE编号 (例如: 121)

### 可选参数
- `-c, --clean` - 清理指定CWE的所有生成文件并退出
- `-j JOBS, --jobs JOBS` - 并行任务数 (默认: CPU核心数)
- `--inject-code` - 启用代码注入功能
- `--injection-script SCRIPT` - 指定注入脚本路径 (默认: changes/injected_code.py)
- `--compile-only` - 仅编译，不运行测试用例

## 使用示例

### 1. 基本编译和运行
```bash
python3 run_test.py 121
```

### 2. 启用代码注入
```bash
python3 run_test.py 121 --inject-code
```

### 3. 仅编译测试用例
```bash
python3 run_test.py 121 --inject-code --compile-only
```

### 4. 使用多线程编译
```bash
python3 run_test.py 121 --inject-code -j 8
```

### 5. 清理生成的文件
```bash
python3 run_test.py 121 --clean
```

## 工作流程

1. **代码注入阶段** (如果启用 `--inject-code`)
   - 在所有C文件的最后一个 `#include` 后插入 `#include "../include/sampler.hpp"`
   - 在 `main()` 函数开头插入 `INJECTED_CODE` 宏

2. **编译阶段**
   - 调用 `juliet.py` 编译指定CWE的所有测试用例
   - 生成可执行文件到 `juliet-test-suite-c/bin/CWE{number}/` 目录

3. **运行阶段** (如果未指定 `--compile-only`)
   - 自动查找所有编译生成的可执行文件
   - 逐个运行测试程序
   - 每个程序设置30秒超时防止死循环
   - 记录运行结果和日志

## 输出文件

所有日志文件保存在 `reports/CWE{number}/` 目录下：
- `code_injection.log` - 代码注入日志
- `compilation.log` - 编译日志  
- `run_{executable_name}.log` - 各个测试程序的运行日志

## 监控代码说明

当启用 `--inject-code` 时，注入的监控代码会：
- 向 `/tmp/juliet_fifo` 写入进程启动/结束信息
- 配合你的 `sampler.py` 脚本进行内存监控
- 为机器学习模型提供数据收集基础

## 注意事项

1. 确保 `juliet-test-suite-c` 子模块已正确初始化
2. 运行前确保有足够的磁盘空间
3. 如果使用代码注入，请确保监控程序正在运行
4. 编译可能需要较长时间，建议使用多线程 (`-j` 参数)

## 故障排除

### 子模块问题
```bash
git submodule update --init --recursive
```

### 权限问题  
```bash
chmod +x juliet-test-suite-c/juliet.py
chmod +x changes/injected_code.py
```

### 编译失败
检查 `reports/CWE{number}/compilation.log` 获取详细错误信息

# 代码注入功能使用说明

## 概述
`run_test.py` 脚本现在支持在编译前自动向 Juliet 测试用例的 C 文件中注入监控代码。这个功能通过 `--inject-code` 选项启用。

## 新增的命令行选项

### `--inject-code`
- **功能**: 启用代码注入功能
- **类型**: 布尔标志 (flag)
- **默认值**: False (禁用)
- **说明**: 在编译前向所有 C 文件注入监控代码

### `--injection-script`
- **功能**: 指定代码注入脚本的路径
- **类型**: 字符串
- **默认值**: `changes/injected_code.py`
- **说明**: 允许使用自定义的代码注入脚本

### `--recompile-all`
- **功能**: 指定该参数时，运行脚本将会全部重新编译测试程序；若不指定，则编译前首先检查是否已存在bin文件，若有则直接跳过，无则重新编译。
- **类型**: 字符串
- **默认值**: 无
- **说明**: 指定脚本重新编译所有测试

## 使用方法

### 基本用法
```bash
# 启用代码注入功能测试 CWE121
python3 run_test.py 121 --inject-code

# 使用自定义注入脚本
python3 run_test.py 121 --inject-code --injection-script path/to/my_injection.py

# 指定测试全部重新编译
python3 run_test.py 121 --inject-code --recompile-all
```

### 完整示例
```bash
# 启用代码注入，使用4个并行任务，分析特定错误类型
python3 run_test.py 121 \
    --inject-code \
    --jobs 4 \
    --miayc-errors HeapOverflow \
    --cppcheck-errors arrayIndexOutOfBounds \
    --csa-bug-types "Out-of-bound access"
```

### 组合使用
```bash
# 启用代码注入 + 重启模式
python3 run_test.py 121 --inject-code --restart

# 只进行代码注入和编译，跳过分析
python3 run_test.py 121 --inject-code --skip-miayc
```

## 注入的代码内容

### 1. Include 语句
在每个 C 文件的最后一个 `#include` 语句后面插入：
```c
/* INJECTED INCLUDES START */
#include "../include/sampler.hpp"
/* INJECTED INCLUDES END */
```

### 2. Main 函数代码
在每个 `main()` 函数的开头插入：
```c
/* INJECTED MAIN CODE START */
INJECTED_CODE
/* INJECTED MAIN CODE END */
```

## 工作流程

1. **Step 0: 代码注入** (如果启用 `--inject-code`)
   - 扫描指定 CWE 的所有 C 文件
   - 在每个文件中注入监控代码
   - 避免重复注入 (通过标记检测)

2. **Step 1-3: 编译和分析**
   - 继续正常的编译和分析流程
   - 注入的代码会参与编译

3. **Step 4: 分析报告**
   - 生成包含注入代码效果的分析报告

## 注意事项

### 1. 避免重复注入
- 脚本会检查 `/* INJECTED INCLUDES START */` 标记
- 如果已存在，会跳过该文件
- 多次运行不会重复注入

### 2. 编译依赖
- 注入的 `#include "../include/sampler.hpp"` 需要对应的头文件存在
- `INJECTED_CODE` 宏需要在编译时定义

### 3. 文件修改
- 注入会直接修改源文件
- 建议在测试前备份原始文件
- 可以使用 `--clean` 选项清理后重新开始

## 日志和调试

### 注入日志
代码注入过程会记录到：
```
reports/CWE<number>/code_injection.log
```

### 典型输出
```
[10:30:15 INFO] Executing command: python3 changes/injected_code.py juliet-test-suite-c 121
[10:30:15 INFO] Working directory: /path/to/juliet-test
[10:30:15 INFO] Log file: /path/to/reports/CWE121/code_injection.log
Starting code injection script...
Arguments received: ['changes/injected_code.py', 'juliet-test-suite-c', '121']
Base directory: juliet-test-suite-c
CWE number: 121
Found 150 C files for CWE121
Code injected into /path/to/CWE121_Stack_Based_Buffer_Overflow__CWE121_Stack_Based_Buffer_Overflow_01.c
...
Code injection completed for CWE121
[10:30:20 INFO] Code injection completed successfully.
```

## 故障排除

### 1. 注入脚本不存在
```
[ERROR] Injection script not found: changes/injected_code.py
[INFO] Skipping code injection...
```
**解决方案**: 确保注入脚本文件存在或使用 `--injection-script` 指定正确路径

### 2. 基础目录不存在
```
Error: Base directory juliet-test-suite-c not found
```
**解决方案**: 确保在正确的目录运行脚本，且 Juliet 测试套件已下载

### 3. 权限问题
```
Error processing /path/to/file.c: [Errno 13] Permission denied
```
**解决方案**: 确保对测试文件有写权限

## 自定义注入脚本

可以创建自定义的注入脚本，需要遵循以下接口：

```python
#!/usr/bin/env python3
import sys

def inject_code_to_c_files(base_dir, cwe_number):
    # 你的注入逻辑
    pass

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python3 my_injection.py <BASE_DIR> <CWE_NUMBER>")
        sys.exit(1)
    
    base_dir = sys.argv[1]
    cwe_number = int(sys.argv[2])
    
    inject_code_to_c_files(base_dir, cwe_number)
```