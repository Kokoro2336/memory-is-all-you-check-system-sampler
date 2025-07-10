# MIAYC System Sampler测试文档

本文档记录了MIAYC System Sampler部分的功能测试。

## 1. 测试环境

| 环境指标    | 环境参数                         |
| ----------- | -------------------------------- |
| Linux发行版 | Rocky Linux 9.5                  |
| Linux内核   | 5.14.0-503.40.1.el9_5.x86_64     |
| CPU         | Intel Xeon W-2123 (8) @ 3.900GHz |
| 核心数      | 8                                |
| 内存        | 64GB                             |
| LLVM版本    | 21.0.0                           |

## 2. 测试内容
### 数据采集
编写了两个简单的测试程序`test1`和`test2`，结构如下：

```cpp
#include "include/sampler.hpp"

int main() {
    // Set the current process as the target process for sampling
    if (set_target_process() != 0) {
        std::cerr << "Failed to set the target process." << std::endl;
        return 1;
    }

    // Start the sampling process
    std::cout << "Target process set successfully. Starting running test1..." << std::endl;

    // testing
    void* m1 = malloc(100);
    void* m2 = malloc(200);
    void* m3 = malloc(300);

    free(m1);
    free(m2);
    free(m3);

    std::cout << "test completed." << std::endl;

    return 0;
}
```

引入`sampler.hpp`，在程序开头首先调用`set_target_process`设置为目标程序，紧接着几个简单的`malloc`和`free`。

首先启动`sampler.py`，此时运行`test`即可开始采样。采样结果如下：
```txt
PID: 112954, Process Name:b'test1', Timestamp: 79843078685195, Type: MALLOC, Size: 4096, Address: 36187824
PID: 112954, Process Name:b'test1', Timestamp: 79843078728096, Type: MALLOC, Size: 100, Address: 36191936
PID: 112954, Process Name:b'test1', Timestamp: 79843078739580, Type: MALLOC, Size: 200, Address: 36192048
PID: 112954, Process Name:b'test1', Timestamp: 79843078750547, Type: MALLOC, Size: 300, Address: 36192256
PID: 112954, Process Name:b'test1', Timestamp: 79843078768310, Type: FREE, Size: 0, Address: 36191936
PID: 112954, Process Name:b'test1', Timestamp: 79843078775707, Type: FREE, Size: 0, Address: 36192048
PID: 112954, Process Name:b'test1', Timestamp: 79843078782832, Type: FREE, Size: 0, Address: 36192256
PID: 112995, Process Name:b'test2', Timestamp: 79848620690698, Type: MALLOC, Size: 4096, Address: 31739568
PID: 112995, Process Name:b'test2', Timestamp: 79848620731189, Type: MALLOC, Size: 400, Address: 31743680
PID: 112995, Process Name:b'test2', Timestamp: 79848620747448, Type: MALLOC, Size: 500, Address: 31744096
PID: 112995, Process Name:b'test2', Timestamp: 79848620758609, Type: MALLOC, Size: 600, Address: 31744608
PID: 112995, Process Name:b'test2', Timestamp: 79848620771834, Type: FREE, Size: 0, Address: 31743680
PID: 112995, Process Name:b'test2', Timestamp: 79848620779383, Type: FREE, Size: 0, Address: 31744096
PID: 112995, Process Name:b'test2', Timestamp: 79848620786518, Type: FREE, Size: 0, Address: 31744608
```

### 内存分析