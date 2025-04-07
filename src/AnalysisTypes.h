#ifndef IN_ANALYSIS_TYPES_H
#define IN_ANALYSIS_TYPES_H

#include "SymbolManager.h"
#include "llvm/ADT/DenseMap.h"
#include "llvm/IR/Instruction.h"
#include "llvm/IR/Value.h"
#include <map>
#include <memory>
#include <set>
#include <z3++.h>

using namespace llvm;

extern DataLayout DL;
extern int64_t uniqueCount;

struct MemoryLocation {
  Instruction *allocSite;
  z3::expr size;
  bool isHeap;
  bool isFreed;

  MemoryLocation(Instruction *allocSite, const z3::expr &size,
                 bool isHeap = false, bool isFreed = false)
      : allocSite(allocSite), size(size), isHeap(isHeap), isFreed(isFreed) {}
};

using MemoryLocationPtr = std::shared_ptr<MemoryLocation>;

struct PointsToEntry {
  MemoryLocationPtr location;
  z3::expr offset;

  bool operator<(const PointsToEntry &other) const {
    if (location < other.location)
      return true;
    if (other.location < location)
      return false;
    return offset.hash() < other.offset.hash();
  }
  bool operator==(const PointsToEntry &other) const {
    return location == other.location && offset == other.offset;
  }
};

using PointsToSet = std::set<PointsToEntry>;
using VarPointsToMap = DenseMap<Value *, PointsToSet>;
// 内存位置 + 偏移量
struct MemoryLocationKey {
  MemoryLocationPtr location;
  z3::expr offset;

  bool operator<(const MemoryLocationKey &other) const {
    if (location < other.location)
      return true;
    if (other.location < location)
      return false;
    return offset.hash() < other.offset.hash();
  }
  bool operator==(const MemoryLocationKey &other) const {
    return location == other.location && offset == other.offset;
  }
};

// 状态结构定义，全局保存各个指令映射的状态
struct State {
  VarPointsToMap pointsToMap;
  std::map<MemoryLocationKey, PointsToSet> MemLocPointsTo;
  std::set<MemoryLocationPtr> freedLocations;
  std::set<MemoryLocationPtr> allocatedLocations;

  SymbolManager symbolManager;

  State(std::shared_ptr<z3::context> ctx = std::make_shared<z3::context>())
      : symbolManager(ctx) {}

  bool operator==(const State &other) const {
    return pointsToMap == other.pointsToMap &&
           MemLocPointsTo == other.MemLocPointsTo &&
           freedLocations == other.freedLocations &&
           allocatedLocations == other.allocatedLocations;
  }
  bool operator!=(const State &other) const { return !(*this == other); }
};

#endif // IN_ANALYSIS_TYPES_H