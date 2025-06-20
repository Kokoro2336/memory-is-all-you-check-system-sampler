#pragma once
#include <llvm/IR/InstVisitor.h>
#include <llvm/IR/Instructions.h>

class ProgramState;

class TransferVisitor : public llvm::InstVisitor<TransferVisitor> {
   public:
    explicit TransferVisitor(ProgramState& PS) : ps_(PS) {}

    void visitStoreInst(llvm::StoreInst& i) { handleStore(&i); }
    void visitLoadInst(llvm::LoadInst& i) { handleLoad(&i); }
    void visitBinaryOperator(llvm::BinaryOperator& i) {
        handleBinaryOperator(&i);
    }
    void visitICmpInst(llvm::ICmpInst& i) { handleICmpInst(&i); }
    void visitAllocaInst(llvm::AllocaInst& i) { handleAllocaInst(&i); }
    void visitGetElementPtrInst(llvm::GetElementPtrInst& i) {
        handleGetElementPtrInst(&i);
    }
    void visitSExtInst(llvm::SExtInst& i) { handleSExtInst(&i); }
    void visitZExtInst(llvm::ZExtInst& i) { handleZExtInst(&i); }
    void visitOtherInstructions(llvm::Instruction& i) {
        handleOtherInstructions(&i);
    }
    void visitTruncInst(llvm::TruncInst& i) {
        // Truncation is not handled in this visitor
        handleOtherInstructions(&i);
    }

   private:
    void handleStore(llvm::StoreInst*);
    void handleLoad(llvm::LoadInst*);
    void handleBinaryOperator(llvm::BinaryOperator*);
    void handleICmpInst(llvm::ICmpInst*);
    void handleAllocaInst(llvm::AllocaInst*);
    void handleGetElementPtrInst(llvm::GetElementPtrInst*);
    void handleSExtInst(llvm::SExtInst*);
    void handleZExtInst(llvm::ZExtInst*);
    void handleOtherInstructions(llvm::Instruction*);
    void handleTruncInst(llvm::TruncInst*);
    ProgramState& ps_;
};