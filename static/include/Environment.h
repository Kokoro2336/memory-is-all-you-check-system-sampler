#pragma once
#include <llvm/IR/Value.h>
#include "SymExpr.h"
#include "llvm/ADT/DenseMap.h"

class Environment {
   public:
    llvm::DenseMap<llvm::Value*, SymExprPtr> env;
    void bind(llvm::Value* v, SymExprPtr&& expr) { env[v] = std::move(expr); }
    SymExprPtr lookup(llvm::Value* v) {
        auto it = env.find(v);
        if (it != env.end()) {
            return it->second;
        }
        return nullptr;
    }
    void unbind(llvm::Value* v) {
        auto it = env.find(v);
        if (it != env.end()) {
            env.erase(it);
        }
    }
    void clear() { env.clear(); }
};
