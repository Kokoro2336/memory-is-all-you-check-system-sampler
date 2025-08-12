# MIAYC Static Analyzer决赛开发文档

## 1. 总体介绍

MIAYC Static Analyzer是MIAYC项目的静态分析部分，决赛时我们针对初赛时发现的痛点与问题进行了点对点的细致优化与改进，主要体现在以下几个方面：

**完善类型分析系统** ： 基于LLVM IR提供的元数据，增强了对类型信息的提取和利用能力，能够更准确地分析变量的类型和生命周期，大大增加了精确性。
**符号内存模型优化** ： 重构原有符号内存系统，添加多级缓存机制，保障了符号执行分析中符号的唯一性，同时大大减少了内存消耗，大幅度提升了性能。
**约束求解优化** ： 添加链式约束机制，大幅提升了约束求解效率。
**函数调用模型优化** ： 添加函数调用栈机制，大幅度减少了因为函数调用产生的状态爆炸等开销。
**执行策略优化** ：引入基于MPC算法的启发式算法，在考虑路径减枝的基础上优先探索更多基本块，尽可能探索更多出错路径，提高了整体分析的覆盖率，极大加快了分析收敛速度。

在经过以上优化后，MIAYC静态分析器已达到先进水平，我们提供了详细的测试来证明其可用性与先进性。

决赛阶段的整体架构如下图所示：

![静态架构](/image/决赛静态架构.png)

## 2. 类型分析系统

### 2.1 问题分析
我们在[调研概要](调研概要.md)中曾分析过静态分析中基于源码，AST与LLVM IR三种语言层面的分析的优劣，最终选择基于LLVM IR进行类型分析。LLVM IR作为一种中间表示，虽然具有良好的语言无关性和抽象能力，但是也正是因为这一层抽象能力损失了大量源码(尤其是类型)信息，在LLVM 14后，IR统一使用不透明指针(Opaque Pointers)，这一改变更加加剧了我们分析指针指向的内存区域大小的难度。在初赛时，我们选择使用**保守估计**来应对这一问题，即对不确定大小的内存块都标记位最小内存(1字节)，虽然这样能保证召回率，但是牺牲了一定的准确率。对此，我们开始研究如何在类型信息有限的情况下经可能的还原出来原始信息，并且不影响召回率。

> LLVM 14: Supports all necessary APIs for migrating to opaque pointers and deprecates/removes incompatible APIs. However, using opaque pointers in the optimization pipeline is not fully supported. This release can be used to make out-of-tree code compatible with opaque pointers, but opaque pointers should not be enabled in production.<br/>
> LLVM 15: Opaque pointers are enabled by default. Typed pointers are still supported.<br/>
> LLVM 16: Opaque pointers are enabled by default. Typed pointers are supported on a best-effort basis only and not tested.<br/>
> LLVM 17: Only opaque pointers are supported. Typed pointers are not supported.

```cpp
define i8* @test(i8* %p) {
  %p2 = getelementptr i8, i8* %p, i64 1
  ret i8* %p2
}

; Is automatically converted into the following if -opaque-pointers
; is enabled:

define ptr @test(ptr %p) {
  %p2 = getelementptr i8, ptr %p, i64 1
  ret ptr %p2
}
```

### 2.2 解决策略

通过仔细研究LLVM IR结构，我们发现：
1. 如果编译时开启了调试选项(-g)，我们可以通过llvm::DISubprogram来恢复出指针信息的上下文，从而可以依据此构建出一套类型体系，从调试信息中推断出指针指向内存的大小。

    对于下图所示的函数，如果我们的需要在无调用者的上下文单独分析这个函数，我们无法推断出其参数ptr %0 的类型，也无法通过构建内存区域来模拟这个指针的具体行为(只能保守估计)
    ```asm
    define dso_local void @_ml_cleanup_tree_buggy(ptr noundef %0) #0 !dbg !207
    ```

    但是由于其有编译器附带的调试信息，我们可以通过llvm::DISubprogram来恢复出指针信息的上下文，从而可以依据此构建出一套类型体系，从调试信息中推断出指针指向内存的大小。
    ```asm
    !24 = !DIDerivedType(tag: DW_TAG_pointer_type, baseType: !25, size: 64)
    !25 = !DIBasicType(name: "int", size: 32, encoding: DW_ATE_signed)
    !206 = !DISubroutineType(types: !207)
    !207 = !{null, !24, !25}
    ```

