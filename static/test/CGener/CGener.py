import argparse
import random
import sys


class CCodeGenerator:

    def __init__(self, **kwargs):
        self.config = kwargs
        self.code_lines = []
        self.func_names = []
        self.var_counter = 0
        self.global_sink_var = "g_sink"
        # 用于跟踪需要全局存储和最终释放的指针
        self.global_pointers_to_free = []

    def _get_unique_var(self, prefix="var"):
        name = f"{prefix}_{self.var_counter}"
        self.var_counter += 1
        return name

    def _add_line(self, line, indent=0):
        self.code_lines.append("    " * indent + line)

    def _generate_memory_workload(self, indent, chance=0.3):
        """
        生成与内存相关的负载（malloc/strcpy/访问），并返回是否包含潜在错误。
        返回: 1 如果生成了潜在的堆溢出错误, 否则返回 0.
        """
        ptr_name = self._get_unique_var("ptr")
        malloc_size = 16
        self._add_line(f"char* {ptr_name} = (char*)malloc({malloc_size});", indent)

        # 让指针“逃逸”到全局作用域，防止优化
        self.global_pointers_to_free.append(ptr_name)
        self._add_line(f"g_pointers_to_free[g_pointer_count++] = {ptr_name};", indent)

        self._add_line(f"if ({ptr_name} != NULL) {{", indent)

        # 生成一个编译器无法预测的运行时值
        rand_val_var = self._get_unique_var("rand_val")
        self._add_line(f"char {rand_val_var} = rand() % 128;", indent + 1)

        index = 0
        bug_generated = 0
        # 有 chance 的概率通过直接索引访问导致堆溢出
        if random.random() < chance:
            index = malloc_size + random.randint(1, 4)
            self._add_line(
                f"// BUG: Potential heap buffer overflow by direct access", indent + 1
            )
            bug_generated = 1
        else:
            index = random.randint(0, malloc_size - 1)

        # 将运行时值写入堆内存
        self._add_line(f"{ptr_name}[{index}] = {rand_val_var};", indent + 1)
        self._add_line(f'strcpy({ptr_name}, "hello");', indent + 1)

        # 读取写入的值并加到全局变量中，以防止编译器优化掉整个块
        self._add_line(f"{self.global_sink_var} += {ptr_name}[{index}];", indent + 1)

        self._add_line("}", indent)
        return bug_generated

    def _generate_array_workload(self, indent, chance=0.3):
        """
        生成与栈数组相关的负载，并返回是否包含潜在错误。
        返回: 1 如果生成了潜在的栈溢出错误, 否则返回 0.
        """
        arr_name = self._get_unique_var("arr")
        array_size = 10
        self._add_line(f"int {arr_name}[{array_size}];", indent)

        # 生成一个编译器无法预测的运行时值
        rand_val_var = self._get_unique_var("rand_val")
        self._add_line(f"int {rand_val_var} = rand() % 256;", indent)

        index = 0
        bug_generated = 0
        # 有 chance 的概率通过直接索引访问导致栈溢出
        if random.random() < chance:
            index = array_size + random.randint(1, 4)
            self._add_line(
                f"// BUG: Potential stack buffer overflow by direct access", indent
            )
            bug_generated = 1
        else:
            index = random.randint(0, array_size - 1)

        # 将运行时值写入栈内存
        self._add_line(f"{arr_name}[{index}] = {rand_val_var};", indent)

        # 读取写入的值并加到全局变量中，以防止编译器优化掉整个块
        self._add_line(f"{self.global_sink_var} += {arr_name}[{index}];", indent)

        return bug_generated

    def _generate_workload_unit(self, indent, no_bug=False):
        """
        生成一个工作负载单元，并返回其中包含的bug数量。
        """
        choices = ["arithmetic", "array", "memory", "alias"]
        bug_chance = 0.3
        if no_bug:
            bug_chance = 0.0

        workload_type = random.choice(choices)

        if workload_type == "arithmetic":
            var = self._get_unique_var()
            op = random.choice(["+", "-", "*", "/"])
            val1 = f"(rand() % 100)"
            val2 = random.randint(1, 10) if op == "/" else random.randint(1, 100)
            self._add_line(f"int {var} = {val1} {op} {val2};", indent)
            self._add_line(f"{self.global_sink_var} += {var};", indent)
            return 0

        elif workload_type == "array":
            return self._generate_array_workload(indent, chance=bug_chance)

        elif workload_type == "memory":
            return self._generate_memory_workload(indent, chance=bug_chance)

        elif workload_type == "alias":
            num_aliases = self.config.get("num_aliases", 3)
            if num_aliases > 0:
                self.generate_pointer_aliases(indent, num_aliases)
            return 0

        return 0

    def generate_headers(self):
        self._add_line("#include <stdio.h>")
        self._add_line("#include <stdlib.h>")
        self._add_line("#include <string.h>")
        self._add_line("")
        self._add_line(
            f"int {self.global_sink_var} = 0; // 全局变量，用于消耗局部变量避免警告"
        )

        max_allocs = self.config.get("num_functions", 5) * self.config.get(
            "workload_per_func", 10
        )
        max_allocs = max(1, max_allocs)
        self._add_line(f"void* g_pointers_to_free[{max_allocs}];")
        self._add_line("int g_pointer_count = 0;")
        self._add_line("")

    def generate_nested_branches(self, indent, depth, functions_to_call=None):
        if functions_to_call is None:
            functions_to_call = []

        # 当到达叶子节点时
        if depth <= 0:
            # 如果有分配给这个叶子的函数，则全部调用它们
            if functions_to_call:
                for func_to_call in functions_to_call:
                    self._add_line(f"{func_to_call}();", indent)
            # 如果没有分配函数，则生成一个简单的工作负载
            else:
                self._generate_workload_unit(indent, no_bug=True)
            return

        # 递归地将函数列表分配到左右分支
        var = self._get_unique_var()
        self._add_line(f"int {var} = rand();", indent)
        self._add_line(f"if ({var} % 2 == 0) {{", indent)

        # 将函数列表大致平分
        num_to_distribute = len(functions_to_call)
        mid_point = num_to_distribute // 2

        left_funcs = functions_to_call[:mid_point]
        right_funcs = functions_to_call[mid_point:]

        self.generate_nested_branches(indent + 1, depth - 1, left_funcs)
        self._add_line("} else {", indent)
        self.generate_nested_branches(indent + 1, depth - 1, right_funcs)
        self._add_line("}", indent)

    def generate_pointer_aliases(self, indent, num_aliases):
        target_var = self._get_unique_var("target")
        self._add_line(f"int {target_var} = rand() % 50;", indent)

        pointers = []
        for i in range(num_aliases):
            ptr_name = self._get_unique_var(f"p{i}")
            pointers.append(ptr_name)
            self._add_line(f"int *{ptr_name} = &{target_var};", indent)

        for ptr in pointers:
            self._add_line(f"(*{ptr}) += {random.randint(1, 5)};", indent)

        self._add_line(f"{self.global_sink_var} += *{random.choice(pointers)};", indent)

    def generate(self):
        """生成完整的C代码"""
        self.generate_headers()

        num_functions = self.config.get("num_functions", 5)
        workload_per_func = self.config.get("workload_per_func", 5)

        for i in range(num_functions):
            function_body_lines = []
            original_code_lines = self.code_lines
            self.code_lines = function_body_lines

            bug_count = 0
            bug_count += self._generate_memory_workload(1, chance=1.0)
            for _ in range(workload_per_func - 1):
                bug_count += self._generate_workload_unit(1)

            self.code_lines = original_code_lines
            func_name = self._get_unique_var(f"func{i}_bugs{bug_count}")
            self.func_names.append(func_name)

            self._add_line(f"void {func_name}() {{")
            self.code_lines.extend(function_body_lines)
            self._add_line("}")
            self._add_line("")

        self._add_line("int main(int argc, char* argv[]) {")
        self._add_line("srand(argc > 1 ? atoi(argv[1]) : 1);", 1)

        branch_depth = self.config.get("branch_depth", 0)
        disperse_functions = self.config.get("disperse_functions", False)

        if branch_depth > 0 and disperse_functions:
            self._add_line("// --- 调用分散在分支中的函数 ---", 1)
            functions_to_disperse = self.func_names.copy()
            self.generate_nested_branches(1, branch_depth, functions_to_disperse)
            self._add_line("// --- 结束分散调用 ---\n", 1)
        else:
            if branch_depth > 0:
                self._add_line("// --- 顶层控制流复杂度测试 ---", 1)
                self.generate_nested_branches(1, branch_depth)
                self._add_line("// --- 结束控制流复杂度测试 ---\n", 1)

            if self.func_names:
                self._add_line("// --- 调用包含数据流复杂度的函数 ---", 1)
                for func_name in self.func_names:
                    self._add_line(f"{func_name}();", 1)
                self._add_line("// --- 结束函数调用 ---\n", 1)

        self._add_line('printf("Benchmark finished. Sink value: %d\\n", g_sink);', 1)

        self._add_line("\n// --- 释放所有全局存储的指针 ---", 1)
        self._add_line("for (int i = 0; i < g_pointer_count; i++) {", 1)
        self._add_line("    if (g_pointers_to_free[i] != NULL) {", 2)
        self._add_line("        free(g_pointers_to_free[i]);", 3)
        self._add_line("    }", 2)
        self._add_line("}", 1)

        self._add_line("return 0;", 1)
        self._add_line("}")

        return "\n".join(self.code_lines)


