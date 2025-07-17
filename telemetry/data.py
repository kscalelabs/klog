#!/usr/bin/env python
"""Data collection wrapper for policy deployment."""

import argparse
import logging
import os
import signal
import subprocess
import sys
from pathlib import Path
from types import FrameType
from typing import Optional, TextIO

import colorlogging
from puid import Chars, Puid
from pytz import timezone

# Set up logger for this module
logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)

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

    # TODO args
    # parser.add_argument("--name", "-n", help="Name for the run. Should be "
    # "short")
    # parser.add_argument("--notes", help="Notes on the run. Can be long and/or "
    # "multiline")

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

    parser.add_argument("--candump", "-c", action="store_true", help="Log a candump for this run")

    parser.add_argument("--no-camera", action="store_true", help="Do not start the camera recording.")

    parser.add_argument("cmd", nargs=argparse.REMAINDER)

    args = parser.parse_args()

    if not args.no_camera:
        start_video()

    # Passthrough user commmand, with environment set up and nice error handling
    env: dict[str, str] = os.environ.copy()
    env["KINFER_LOG_PATH"] = str(KINFER_LOG_PATH)
    env["KINFER_LOG_UUID"] = run_id

    if args.candump:
        candump_cmd = f"candump -x -a -t a -H -D any > {run_id}.candump"
        logger.debug("%s", candump_cmd)
        candump_proc: subprocess.Popen[str] = subprocess.Popen(candump_cmd, text=True, shell=True)

        logger.debug("Started candump process with pid %d", candump_proc.pid)

    cmd_string = " ".join(args.cmd)

    logger.debug("Running command: %s", cmd_string)

    try:
        output_log_path = Path(KINFER_LOG_PATH) / f"{run_id}_output.log"
        with open(output_log_path, "w") as output_file:
            proc: subprocess.Popen[str] = subprocess.Popen(
                cmd_string, env=env, shell=True, text=True, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, bufsize=1
            )

            for line in proc.stdout:
                print(line, end="")
                output_file.write(line)



        proc.wait()

    except KeyboardInterrupt:
        logger.info("Sending ctrl-c to process")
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

    signal.signal(signal.SIGINT, ctrl_c_handler)

    logger.info("Process finished. Continuing with processing.")

    command_file: Path = Path("command")
    command_file.write_text(cmd_string, encoding="utf-8")
    subprocess.run(["scp", str(command_file), f"{user}@{host}:{KBOT_LOG_PATH}/{run_id}/command"], check=False)
    command_file.unlink()

    if args.candump:
        candump_proc.terminate()
        logger.debug("Stopped candump process")

    if not args.no_camera:
        stop_video()

    if args.process:
        make_rerun(args.candump)


def delete_last_line(file: Path) -> None:
    with open(file, "r+", encoding="utf-8") as f:
        f.seek(0, os.SEEK_END)
        pos = f.tell() - 1
        while pos > 0 and f.read(1) != "\n":
            pos -= 1
            f.seek(pos, os.SEEK_SET)
        if pos > 0:
            f.seek(pos, os.SEEK_SET)
            f.truncate()


def start_video() -> list[str] | None:
    proc: subprocess.CompletedProcess[str] = subprocess.run(
        ["ssh", f"{user}@{host}", f"start_video {run_id}"], capture_output=True, text=True, check=False
    )
    if proc.returncode == 0:
        pids: list[str] = proc.stdout.strip().splitlines()
        logger.info("Recording started. Ffmpeg pids: %s", pids)
        return pids
    else:
        logger.error("Failed to start recording. Command finished with exit code %d", proc.returncode)
        logger.error("stdout: %s", proc.stdout)
        logger.error("stderr: %s", proc.stderr)
        sys.exit(1)


def stop_video() -> None:
    subprocess.run(["ssh", f"{user}@{host}", "stop_video"], check=False)


def make_rerun(candump: bool = False) -> None:
    local_log = Path("events.log").resolve()
    delete_last_line(local_log)

    if local_log.is_file():
        # Send log file
        subprocess.run(
            ["scp", str(local_log), f"{user}@{host}:{KBOT_LOG_PATH}/{run_id}/kinfer_log.ndjson"], check=False
        )
        local_log.rename(KINFER_LOG_PATH / f"{run_id}.ndjson")
    else:
        print(f"Kinfer log file {local_log} not found.")

    # Send candump file
    if candump:
        candump_file: Path = Path(f"{run_id}.candump")
        if candump_file.is_file():
            subprocess.run(
                ["scp", str(candump_file), f"{user}@{host}:{KBOT_LOG_PATH}/{run_id}/candump.log"], check=False
            )
            candump_file.rename(KINFER_LOG_PATH / f"{run_id}.candump")
        else:
            logger.warning("Candump file doesn't exist!")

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
        start_new_session=True,
        text=True,
    )

    logger.info("Processing continuing on %s. `tail -f /tmp/kbot-progress` to see output.", host)


def ctrl_c_handler(signum: int, frame: Optional[FrameType]) -> None:
    logger.info("Caught ctrl-c. Transferring logs, stoppin video, and exiting.")


if __name__ == "__main__":
    colorlogging.configure()
    main()
