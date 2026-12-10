import os
import runpy

TIME_CLI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "time_cli.py")

if __name__ == "__main__":
    runpy.run_path(TIME_CLI, run_name="__main__")
