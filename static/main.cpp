#include <string>
#include <vector>
#include "Log.h"
#include "WorkList.h"
#include "llvm/IR/Module.h"
#include "llvm/IRReader/IRReader.h"
#include "llvm/Support/SourceMgr.h"
#include "llvm/Support/raw_ostream.h"

using namespace llvm;

int main(int argc, const char* argv[]) {

    if (argc != 2) {
        CLOG_ERROR("usage : {} test.ll", argv[0]);
        return 1;
    }

    init_logger();

    LLVMContext context;
    SMDiagnostic err;
    std::string test(argv[1]);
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
    return 0;
}