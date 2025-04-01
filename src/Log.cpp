#include "Log.h"
#include "iostream"
#include "llvm/IR/DebugInfo.h"

std::string getInstructionWithDebugInfo(llvm::Instruction *inst) {
  std::string info;
  llvm::raw_string_ostream rso(info);
  // 输出指令的 IR
  inst->print(rso);
  // 如果有调试信息，则附加文件名和行号
  if (auto dbgLoc = inst->getDebugLoc()) {
    rso << " // ";
    rso << dbgLoc->getFilename().str() << ":" << dbgLoc->getLine();
  }
  rso.flush();
  return info;
}

void printSymbolicOffset(z3::expr expr) {
  std::cout << "符号偏移表达式:\n"
            << "Z3 AST: " << expr << "\n"
            << "SMT-LIB2:\n"
            << expr.to_string() << "\n";
}