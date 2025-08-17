# 动态

## 使用方法

基于llvm项目，改动文件

```shell
llvm-project/llvm/include/llvm/Transforms/Instrumentation/AddressSanitizerCommon.h
llvm-project/llvm/lib/Transforms/Instrumentation/AddressSanitizer.cpp
llvm-project/compiler-rt/lib/asan/asan_rtl.cpp
llvm-project/compiler-rt/lib/asan/asan_interface_internal.h
CmakeLists.txt
```
添加文件

```shell
llvm-project/llvm/lib/Transforms/Instrumentation/LoopInstCategory.cpp
llvm-project/llvm/lib/Transforms/Instrumentation/Slice.cpp
llvm-project/llvm/lib/Transforms/Instrumentation/Util.cpp
```

将原有文件替换后重新编译llvm-project

```shell
mkdir llvm-build
cd llvm-build
cmake ../llvm-project/llvm -G Ninja -DCMAKE_BUILD_TYPE=Release -DLLVM_ENABLE_ASSERTIONS=ON -DLLVM_ENABLE_PROJECTS="clang" -DLLVM_ENABLE_RUNTIMES="compiler-rt"
ninja
```

启用

```shell
clang -fsanitize=address -mllvm -debug-only=miao HeapoverflowOut.ll
```

