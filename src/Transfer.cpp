#include "Transfer.h"
#include <llvm/IR/InstrTypes.h>
#include <llvm/IR/Value.h>
#include <z3++.h>
#include <cstdint>
#include "AnalysisTypes.h"
#include "Checks.h"
#include "Log.h"
#include "SymbolManager.h"
#include "debug.h"
#include "llvm/IR/Constants.h"
#include "llvm/IR/DebugInfo.h"
#include "llvm/IR/DerivedTypes.h"
#include "llvm/IR/InstVisitor.h"
#include "llvm/IR/Instruction.h"
#include "llvm/IR/Instructions.h"
#include "utils.h"

namespace {}

void handleAlloca(AllocaInst* allocInst, State& state) {
    // Handle alloca instruction
    auto sizeExpr = state.symbolManager.GetAllocaInstSize(allocInst);
    PointsToEntry location{
        std::make_shared<MemoryLocation>(allocInst, sizeExpr, false),
        state.symbolManager.GetStaticNum(0)};
    state.allocatedLocations.insert(location.location);
    state.pointsToMap[allocInst].insert(location);
};

void handleStore(StoreInst* storeInst, State& state) {
    // Handle store instruction
    // *ptr = value
    Value* ptr = storeInst->getPointerOperand();
    Value* value = storeInst->getValueOperand();
    exprSet exprset = state.symbolManager.valueToZ3Expr(value);

    // 指针指向的地址
    auto& ptrObjects = state.pointsToMap[ptr];
    auto& valueObjects = state.pointsToMap[value];

    if (checkUsePtr(ptr, state, storeInst))
        return;

    for (auto& location : ptrObjects) {
        // 如果value的符号在符号记录器中记录了，传递给ptr对应的内存地址
        for (auto& offset : location.offset) {
            state.symbolManager.set({location.location->allocSite, offset},
                                    exprset);
            MemoryLocationKey key{location.location, offset};
            state.MemLocPointsTo[key] = valueObjects;
        }
    }
};

void handleLoad(LoadInst* loadInst, State& state) {
    // Handle load instruction
    // value = *ptr
    Value* ptr = loadInst->getPointerOperand();
    Value* destVal = loadInst;

    // 原指针可能指向的集合
    auto& ptrObjects = state.pointsToMap[ptr];
    PointsToSet mergedSet;  // 合并的内存位置集合

    if (checkUsePtr(ptr, state, loadInst))
        return;

    // 对于每个原指针指向的位点，如果他们也是指针，合并到mergedSet中
    for (auto& obj : ptrObjects) {
        for (auto& offset : obj.offset) {
            state.symbolManager.add(destVal,
                                    state.symbolManager.valueToZ3Expr(
                                        {obj.location->allocSite, offset}));
            MemoryLocationKey key{obj.location, offset};
            auto& valueObjects = state.MemLocPointsTo[key];
            mergedSet.insert(valueObjects.begin(), valueObjects.end());
        }
    }
    // 合并到destVal
    state.pointsToMap[destVal] = mergedSet;
}

void handleMalloc(CallInst* mallocInst, State& state) {
    // Handle malloc instruction
    auto sizeExpr =
        state.symbolManager.valueToZ3Expr(mallocInst->getArgOperand(0));

    PointsToEntry location{
        std::make_shared<MemoryLocation>(mallocInst, sizeExpr, true),
        state.symbolManager.GetStaticNum(0)};

    state.allocatedLocations.insert(location.location);
    state.pointsToMap[mallocInst].insert(location);
}

void handleFree(CallInst* freeInst, State& state) {
    // Handle free instruction
    auto ptr = freeInst->getArgOperand(0);
    auto& ptrObjects = state.pointsToMap[ptr];

    if (checkUnrecordedPtr(ptr, state)) {
        ERROR("Ptr Not Found in : " + getInstructionWithDebugInfo(freeInst));
    }
    for (auto& location : ptrObjects) {
        // 指针不能有偏移量 暂时删除，等待后续实现
        // 检查是否已经释放
        if (location.location->isFreed) {
            ERROR("Double free detected : " +
                  getInstructionWithDebugInfo(freeInst));
            return;
        }
        location.location->isFreed = true;
        state.freedLocations.insert(location.location);
    }
}

