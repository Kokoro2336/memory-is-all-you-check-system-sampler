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
### 特征提取效果
数据处理器实际的特征效果：
```shell
--- Epoch: 422 ---
current_alloc_free_ratio: 1.0063291139240507
current_size_ratio: 58969.0
alloc_trend_in_window: -11.942857142857129 times/epoch
free_trend_in_window: -11.457142857142852 times/epoch
memory_trend_in_window: -4007.114285714289 bytes/epoch
object_trend_in_window: -0.48571428571428565 objects/epoch
alloc_volatility_in_window: 29.03446228191595 times
memory_volatility_in_window: 8981.1838755008 bytes
window_alloc_free_ratio: 1.019040365575019
window_size_ratio: 472585.0
positive_net_mem_epochs_ratio_in_window: 1.0
zero_alloc_epochs_ratio_in_window: 0.0
lifetime_free_ratio_in_window: 0.0
peak_to_avg_net_memory_ratio_in_window: 1.0761111757673223
peak_to_ave_allocs_ratio_in_window: 1.0896860986547086
peak_to_ave_lifetime_free_ratio_in_window: 0
leak_bytes: 1064 bytes
--- Epoch: 423 ---
current_alloc_free_ratio: 1.0326797385620916
current_size_ratio: 54861.0
alloc_trend_in_window: -17.628571428571423 times/epoch
free_trend_in_window: -17.02857142857142 times/epoch
memory_trend_in_window: -6270.885714285714 bytes/epoch
object_trend_in_window: -0.6000000000000002 objects/epoch
alloc_volatility_in_window: 36.08054261725502 times
memory_volatility_in_window: 12080.381884370305 bytes
window_alloc_free_ratio: 1.021986970684039
window_size_ratio: 442927.0
positive_net_mem_epochs_ratio_in_window: 1.0
zero_alloc_epochs_ratio_in_window: 0.0
lifetime_free_ratio_in_window: 0.0
peak_to_avg_net_memory_ratio_in_window: 1.1481666279093394
peak_to_ave_allocs_ratio_in_window: 1.1617529880478088
peak_to_ave_lifetime_free_ratio_in_window: 0
leak_bytes: 2167 bytes
```

### 训练效果评估
为了方便且准确地评估模型的预测精度，我们在模型训练时按照0.2的比例*分割出了测试集，并进行了训练后评估*。

在`system/trainntest.py`中，通过设置参数实现自动化批量训练分类模型：
```shell 
[system] $ sudo python3 trainntest.py --filter-best-params --auto-stop-trace
```

我们设置了如下参数组合：
```python 
# all combinations
PARAMS_COMBINATIONS = {
    # first layer: n factor
    16: {
        # second layer: milc hmmer ratio
        6: [6, 7, 8],  # third layer: window sizes
        7: [6, 7, 8],  # third layer: window sizes
        8: [6, 7, 8],  # third layer: window sizes
    }, 
    24: {
        6: [6, 7, 8],
        7: [6, 7, 8],  # third layer: window sizes
        8: [6, 7, 8],
    }, 
    32: {
        6: [6, 7, 8],
        7: [6, 7, 8],  # third layer: window sizes
        8: [6, 7, 8],
    }, 
}
```
它们涵盖了所有可能训练出优质模型的参数组合，共包含了三个参数：
- *`n_factor`*: 随机`free()`的N因子。我们通过替换目标中的`free()`函数来*人为制造*内存泄漏，获取足够多的泄漏数据。
- *`milc_hmmer_ratio`*: 我们使用了SPEC中如下testbench的内存数据作为训练集: 
  #three-line-table(
    columns: (1fr, 2fr),
    headers: ([*测试集*], [*程序功能*]),
    data: (
      [433.milc],[用于在MIMD上模拟四维SU(3)晶格规范理论],
      [456.hmmer],[使用HMMS基因识别方法进行基因序列搜索],
    ),
    caption: [SPEC测试用例],
  )
  由于两个程序的内存_分配模式和程序规模_差别较大，我们需要按照*一定比例*运行两个程序产生数据集，以保证*True和False标签的均衡*。
- *`window_size`*: 特征提取使用的*滑动窗口大小*，影响到最终特征的*时序性*。

#### 测试结果
我们根据`n_factor`分组，绘制出了模型的训练效果对比图：
![](../image/system/metrics_comparison.png)

