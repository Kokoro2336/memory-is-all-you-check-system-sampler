#include "Checks.h"
#include "Log.h"
#include "debug.h"

bool checkOutOfBound(Value *ptr, State &state) {
  // 检查指针是否越界
  auto ctx = state.symbolManager.getContext();
  z3::solver s(*ctx);
  auto &ptrObjects = state.pointsToMap[ptr];
  z3::expr lowerBound = ctx->int_val(0);
  for (auto &ptrEntry : ptrObjects) {
    // 如果偏移量为0不可能越界
    if (ptrEntry.offset.is_numeral() &&
        ptrEntry.offset.get_numeral_int() == 0) {
      continue;
    }
    z3::expr upperBound = ptrEntry.location->size;
    s.add(ptrEntry.offset >= lowerBound);
    s.add(ptrEntry.offset < upperBound);
    LOG("offset = " + ptrEntry.offset.to_string() +
        " upperBound =  " + upperBound.to_string())
  }
  return s.check() == z3::unsat;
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

void checkUsePtr(Value *ptr, State &state, Instruction *inst) {
  if (checkUnrecordedPtr(ptr, state)) {
    ERROR("Ptr Not Found in : " + getInstructionWithDebugInfo(inst));
  }
  if (checkUseAfterFree(ptr, state)) {
    ERROR("Use After free detected : " + getInstructionWithDebugInfo(inst));
  }
  if (checkOutOfBound(ptr, state)) {
    ERROR("Out of bound detected : " + getInstructionWithDebugInfo(inst));
  }
}