2. 对于无法获得调试信息的指针类型(例如被减枝路径中的指针结构)，我们通过分析gep指令等，采用**延迟绑定**策略来动态绑定内存区域的大小。

    对于下图所示的指针，虽然我们无法从`ptr %10`中得知其具体类型，但是根据GEP指令的参数，我们能推断其为指向`Packet`结构体的指针，并且我们也能通过类型信息推断出其索引偏移和索引内存区域的大小。
    ```asm
    %10 = getelementptr inbounds nuw %struct.Packet, ptr %9, i32 0, i32 1, !dbg !241
    ```

### 2.3 代码实现

对于方法1，我们通过以下步骤来实现：

1. 在编译时开启调试选项(-g)，以便生成调试信息。
2. 使用llvm::DISubprogram来恢复指针信息的上下文。
3. 根据恢复出的上下文信息，构建类型体系，并推断指针指向内存的大小。
   

```cpp
// ExprEngine.cpp
...
llvm::DISubprogram* sp = func->getSubprogram();
    llvm::DISubroutineType* func_type =
        sp ? llvm::dyn_cast<llvm::DISubroutineType>(sp->getType()) : nullptr;
    llvm::DITypeRefArray param_types =
        func_type ? func_type->getTypeArray() : llvm::DITypeRefArray();

    for (auto& arg : func->args()) {
        // 为每个参数创建未知符号
        SymExprPtr init_expr = nullptr;
        auto* arg_type = arg.getType();
        if (llvm::isa<llvm::PointerType>(arg_type)) {
            uint64_t pointed_size = 1;
            // 尝试通过调试信息获取指针指向类型的大小
            if (param_types.size() > arg.getArgNo() + 1) {
                llvm::DIType* arg_di_type = param_types[arg.getArgNo() + 1];
                if (auto* derived_type =
                        llvm::dyn_cast<llvm::DIDerivedType>(arg_di_type)) {
                    auto* base_type = derived_type->getBaseType();
                    pointed_size = getBaseTypeSize(base_type);
                } else {
                    pointed_size = getBaseTypeSize(arg_di_type);
                }
            }
            LOG_INFO(
                "Function {} parameter {} is a pointer, "
                "using pointed type size = {}",
                func->getName().str(), arg.getName().str(), pointed_size);
            // 绑定一个未知指针和一个最小的区域
            auto region =
                createSymbolicRegion(nullptr, createConst(pointed_size));
            init_expr = createLoc(region, LocSymExpr::State::UNKNOWN);
            LOG_DEBUG("Initialize pointer parameter: {} as unknown pointer",
                      arg.getName().str());

        } else {
            // 其他类型参数 - 可以根据需要扩展
            init_expr = createVar(func);
        }
        // 直接绑定符号值
        state->envBind(&arg, init_expr);
        LOG_DEBUG("Initialized parameter: {} of function {}",
                  arg.getName().str(), func->getName().str());
    }
...
```

以及

```cpp
// utils.h
// 递归解析DIType获取基本具体类型的大小(字节)
inline uint64_t getBaseTypeSize(llvm::DIType* type) {
    if (!type)
        return 0;
    while (auto* derived_type = llvm::dyn_cast<llvm::DIDerivedType>(type)) {
        type = derived_type->getBaseType();
        if (!type)
            return 0;
    }
    // 现在type时DICompositeType或DIBasicType
    if (auto* composite_type = llvm::dyn_cast<llvm::DICompositeType>(type)) {
        // 复合类型，返回其大小
        return composite_type->getSizeInBits() / 8;  // 转换为字节
    }
    if (auto* basic_type = llvm::dyn_cast<llvm::DIBasicType>(type)) {
        // 基本类型，直接返回大小
        return basic_type->getSizeInBits() / 8;  // 转换为字节
    }
    return 0;
}
```

依靠这些分析，我们能正确识别无调用者的函数的参数类型，并且做出精确建模。

对于问题2，我们首先给指针添加了各种状态，然后通过识别可能的绑定时间并进行动态绑定，部分代码如下：

