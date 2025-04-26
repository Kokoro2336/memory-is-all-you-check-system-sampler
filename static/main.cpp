#include <string>
#include <vector>
#include "WorkList.h"
#include "llvm/IR/Module.h"
#include "llvm/IRReader/IRReader.h"
#include "llvm/Support/SourceMgr.h"
#include "llvm/Support/raw_ostream.h"

using namespace llvm;

static std::vector<std::string> Tests = {
    "irtest/DoubleFree.ll",
    "irtest/HeapOverFlow.ll",
};

int main() {
    LLVMContext context;
    SMDiagnostic err;
    for (const auto& test : Tests) {
        auto module = parseIRFile(test, err, context);
        if (!module) {
            err.print("Error reading IR file", errs());
            return 1;
        }
        for (Function& f : *module) {
            if (f.isDeclaration())
                continue;
            WorkList worklist(&f);
            worklist.run();
        }
    }
    return 0;
}