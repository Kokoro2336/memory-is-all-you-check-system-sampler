import os
import sys
import argparse

"""
python script used for quick training, testing, and metrics processing of sampler
"""

# possible random free n factors
RANDOM_FREE_N_FACTORS = [16, 32, 64, 128]
# possible milc hmmer ratio
MILC_HMMER_RATIOS = [5, 6, 7, 8]
# possible window sizes
WINDOW_SIZES = [6, 7, 8, 9]

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train and test the model quickly with given parameters.")
    parser.add_argument("--filter-best-params", action="store_true", help="Run the test command after training.")
    args = parser.parse_args()

    # clear the log file
    with open("log/trainntest.log", "w") as f:
        pass

    if args.filter_best_params:
        for n_factor in RANDOM_FREE_N_FACTORS:
            # recompile and reinject code with different n factors
            with open("~/.bashrc", "r") as f:
                lines = f.readlines()
                if any("reset_benchspec" in line for line in lines):
                    os.system("reset_benchspec")
                else:
                    os.system("cp -r /home/Kokoro2336/Documents/project2721707-304017/system/test/cpu2006/cpu2006-copy/cpu2006-1.2/benchspec /home/Kokoro2336/Documents/project2721707-304017/system/test/cpu2006/cpu2006-1.2")
            os.system(f"sudo python3 run_test.py --cpu2006 -1 433.milc -6 456.hmmer --auto-check --inject-code --random-free --n-factor {n_factor} --recompile-all --compile-only")

            for milc_hmmer_ratio in MILC_HMMER_RATIOS:
                for window_size in WINDOW_SIZES:
                    # run the test command with different parameters
                    os.system(f"clean_and_start_training --window-size={window_size} --TRAINNTEST_DUMP")
                    os.system("sleep 4")  # wait for the sampler to start
                    os.system(f"sudo python3 run_test.py --cpu2006 -1 433.milc -{milc_hmmer_ratio} 456.hmmer --auto-check")