import rerun as rr
import json
from pathlib import Path
import sys
import subprocess
import os
from glob import glob
from datetime import datetime
from pytz import utc, timezone
pacific = timezone('America/Los_Angeles')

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

def main():
    print("Entered processing script")
    try:
        data_dir = Path(os.environ['KBOT_LOG_PATH']).expanduser()
        print(f"Using {data_dir} as log directory")
    except KeyError:
        data_dir = Path("~/kbot-logs").expanduser()
        print(f"Environment variable KBOT_LOG_PATH unset. Using default {data_dir}")

    try:
        run_id = sys.argv[1].strip()
        remote_log_path = sys.argv[2].strip()
        vid_paths = [Path(vid) for vid in sys.argv[3:]]
    except IndexError:
        print("Usage: python make_rerun.py RUN_ID REMOTE_LOG_PATH VIDEO_PATHS")
        exit(1)

    # Fetch log file
    run_dir = data_dir / run_id
    run_dir.mkdir(exist_ok=True, parents=True)
    print(f"Target directory for this run: {run_dir}")
    log_path = run_dir / (run_id + ".ndjson")
    print(f"Attempting to fetch log file: {remote_log_path} to {log_path}")
    out = subprocess.run(["scp", remote_log_path, str(log_path)], capture_output=True,
                   text=True)
    print(out.stdout)
    print(out.stderr)


    if log_path.is_file():
        print(f"Fetched log file: {log_path}")
    else:
        print(f"Failed to fetch log file: {log_path}. Exiting.")
        exit(1)

    vid_dir = vid_paths[0].parent

    timestamp_paths = [vid.with_suffix('.txt') for vid in vid_paths]
    old_paths = vid_paths + timestamp_paths

    # New filenames with a timestamp matching the log file
    new_paths = [run_dir / f"{run_id}_{path.name.split('_')[-1]}" for path in old_paths]

    # Rename and move video files
    print("Moving video and timestamp files:")
    for old, new in zip(old_paths, new_paths):
        print(f"  {old} -> {new}")
        # TODO handle errs
        old.replace(new)

    converted_paths = []

    for path in new_paths:
        if path.suffix == ".mkv":
            print(f"Converting video: {path}")
            # TODO handle errs
            converted_path = convert_video(path)
            converted_paths.append(converted_path)

    rrd_path = Path(str(log_path).replace(".ndjson", ".rrd"))

    ## Rerun things
    print(f"Initializing rerun. Will save file to {rrd_path}.")
    rr.init(run_id)
    rr.save(rrd_path)

    # TODO parallelize logging file data and converting video
    # Log data from kinfer log file
    print("Logging data into rerun")
    log_file_data(log_path)

    # Log video data
    if converted_paths:
        print("Logging video into rerun")
        log_video_data(run_id, converted_paths)
    else:
        print("No correctly-formatted video found.")

    # Compact file
    print("Compacting rerun file.")
    subprocess.run(["rerun", "rrd", "compact", "--output", rrd_path,
        rrd_path])

    print("Finished compacting. Rerun file is ready.")

def convert_video(vid_path):
    # Machine to do video conversion on
    host = "omega-1"
    user = "aj"

    vid_name = vid_path.name
    new_path = Path(str(vid_path).replace("mkv", "mp4"))
    new_name = new_path.name

    remote_dir = subprocess.run(["ssh", f"{user}@{host}",
        "mktemp --tmpdir -d kbot-vids.XXXXXXX"],
            capture_output=True, text=True).stdout.strip()

    print(f"Converting {vid_path} to {new_path}.")
    print(f"Converting on {host} in directory {remote_dir}.")

    subprocess.run(["scp", vid_path, f"{user}@{host}:{remote_dir}"])

    ffmpeg_cmds = f"""
    rm /tmp/kbot-progress
    cd {remote_dir}
    nohup pv -p -e -r -f -w 60 {vid_name} 2> >(tee /tmp/kbot-progress >&2) | \\
    ffmpeg -i pipe:0 \\
        -loglevel error \\
        -vcodec av1 \\
        -crf 50 \\
        -cpu-used 3 \\
        -row-mt 1 \\
        -usage realtime \\
        {new_name} 2>&1 | tee /tmp/kbot-progress
    """
    subprocess.run(["ssh", f"{user}@{host}", ffmpeg_cmds]) # TODO pull out username

    subprocess.run(["scp", f"{user}@{host}:{remote_dir}/{new_name}", new_path])

    subprocess.run(["ssh", f"{user}@{host}", f"rm -r {remote_dir}"])

    if new_path.is_file():
        print(f"Sucessfully converted {vid_name} to {new_name}.")
        os.remove(vid_path)
        return new_path
    else:
        print("Failed to convert video.")

def get_timestamps(vid_path):
    with open(vid_path.parent / vid_path.name.replace('mp4', 'txt')) as f:
        next(f)
        datetimes = [
        datetime.fromtimestamp(int(line.strip()) /
            1e6, tz=utc).astimezone(pacific)
        for line in f if line.strip()
        ]
    return datetimes

def log_video_data(run_id, vid_paths):
    for vid in vid_paths:
        real_timestamps = get_timestamps(vid)

        print(f"Adding video: {vid}")
        cam_name = vid.name.replace(f"{run_id}_", "")[0:-4]
        vid_asset = rr.AssetVideo(path=vid)
        rr.log(cam_name, vid_asset, static=True)

        vid_timestamps_ns = vid_asset.read_frame_timestamps_nanos() # TODO check how this works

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
            if value is none:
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

main()