```cpp
// TransferVisitor.cpp
void TransferVisitor::visitGetElementPtrInst(llvm::GetElementPtrInst& i) {
    ...

    auto base_loc = getLocFromPtr(ptr_expr);
    auto base_size = base_loc->size;
    auto* base_type = gep_inst->getSourceElementType();

    auto gep_base_size =
        exprEngine_.DL.getTypeStoreSize(base_type);  // 获取GEP基类型的大小
    uint64_t element_size = exprEngine_.DL.getTypeStoreSize(
        gep_inst->getResultElementType());  // 获取GEP返回类型的大小

    if (ptr_exp->getState() == LocSymExpr::State::UNBIND) {
        base_loc->size = createConst(gep_base_size);
        base_size = base_loc->size;
    }
    
    ...
}
```

以及：

```cpp
// TransferVisitor.cpp
SymExprPtr GetGEPOffsetExpr(llvm::GetElementPtrInst* GepInst,
                            llvm::DataLayout& DL, ProgramState& ps_) {
    llvm::Type* base_type = GepInst->getSourceElementType();
    llvm::Type* current_type = base_type;
    SymExprPtr s = createConst(0);

    if (GepInst->getNumIndices() == 1) {
        // 单个索引情况（通常是数组）
        auto* index = GepInst->getOperand(1);
        auto index_expr = ps_.value2SymExprOrNew(index);

        uint64_t type_size = DL.getTypeAllocSize(base_type);
        auto type_expr = createConst(type_size);
        auto offset_expr =
            createBinary(index_expr, type_expr, BinarySymExpr::Op::Mul);
        s = offset_expr;
    } else {
        for (unsigned i = 1; i < GepInst->getNumIndices(); i++) {
            auto* index = GepInst->getOperand(i + 1);
            auto index_expr = ps_.value2SymExprOrNew(index);

            if (auto* st = llvm::dyn_cast<llvm::StructType>(current_type)) {
                // 结构体类型：直接使用字段偏移量
                auto* index_ci = llvm::dyn_cast<llvm::ConstantInt>(index);
                if (!index_ci) {
                    LOG_ERROR("Struct type index is not a constant");
                    return nullptr;
                }
                unsigned field = index_ci->getZExtValue();
                uint64_t field_offset =
                    DL.getStructLayout(st)->getElementOffset(field);
                // 直接添加偏移量，不乘以索引
                s = createBinary(s, createConst(field_offset),
                                 BinarySymExpr::Op::Add);
            } else {
                // 数组或指针类型：计算 索引 * 元素大小
                llvm::Type* elem_type = llvm::GetElementPtrInst::getTypeAtIndex(
                    current_type, index);
                uint64_t elem_size = DL.getTypeAllocSize(elem_type);

                auto offset = createBinary(index_expr, createConst(elem_size),
                                           BinarySymExpr::Op::Mul);
                s = createBinary(s, offset, BinarySymExpr::Op::Add);
            }
            // 更新当前类型
            current_type =
                llvm::GetElementPtrInst::getTypeAtIndex(current_type, index);
        }
    }
    return s;
}
```

## 3. 符号内存模型优化

### 3.1 问题分析

在初赛的设计中，我们在创建符号时是通过类似以下的工厂函数来实现：

```cpp
// 全局单例的工厂类，拥有缓存与化简功能
class SymExprFactory {
   public:
    static SymExprFactory& getInstance() {
        static SymExprFactory instance;
        return instance;
    }
    SymExprFactory(const SymExprFactory&) = delete;
    SymExprFactory& operator=(const SymExprFactory&) = delete;
    SymExprFactory(SymExprFactory&&) = delete;
    SymExprFactory& operator=(SymExprFactory&&) = delete;

    // 创建符号表达式 - 使用常量引用参数
    SymExprPtr createConst(ConstType key) {
        auto it = constCache_.find(key);
        if (it != constCache_.end()) {
            return it->second;  // 如果缓存中存在，直接返回
        }
        SymExprPtr expr = std::make_shared<ConstSymExpr>(key);
        constCache_[key] = expr;  // 缓存新创建的表达式
        return expr;
    }
    static SymExprPtr createVar(const std::string& name) {
        SymExprPtr expr = std::make_shared<VarSymExpr>(name);
        return expr;  // 变量表达式不需要缓存
    }
    static SymExprPtr createBinary(const SymExprPtr& lhs, const SymExprPtr& rhs,
                                   BinarySymExpr::Op op);
    static SymExprPtr createCompare(const CompareSymExprPtr& cond,
                                    bool isTrue) {
        return std::make_shared<CompareSymExpr>(
            CompareSymExpr::Op::Eq, cond,
            SymExprFactory::getInstance().createConst(isTrue ? 1 : 0));
    }
    static SymExprPtr createCompare(const SymExprPtr& lhs,
                                    const SymExprPtr& rhs,
                                    CompareSymExpr::Op op) {
        return std::make_shared<CompareSymExpr>(op, lhs, rhs);
    }
    static SymExprPtr createRange(const SymExprPtr& lhs,
                                  const SymExprPtr& rhs) {
        return std::make_shared<RangeSymExpr>(lhs, rhs);
    }
    static SymExprPtr createLoc(
        const MemoryRegionPtr& region,
        LocSymExpr::State state = LocSymExpr::State::CONFIRMED) {
        return std::make_shared<LocSymExpr>(region, state);
    }

   private:
    SymExprFactory() = default;
    std::unordered_map<ConstType, SymExprPtr> constCache_;
};
```

