#include <string>
#include <vector>
#include "Log.h"
#include "WorkList.h"
#include "llvm/IR/Module.h"
#include "llvm/IRReader/IRReader.h"
#include "llvm/Support/SourceMgr.h"
#include "llvm/Support/raw_ostream.h"

using namespace llvm;

static std::vector<std::string> Tests = {"irtest/GEPTest.ll"};

int main() {

    init_logger();

    LLVMContext context;
    SMDiagnostic err;
    for (const auto& test : Tests) {
        auto module = parseIRFile(test, err, context);
        if (!module) {
            err.print("Error reading IR file", errs());
            return 1;
        }
        for (Function& f : *module) {
            if (f.getName() == "main") {
                WorkList worklist(&f);
                worklist.run();
            }
        }
    }
    return 0;
}