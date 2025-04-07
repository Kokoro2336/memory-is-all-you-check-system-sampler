#ifndef CHECKS_H
#define CHECKS_H

#include "AnalysisTypes.h"

void checkUsePtr(Value *ptr, State &state, Instruction *inst);
inline bool checkUnrecordedPtr(Value *ptr, State &state) {
  return state.pointsToMap[ptr].size() == 0;
}
bool checkUseAfterFree(Value *ptr, State &state);
bool checkOutOfBound(Value *ptr, State &state);

#endif