初赛时我们只实现了简单的常量缓存，而随着处理程的越来越大，以及对性能要求越来越重要，我们开始考虑对尽可能多的符号进行缓存的同时保证其**上下文一致性**。为此，我们对工厂类进行了扩展，增加了对变量、二元表达式等的缓存支持，并且添加了详细且足够完善的表达式化简机制来保证相同的表达式能够映射到同一片缓存中。

除了对符号变量的缓存，我们还注意到程序中在**子区域索引**时的性能表现很差，初赛时，我们通过在每个状态中内置一份子区域索引表来模拟动态子区域绑定的场景`    std::unordered_map<IdType, std::vector<ElementRegionPtr>> subRegionMap_;`,但经过性能分析后发现，通过表来索引子区域不仅效率低下，还会给符号求解器带来严重性能负担，于是我们决定探索更高效的方式来实现子区域的绑定。

### 3.2 代码实现

对于问题1，我们大幅度重构了符号表达式的工厂体系，并且添加了足够完备的化简机制保证缓存的正确性：

```cpp
namespace std {
template <>
struct hash<std::tuple<BinarySymExprOp, unsigned int, unsigned int>> {
    size_t operator()(const std::tuple<BinarySymExprOp, unsigned int,
                                       unsigned int>& key) const {
        size_t h1 = std::hash<BinarySymExprOp>{}(std::get<0>(key));
        size_t h2 = std::hash<unsigned int>{}(std::get<1>(key));
        size_t h3 = std::hash<unsigned int>{}(std::get<2>(key));
        // 简单组合哈希
        return h1 ^ (h2 << 1) ^ (h3 << 2);
    }
};
template <>
struct hash<std::tuple<CompareSymExprOp, unsigned int, unsigned int>> {
    size_t operator()(const std::tuple<CompareSymExprOp, unsigned int,
                                       unsigned int>& key) const {
        size_t h1 = std::hash<CompareSymExprOp>{}(std::get<0>(key));
        size_t h2 = std::hash<unsigned int>{}(std::get<1>(key));
        size_t h3 = std::hash<unsigned int>{}(std::get<2>(key));
        // 简单组合哈希
        return h1 ^ (h2 << 1) ^ (h3 << 2);
    }
};
}  // namespace std

// 全局单例的工厂类，拥有缓存与化简功能
class SymExprManager {
   public:
    static SymExprManager& getInstance() {
        static SymExprManager instance;
        return instance;
    }
    SymExprManager(const SymExprManager&) = delete;
    SymExprManager& operator=(const SymExprManager&) = delete;
    SymExprManager(SymExprManager&&) = delete;
    SymExprManager& operator=(SymExprManager&&) = delete;

    // 创建常量表达式
    SymExprPtr createConst(ConstType key) {
        auto it = constCache_.find(key);
        if (it != constCache_.end())
            return it->second;
        auto expr = std::make_shared<ConstSymExpr>(key);
        constCache_[key] = expr;
        return expr;
    }

    // 创建变量表达式
    SymExprPtr createVar(const llvm::Value* value) {
        auto expr = std::make_shared<VarSymExpr>(value);
        return expr;
    }

    // 化简并缓存二元表达式
    SymExprPtr createBinary(const SymExprPtr& lhs, const SymExprPtr& rhs,
                            BinarySymExpr::Op op);

    // 创建比较表达式
    SymExprPtr createCompare(const SymExprPtr& lhs, const SymExprPtr& rhs,
                             CompareSymExpr::Op op) {
        CompareKey key(op, lhs->getId(), rhs->getId());
        auto it = compareCache_.find(key);
        if (it != compareCache_.end())
            return it->second;
        auto expr = std::make_shared<CompareSymExpr>(lhs, rhs, op);
        compareCache_[key] = expr;
        return expr;
    }

    // 创建比较表达式（用于条件判断）
    SymExprPtr createCompare(const CompareSymExprPtr& cond, bool isTrue) {
        return createCompare(cond, isTrue ? createConst(1) : createConst(0),
                             CompareSymExprOp::Eq);
    }

    // 创建指针表达式
    LocSymExprPtr createLoc(
        const MemoryRegionPtr& region,
        LocSymExpr::State state = LocSymExpr::State::CONFIRMED) {
        if (!region) {
            // 返回空指针
            return std::make_shared<LocSymExpr>(nullptr);
        }
        auto it = locCache_.find(region.get());
        if (it != locCache_.end())
            return it->second;
        auto expr = std::make_shared<LocSymExpr>(region, state);
        locCache_[region.get()] = expr;
        return expr;
    }

   private:
    using BinaryKey = std::tuple<BinarySymExpr::Op, IdType, IdType>;
    using CompareKey = std::tuple<CompareSymExpr::Op, IdType, IdType>;

    // 传入不能化简的lhs和rhs，缓存或拿取BinarySym
    SymExprPtr getBinary(const SymExprPtr& lhs, const SymExprPtr& rhs,
                         BinarySymExpr::Op op) {
        BinaryKey key(op, lhs->getId(), rhs->getId());
        auto it = binaryCache_.find(key);
        if (it != binaryCache_.end())
            return it->second;
        // 如果没有找到，创建一个新的BinarySymExpr
        auto expr = std::make_shared<BinarySymExpr>(lhs, rhs, op);
        binaryCache_[key] = expr;
        return expr;
    }
    // 化简辅助函数
    static ConstType BinTwoConst(ConstType lhs, ConstType rhs,
                                 BinarySymExpr::Op op);
    SymExprPtr BinOneConst(const SymExprPtr& lhs, ConstType rhs,
                           BinarySymExpr::Op op);
    SymExprPtr BinNoConst(const SymExprPtr& lhs, const SymExprPtr& rhs,
                          BinarySymExpr::Op op);

    SymExprManager() {}
    std::unordered_map<ConstType, SymExprPtr> constCache_;
    std::unordered_map<BinaryKey, SymExprPtr> binaryCache_;
    std::unordered_map<CompareKey, SymExprPtr> compareCache_;
    std::unordered_map<MemoryRegion*, LocSymExprPtr> locCache_;
};
```

