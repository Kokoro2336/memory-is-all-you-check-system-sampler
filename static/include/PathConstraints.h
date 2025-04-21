#pragma once

#include <vector>
#include "SymExpr.h"

class PathConstraints {
   public:
    void push(const SymExprPtr& expr) { pathConstraints_.push_back(expr); }
    void pop() {
        if (!pathConstraints_.empty()) {
            pathConstraints_.pop_back();
        }
    }
    SymExprPtr getLastConstraint() {
        if (!pathConstraints_.empty()) {
            return pathConstraints_.back();
        }
        return nullptr;
    }

    void clearConstraints() { pathConstraints_.clear(); }

    std::vector<SymExprPtr> GetConstraints() const { return pathConstraints_; }

   private:
    std::vector<SymExprPtr> pathConstraints_;
};