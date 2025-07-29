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
    if (head_ == nullptr) {
        // 如果当前头节点为空，直接推到目标节点
        std::vector<ConstraintNodePtr> target_path;
        for (auto node = targetHead; node; node = node->parent) {
            target_path.push_back(node);
        }
        std::ranges::reverse(target_path);
        for (const auto& node : target_path) {
            solver_.push();
            LOG_INFO("[synTo] : Pushing node: {}",
                     node->constraint->toString());
            solver_.add(symbolCache_.getZ3Expr(node->constraint));
        }
        head_ = targetHead;
        return;
    }
    if (targetHead == nullptr) {
        // pop
        unsigned int pops_count = head_->depth;
        LOG_INFO("[synTo] : Popping {} nodes to sync to nullptr", pops_count);
        solver_.pop(pops_count);
        head_ = nullptr;
        return;
    }

    // 都不空
    std::vector<ConstraintNodePtr> target_path;
    int pop_count = 0;
    ConstraintNodePtr current = head_;
    ConstraintNodePtr target = targetHead;
    int current_depth = head_->depth;
    int target_depth = targetHead->depth;

    // 先让当前头节点和目标头节点的深度一致
    while (target_depth > current_depth) {
        target_path.push_back(target);
        target = target->parent;
        target_depth--;
    }
    while (current_depth > target_depth) {
        pop_count++;
        current = current->parent;
        current_depth--;
    }
    while (current != target) {
        target_path.push_back(target);
        pop_count++;
        target = target->parent;
        current = current->parent;
    }

    if (pop_count > 0) {
        LOG_INFO("[synTo] : Popping {} nodes to sync to target", pop_count);
        solver_.pop(pop_count);
    }
    // push到目标节点
    std::ranges::reverse(target_path);
    for (const auto& node : target_path) {
        solver_.push();
        LOG_INFO("[synTo] : Pushing node: {}", node->constraint->toString());
        solver_.add(symbolCache_.getZ3Expr(node->constraint));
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
