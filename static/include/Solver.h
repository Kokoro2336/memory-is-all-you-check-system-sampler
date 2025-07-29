/**
 * @file Solver.h
 * @brief 
 * Solver类用于管理Z3求解器的约束处理。
 * 主要功能包括：
 * 1. 添加约束
 * 2. 检查可行性
 * 3. 同步约束
 */

#pragma once

// 约束节点
#include <z3++.h>
#include <memory>
#include "SymExpr.h"
#include "SymbolCache.h"

// 约束链表
struct ConstraintNode {
    const SymExprPtr constraint;
    const std::shared_ptr<ConstraintNode> parent;
    int depth = 0;
    ConstraintNode(const SymExprPtr& constraint,
                   const std::shared_ptr<ConstraintNode>& parent)
        : constraint(constraint),
          parent(parent),
          depth(parent ? parent->depth + 1 : 1) {}
};
using ConstraintNodePtr = std::shared_ptr<ConstraintNode>;

class Solver {
   public:
    Solver() : solver_(context_), symbolCache_(context_) {}

    void synTo(const std::shared_ptr<ConstraintNode>& targetHead);

    bool checkFeasible();
    bool checkFeasible(const SymExprPtr& expr);

   private:
    // solver独有context和cache
    z3::context context_;
    z3::solver solver_;
    SymbolCache symbolCache_;

    ConstraintNodePtr head_ = nullptr;
};