# MIRYC Dynamic Analyzer开发文档

## 总体介绍

MIAYC Dynamic Analyzer是MIAYC项目的静态分析部分，改动了llvm-asan项目的部分代码来适配MIAYC-Static-Analyzer，为整个项目提供了以下功能：

1. **充当项目的后端**：接受从Static Analyzer传来的有特殊标记的llvm-IR，依照不同的标记插桩不同的检测代码，在运行时检测堆内存。
2. **提供概率检测**：在内存操作时有概率地执行检测代码。
3. **提供前n次检测**：该内存操作只会在前n次时运行检测代码，确定安全后不再检测。
4. **与静态良好集成**：解析静态分析数据， 包括指令的安全类型以及概率检测和前n次检测的密度
5. **提供完整的日志和报告功能**：生成详细的分析日志和栈回溯，帮助用户理解代码中的问题。

项目的主要目标是利用静态分析的信息，为不同安全级别的内存指令插入不同的代码，执行不同程度的检测，实现在尽可能检测所有错误的同时保有最好的运行时性能。其整体架构如下图所示

![](../image/动态架构.png)

## 目录结构

### IR Preprocess Layer

这一层是与静态前端的接口，接收静态传来的带有特殊标记和信息的llvm-IR，AddressSanitizerPass检查Module是否具有sanitizer_address标记，遍历Module内部的每一个Function并对其调用instrumentFunction，这样会对整个插桩过程中用到的CallBacks函数，RuntimeCallInserter等做初始化，并且会统计总共的内存操作，当内存操作数量小于某阈值时启用inline instrumentation（UseCalls=false,此模式直接插入检测代码，性能好但是会导致ir臃肿），反之则启用Runtime CallBacks Instrumentation（UseCalls=true，此模式会调用动态库函数，性能差，但是代码精简）。

### Instrumentation Top Layer

这是插桩代码的顶层模块，会分析InsterestingMemoryOperands中传入的参数，对其启用不同的优化路径，我们目前不考虑Asan内部带有的ClOpt和ClOptStack优化，只考虑最常用的情况。在此处主要会解析两个重要的标记：

1. 当Operands.Metadata.Kind==Safe时，表明静态分析已经确定该指令安全，所以直接返回，跳过所有插桩。
2. 当Operands.MaybeMask==true时，表明该内存操作是向量化内存加载/存储，此时调用为向量化内存访问提供细颗粒度检测的instrumentMaskedLoadOrStore，反之调用doInstrumentAddress



- `doInstrumentAddress`

通过Operands.kind和是否是非常见大小类型，选择不同的底层插桩函数：

1. 对于常见大小的内存操作，根据kind信息选择：
   1. `Kind == Prob` -> `InstrumentAddressProb`（有1/n概率检测）
   2. `Kind==Time` -> `InstrumentAddressTime`（检测前n次）
   3. `Kind==Danger` -> `InstrumentAddress`（每次都检测）
2. 对于非常见大小的内存操作，我们需要对其分块多次调用插桩函数，对此我们对每种kind实现了相应的`instrumentUnusualSizeOrAlignment##Kind`函数，该函数底层仍然调用对应的`InstrumentAddress##Kind`函数



- `instrumentMaskedLoadOrStore`



### Inline Instrument Layer

## 核心改动部分

本项目基于llvm-asan,下面是我们改动的部分，以及思路简述：

### `AddressSanitizerCommon.h`

位于llvm-project/llvm/include/llvm/Transforms/Instrumentation/AddressSanitizer.h，改动了llvm原有的参数数据结构`InterestingMemoryOperand`，添加了解析静态传入参数的功能，结构体`MetadataInfo`用来存储指令种类以及如果类型是`DubiousProbN`或者`DubiousForFirstNTime`则会存储检测频率信息`N`。

