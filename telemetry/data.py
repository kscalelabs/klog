#!/usr/bin/env python
"""Data collection wrapper for policy deployment."""

import argparse
import logging
import os
import shutil
import signal
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from types import FrameType
from typing import Optional, TextIO
import json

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

run_dir = Path(KINFER_LOG_PATH) / run_id
run_dir.mkdir(parents=True, exist_ok=True)

def main() -> None:
    parser = argparse.ArgumentParser()

    parser.add_argument("--name", "-n", type=str, nargs="?", const="",
                        help="Name for the run. Should be short. "
                        "Will be requested interactively if not provided.")

    parser.add_argument("--notes", type=str, nargs="?", const="",
                        help="Notes on the run. Can be long and/or multiline. "
                        "Will be requested interactively if not provided.")

    parser.add_argument(
        "--no-process",
        action="store_true",
        help=(
            "Don't automatically upload files to the remote machine. "
            "Log files will still be saved locally, but file transfer and rerun "
            "generation will need to be done manually."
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
        candump_path = (run_dir / "candump.log").resolve()
        candump_cmd = f"candump -x -a -t a -H -D any > {candump_path.as_posix()}"
        logger.debug("%s", candump_cmd)
        candump_proc: subprocess.Popen[str] = subprocess.Popen(candump_cmd, text=True, shell=True)

        logger.debug("Started candump process with pid %d", candump_proc.pid)

    try:
        args.cmd.remove("--")
    except ValueError:
        pass

    cmd_string = " ".join(args.cmd)

    logger.debug("Running command: %s", cmd_string)

    output_log_path: Path = run_dir / "output.log"

    metadata_file: Path = run_dir / "metadata.json"
    metadata = {
            "run_id": run_id,
            "timestamp": pacific.localize(datetime.now()).isoformat(),
            "command": cmd_string,
            "name": args.name if args.name else "",
            "notes": args.notes if args.notes else ""
            }

    with open(metadata_file, "w") as f:
        json.dump(metadata, f, indent=4)

    try:
        with open(output_log_path, "w") as output_file:
            proc: subprocess.Popen[str] = subprocess.Popen(
                cmd_string, env=env, shell=True, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=1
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

    logger.info("Process finished. Continuing with processing.")

    signal.signal(signal.SIGINT, ctrl_c_handler)

    # Ask for name and notes if not provided
    if args.name is not None and not args.name.strip():
        import readline
        try:
            metadata["name"] = input("Name for this run: ")
            with open(metadata_file, "w") as f:
                json.dump(metadata, f, indent=4)
        except KeyboardInterrupt:
            pass

    if args.notes is not None and not args.notes.strip():
        from prompt_toolkit import prompt
        try:
            metadata["notes"] = prompt("Notes for this run (ctrl-D to finish):\n> ",
                                       multiline=True,
                                       prompt_continuation=lambda *_ : "> ").strip()
            with open(metadata_file, "w") as f:
                json.dump(metadata, f, indent=4)
        except KeyboardInterrupt:
            pass

    if not args.no_camera:
        stop_video()


    if not args.no_process:
        upload_file(metadata_file, "metadata.json")

        upload_file(output_log_path, "output.log")

        # Send kinfer log
        local_log = Path("events.log").resolve()
        uuid_log = Path(KINFER_LOG_PATH / f"{run_id}.ndjson")

        if local_log.is_file():
            logger.debug("log file found: %s", local_log)
            moved_log = save_file(local_log, "kinfer_log.ndjson")
            if moved_log is not None:
                delete_last_line(moved_log)
        elif uuid_log.is_file():
            logger.debug("log file found: %s", uuid_log)
            moved_log = save_file(uuid_log, "kinfer_log.ndjson")
        else:
            logger.error("No log file found! Exiting.")
            sys.exit(1)

        if moved_log is not None:
            upload_file(moved_log, "kinfer_log.ndjson")

        else:
            logger.error("Failed to save local log file.")

        if args.candump:
            candump_proc.terminate()
            logger.debug("Stopped candump process")
            upload_file(candump_path, "candump.log")
            save_file(candump_path, "candump.log")

        make_rerun()


def upload_file(file: Path, name: str = None) -> bool:
    if file.is_file():
        logger.debug("Uploading file %s to %s@%s", file, user, host)

        proc = subprocess.run(
            ["scp", str(file), f"{user}@{host}:{KBOT_LOG_PATH}/{run_id}/{name}"],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        if proc.returncode != 0:
            logger.error("Failed to upload file %s:\n%s", file, proc.stdout)
            return False

    else:
        logger.error("File %s not found.", file)
        return False


def save_file(file: Path, name: str = None) -> Optional[Path]:
    if file.is_file():
        logger.debug("Saving file %s to %s", file, KINFER_LOG_PATH)

        while free_space() < 5:
            logger.warning("Not enough free space on disk: %d GB.", free_space())
            delete_oldest()

        while logdir_size() > 10:
            logger.warning("Log directory size too large: %d GB.", logdir_size())
            delete_oldest()

        logger.debug("Moving file %s to %s/%s", file, run_dir, name)

        run_dir.mkdir(parents=True, exist_ok=True)
        dest = Path(run_dir / (name if name else file.name))

        try:
            dest.write_bytes(file.read_bytes())
            return dest

        except Exception as e:
            logger.error("Failed to move file %s: %s", file, e)
            return None

    else:
        logger.error("File %s not found.", file)
        return None

def get_size(root_directory: Path) -> float:
    size = sum(f.stat().st_size for f in root_directory.glob("**/*") if f.is_file())
    return size / (8**10)


def free_space() -> float:
    free_space = shutil.disk_usage("/").free / (8**10)  # Get free space in GB
    logger.debug("Free space on disk: %d GB", free_space)
    return free_space


def logdir_size() -> float:
    logdir_size = get_size(KINFER_LOG_PATH)
    logger.debug("Size of log dir: %s", logdir_size)
    return logdir_size


def delete_oldest() -> None:
    # delete the oldest run directory in KINFER_LOG_PATH
    run_dirs = sorted(KINFER_LOG_PATH.glob("*/"), key=lambda d: d.stat().st_mtime)
    logger.warning("Ready to delete oldest run directory in %s: %s. Press enter to confirm.",
                   KINFER_LOG_PATH, run_dirs[0])
    input()
    shutil.rmtree(run_dirs[0], ignore_errors=True)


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
        logger.info("Recording started at time %s with pids: %s", pacific.localize(datetime.now()), pids)
        return pids
    else:
        logger.error("Failed to start recording.")
        logger.error("stdout: %s", proc.stdout)
        logger.error("stderr: %s", proc.stderr)
        sys.exit(1)


def stop_video() -> None:
    subprocess.run(["ssh", f"{user}@{host}", "stop_video"], check=False)
    logger.info("Stopped video recording.")


def make_rerun(candump: bool = False) -> None:
    # Setup file for logging progress of these scripts
    Path("/tmp/kbot-progress").unlink(missing_ok=True)
    logfile: TextIO = open("/tmp/kbot-progress", "a")

    logger.info("Generating rerun log.")
    cmds: str = f"""
    rm /tmp/kbot-progress 2>/dev/null # delete progress file if it exists
    source ~/.bashrc && conda activate rerun

    # Moderate amount of weirdness to make the progress logging work
    nohup script -qfc 'python -u /home/{user}/kbot-logs/make_rerun.py {run_id}' /tmp/kbot-progress &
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
    logger.info("Caught ctrl-c. Stopping video and exiting. Run id was: %s", run_id)
    stop_video()
    sys.exit(1)


if __name__ == "__main__":
    colorlogging.configure()
    logger.info("Starting kbot data collection script.")
    logger.info("Run id: %s", run_id)
    main()
