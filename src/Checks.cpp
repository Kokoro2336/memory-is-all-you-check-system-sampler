#include "Checks.h"
#include "Log.h"
#include "debug.h"
#include <z3++.h>

bool checkOutOfBound(Value *ptr, State &state) {
  // 检查指针是否越界：只要有一个区域不安全就报告出界
  auto ctx = state.symbolManager.getContext();
  auto s = state.symbolManager.getSolver();
  auto &ptrObjects = state.pointsToMap[ptr];
  auto lowerBound = state.symbolManager.GetStaticNum(0); // 偏移量下界

  // 构造一个整体的不安全条件（disjunction）
  z3::expr anyUnsafe = ctx->bool_val(false);
  for (auto &ptrEntry : ptrObjects) {
    // 一个内存位置可能有多个 size（不同分支下的可能性）
    for (auto &locationSize : ptrEntry.location->size) {
      z3::expr upperBound = locationSize;
      for (auto &offset : ptrEntry.offset) {
        // 如果是 0 则认为比较安全，跳过
        if (offset.is_numeral() && offset.get_numeral_int() == 0)
          continue;
        // 单个条件：offset 小于0 或 offset 不小于 upperBound
        z3::expr unsafeCond = (offset < lowerBound) || (offset >= upperBound);
        anyUnsafe = anyUnsafe || unsafeCond;

        LOG("Out of bound check : offset = " + offset.to_string() +
            " lowerBound = " + lowerBound.to_string() +
            " upperBound = " + upperBound.to_string());
      }
    }
  }
  // 添加总体不安全约束到求解器
  s.push();
  s.add(anyUnsafe);
  // 如果存在不安全情况（总约束可满足），则认为指针出界
  bool isUnsafe = s.check() == z3::sat;
  s.pop();
  return isUnsafe;
}

bool checkUseAfterFree(Value *ptr, State &state) {
  // 检查指针是否已经释放
  auto &ptrObjects = state.pointsToMap[ptr];
  for (auto &ptrEntry : ptrObjects) {
    if (ptrEntry.location->isFreed) {
      return true;
    }
  }
  return false;
}

bool checkUsePtr(Value *ptr, State &state, Instruction *inst) {
  bool flag = false;
  if (checkUnrecordedPtr(ptr, state)) {
    ERROR("Ptr Not Found in : " + getInstructionWithDebugInfo(inst));
    flag = true;
  }
  if (checkUseAfterFree(ptr, state)) {
    ERROR("Use After free detected : " + getInstructionWithDebugInfo(inst));
    flag = true;
  }
  if (checkOutOfBound(ptr, state)) {
    ERROR("Out of bound detected : " + getInstructionWithDebugInfo(inst));
    flag = true;
  }
  return flag;
}
