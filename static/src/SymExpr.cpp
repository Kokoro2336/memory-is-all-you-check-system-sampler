#include "SymExpr.h"
#include "SymbolManager.h"

namespace {
IdType unique_var_id = 0;
}

SymExpr::SymExpr(Kind k, bool unknown)
    : id(unique_var_id++), kind(k), unknown(unknown) {}

SymExpr::~SymExpr() {
    SYMCACHE().removeExpr(id);
}