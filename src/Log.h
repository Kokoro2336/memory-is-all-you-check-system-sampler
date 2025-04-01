
#include "z3++.h"
#include "llvm/IR/Instruction.h"

std::string getInstructionWithDebugInfo(llvm::Instruction *inst);
void printSymbolicOffset(z3::expr expr);