# MIAYC Static Analysis

本目录为MIAYC静态分析的相关代码。以下是目录结构和主要内容的概述：

```bash
├── CMakeLists.txt
├── README.md
├── example.toml
├── include
│   ├── AnalysisManger.h
│   ├── Analyzer.h
│   ├── BindMap.h
│   ├── CheckResult.h
│   ├── Checker.h
│   ├── ErrorInstance.h
│   ├── ExprEngine.h
│   ├── InstructionState.h
│   ├── InstructionStateManager.h
│   ├── LibFunc.h
│   ├── MemRegionManager.h
│   ├── MemoryRegion.h
│   ├── ProgramState.h
│   ├── Solver.h
│   ├── SymExpr.h
│   ├── SymExprManager.h
│   ├── SymbolCache.h
│   ├── TransferVisitor.h
│   ├── WorkItem.h
│   ├── WorkItemState.h
│   └── WorkList.h
├── irtest
│   ├── DoubleFree.c
│   ├── HeapOverFlow.c
│   ├── MemoryLeak.c
│   ├── UseAfterFree.c
│   └── compile.sh
├── main.cpp
├── scripts
│   ├── compile_with_asan.py
│   ├── count_error.py
│   └── llm_filter.py
├── src
│   ├── Analyzer.cpp
│   ├── Checker.cpp
│   ├── ExprEngine.cpp
│   ├── LibFunc.cpp
│   ├── MemoryRegion.cpp
│   ├── ProgramState.cpp
│   ├── Solver.cpp
│   ├── SymExpr.cpp
│   ├── SymExprManager.cpp
│   ├── SymbolCache.cpp
│   ├── TransferVisitor.cpp
│   ├── config.cpp
│   └── utils.cpp
├── test
│   ├── CGener
│   │   ├── CGener.py
│   │   ├── CGener2.py
│   │   ├── cover_plot.py
│   │   ├── draw_graph.py
│   │   ├── function_opt_plot.py
│   │   ├── run_bb_cover_test.py
│   │   └── run_test.py
│   ├── CPU_2006
│   │   └── build.sh
│   ├── OS_project
│   │   └── project2210132-2373
│   │       └── README.md
│   ├── OpenSource
│   ├── juliet-test
│   │   ├── README.md
│   │   ├── analysis_cpp_check_report.py
│   │   ├── analysis_csa_report.py
│   │   ├── analysis_miayc_report.py
│   │   ├── changes
│   │   │   ├── CMakeLists.txt
│   │   │   └── juliet.py
│   │   ├── juliet-test-suite-c
│   │   └── run_test.py
│   └── llvm_ir
│       ├── plot.py
│       └── run.py
├── tools
│   └── countBB.cpp
└── utils
    ├── Def.h
    ├── Log.h
    ├── config.h
    └── utils.h
```

具体详细的代码说明和测试介绍请参考文档[MIAYC-static测试文档](../doc/MIAYC-static测试文档.md)与[MIAYC-static开发文档](../doc/MIAYC-static开发文档.md)。
决赛部分请见[MIAYC-static决赛文档](../doc/MIAYC-static决赛开发文档.md)与[MIAYC-static决赛代码](../doc/MIAYC-static决赛测试文档.md)。