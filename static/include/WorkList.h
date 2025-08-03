#pragma once

#include <concepts>
#include <queue>
#include <stack>
#include "WorkItem.h"
template <typename T>
concept Worklist = requires {
    typename T::value_type;
}
&&requires(T wl, const typename T::value_type& val,
           typename T::value_type&& rval) {
    // 基本操作
    wl.push(val);
    wl.push(std::move(rval));
    { wl.pop() } -> std::convertible_to<typename T::value_type>;
    { wl.empty() } -> std::convertible_to<bool>;

    // 检查 emplace - 使用具体类型
    requires requires(typename T::value_type arg) {
        wl.emplace(arg);             // 左值参数
        wl.emplace(std::move(arg));  // 右值参数
    };
};

class DFSWorkList {
   public:
    using value_type = WorkItem;
    void push(const WorkItem& item) { stack_.push(item); }

    value_type pop() {
        auto item = std::move(stack_.top());
        stack_.pop();
        return item;
    }

    template <typename... Args>
    void emplace(Args&&... args) {
        stack_.emplace(std::forward<Args>(args)...);
    }

    void clear() {
        while (!stack_.empty())
            stack_.pop();
    }

    bool empty() const { return stack_.empty(); }

   private:
    std::stack<WorkItem> stack_;
};

static_assert(Worklist<DFSWorkList>,
              "DFSWorkList must satisfy Worklist concept");

class BFSWorkList {
   public:
    using value_type = WorkItem;

    void push(const WorkItem& item) { queue_.push(item); }

    value_type pop() {
        auto item = std::move(queue_.front());
        queue_.pop();
        return item;
    }

    template <typename... Args>
    void emplace(Args&&... args) {
        queue_.emplace(std::forward<Args>(args)...);
    }

    void clear() {
        while (!queue_.empty())
            queue_.pop();
    }

    bool empty() const { return queue_.empty(); }

   private:
    std::queue<WorkItem> queue_;
};

static_assert(Worklist<BFSWorkList>,
              "BFSWorkList must satisfy Worklist concept");

class TieredDFSWorkList {
   public:
    using value_type = WorkItem;

    enum class Priority : int {
        CRITICAL = 0,  // 未访问的基本块
        HIGH = 1,      // 访问次数 < 3
        MEDIUM = 2,    // 访问次数 < 10
        LOW = 3,       // 其他
        NUMTIERS = 4
    };

    void push(const WorkItem& item) {
        Priority tier = calculateTier(item);
        tiers_[static_cast<int>(tier)].push_back(item);
        markBasicBlock(item.getBB());
    }

    value_type pop() {
        // 从最高优先级队列中弹出（O(1)）
        for (int i = 0; i < static_cast<int>(Priority::NUMTIERS); ++i) {
            if (!tiers_[i].empty()) {
                auto item = std::move(tiers_[i].back());
                tiers_[i].pop_back();
                // 更新访问统计
                incrementVisitCount(item.getBB());
                return item;
            }
        }
        throw std::runtime_error("pop() on empty TieredDFSWorkList");
    }

    template <typename... Args>
    void emplace(Args&&... args) {
        push(WorkItem(std::forward<Args>(args)...));
    }

    bool empty() const {
        return std::ranges::all_of(
            tiers_.begin(), tiers_.end(),
            [](const auto& tier) { return tier.empty(); });
    }

    void clear() {
        for (auto& tier : tiers_) {
            tier.clear();
        }
        visitCount_.clear();
        visitedBlocks_.clear();
    }

    // 覆盖率统计（O(1)查询）
    size_t getCoveredBlocks() const { return visitedBlocks_.size(); }

    bool is_all_covered() const {
        // 当最高层为空时，我们可以认为已经不存在没访问过的基本快
        return tiers_[0].empty();
    }

   private:
    std::array<std::deque<WorkItem>, static_cast<int>(Priority::NUMTIERS)>
        tiers_;
    std::unordered_map<llvm::BasicBlock*, int> visitCount_;
    std::unordered_set<llvm::BasicBlock*> visitedBlocks_;

    Priority calculateTier(const WorkItem& item) const {
        auto* bb = item.getBB();

        // 未访问的基本块 -> CRITICAL
        if (!visitedBlocks_.contains(bb)) {
            return Priority::CRITICAL;
        }

        // 根据访问次数分层
        auto it = visitCount_.find(bb);
        int count = (it != visitCount_.end()) ? it->second : 0;

        if (count < 3)
            return Priority::HIGH;
        if (count < 10)
            return Priority::MEDIUM;
        return Priority::LOW;
    }

    void markBasicBlock(llvm::BasicBlock* bb) {
        if (visitedBlocks_.find(bb) == visitedBlocks_.end()) {
            visitedBlocks_.insert(bb);
        }
    }

    void incrementVisitCount(llvm::BasicBlock* bb) { visitCount_[bb]++; }
};
static_assert(Worklist<TieredDFSWorkList>,
              "TieredDFSWorkList must satisfy Worklist concept");