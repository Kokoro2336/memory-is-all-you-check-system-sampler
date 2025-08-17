import os
import numpy as np
import sys
import re
import argparse
import traceback
import logging
import signal
import time
import subprocess
import datetime

"""
python script used for training, testing, and metrics processing of sampler in bulk
"""

# all combinations
PARAMS_COMBINATIONS = {
    # first layer: n factor
    16: {
        # second layer: milc hmmer ratio
        6: [6, 7, 8],  # third layer: window sizes
        7: [6, 7, 8],  # third layer: window sizes
        8: [6, 7, 8],  # third layer: window sizes
    }, 
    24: {
        6: [6, 7, 8],
        7: [6, 7, 8],  # third layer: window sizes
        8: [6, 7, 8],
    }, 
    32: {
        6: [6, 7, 8],
        7: [6, 7, 8],  # third layer: window sizes
        8: [6, 7, 8],
    }, 
}

def setup_logging():
    """
    设置日志记录
    
    Args:
        log_dir: 日志文件目录
    """
    # 确保日志目录存在
    log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'log')
    os.makedirs(log_dir, exist_ok=True)
    
    # 使用固定的日志文件名
    log_filename = os.path.join(log_dir, 'trainntest.log')
    
    # 配置日志记录器
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(log_filename, encoding='utf-8', mode='a'),  # 使用追加模式
        ],
        force=True  # 强制重新配置
    )
    
    return log_filename

all_training_subprocess = []

def filter_best_params(args):
    logging.info("Mode: Filter Best Params")
    # logging.info("Starting training and testing with different parameters, cpu occupied: 0,1,2,3")
    # print("Starting training and testing with different parameters, cpu occupied: 0,1,2,3")
    for n_factor in PARAMS_COMBINATIONS.keys():
        # recompile and reinject code with different n factors
        ## reset benchspec
        os.system("cp -r /home/Kokoro2336/Documents/project2721707-304017/system/test/cpu2006/cpu2006-copy/cpu2006-1.2/benchspec /home/Kokoro2336/Documents/project2721707-304017/system/test/cpu2006/cpu2006-1.2")
        ## inject code and compile
        compile_cmd = [
            # "taskset", "-c", "0,1,2,3",
            "sudo",
            "python3",
            "run_test.py",
            "--cpu2006",
            "433.milc",
            "456.hmmer",
            "--auto-check",
            "--inject-code",
            "--random-free",
            f"--n-factor={n_factor}",
            "--recompile-all",
            "--compile-only",
        ]
        subprocess.run(
            compile_cmd,
            cwd=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'test'),
        )
        time.sleep(4)

        for milc_hmmer_ratio in PARAMS_COMBINATIONS[n_factor].keys():
            for window_size in PARAMS_COMBINATIONS[n_factor][milc_hmmer_ratio]:
                # run the test command with different parameters
                training_cmd = [
                    # "taskset", "-c", "0,1,2,3",
                    "sudo",
                    "python3",
                    "sampler_for_training.py",
                    f"--window-size={window_size}",
                    f"--random-free-n-factor={n_factor}",
                    "--trainntest-dump",
                ]
                if args.auto_stop_trace:
                    training_cmd.append("--auto-stop-trace")

                training_proc = subprocess.Popen(
                    training_cmd,
                    cwd=os.path.dirname(os.path.abspath(__file__)),
                )
                all_training_subprocess.append(training_proc)
                logging.info(f"Started training process with PID: {training_proc.pid} using n_factor={n_factor}, milc_hmmer_ratio={milc_hmmer_ratio}, window_size={window_size}")

                time.sleep(4)  # 等待4秒以确保训练脚本成功启动
                run_test_cmd = [
                    # "taskset", "-c", "0,1,2,3",
                    "sudo",
                    "python3",
                    "run_test.py",
                    "--cpu2006",
                    "-1",
                    "433.milc",
                    f"-{milc_hmmer_ratio}",
                    "456.hmmer",
                    "--auto-check",
                ]
                subprocess.run(
                    run_test_cmd,
                    cwd=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'test'),
                )

                # send KeyboardInterrupt signal to training process to start processing data
                time.sleep(70) # 等待70秒以确保训练脚本成功处理数据，并训练模型

    logging.info("Training and testing completed with different parameters.")

