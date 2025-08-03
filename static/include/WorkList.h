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

    value_type&& pop() {
        auto& item = stack_.top();
        stack_.pop();
        return std::move(item);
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

    value_type&& pop() {
        auto& item = queue_.front();
        queue_.pop();
        return std::move(item);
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
