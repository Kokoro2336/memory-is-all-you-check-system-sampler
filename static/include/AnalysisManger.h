#pragma once
#include <llvm/Analysis/LoopInfo.h>
#include <llvm/IR/DebugInfoMetadata.h>
#include <llvm/IR/Dominators.h>
#include <llvm/IR/Function.h>
#include <algorithm>
#include <fstream>
#include <map>
#include <sstream>
#include <string>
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
        // 如果是不明次数的循环，只遍历一次
        return unknown ? ((CONFIG.program_config.max_loop_times / 2) + 1)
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

    // 获得函数的源代码
    static std::string getSourceCode(const llvm::Function* F) {
        if (!F) {
            return "/* Function is null */\n";
        }

        // 1. 获取函数的 DISubprogram 元数据
        auto* subprogram = F->getSubprogram();
        if (!subprogram) {
            // 如果没有调试信息，返回函数的IR作为备用方案
            std::string ir_code;
            llvm::raw_string_ostream rso(ir_code);
            rso << "/* No debug info found for function. Falling back to IR. "
                   "*/\n";
            F->print(rso);
            return rso.str();
        }

        // 2. 获取文件名和路径
        std::string filepath = subprogram->getDirectory().str() + "/" +
                               subprogram->getFilename().str();
        if (filepath == "/") {  // Handle cases where path is not available
            return "/* Source file path not available in debug info. */\n";
        }

        // 3. 打开源文件
        std::ifstream source_file(filepath);
        if (!source_file.is_open()) {
            return "/* Could not open source file: " + filepath + " */\n";
        }

        // 4. 确定函数的起始和结束行号
        unsigned start_line = subprogram->getLine();
        unsigned end_line = start_line;  // 初始化

        // 遍历指令以找到最大行号
        for (const auto& bb : *F) {
            for (const auto& i : bb) {
                if (const auto& loc = i.getDebugLoc()) {
                    end_line = std::max(loc.getLine(), end_line);
                }
            }
        }

        // 如果没有找到任何指令的行号，尝试从subprogram的作用域获取
        if (end_line == start_line && subprogram->getScopeLine() > start_line) {
            end_line = subprogram->getScopeLine();
        }

        // 5. 读取并拼接源代码
        std::stringstream source_code_stream;
        std::string current_line;
        unsigned current_line_num = 1;

        while (std::getline(source_file, current_line)) {
            if (current_line_num >= start_line &&
                current_line_num <= end_line) {
                source_code_stream << current_line << "\n";
            }
            current_line_num++;
            if (current_line_num > end_line) {
                break;
            }
        }

        if (source_code_stream.str().empty()) {
            return "/* Failed to extract source code from file. Check line "
                   "numbers. */\n";
        }

        return source_code_stream.str();
    }

    // 获得指令的源码
    static std::string getSourceCode(const llvm::Instruction* I) {
        if (!I) {
            return "/* Instruction is null */";
        }

        // 1. 获取指令的 DebugLoc 元数据
        const llvm::DebugLoc& loc = I->getDebugLoc();
        if (!loc) {
            std::string ir_code;
            llvm::raw_string_ostream rso(ir_code);
            I->print(rso);
            // 移除字符串中的换行符以便于单行显示
            ir_code.erase(std::remove(ir_code.begin(), ir_code.end(), '\n'),
                          ir_code.end());
            return "/* No debug info, IR: " + ir_code + " */";
        }

        // 2. 获取文件名、路径和行号
        auto* scope = loc->getScope();
        if (!scope) {
            return "/* No scope in debug info */";
        }
        std::string filepath = scope->getFile()->getDirectory().str() + "/" +
                               scope->getFile()->getFilename().str();
        unsigned line = loc->getLine();

        if (filepath == "/" || line == 0) {
            return "/* Source file or line number not available in debug info. "
                   "*/";
        }

        // 3. 打开源文件并读取指定行
        std::ifstream source_file(filepath);
        if (!source_file.is_open()) {
            return "/* Could not open source file: " + filepath + " */";
        }

        std::string source_line;
        unsigned current_line_num = 1;
        while (std::getline(source_file, source_line)) {
            if (current_line_num == line) {
                // 去除前导空格
                source_line.erase(
                    source_line.begin(),
                    std::ranges::find_if(source_line, [](unsigned char ch) {
                        return !std::isspace(ch);
                    }));
                return source_line;
            }
            if (current_line_num > line) {
                break;  // 已经越过目标行
            }
            current_line_num++;
        }

        return "/* Line " + std::to_string(line) + " not found in " + filepath +
               " */";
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
