# 使用llm工具分析过滤静态检测器报告中的bug
import os
import json
from openai import OpenAI
import argparse

API_KEY = os.getenv("API_KEY")
if not API_KEY:
    raise ValueError("API_KEY environment variable not set")

# 暂时使用deepseek v1
BASE_URL = "https://api.deepseek.com/v1"

client = OpenAI(api_key=API_KEY, base_url=BASE_URL)


def build_prompt_for_function(function_data, enable_stack=False):
    """为一个函数的所有issue构建一个组合的Prompt"""

    # --- 新增：定义每个错误类型最多展示多少个调用栈示例 ---
    issues_list_str = ""
    MAX_CALL_STACKS_PER_ERROR = 3

    # 遍历每个有问题的指令
    for i, instruction_issue in enumerate(function_data.get("issues", [])):

        error_details = (
            {}
        )  # 格式: { "ErrorType": {("stack_frame1", "stack_frame2"), ...} }

        for error_instance in instruction_issue.get("issues", []):
            error_type = error_instance.get("error_type")
            if not error_type:
                continue

            # 初始化该错误类型的集合（如果不存在）
            if error_type not in error_details:
                error_details[error_type] = set()

            # 添加调用栈（如果存在）。必须转换为tuple才能添加到set中
            if enable_stack:
                call_stack = error_instance.get("call_stack")
                if call_stack:
                    error_details[error_type].add(tuple(call_stack))

        if not error_details:
            continue

        issue_details_str = ""
        for error_type, call_stacks_set in sorted(error_details.items()):
            issue_details_str += f"\n        - Error Type: {error_type}"

            if not call_stacks_set:
                continue

            # 限制调用栈示例的数量
            limited_stacks = list(call_stacks_set)[:MAX_CALL_STACKS_PER_ERROR]

            issue_details_str += (
                f"\n        - Call Stack Examples (up to {MAX_CALL_STACKS_PER_ERROR}):"
            )
            for stack_num, stack in enumerate(limited_stacks, 1):
                # 将调用栈格式化为 "main -> func_a -> func_b" 的形式
                stack_str = " -> ".join(
                    [frame.split("//")[0].strip() for frame in stack]
                )
                issue_details_str += f"\n          {stack_num}. {stack_str}"

        issues_list_str += f"""
    - Issue #{i+1}:
      - Problematic Source Code Line: "{instruction_issue.get('source_code', 'N/A')}"
      - Corresponding LLVM IR: "{instruction_issue.get('instruction', 'N/A')}"
      - Details:{issue_details_str}
    """
        # --- FIX END ---

    if not issues_list_str:
        return None

    prompt_template = f"""
    **Role:** You are an expert C/C++ static analysis verification engine. Your primary function is to determine path feasibility for potential memory errors.

    **Analysis Target:**
    - **Function Name:** `{function_data['function_name']}`

    **Full Function Source Code (for context):**
    ```c
    {function_data['source_code']}
    ```

    **Reported Issues to Analyze:**
    {issues_list_str}

    **Your Task:**
    For **each issue** listed above, analyze the function's source code to determine if there exists **at least one feasible execution path** that leads to the identified memory error.

    1.  Trace the control flow, variable states, and pointer values from the function's entry point.
    2.  For each issue, conclude whether a path exists that causes the error. Consider variable constraints, loop conditions, and function call outcomes.
    3.  Provide your analysis for all issues in a single structured JSON object. The root object must have a key "analysis_results", which is an array of objects. Each object must correspond to one issue.

    **Output JSON Format:**
    {{
      "analysis_results": [
        {{
          "issue_number": 1,
          "path_exists": boolean,
          "confidence": "High" | "Medium" | "Low",
          "reasoning": "A concise explanation for issue #1. Explain why a feasible path does or does not exist. If it exists, briefly describe the conditions required to trigger it."
        }},
        {{
          "issue_number": 2,
          "path_exists": boolean,
          "confidence": "High" | "Medium" | "Low",
          "reasoning": "A concise explanation for issue #2."
        }}
      ]
    }}
    """
    # print(prompt_template)
    return prompt_template


def analyze_issues_with_llm(prompt):
    """调用 DeepSeek API 进行分析"""
    try:
        response = client.chat.completions.create(
            model="deepseek-coder",  # 或者使用 deepseek-chat
            messages=[
                {
                    "role": "system",
                    "content": "You are an expert C/C++ security code reviewer. Respond in the requested JSON format.",
                },
                {"role": "user", "content": prompt},
            ],
            max_tokens=1500,  # 增加token数量以容纳多个问题的分析
            temperature=0.1,  # 低温以获得更确定的、可复现的输出
            response_format={"type": "json_object"},  # 请求JSON格式输出
        )
        # 解析返回的JSON字符串
        analysis_result = json.loads(response.choices[0].message.content)
        return analysis_result
    except Exception as e:
        print(f"Error calling LLM API: {e}")
        return {"analysis_results": []}


def main():
    # 读取json地址和需要分析的函数名称(如果没有则默认全部)
    parser = argparse.ArgumentParser(description="Analyze C/C++ code issues using LLM.")
    parser.add_argument("json_report_file", help="Path to the JSON report file")
    parser.add_argument(
        "--function_name", help="Name of the function to analyze (default: all)"
    )
    parser.add_argument(
        "--stack",
        action="store_true",
        help="Whether to add call stack info in the prompt",
    )
    args = parser.parse_args()

    enable_stack = False
    # 处理命令行参数
    if args.stack:
        print("Adding call stack information to the prompt.")
        enable_stack = True

    # 读取JSON报告
    with open(args.json_report_file, "r") as f:
        json_report = json.load(f)

    # 分析每个函数
    for func_name, function_data in json_report.items():
        # 如果通过命令行指定了函数名，则只分析该函数
        if args.function_name and func_name != args.function_name:
            continue

        # 将函数名（字典的键）添加到函数数据中，以便 prompt 构建函数可以访问它
        function_data["function_name"] = func_name

        # 为整个函数构建一个Prompt
        prompt = build_prompt_for_function(function_data, enable_stack)

        print(f"\n--- Analyzing function: {func_name} ---")

        if not prompt:
            print("No issues to analyze for this function.")
            continue

        # 调用LLM进行分析
        llm_analysis = analyze_issues_with_llm(prompt)

        # 处理并打印结果
        if not llm_analysis.get("analysis_results"):
            print("  LLM analysis did not return valid results.")
            continue

        for result in llm_analysis.get("analysis_results", []):
            issue_index = result.get("issue_number", 0) - 1
            if 0 <= issue_index < len(function_data.get("issues", [])):
                original_issue = function_data["issues"][issue_index]
                print(
                    f"\n  Issue #{result.get('issue_number')}: {original_issue['source_code']}"
                )
            else:
                print(
                    f"\n  Issue #{result.get('issue_number')}: (Could not retrieve original issue details)"
                )

            print(
                f"  Verdict: {'PATH EXISTS' if result.get('path_exists') else 'PATH DOES NOT EXIST / UNCERTAIN'}"
            )
            print(f"  Confidence: {result.get('confidence')}")
            print(f"  Reasoning: {result.get('reasoning')}")

        print("-" * 50)


if __name__ == "__main__":
    main()