```c++
// 新增 Metadata 信息结构
struct MetadataInfo {
  enum KindEnum { // 修改枚举名称为KindEnum以避免冲突
    Safe = 0,
    DubiousProbN = 1,
    DubiousForFirstNTime = 2,
    Dangerous = 3
  };

  KindEnum Kind = Safe; // 使用小写kind作为成员变量
  uint32_t N = 0;       // 用于PROB和TIME的参数
};

// 添加元数据解析函数
static MetadataInfo parseMetadata(Instruction *I) {
  MetadataInfo MI;
  if (!I)
    return MI;

  // 首先检查安全类型元数据
  if (MDNode *SafeTypeMD = I->getMetadata("miao.memAccess.safeType")) {
    if (SafeTypeMD->getNumOperands() >= 1) {
      if (auto *C =
              mdconst::dyn_extract<ConstantInt>(SafeTypeMD->getOperand(0))) {
        int TypeValue = C->getSExtValue();
        MI.Kind =
            static_cast<MetadataInfo::KindEnum>(TypeValue); // 使用KindEnum

        // 根据类型获取额外的参数
        if (MI.Kind == MetadataInfo::DubiousProbN) {
          if (MDNode *ProbMD =
                  I->getMetadata("miao.memAccess.checkProbability")) {
            if (ProbMD->getNumOperands() >= 1) {
              if (auto *ProbC = mdconst::dyn_extract<ConstantInt>(
                      ProbMD->getOperand(0))) {
                MI.N = ProbC->getZExtValue();
              }
            }
          }
        } else if (MI.Kind == MetadataInfo::DubiousForFirstNTime) {
          if (MDNode *TimesMD = I->getMetadata("miao.memAccess.checkTimes")) {
            if (TimesMD->getNumOperands() >= 1) {
              if (auto *TimesC = mdconst::dyn_extract<ConstantInt>(
                      TimesMD->getOperand(0))) {
                MI.N = TimesC->getZExtValue();
              }
            }
          }
        }
      }
    }
  }
  return MI;
}

class InterestingMemoryOperand {
public:
  Use *PtrUse;
  bool IsWrite;
  Type *OpType;
  TypeSize TypeStoreSize = TypeSize::getFixed(0);
  MaybeAlign Alignment;
  // The mask Value, if we're looking at a masked load/store.
  Value *MaybeMask;
  // The EVL Value, if we're looking at a vp intrinsic.
  Value *MaybeEVL;
  // The Stride Value, if we're looking at a strided load/store.
  Value *MaybeStride;
  // 添加metadata结构体
  MetadataInfo Metadata;

  InterestingMemoryOperand(Instruction *I, unsigned OperandNo, bool IsWrite,
                           class Type *OpType, MaybeAlign Alignment,
                           Value *MaybeMask = nullptr,
                           Value *MaybeEVL = nullptr,
                           Value *MaybeStride = nullptr)
      : IsWrite(IsWrite), OpType(OpType), Alignment(Alignment),
        MaybeMask(MaybeMask), MaybeEVL(MaybeEVL), MaybeStride(MaybeStride),
        Metadata(parseMetadata(I)) {
    const DataLayout &DL = I->getDataLayout();
    TypeStoreSize = DL.getTypeStoreSizeInBits(OpType);
    PtrUse = &I->getOperandUse(OperandNo);
  }

  Instruction *getInsn() { return cast<Instruction>(PtrUse->getUser()); }

  Value *getPtr() { return PtrUse->get(); }
};

```

### `AddressSanitizer.cpp`

- `instrumentFunction`

删除原有的`Attribute::SanitizeAddress`属性检测，因为经过静态检测的ir文件默认开启。



- `instrumentMop`

如果指令kind为safe，则直接返回（不检测），减少后续函数调用产生的开销。

```
 // 无 metadata 的指令直接跳过插桩（kind默认值为safe）
  if (O.Metadata.Kind == MetadataInfo::Safe) {
    return;
  }

```



- `doInstruementAddress`

添加kind判断选择不同插桩函数的逻辑。

