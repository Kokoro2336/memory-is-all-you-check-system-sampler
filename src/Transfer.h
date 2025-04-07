#ifndef TRANSFER_H
#define TRANSFER_H

#include "AnalysisTypes.h"
#include "llvm/IR/Instructions.h"
#include <memory>

// 为各类指令声明处理函数
void handleAlloca(AllocaInst *allocInst, State &state);
void handleStore(StoreInst *storeInst, State &state);
void handleLoad(LoadInst *loadInst, State &state);
void handleCall(CallInst *callInst, State &state);
void handleMalloc(CallInst *mallocInst, State &state);
void handleFree(CallInst *freeInst, State &state);
void handleGEP(GetElementPtrInst *GEP, State &state);
void handleBinary(BinaryOperator *binOp, State &state);
void handleOtherTwoInstructions(Instruction *I, State &state);

// transfer 函数负责对单个指令产生新的状态
// 采用原地更新算法避免不必要的拷贝
void transfer(Instruction &I, std::shared_ptr<State> input);

#endif // TRANSFER_H