exprSet GetGEPOffsetExpr(GetElementPtrInst* GEP, State& state) {
    Type* baseType = GEP->getSourceElementType();
    exprSet currentOffsets;
    currentOffsets.insert(state.symbolManager.GetStaticNum(0));
    Type* currtentType = baseType;
    // 如果只有一个 index，通常是简单的指针算术
    if (GEP->getNumIndices() == 1) {
        // 获取该 index 并转换为符号表达式
        Value* index = GEP->getOperand(1);
        exprSet indexExpr = state.symbolManager.valueToZ3Expr(index);
        uint64_t typeSize = DL.getTypeAllocSize(baseType);
        z3::expr stepSize = state.symbolManager.GetStaticNum(typeSize);

        exprSet newOffsets;
        for (auto& expr : indexExpr) {
            newOffsets.insert((expr * stepSize).simplify());
        }
        currentOffsets = std::move(newOffsets);
    } else {
        for (unsigned i = 1; i < GEP->getNumIndices(); i++) {
            auto index = GEP->getOperand(i + 1);
            exprSet indexExpr = state.symbolManager.valueToZ3Expr(index);
            uint64_t typeSize = 0;
            if (auto* ST = dyn_cast<StructType>(currtentType)) {
                ConstantInt* indexCI = dyn_cast<ConstantInt>(index);
                ASSERT(indexCI, "Index is not a constant int");
                unsigned field = indexCI->getZExtValue();
                typeSize = DL.getStructLayout(ST)->getElementOffset(field);
            } else {
                Type* elemType =
                    GetElementPtrInst::getTypeAtIndex(currtentType, index);
                typeSize = DL.getTypeAllocSize(elemType);
            }
            z3::expr stepSize = state.symbolManager.GetStaticNum(typeSize);

            exprSet newOffsets;
            for (auto& expr : indexExpr) {
                for (auto& offset : currentOffsets) {
                    newOffsets.insert((expr * stepSize + offset).simplify());
                }
            }
            currentOffsets = std::move(newOffsets);
            currtentType =
                GetElementPtrInst::getTypeAtIndex(currtentType, index);
        }
    }
    return currentOffsets;
}

void handleGEP(GetElementPtrInst* GEP, State& state) {
    Value* basePtr = GEP->getPointerOperand();
    PointsToSet& baseEntries = state.pointsToMap[basePtr];
    PointsToSet gepEntries;
    exprSet offset = GetGEPOffsetExpr(GEP, state);
    for (auto& entry : baseEntries) {
        exprSet entryOffsets;
        // 获得所有可能的偏移量
        for (auto& entryOff : entry.offset) {
            for (auto& off : offset) {
                entryOffsets.insert((entryOff + off).simplify());
            }
        }

        gepEntries.insert({entry.location, entryOffsets});
    }
    state.pointsToMap[GEP] = gepEntries;
}

void handleBinary(BinaryOperator* binOp, State& state) {
    // 获取左右操作数的符号表达式集合
    exprSet leftSet = state.symbolManager.valueToZ3Expr(binOp->getOperand(0));
    exprSet rightSet = state.symbolManager.valueToZ3Expr(binOp->getOperand(1));
    exprSet resultExprSet;

    // 根据二元操作符生成对应的符号表达式
    switch (binOp->getOpcode()) {
        case Instruction::Add:
            resultExprSet = cartesian_product(
                leftSet, rightSet, [](const z3::expr& a, const z3::expr& b) {
                    return (a + b).simplify();
                });
            break;
        case Instruction::Sub:
            resultExprSet = cartesian_product(
                leftSet, rightSet, [](const z3::expr& a, const z3::expr& b) {
                    return (a - b).simplify();
                });
            break;
        case Instruction::Mul:
            resultExprSet = cartesian_product(
                leftSet, rightSet, [](const z3::expr& a, const z3::expr& b) {
                    return (a * b).simplify();
                });
            break;
        case Instruction::SDiv:
            resultExprSet = cartesian_product(
                leftSet, rightSet, [](const z3::expr& a, const z3::expr& b) {
                    return (a / b).simplify();
                });
            break;
        default:
            WARN("Unsupported binary operator: " +
                 std::string(binOp->getOpcodeName()));
            break;
    }
    // 将计算出来的结果更新到符号管理器中，传递到后续计算中
    state.symbolManager.set(binOp, resultExprSet);
}

void handleCall(CallInst* callInst, State& state) {
    // Handle call instruction
    Function* callee = callInst->getCalledFunction();
    if (callee == nullptr) {
        // 间接调用
        WARN("Indirect call detected : " +
             getInstructionWithDebugInfo(callInst));
        return;
    } else {  // 直接调用
        if (callee->getName() == "malloc") {
            handleMalloc(callInst, state);
        } else if (callee->getName() == "free") {
            handleFree(callInst, state);
        }
    }
}

void handleOtherTwoInstructions(Instruction* I, State& state) {
    // valueA = someIns(valueB)
    // 直接进行符号转移
    auto value = I->getOperand(0);
    exprSet exprset = state.symbolManager.valueToZ3Expr(value);
    state.symbolManager.set(I, exprset);
}

class TransferVisitor : public InstVisitor<TransferVisitor> {
    State& state;

   public:
    TransferVisitor(State& state) : state(state) {}
    void visitAllocaInst(AllocaInst& allocInst) {
        handleAlloca(&allocInst, state);
    }
    void visitStoreInst(StoreInst& storeInst) {
        handleStore(&storeInst, state);
    }
    void visitLoadInst(LoadInst& loadInst) { handleLoad(&loadInst, state); }
    void visitCallInst(CallInst& callInst) { handleCall(&callInst, state); }
    void visitBinaryOperator(BinaryOperator& binOp) {
        handleBinary(&binOp, state);
    }
    void visitGetElementPtrInst(GetElementPtrInst& GEP) {
        handleGEP(&GEP, state);
    }
    void visitSExtInst(llvm::SExtInst& I) {
        handleOtherTwoInstructions(&I, state);
    }
    void visitOtherInstructions(Instruction& I) {
        handleOtherTwoInstructions(&I, state);
    }
};

void transfer(Instruction& I, std::shared_ptr<State> input) {
    TransferVisitor visitor(*input);
    visitor.visit(I);
}
