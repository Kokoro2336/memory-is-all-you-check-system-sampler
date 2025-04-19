#pragma once
#include <llvm/IR/Value.h>
#include "SymExpr.h"
#include "llvm/ADT/DenseMap.h"

class Environment {
   public:
    llvm::DenseMap<llvm::Value*, SymExprPtr> env;
    void Bind(llvm::Value* v, SymExprPtr&& expr) { env[v] = std::move(expr); }
    SymExprPtr Lookup(llvm::Value* v) {
        auto it = env.find(v);
        if (it != env.end()) {
            return it->second;
        }
        return nullptr;
    }
    void Unbind(llvm::Value* v) {
        auto it = env.find(v);
        if (it != env.end()) {
            env.erase(it);
        }
    }
    void Clear() { env.clear(); }
};
