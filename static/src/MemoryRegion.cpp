#include "MemoryRegion.h"

namespace {
int id_counter = 1;
};

MemoryRegion::MemoryRegion(const SymExprPtr& size, ElementKind kind)
    : id(id_counter++), elementKind(kind), size(size) {}