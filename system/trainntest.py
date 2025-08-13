import os
import sys
import argparse
import logging
import signal
import time
import subprocess

"""
python script used for quick training, testing, and metrics processing of sampler
"""

# possible random free n factors
RANDOM_FREE_N_FACTORS = [16, 32, 64, 128]
# possible milc hmmer ratio
MILC_HMMER_RATIOS = [6, 7]
# possible window sizes
WINDOW_SIZES = [6, 7, 8, 9]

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
    args = parser.parse_args()

    # clear the log file
    with open("log/trainntest.log", "w") as f:
        pass

    try:
        if args.filter_best_params:
            all_training_subprocess = []
            for n_factor in RANDOM_FREE_N_FACTORS:
                # recompile and reinject code with different n factors
                ## reset benchspec
                os.system("cp -r /home/Kokoro2336/Documents/project2721707-304017/system/test/cpu2006/cpu2006-copy/cpu2006-1.2/benchspec /home/Kokoro2336/Documents/project2721707-304017/system/test/cpu2006/cpu2006-1.2")
                ## inject code and compile
                compile_cmd = [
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

                for milc_hmmer_ratio in MILC_HMMER_RATIOS:
                    for window_size in WINDOW_SIZES:
                        # run the test command with different parameters
                        training_cmd = [
                            "sudo",
                            "python3",
                            "sampler_for_training.py",
                            f"--window-size={window_size}",
                            "--trainntest-dump",
                        ]
                        if args.auto_stop_trace:
                            training_cmd.append("--auto-stop-trace")

                        training_proc = subprocess.Popen(
                            training_cmd,
                            cwd=os.path.dirname(os.path.abspath(__file__)),
                        )
                        all_training_subprocess.append(training_proc)

                        time.sleep(4)  # 等待4秒以确保训练脚本成功启动
                        run_test_cmd = [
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

    except KeyboardInterrupt:
        for proc in all_training_subprocess:
            try:
                os.kill(proc.pid, signal.SIGTERM)
            except Exception as e:
                logging.warning(f"Failed to send SIGINT to process {proc.pid}: {e}")
        logging.info("Training and testing interrupted by user.")
        print("Training and testing interrupted by user.")

    except Exception as e:
        logging.info(f"An error occurred: {e}")