从图中可以看出，三个不同的`n_factor`均表现出优良的训练效果，整体指标在*0.9*左右浮动。这说明我们的特征工程*可靠性极强*，能够*稳定*训练出高精度的模型。

其中`n_factor == 16`训练效果最佳，五个指标平均数值均在*0.9*以上。


同时，为了能够*直观展现*模型的分析效果，我们截取部分epoch绘制了模型预测行为的趋势图:
![](../image/system/prediction_actual_leak_comp_1.png),
![](../image/system/prediction_actual_leak_comp_2.png),
![](../image/system/prediction_actual_leak_comp_3.png),

在我们训练过的所有模型中，精度最佳的为：
| **Metrics** | **precision** | **recall** | **f1-score** | **support** |
| - | - | - | - | - |
| False | 0.9280 | 0.9495 | 0.9386 | 733.0000 
| True | 0.9411 | 0.9163 | 0.9285 | 645.0000  
| macro avg | 0.9345 | 0.9329 | 0.9336 | 1378.0000   
| weighted avg | 0.9341 | 0.9340 | 0.9339 | 1378.0000 
| **accuracy** |  |  |  | **0.9340** |

该模型参数组合为：
```shell 
MILC_HMMER_RATIO: 6
窗口大小: 7
随机释放N因子: 16
```

由表可知训练精度高达*0.9340*，几乎不会出现*漏判或者误判*。

### 实际部署效果
运行如下命令：
```shell
[system] $ sudo python3 sampler.py
[test] $ run_test.py <testname>
```
Sampler输出日志如下：
```shell
2025-08-16 13:52:42,758 - INFO - Found 447 alloc events for PID: 1332605, start extracting features...
2025-08-16 13:52:42,758 - INFO - AllocEvent构造完成，开始提取特征，PID: 1332605, AllocEvent数量: 447
2025-08-16 13:52:42,759 - INFO - 提取初级特征完成，PID: 1332605, Epoch数量：10，开始提取最终特征...
2025-08-16 13:52:42,760 - INFO - 提取最终特征完成，PID: 1332605, Epoch数量：10，插入到最终特征Queue中...
2025-08-16 13:52:42,760 - INFO - 从队列中获取到PID: 1332605的最终特征，开始执行模型分析...
2025-08-16 13:52:42,763 - INFO - Model prediction for PID 1332605: False
2025-08-16 13:52:42,843 - INFO - Found 772 alloc events for PID: 1332605, start extracting features...
2025-08-16 13:52:42,843 - INFO - AllocEvent构造完成，开始提取特征，PID: 1332605, AllocEvent数量: 772
2025-08-16 13:52:42,844 - INFO - 提取初级特征完成，PID: 1332605, Epoch数量：9，开始提取最终特征...
2025-08-16 13:52:42,844 - INFO - 提取最终特征完成，PID: 1332605, Epoch数量：9，插入到最终特征Queue中...
2025-08-16 13:52:42,845 - INFO - 从队列中获取到PID: 1332605的最终特征，开始执行模型分析...
2025-08-16 13:52:42,849 - INFO - 检测到内存泄漏，向进程 1332605 发送信号...
2025-08-16 13:52:42,849 - INFO - Model prediction for PID 1332605: True
2025-08-16 13:52:42,928 - INFO - Found 752 alloc events for PID: 1332605, start extracting features...
2025-08-16 13:52:42,928 - INFO - AllocEvent构造完成，开始提取特征，PID: 1332605, AllocEvent数量: 752
2025-08-16 13:52:42,929 - INFO - 提取初级特征完成，PID: 1332605, Epoch数量：10，开始提取最终特征...
2025-08-16 13:52:42,930 - INFO - 提取最终特征完成，PID: 1332605, Epoch数量：10，插入到最终特征Queue中...
2025-08-16 13:52:42,930 - INFO - 从队列中获取到PID: 1332605的最终特征，开始执行模型分析...
2025-08-16 13:52:42,934 - INFO - 检测到内存泄漏，向进程 1332605 发送信号...
2025-08-16 13:52:42,934 - INFO - Model prediction for PID 1332605: True
```
由日志可知，Sampler定时进行了取样，提取初级特征和最终特征并预测了内存泄漏，最后向用户组件发送了信号，实现了最后的部署功能。

