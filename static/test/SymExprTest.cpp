#include <z3++.h>
#include "SymExpr.h"
#include "SymbolManager.h"
#include "debug.h"

namespace {
void testConstSymExpr(SymbolManager& SM) {
    ConstSymExprPtr const_expr_ptr = std::make_shared<ConstSymExpr>(42);
    ConstSymExprPtr const_expr_ptr_2 = std::make_shared<ConstSymExpr>(42);
    ConstSymExprPtr const_expr_ptr_3 = std::make_shared<ConstSymExpr>(91);

    ASSERT(const_expr_ptr->getKind() == SymExpr::Kind::Const,
           " Kind should be Const ");
    ASSERT(const_expr_ptr->value_ == 42, " Value should be 42 ");
    ASSERT((SM.getZ3Expr(const_expr_ptr).is_int() &&
            SM.getZ3Expr(const_expr_ptr).get_numeral_int() == 42),
           " Z3 expression should be equal to 42 ");
    ASSERT(SM.getZ3Expr(const_expr_ptr->getId())->get_numeral_int() == 42,
           "getZ3Expr should return the same z3 expression");

    ASSERT(const_expr_ptr->getId() != const_expr_ptr_2->getId(),
           "getId should not be the same");

    LOG("The const_expr's z3::expr is: " +
        SM.getZ3Expr(const_expr_ptr).to_string());
    LOG("The const_expr_2's z3::expr is: " +
        SM.getZ3Expr(const_expr_ptr_2).to_string());
    LOG("The const_expr_3's z3::expr is: " +
        SM.getZ3Expr(const_expr_ptr_3).to_string());
    PASS("testConstSymExpr passed");
}

void testVarSymExpr(SymbolManager& SM) {
    VarSymExprPtr var_expr_ptr = std::make_shared<VarSymExpr>("x");
    z3::expr var_expr_1 = SM.getZ3Expr(var_expr_ptr);
    auto var_expr_2_op = SM.getZ3Expr(var_expr_ptr->getId());
    ASSERT(var_expr_2_op.has_value(),
           "getZ3Expr should return a z3 expression");
    const z3::expr& var_expr_2 = *var_expr_2_op;

    ASSERT(var_expr_ptr->getKind() == SymExpr::Kind::Var,
           " Kind should be Var ");
    ASSERT((var_expr_ptr->name_[0] == 'x'), " Name should include 'x' ");

    z3::expr bool_expr_1 = SM.ctx.bool_val(var_expr_1 == var_expr_2);
    ASSERT(bool_expr_1.is_true(),
           " The result of var_expr should be equal to var_expr_2 ");

    LOG("The var_expr's z3::expr is: " +
        SM.getZ3Expr(var_expr_ptr).to_string());
    PASS("testVarSymExpr passed");
}

void testBinarySymExpr(SymbolManager& SM) {

    ConstSymExprPtr const_expr_ptr_1 = std::make_shared<ConstSymExpr>(42);
    ConstSymExprPtr const_expr_ptr_2 = std::make_shared<ConstSymExpr>(13);
    ConstSymExprPtr const_expr_ptr_3 = std::make_shared<ConstSymExpr>(55);
    ConstSymExprPtr const_expr_ptr_4 = std::make_shared<ConstSymExpr>(29);

    VarSymExprPtr var_expr_ptr_1 = std::make_shared<VarSymExpr>("x");
    VarSymExprPtr var_expr_ptr_2 = std::make_shared<VarSymExpr>("y");

    BinarySymExprPtr binary_expr_ptr_1 = std::make_shared<BinarySymExpr>(
        BinarySymExpr::Op::Add, const_expr_ptr_1, const_expr_ptr_2);

    BinarySymExprPtr binary_expr_ptr_2 = std::make_shared<BinarySymExpr>(
        BinarySymExpr::Op::Sub, const_expr_ptr_1, const_expr_ptr_2);

    BinarySymExprPtr binary_expr_ptr_3 = std::make_shared<BinarySymExpr>(
        BinarySymExpr::Op::Add, var_expr_ptr_1, const_expr_ptr_2);
    BinarySymExprPtr binary_expr_ptr_4 = std::make_shared<BinarySymExpr>(
        BinarySymExpr::Op::Sub, var_expr_ptr_1, const_expr_ptr_3);

    z3::expr bool_expr_1 =
        SM.ctx.bool_val(SM.getZ3Expr(binary_expr_ptr_1) == 55);
    z3::expr bool_expr_2 =
        SM.ctx.bool_val(SM.getZ3Expr(binary_expr_ptr_2) == 29);
    z3::expr bool_expr_3 = SM.ctx.bool_val(SM.getZ3Expr(binary_expr_ptr_1) ==
                                           SM.getZ3Expr(const_expr_ptr_3));
    z3::expr bool_expr_4 = SM.ctx.bool_val(SM.getZ3Expr(binary_expr_ptr_2) ==
                                           SM.getZ3Expr(const_expr_ptr_4));
    z3::expr bool_expr_5 = SM.ctx.bool_val(SM.getZ3Expr(binary_expr_ptr_3) >
                                           SM.getZ3Expr(var_expr_ptr_1));
    z3::expr bool_expr_6 = SM.ctx.bool_val(SM.getZ3Expr(binary_expr_ptr_4) <
                                           SM.getZ3Expr(var_expr_ptr_1));

    ASSERT(binary_expr_ptr_1->getKind() == SymExpr::Kind::Binary,
           " Kind should be Binary ");
    ASSERT(binary_expr_ptr_1->op_ == BinarySymExpr::Op::Add,
           " Op should be Add ");

    ASSERT(bool_expr_1.is_true(),
           " The result of binary expression should be 55 ");
    ASSERT(bool_expr_2.is_true(),
           " The result of binary expression should be 29 ");
    ASSERT(bool_expr_3.is_true(),
           " The result of binary expression should be equal to const_expr_3 ");
    ASSERT(bool_expr_4.is_true(),
           " The result of binary expression should be equal to const_expr_4 ");
    ASSERT(
        bool_expr_5.is_true(),
        " The result of binary expression should be greater than var_expr_1 ");
    ASSERT(bool_expr_6.is_true(),
           " The result of binary expression should be less than var_expr_1 ");

    LOG("The binary_expr_1's z3::expr is: " +
        SM.getZ3Expr(binary_expr_ptr_1).to_string());
    LOG("The binary_expr_2's z3::expr is: " +
        SM.getZ3Expr(binary_expr_ptr_2).to_string());
    LOG("The const_expr_3's z3::expr is: " +
        SM.getZ3Expr(const_expr_ptr_3).to_string());
    LOG("The const_expr_4's z3::expr is: " +
        SM.getZ3Expr(const_expr_ptr_4).to_string());
    LOG("The var_expr_1's z3::expr is: " +
        SM.getZ3Expr(var_expr_ptr_1).to_string());
    LOG("The var_expr_2's z3::expr is: " +
        SM.getZ3Expr(var_expr_ptr_2).to_string());
    PASS("testBinarySymExpr passed");
}
}  // namespace

int main() {
    SymbolManager sm;
    // Test ConstSymExpr
    testConstSymExpr(sm);
    // Test VarSymExpr
    testVarSymExpr(sm);
    // Test BinarySymExpr
    testBinarySymExpr(sm);
}