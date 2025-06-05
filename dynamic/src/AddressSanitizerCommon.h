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

// 新增 Metadata 信息结构
struct MetadataInfo {
  enum Kind { NONE = 0, PROB, TIME, DANGER } kind = NONE;
  uint32_t n = 0;  // 用于 PROB 和 TIME 的参数
};

// 添加元数据解析函数
static MetadataInfo parseMetadata(Instruction *I) {
  MetadataInfo MI;
  if (!I) return MI;

  if (MDNode *MD = I->getMetadata("asan.flag")) {
    if (MD->getNumOperands() >= 1) {
      if (auto *KindStr = dyn_cast<MDString>(MD->getOperand(0))) {
        StringRef Kind = KindStr->getString();
        if (Kind == "PROB" && MD->getNumOperands() >= 2) {
          MI.kind = MetadataInfo::PROB;
          if (auto *CI = mdconst::dyn_extract<ConstantInt>(MD->getOperand(1))) {
            MI.n = CI->getZExtValue();
          }
        }
        else if (Kind == "TIME" && MD->getNumOperands() >= 2) {
          MI.kind = MetadataInfo::TIME;
          if (auto *CI = mdconst::dyn_extract<ConstantInt>(MD->getOperand(1))) {
            MI.n = CI->getZExtValue();
          }
        }
        else if (Kind == "DANGER") {
          MI.kind = MetadataInfo::DANGER;
        }
      }
    }
  }
  return MI;
}

namespace llvm {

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
    MetadataInfo Metadata;

    InterestingMemoryOperand(Instruction *I, unsigned OperandNo, bool IsWrite,
                             class Type *OpType, MaybeAlign Alignment,
                             Value *MaybeMask = nullptr,
                             Value *MaybeEVL = nullptr,
                             Value *MaybeStride = nullptr)
    : IsWrite(IsWrite), OpType(OpType), Alignment(Alignment),
    MaybeMask(MaybeMask), MaybeEVL(MaybeEVL), MaybeStride(MaybeStride),
    Metadata(parseMetadata(I))
    {
      const DataLayout &DL = I->getDataLayout();
      TypeStoreSize = DL.getTypeStoreSizeInBits(OpType);
      PtrUse = &I->getOperandUse(OperandNo);
    }

    Instruction *getInsn() { return cast<Instruction>(PtrUse->getUser()); }

    Value *getPtr() { return PtrUse->get(); }
  };

  // Get AddressSanitizer parameters.
  void getAddressSanitizerParams(const Triple &TargetTriple, int LongSize,
                                 bool IsKasan, uint64_t *ShadowBase,
                                 int *MappingScale, bool *OrShadowOffset);

  /// Remove memory attributes that are incompatible with the instrumentation
  /// added by AddressSanitizer and HWAddressSanitizer.
  /// \p ReadsArgMem - indicates whether function arguments may be read by
  /// instrumentation and require removing `writeonly` attributes.
  void removeASanIncompatibleFnAttributes(Function &F, bool ReadsArgMem);

} // namespace llvm

#endif