以及化简机制：

```cpp
inline ConstType SymExprManager::BinTwoConst(ConstType lhs, ConstType rhs,
                                             BinarySymExpr::Op op) {
    switch (op) {
        case BinarySymExpr::Op::Add:
            return lhs + rhs;
        case BinarySymExpr::Op::Sub:
            return lhs - rhs;
        case BinarySymExpr::Op::Mul:
            return lhs * rhs;
        case BinarySymExpr::Op::Div:
            if (rhs == 0) {
                // 除以零的情况，返回一个未知的表达式
                return 0;
            }
            return lhs / rhs;
        case BinarySymExpr::Op::And:
            return lhs & rhs;
        case BinarySymExpr::Op::Or:
            return lhs | rhs;
        case BinarySymExpr::Op::Xor:
            return lhs ^ rhs;
        case BinarySymExpr::Op::Shl:
            return lhs << rhs;
        case BinarySymExpr::Op::AShr:
        case BinarySymExpr::Op::LShr:
            return lhs >> rhs;
        case BinarySymExpr::Op::Mod:
            if (rhs == 0) {
                // 除以零的情况，返回一个未知的表达式
                return 0;
            }
            return lhs % rhs;
        default:
            return 0;
    }
}

SymExprPtr SymExprManager::BinOneConst(const SymExprPtr& lhs, ConstType rhs,
                                       BinarySymExpr::Op op) {
    // 首先检查 lhs 是否为BinarySymExpr,以及是否能合并其右表达式
    SymExprPtr new_lhs = lhs;
    ConstType new_rhs = rhs;
    if (lhs->getKind() == SymExpr::Kind::Binary) {
        auto binary_expr = std::static_pointer_cast<BinarySymExpr>(lhs);
        if (binary_expr->getRhs()->getKind() == SymExpr::Kind::Const) {
            auto bin_op = binary_expr->getOp();
            auto bin_rhs =
                std::static_pointer_cast<ConstSymExpr>(binary_expr->getRhs())
                    ->getValue();
            // 目前只考虑相同操作符合并
            if (bin_op == op) {
                switch (op) {
                    case BinarySymExpr::Op::Add:   // a + 1 + 2 = a + 3
                    case BinarySymExpr::Op::Sub:   // a - 1 - 2 = a - 3
                    case BinarySymExpr::Op::Shl:   // a << 1 << 2 = a << 3
                    case BinarySymExpr::Op::LShr:  // a >> 1 >> 2 = a >> 3
                    case BinarySymExpr::Op::AShr:
                        new_rhs += bin_rhs;
                        break;
                    case BinarySymExpr::Op::Mul:  // a * 2 * 3 = a * 6
                    case BinarySymExpr::Op::Div:  // a / 2 / 3 = a / 6
                        new_rhs *= bin_rhs;
                        break;
                    case BinarySymExpr::Op::And:  // a & 1 & 2 = a & (1 & 2)
                        new_rhs &= bin_rhs;
                        break;
                    case BinarySymExpr::Op::Or:  // a | 1 | 2 = a | (1 | 2)
                        new_rhs |= bin_rhs;      // 合并或操作
                        break;
                    case BinarySymExpr::Op::Xor:  // a ^ 1 ^ 2 = a ^ (1 ^ 2)
                        new_rhs ^= bin_rhs;       // 合并异或操作
                        break;
                    default:
                        goto skip;  // 其他操作不处理
                }
                new_lhs = binary_expr->getLhs();  // 更新左表达式
            }
        }
    }
skip:
    // 检查吸收性
    switch (op) {
        case BinarySymExpr::Op::Add:
        case BinarySymExpr::Op::Sub: {
            if (rhs == 0) {
                return new_lhs;  // a - 0 = a
            }
            break;
        }
        case BinarySymExpr::Op::Mul: {
            if (rhs == 1) {
                return new_lhs;  // a * 1 = a
            }
            if (rhs == 0) {
                return createConst(0);  // a * 0 = 0
            }
            break;
        }
        case BinarySymExpr::Op::Div: {
            if (rhs == 1) {
                return new_lhs;  // a / 1 = a
            }
            if (rhs == 0) {
                // 除以零的情况，返回一个未知的表达式
                return nullptr;
            }
            break;
        }
        default:
            break;
    }
    // 如果没有常量折叠或吸收，返回新的二元表达式
    return getBinary(new_lhs, createConst(new_rhs), op);
}

SymExprPtr SymExprManager::BinNoConst(const SymExprPtr& lhs,
                                      const SymExprPtr& rhs,
                                      BinarySymExpr::Op op) {
    // 直接缓存或创建新的二元表达式
    return getBinary(lhs, rhs, op);
}

SymExprPtr SymExprManager::createBinary(const SymExprPtr& lhs,
                                        const SymExprPtr& rhs,
                                        BinarySymExpr::Op op) {
    // 首先尝试化简
    bool lhs_is_const = lhs->getKind() == SymExpr::Kind::Const;
    bool rhs_is_const = rhs->getKind() == SymExpr::Kind::Const;

    if (lhs_is_const && rhs_is_const) {
        // 两个都是常量，直接计算结果
        auto lhs_value =
            std::static_pointer_cast<ConstSymExpr>(lhs)->getValue();
        auto rhs_value =
            std::static_pointer_cast<ConstSymExpr>(rhs)->getValue();
        auto result_value = BinTwoConst(lhs_value, rhs_value, op);
        return createConst(result_value);
    }
    if (lhs_is_const) {
        // lhs 是常量，rhs 不是
        if (op == BinarySymExpr::Op::Add || op == BinarySymExpr::Op::Mul) {
            // 对于加法和乘法，交换顺序使常量在右边
            return BinOneConst(
                rhs, std::static_pointer_cast<ConstSymExpr>(lhs)->getValue(),
                op);
        }
        // 对于减法和除法，保持 lhs 在左边
        // 直接缓存或创建新的二元表达式
        return getBinary(lhs, rhs, op);
    }
    if (rhs_is_const) {
        // 不需要交换顺序，直接处理
        return BinOneConst(
            lhs, std::static_pointer_cast<ConstSymExpr>(rhs)->getValue(), op);
    }
    // 都不是常量，直接缓存或创建新的二元表达式
    return BinNoConst(lhs, rhs, op);
}

```

