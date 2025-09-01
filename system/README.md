# MIAYC System Sampler

项目结构如下：
```shell
├── README.md
├── config.py
├── dataproc.py
├── model
│   └── best
│       └── 20250815_132536
│           ├── feature_importance_LightGBM_20250815_132536.png
│           ├── model_artifacts.pkl
│           ├── trained_model.pkl
│           └── training_log_LightGBM_20250815_132536.txt
├── model.py
├── sampler.bpf.c
├── sampler.py
├── sampler_for_training.py
├── test
│   ├── changes
│   │   ├── CMakeLists.txt
│   │   ├── README.md
│   │   ├── cpu2006.py
│   │   ├── injected_code.py
│   │   └── juliet.py
│   ├── include
│   │   ├── lsan_suppressions.txt
│   │   ├── sampler.c
│   │   ├── sampler.h
│   │   ├── sampler.o
│   │   └── sampler.so
│   ├── juliet-test-suite-c
│   └── run_test.py
└── trainntest.py

```

详细的说明请参考[MIAYC-sampler开发文档](../doc/MIAYC-sampler开发文档.md)