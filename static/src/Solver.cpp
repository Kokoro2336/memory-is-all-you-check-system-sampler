#include "Solver.h"

#include <algorithm>
#include <memory>
#include <vector>
#include "Log.h"

// 寻找solver与targetHead的公共祖先，把状态同步到公共祖先后再push约束到solver中
void Solver::synTo(const std::shared_ptr<ConstraintNode>& targetHead) {
    if (head_ == targetHead) {
        return;  // 已经同步到目标节点
    }

    // 把路径转化为向量
    std::vector<ConstraintNodePtr> current_path;
    for (auto node = head_; node; node = node->parent) {
        current_path.push_back(node);
    }
    std::ranges::reverse(current_path);
    std::vector<ConstraintNodePtr> target_path;
    for (auto node = targetHead; node; node = node->parent) {
        target_path.push_back(node);
    }
    std::ranges::reverse(target_path);

    // 寻找公共祖先
    unsigned int common_index = 0;
    while (common_index < current_path.size() &&
           common_index < target_path.size() &&
           current_path[common_index] == target_path[common_index]) {
        ++common_index;
    }

    // pop到公共祖先
    unsigned pops_count = current_path.size() - common_index;
    if (pops_count > 0) {
        LOG_INFO("[synTo] : Popping {} nodes to sync to target head",
                 pops_count);
        solver_.pop(pops_count);
    }

    // push到目标节点
    for (unsigned i = common_index; i < target_path.size(); ++i) {
        solver_.push();
        LOG_INFO("[synTo] : Pushing node: {}",
                 target_path[i]->constraint->toString());
        solver_.add(symbolCache_.getZ3Expr(target_path[i]->constraint));
    }

    // 更新头节点
    head_ = targetHead;
}

bool Solver::checkFeasible() {
    return solver_.check() == z3::check_result::sat;
}

bool Solver::checkFeasible(const SymExprPtr& expr) {
    solver_.push();
    solver_.add(symbolCache_.getZ3Expr(expr));
    z3::check_result result = solver_.check();
    solver_.pop();
    return result == z3::check_result::sat;
}