#include "MemoryRegion.h"

namespace {
int id_counter = 1;
};

MemoryRegion::MemoryRegion(const SymExprPtr& size)
    : id(id_counter++), size(size) {}