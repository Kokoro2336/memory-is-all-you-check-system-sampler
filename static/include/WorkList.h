#pragma once

#include <llvm/IR/BasicBlock.h>
#include <concepts>
#include <queue>
#include <stack>
#include "AnalysisManger.h"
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

class TieredWorkList {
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
        return {};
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
static_assert(Worklist<TieredWorkList>,
              "TieredDFSWorkList must satisfy Worklist concept");

struct SubgraphDescriptor {
    enum class Type { FUNCTION, LOOP };

    Type type;
    llvm::BasicBlock* entry;        // 入口块（函数入口/循环头）
    llvm::BasicBlock* virtualExit;  // 虚拟出口（函数返回/循环退出）
    std::unordered_set<llvm::BasicBlock*> blocks;  // 子图包含的基本块

    bool contains(llvm::BasicBlock* bb) const {
        return blocks.find(bb) != blocks.end();
    }
};
class MPCWorkList {
   public:
    using value_type = WorkItem;
    // 优先级定义（数值越小优先级越高）
    enum class Priority : int {
        SUBGRAPH = 0,  // 子图内未访问块（最高优先级）
        CRITICAL = 1,  // 全局未访问块
        HIGH = 2,      // 访问次数 < 3
        MEDIUM = 3,    // 访问次数 < 10
        LOW = 4,       // 其他
        NUMTIERS = 5
    };
    explicit MPCWorkList(llvm::Function& F) {
        // 在构造函数中分析函数，构建子图
        analyzeFunction(F);
    }
    void push(const WorkItem& item) {
        Priority tier = calculateTier(item);
        tiers_[static_cast<int>(tier)].push_back(item);
        markBasicBlock(item.getBB());
    }
    value_type pop() {
        // 优先处理子图内未访问块
        for (int i = 0; i < static_cast<int>(Priority::NUMTIERS); ++i) {
            if (!tiers_[i].empty()) {
                auto item = std::move(tiers_[i].back());
                tiers_[i].pop_back();

                // 更新访问统计
                incrementVisitCount(item.getBB());
                return item;
            }
        }
        return {};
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
        subgraphs_.clear();
    }
    // 覆盖率统计
    size_t getCoveredBlocks() const { return visitedBlocks_.size(); }
    bool is_all_covered() const {
        return tiers_[0].empty() && tiers_[1].empty();
    }

   private:
    std::array<std::deque<WorkItem>, static_cast<int>(Priority::NUMTIERS)>
        tiers_;
    std::unordered_map<llvm::BasicBlock*, int> visitCount_;
    std::unordered_set<llvm::BasicBlock*> visitedBlocks_;

    // 子图相关数据结构
    std::vector<SubgraphDescriptor> subgraphs_;
    std::unordered_map<llvm::BasicBlock*, SubgraphDescriptor*> subgraphMap_;
    // 函数分析：识别循环和函数子图
    void analyzeFunction(llvm::Function& F) {
        // 1. 构建函数子图
        SubgraphDescriptor func_sg;
        func_sg.type = SubgraphDescriptor::Type::FUNCTION;
        func_sg.entry = &F.getEntryBlock();

        // 创建虚拟返回块
        func_sg.virtualExit = llvm::BasicBlock::Create(
            F.getContext(), F.getName() + ".virtual_return", &F);
        llvm::BasicBlock::Create(F.getContext(), "ret", &F);

        // 收集函数体基本块
        for (llvm::BasicBlock& bb : F) {
            if (&bb != func_sg.virtualExit) {
                func_sg.blocks.insert(&bb);
            }
        }
        subgraphs_.push_back(func_sg);

        // 2. 分析循环
        auto& li = getLoopInfo(&F);

        for (llvm::Loop* l : li) {
            buildLoopSubgraph(*l, F);
        }

        // 3. 建立基本块到子图的映射
        for (auto& sg : subgraphs_) {
            for (auto* bb : sg.blocks) {
                subgraphMap_[bb] = &sg;
            }
        }
    }
    // 构建循环子图
    void buildLoopSubgraph(llvm::Loop& L, llvm::Function& F) {
        SubgraphDescriptor loop_sg;
        loop_sg.type = SubgraphDescriptor::Type::LOOP;
        loop_sg.entry = L.getHeader();

        // 创建虚拟出口块
        loop_sg.virtualExit = llvm::BasicBlock::Create(
            F.getContext(), loop_sg.entry->getName() + ".loop_exit", &F);
        llvm::BranchInst::Create(L.getExitBlock(), loop_sg.virtualExit);

        // 收集循环体基本块
        for (llvm::BasicBlock* bb : L.blocks()) {
            loop_sg.blocks.insert(bb);
        }

        // 重定向退出边
        llvm::SmallVector<llvm::BasicBlock*, 4> exits;
        L.getExitingBlocks(exits);
        for (llvm::BasicBlock* eb : exits) {
            llvm::Instruction* term = eb->getTerminator();
            for (unsigned i = 0; i < term->getNumSuccessors(); ++i) {
                if (!L.contains(term->getSuccessor(i))) {
                    term->setSuccessor(i, loop_sg.virtualExit);
                }
            }
        }

        subgraphs_.push_back(loop_sg);
    }
    // 计算工作项优先级
    Priority calculateTier(const WorkItem& item) const {
        auto* bb = item.getBB();

        // 检查是否在子图内且未访问
        if (auto it = subgraphMap_.find(bb); it != subgraphMap_.end()) {
            const SubgraphDescriptor* sg = it->second;

            // 如果是子图入口，给予最高优先级
            if (bb == sg->entry && !visitedBlocks_.contains(bb)) {
                return Priority::SUBGRAPH;
            }

            // 检查子图内是否有未访问块
            bool has_unvisited_in_subgraph = false;
            for (auto* sg_bb : sg->blocks) {
                if (!visitedBlocks_.contains(sg_bb)) {
                    has_unvisited_in_subgraph = true;
                    break;
                }
            }

            // 子图内有未访问块且当前块未访问
            if (has_unvisited_in_subgraph && !visitedBlocks_.contains(bb)) {
                return Priority::SUBGRAPH;
            }
        }

        // 全局未访问块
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
static_assert(Worklist<MPCWorkList>,
              "TieredDFSWorkList must satisfy Worklist concept");