#include "SymExpr.h"
#include <llvm/IR/Constants.h>
#include <llvm/Support/Casting.h>
#include <string>
#include "MemoryRegion.h"
#include "SymbolManager.h"

namespace {
IdType unique_var_id = 0;
}

SymExpr::SymExpr(Kind k, bool unknown)
    : id(unique_var_id++), kind(k), unknown(unknown) {}

SymExpr::~SymExpr() {
    SYMCACHE().removeExpr(id);
}

std::string LocSymExpr::toString() const {
    if (!region_) {
        return "LocSymExpr: NullPtr";
    }
    return "([Loc] region: " + std::to_string(region_->id) +
           ", size: " + (region_->size)->toString() + ")";
}