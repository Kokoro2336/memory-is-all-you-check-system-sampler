#include "SymExpr.h"

namespace {
int64_t unique_var_id = 0;
}

SymExpr::SymExpr(bool unknown) : unknown(unknown), id(unique_var_id++) {}