# MIAYC Static Analysis

本目录为MIAYC静态分析的相关代码。以下是目录结构和主要内容的概述：

```bash
.
├── CMakeLists.txt # CMake构建配置文件
├── include # 项目头文件目录
│   ├── Analyzer.h
│   ├── BindMap.h
│   ├── Checker.h
│   ├── CheckResult.h
│   ├── InstructionState.h
│   ├── InstructionStateManager.h
│   ├── LibFunc.h
│   ├── MemoryRegionFactory.h
│   ├── MemoryRegion.h
│   ├── ProgramState.h
│   ├── Solver.h
│   ├── SymbolCache.h
│   ├── SymExprFactory.h
│   ├── SymExpr.h
│   ├── TransferVisitor.h
│   ├── WorkItem.h
│   └── WorkList.h
├── irtest # 测试用C代码目录
│   ├── compile.sh
│   ├── DoubleFree.c
│   ├── HeapOverFlow.c
│   ├── MemoryLeak.c
│   ├── report
│   ├── test.c
│   └── UseAfterFree.c
├── main.cpp # 主程序入口文件
├── README.md
├── example.toml # 示例配置文件
├── src  # 源代码目录
│   ├── Analyzer.cpp
│   ├── Checker.cpp
│   ├── config.cpp
│   ├── LibFunc.cpp
│   ├── MemoryRegion.cpp
│   ├── ProgramState.cpp
│   ├── Solver.cpp
│   ├── SymbolCache.cpp
│   ├── SymExpr.cpp
│   ├── SymExprFactory.cpp
│   ├── TransferVisitor.cpp
│   ├── utils.cpp
│   └── WorkList.cpp
├── test  # 测试目录
│   ├── CGener
│   └── juliet-test
└── utils  # 工具目录
    ├── config.h
    ├── Def.h
    ├── Log.h
    └── utils.h
```

具体详细的代码说明和测试介绍请参考文档[MIAYC-static测试文档](../doc/MIAYC-static测试文档.md)与[MIAYC-static开发文档](../doc/MIAYC-static开发文档.md)。