对于问题2，我们在为符号表达式提供了**上下文一致性**后，我们就能为子区域提供一个类似的缓存机制，并且一切子区域的注册和访问都由子区域管理器提供，这个过程不需要访问符号求解器，大幅度优化了性能表现。

```cpp

class MemRegionManager {
   public:
    static MemRegionManager& getInstance() {
        static MemRegionManager instance;
        return instance;
    }
    MemRegionManager(const MemRegionManager&) = delete;
    MemRegionManager& operator=(const MemRegionManager&) = delete;
    MemRegionManager(MemRegionManager&&) = delete;
    MemRegionManager& operator=(MemRegionManager&&) = delete;

    // 创建变量区域
    VarRegionPtr createVarRegion(const llvm::Value* value,
                                 const SymExprPtr& size = nullptr) {
        auto region = std::make_shared<VarRegion>(value, size);
        return region;
    }

    // 创建全局变量区域
    GlobalRegionPtr createGlobalRegion(const llvm::GlobalVariable* global,
                                       const SymExprPtr& size = nullptr) {
        auto it = globalRegions_.find(global);
        if (it != globalRegions_.end())
            return it->second;
        auto region = std::make_shared<GlobalRegion>(global, size);
        globalRegions_[global] = region;
        return region;
    }
    // 创建函数区域
    FunctionRegionPtr createFunctionRegion(const llvm::Function* func,
                                           const SymExprPtr& size = nullptr) {
        auto it = functionRegions_.find(func);
        if (it != functionRegions_.end())
            return it->second;
        auto region = std::make_shared<FunctionRegion>(func, size);
        functionRegions_[func] = region;
        return region;
    }

    // 创建符号化区域
    SymbolicRegionPtr createSymbolicRegion(const llvm::Instruction* inst,
                                           const SymExprPtr& size = nullptr) {
        auto region = std::make_shared<SymbolicRegion>(inst, size);
        return region;
    }

    // 创建元素区域
    ElementRegionPtr createElementRegion(const MemoryRegionPtr& base,
                                         const SymExprPtr& offset,
                                         const SymExprPtr& size = nullptr) {
        RegionOffset key(base, offset);
        auto it = elementRegions_.find(key);
        if (it != elementRegions_.end())
            return it->second;
        auto region = std::make_shared<ElementRegion>(base, offset, size);
        elementRegions_[key] = region;
        return region;
    }

   private:
    MemRegionManager() = default;

    // caches
    std::unordered_map<const llvm::GlobalVariable*, GlobalRegionPtr>
        globalRegions_;
    std::unordered_map<const llvm::Function*, FunctionRegionPtr>
        functionRegions_;
    std::unordered_map<RegionOffset, ElementRegionPtr> elementRegions_;
};

```