```c++
static void doInstrumentAddress(AddressSanitizer *Pass, Instruction *I,
                                Instruction *InsertBefore, Value *Addr,
                                MaybeAlign Alignment, unsigned Granularity,
                                TypeSize TypeStoreSize, bool IsWrite,
                                MetadataInfo M, Value *SizeArgument,
                                bool UseCalls, uint32_t Exp,
                                RuntimeCallInserter &RTCI) {
  dbgs() << "The flag of this instruction is: " << M.Kind << "\n";
  // 使用函数指针
  auto InstrumentStandard = [&]() {
    Pass->instrumentAddress(I, InsertBefore, Addr, Alignment, TypeStoreSize,
                            IsWrite, nullptr, UseCalls, Exp, RTCI);
  };

  auto instrumentProb = [&]() {
    Pass->instrumentAddressProb(I, InsertBefore, Addr, Alignment, TypeStoreSize,
                                IsWrite, nullptr, UseCalls, Exp, RTCI, M.N);
  };

  auto instrumentTime = [&]() {
    Pass->instrumentAddressTime(I, InsertBefore, Addr, Alignment, TypeStoreSize,
                                IsWrite, nullptr, UseCalls, Exp, RTCI, M.N);
  };

  // 使用std::function统一类型
  std::function<void()> instrumentFunc;

  // 根据元数据类型选择插桩函数
  switch (M.Kind) {
  case MetadataInfo::DubiousProbN:
    instrumentFunc = instrumentProb;
    break;
  case MetadataInfo::DubiousForFirstNTime:
    instrumentFunc = instrumentTime;
    break;
  default: // NONE 和 DANGER
    instrumentFunc = InstrumentStandard;
    break;
  }

  // 如果不是可变大小类型
  if (!TypeStoreSize.isScalable()) {
    const auto FixedSize = TypeStoreSize.getFixedValue();
    switch (FixedSize) {
    case 8:
    case 16:
    case 32:
    case 64:
    case 128:
      if (!Alignment || *Alignment >= Granularity ||
          *Alignment >= FixedSize / 8) {
        instrumentFunc(); // 执行选定的插桩函数
        return;
      }
    }
  }

  // 处理非常规大小或对齐的情况
  switch (M.Kind) {
  case MetadataInfo::DubiousProbN:
    Pass->instrumentUnusualSizeOrAlignment(I, InsertBefore, Addr, TypeStoreSize,
                                           IsWrite, nullptr, UseCalls, Exp,
                                           RTCI);
    break;
  case MetadataInfo::DubiousForFirstNTime:
    Pass->instrumentUnusualSizeOrAlignment(I, InsertBefore, Addr, TypeStoreSize,
                                           IsWrite, nullptr, UseCalls, Exp,
                                           RTCI);
    break;
  default:
    Pass->instrumentUnusualSizeOrAlignment(I, InsertBefore, Addr, TypeStoreSize,
                                           IsWrite, nullptr, UseCalls, Exp,
                                           RTCI);
    break;
  }
}

```



- `InstrumentAddressProb`

添加有概率检测的插桩

