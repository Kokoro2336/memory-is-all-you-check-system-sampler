#include "SymExpr.h"
#include "SymbolManager.h"

namespace {
IdType unique_var_id = 0;
}

SymExpr::SymExpr(bool unknown) : id(unique_var_id++), unknown(unknown) {}

SymExpr::~SymExpr() {
    SYMCACHE().removeExpr(id);
}