## 4. 约束求解优化

### 4.1 问题分析

初赛中，我们的约束求解器在处理复杂表达式时，往往会生成大量的中间约束，这些约束不仅数量庞大，而且相互之间存在着复杂的依赖关系。这导致求解器在进行约束求解时，面临着巨大的性能压力。同时我们的每一个状态都保存着一整份约束链，在进行程序状态的分裂和添加新约束时，都存在性能瓶颈。



为了解决这个问题，我们需要对约束求解的过程进行优化，主要从以下几个方面入手：

1. **约束简化**：通过分析约束之间的关系，尽可能地简化约束，减少不必要的约束生成。同时尽量减少程序状态携带的约束节点数量，通过约束链把约束组织成树的形式统一求解。
2. **增量求解**：对于动态变化的约束，采用增量求解的方式，避免重复求解已经解决的约束。

### 4.2 代码实现

为了解决这个问题，我们首先让状态中只携带某个约束节点的头，从而可以把约束组织成一棵树，从根到状态节点的一条路径就是该状态的全部约束。这样，在进行程序状态的分裂和添加新约束时，只需要在分裂前的节点后添加一个新的约束节点，达成O(1)的约束添加。同时这样的约束组织也为后续实现增量约束打下基础。
```cpp

struct ConstraintNode {
    const SymExprPtr constraint;
    const std::shared_ptr<ConstraintNode> parent;
    int depth = 0;
    ConstraintNode(const SymExprPtr& constraint,
                   const std::shared_ptr<ConstraintNode>& parent)
        : constraint(constraint),
          parent(parent),
          depth(parent ? parent->depth + 1 : 1) {}
};
using ConstraintNodePtr = std::shared_ptr<ConstraintNode>;

```

