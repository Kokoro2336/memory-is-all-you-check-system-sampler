#ifndef IN_ANALYSIS_TYPES_H
#define IN_ANALYSIS_TYPES_H

#include "SymbolManager.h"
#include "llvm/ADT/DenseMap.h"
#include "llvm/IR/Instruction.h"
#include "llvm/IR/Value.h"
#include <llvm/ADT/StringRef.h>
#include <map>
#include <memory>
#include <set>
#include <z3++.h>

using namespace llvm;

extern DataLayout DL;
extern int64_t uniqueCount;

/*
 * MemoryLocation为对内存位置的建模，其包含了分配该内存位置的指令和大小,以及是否释放，是否为堆内存等flag
 */

struct MemoryLocation {
  Instruction *allocSite;
  exprSet size;
  bool isHeap;
  bool isFreed;

  MemoryLocation(Instruction *allocSite, const z3::expr &size,
                 bool isHeap = false, bool isFreed = false)
      : allocSite(allocSite), size({size}), isHeap(isHeap), isFreed(isFreed) {}

  MemoryLocation(Instruction *allocSite, const exprSet &size,
                 bool isHeap = false, bool isFreed = false)
      : allocSite(allocSite), size(size), isHeap(isHeap), isFreed(isFreed) {}
};

using MemoryLocationPtr = std::shared_ptr<MemoryLocation>;

/*
 * PointsToEntry为对指针的建模，其包含了一个内存位置的指针和一个偏移量集合
 * z3::expr offset :
 * 偏移量集合，之所以需要使用集合是因为存在条件分支，我们需要将多个条件分支中的状态
 * 合并到一起，来探索每个状态的可能性（为了因为可能发生的状态膨胀，我们可能需要牺牲精度来进行合并）
 */
struct PointsToEntry {
  MemoryLocationPtr location;
  exprSet offset;

  bool operator<(const PointsToEntry &other) const {
    if (location < other.location)
      return true;
    if (other.location < location)
      return false;
    return offset.begin()->hash() < other.offset.begin()->hash();
  }
  bool operator==(const PointsToEntry &other) const {
    return location == other.location && offset == other.offset;
  }

  PointsToEntry(MemoryLocationPtr loc, const z3::expr &off)
      : location(loc), offset({off}) {}
  PointsToEntry(MemoryLocationPtr loc, const exprSet &off)
      : location(loc), offset(off) {}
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
