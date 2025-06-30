# 介绍
本文件夹包含了MIAYC开发过程中参考的文献：
* 静态分析领域
    * **符号执行技术**
    Cadar, C., & Sen, K. (2013). [Symbolic Execution for Software Testing: Three Decades Later](./static/SymbolicExecutionforSoftwareTesting.pdf). CACM.

    * **内存模型设计**
    Jung, R., et al. (2018). [Stacked Borrows: An Aliasing Model for Rust](./static/StackedBorrowsAnAliasingModelforRust.pdf). POPL.

* 动态检测领域
    * **ASan优化方案**
    Gregory J. Duck, et al(2014). [Low-Fat Pointers: Compact Encoding and Efficient Management for Memory Safety](./dynamic/Low-FatPointersCompactEncodingandEfficientManagementforMemorySafety.pdf). ASPLOS.

    * **低开销插桩**
    Song, D., et al. (2021). [ProRace: Practical Data Race Detection for Production Use](./dynamic/ProRacePracticalDataRaceDetectionforProductionUse.pdf). SIGCOMM.

* 系统级监控
    * **内存泄漏预测**
    Bhattacharyya, A., et al. (2020). [FLASH: Efficient Dynamic Heap Leak Detection](./system/FLASHEfficientDynamicHeapLeakDetection.pdf). PLDI.
    引用点： 第6.3节内存采样器模块设计的学术依据。