def main():
    parser = argparse.ArgumentParser(
        description="Generate C benchmark code with controllable complexity.",
        formatter_class=argparse.RawTextHelpFormatter,
    )
    parser.add_argument(
        "-o", "--output", default="benchmark.c", help="Output C file name"
    )
    parser.add_argument(
        "--num-functions", type=int, default=5, help="Number of functions to generate."
    )
    parser.add_argument(
        "--workload-per-func", type=int, default=10, help="Statements per function."
    )
    parser.add_argument(
        "--branch-depth", type=int, default=3, help="Nesting depth of if-else."
    )
    parser.add_argument(
        "--num-aliases", type=int, default=5, help="Number of pointer aliases."
    )
    parser.add_argument(
        "--seed", type=int, default=None, help="Random seed for reproducibility."
    )
    parser.add_argument(
        "--print-seed", action="store_true", help="Print the seed being used."
    )
    # 新增选项
    parser.add_argument(
        "--disperse-functions",
        action="store_true",
        help="Disperse function calls into the main branch structure instead of calling them sequentially.",
    )

    args = parser.parse_args()

    if args.seed is None:
        import time

        seed = int(time.time())
    else:
        seed = args.seed

    random.seed(seed)

    if args.print_seed:
        print(f"Using random seed: {seed}")

    generator = CCodeGenerator(**vars(args))

    c_code = generator.generate()

    try:
        with open(args.output, "w") as f:
            f.write(c_code)
        print(f"Successfully generated benchmark code to '{args.output}'")
        if not args.print_seed:
            print(f"Random seed used: {seed} (use --seed {seed} to reproduce)")
    except IOError as e:
        print(f"Error writing to file {args.output}: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
