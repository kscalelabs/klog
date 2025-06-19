#!/home/dpsh/miniconda/bin/python
"""Data collection utilities for telemetry package."""

import argparse
import logging
import os
import signal
import subprocess
import sys
from pathlib import Path
from typing import TextIO

import colorlogging
from puid import Chars, Puid
from pytz import timezone

# Set up logger for this module
logger = logging.getLogger(__name__)

pacific = timezone("America/Los_Angeles")
KBOT_LOG_PATH = Path("/home/syndicate/kbot-logs")  # on deploymentlaptop
user: str = "syndicate"
host: str = "deploymentlaptop"

KINFER_LOG_PATH = Path("/home/dpsh/kinfer-logs")

# NOTE: Some things need to be setup for this to work:
#   - this machine (robot) needs to be able to ssh into the camera laptop
#     without a password (have ssh keys setup)
#   - 'start_video' and 'stop_video' need to be in the PATH on the camera laptop
#   - KBOT_LOG_PATH/make_rerun.py must exist on the camera laptop


# 1 in a trillion chance of uuid conflict if we do 1 million runs
#   that's ~50 testing runs a day, every day for 50 years.
#   y'know. just in case.
id_gen: Puid = Puid(total=1e6, risk=1e15, chars=Chars.ALPHANUM_LOWER)
run_id: str = id_gen.generate()


def main() -> None:
    parser = argparse.ArgumentParser()
    # parser.add_argument("--name", "-n", help="Name for the run. Should be
    # short")
    # parser.add_argument("--notes", help="Notes on the run. Can be long and/or
    # multiline")
    parser.add_argument(
        "--process",
        action="store_true",
        help=(
            "Process "
            "immediately, sending log file to remote machine and "
            "logging to rerun. Otherwise log file can be "
            "transferred later."
        ),
    )
    parser.add_argument("cmd", nargs=argparse.REMAINDER)

    args = parser.parse_args()

    start_video()

    # Passthrough user commmand, with environment set up and nice error handling
    env: dict[str, str] = os.environ.copy()
    env["KINFER_LOG_PATH"] = str(KINFER_LOG_PATH)
    env["KINFER_LOG_UUID"] = run_id

    proc: subprocess.Popen[str] = subprocess.Popen(
        " ".join(args.cmd), env=env, shell=True, text=True
    )

    try:
        proc.wait()
    except KeyboardInterrupt:
        logger.info("Sending extra ctrl-c to process")
        proc.send_signal(signal.SIGINT)

        try:
            proc.wait(timeout=5)
        except KeyboardInterrupt:
            logger.warning("Caught another ctrl-c. Killing process")
            proc.kill()
            proc.wait()
        except subprocess.TimeoutExpired:
            logger.warning("Subprocess did not exit, killing it...")
            proc.kill()
            proc.wait()

    stop_video()

    if args.process:
        make_rerun()


def start_video() -> list[str] | None:
    proc: subprocess.CompletedProcess[str] = subprocess.run(
        ["ssh", f"{user}@{host}", f"start_video {run_id}"], capture_output=True, text=True, check=False
    )
    logger.info("Process finished with exit code %d", proc.returncode)
    if proc.returncode == 0:
        pids: list[str] = proc.stdout.strip().splitlines()
        logger.info("Recording started. Ffmpeg pids: %s", pids)
        return pids
    else:
        logger.error("Failed to start recording")
        logger.error("stdout: %s", proc.stdout)
        logger.error("stderr: %s", proc.stderr)
        sys.exit(1)


def stop_video() -> None:
    subprocess.run(["ssh", f"{user}@{host}", "stop_video"], check=False)


def make_rerun() -> None:
    local_log: Path = KINFER_LOG_PATH / (run_id + ".ndjson")

    if local_log.is_file():
        # Send log file
        subprocess.run(
            ["scp", str(local_log), f"{user}@{host}:{KBOT_LOG_PATH}/{run_id}/kinfer_log.ndjson"], check=False
        )
    else:
        logger.warning("Kinfer log file %s not found.", local_log)

    # Setup file for logging progress of these scripts
    Path("/tmp/kbot-progress").unlink(missing_ok=True)
    logfile: TextIO = open("/tmp/kbot-progress", "a")

    logger.info("Generating rerun log.")
    cmds: str = f"""
    rm /tmp/kbot-progress 2>/dev/null # delete progress file if it exists
    source ~/.bashrc && conda activate rerun

    # Moderate amount of weirdness to make the progress logging work
    nohup python -u /home/{user}/kbot-logs/make_rerun.py {run_id} 2>&1 | tee /tmp/kbot-progress &
    """
    subprocess.Popen(
        ["ssh", f"{user}@{host}", cmds],
        stdout=logfile,
        stderr=logfile,
        start_new_session=True,  # safer alternative to preexec_fn=os.setsid
        text=True,
    )

    logger.info("Processing continuing on %s. `tail -f /tmp/kbot-progress` to see output.", host)


if __name__ == "__main__":
    colorlogging.configure()
    main()
