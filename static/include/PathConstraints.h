#pragma once

#include <vector>
#include "SymExpr.h"

class PathConstraints {
   public:
    std::vector<SymExpr::SymExprPtr> pathConstraints;
    void AddConstraint(const SymExpr::SymExprPtr& expr) {
        pathConstraints.push_back(expr);
    }
    void Pop() {
        if (!pathConstraints.empty()) {
            pathConstraints.pop_back();
        }
    }
    SymExpr::SymExprPtr GetLastConstraint() {
        if (!pathConstraints.empty()) {
            return pathConstraints.back();
        }
        return nullptr;
    }

    void ClearConstraints() { pathConstraints.clear(); }
    std::vector<SymExpr::SymExprPtr> GetConstraints() const {
        return pathConstraints;
    }
};