def run_test_with_component(args):
    # Simulate the initialization of a component
    print("Use component for testing.")
    # TODO: get test path
    test_bin_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'to be filled')
    sampler_shared_lib_path = os.path.join(os.path.abspath(__file__), 'include', 'sampler.so')
    run_cmd = [
        f'LD_PRELOAD={sampler_shared_lib_path}',
        test_bin_path,
    ]

def draw_graphs(metrics, graphs_dir):
    import matplotlib.pyplot as plt
    import numpy as np
    metric_names = ["accuracy", "f1_score_true", "f1_score_false", "precision", "recall"]
    n_factors = sorted(metrics.keys())
    # Prepare data: for each n_factor, collect values for all metrics
    data = {}
    for n in n_factors:
        data[n] = []
        for metric in metric_names:
            val = metrics[n].get(metric, 0.0)
            if isinstance(val, list):
                val = np.mean(val) if val else 0.0
            data[n].append(val)
    x = np.arange(len(metric_names))
    width = 0.2
    plt.figure(figsize=(12, 7))
    cmap = plt.get_cmap('tab10')
    for i, n_factor in enumerate(n_factors):
        bars = plt.bar(x + i*width, data[n_factor], width, label=f'n_factor={n_factor}', color=cmap(i))
        # Annotate value on top of each bar
        for j, bar in enumerate(bars):
            orig_val = data[n_factor][j]
            plt.text(bar.get_x() + bar.get_width()/2, bar.get_height(), f'{orig_val:.4f}', ha='center', va='bottom', fontsize=10)
    plt.xticks(x + width*(len(n_factors)-1)/2, metric_names)
    plt.xlabel('Metric')
    plt.ylabel('Value')
    plt.title('Comparison of n_factors Across Metrics')
    plt.legend()
    # Set y-axis range to 0.5-1.0
    plt.ylim(0.5, 1.0)
    plt.tight_layout()
    graph_path = os.path.join(graphs_dir, 'metrics_comparison.png')
    plt.savefig(graph_path)
    plt.close()

def summarize_results():
    """
    Summarize the results of the training and testing.(only t0)
    This function should be implemented to process the results and generate a summary.
    """
    metrics = {}

    print("Summarizing results...")
    print("Mode: Summarize Results")
    training_log_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'log', 'trainntest_graphs', 'trainntest.log')
    try:
        got_accuracy = False
        got_f1_score_true = False
        got_f1_score_false = False
        got_avg_metrics = False # for weighted avg precision, recall, f1-score
        with open(training_log_path, 'r') as f:
            print(f"open {training_log_path} successfully.")
            lines = f.readlines()
            for line in lines:
                if "模型训练日志" in line:
                    print("Found model training log, starting to parse metrics...")
                    got_accuracy = False
                    got_f1_score_true = False
                    got_f1_score_false = False
                    got_avg_metrics = False

                # get current n, and init the key in metrics
                if "随机释放N因子" in line:
                    n_factor = int(re.search(r'随机释放N因子: (\d+)', line).group(1))
                    if n_factor not in metrics.keys():
                        metrics[n_factor] = {
                            "accuracy": [],
                            "f1_score_true": [],
                            "f1_score_false": [],
                            "precision": [],
                            "recall": [],
                        }

                # get accuracy
                if "accuracy" in line and not got_accuracy:
                    metrics[n_factor]["accuracy"].append(float(re.search(r'accuracy.*: (\d+\.\d+)', line).group(1)))
                    got_accuracy = True
                # get f1_score_true
                if "f1-score_true" in line and not got_f1_score_true:
                    metrics[n_factor]["f1_score_true"].append(float(re.search(r'f1-score_true.*: (\d+\.\d+)', line).group(1)))
                    got_f1_score_true = True
                # get f1_score_false
                if "f1-score_false" in line and not got_f1_score_false:
                    metrics[n_factor]["f1_score_false"].append(float(re.search(r'f1-score_false.*: (\d+\.\d+)', line).group(1)))
                    got_f1_score_false = True
                # get weighted avg precision, recall, f1-score
                if "weighted avg" in line and not got_avg_metrics:
                    precision, recall, f1_score = re.search(r'weighted\savg(\d+\.\d+)\s+(\d+\.\d+)\s+(\d+\.\d+)', line).groups()
                    metrics[n_factor]["precision"].append(float(precision))
                    metrics[n_factor]["recall"].append(float(recall))
                    metrics[n_factor]["f1_score_false"].append(float(f1_score))

        print("Raw metrics data:")
        for n_factor, values in metrics.items():
            print(f"n_factor: {n_factor}")
            for metric in ["accuracy", "f1_score_true", "f1_score_false", "precision", "recall"]:
                val = values[metric]
                if isinstance(val, list):
                    val = np.mean(val) if val else 0.0
                print(f"  {metric}: {val}")

        # 计算平均值
        for n_factor, values in metrics.items():
            for metric in ["accuracy", "f1_score_true", "f1_score_false", "precision", "recall"]:
                if isinstance(values[metric], list):
                    metrics[n_factor][metric] = np.mean(values[metric]) if values[metric] else 0.0
        print("Summarized metrics:")
        for n_factor, values in metrics.items():
            print(f"n_factor: {n_factor}")
            for metric in ["accuracy", "f1_score_true", "f1_score_false", "precision", "recall"]:
                val = values[metric]
                print(f"  {metric}: {val:.4f}")

        # 绘制图表到log/trainntest_graphs/
        graphs_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'log', 'trainntest_graphs')
        if not os.path.exists(graphs_dir):
            os.makedirs(graphs_dir)
            
        # New: combined graph for all n_factors
        draw_graphs(metrics, graphs_dir)
        print("Combined graph saved to: " + graphs_dir)
                
    except Exception as e:
        traceback.print_exc()

