#pragma once
#include <llvm/Analysis/LoopInfo.h>
#include <llvm/IR/Dominators.h>
#include <map>
#include "WorkItem.h"
#include "config.h"

class AnalysisManager {
   public:
    static AnalysisManager& getInstance() {
        static AnalysisManager instance;
        return instance;
    }
    AnalysisManager(const AnalysisManager&) = delete;
    AnalysisManager& operator=(const AnalysisManager&) = delete;
    AnalysisManager(AnalysisManager&&) = delete;
    AnalysisManager& operator=(AnalysisManager&&) = delete;

    llvm::LoopInfo& getLoopInfo(llvm::Function* F) {
        auto it = loopInfoCache_.find(F);
        if (it != loopInfoCache_.end()) {
            return it->second;
        }
        auto& dt = getDominatorTree(F);
        auto& li = loopInfoCache_[F];
        li.analyze(dt);
        return li;
    }
    llvm::DominatorTree& getDominatorTree(llvm::Function* F) {
        auto it = dominatorTreeCache_.find(F);
        if (it != dominatorTreeCache_.end()) {
            return it->second;
        }
        auto& dt = dominatorTreeCache_[F];
        dt.recalculate(*F);
        return dt;
    }

    int getVisitCountWhenLeavingBasicBlock(WorkItem& item,
                                           llvm::BasicBlock* exit_bb,
                                           bool unknown = false) {
        llvm::Loop* current_loop =
            getLoopInfo(item.getCurrFunc()).getLoopFor(item.getBB());
        // 如果当前基本块不在循环中，直接返回0
        if (current_loop == nullptr)
            return 0;
        bool true_exits_loop = !current_loop->contains(exit_bb);
        if (true_exits_loop) {
            // 如果跳出循环，也返回0
            return 0;
        }
        int visit_count = item.getLoopHeaderVisitCount();
        return unknown ? visit_count +
                             (CONFIG.program_config.max_loop_times / 3 + 1)
                       : visit_count;
    }
    static llvm::BasicBlock* getNaturalLoopExit(llvm::Loop* loop) {
        auto* header = loop->getHeader();
        auto* terminator = header->getTerminator();

        // 检查循环头是否是条件分支
        if (auto* br = llvm::dyn_cast<llvm::BranchInst>(terminator)) {
            if (br->isConditional()) {
                // 获取两个后继块
                auto* true_succ = br->getSuccessor(0);
                auto* false_succ = br->getSuccessor(1);

                // 检查哪个后继块在循环外（这就是自然出口）
                if (!loop->contains(true_succ)) {
                    return true_succ;
                }
                if (!loop->contains(false_succ)) {
                    return false_succ;
                }
            }
        }

        return nullptr;
    }

   private:
    AnalysisManager() = default;
    std::map<llvm::Function*, llvm::LoopInfo> loopInfoCache_;
    std::map<llvm::Function*, llvm::DominatorTree> dominatorTreeCache_;
};

// 提供快速接口
inline int getVisitCountWhenLeavingBasicBlock(WorkItem& item,
                                              llvm::BasicBlock* exit_bb,
                                              bool unknown = false) {
    return AnalysisManager::getInstance().getVisitCountWhenLeavingBasicBlock(
        item, exit_bb, unknown);
}
inline llvm::LoopInfo& getLoopInfo(llvm::Function* F) {
    return AnalysisManager::getInstance().getLoopInfo(F);
}
inline llvm::DominatorTree& getDominatorTree(llvm::Function* F) {
    return AnalysisManager::getInstance().getDominatorTree(F);
}
inline llvm::BasicBlock* getNaturalLoopExit(llvm::Loop* loop) {
    return AnalysisManager::getNaturalLoopExit(loop);
}
