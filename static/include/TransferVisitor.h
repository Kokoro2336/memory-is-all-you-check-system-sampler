#pragma once
#include <llvm/IR/InstVisitor.h>
#include <llvm/IR/Instructions.h>
#include "ProgramState.h"
#include "WorkItem.h"

class ExprEngine;
class TransferVisitor : public llvm::InstVisitor<TransferVisitor> {
   public:
    explicit TransferVisitor(ExprEngine& exprEngine)
        : exprEngine_(exprEngine) {}

    bool visitInst(llvm::Instruction& i, WorkItem* item) {
        // 通过类型分发调用具体的处理函数
        currentItem_ = item;
        ps_ = item->getState();
        this->visit(i);
        // 检查是否需要退出当前工作项
        if (exit_item_) {
            exit_item_ = false;  // 重置退出标志
            return true;
        }
        return false;
    }
    void visitStoreInst(llvm::StoreInst& i);
    void visitLoadInst(llvm::LoadInst& i);
    void visitBinaryOperator(llvm::BinaryOperator& i);
    void visitICmpInst(llvm::ICmpInst& i);
    void visitAllocaInst(llvm::AllocaInst& i);
    void visitGetElementPtrInst(llvm::GetElementPtrInst& i);
    void visitSExtInst(llvm::SExtInst& i);
    void visitZExtInst(llvm::ZExtInst& i);
    void visitCallInst(llvm::CallInst& i);
    void visitReturnInst(llvm::ReturnInst& i);
    void visitBranchInst(llvm::BranchInst& i);
    void visitSwitchInst(llvm::SwitchInst& i);
    void visitSelectInst(llvm::SelectInst& i);
    void visitTruncInst(llvm::TruncInst& i);

   private:
    ExprEngine& exprEngine_;
    WorkItem* currentItem_ = nullptr;
    ProgramState::ProgramStatePtr ps_ = nullptr;
    bool exit_item_ = false;  // 是否退出当前工作项的处理
};