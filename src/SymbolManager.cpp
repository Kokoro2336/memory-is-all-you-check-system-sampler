#include "SymbolManager.h"
#include <llvm/IR/Constants.h>
#include <llvm/IR/Value.h>
#include <z3++.h>
#include "AnalysisTypes.h"
#include "debug.h"

// 根据Value以及可能的偏移量，返回对应的z3表达式集合
exprSet SymbolManager::valueToZ3Expr(ValueWithOffset v) {
    auto it = valueToExprMap.find(v);
    if (it == valueToExprMap.end()) {
        std::string name =
            v.value->getName().str() + "_" + std::to_string(uniqueCount++);
        z3::expr expr = ctx->int_const(name.c_str()).simplify();
        valueToExprMap.insert({v, {expr}});
        return {expr};
    } else {
        return it->second;
    }
}

// 如果不指定偏移，默认偏移为0，返回对应的z3表达式集合
exprSet SymbolManager::valueToZ3Expr(Value* v) {
    z3::expr zero = GetStaticNum(0);
    if (ConstantInt* CI = dyn_cast<ConstantInt>(v)) {
        return {GetStaticNum(CI->getSExtValue())};
    } else {
        return valueToZ3Expr({v, zero});
    }
}

// 向v对应的集合中添加expr
void SymbolManager::add(ValueWithOffset v, z3::expr& expr) {
    auto it = valueToExprMap.find(v);
    if (it == valueToExprMap.end()) {
        valueToExprMap.insert({v, {expr}});
    } else {
        it->second.insert(expr);
    }
}

void SymbolManager::add(Value* v, z3::expr& expr) {
    z3::expr zero = GetStaticNum(0);
    add({v, zero}, expr);
}

void SymbolManager::add(ValueWithOffset v, exprSet s) {
    auto it = valueToExprMap.find(v);
    if (it == valueToExprMap.end()) {
        valueToExprMap.insert({v, s});
    } else {
        it->second.insert(s.begin(), s.end());
    }
}

void SymbolManager::add(Value* v, exprSet s) {
    z3::expr zero = GetStaticNum(0);
    add({v, zero}, s);
}

void SymbolManager::set(ValueWithOffset v, exprSet expset) {
    auto it = valueToExprMap.find(v);
    if (it == valueToExprMap.end()) {
        valueToExprMap.insert({v, expset});
    } else {
        it->second = expset;
    }
}

void SymbolManager::set(Value* v, exprSet expset) {
    z3::expr zero = GetStaticNum(0);
    set({v, zero}, expset);
}

void SymbolManager::addConstraint(z3::expr& expr) {
    solver.add(expr);
    constraints.push_back(expr);
    std::string key = expr.to_string();
    if (constraintsMap.find(key) == constraintsMap.end()) {
        constraintsMap.insert(key);
    }
}

z3::check_result SymbolManager::check() {
    return solver.check();
}

z3::check_result SymbolManager::checkWithConstraints(
    const std::vector<z3::expr>& constraints) {
    solver.push();
    for (const auto& constraint : constraints) {
        solver.add(constraint);
    }
    z3::check_result result = solver.check();
    solver.pop();
    return result;
}

z3::expr SymbolManager::GetStaticNum(int64_t num) {
    auto it = staticNumMap.find(num);
    if (it == staticNumMap.end()) {
        z3::expr expr = ctx->int_val(num);
        staticNumMap.insert({num, expr});
        return expr;
    } else {
        return it->second;
    }
}

z3::expr SymbolManager::GetAllocaInstSize(AllocaInst* allocInst) {
    auto sizeOpt = allocInst->getAllocationSizeInBits(DL);
    if (sizeOpt.has_value()) {
        return GetStaticNum(sizeOpt.value() / 8);
    } else {
        WARN("Allocation size is dynamic");
        return *valueToZ3Expr(allocInst).begin();
    }
}

void SymbolManager::merge(const SymbolManager& other) {
    // merge ValueToExprMap
    for (auto& entry : other.valueToExprMap) {
        auto it = valueToExprMap.find(entry.first);
        if (it == valueToExprMap.end()) {
            valueToExprMap.insert(entry);
        } else {
            it->second.insert(entry.second.begin(), entry.second.end());
        }
    }
    // merge staticNumMap
    staticNumMap.insert(other.staticNumMap.begin(), other.staticNumMap.end());

    // merge constraints
    for (auto constraint : other.constraints) {
        auto key = constraint.to_string();
        if (constraintsMap.find(key) == constraintsMap.end()) {
            addConstraint(constraint);
        }
    }
}