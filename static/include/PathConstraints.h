#pragma once

#include <vector>
#include "SymExpr.h"

class PathConstraints {
   public:
    std::vector<SymExprPtr> pathConstraints;
    void AddConstraint(const SymExprPtr& expr) {
        pathConstraints.push_back(expr);
    }
    void Pop() {
        if (!pathConstraints.empty()) {
            pathConstraints.pop_back();
        }
    }
    SymExprPtr GetLastConstraint() {
        if (!pathConstraints.empty()) {
            return pathConstraints.back();
        }
        return nullptr;
    }

    void ClearConstraints() { pathConstraints.clear(); }
    std::vector<SymExprPtr> GetConstraints() const { return pathConstraints; }
};