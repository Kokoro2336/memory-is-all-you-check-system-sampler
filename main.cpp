#include "src/DataFlowAnalysis.h"
#include "llvm/IR/Module.h"
#include "llvm/IRReader/IRReader.h"
#include "llvm/Support/SourceMgr.h"
#include "llvm/Support/raw_ostream.h"
#include <string>
#include <vector>

using namespace llvm;

std::vector<std::string> Tests = {
    "HeapOverFlow.ll",
};

int main() {
  LLVMContext context;
  SMDiagnostic err;
  for (const auto &test : Tests) {
    auto module = parseIRFile(test, err, context);
    if (!module) {
      err.print("Error reading IR file", errs());
      return 1;
    }
    for (Function &F : *module) {
      if (F.isDeclaration())
        continue;
      runDataFlowAnalysis(F);
    }
  }
  return 0;
}