```c++
void AddressSanitizer::instrumentAddressProb(
    Instruction *OrigIns, Instruction *InsertBefore, Value *Addr,
    MaybeAlign Alignment, uint32_t TypeStoreSize, bool IsWrite,
    Value *SizeArgument, bool UseCalls, uint32_t Exp, RuntimeCallInserter &RTCI,
    uint32_t SampleRate) {
  dbgs() << " Probability: " << SampleRate << "\n";
  // AMD platforms
  if (TargetTriple.isAMDGPU()) {
    InsertBefore = instrumentAMDGPUAddress(
        OrigIns, InsertBefore, Addr, TypeStoreSize, IsWrite, SizeArgument);
    if (!InsertBefore)
      return;
  }

  InstrumentationIRBuilder IRB(InsertBefore);
  size_t AccessSizeIndex = TypeStoreSizeToSizeIndex(TypeStoreSize);

  if (UseCalls && ClOptimizeCallbacks) {
    const ASanAccessInfo AccessInfo(IsWrite, CompileKernel, AccessSizeIndex);
    IRB.CreateIntrinsic(Intrinsic::asan_check_memaccess, {},
                        {IRB.CreatePointerCast(Addr, PtrTy),
                         ConstantInt::get(Int32Ty, AccessInfo.Packed)});
    return;
  }

  Value *AddrLong = IRB.CreatePointerCast(Addr, IntptrTy);
  if (UseCalls) {
    if (Exp == 0)
      // 进入概率检测运行时函数插桩
      AddressSanitizer::instrumentProbabilisticCheck(
          OrigIns, Addr, TypeStoreSize, IsWrite, SampleRate, RTCI);
    else
      RTCI.createRuntimeCall(
          IRB, AsanMemoryAccessCallback[IsWrite][1][AccessSizeIndex],
          {AddrLong, ConstantInt::get(IRB.getInt32Ty(), Exp)});
    return;
  }
  dbgs() << "Jumping over callbacks, instrumenting%\n";
  // 概率检测逻辑 (仅在内联检测模式下生效)
  Type *ShadowTy =
      IntegerType::get(*C, std::max(8U, TypeStoreSize >> Mapping.Scale));
  Type *ShadowPtrTy = PointerType::get(*C, 0);
  Value *ShadowPtr = memToShadow(AddrLong, IRB);
  const uint64_t ShadowAlign =
      std::max<uint64_t>(Alignment.valueOrOne().value() >> Mapping.Scale, 1);
  Value *ShadowValue = IRB.CreateAlignedLoad(
      ShadowTy, IRB.CreateIntToPtr(ShadowPtr, ShadowPtrTy), Align(ShadowAlign));

  Value *Cmp = IRB.CreateIsNotNull(ShadowValue);
  size_t Granularity = 1ULL << Mapping.Scale;
  Instruction *CrashTerm = nullptr;
  // 仅在内联检测模式、小对象访问、非强制慢路径且采样率>1时生效
  if (!UseCalls && !ClAlwaysSlowPath && SampleRate > 1 &&
      (TypeStoreSize < 8 * Granularity)) {
    dbgs() << "Prob worked!\n";
    Type *Int64Ty = IRB.getInt64Ty();
    // 地址伪随机哈希：Addr * Magic
    Value *Addr64 = IRB.CreateZExt(AddrLong, Int64Ty);
    Value *Magic =
        ConstantInt::get(Int64Ty, 11400714819323198485ULL); // 64位黄金分割质数
    Value *Hash = IRB.CreateMul(Addr64, Magic);
    // 计算：Hash % SampleRate
    Value *SampleRateVal = ConstantInt::get(Int64Ty, SampleRate);
    Value *Random = IRB.CreateURem(Hash, SampleRateVal);
    // 仅当余数为0时触发检测 (1/SampleRate概率)
    Value *Trigger = IRB.CreateICmpEQ(Random, ConstantInt::get(Int64Ty, 0));
    // 合并原检测条件与概率触发条件
    Cmp = IRB.CreateAnd(Cmp, Trigger);
  }

  bool GenSlowPath = (ClAlwaysSlowPath || (TypeStoreSize < 8 * Granularity));
  if (TargetTriple.isAMDGCN()) {
    if (GenSlowPath) {
      auto *Cmp2 = createSlowPathCmp(IRB, AddrLong, ShadowValue, TypeStoreSize);
      Cmp = IRB.CreateAnd(Cmp, Cmp2);
    }
    CrashTerm = genAMDGPUReportBlock(IRB, Cmp, Recover);
  } else if (GenSlowPath) {
    // We use branch weights for the slow path check, to indicate that the slow
    // path is rarely taken. This seems to be the case for SPEC benchmarks.
    Instruction *CheckTerm = SplitBlockAndInsertIfThen(
        Cmp, InsertBefore, false, MDBuilder(*C).createUnlikelyBranchWeights());
    assert(cast<BranchInst>(CheckTerm)->isUnconditional());
    BasicBlock *NextBB = CheckTerm->getSuccessor(0);
    IRB.SetInsertPoint(CheckTerm);
    Value *Cmp2 = createSlowPathCmp(IRB, AddrLong, ShadowValue, TypeStoreSize);
    if (Recover) {
      CrashTerm = SplitBlockAndInsertIfThen(Cmp2, CheckTerm, false);
    } else {
      BasicBlock *CrashBlock =
          BasicBlock::Create(*C, "", NextBB->getParent(), NextBB);
      CrashTerm = new UnreachableInst(*C, CrashBlock);
      BranchInst *NewTerm = BranchInst::Create(CrashBlock, NextBB, Cmp2);
      ReplaceInstWithInst(CheckTerm, NewTerm);
    }
  } else {
    CrashTerm = SplitBlockAndInsertIfThen(Cmp, InsertBefore, !Recover);
  }

  Instruction *Crash = generateCrashCode(
      CrashTerm, AddrLong, IsWrite, AccessSizeIndex, SizeArgument, Exp, RTCI);
  if (OrigIns->getDebugLoc())
    Crash->setDebugLoc(OrigIns->getDebugLoc());
}



```



- `InstrumentAddressTime`

添加有前n次检测逻辑的插桩

