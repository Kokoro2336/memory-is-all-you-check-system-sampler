#ifndef DATAFLOW_ANALYSIS_H
#define DATAFLOW_ANALYSIS_H

#include "llvm/IR/Function.h"

void runDataFlowAnalysis(llvm::Function &F);

#endif // DATAFLOW_ANALYSIS_H