#ifndef SYMBOLMANAGER_H
#define SYMBOLMANAGER_H

// 管理符号表达式的类，包含在分析的state中

#include "llvm/IR/Value.h"
#include <llvm/IR/Instructions.h>
#include <map>
#include <memory>
#include <set>
#include <z3++.h>

using namespace llvm;

struct ValueWithOffset {
  Value *value;
  z3::expr offset;
  bool operator<(const ValueWithOffset &other) const {
    return value < other.value ||
           (value == other.value &&
            std::to_string(offset) < std::to_string(other.offset));
  }
};

using exprSet = std::set<z3::expr>;

class SymbolManager {
  std::shared_ptr<z3::context> ctx;
  // z3::expr_vector constraints;
  z3::solver solver;
  std::map<ValueWithOffset, exprSet> valueToExprMap;
  std::map<int64_t, z3::expr> staticNumMap;

  friend void MergeSymbolManaget(SymbolManager &dst, const SymbolManager &src);

public:
  SymbolManager(std::shared_ptr<z3::context> ctx) : ctx(ctx), solver(*ctx) {}

  // value -> expr 如果已经存在则返回，没有则添加
  exprSet valueToZ3Expr(ValueWithOffset v);
  exprSet valueToZ3Expr(Value *v);
  void add(ValueWithOffset v, z3::expr &expr);
  void add(Value *v, z3::expr &expr);
  void add(Value *v, exprSet s);
  void add(ValueWithOffset v, exprSet s);
  void set(Value *v, exprSet s);
  void set(ValueWithOffset v, exprSet s);
  void addConstraint(z3::expr &expr);
  z3::check_result check();
  z3::check_result
  checkWithConstraints(const std::vector<z3::expr> &constraints);
  std::shared_ptr<z3::context> getContext() { return ctx; }

  z3::expr GetStaticNum(int64_t num);
  z3::expr GetAllocaInstSize(AllocaInst *allocInst);
};

void MergeSymbolManaget(SymbolManager &dst, const SymbolManager &src);

#endif