```c++
void AddressSanitizer::instrumentAddressTime(
  ...前半部分代码与instrumentAddressProb一致
  if (UseCalls) {
    if (Exp == 0)
      // 进入前n次检测运行时函数插桩
      AddressSanitizer::instrumentNTimesCheck(
          OrigIns, Addr, TypeStoreSize, IsWrite, SampleRate, RTCI);
    else
      RTCI.createRuntimeCall(
          IRB, AsanMemoryAccessCallback[IsWrite][1][AccessSizeIndex],
          {AddrLong, ConstantInt::get(IRB.getInt32Ty(), Exp)});
    return;
  }
  ...........
  // === 新增时间限制检测 ===
  // 仅在内联检测模式（!UseCalls）时生效
  if (!UseCalls && !ClAlwaysSlowPath && Time > 0 &&
      (TypeStoreSize < 8 * Granularity)) {
    // 获取当前模块
    dbgs() << "Time worked!\n";
    Module *M = IRB.GetInsertBlock()->getModule();

    // 定义或获取全局计数器
    GlobalVariable *Counter = M->getGlobalVariable("__asan_global_counter");
    if (!Counter) {
      Counter = new GlobalVariable(
          *M, IRB.getInt32Ty(), false, GlobalValue::LinkOnceODRLinkage,
          ConstantInt::get(IRB.getInt32Ty(), 0), "__asan_global_counter");
      Counter->setInitializer(ConstantInt::get(IRB.getInt32Ty(), 0));
    }

    // 原子递增全局计数器
    Value *OldVal = IRB.CreateAtomicRMW(
        AtomicRMWInst::Add, Counter, ConstantInt::get(IRB.getInt32Ty(), 1),
        MaybeAlign(), AtomicOrdering::SequentiallyConsistent);

    // 计算新值 = 旧值 + 1
    Value *NewVal =
        IRB.CreateAdd(OldVal, ConstantInt::get(IRB.getInt32Ty(), 1));

    // 检查是否在时间限制内
    Value *WithinTime =
        IRB.CreateICmpULT(NewVal, ConstantInt::get(IRB.getInt32Ty(), Time));

    // 合并条件：原检测条件 + 时间限制
    Cmp = IRB.CreateAnd(Cmp, WithinTime);
  }
   // 慢路径条件生成
  bool GenSlowPath = (ClAlwaysSlowPath || (TypeStoreSize < 8 * Granularity));
  ...后续代码与instrumentAddressProb一致
}
```



- `instrumentProbabilisticCheck`

概率检测的运行时检测插桩

```c++
void AddressSanitizer::instrumentProbabilisticCheck(Instruction *I, Value *Addr,
                                                    uint32_t TypeStoreSize,
                                                    bool IsWrite,
                                                    int Probability,
                                                    RuntimeCallInserter &RTCI) {
  // LLVM_DEBUG({
  dbgs() << "[miaoSan instrument] Adding probabilistic check ("
         << (IsWrite ? "store" : "load") << ") at: ";
  I->print(dbgs());
  dbgs() << " Probability: " << Probability << "%\n";
  // });
  IRBuilder<> IRB(I);
  Value *Size = ConstantInt::get(IntptrTy, TypeStoreSize / 8);
  Value *IsWriteVal = IRB.getInt1(IsWrite);
  Value *ProbVal = ConstantInt::get(IRB.getInt32Ty(), Probability);

  // Get random value
  Module *M = I->getModule();
  FunctionCallee RandomFn =
      M->getOrInsertFunction("__miao_random",
                             IRB.getFloatTy() // Returns float in [0,1) range
      );

  Value *Rand = IRB.CreateCall(RandomFn);

  // Compare against threshold
  Value *Threshold = ConstantFP::get(Rand->getType(), Probability / 100.0);
  Value *ShouldCheck = IRB.CreateFCmpOLT(Rand, Threshold);

  // Split basic block
  BasicBlock *OrigBB = I->getParent();
  BasicBlock *CheckBB = OrigBB->splitBasicBlock(I, "prob.check");
  BasicBlock *MergeBB = CheckBB->splitBasicBlock(I, "merge");

  // Create conditional branch
  OrigBB->getTerminator()->eraseFromParent();
  IRB.SetInsertPoint(OrigBB);
  IRB.CreateCondBr(ShouldCheck, CheckBB, MergeBB);

  // Insert actual check in CheckBB
  IRB.SetInsertPoint(&CheckBB->front());
  FunctionCallee CheckFn =
      M->getOrInsertFunction("__asan_prob_check", IRB.getVoidTy(), IntptrTy,
                             IntptrTy, IRB.getInt1Ty(), IRB.getInt32Ty());
  RTCI.createRuntimeCall(IRB, CheckFn, {Addr, Size, IsWriteVal, ProbVal});
  IRB.CreateBr(MergeBB);
}

```

