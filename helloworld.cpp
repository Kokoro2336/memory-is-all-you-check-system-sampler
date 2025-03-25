#include "llvm/IR/Function.h"
#include "llvm/IR/IRBuilder.h"
#include "llvm/IR/LLVMContext.h"
#include "llvm/IR/Module.h"
#include <llvm/Support/raw_ostream.h>
#include <memory>

using namespace llvm;

int main() {
  // 创建 LLVM 上下文以及模块
  LLVMContext Context;
  std::unique_ptr<Module> M = std::make_unique<Module>("test", Context);
  IRBuilder<> Builder(Context);

  // 创建一个返回 int 的 main 函数
  FunctionType *FT = FunctionType::get(Builder.getInt32Ty(), false);
  Function *MainF =
      Function::Create(FT, Function::ExternalLinkage, "main", M.get());
  BasicBlock *BB = BasicBlock::Create(Context, "entry", MainF);
  Builder.SetInsertPoint(BB);
  Builder.CreateRet(Builder.getInt32(0));

  // 输出模块的 IR
  M->print(outs(), nullptr);
  return 0;
}