def setup_logging():
    """
    设置日志记录
    
    Args:
        log_dir: 日志文件目录
    """
    # 确保日志目录存在
    log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'log')
    os.makedirs(log_dir, exist_ok=True)
    
    # 使用固定的日志文件名
    log_filename = os.path.join(log_dir, 'sampler_for_training.log')
    
    # 配置日志记录器
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(log_filename, encoding='utf-8', mode='w'),  # 使用覆盖模式
        ],
        force=True  # 强制重新配置
    )
    
    return log_filename


if __name__ == "__main__":
    # 设置日志记录
    log_filename = setup_logging()
    logging.info("Successfully set up logging.")

    parser = argparse.ArgumentParser(description="Train and test the model quickly with given parameters.")
    parser.add_argument("--filter-best-params", action="store_true", help="Run the test command after training.")
    parser.add_argument("--auto-stop-trace", action="store_true", help="Automatically stop tracing after 5 seconds of no new target processes")
    parser.add_argument('--use-component', action='store_true', help="Initialize the component for tests.")
    parser.add_argument('--draw-model-graphs', action='store_true', help="Draw graphs based on the metrics and save them to the specified directory.")
    args = parser.parse_args()

    try:
        if args.filter_best_params:
            try:
                # clear the log file
                with open("log/trainntest.log", "w") as f:
                    pass

                filter_best_params(args)

            except KeyboardInterrupt:
                for proc in all_training_subprocess:
                    try:
                        os.kill(proc.pid, signal.SIGTERM)
                    except Exception as e:
                        logging.warning(f"Failed to send SIGINT to process {proc.pid}: {e}")
                logging.info("Training and testing interrupted by user.")
                print("Training and testing interrupted by user.")

            import shutil
            # copy the training log to the log directory
            trainntest_graphs_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'log', 'trainntest_graphs')
            shutil.copy("log/trainntest.log", os.path.join(os.path.dirname(os.path.abspath(__file__)), trainntest_graphs_dir))
            logging.info(f"Training log copied to {trainntest_graphs_dir}")

        if args.use_component:
            run_test_with_component(args)

        if args.draw_model_graphs:
            summarize_results()

    except Exception as e:
        logging.info(f"An error occurred: {e}")
