//===--------- Definition of the AddressSanitizer class ---------*- C++ -*-===//
//
// Part of the LLVM Project, under the Apache License v2.0 with LLVM Exceptions.
// See https://llvm.org/LICENSE.txt for license information.
// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
//
//===----------------------------------------------------------------------===//
//
// This file declares common infrastructure for AddressSanitizer and
// HWAddressSanitizer.
//
//===----------------------------------------------------------------------===//
#ifndef LLVM_TRANSFORMS_INSTRUMENTATION_ADDRESSSANITIZERCOMMON_H
#define LLVM_TRANSFORMS_INSTRUMENTATION_ADDRESSSANITIZERCOMMON_H

#include "llvm/Analysis/CFG.h"
#include "llvm/Analysis/PostDominators.h"
#include "llvm/IR/Dominators.h"
#include "llvm/IR/Instruction.h"
#include "llvm/IR/IntrinsicInst.h"
#include "llvm/IR/Module.h"

using namespace llvm;
// 新增 Metadata 信息结构
struct MetadataInfo {
    enum KindEnum {  // 修改枚举名称为KindEnum以避免冲突
        Safe = 0,
        DubiousProbN = 1,
        DubiousForFirstNTime = 2,
        Dangerous = 3
    };

    KindEnum Kind = Safe;  // 使用小写kind作为成员变量
    uint32_t N = 0;        // 用于PROB和TIME的参数
};

// 添加元数据解析函数
static MetadataInfo parseMetadata(Instruction* I) {
    MetadataInfo MI;
    if (!I)
        return MI;

    // 首先检查安全类型元数据
    if (MDNode* SafeTypeMD = I->getMetadata("miao.memAccess.safeType")) {
        if (SafeTypeMD->getNumOperands() >= 1) {
            if (auto* C = mdconst::dyn_extract<ConstantInt>(
                    SafeTypeMD->getOperand(0))) {
                int TypeValue = C->getSExtValue();
                MI.Kind = static_cast<MetadataInfo::KindEnum>(
                    TypeValue);  // 使用KindEnum

                // 根据类型获取额外的参数
                if (MI.Kind == MetadataInfo::DubiousProbN) {
                    if (MDNode* ProbMD =
                            I->getMetadata("miao.memAccess.checkProbability")) {
                        if (ProbMD->getNumOperands() >= 1) {
                            if (auto* ProbC = mdconst::dyn_extract<ConstantInt>(
                                    ProbMD->getOperand(0))) {
                                MI.N = ProbC->getZExtValue();
                            }
                        }
                    }
                } else if (MI.Kind == MetadataInfo::DubiousForFirstNTime) {
                    if (MDNode* TimesMD =
                            I->getMetadata("miao.memAccess.checkTimes")) {
                        if (TimesMD->getNumOperands() >= 1) {
                            if (auto* TimesC =
                                    mdconst::dyn_extract<ConstantInt>(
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

namespace llvm {

class InterestingMemoryOperand {
   public:
    Use* PtrUse;
    bool IsWrite;
    Type* OpType;
    TypeSize TypeStoreSize = TypeSize::getFixed(0);
    MaybeAlign Alignment;
    // The mask Value, if we're looking at a masked load/store.
    Value* MaybeMask;
    // The EVL Value, if we're looking at a vp intrinsic.
    Value* MaybeEVL;
    // The Stride Value, if we're looking at a strided load/store.
    Value* MaybeStride;
    MetadataInfo Metadata;

    InterestingMemoryOperand(Instruction* I, unsigned OperandNo, bool IsWrite,
                             class Type* OpType, MaybeAlign Alignment,
                             Value* MaybeMask = nullptr,
                             Value* MaybeEVL = nullptr,
                             Value* MaybeStride = nullptr)
        : IsWrite(IsWrite),
          OpType(OpType),
          Alignment(Alignment),
          MaybeMask(MaybeMask),
          MaybeEVL(MaybeEVL),
          MaybeStride(MaybeStride),
          Metadata(parseMetadata(I)) {
        const DataLayout& DL = I->getDataLayout();
        TypeStoreSize = DL.getTypeStoreSizeInBits(OpType);
        PtrUse = &I->getOperandUse(OperandNo);
    }

    Instruction* getInsn() { return cast<Instruction>(PtrUse->getUser()); }

    Value* getPtr() { return PtrUse->get(); }
};

// Get AddressSanitizer parameters.
void getAddressSanitizerParams(const Triple& TargetTriple, int LongSize,
                               bool IsKasan, uint64_t* ShadowBase,
                               int* MappingScale, bool* OrShadowOffset);

/// Remove memory attributes that are incompatible with the instrumentation
/// added by AddressSanitizer and HWAddressSanitizer.
/// \p ReadsArgMem - indicates whether function arguments may be read by
/// instrumentation and require removing `writeonly` attributes.
void removeASanIncompatibleFnAttributes(Function& F, bool ReadsArgMem);

}  // namespace llvm

#endif
