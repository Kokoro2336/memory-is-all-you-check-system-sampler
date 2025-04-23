#include "WorkList.h"
#include "Log.h"

void WorkList::run() {
    auto* entry_block = &F->getEntryBlock();
    WorkItem entry_item;
    entry_item.BB = entry_block;
    llvm::DataLayout dl;
    entry_item.states.push_back(std::make_shared<ProgramState>(*this, dl));
    workList.push(entry_item);

    LOG_INFO << ("Work On Function : " + F->getName().str());

    // 暂时只能处理一个基本块，不添加其他的工作项
    while (!workList.empty()) {
        auto item = workList.front();
        workList.pop();
        auto* bb = item.BB;
        auto& states = item.states;
        for (auto& state : states) {
            state->processBasicBlock(bb);
        }
    }
}