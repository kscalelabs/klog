import rerun as rr
import json
from pathlib import Path
import sys
import subprocess
import os
from glob import glob
from datetime import datetime
from pytz import utc, timezone
import time
pacific = timezone("America/Los_Angeles")

KBOT_LOG_PATH = "/home/syndicate/kbot-logs"

joint_names = ["right_shoulder_pitch_03",
               "right_shoulder_roll_03",
               "right_shoulder_yaw_02",
               "right_elbow_02",
               "right_wrist_00",
               "left_shoulder_pitch_03",
               "left_shoulder_roll_03",
               "left_shoulder_yaw_02",
               "left_elbow_02",
               "left_wrist_00",
               "right_hip_pitch_04",
               "right_hip_roll_03",
               "right_hip_yaw_03",
               "right_knee_04",
               "right_ankle_02",
               "left_hip_pitch_04",
               "left_hip_roll_03",
               "left_hip_yaw_03",
               "left_knee_04",
               "left_ankle_02"]

def make_rerun(input_path):
    """Process ndjson file and create rerun visualization"""
    log_path = Path(input_path)
    
    if not log_path.is_file():
        print(f"ERROR: could not find log file at {log_path}")
        exit(2)

    print(f"Processing log file: {log_path}")
    
    # Create output file in same directory as input
    rrd_path = log_path.parent / f"{log_path.stem}.rrd"

    ## Rerun things
    print(f"Initializing rerun. Will save file to {rrd_path}.")
    rr.init("kinfer-log-viewer")
    rr.save(rrd_path)

    # Log data from kinfer log file
    print("Logging data into rerun")
    log_file_data(log_path)

    print(f"Rerun file created: {rrd_path}")
    print(f"To view, run: rerun {rrd_path}")

def make_rerun_legacy(run_id):
    """Legacy function for original directory structure"""
    print(f"Creating rerun file for run: {run_id}")
    data_dir = Path(KBOT_LOG_PATH)

    run_dir = data_dir / run_id

    if not run_dir.is_dir():
        print(f"ERROR: could not find run {run_id} in {data_dir}")
        exit(2)

    print(f"Target directory for this run: {run_dir}")
    log_path = run_dir / "kinfer_log.ndjson"

    if not log_path.is_file():
        print("No log file found!")
        exit(3)

    rrd_path = run_dir / "run.rrd"

    ## Rerun things
    print(f"Initializing rerun. Will save file to {rrd_path}.")
    rr.init("kbot-garage")
    rr.save(rrd_path)

    # Log data from kinfer log file
    print("Logging data into rerun")
    log_file_data(log_path)

    # TODO do this properly lol
    while list(run_dir.glob("*.mkv")):
        time.sleep(0.1)
        pass

    # Log video data
    for vid_path in run_dir.glob("*.mp4"):
        log_video_data(vid_path)

    # Compact file
    print("Compacting rerun file.")
    subprocess.run(["rerun", "rrd", "compact", "--output", rrd_path,
        rrd_path])

    print("Finished compacting. Rerun file is ready.")

def get_timestamps(vid_path):
    with open(vid_path.with_suffix(".txt")) as f:
        next(f) # skip first line which isn't a timestamp
        datetimes = [
            datetime.fromtimestamp(int(line.strip()) /
                1e6, tz=utc).astimezone(pacific)
            for line in f if line.strip()
        ]
    return datetimes

def log_video_data(vid_path):
    real_timestamps = get_timestamps(vid_path)

    print(f"Adding video: {vid_path}")
    cam_name = vid_path.stem
    vid_asset = rr.AssetVideo(path=vid_path)
    rr.log(cam_name, vid_asset, static=True)

    vid_timestamps_ns = vid_asset.read_frame_timestamps_nanos()

    rr.send_columns(
        cam_name,
        indexes=[rr.TimeColumn("time", timestamp=real_timestamps)],
        columns=rr.VideoFrameReference.columns_nanos(vid_timestamps_ns),
    )


def log_file_data(log_path):
    # Data from log file
    data_lines = []
    with open(log_path, "r") as f:
        for line in f:
            data_lines.append(json.loads(line))

    for data in data_lines:
        time = data.pop("t_us") / 1e6
        rr.set_time("time", timestamp=time)

        for key, value in data.items():
            print(f"Logging {key}: {value}")

            if value is None:
                continue

            # Joint info
            if key == "joint_angles":
                for i, val in enumerate(value):
                    rr.log(f"joint/angles/{joint_names[i]}", rr.Scalars(val))
            elif key == "joint_vels":
                for i, val in enumerate(value):
                    rr.log(f"joint/vels/{joint_names[i]}", rr.Scalars(val))

            # Control
            elif key == "command":
                for i, val in enumerate(value):
                    rr.log(f"control/command/{joint_names[i]}", rr.Scalars(val))
            elif key == "output":
                for i, val in enumerate(value):
                    rr.log(f"control/output/{joint_names[i]}", rr.Scalars(val))

            # Sensors
            elif key == "projected_g":
                rr.log("sensors/projected_g_comps", rr.Scalars(value))
                rr.log("sensors/projected_g", rr.Arrows3D(vectors=value))
            elif key == "accel":
                rr.log("sensors/accel_comps", rr.Scalars(value))
                rr.log("sensors/accel", rr.Arrows3D(vectors=value))
            elif key == "gyro":
                rr.log("sensors/gyro_comps", rr.Scalars(value))
                rr.log("sensors/gyro", rr.Arrows3D(vectors=value))
            # Catch-all, everything else goes in sensors
            else:
                rr.log(f"sensors/{key}", rr.Scalars(value))

try:
    input_arg = sys.argv[1].strip()
    
    # Check if it's a file path or run ID
    if input_arg.endswith('.ndjson') or '/' in input_arg:
        # It's a file path
        make_rerun(input_arg)
    else:
        # It's a run ID (legacy mode)
        make_rerun_legacy(input_arg)
        
except IndexError:
    print("usage: python make_rerun.py <ndjson_file_path_or_run_id>")
    print("examples:")
    print("  python make_rerun.py /path/to/your/file.ndjson")
    print("  python make_rerun.py run_uuid  # legacy mode")
    exit(1)
