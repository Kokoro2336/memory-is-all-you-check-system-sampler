import os
import sys
import argparse

"""
python script used for quick training, testing, and metrics processing of sampler
"""

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train and test the model quickly with given parameters.")

    parser.add_argument("--run-test-cmd", action="store_true", help="Run the test command after training.")