在把约束节点组织成树后，为了避免每次状态切换时需要花费高额代价重新求解重复约束，我们构建了一套增量约束求解体系，其核心在于使用`Z3 Solver`的`push`和`pop`方法，通过在状态切换时保存和恢复求解上下文，实现对约束的增量求解。具体来说，当我们需要切换到一个新的状态时，可以先调用`push`方法保存当前的求解上下文，然后在新的状态中添加约束，最后再调用`pop`方法恢复到之前的上下文。这样，我们就可以在不重新求解的情况下，快速切换状态并应用新的约束。

而由于我们已经把约束组织成树，上述过程便可以抽象为在一棵动态变化的树上寻找最近公共祖先(LCA)的过程。由于约束深度通常不会很高，我们选择使用常量时间复杂度更低的双指针法来进行LCA问题的求解。(若面对约束深度非常高的程序，可以考虑使用具有更好的时间复杂度的LCT算法)。

```cpp
void Solver::synTo(const std::shared_ptr<ConstraintNode>& targetHead) {
    if (head_ == targetHead) {
        return;  // 已经同步到目标节点
    }
    if (head_ == nullptr) {
        // 如果当前头节点为空，直接推到目标节点
        std::vector<ConstraintNodePtr> target_path;
        for (auto node = targetHead; node; node = node->parent) {
            target_path.push_back(node);
        }
        std::ranges::reverse(target_path);
        for (const auto& node : target_path) {
            solver_.push();
            LOG_INFO("[synTo] : Pushing node: {}",
                     node->constraint->toString());
            solver_.add(symbolCache_.getZ3Expr(node->constraint));
        }
        head_ = targetHead;
        return;
    }
    if (targetHead == nullptr) {
        // pop
        unsigned int pops_count = head_->depth;
        LOG_INFO("[synTo] : Popping {} nodes to sync to nullptr", pops_count);
        solver_.pop(pops_count);
        head_ = nullptr;
        return;
    }

    // 都不空
    std::vector<ConstraintNodePtr> target_path;
    int pop_count = 0;
    ConstraintNodePtr current = head_;
    ConstraintNodePtr target = targetHead;
    int current_depth = head_->depth;
    int target_depth = targetHead->depth;

    // 先让当前头节点和目标头节点的深度一致
    while (target_depth > current_depth) {
        target_path.push_back(target);
        target = target->parent;
        target_depth--;
    }
    while (current_depth > target_depth) {
        pop_count++;
        current = current->parent;
        current_depth--;
    }
    while (current != target) {
        target_path.push_back(target);
        pop_count++;
        target = target->parent;
        current = current->parent;
    }

    if (pop_count > 0) {
        LOG_INFO("[synTo] : Popping {} nodes to sync to target", pop_count);
        solver_.pop(pop_count);
    }
    // push到目标节点
    std::ranges::reverse(target_path);
    for (const auto& node : target_path) {
        solver_.push();
        LOG_INFO("[synTo] : Pushing node: {}", node->constraint->toString());
        solver_.add(symbolCache_.getZ3Expr(node->constraint));
    }
    // 更新头节点
    head_ = targetHead;
}

bool Solver::checkFeasible() {
    return solver_.check() == z3::check_result::sat;
}

bool Solver::checkFeasible(const SymExprPtr& expr) {
    solver_.push();
    solver_.add(symbolCache_.getZ3Expr(expr));
    z3::check_result result = solver_.check();
    solver_.pop();
    return result == z3::check_result::sat;
}
```

## 5. 执行策略优化

### 5.1 问题分析

在符号执行分析中，我们需要使用某种算法来指引符号引擎进行路径探索，常见的算法有BFS和DFS，但是BFS算法虽然能够找到最短路径，但在状态空间较大时，可能会导致内存消耗过大。而DFS算法虽然在内存使用上更为高效，但容易陷入某些深度较大的路径，重复探索相似路径从而错过更多可能的路径。为了应对路径爆炸，我们必须找到某种能在短时间内达到收敛的路径探索策略，并且这个策略既要高效，又要能适配之前符号引擎的减枝优化。

因此，我们选择采用MPC( Minimum Path Cover)算法，并结合启发式路径探索策略，从而达到在短时间，短路径内探索更多的基本块，达成更快的收敛速度。

## 6. 函数调用模型优化

### 6.1 问题分析
